from __future__ import annotations

import json
import shutil
from collections import defaultdict
from itertools import permutations
from pathlib import Path

import pandas as pd
import pytest

from AOA.core.engineering_components import component_queue_state, component_sources_json
from AOA.core.esm_project import evaluate_esm_methods, load_esm_jobs, prepare_esm_flow_jobs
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
        if area > reserve + 1e-9:
            sheets += 1
            reserve = 100.0
        reserve -= area
        used += area
    return sto, cost, 100 * sheets - used, ends[-1]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_all_cases_against_independent_complete_search(case):
    path = ROOT / case["file"]
    before = {p: p.read_bytes() for p in path.parent.glob("*.csv")}
    jobs = load_esm_jobs(path)
    state = component_queue_state(jobs)
    assert 3 <= len(jobs) <= 5 and case["machines"] in (1, 2) and state.verified
    active = prepare_esm_flow_jobs(
        [j for j in jobs if j.job_id in state.admitted], n_machines=case["machines"]
    )
    scores = [independent(order, case["machines"]) for order in permutations(active)]
    minimum = min(r[0] for r in scores)
    for objective in ("sto", "cost", "waste"):
        results = evaluate_esm_methods(
            jobs,
            ["MT", "MO", "MZO", "MOPT", "ECO_WASTE", "COMPONENT_READY_EDD"],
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
            "file" if case["machines"] == 2 else "total",
            "test",
            objective=objective,
        )
        assert len(component_rows(results, context)) == len(jobs)
        ops = operation_rows([mopt], context)
        assert sum(r["zaplanowane"] == "nie" for r in ops) == len(state.blocked)
        assert all(r["status_dopuszczonej_czesci"] for r in comparison_rows(results, context))
    assert {p: p.read_bytes() for p in before} == before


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
