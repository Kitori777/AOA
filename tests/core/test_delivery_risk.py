"""Cross-check stock allocation, pause/resume and risk scores against small exact cases."""

from concurrent.futures import CancelledError, ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pandas as pd
import pytest

from AOA.core.engineering_methods import evaluate_robust_flowshop
from AOA.core.engineering_scenarios import _work_segments
from AOA.core.esm_project import evaluate_esm_methods, load_esm_jobs, prepare_esm_flow_jobs
from AOA.core.machine_catalog import MachineSpec
from AOA.core.monte_carlo import (
    DeliveryRisk,
    MonteCarloConfig,
    SimulationControl,
    simulate_schedule_risk,
)

ROOT = Path("data/esm/two_stage")


def jobs_for(name):
    return load_esm_jobs(ROOT / name / (name + ".csv"))


def replay(control=None, deliveries=None):
    rows = pd.DataFrame(
        [
            dict(sto_job_id="A", machine_id="1", t_start=0, t_end=1, termin_h=1),
            dict(sto_job_id="B", machine_id="2", t_start=0, t_end=1, termin_h=1),
        ]
    )
    specs = [MachineSpec(machine_id=k, name=k, station_id="line") for k in ("1", "2")]
    return simulate_schedule_risk(
        rows,
        specs,
        MonteCarloConfig(iterations=200, seed=12),
        deliveries=deliveries,
        control=control,
    )


def test_one_shipment_one_draw_even_if_two_jobs_and_two_machines():
    shipment = DeliveryRisk("X", 60, 0.5, 60)
    data = replay(deliveries={"A": (shipment,), "B": (shipment,)})
    assert set(data.runs.delayed_lots) == {0, 1}
    assert (data.runs.total_lateness_h == 2 + 2 * data.runs.delayed_lots).all()
    assert data.summary["delivery_lots"] == 1
    assert data.summary["failure_probability"] == 0


def test_last_required_delivery_sets_release_and_never_adds_delays_together():
    data = replay(deliveries={"A": (DeliveryRisk("X", 10, 1, 50), DeliveryRisk("Y", 45, 1, 45))})
    assert data.runs.makespan_h.eq(2.5).all()
    assert data.runs.total_lateness_h.eq(1.5).all()


@pytest.mark.parametrize(
    ("name", "expected"),
    [("12_x2_min4", 1), ("13_x2_min6", 4), ("14_x2_min8", 13), ("15_x2_min25", 25)],
)
def test_after_stock_and_bom_delivery_risk_changes_only_simulation(name, expected):
    jobs = jobs_for(name)
    result = evaluate_esm_methods(jobs, ["ROBUST_MC"])[0]
    risk = result["risk_validation_summary"]
    assert risk["p90_lateness_min"] == pytest.approx(expected, abs=0.00006)
    assert risk["seed"] == 43 and result["risk_summary"]["seed"] == 42
    if name == "14_x2_min8":
        assert result["scheduled_order"] == ["Z1", "Z3", "Z2"]
        assert result["sto"] == 6 and result["sheet_waste_pct"] == 30
        assert risk["p90_tardiness_cost"] == pytest.approx(65)
        assert evaluate_esm_methods(jobs, ["MOPT"])[0]["sto"] == 4


@pytest.mark.parametrize(("objective", "scale"), [("sto", 1), ("cost", 5)])
def test_case_14_selection_score_matches_two_arrival_times_without_failures(objective, scale):
    jobs = prepare_esm_flow_jobs(jobs_for("14_x2_min8"), n_machines=1)
    result = evaluate_robust_flowshop(
        jobs,
        n_machines=1,
        machines=[MachineSpec(machine_id="1", name="M1", station_id="line")],
        objective=objective,
    )
    assert result["scheduled_order"] == ["Z1", "Z3", "Z2"]
    risk = result["risk_summary"]
    assert risk["failure_probability"] == 0
    delayed = risk["delivery_delay_probability"]
    assert 0.1 < delayed < 0.9
    # Z2 finishes at 15 or 22, its deadline is 9. Both other jobs are on time.
    expected_mean = (1 - delayed) * 6 + delayed * 13
    assert risk["selection_metric"] == objective
    assert risk["selection_score"] == pytest.approx(scale * (expected_mean + 13) / 2)


def test_missing_component_never_appears_via_simulation():
    r = evaluate_esm_methods(jobs_for("09_missing_x"), ["ROBUST_MC"], n_machines=3)[0]
    assert r["blocked_jobs"] == ["Z1"] and "Z1" not in r["scheduled_order"]
    assert r["risk_summary"]["delivery_lots"] == 1
    assert not evaluate_esm_methods(jobs_for("19_empty"), ["ROBUST_MC"])[0].get("risk_summary")


def test_pause_between_trials_preserves_both_random_streams_and_selection():
    class Controlled(SimulationControl):
        reached = Event()

        def checkpoint(self, completed, total):
            if completed == 37:
                self.pause()
                self.reached.set()
            super().checkpoint(completed, total)

    def simulate(control=None):
        return evaluate_esm_methods(
            jobs_for("08_split_delivery"),
            ["ROBUST_MC"],
            n_machines=3,
            mc_control=control,
            mc_config=MonteCarloConfig(iterations=100),
        )[0]

    expected = simulate()
    gate = Controlled()
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(simulate, gate)
        try:
            assert gate.reached.wait(10)
            assert not future.done()
        finally:
            gate.resume()
        actual = future.result(timeout=10)
    assert gate.progress[0] == gate.progress[1] == 100 * (actual["risk_candidate_count"] + 1)
    for key in (
        "scheduled_order",
        "risk_summary",
        "risk_validation_summary",
        "risk_machine_summary",
    ):
        assert expected[key] == actual[key]


def test_pause_after_last_trial_cannot_block_result():
    gate = SimulationControl()
    gate.pause()
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(gate.checkpoint, 100, 100)
        try:
            future.result(timeout=2)
        finally:
            gate.resume()


def test_cancel_releases_paused_worker():
    gate = SimulationControl()
    gate.pause()
    gate.cancel()
    with pytest.raises(CancelledError):
        replay(control=gate)


def test_resume_keeps_only_remaining_work_even_at_exact_boundaries():
    assert _work_segments(8, 1.8, [(9, 12)]) == ([(8, 9), (12, 12.8)], 12.8)
    assert _work_segments(0, 6, [(2, 5), (6, 8), (11, 12)]) == ([(0, 2), (5, 6), (8, 11)], 11)


@pytest.mark.parametrize(
    ("prob", "minutes", "arrival"), [(1.1, 1, 2), (0.5, 0, 2), (0.5, 2, 0), (-0.1, 2, 2)]
)
def test_invalid_risk_is_rejected_at_source(tmp_path, prob, minutes, arrival):
    source = ROOT / "14_x2_min8"
    for f in source.glob("*.csv"):
        (tmp_path / f.name).write_bytes(f.read_bytes())
    f = tmp_path / "inventory.csv"
    inv = pd.read_csv(f)
    inv.loc[1, ["delay_probability", "delay_min", "available_at_min"]] = [prob, minutes, arrival]
    inv.to_csv(f, index=False)
    with pytest.raises(ValueError):
        load_esm_jobs(tmp_path / "14_x2_min8.csv")
