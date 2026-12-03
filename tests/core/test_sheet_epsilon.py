from __future__ import annotations

import random
from dataclasses import replace
from itertools import permutations

import pandas as pd
import pytest

from AOA.core.esm_project import (
    build_mopt_solution_tree,
    dataframe_to_esm_jobs,
    evaluate_esm_methods,
    load_esm_jobs,
)
from AOA.core.flowshop import FlowShopJob, flowshop_key
from AOA.core.sheet_epsilon import evaluate_sheet_methods
from AOA.core.sheet_waste import evaluate_sheet_usage
from AOA.gui.engineering_exports import EngineeringContext, comparison_rows, operation_rows

SOURCE = "data/esm/article/mper_2014_sheet_waste.csv"


def independent(order, machines):
    ends = [0.0] * machines
    sto = 0.0
    reserve = 0.0
    sheets = 0
    used = 0.0
    previous = None
    for job in order:
        material = previous is not None and previous.material != job.material
        shape = previous is not None and previous.shape != job.shape
        factor = 1.2 if material and shape else 1 if material else 0.45 if shape else 0
        setups = job.machine_setup_times or (job.setup_time,) * machines
        upstream = job.components_ready_h
        for stage in range(machines):
            ends[stage] = (
                max(ends[stage], upstream) + factor * setups[stage] + job.machine_times[stage]
            )
            upstream = ends[stage]
        sto += max(0, ends[-1] - job.deadline)
        if job.sheet_area_pct > reserve + 1e-9:
            sheets += 1
            reserve = 100
        reserve -= job.sheet_area_pct
        used += job.sheet_area_pct
        previous = job
    return sto, 100 * sheets - used, ends[-1], sheets


def test_all_twenty_four_orders_and_the_three_epsilon_candidates():
    from AOA.core.esm_project import prepare_esm_flow_jobs

    jobs = prepare_esm_flow_jobs(load_esm_jobs(SOURCE), n_machines=1)
    assert [getattr(j, "sheet_area_pct", None) for j in jobs] == [50, 40, 20, 70]
    rows = [(independent(order, 1), tuple(j.job_id for j in order)) for order in permutations(jobs)]
    assert len(rows) == 24
    assert min(score[0] for score, _ in rows) == 80
    eligible = {order: score[:2] for score, order in rows if score[0] <= 90}
    assert eligible == {
        ("Z2", "Z4", "Z1", "Z3"): (80, 120),
        ("Z1", "Z2", "Z4", "Z3"): (90, 20),
        ("Z2", "Z1", "Z4", "Z3"): (90, 20),
    }


@pytest.mark.parametrize(
    ("order", "sto", "waste", "sheets"),
    [
        ((1, 3, 2, 0), 100, 120, 3),
        ((1, 3, 0, 2), 80, 120, 3),
        ((0, 1, 3, 2), 90, 20, 2),
        ((1, 0, 3, 2), 90, 20, 2),
    ],
)
def test_all_four_published_sequences(order, sto, waste, sheets):
    jobs = load_esm_jobs(SOURCE)
    from AOA.core.esm_project import prepare_esm_flow_jobs

    jobs = prepare_esm_flow_jobs(jobs, n_machines=1)
    assert independent([jobs[i] for i in order], 1) == (sto, waste, 180, sheets)
    usage = evaluate_sheet_usage([jobs[i].sheet_area_pct for i in order])
    assert (usage.waste_pct, usage.sheets) == (waste, sheets)
    assert sum(r["sheet_discarded_pct"] for r in usage.assignments) == waste


@pytest.mark.parametrize(
    ("epsilon", "sto", "waste", "sheets"), [(0, 80, 120, 3), (9.99, 80, 120, 3), (10, 90, 20, 2)]
)
def test_existing_waste_mode_reproduces_paper(epsilon, sto, waste, sheets):
    results = evaluate_esm_methods(
        load_esm_jobs(SOURCE),
        ["MT", "MO", "MZO", "MOPT", "ECO_WASTE", "COMPONENT_READY_EDD"],
        objective="waste",
        epsilon_min=epsilon,
    )
    mopt = next(r for r in results if r["method"] == "MOPT")
    assert (mopt["sto"], mopt["sheet_waste_pct"], mopt["sheets_used"]) == (sto, waste, sheets)
    assert mopt["minimum_sto_min"] == 80 and mopt["sto_limit_min"] == 80 + epsilon
    assert mopt["optimality_status"] == "OPTIMAL_CONFIRMED"
    assert mopt["flowshop_solution"].confirmed
    assert all(
        r["optimality_status"] == "OUTSIDE_STO_LIMIT" for r in results if r["sto"] > 80 + epsilon
    )
    if epsilon == 10:
        best = {tuple(r["order"]) for r in mopt["epsilon_candidates"] if r["sheet_waste_pct"] == 20}
        assert best == {("Z1", "Z2", "Z4", "Z3"), ("Z2", "Z1", "Z4", "Z3")}
    tree = build_mopt_solution_tree(
        list(mopt["flowshop_solution"].source_jobs), solution=mopt["flowshop_solution"]
    )
    assert "Odpad [% arkusza]" in tree[0].details and f"ε={epsilon:g}" in tree[0].details
    assert len([n for n in tree if n.chosen and n.parent_id]) == 3
    if epsilon == 10:
        leaves = [node for node in tree if node.leaf]
        assert [node.node_id for node in leaves] == ["B4", "B7", "B9", "B10"]
        assert sum("Arkusze=2, odpad=20%" in node.details for node in leaves) == 2
    context = EngineeringContext(SOURCE, 1, "total", "test", objective="waste", epsilon_min=epsilon)
    rows = comparison_rows(results, context)
    assert all(r["epsilon_min"] == epsilon and r["minimum_sto_min"] == 80 for r in rows)
    ops = operation_rows([mopt], context)
    assert sum(row["odpad_arkusza_pct"] or 0 for row in ops) == waste


@pytest.mark.parametrize("machines", [1, 2, 3, 8])
@pytest.mark.parametrize("seed", range(4))
def test_small_instances_against_all_permutations(machines, seed):
    rng = random.Random(seed)
    jobs = [
        FlowShopJob(
            str(i),
            1,
            rng.randint(5, 45),
            machine_times=tuple(rng.randint(1, 7) for _ in range(machines)),
            sheet_area_pct=rng.choice([20, 30, 40, 50, 70]),
            components_ready_h=rng.randint(0, 6),
            shape=rng.choice(["a", "b"]),
            machine_setup_times=(2,) * machines,
        )
        for i in range(5)
    ]
    scores = [independent(order, machines) for order in permutations(jobs)]
    minimum = min(r[0] for r in scores)
    epsilon = 5
    expected = min((w, s, c) for s, w, c, _ in scores if s <= minimum + epsilon)
    result = evaluate_sheet_methods(jobs, ["MOPT"], n_machines=machines, epsilon_min=epsilon)[0]
    assert result["minimum_sto_min"] == minimum
    assert (result["sheet_waste_pct"], result["sto"], result["completion_total"]) == expected
    assert result["flowshop_solution"].confirmed
    assert flowshop_key(result)[1] is False


@pytest.mark.parametrize(
    "areas,expected",
    [
        ([], (0, 0)),
        ([100], (1, 0)),
        ([50, 50], (1, 0)),
        ([60, 50], (2, 90)),
        ([40, 70, 50, 20], (3, 120)),
        ([50, 40, 70, 20], (2, 20)),
    ],
)
def test_next_fit_and_final_sheet_reserve(areas, expected):
    usage = evaluate_sheet_usage(areas)
    assert (usage.sheets, usage.waste_pct) == expected


@pytest.mark.parametrize("bad", [0, -1, 101, float("nan"), float("inf"), True])
def test_invalid_sheet_areas(bad):
    with pytest.raises(ValueError):
        evaluate_sheet_usage([bad])


@pytest.mark.parametrize("bad", [-1, float("nan"), float("inf"), True])
def test_invalid_epsilon(bad):
    with pytest.raises(ValueError, match="ε"):
        evaluate_esm_methods(load_esm_jobs(SOURCE), ["MOPT"], objective="waste", epsilon_min=bad)


def test_missing_or_malformed_area_is_not_silently_replaced_by_kg():
    with pytest.raises(ValueError, match="powierzchnia"):
        evaluate_esm_methods(load_esm_jobs("data/esm/esm_jobs.csv"), ["MOPT"], objective="waste")
    for bad in ["", 0, -1, 101, "NaN", "inf"]:
        frame = pd.DataFrame(
            {
                "zlecenie": ["A"],
                "czas_obrobki_min": [1],
                "termin_min": [2],
                "powierzchnia_arkusza_pct": [bad],
            }
        )
        with pytest.raises(ValueError, match="Wiersz 2"):
            dataframe_to_esm_jobs(frame)


def test_unconfirmed_sto_and_limited_second_phase_are_honest():
    jobs = load_esm_jobs(SOURCE)
    with pytest.raises(ValueError, match="Nie potwierdzono"):
        evaluate_esm_methods(jobs, ["MOPT"], objective="waste", max_states=0)
    # Exactly the first phase's state budget leaves no second-phase search.
    from AOA.core.esm_project import prepare_esm_flow_jobs
    from AOA.core.flowshop import solve_flowshop

    prepared = prepare_esm_flow_jobs(jobs, n_machines=1)
    budget = solve_flowshop(prepared, n_machines=1).visited
    result = evaluate_esm_methods(jobs, ["MOPT"], objective="waste", max_states=budget)[0]
    assert not result["flowshop_solution"].confirmed and result["within_sto_limit"]
    assert result["optimality_status"] == "BEST_KNOWN"
    assert len(result["flowshop_solution"].trace) >= 5


def test_incompatible_or_partial_plan_and_robust_are_rejected():
    jobs = load_esm_jobs(SOURCE)
    for changed in [
        replace(jobs[0], stock_status="UNSCHEDULABLE"),
        replace(jobs[0], material="other"),
    ]:
        with pytest.raises(ValueError):
            evaluate_esm_methods([changed, *jobs[1:]], ["MOPT"], objective="waste")
    with pytest.raises(ValueError, match="Robust"):
        evaluate_esm_methods(jobs, ["ROBUST_MC"], objective="waste")


def test_previous_sto_and_cost_behaviour_and_source_data_are_preserved():
    from pathlib import Path

    before = Path(SOURCE).read_bytes()
    jobs = load_esm_jobs(SOURCE)
    for objective in ["sto", "cost"]:
        result = evaluate_esm_methods(jobs, ["MOPT"], objective=objective)[0]
        assert result["sto"] == 80 and result["total_tardiness_cost"] == 80
    assert Path(SOURCE).read_bytes() == before
