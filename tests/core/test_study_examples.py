"""Regression values for the synthetic exercises and printed decision trees."""

from pathlib import Path

import pytest

from AOA.core.engineering_study import load_study, run_study
from AOA.core.esm_project import evaluate_esm_methods, load_esm_jobs
from AOA.core.experiment_comparison import compare_example
from AOA.gui.study_report import case_numbers
from AOA.gui.study_trees import delivery_branches, search_views

DATA = Path("data/esm/experiments")
ROOT = Path("examples/badanie_AOA")


def results(name, methods, **options):
    jobs = load_esm_jobs(DATA / (name + ".csv"))
    rows = evaluate_esm_methods(
        jobs, methods, n_machines=len(jobs[0].machine_times) or 1, **options
    )
    return {r["method"]: r for r in rows}


def test_most_first_plan_is_improved_on_three_machines():
    r = results("most_3m", ["MOPT", "MOST", "MT", "MO", "MZO"])
    assert [r[k]["sto"] for k in ("MOPT", "MOST", "MT", "MO", "MZO")] == [12, 12, 27, 15, 19]
    assert r["MOST"]["initial_objective"] == 18
    assert r["MOPT"]["scheduled_order"] == r["MOST"]["scheduled_order"]
    study = load_study(ROOT / "MOST_3M.aoa")
    views = list(search_views(study, {"variant": 0}))
    assert [v.method for v in views] == ["MOPT", "MOST"]
    for view in views:
        nodes = view.nodes
        assert not nodes[0].parent_id
        assert all(n.parent_id in {p.node_id for p in nodes} for n in nodes[1:])
        assert any(n.chosen and n.leaf and n.score == 12 for n in nodes)
        assert any(not n.chosen for n in nodes)
    assert len(views[1].nodes) == 12


@pytest.mark.parametrize(
    "epsilon,count,sto", [(0, 5, 0), (1, 5, 0), (2, 4, 2), (9, 4, 2), (10, 3, 10)]
)
def test_two_thresholds(epsilon, count, sto):
    r = results("two_thresholds", ["MOPT"], objective="waste", epsilon_min=epsilon)["MOPT"]
    assert (r["sheets_used"], r["sto"], r["sheet_waste_pct"]) == (count, sto, 100 * count - 290)


def test_different_penalty_and_waste_objectives():
    for obj, expected in [("sto", (10, 100)), ("cost", (23, 19))]:
        for r in results("grace", ["MOPT", "MOST"], objective=obj).values():
            assert (r["sto"], r["total_tardiness_cost"]) == expected
    r = results("eco_tie", ["MT", "MO", "MZO", "ECO_WASTE"])
    assert all(v["sto"] == 0 for v in r.values())
    assert [r[k]["total_waste_kg"] for k in ("MT", "MO", "MZO", "ECO_WASTE")] == pytest.approx(
        [9, 7, 5, 3]
    )


def test_lot_correlation_exact_expectations_and_report_selection():
    st = load_study(ROOT / "Dostawy_wspolne.aoa")
    assert st.variants[0].blocked == ["Z2", "Z3"]
    expected = {"Wspólna": (2, 13.5, 10), "Rozdzielone": (4, 15.75, 9)}
    for v in st.variants[1:]:
        cases = delivery_branches(v, st.config, "MOPT")
        n, fixed, adaptive = expected[v.name]
        assert len(cases) == n
        assert sum(p for _, p, _ in cases) == 1
        assert [sum(p * sto[a] for _, p, sto in cases) for a in range(2)] == [fixed, adaptive]
    path = ROOT / "Dostawa_X2.aoa"
    st = load_study(path)
    rows = run_study(path)
    focus = next(
        r
        for r in rows
        if r["method"] == "MOPT"
        and r["adaptive"]
        and r["probability"] == 0.5
        and r["supplier"] == "Ekonomiczny"
    )
    assert (focus["improvement_trial"], focus["deterioration_trial"]) == (16, 25)
    cases = case_numbers(st, rows, focus, 25)
    assert {16, 25, 4, 7}.issubset(cases)
    assert all(1 <= n <= st.config.trials for n in cases)


@pytest.mark.parametrize(
    "filename,sto",
    [
        ("06_remis", [9, 9]),
        ("07_najkrotsze", [23, 9, 16, 5]),
        ("08_trzeci_etap", [0, 18]),
        ("09_czekanie/09_czekanie", [6, 0]),
        ("10_dostawcy/10_dostawcy", [20, 0, 10]),
        ("11_zapas_czasu", [0, 0, 3]),
        ("12_minuta_awarii", [27, 46, 42, 50, 46]),
        ("13_arkusze_kary", [1, 1, 8, 8]),
        ("15_przezbrojenia/15_przezbrojenia", [29, 4]),
    ],
)
def test_experiment_comparison(filename, sto):
    plans = compare_example(DATA / (filename + ".csv"))
    assert [r.run["sto"] for r in plans] == sto
    for r in plans:
        assert len(r.run["steps"]) == len(r.run["order"]) * r.machines
        assert r.run["cost"] == r.purchase + r.run["penalty"]
    if filename.startswith("06"):
        assert all(
            a != b for a, b in zip(plans[0].run["order"], plans[1].run["order"], strict=True)
        )
    if filename.startswith("09"):
        assert [min(r.run["first"].values()) for r in plans] == [0, 2]
    if filename.startswith("10"):
        assert [r.run["cost"] for r in plans] == [160, 17, 83]
    if filename.startswith("11"):
        assert [r.run["end"] for r in plans] == [22, 22, 23]
    if filename.startswith("12"):
        assert all(r.run["order"][0] == "Z3" for r in plans)
        assert plans[2].run["order"] != plans[4].run["order"]
    if filename.startswith("13"):
        assert [(r.run["sheets_used"], r.run["cost"]) for r in plans] == [
            (3, 4),
            (3, 4),
            (2, 32),
            (2, 32),
        ]
    if filename.startswith("15"):
        assert [r.setup for r in plans] == [22, 5]


def test_robust_reverses_ranking_on_common_calendars():
    path = ROOT / "Robust_14.aoa"
    study = load_study(path)
    assert study.config.trials == 200 and not study.config.adaptive
    plans = results("14_robust", ["MOPT", "ROBUST_MC"])
    for method in plans:
        assert study.variants[0].plans[method] == plans[method]["scheduled_order"]
    means = {(r["method"], r["probability"]): r["sto"] for r in run_study(path)}
    assert means["MOPT", 0] == 531 < means["ROBUST_MC", 0] == 554
    assert means["ROBUST_MC", 1] < means["MOPT", 1]
