from __future__ import annotations

import json
from dataclasses import asdict
from itertools import permutations
from pathlib import Path

import pytest

from AOA.core.engineering_scenarios import (
    EngineeringScenario,
    ScenarioEvent,
    apply_engineering_scenario,
    build_cumulative_scenarios,
    build_scenario_presets,
    compare_engineering_scenario,
    comparison_payload,
    load_scenario_component_case,
    run_scenario_suite,
    scenario_job_rows,
    scenario_metric_rows,
    scenario_operation_rows,
    sensitivity_transitions,
)
from AOA.core.esm_project import evaluate_esm_methods, load_esm_jobs
from AOA.core.flowshop import FlowShopJob
from AOA.core.sheet_waste import evaluate_sheet_usage

ROOT = Path("data/esm/two_stage")


def sample(case="05_tradeoff"):
    path = ROOT / case / f"{case}.csv"
    jobs = load_esm_jobs(path)
    return jobs, load_scenario_component_case(path, jobs)


def scenario(kind, value, target="Z3", **kw):
    return EngineeringScenario("Próba", (ScenarioEvent(kind, target, value, **kw),))


def test_event_effect_and_replanning_are_distinct_and_inputs_unchanged():
    jobs, case = sample()
    before = [asdict(j) for j in jobs]
    files = {p: p.read_bytes() for p in (ROOT / "05_tradeoff").iterdir() if p.is_file()}
    result = compare_engineering_scenario(
        jobs, scenario("deadline_shift", 100), method="MT", component_case=case
    )
    assert result.unchanged_order["order"] == result.baseline["order"]
    assert result.replanned["order"] != result.baseline["order"]
    for row in scenario_metric_rows(result):
        assert row["total_delta"] == pytest.approx(row["event_delta"] + row["replan_delta"])
    assert [asdict(j) for j in jobs] == before
    assert all(p.read_bytes() == content for p, content in files.items())
    json.dumps(comparison_payload(result), allow_nan=False)


def test_grace_changes_cost_but_not_nominal_tardiness():
    jobs, case = sample()
    r = compare_engineering_scenario(
        jobs,
        scenario("grace_shift", 500, "Z4"),
        method="MOPT",
        objective="cost",
        component_case=case,
    )
    assert r.unchanged_order["sto"] == r.baseline["sto"]
    assert r.unchanged_order["total_tardiness_cost"] < r.baseline["total_tardiness_cost"]


def test_machine_change_only_changes_selected_operation():
    jobs, case = sample("03_missing")
    changed, _, _ = apply_engineering_scenario(
        jobs,
        scenario("processing_factor", 2, target="Z1", machine=2),
        n_machines=2,
        component_case=case,
    )
    before = next(j for j in jobs if j.job_id == "Z1")
    after = next(j for j in changed if j.job_id == "Z1")
    assert after.machine_times == (before.machine_times[0], 2 * before.machine_times[1])


def test_setup_change_records_effective_input_for_scalar_setup():
    jobs = [FlowShopJob("A", 4, 15, machine_times=(2, 2), setup_time=4)]
    _, _, changes = apply_engineering_scenario(
        jobs,
        scenario("setup_shift", 2, "A", machine=2),
        n_machines=2,
    )
    assert changes[0]["before"] == (4, 4)
    assert changes[0]["after"] == (4, 6)


def test_order_report_distinguishes_due_date_change_from_a_blocked_completion():
    job = FlowShopJob("A", 4, 3, machine_times=(2, 2))
    r = compare_engineering_scenario(
        [job],
        EngineeringScenario(
            "Termin i kontrola",
            (
                ScenarioEvent("deadline_shift", "A", 1),
                ScenarioEvent("block_job", "A", 1),
            ),
        ),
        n_machines=2,
    )
    base, fixed, new = scenario_job_rows(r)
    assert (base["deadline_min"], base["completion_min"], base["tardiness_min"]) == (3, 4, 1)
    assert (fixed["deadline_min"], fixed["completion_min"], fixed["completion_delta_min"]) == (
        4,
        None,
        None,
    )
    assert new["stock_status"] == "UNSCHEDULABLE" and new["ready_min"] is None
    assert r.baseline["late_jobs"] == 1 and r.replanned["late_jobs"] == 0
    assert r.replanned["unscheduled_count"] == 1


@pytest.mark.parametrize(
    ("start", "duration", "ends", "segments", "sto", "z3_idle", "z3_idle_outage"),
    [
        (8, 1, [5, 12, 13, 14], [(6, 8), (9, 12)], 13, 0, 0),
        (8, 2, [5, 13, 14, 15], [(6, 8), (10, 13)], 16, 0, 0),
        (11, 1, [5, 11, 13, 14], [(6, 11)], 12, 0, 1),
        (11.5, 1, [5, 11, 13.5, 14.5], [(6, 11)], 13, 0.5, 1),
    ],
)
def test_machine_outage_propagates_only_beyond_flowshop_slack(
    start,
    duration,
    ends,
    segments,
    sto,
    z3_idle,
    z3_idle_outage,
):
    jobs = [
        FlowShopJob(f"Z{i}", first + second, deadline, machine_times=(first, second))
        for i, (first, second, deadline) in enumerate(
            [(4, 1, 5), (2, 5, 7), (6, 1, 8), (1, 1, 11)], 1
        )
    ]
    result = compare_engineering_scenario(
        jobs,
        scenario("machine_outage", duration, "", machine=2, start_min=start),
        n_machines=2,
    )
    assert result.baseline["completion_total"] == 14
    assert result.unchanged_order["completion_total"] == ends[-1]
    assert result.unchanged_order["scheduled_order"] == result.replanned["scheduled_order"]
    assert result.unchanged_order["sto"] == result.replanned["sto"] == sto
    assert [row["unchanged_order"]["completion_time"] for row in result.job_effects] == ends
    assert result.job_effects[1]["unchanged_order"]["processing_segments"] == segments
    assert result.unchanged_order["total_tardiness_cost"] == sto
    operations = {
        row["job_id"]: row
        for row in scenario_operation_rows(result)
        if row["phase"] == "unchanged_order" and row["machine"] == 2
    }
    assert operations["Z2"]["processing_segments"] == segments
    assert operations["Z2"]["interruption_min"] == (duration if start == 8 else 0)
    assert operations["Z3"]["baseline_machine_idle_min"] == 1
    assert operations["Z3"]["machine_idle_min"] == z3_idle
    assert operations["Z3"]["idle_outage_min"] == z3_idle_outage
    assert operations["Z3"]["start_delta_min"] == ends[2] - 13
    payload = comparison_payload(result)
    assert payload["experiment_scope"] == "fixed_order_outage_replay"
    json.dumps(payload, allow_nan=False)


def test_overlapping_outages_pause_setup_once_and_preserve_waste():
    jobs = [
        FlowShopJob("A", 2, 3, machine_times=(1, 1), shape="one", sheet_area_pct=30),
        FlowShopJob(
            "B",
            2,
            6,
            machine_times=(1, 1),
            shape="two",
            sheet_area_pct=30,
            machine_setup_times=(2 / 0.45, 0),
            components_ready_h=2,
        ),
    ]
    result = compare_engineering_scenario(
        jobs,
        EngineeringScenario(
            "Awarie",
            (
                ScenarioEvent("machine_outage", "", 2, machine=1, start_min=3),
                ScenarioEvent("machine_outage", "", 2, machine=1, start_min=4),
            ),
        ),
        n_machines=2,
        method="MOPT",
        objective="waste",
        epsilon_min=0,
    )
    fixed = result.unchanged_order
    assert fixed["machine_outages"] == [{"machine": 1, "start_min": 3, "end_min": 6}]
    step = next(s for s in fixed["steps"] if s["job_id"] == "B" and s["machine_id"] == 1)
    assert step["setup_segments"] == [(2, 3), (6, 7)]
    assert step["processing_segments"] == [(7, 8)]
    assert fixed["completion_total"] == 9
    assert fixed["sheets_used"] == result.baseline["sheets_used"] == 1
    assert fixed["within_sto_limit"] is False
    operation = next(
        row
        for row in scenario_operation_rows(result)
        if row["job_id"] == "B" and row["machine"] == 1 and row["phase"] == "unchanged_order"
    )
    assert operation["setup_segments"] == [(2, 3), (6, 7)]
    assert operation["interruption_min"] == 3


def test_shared_inventory_is_reallocated_after_deadline_change():
    jobs, case = sample("04_shared")
    r = compare_engineering_scenario(
        jobs, scenario("deadline_shift", 100, "Z1"), n_machines=2, component_case=case
    )
    before = {row["job_id"]: row for row in r.baseline["component_queue"]}
    after = {row["job_id"]: row for row in r.replanned["component_queue"]}
    assert before["Z1"]["ready_min"] == 0
    assert after["Z2"]["ready_min"] == 0
    assert r.replanned["unscheduled_count"] > 0
    assert any("zbiór dopuszczonych" in s for s in r.explanations)


def test_removed_delivery_does_not_produce_fake_zero_optimum():
    jobs, case = sample()
    lot = str(case.inventory.iloc[0]["lot_id"])
    r = compare_engineering_scenario(
        jobs,
        scenario("lot_quantity", 0, lot),
        method="MOPT",
        objective="waste",
        component_case=case,
    )
    assert r.replanned["unscheduled_count"] == 4
    assert r.replanned["optimality_status"] == "PARTIAL_PLAN"
    assert r.unchanged_order["unscheduled_count"] == 4
    assert not r.replanned["scheduled_order"]


def test_machine_loss_uses_an_extra_sheet_and_conserves_material():
    usage = evaluate_sheet_usage([50, 40], losses_pct=[10, 10])
    assert usage.sheets == 2 and usage.waste_pct == 110
    assert usage.waste_pct == 200 - 50 - 40
    jobs = [
        FlowShopJob("a", 1, 10, machine_times=(1,), sheet_area_pct=50),
        FlowShopJob("b", 1, 10, machine_times=(1,), sheet_area_pct=40),
    ]
    r = compare_engineering_scenario(
        jobs, scenario("sheet_loss", 10, "*"), method="MOPT", objective="waste"
    )
    assert r.baseline["sheets_used"] == 1 and r.baseline["sheet_waste_pct"] == 10
    assert r.replanned["sheet_waste_pct"] == 110
    assert r.replanned["sheet_process_loss_pct"] == 20
    assert r.replanned["sheet_unused_pct"] == 90


@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("machines", [1, 2])
def test_sheet_solver_with_losses_matches_independent_enumeration(seed, machines):
    import random

    rng = random.Random(seed)
    jobs = [
        FlowShopJob(
            str(i),
            1,
            rng.randint(6, 35),
            machine_times=tuple(rng.randint(1, 7) for _ in range(machines)),
            sheet_area_pct=rng.choice([20, 30, 50, 60]),
            sheet_loss_pct=rng.choice([0, 5, 15]),
        )
        for i in range(4)
    ]
    scores = []
    for order in permutations(jobs):
        ends = [0.0] * machines
        tardiness = 0.0
        sheets, reserve = 0, 0.0
        for job in order:
            upstream = 0.0
            for m in range(machines):
                ends[m] = max(ends[m], upstream) + job.machine_times[m]
                upstream = ends[m]
            tardiness += max(0, upstream - job.deadline)
            assert job.sheet_area_pct is not None
            footprint = job.sheet_area_pct + job.sheet_loss_pct
            if footprint > reserve:
                sheets, reserve = sheets + 1, 100.0
            reserve -= footprint
        scores.append(
            (
                tardiness,
                sheets * 100 - sum(float(getattr(j, "sheet_area_pct", 0)) for j in jobs),
                ends[-1],
            )
        )
    minimum = min(s[0] for s in scores)
    expected = min((w, t, end) for t, w, end in scores if t <= minimum + 10)
    actual = evaluate_esm_methods(
        list(jobs), ["MOPT"], n_machines=machines, objective="waste", time_mode="file"
    )[0]
    assert (actual["sheet_waste_pct"], actual["sto"], actual["completion_total"]) == expected
    assert actual["optimality_status"] == "OPTIMAL_CONFIRMED"


@pytest.mark.parametrize(
    "kind,value",
    [
        ("deadline_shift", -1000),
        ("processing_factor", 0),
        ("rate_factor", -1),
        ("sheet_loss", 99),
        ("ready_shift", -100),
        ("grace_shift", -100),
        ("setup_shift", -100),
        ("block_job", 0),
    ],
)
def test_invalid_scenario_is_rejected_without_mutation(kind, value):
    jobs, case = sample()
    before = [asdict(j) for j in jobs]
    with pytest.raises(ValueError):
        compare_engineering_scenario(jobs, scenario(kind, value), component_case=case)
    assert before == [asdict(j) for j in jobs]


def test_component_ready_cannot_precede_reserved_delivery():
    jobs, case = sample("02_delivery")
    with pytest.raises(ValueError, match="przed dostawą"):
        compare_engineering_scenario(jobs, scenario("ready_shift", -10, "Z2"), component_case=case)


def test_machine_loss_and_kg_are_not_mixed():
    jobs = [FlowShopJob("a", 1, 10, machine_times=(1,))]
    with pytest.raises(ValueError, match="powierzchnia"):
        compare_engineering_scenario(jobs, scenario("sheet_loss", 10, "a"))
    r = compare_engineering_scenario(jobs, scenario("waste_kg", 2, "a"))
    assert r.replanned["total_waste_kg"] == 2
    assert "sheet_waste_pct" not in r.replanned


@pytest.mark.parametrize(
    "method", ["MT", "MO", "MZO", "MOPT", "ECO_WASTE", "COMPONENT_READY_EDD", "ROBUST_MC"]
)
def test_every_method_can_run_a_scenario(method):
    jobs, case = sample("02_delivery")
    r = compare_engineering_scenario(
        jobs, scenario("deadline_shift", 10, "Z2"), method=method, component_case=case
    )
    assert r.method == method
    assert r.replanned["method"] == method
    assert len(r.job_effects) == 3


def test_suite_is_independent_and_reports_incompatible_case():
    jobs, case = sample()
    events = []
    presets = build_scenario_presets(jobs, case)
    rows = run_scenario_suite(
        jobs, presets, component_case=case, progress=lambda *args: events.append(args)
    )
    assert len(rows) >= 20 and len(events) == len(rows)
    assert {r["comparison"].baseline["sto"] for r in rows if r["status"] == "OK"} == {100}
    assert any(r["status"] == "NIEDOSTĘPNY" and "ε" in r["reason"] for r in rows)


def test_combined_events_compose_in_order():
    jobs, case = sample()
    s = EngineeringScenario(
        "Dwie zmiany",
        (ScenarioEvent("rate_factor", "Z3", 2), ScenarioEvent("rate_factor", "Z3", 3)),
    )
    r = compare_engineering_scenario(jobs, s, component_case=case)
    after = next(j for j in r.changed_jobs if j.job_id == "Z3")
    assert isinstance(after, FlowShopJob)
    before = next(j for j in jobs if j.job_id == "Z3")
    assert after.tardiness_cost_per_min == before.tardiness_cost_per_min * 6


def test_zero_change_reproduces_every_baseline_metric():
    jobs, case = sample()
    r = compare_engineering_scenario(
        jobs, scenario("processing_factor", 1), method="MOPT", objective="cost", component_case=case
    )
    assert all(row["total_delta"] == 0 for row in scenario_metric_rows(r))


def test_fixed_order_does_not_claim_optimality_after_event():
    jobs, case = sample()
    r = compare_engineering_scenario(
        jobs, scenario("deadline_shift", 100), objective="waste", method="MOPT", component_case=case
    )
    assert r.unchanged_order["optimality_status"] == "FIXED_ORDER"
    assert r.replanned["minimum_sto_min"] is not None


def test_hold_without_bom_is_partial_and_does_not_claim_verified_components():
    jobs = [
        FlowShopJob("a", 1, 10, machine_times=(1,)),
        FlowShopJob("b", 2, 10, machine_times=(2,)),
    ]
    r = compare_engineering_scenario(jobs, scenario("block_job", 1, "a"))
    assert r.replanned["scheduled_order"] == ["b"]
    assert r.replanned["blocked_jobs"] == ["a"]
    assert r.replanned["optimality_status"] == "PARTIAL_PLAN"
    assert not r.replanned["component_verified"]


def test_cancelled_suite_does_not_start_next_case():
    jobs, case = sample()
    calls = []
    rows = run_scenario_suite(
        jobs,
        build_scenario_presets(jobs, case),
        component_case=case,
        progress=lambda *args: calls.append(args),
        cancelled=lambda: len(calls) == 2,
    )
    assert len(rows) == 2


def test_cumulative_events_retain_original_prefix_and_independent_baseline():
    jobs, case = sample()
    s = EngineeringScenario(
        "Łącznie",
        (ScenarioEvent("rate_factor", "Z3", 2), ScenarioEvent("processing_factor", "Z3", 1.5)),
    )
    prefixes = build_cumulative_scenarios(s)
    assert prefixes[0].events == s.events[:1] and prefixes[1].events == s.events
    rows = run_scenario_suite(jobs, prefixes, component_case=case)
    assert [r["comparison"].baseline["sto"] for r in rows] == [100, 100]
    assert not sensitivity_transitions(rows)


def test_sensitivity_identifies_a_range_not_an_invented_exact_threshold():
    jobs = [
        FlowShopJob("a", 1, 10, machine_times=(1,), sheet_area_pct=50),
        FlowShopJob("b", 1, 10, machine_times=(1,), sheet_area_pct=40),
    ]
    rows = run_scenario_suite(
        jobs,
        [scenario("sheet_loss", value, "*") for value in (0, 5, 10)],
        objective="waste",
        method="MOPT",
    )
    messages = sensitivity_transitions(rows)
    assert any("5 i 10" in message and "liczba arkuszy" in message for message in messages)
    assert any("nie dokładnie" in message for message in messages)


def test_different_outage_start_minutes_do_not_form_a_sensitivity_series():
    jobs = [FlowShopJob("A", 6, 10, machine_times=(2, 4))]
    rows = run_scenario_suite(
        jobs,
        [
            scenario("machine_outage", duration, "", machine=2, start_min=start)
            for start, duration in [(2, 1), (3, 2)]
        ],
        n_machines=2,
    )
    assert all(row["status"] == "OK" for row in rows)
    assert not sensitivity_transitions(rows)


def test_component_snapshot_and_source_frames_are_preserved():
    jobs, case = sample("04_shared")
    before = case.inventory.to_json()
    target = str(case.inventory.iloc[0]["lot_id"])
    r = compare_engineering_scenario(
        jobs, scenario("lot_quantity", 0, target), component_case=case, n_machines=2
    )
    payload = comparison_payload(r)
    assert payload["component_inputs"]["bom"]
    assert payload["component_inputs"]["source_hashes"]
    assert payload["experiment_scope"] == "before_production"
    assert case.inventory.to_json() == before
    json.dumps(payload, allow_nan=False)


@pytest.mark.parametrize("value", [True, "2", float("inf"), float("nan")])
def test_non_numeric_and_non_finite_event_values_are_rejected(value):
    with pytest.raises(ValueError, match="skończoną"):
        ScenarioEvent("deadline_shift", "Z1", value)


def test_machine_index_and_invalid_epsilon_are_rejected():
    jobs, case = sample()
    with pytest.raises(ValueError, match="maszyna"):
        compare_engineering_scenario(
            jobs, scenario("processing_factor", 2, machine=2), component_case=case
        )
    with pytest.raises(ValueError, match="ε"):
        compare_engineering_scenario(
            jobs, scenario("processing_factor", 2), epsilon_min=float("nan"), component_case=case
        )


def test_new_process_example_has_real_setup_effect():
    path = Path("data/esm/what_if/01_process/whatif_process.csv")
    jobs = load_esm_jobs(path)
    case = load_scenario_component_case(path, jobs)
    result = compare_engineering_scenario(
        jobs, scenario("setup_shift", 5, "Z2"), component_case=case
    )
    assert result.unchanged_order["completion_total"] - result.baseline[
        "completion_total"
    ] == pytest.approx(2.25)
    assert len(jobs) == 4 and result.baseline["machine_count"] == 1


def test_replenishing_zero_stock_admits_the_missing_job():
    path = Path("data/esm/what_if/02_recovery/whatif_recovery.csv")
    jobs = load_esm_jobs(path)
    case = load_scenario_component_case(path, jobs)
    result = compare_engineering_scenario(
        jobs, scenario("lot_quantity_add", 1, "MISSING_X"), n_machines=2, component_case=case
    )
    assert "Z3" not in result.baseline["scheduled_order"]
    assert "Z3" in result.replanned["scheduled_order"]
    assert result.baseline["unscheduled_count"] == 1 and result.replanned["unscheduled_count"] == 0
    assert next(j for j in result.changed_jobs if j.job_id == "Z3").components_ready_h == 15


def test_interrupted_search_does_not_claim_optimality_or_a_false_epsilon_reference():
    jobs, case = sample()
    result = compare_engineering_scenario(
        jobs,
        scenario("processing_factor", 1.1),
        method="MOPT",
        objective="cost",
        component_case=case,
        time_limit_s=0,
        max_states=0,
    )
    assert result.replanned["optimality_status"] == "BEST_KNOWN"
    assert result.replanned["search_stop_reason"]
    with pytest.raises(ValueError, match="minimum STO"):
        compare_engineering_scenario(
            jobs,
            scenario("processing_factor", 1.1),
            method="MOPT",
            objective="waste",
            component_case=case,
            time_limit_s=0,
            max_states=0,
        )
