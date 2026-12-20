import sqlite3
from concurrent.futures import CancelledError
from dataclasses import replace
from itertools import permutations
from pathlib import Path

import pytest

from AOA.core.engineering_study import (
    StudyConfig,
    compromise,
    create_study,
    interesting_trial,
    load_study,
    prepare_study,
    realization,
    run_study,
    supplier_options,
)
from AOA.core.esm_project import evaluate_esm_methods, load_esm_jobs, prepare_esm_flow_jobs
from AOA.core.flowshop import (
    FLOW_METHODS,
    evaluate_flowshop,
    flowshop_key,
    solve_flowshop,
    transition_times,
)
from AOA.core.monte_carlo import MonteCarloConfig, SimulationControl
from AOA.core.most import most_available
from AOA.core.study_replay import Replay, calendar
from AOA.gui.study_report import export_table, report, trial_figure

SOURCE = Path("data/esm/study/study_supply.csv")
X2 = Path("data/esm/two_stage/14_x2_min8/14_x2_min8.csv")


class StopAt(SimulationControl):
    def __init__(self, point, path=None):
        super().__init__(path)
        self.point = point

    def checkpoint(self, completed, total):
        if completed == self.point:
            self.cancel()
        super().checkpoint(completed, total)


def test_stock_first_then_only_the_reserved_quantity_is_charged():
    options = list(supplier_options(SOURCE, load_esm_jobs(SOURCE)))
    assert [r[2] for r in options] == [0, 4, 18]
    assert [r[1][1].components_ready_h for r in options] == [17, 10, 5]
    assert all('"S2"' in r[1][1].stock_reservation for r in options)
    assert '"D2"' not in options[1][1][1].stock_reservation


@pytest.mark.parametrize("objective", ["sto", "cost"])
def test_matrix_asymmetry_and_exact_mopt(objective):
    jobs = load_esm_jobs(SOURCE)
    assert transition_times(jobs[0], jobs[1], 2) == (2, 1)
    assert transition_times(jobs[1], jobs[0], 2) == (6, 0)
    assert not most_available(jobs, 2, objective)
    best = min(
        flowshop_key(evaluate_flowshop(order, n_machines=2, objective=objective))
        for order in permutations(jobs)
    )
    result = solve_flowshop(jobs, n_machines=2, objective=objective)
    assert result.confirmed and flowshop_key(result.evaluation) == best


def test_disruption_preserves_started_prefix_and_cannot_move_work_into_past():
    jobs = prepare_esm_flow_jobs(load_esm_jobs(X2), n_machines=1)
    replay = Replay(jobs, StudyConfig())
    event = [(8, "D", "LOT-X2", 18)]
    old = replay.simulate(["Z1", "Z2", "Z3"], event, False)
    new = replay.simulate(["Z1", "Z2", "Z3"], event)
    assert old["sto"] == 24 and new["sto"] == 13
    assert new["order"] == ("Z1", "Z3", "Z2")
    assert new["changes"][0]["frozen"] == ("Z1",)
    assert new["first"]["Z3"] == 8 and new["first"]["Z2"] == 18
    assert old["steps"][0] == new["steps"][0]


def test_breakdown_changes_suffix_but_does_not_peek_at_next_delivery():
    jobs = prepare_esm_flow_jobs(load_esm_jobs(X2), n_machines=1)
    jobs = [
        replace(jobs[0], deadline=6),
        replace(jobs[1], deadline=28),
        replace(jobs[2], deadline=9),
    ]
    replay = Replay(jobs, StudyConfig())
    order = ["Z1", "Z2", "Z3"]
    a = replay.simulate(order, [(2, "M", 1, 5)])
    b = replay.simulate(order, [(2, "M", 1, 5), (8, "D", "LOT-X2", 18)])
    assert a["changes"][0] == b["changes"][0]
    assert b["steps"][0]["work"] == [(0, 2), (5, 9)]


@pytest.mark.parametrize(("a", "b", "loss"), [(0, 3, 0), (2, 5, 0.5), (6, 9, 0), (8, 12, 0)])
def test_scrap_only_for_interrupted_production(a, b, loss):
    job = prepare_esm_flow_jobs(load_esm_jobs(X2), n_machines=1)[0]
    replay = Replay([job], StudyConfig(loss_kg=0.5, price_kg=10, sheet_mass_kg=2))
    r = replay.simulate(["Z1"], [(a, "M", 1, b)])
    assert r["loss"] == loss
    assert r["cost"] == r["penalty"] + loss * 10
    assert r["waste"] == pytest.approx(0.8 + loss)
    assert sum(t - s for s, t in r["steps"][0]["work"]) == 6


def test_setup_resumes_without_scrap():
    a, b = load_esm_jobs(SOURCE)[:2]
    r = Replay([a, b], StudyConfig()).simulate(["Z1", "Z2"], [(18, "M", 1, 21)])
    assert r["steps"][2]["setup"] == [(17, 18), (21, 22)]
    assert r["loss"] == 0


def test_calendars_common_across_methods_and_nested_across_probabilities():
    cfg = StudyConfig()
    for trial in range(1, 21):
        assert set(calendar(cfg, trial, 3, 0.25)) <= set(calendar(cfg, trial, 3, 0.75))
        assert not calendar(cfg, trial, 3, 0)
        assert len(calendar(cfg, trial, 3, 1)) == 3
        assert calendar(replace(cfg, machine=2), trial, 3, 1) == calendar(cfg, trial, 3, 1)[1:2]


def test_pareto_excludes_dominated_and_partial_plans_and_handles_flat_axes():
    rows = [
        dict(
            coverage=k,
            blocked=[] if k == 3 else ["Z3"],
            probability=0.5,
            method=str(i),
            adaptive=False,
            sto=s,
            cost=c,
            waste=1,
            end=40,
        )
        for i, (k, s, c) in enumerate([(3, 1, 6), (3, 3, 1), (3, 4, 7), (2, 0, 0)])
    ]
    compromise(rows, (0, 1, 0))
    assert [r["pareto"] for r in rows] == [True, True, False, False]
    assert rows[1]["selected"] and rows[1]["score"] == 0
    assert rows[-1]["score"] is None


def test_disk_resume_robust_keeps_rng_deliveries_and_all_summary_statistics(tmp_path):
    path = tmp_path / "series.sqlite3"

    def compute(c, seed=42):
        return evaluate_esm_methods(
            load_esm_jobs(SOURCE),
            ["ROBUST_MC"],
            n_machines=2,
            mc_control=c,
            mc_config=MonteCarloConfig(seed=seed, iterations=300),
        )[0]

    expected = compute(None)
    with pytest.raises(CancelledError):
        compute(StopAt(263, path))
    c = SimulationControl(path)
    result = compute(c)
    assert c.restored == 263
    for field in (
        "scheduled_order",
        "risk_summary",
        "risk_validation_summary",
        "risk_machine_summary",
    ):
        assert expected[field] == result[field]
    changed = SimulationControl(path)
    compute(changed, seed=88)
    assert changed.restored == 0


def test_paired_study_resume_replay_and_report(tmp_path):
    path = tmp_path / "research.aoa"
    src = Path("data/esm/esm_jobs.csv")
    cfg = StudyConfig(trials=13, probabilities=(0.0, 0.5, 1.0))
    study = prepare_study("Test", src, load_esm_jobs(src), 1, "total", cfg)
    assert set(study.variants[0].plans) == set(FLOW_METHODS)
    create_study(path, study)
    with pytest.raises(FileExistsError):
        create_study(path, study)
    with pytest.raises(CancelledError):
        run_study(path, StopAt(11))
    reopened = load_study(path)
    control = SimulationControl()
    rows = run_study(path, control)
    assert control.restored == 11
    fresh = tmp_path / "fresh.aoa"
    create_study(fresh, study)
    assert run_study(fresh) == rows
    assert len(rows) == 48
    focus = next(r for r in rows if r["method"] == "MT" and r["probability"] == 1 and r["adaptive"])
    results = [realization(reopened, 0, "MT", True, n, 1) for n in range(1, 14)]
    assert focus["sto"] == pytest.approx(sum(p["sto"] for p in results) / 13)
    n = interesting_trial(path, reopened, focus)
    assert len(results[n - 1]["changes"]) == max(len(p["changes"]) for p in results)
    assert results[0]["events"] == realization(reopened, 0, "MOPT", False, 1, 1)["events"]
    assert trial_figure(results[0], 1).axes[0].patches
    report(tmp_path / "report.pdf", reopened, rows, focus, 1)
    assert (tmp_path / "report.pdf").read_bytes().startswith(b"%PDF")
    export_table(tmp_path / "results.csv", rows)
    assert len((tmp_path / "results.csv").read_text("utf-8-sig").splitlines()) == 49
    with sqlite3.connect(path) as db:
        db.execute("UPDATE trials SET payload='[]' WHERE n=3")
    with pytest.raises(ValueError, match="zapis"):
        run_study(path)


@pytest.mark.parametrize(
    "params",
    [{"probabilities": (1.1,)}, {"weights": (0, 0, 0)}, {"price_kg": float("inf")}, {"trials": 0}],
)
def test_bad_parameters(params):
    with pytest.raises(ValueError):
        StudyConfig(**params)
