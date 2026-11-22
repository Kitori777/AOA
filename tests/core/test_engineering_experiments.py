from __future__ import annotations

import json
from dataclasses import asdict
from itertools import permutations
from pathlib import Path

import pytest

from AOA.core.engineering_scenarios import (
    ScenarioEvent,
    compare_engineering_scenario,
    compare_event_interactions,
    compare_methods_over_values,
    interaction_payload,
    load_scenario_component_case,
    method_sweep_payload,
    teaching_experiments,
)
from AOA.core.esm_project import load_esm_jobs
from AOA.core.flowshop import FlowShopJob


def experiment(key):
    e = next(e for e in teaching_experiments() if e.key == key)
    path = Path("data/esm") / e.source
    jobs = load_esm_jobs(path)
    case = load_scenario_component_case(path, jobs)
    return (
        e,
        jobs,
        dict(
            method=e.method,
            n_machines=e.machines,
            objective=e.objective,
            component_case=case,
            epsilon_min=e.epsilon_min,
        ),
    )


def test_bottleneck_case_has_verified_effect_and_no_side_effects():
    e, jobs, options = experiment("bottleneck")
    before = [asdict(j) for j in jobs]
    a, b = [compare_engineering_scenario(jobs, s, **options) for s in e.scenarios]
    assert (
        a.baseline["completion_total"],
        a.replanned["completion_total"],
        b.replanned["completion_total"],
    ) == (42, 42, 37)
    assert (a.baseline["sto"], a.replanned["sto"], b.replanned["sto"]) == (8, 8, 4)
    assert before == [asdict(j) for j in jobs]


def test_stock_lesson_changes_cohort_not_a_fake_full_plan_improvement():
    e, jobs, options = experiment("stock_priority")
    result = compare_engineering_scenario(jobs, e.scenarios[0], **options)
    assert result.baseline["scheduled_order"] == ["Z1", "Z2", "Z3"]
    assert result.replanned["scheduled_order"] == ["Z2", "Z3", "Z4"]
    assert result.replanned["optimality_status"] == "PARTIAL_PLAN"
    interaction = compare_event_interactions(
        jobs, e.scenarios[0].events[0], ScenarioEvent("rate_factor", "Z2", 2), **options
    )
    assert all(not r["comparable"] and r["interaction"] is None for r in interaction.metrics)


def test_joint_effect_is_a_four_plan_contrast_in_each_phase():
    e, jobs, options = experiment("interaction")
    result = compare_event_interactions(jobs, *e.scenarios[0].events, **options)
    rows = [r for r in result.metrics if r["metric"] == "total_tardiness_cost"]
    assert len(rows) == 2
    for row in rows:
        assert (row["baseline"], row["a"], row["b"], row["ab"]) == (520, 220, 1020, 420)
        assert row["additive_prediction"] == 720
        assert row["interaction"] == -300 and row["comparable"]
    json.dumps(interaction_payload(result), allow_nan=False)


def test_additive_mass_waste_has_zero_interaction():
    _, jobs, options = experiment("interaction")
    result = compare_event_interactions(
        jobs, ScenarioEvent("waste_kg", "Z1", 1), ScenarioEvent("waste_kg", "Z2", 2), **options
    )
    assert all(r["interaction"] == 0 for r in result.metrics if r["metric"] == "total_waste_kg")


def test_leader_switch_preserves_ties_and_keeps_mopt_separate():
    e, jobs, options = experiment("leader_change")
    result = compare_methods_over_values(
        jobs, e.scenarios[0].events[0], (4, 1, 0.25, 1), methods=e.methods, **options
    )
    assert result.values == (0.25, 1, 4)
    assert [p["leaders"] for p in result.points] == [("MO",), ("MT", "MO"), ("MT",)]
    assert [p["score"] for p in result.points] == [7.25, 14, 26]
    assert all(p["reference_confirmed"] for p in result.points)
    assert all("MOPT" not in p["leaders"] for p in result.points)
    assert result.transitions == (
        {"lower": 0.25, "upper": 1, "before": ("MO",), "after": ("MT", "MO")},
        {"lower": 1, "upper": 4, "before": ("MT", "MO"), "after": ("MT",)},
    )
    json.dumps(method_sweep_payload(result), allow_nan=False)


def test_sweep_scores_and_reference_match_independent_all_orders():
    e, jobs, options = experiment("leader_change")
    result = compare_methods_over_values(
        jobs, e.scenarios[0].events[0], e.values, methods=e.methods, **options
    )
    for point in result.points:
        scores = []
        for order in permutations(jobs):
            time = cost = 0.0
            for job in order:
                time += job.processing_time
                rate = point["value"] if job.job_id == "Z1" else 1
                cost += rate * max(0, time - job.deadline)
            scores.append(cost)
        assert point["reference_score"] == min(scores)
        for row in result.rows:
            if row["value"] == point["value"] and row["status"] == "OK":
                comparison = row["comparison"]
                time = cost = 0.0
                by_id = {j.job_id: j for j in comparison.changed_jobs}
                for name in comparison.replanned["scheduled_order"]:
                    job = by_id[name]
                    time += job.processing_time
                    cost += getattr(job, "tardiness_cost_per_min", 1) * max(0, time - job.deadline)
                assert comparison.replanned["total_tardiness_cost"] == cost


def test_partial_plans_are_not_ranked_even_if_stock_count_is_constant():
    _, jobs, options = experiment("stock_priority")
    result = compare_methods_over_values(
        jobs, ScenarioEvent("deadline_shift", "Z1", 0), (0, 100), methods=("MT", "MO"), **options
    )
    assert all(p["leaders"] == () and p["score"] is None for p in result.points)
    assert all(p["reference_score"] is None for p in result.points)
    assert not result.transitions


def test_waste_ranking_excludes_methods_outside_epsilon():
    _, jobs, options = experiment("interaction")
    options["objective"] = "waste"
    result = compare_methods_over_values(
        jobs,
        ScenarioEvent("rate_factor", "Z3", 1),
        (1, 2),
        methods=("MT", "MO", "ROBUST_MC"),
        **options,
    )
    for point in result.points:
        assert "ROBUST_MC" in point["unavailable_methods"]
        for method in point["leaders"]:
            row = next(
                r for r in result.rows if r["value"] == point["value"] and r["method"] == method
            )
            assert row["comparison"].replanned["within_sto_limit"]


def test_unconfirmed_reference_remains_unconfirmed():
    e, jobs, options = experiment("leader_change")
    result = compare_methods_over_values(
        jobs,
        e.scenarios[0].events[0],
        (1,),
        methods=e.methods,
        time_limit_s=0,
        max_states=0,
        **options,
    )
    assert result.points[0]["leaders"]
    assert not result.points[0]["reference_confirmed"]


def test_cancellation_does_not_rank_an_incomplete_point():
    e, jobs, options = experiment("leader_change")
    calls: list[tuple] = []
    result = compare_methods_over_values(
        jobs,
        e.scenarios[0].events[0],
        e.values,
        methods=e.methods,
        progress=lambda *a: calls.append(a),
        cancelled=lambda: bool(calls),
        **options,
    )
    assert not result.completed and len(result.rows) == 1
    assert result.points[0]["leaders"] == () and result.points[0]["status"] == "PRZERWANO"
    with pytest.raises(ValueError, match="Przerwano"):
        compare_event_interactions(
            jobs,
            e.scenarios[0].events[0],
            e.scenarios[0].events[0],
            cancelled=lambda: True,
            **options,
        )


@pytest.mark.parametrize("values", [[], [float("nan")], [float("inf")], [True], [1] * 21, ["1"]])
def test_invalid_sweeps_fail_before_computations(values):
    e, jobs, options = experiment("leader_change")
    with pytest.raises(ValueError):
        compare_methods_over_values(jobs, e.scenarios[0].events[0], values, **options)


def test_all_teaching_inputs_are_small_and_component_verified():
    assert len(teaching_experiments()) == 15
    for e in teaching_experiments():
        path = Path("data/esm") / e.source
        jobs = load_esm_jobs(path)
        assert 3 <= len(jobs) <= 5 and e.machines in (1, 2)
        assert all(getattr(j, "component_record_json", "") for j in jobs)


def test_outage_lesson_compares_same_window_on_both_machines_and_merges_overlap():
    e, jobs, options = experiment("outage_transfer")
    m1, m2, both = [compare_engineering_scenario(jobs, s, **options) for s in e.scenarios]
    assert m1.baseline["completion_total"] == 16
    assert [r.replanned["completion_total"] for r in (m1, m2, both)] == [19, 16, 21]
    assert [r.replanned["sto"] for r in (m1, m2, both)] == [6, 0, 10]
    assert both.replanned["machine_outages"] == [{"machine": 1, "start_min": 8, "end_min": 13}]


def test_outage_delivery_lesson_measures_nonadditive_effect_on_sto():
    e, jobs, options = experiment("outage_delivery")
    result = compare_event_interactions(jobs, *e.scenarios[0].events, **options)
    assert [c.replanned["sto"] for c in result.comparisons] == [1, 3, 3]
    assert [r["interaction"] for r in result.metrics if r["metric"] == "sto"] == [-1, -1]
    together = result.comparisons[-1]
    z2 = next(row for row in together.replanned["component_queue"] if row["job_id"] == "Z2")
    assert z2["ready_min"] == 6


def test_setup_outage_resumes_only_remaining_setup_time():
    e, jobs, options = experiment("setup_outage")
    interrupted, after_finish = [
        compare_engineering_scenario(jobs, s, **options) for s in e.scenarios
    ]
    z2 = next(step for step in interrupted.replanned["steps"] if step["job_id"] == "Z2")
    assert z2["setup_segments"][0] == pytest.approx((8, 9))
    assert z2["setup_segments"][1] == pytest.approx((12, 12.8))
    assert z2["processing_segments"][0] == pytest.approx((12.8, 17.8))
    assert interrupted.replanned["completion_total"] == pytest.approx(36.05)
    assert after_finish.replanned["completion_total"] == pytest.approx(33.05)


def test_advanced_delivery_loses_five_minutes_to_outage():
    e, jobs, options = experiment("advanced_delivery_outage")
    result = compare_event_interactions(jobs, *e.scenarios[0].events, **options)
    row = next(r for r in result.metrics if r["phase"] == "replanned" and r["metric"] == "sto")
    assert (row["baseline"], row["a"], row["b"], row["ab"], row["interaction"]) == (
        36,
        16,
        36,
        26,
        10,
    )
    assert [c.replanned["completion_total"] for c in result.comparisons] == [27, 37, 32]


def test_restored_job_exposes_m1_risk_in_the_two_queue_plan():
    e, jobs, options = experiment("restored_job_outages")
    restored, m1, m2 = [compare_engineering_scenario(jobs, s, **options) for s in e.scenarios]
    assert restored.baseline["blocked_jobs"] == ["Z3"]
    assert all(not r.replanned["blocked_jobs"] for r in (restored, m1, m2))
    assert [r.replanned["sto"] for r in (restored, m1, m2)] == pytest.approx([7.1, 19.1, 7.1])
    assert [r.replanned["completion_total"] for r in (restored, m1, m2)] == pytest.approx(
        [32.6, 36.6, 32.6]
    )


def test_epsilon_lesson_shows_mopt_and_mzo_cross_different_limits():
    e, jobs, options = experiment("epsilon_admission")
    result = compare_methods_over_values(
        jobs, e.scenarios[0].events[0], e.values, methods=e.methods, **options
    )
    points = {point["value"]: point for point in result.points}
    assert points[9]["reference_score"] == 120 and not points[9]["leaders"]
    assert points[10]["reference_score"] == 20 and points[10]["leaders"] == ("MO",)
    assert points[179]["leaders"] == ("MO",)
    assert points[180]["leaders"] == ("MO", "MZO")


def test_grace_lesson_changes_penalty_without_changing_outage_lateness():
    e, jobs, options = experiment("grace_outage")
    result = compare_event_interactions(jobs, *e.scenarios[0].events, **options)
    tolerance, outage, combined = result.comparisons
    assert [r.replanned["sto"] for r in (tolerance, outage, combined)] == [14, 30, 30]
    assert [r.replanned["total_tardiness_cost"] for r in (tolerance, outage, combined)] == [
        10,
        30,
        22,
    ]


def test_scrap_threshold_can_be_recovered_by_a_different_order_at_epsilon_boundary():
    e, jobs, options = experiment("scrap_threshold")
    exact, exceeded, replanned = [
        compare_engineering_scenario(jobs, s, **options) for s in e.scenarios
    ]
    assert [r.replanned["sheets_used"] for r in (exact, exceeded, replanned)] == [2, 3, 2]
    assert replanned.unchanged_order["sheets_used"] == 3
    assert replanned.replanned["sto"] == pytest.approx(4.8)
    assert replanned.replanned["within_sto_limit"]


def test_stock_coverage_reports_partial_and_empty_orders_as_blocked():
    e, jobs, options = experiment("stock_coverage")
    missing, empty, full = [compare_engineering_scenario(jobs, s, **options) for s in e.scenarios]
    assert [r.replanned["unscheduled_count"] for r in (missing, empty, full)] == [3, 4, 0]
    assert [r.replanned["sto"] for r in (missing, empty, full)] == [0, 0, 49]
    assert empty.replanned["optimality_status"] == "PARTIAL_PLAN"


def test_concurrent_outages_are_replayed_on_separate_machine_calendars():
    e, jobs, options = experiment("simultaneous_outages")
    result = compare_event_interactions(jobs, *e.scenarios[0].events, **options)
    assert [r.replanned["completion_total"] for r in result.comparisons] == [48, 47, 48]
    assert [r.replanned["sto"] for r in result.comparisons] == [32, 28, 32]
    assert result.comparisons[-1].replanned["machine_outages"] == [
        {"machine": 1, "start_min": 1, "end_min": 7},
        {"machine": 2, "start_min": 1, "end_min": 7},
    ]
    assert [r["interaction"] for r in result.metrics if r["metric"] == "sto"] == [-20, -20]


def test_finish_can_stay_constant_as_one_job_becomes_late():
    e, jobs, options = experiment("same_finish_more_late")
    full, m1, m2 = [compare_engineering_scenario(jobs, s, **options) for s in e.scenarios]
    assert [r.replanned["completion_total"] for r in (full, m1, m2)] == pytest.approx([32.6] * 3)
    assert [r.replanned["sto"] for r in (full, m1, m2)] == pytest.approx([7.1, 8.9, 8])
    assert all(len(r.replanned["scheduled_order"]) == 5 for r in (full, m1, m2))
    assert [r.replanned["late_jobs"] for r in (full, m1, m2)] == [3, 4, 4]


def test_positive_interaction_is_not_forced_to_a_benefit():
    _, jobs, options = experiment("interaction")
    result = compare_event_interactions(
        jobs,
        ScenarioEvent("rate_factor", "Z3", 2),
        ScenarioEvent("rate_factor", "Z3", 3),
        **options,
    )
    assert all(
        r["interaction"] == 1000 for r in result.metrics if r["metric"] == "total_tardiness_cost"
    )


def test_large_finite_baselines_do_not_overflow_a_zero_change_contrast():
    jobs = [
        FlowShopJob("Z1", 2, 1, machine_times=(2,), tardiness_cost_per_min=1e308),
        FlowShopJob("Z2", 1, 100, machine_times=(1,), tardiness_cost_per_min=0),
        FlowShopJob("Z3", 1, 100, machine_times=(1,), tardiness_cost_per_min=0),
    ]
    result = compare_event_interactions(
        jobs,
        ScenarioEvent("rate_factor", "Z1", 1),
        ScenarioEvent("ready_shift", "Z1", 0),
        objective="cost",
    )
    row = next(r for r in result.metrics if r["metric"] == "total_tardiness_cost")
    assert row["additive_prediction"] == 1e308 and row["interaction"] == 0
    json.dumps(interaction_payload(result), allow_nan=False)


def test_same_partial_cohort_still_does_not_produce_a_full_portfolio_interaction():
    _, jobs, options = experiment("stock_priority")
    result = compare_event_interactions(
        jobs,
        ScenarioEvent("rate_factor", "Z2", 2),
        ScenarioEvent("rate_factor", "Z3", 2),
        **options,
    )
    assert all(not row["comparable"] and row["interaction"] is None for row in result.metrics)


def test_interaction_outside_epsilon_is_not_interpreted_as_feasible():
    _, jobs, options = experiment("interaction")
    options.update(objective="waste", epsilon_min=0)
    result = compare_event_interactions(
        jobs,
        ScenarioEvent("rate_factor", "Z2", 2),
        ScenarioEvent("rate_factor", "Z3", 2),
        **options,
    )
    assert all(not row["comparable"] and row["interaction"] is None for row in result.metrics)
