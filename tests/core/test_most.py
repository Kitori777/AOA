from itertools import permutations
from pathlib import Path
from random import Random

import pytest

from AOA.core.esm_project import (
    build_mopt_solution_tree,
    build_most_solution_tree,
    evaluate_esm_methods,
    load_esm_jobs,
)
from AOA.core.flowshop import FlowShopJob, evaluate_flowshop, flowshop_key
from AOA.core.most import solve_most
from AOA.gui.engineering_exports import EngineeringContext, comparison_rows


@pytest.mark.parametrize(("example", "optimum"), [(1, 11), (2, 80), (3, 25), (4, 160)])
@pytest.mark.parametrize("objective", ["sto", "cost"])
def test_dylewski_handwritten_examples(example, optimum, objective):
    source = Path("data/esm/article/dylewski") / f"Dylewski_1M_Przyklad_{example}.csv"
    jobs = load_esm_jobs(source)
    results = evaluate_esm_methods(jobs, ["MOPT", "MOST"], objective=objective)
    prepared = results[0]["flowshop_solution"].source_jobs
    metric = "total_tardiness_cost" if objective == "cost" else "sto"
    exact = min(
        evaluate_flowshop(order, n_machines=1, objective=objective)[metric]
        for order in permutations(prepared)
    )
    assert exact == optimum
    assert {result["method"] for result in results} == {"MOPT", "MOST"}
    for result in results:
        assert result[metric] == optimum
        assert result["optimality_status"] == "OPTIMAL_CONFIRMED"


@pytest.mark.parametrize("objective", ["cost", "sto"])
def test_most_art3_w1_preserves_first_descent_before_improvement(objective):
    path = next(Path("data/esm/article").rglob("*ART3_Przyklad_2_W1_koszt_160.csv"))
    result = evaluate_esm_methods(load_esm_jobs(path), ["MOST"], objective=objective)[0]
    solution = result["flowshop_solution"]
    nodes = build_most_solution_tree(solution)
    assert [(n.node_id, n.parent_id, n.edge_label) for n in nodes[:5]] == [
        ("B1", "", ""),
        ("B2", "B1", "Z5"),
        ("B3", "B2", "Z4"),
        ("B4", "B3", "Z2"),
        ("B5", "B4", "Z3"),
    ]
    assert [(row.index, row.priority) for row in solution.trace[4, 3]["candidates"]] == [
        (1, 50),
        (2, 60),
        (0, 70),
    ]
    assert "Z2" not in nodes[2].cut_orders
    assert nodes[4].leaf and nodes[4].score == result["initial_objective"] == 170
    assert nodes[5].parent_id == "B3" and nodes[5].edge_label == "Z3"
    assert nodes[6].chosen and nodes[6].leaf and nodes[6].score == 160
    assert solution.confirmed and result["scheduled_order"] == ["Z1", "Z2", "Z3", "Z4", "Z5"]
    assert all(n.node_id.startswith("B") for n in nodes)


@pytest.mark.parametrize("detailed", [False, True])
def test_most_w1_expands_the_partial_score_before_checking_the_next_job(detailed):
    path = next(Path("data/esm/article").rglob("*ART3_Przyklad_2_W1_koszt_160.csv"))
    result = evaluate_esm_methods(load_esm_jobs(path), ["MOST"], objective="cost")[0]
    solution = result["flowshop_solution"]
    nodes = build_most_solution_tree(solution, show_cut_blocks=detailed)
    assert solution.trace[()]["entry_limit"] == 170
    assert solution.visited == len(nodes) == 13
    assert [n.node_id for n in nodes] == [f"B{i}" for i in range(1, 14)]
    for number, parent, job, score in [(8, 2, "Z2", 160), (9, 2, "Z3", 150), (11, 10, "Z5", 150)]:
        node = nodes[number - 1]
        assert (node.parent_id, node.edge_label, node.score) == (f"B{parent}", job, score)
        assert not node.cut_reason and job not in nodes[parent - 1].cut_orders
        assert not node.leaf and len(node.cut_orders) == 3
    assert solution.trace[4, 2]["cuts"][3] == (180, 160)


@pytest.mark.parametrize("objective", ["sto", "cost"])
def test_most_dylewski_1_keeps_both_tied_plans(objective):
    jobs = load_esm_jobs("data/esm/article/dylewski/Dylewski_1M_Przyklad_1.csv")
    result = evaluate_esm_methods(jobs, ["MOST"], objective=objective)[0]
    nodes = build_most_solution_tree(result["flowshop_solution"])
    assert "Z1" not in nodes[4].cut_orders
    assert (nodes[5].parent_id, nodes[5].edge_label) == ("B5", "Z1")
    assert [(n.node_id, n.score) for n in nodes if n.leaf and n.chosen] == [("B4", 11), ("B6", 11)]
    assert "(Z2, Z1, Z3)" in nodes[3].details
    assert "(Z3, Z1, Z2)" in nodes[5].details


def test_most_dylewski_4_uses_current_limit_when_returning_from_b8():
    jobs = load_esm_jobs("data/esm/article/dylewski/Dylewski_1M_Przyklad_4.csv")
    result = evaluate_esm_methods(jobs, ["MOST"])[0]
    nodes = build_most_solution_tree(result["flowshop_solution"], show_cut_blocks=True)
    assert [n.node_id for n in nodes] == [f"B{i}" for i in range(1, 14)]
    assert nodes[7].chosen and nodes[7].score == 160
    assert nodes[6].cut_orders == ("Z3",)
    assert "Z3 ×  160+10=170 > 160" in nodes[6].details
    for parent in (9, 11):
        assert "Z1" not in nodes[parent - 1].cut_orders
        node = nodes[parent]
        assert (node.parent_id, node.edge_label, node.score) == (f"B{parent}", "Z1", 160)


def test_most_keeps_all_on_time_optima_when_no_better_plan_exists():
    jobs = [FlowShopJob(f"Z{i}", 1, 3, machine_times=(1,)) for i in range(3)]
    result = solve_most(jobs)
    nodes = build_most_solution_tree(result)
    assert result.confirmed and result.leaves == 6
    assert all(n.chosen and not n.cut_orders for n in nodes)


@pytest.mark.parametrize(
    ("stem", "machines", "objective", "count"),
    [
        ("ART3_Przyklad_1_W3_koszt_50", 1, "cost", 4),
        ("06_remis", 1, "sto", 4),
        ("Dylewski_1M_Przyklad_2", 1, "sto", 2),
        ("Dylewski_1M_Przyklad_3", 1, "sto", 2),
        ("esm_paper_04", 2, "sto", 4),
        ("mper_2017_rys_11", 2, "sto", 3),
        ("03_missing", 2, "sto", 4),
        ("DYLEWSKI_Przyklad_3_W2_koszt_183", 2, "cost", 3),
        ("DYLEWSKI_Przyklad_3_W4_koszt_248", 2, "cost", 3),
        ("08_trzeci_etap", 3, "sto", 2),
        ("12_minuta_awarii", 2, "sto", 3),
    ],
)
def test_most_retains_primary_optima_across_examples(stem, machines, objective, count):
    jobs = load_esm_jobs(next(Path("data/esm").rglob(f"{stem}.csv")))
    result = evaluate_esm_methods(jobs, ["MOST"], n_machines=machines, objective=objective)[0]
    solution = result["flowshop_solution"]
    assert solution.confirmed and not result["ties_truncated"]
    assert all(
        round(bound, 9) > limit
        for state in solution.trace.values()
        for bound, limit in state["cuts"].values()
    )
    for detailed in (False, True):
        nodes = build_most_solution_tree(solution, show_cut_blocks=detailed)
        optima = [n for n in nodes if n.leaf and n.chosen]
        assert len(optima) == count
        assert len({n.score for n in optima}) == 1
        assert sum(n.status == "best" for n in optima) == 1
        assert not any(
            n.leaf and not n.chosen and n.score == optima[0].score and not n.cut_reason
            for n in nodes
        )


def test_most_optional_ties_do_not_exhaust_the_budget_before_proving_the_plan():
    jobs = load_esm_jobs("data/esm/article/esm_paper_04.csv")
    result = evaluate_esm_methods(jobs, ["MOST"], n_machines=2, max_states=4)[0]
    assert result["flowshop_solution"].confirmed
    assert result["ties_truncated"] and result["search_states"] == 4
    assert result["sto"] == 0 and result["completion_total"] == 51


def test_most_esm_jobs_orders_by_reserve_but_cuts_by_actual_tardiness():
    jobs = load_esm_jobs("data/esm/esm_jobs.csv")
    results = {r["method"]: r for r in evaluate_esm_methods(jobs, ["MOST", "MOPT"])}
    most = results["MOST"]
    solution = most["flowshop_solution"]
    assert most["optimality_status"] == "OPTIMAL_CONFIRMED"
    assert most["scheduled_order"] == ["Z2", "Z4", "Z1", "Z3"]
    assert most["sto"] == 80
    assert most["search_states"] == 5

    def priorities(path):
        return [
            (row.reserve, row.charge, row.priority)
            for row in sorted(solution.trace[path]["candidates"], key=lambda row: row.index)
        ]

    assert priorities(()) == [(140, 30, 170), (10, 150, 160), (10, 70, 80), (10, 120, 130)]
    assert priorities((2,)) == [(140, 0, 140), (10, 50, 60), (10, 20, 30)]
    assert priorities((2, 0)) == [(10, 40, 50), (10, 10, 20)]
    assert priorities((0,)) == [(10, 140, 150), (10, 60, 70), (10, 110, 120)]
    assert solution.trace[(0,)]["cuts"] == {2: (90, 80), 3: (140, 80), 1: (170, 80)}

    nodes = build_most_solution_tree(solution)
    assert [(n.node_id, n.parent_id, n.edge_label) for n in nodes] == [
        ("B1", "", ""),
        ("B2", "B1", "Z3"),
        ("B3", "B2", "Z1"),
        ("B4", "B3", "Z4"),
        ("B5", "B1", "Z1"),
    ]
    assert [node.node_id for node in nodes if node.leaf] == ["B4"]
    assert nodes[-1].mt_reference and not nodes[-1].chosen
    assert "Z3: 30+60=90>80" in nodes[-1].details
    mopt = results["MOPT"]["flowshop_solution"]
    assert len(build_mopt_solution_tree(list(mopt.source_jobs), solution=mopt)) == 7
    context = EngineeringContext("esm_jobs.csv", 1, "total", "fixture")
    csv = {r["metoda"]: r for r in comparison_rows(list(results.values()), context)}
    assert (csv["MOST"]["liscie"], csv["MOST"]["pelne_plany"]) == (5, 1)
    assert (csv["MOpt"]["liscie"], csv["MOpt"]["pelne_plany"]) == (7, 2)
    assert csv["MOST"]["odciete_galezie"] == 8
    assert csv["MOST"]["etykiety_galezi"] == 12
    assert csv["MOpt"]["etykiety_galezi"] == 14
    assert csv["MOST"]["bloki_najlepszej_sciezki"] == 4
    assert csv["MOST"]["pierwszy_blok_z_wynikiem"] == "B4"
    assert csv["MOpt"]["pierwszy_blok_z_wynikiem"] == "B7"
    assert csv["MOST"]["stany_do_najlepszego_wyniku"] == 0
    assert all(
        0 <= r["first_plan_s"] <= r["best_found_s"] <= r["elapsed_s"] for r in results.values()
    )
    path_nodes = build_most_solution_tree(solution, best_path_only=True)
    assert [n.node_id for n in path_nodes] == ["B1", "B2", "B3", "B4"]
    assert all(n.chosen and not n.cut_orders for n in path_nodes)


def test_most_art3_w2_shows_first_route_separately_from_verified_optimum():
    path = next(Path("data/esm/article").rglob("*W2_koszt_300_zamiast_330.csv"))
    result = evaluate_esm_methods(load_esm_jobs(path), ["MOST"], objective="cost")[0]
    solution = result["flowshop_solution"]
    first = build_most_solution_tree(solution, initial_path_only=True)
    rows = sorted(solution.initial_trace[()]["candidates"], key=lambda row: row.index)
    assert [row.charge for row in rows] == [170, 140, 260, 240, 320]
    assert [row.priority for row in rows] == [180, 160, 300, 270, 380]
    assert first[1].edge_label == "Z2"
    assert len(first) == 5
    assert first[-1].score == result["initial_objective"] == 350
    assert result["total_tardiness_cost"] == 300
    expected_root = (
        "p(Z1)=170, r=10, q=180, p(Z2)=140, r=20, q=160, "
        "p(Z3)=130·2=260, r=40, q=300, p(Z4)=120·2=240, r=30, q=270, "
        "p(Z5)=80·4=320, r=60, q=380"
    )
    assert first[0].article_lines[1] == expected_root
    detailed = build_most_solution_tree(solution, show_cut_blocks=True)
    assert detailed[0].article_lines[1] == expected_root
    optimum = next(
        node for node in build_most_solution_tree(solution) if node.leaf and node.score == 300
    )
    assert optimum.node_id == "B8"
    assert solution.confirmed


def test_most_records_when_a_better_sibling_closes_an_initially_open_choice():
    source = next(Path("data/esm/article").rglob("*W2_koszt_300_zamiast_330.csv"))
    result = evaluate_esm_methods(load_esm_jobs(source), ["MOST"], objective="cost")[0]
    trace = result["flowshop_solution"].trace
    for path, index in [((), 4), ((1,), 2), ((1, 3, 4), 0)]:
        assert trace[path]["entry_limit"] == 350
        assert trace[path]["cuts"][index] == (320, 300)
        assert index not in trace[path]["choice_cuts"]
    assert trace[1, 3]["choice_cuts"] == set()
    assert trace[(0,)]["entry_limit"] == 300


def test_three_machine_leaf_distinguishes_bound_from_actual_completions():
    jobs = load_esm_jobs("data/esm/two_stage/07_line_m3/07_line_m3.csv")
    result = evaluate_esm_methods(jobs, ["MOST"], n_machines=3, objective="cost")[0]
    nodes = build_most_solution_tree(result["flowshop_solution"])
    best = next(n for n in nodes if n.leaf and n.chosen)
    assert "LB=28+20=48" in best.details
    assert "C na M3 = (19, 21, 27, 30) min" in best.details
    assert "Koszt=20+8+5+16=49 j.p." in best.details


def test_most_checks_machine_two_availability_before_giving_zero_priority():
    jobs = [
        FlowShopJob("Z1", 2, 5, machine_times=(1, 1), tardiness_cost_per_min=0),
        FlowShopJob("Z2", 11, 100, machine_times=(1, 10)),
    ]
    result = solve_most(jobs, n_machines=2, objective="cost")
    first, second = result.initial_trace[()]["candidates"]
    assert jobs[first.index].job_id == "Z2" and first.tardiness == 0
    assert jobs[second.index].job_id == "Z1" and second.tardiness == 7
    assert second.completion_bound == 12
    assert second.charge == 0


@pytest.mark.parametrize("objective", ["sto", "cost"])
@pytest.mark.parametrize("stages", range(1, 9))
def test_most_matches_full_enumeration(objective, stages):
    rng = Random(21)
    for pair in range(12):
        jobs = []
        for i in range(5):
            duration = rng.randint(1, 15)
            jobs.append(
                FlowShopJob(
                    f"Z{i + 1}",
                    duration,
                    rng.randint(2, 52),
                    machine_times=(duration, *(rng.randint(1, 15) for _ in range(stages - 1))),
                    material=rng.choice(("A", "B")),
                    changeover_waste_kg=rng.randint(0, 3) if pair % 2 else 0,
                    allowed_tardiness_min=rng.randint(0, 10),
                    tardiness_cost_per_min=rng.randint(0, 4),
                )
            )
        expected = min(
            flowshop_key(evaluate_flowshop(order, n_machines=stages, objective=objective))
            for order in permutations(jobs)
        )
        solution = solve_most(jobs, n_machines=stages, objective=objective)
        assert solution.confirmed
        assert flowshop_key(solution.evaluation) == expected


@pytest.mark.parametrize(
    ("name", "objective", "expected"),
    [
        ("article/esm_paper_02.csv", "sto", 6),
        ("article/esm_paper_04.csv", "sto", 0),
        ("article/mper_2017_rys_11.csv", "sto", 0),
        (
            "article/costs/DYLEWSKI_2_maszyny/Przyklad_1/DYLEWSKI_Przyklad_1_W3_koszt_16.csv",
            "cost",
            16,
        ),
    ],
)
def test_most_two_machine_reference_books(name, objective, expected):
    from AOA.core.esm_costs import objective_value

    jobs = load_esm_jobs(f"data/esm/{name}")
    results = evaluate_esm_methods(jobs, ["MOPT", "MOST"], n_machines=2, objective=objective)
    assert all(r["optimality_status"] == "OPTIMAL_CONFIRMED" for r in results)
    assert all(objective_value(r) == expected for r in results)
    most = next(r for r in results if r["method"] == "MOST")
    nodes = build_most_solution_tree(most["flowshop_solution"])
    assert next(node.score for node in nodes if node.chosen and node.leaf) == expected


def test_most_can_show_the_feasible_path_when_the_search_is_stopped():
    jobs = load_esm_jobs("data/esm/esm_jobs.csv")
    result = evaluate_esm_methods(jobs, ["MOST"], max_states=0)[0]
    assert result["optimality_status"] == "BEST_KNOWN"
    assert result["search_stop_reason"] == "limit stanów"
    nodes = build_most_solution_tree(result["flowshop_solution"])
    assert len(nodes) == 4 and all(node.chosen for node in nodes)
    assert nodes[-1].score == result["sto"] == 80


def test_most_confirms_a_tie_on_sto_when_changeover_waste_depends_on_order():
    jobs = load_esm_jobs("tests/fixtures/esm/esm_flow_10_multiple_optima.csv")
    result = evaluate_esm_methods(jobs, ["MOST"], n_machines=3, max_states=50)[0]
    assert result["flowshop_solution"].confirmed
    assert result["sto"] == 0
    assert result["total_waste_kg"] == 14
    assert result["search_states"] < 50


@pytest.mark.parametrize("options", [{"n_machines": 9}, {"objective": "waste"}])
def test_most_rejects_models_outside_the_backward_rule(options):
    jobs = load_esm_jobs("data/esm/esm_jobs.csv")
    with pytest.raises(ValueError):
        evaluate_esm_methods(jobs, ["MOST"], **options)
