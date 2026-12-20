from __future__ import annotations

import json
import shutil
from collections import defaultdict
from itertools import permutations
from pathlib import Path

import pandas as pd
import pytest

from AOA.core.engineering_components import component_queue_state, component_sources_json
from AOA.core.esm_project import (
    esm_method_warnings,
    evaluate_esm_methods,
    load_esm_jobs,
    prepare_esm_flow_jobs,
)
from AOA.gui.engineering_exports import (
    EngineeringContext,
    comparison_rows,
    component_rows,
    operation_rows,
    write_csv,
)

ROOT = Path("data/esm/two_stage")
CASES = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))


def independent(order, machines):
    ends = [0.0] * machines
    sto = cost = 0.0
    sheets = 0
    reserve = 0.0
    used = 0.0
    for job in order:
        upstream = job.components_ready_h
        for stage in range(machines):
            ends[stage] = max(ends[stage], upstream) + job.machine_times[stage]
            upstream = ends[stage]
        sto += max(0, upstream - job.deadline)
        cost += getattr(job, "tardiness_cost_per_min", 1) * max(
            0, upstream - job.deadline - getattr(job, "allowed_tardiness_min", 0)
        )
        area = job.sheet_area_pct
        if area + job.sheet_loss_pct > reserve + 1e-9:
            sheets += 1
            reserve = 100.0
        reserve -= area + job.sheet_loss_pct
        used += area
    return sto, cost, 100 * sheets - used, ends[-1]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_all_cases_against_independent_complete_search(case):
    path = ROOT / case["file"]
    before = {p: p.read_bytes() for p in path.parent.glob("*.csv")}
    jobs = load_esm_jobs(path)
    state = component_queue_state(jobs)
    assert 3 <= len(jobs) <= 5 and case["machines"] in (1, 2, 3) and state.verified
    if not state.admitted:
        assert case["id"] == "19_empty"
        for objective in ("sto", "cost", "waste"):
            results = evaluate_esm_methods(
                jobs, ["MOPT", "COMPONENT_READY_EDD", "ECO_WASTE"], objective=objective
            )
            for result in results:
                assert result["blocked_jobs"] == ["Z1", "Z2", "Z3"]
                assert result["admitted_optimality_status"] == "NO_ADMITTED_JOBS"
                assert not result["steps"] and not result["scheduled_order"]
        return
    active = prepare_esm_flow_jobs(
        [j for j in jobs if j.job_id in state.admitted], n_machines=case["machines"]
    )
    scores = [independent(order, case["machines"]) for order in permutations(active)]
    by_id = {j.job_id: j for j in active}
    minimum = min(r[0] for r in scores)
    for objective in ("sto", "cost", "waste"):
        methods = ["MT", "MO", "MZO", "MOPT", "ECO_WASTE", "COMPONENT_READY_EDD"]
        if objective != "waste" and all(j.components_ready_h == 0 for j in active):
            methods.append("MOST")
        else:
            with pytest.raises(ValueError, match="MOST"):
                evaluate_esm_methods(
                    jobs, ["MOST"], n_machines=case["machines"], objective=objective
                )
        results = evaluate_esm_methods(
            jobs,
            methods,
            n_machines=case["machines"],
            objective=objective,
        )
        mopt = next(r for r in results if r["method"] == "MOPT")
        expected = (
            min(r[0] for r in scores)
            if objective == "sto"
            else min(r[1] for r in scores)
            if objective == "cost"
            else min(r[2] for r in scores if r[0] <= minimum + 10)
        )
        actual = (
            mopt["sto"]
            if objective == "sto"
            else mopt["total_tardiness_cost"]
            if objective == "cost"
            else mopt["sheet_waste_pct"]
        )
        assert actual == expected
        assert mopt["flowshop_solution"].confirmed
        for result in results:
            order = [by_id[name] for name in result["scheduled_order"]]
            assert len(order) == len(active)
            assert independent(order, case["machines"]) == pytest.approx(
                (
                    result["sto"],
                    result["total_tardiness_cost"],
                    result["sheet_waste_pct"],
                    result["completion_total"],
                )
            )
            if result["method"] == "MOST":
                assert result["sto" if objective == "sto" else "total_tardiness_cost"] == expected
            if objective == "waste":
                assert result["within_sto_limit"] == (result["sto"] <= minimum + 10)
                if result["method"] in {"ECO_WASTE", "COMPONENT_READY_EDD"}:
                    assert result["within_sto_limit"]
            assert sum("sheet_number" in step for step in result["steps"]) == len(active)
            assert result["component_queue"] == list(state.rows)
            assert set(result["scheduled_order"]) == set(state.admitted)
            assert result["blocked_jobs"] == list(state.blocked)
            assert result["unscheduled_count"] == len(state.blocked)
            if state.blocked:
                assert result["optimality_status"] == "PARTIAL_PLAN"
            for step in result["steps"]:
                assert step["start_time"] >= step["components_ready_min"]
        context = EngineeringContext(
            str(path),
            case["machines"],
            "file" if case["machines"] > 1 else "total",
            "test",
            objective=objective,
        )
        assert len(component_rows(results, context)) == len(jobs)
        ops = operation_rows([mopt], context)
        assert sum(r["zaplanowane"] == "nie" for r in ops) == len(state.blocked)
        assert all(r["status_dopuszczonej_czesci"] for r in comparison_rows(results, context))
    assert {p: p.read_bytes() for p in before} == before


@pytest.mark.parametrize(
    "case, machines, goal, value, order",
    [
        ("06_line_m2", 2, "sto", 7, "1234"),
        ("06_line_m2", 2, "cost", 7, "1234"),
        ("07_line_m3", 3, "sto", 30, "1432"),
        ("07_line_m3", 3, "cost", 49, "2143"),
    ],
)
def test_ready_lines_match_most_and_mopt(case, machines, goal, value, order):
    jobs = load_esm_jobs(ROOT / case / f"{case}.csv")
    results = evaluate_esm_methods(jobs, ["MOST", "MOPT"], n_machines=machines, objective=goal)
    for result in results:
        assert result["optimality_status"] == "OPTIMAL_CONFIRMED"
        assert result["scheduled_order"] == [f"Z{i}" for i in order]
        assert result["sto" if goal == "sto" else "total_tardiness_cost"] == value
    solution = next(r["flowshop_solution"] for r in results if r["method"] == "MOST")
    # Check each pruned suffix against every possible continuation, including
    # the effect of waiting for M2 and M3. The final minimum alone can hide a bad cut.
    metric = 0 if goal == "sto" else 1
    for path, state in solution.trace.items():
        for index, (bound, limit) in state["cuts"].items():
            suffix = [solution.source_jobs[i] for i in reversed((*path, index))]
            rest = [job for job in solution.source_jobs if job not in suffix]
            exact = min(independent((*p, *suffix), machines)[metric] for p in permutations(rest))
            assert limit <= bound <= exact


def test_split_delivery_and_missing_part_change_admission_before_scheduling():
    full = load_esm_jobs(ROOT / "08_split_delivery/08_split_delivery.csv")
    missing = load_esm_jobs(ROOT / "09_missing_x/09_missing_x.csv")
    delivered = component_queue_state(full)
    blocked = component_queue_state(missing)
    assert [r["ready_min"] for r in delivered.rows] == [16, 8, 8, 8]
    assert [r["lot_id"] for r in delivered.rows[0]["reservations"]] == ["START", "PART2", "EXTRA"]
    assert [r["ready_min"] for r in blocked.rows] == [None, 0, 8, 8]
    assert blocked.rows[0]["reservations"] == []
    assert blocked.rows[1]["reservations"][0]["lot_id"] == "START"
    for jobs in (full, missing):
        with pytest.raises(ValueError, match="MOST wymaga"):
            evaluate_esm_methods(jobs, ["MOST"], n_machines=3)


def test_fifo_shared_stock_and_no_partial_reservation():
    jobs = load_esm_jobs(ROOT / "04_shared/04_shared.csv")
    assert [(j.job_id, j.stock_status, j.components_ready_h) for j in jobs] == [
        ("Z1", "READY", 0),
        ("Z2", "WAITING_COMPONENTS", 20),
        ("Z3", "WAITING_COMPONENTS", 20),
        ("Z4", "UNSCHEDULABLE", 0),
    ]
    used: dict[str, float] = defaultdict(float)
    for row in component_queue_state(jobs).rows:
        for allocation in row["reservations"]:
            used[allocation["lot_id"]] += allocation["quantity"]
    assert dict(used) == {"NOW": 2, "DELIVERY": 3}
    missing = load_esm_jobs(ROOT / "03_missing/03_missing.csv")
    assert component_queue_state(missing).rows[2]["reservations"] == []
    assert missing[-1].stock_status == "READY"


def copy_case(tmp_path, identifier="02_delivery"):
    target = tmp_path / identifier
    shutil.copytree(ROOT / identifier, target)
    return target / f"{identifier}.csv"


def test_missing_both_stock_files_cannot_silently_admit_orders(tmp_path):
    source = ROOT / "09_missing_x/09_missing_x.csv"
    path = tmp_path / source.name
    shutil.copyfile(source, path)
    with pytest.raises(ValueError, match="bom.csv i inventory.csv"):
        load_esm_jobs(path)


def test_stock_verification_precedes_ready_edd_and_overrides_declared_availability(tmp_path):
    path = copy_case(tmp_path, "09_missing_x")
    frame = pd.read_csv(path)
    frame["stock_status"] = "READY"
    frame["components_ready_min"] = 0
    frame.to_csv(path, index=False)
    jobs = load_esm_jobs(path)
    result = evaluate_esm_methods(jobs, ["COMPONENT_READY_EDD"], n_machines=3, objective="waste")[0]
    assert result["blocked_jobs"] == ["Z1"]
    assert result["component_queue"][0]["reservations"] == []
    assert result["component_queue"][1]["reservations"][0]["lot_id"] == "START"
    assert result["heuristic_seed"] == ["Z2", "Z3", "Z4"]
    assert result["sheet_waste_pct"] == 50


def test_ready_edd_rechecks_deliveries_at_m1_release_and_separates_waste_units(tmp_path):
    path = copy_case(tmp_path)
    inv = pd.read_csv(path.with_name("inventory.csv"))
    inv.loc[1, "available_at_min"] = 5
    inv.to_csv(path.with_name("inventory.csv"), index=False)
    frame = pd.read_csv(path)
    frame["strata_procesu_arkusza_pct"] = [2, 0, 0]
    frame["odpad_kg"] = [1, 2, 3]
    frame.to_csv(path, index=False)
    jobs = load_esm_jobs(path)
    methods = ["COMPONENT_READY_EDD", "ECO_WASTE", "MOPT"]
    results = evaluate_esm_methods(jobs, methods, objective="waste", epsilon_min=0)
    ready = next(r for r in results if r["method"] == "COMPONENT_READY_EDD")
    # Z2 arrives while Z1 is processed. At minute 6 its deadline precedes Z3's.
    assert ready["heuristic_seed"] == ["Z1", "Z2", "Z3"]
    for r in results:
        assert r["within_sto_limit"]
        assert r["total_waste_kg"] == 6
        assert r["sheet_waste_pct"] == 60
        assert r["sheet_process_loss_pct"] == 2
        assert r["sheet_unused_pct"] == 58
        assert sum(s["sheet_discarded_pct"] for s in r["steps"]) == 58
    frame.loc[0, "strata_procesu_arkusza_pct"] = 41
    frame.to_csv(path, index=False)
    with pytest.raises(ValueError, match="100%"):
        load_esm_jobs(path)


def test_reservations_in_edd_order_and_sheet_limit_change_the_solution():
    path = ROOT / "01_complete/01_complete.csv"
    jobs = load_esm_jobs(path)
    active = prepare_esm_flow_jobs(jobs, n_machines=1)
    assert not any("nie zalezy" in s for s in esm_method_warnings(active, ["ECO_WASTE"]))
    ctx = EngineeringContext(str(path), 1, "total", "test", objective="waste")
    for epsilon, expected in [(0, 120), (10, 20)]:
        results = evaluate_esm_methods(jobs, ["MOPT"], objective="waste", epsilon_min=epsilon)
        assert results[0]["sheet_waste_pct"] == expected
        assert [row["zlecenie"] for row in component_rows(results, ctx)] == ["Z2", "Z4", "Z3", "Z1"]


@pytest.mark.parametrize(
    "what",
    [
        "unknown_product",
        "negative",
        "nan",
        "infinity",
        "duplicate_lot",
        "duplicate_bom",
        "missing_file",
        "empty_bom",
        "invalid_unit_pair",
    ],
)
def test_strict_inputs_fail_loud(tmp_path, what):
    path = copy_case(tmp_path)
    bom = pd.read_csv(path.with_name("bom.csv"))
    inv = pd.read_csv(path.with_name("inventory.csv"))
    if what == "unknown_product":
        bom["produkt_id"] = "OTHER"
    elif what in ("negative", "nan", "infinity"):
        inv["quantity"] = inv["quantity"].astype(float)
        inv.loc[0, "quantity"] = {"negative": -1, "nan": float("nan"), "infinity": float("inf")}[
            what
        ]
    elif what == "duplicate_lot":
        inv["lot_id"] = "same"
    elif what == "duplicate_bom":
        bom = pd.concat([bom, bom.iloc[:1]], ignore_index=True)
    elif what == "empty_bom":
        bom = bom.iloc[:0]
    elif what == "invalid_unit_pair":
        inv["available_at_h"] = 1
    elif what == "missing_file":
        path.with_name("bom.csv").unlink()
        with pytest.raises(ValueError):
            load_esm_jobs(path)
        return
    bom.to_csv(path.with_name("bom.csv"), index=False)
    inv.to_csv(path.with_name("inventory.csv"), index=False)
    with pytest.raises(ValueError):
        load_esm_jobs(path)


def test_hour_adapter_preserves_exact_minutes_and_fingerprints(tmp_path):
    path = copy_case(tmp_path)
    inv = pd.read_csv(path.with_name("inventory.csv"))
    inv["available_at_h"] = inv.pop("available_at_min") / 60
    inv.loc[1, "available_at_h"] = 1 / 60
    inv.to_csv(path.with_name("inventory.csv"), index=False)
    first = component_sources_json(path)
    jobs = load_esm_jobs(path)
    assert jobs[1].components_ready_h == pytest.approx(1, abs=1e-12)
    inv.loc[1, "available_at_h"] = 2 / 60
    inv.to_csv(path.with_name("inventory.csv"), index=False)
    assert first != component_sources_json(path)
    assert load_esm_jobs(path)[1].components_ready_h == pytest.approx(2, abs=1e-12)


def test_all_blocked_is_an_explicit_partial_plan(tmp_path):
    path = copy_case(tmp_path)
    inv = pd.read_csv(path.with_name("inventory.csv"))
    inv["quantity"] = 0
    inv.to_csv(path.with_name("inventory.csv"), index=False)
    jobs = load_esm_jobs(path)
    for objective in ("sto", "cost", "waste"):
        results = evaluate_esm_methods(jobs, ["MOPT", "COMPONENT_READY_EDD"], objective=objective)
        for result in results:
            assert (
                result["optimality_status"] == "PARTIAL_PLAN" and result["unscheduled_count"] == 3
            )
            assert result["steps"] == [] and result["scheduled_order"] == []
        rows = operation_rows(
            results, EngineeringContext(str(path), 1, "total", "test", objective=objective)
        )
        assert len(rows) == 6 and all(r["zaplanowane"] == "nie" for r in rows)


def test_export_cannot_overwrite_any_input(tmp_path):
    path = copy_case(tmp_path)
    for target in [path, path.with_name("bom.csv"), path.with_name("inventory.csv")]:
        before = target.read_bytes()
        with pytest.raises(ValueError):
            write_csv(target, [{"a": 1}], source_path=str(path))
        assert target.read_bytes() == before


def test_old_paper_cases_are_declared_not_falsely_verified():
    jobs = load_esm_jobs("data/esm/esm_jobs.csv")
    state = component_queue_state(jobs)
    assert not state.verified and all(not row["verified"] for row in state.rows)
    assert evaluate_esm_methods(jobs, ["MOPT"])[0]["sto"] == 80
