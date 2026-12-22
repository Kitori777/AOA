from pathlib import Path

from matplotlib.path import Path as PlotPath

from AOA.core.esm_project import ESM_SCENARIO_LABELS, evaluate_esm_methods, load_esm_jobs
from AOA.gui.article_tree import tree_branch_views, tree_legend
from AOA.gui.engineering_trees import (
    CUT_DETAILS,
    CUT_TREE,
    SOLUTION_TREE,
    most_tree_modes,
    tree_views,
)


def test_art3_trees_share_example_and_keep_first_and_best_separate():
    source = next(Path("data/esm/article").rglob("*ART3_Przyklad_2_W1_koszt_160.csv"))
    example = ESM_SCENARIO_LABELS[source.name]
    results = evaluate_esm_methods(load_esm_jobs(source), ["MOST", "MOPT"], objective="cost")
    by_method = {r["method"]: tree_views(r, example) for r in results}
    full, detailed, first, best = by_method["MOST"]
    assert full.variant == SOLUTION_TREE and detailed.variant == CUT_DETAILS
    assert full.order == detailed.order and full.metric == detailed.metric
    assert full.export_name != detailed.export_name
    assert [(n.node_id, n.parent_id, n.edge_label) for n in detailed.nodes if not n.cut_reason] == [
        (n.node_id, n.parent_id, n.edge_label) for n in full.nodes
    ]
    assert len(detailed.nodes) == 13 and not any(n.cut_reason for n in detailed.nodes)
    assert detailed.nodes[1].cut_orders == ("Z1",)
    assert detailed.nodes[9].cut_orders == ("Z2", "Z3", "Z1")
    assert "Z4 ×  150+30=180 > 160" in detailed.nodes[8].details
    assert full.metric == best.metric == "Koszt 160 j.p."
    assert first.metric == "Koszt 170 j.p."
    assert first.order == "Z1 → Z3 → Z2 → Z4 → Z5"
    assert best.order == "Z1 → Z2 → Z3 → Z4 → Z5"
    assert [n.node_id for n in best.nodes] == ["B1", "B2", "B3", "B6", "B7"]
    assert all(not n.cut_orders for view in (first, best) for n in view.nodes)
    assert all(n.node_id.startswith("B") for n in full.nodes)
    assert all(n.chosen for n in by_method["MOPT"][1].nodes)
    for view in [full, by_method["MOPT"][0]]:
        assert example in view.title
        figure = view.render()
        figure.canvas.draw()
        axis = figure.axes[0]
        assert example in axis.get_title().replace("\n", " ")
        ids = [p.get_gid() or "" for p in axis.patches]
        assert not any(key.startswith("tree-block-O") for key in ids)
        if view is full:
            rows = {t.get_text() for t in axis.texts}
            assert "p(z₂)=90−60=30, r=20, q=50  → B4 (pierwszy wybór)" in rows
            assert "p(z₃)=90−70=20, r=40, q=60  → B6" in rows
            assert ids.index("tree-branch-B3:Z2") < ids.index("tree-branch-B3:Z3")
            assert "tree-block-B4" in ids
    branch = next(iter(tree_branch_views(full.nodes, full.render).values()))()
    assert "ART3" in branch.axes[0].get_title()
    assert all(not (p.get_gid() or "").startswith("tree-block-O") for p in branch.axes[0].patches)


def test_most_modes_are_linked_to_their_run_and_render_current_limits():
    source = next(Path("data/esm/article").rglob("*W2_koszt_300_zamiast_330.csv"))
    jobs = load_esm_jobs(source)
    result = evaluate_esm_methods(jobs, ["MOST"], objective="cost")[0]
    older = tree_views(result, "W2")
    latest = tree_views(result, "W2")
    history = [older, latest]
    for selected in older[:2]:
        modes = most_tree_modes(selected, history)
        assert list(modes) == [SOLUTION_TREE, CUT_DETAILS]
        assert modes[SOLUTION_TREE] is older[0]
        assert modes[CUT_DETAILS] is older[1]
    assert not most_tree_modes(older[2], history)
    detailed = older[1]
    figure = detailed.render()
    figure.canvas.draw()
    ids = {p.get_gid() for p in figure.axes[0].patches}
    assert not any(key and key.startswith("tree-block-O") for key in ids)
    assert {"tree-arrow-B2-B9", "tree-arrow-B10-B11"} <= ids
    assert "Z5 ×  0+320=320 > 300" in detailed.nodes[0].details
    assert "Z3 ×  140+180=320 > 300" in detailed.nodes[1].details
    assert detailed.nodes[2].cut_orders == ("Z4", "Z3")
    labels = [text for text, _ in tree_legend(figure)]
    assert not any("MT" in text for text in labels)
    assert not any("Opcja" in text for text in labels)
    assert not any("Opcja" in text for text, _ in tree_legend(older[0].render()))
    formulas = {t.get_text() for t in figure.axes[0].texts}
    assert "z₄ ×  270+120=390 > 350" in formulas
    assert "z₃ ×  270+140=410 > 350" in formulas
    assert detailed.nodes[5].cut_orders == ("Z1", "Z3")
    assert detailed.nodes[6].cut_orders == ("Z1",)
    assert older[0].nodes[6].cut_orders == ("Z1",)
    for view in older[:2]:
        axis = view.render().axes[0]
        boxes = [
            p.get_bbox() for p in axis.patches if (p.get_gid() or "").startswith("tree-block-")
        ]
        for arrow in axis.patches:
            if not (arrow.get_gid() or "").startswith("tree-arrow-"):
                continue
            path = arrow.get_path()
            # The CLOSEPOLY sentinel is not part of the visible line.
            shaft = PlotPath(path.vertices[:-1], path.codes[:-1])
            assert not any(shaft.intersects_bbox(b.padded(-2), filled=False) for b in boxes)
        choices = {t.get_gid(): t.get_text() for t in axis.texts if t.get_gid()}
        assert "p(z₅)" in choices["tree-choice-B6"]
        assert "q=60 (bez opóźnienia)  → B7" in choices["tree-choice-B6"]
        assert "p(z₃)" in choices["tree-choice-B7"]
        assert "q=40 (bez opóźnienia)  → B8" in choices["tree-choice-B7"]
        assert any("p(z₁)=50−30=20, r=10, q=30" in t.get_text() for t in axis.texts)
        assert view.nodes[7].score == 300
    assert CUT_DETAILS in figure.axes[0].get_title().replace("\n", " ")
    assert len({v.export_name for v in older}) == len(older)
    single = evaluate_esm_methods(jobs[:1], ["MOST"])[0]
    assert not {CUT_TREE, CUT_DETAILS} & {v.variant for v in tree_views(single, "Z1")}


def test_most_real_cut_blocks_require_an_extra_machine_bound():
    jobs = load_esm_jobs("data/esm/two_stage/07_line_m3/07_line_m3.csv")
    result = evaluate_esm_methods(jobs, ["MOST"], n_machines=3, objective="cost")[0]
    views = tree_views(result, "M3")
    full, detailed = views[:2]
    assert most_tree_modes(full, [views])[CUT_TREE] is detailed
    expanded = {(n.parent_id, n.edge_label) for n in detailed.nodes if n.cut_reason}
    assert expanded == {("B8", "Z4"), ("B12", "Z3"), ("B13", "Z1")}
    inline = {(n.node_id, label) for n in detailed.nodes for label in n.cut_orders}
    assert not expanded & inline
    assert expanded | inline == {(n.node_id, label) for n in full.nodes for label in n.cut_orders}
    assert any("Opcja" in text for text, _ in tree_legend(detailed.render()))


def test_most_renders_both_dylewski_optima_and_keeps_the_selected_schedule_separate():
    jobs = load_esm_jobs("data/esm/article/dylewski/Dylewski_1M_Przyklad_1.csv")
    result = evaluate_esm_methods(jobs, ["MOST"])[0]
    full, detailed, first, best = tree_views(result, "Przykład 1")
    assert [n.node_id for n in best.nodes] == ["B1", "B2", "B4"]
    assert first.metric == "STO 12 min"
    for view in (full, detailed):
        assert "Widoczne plany optymalne: 2" in view.note
        figure = view.render()
        axis = figure.axes[0]
        ids = {p.get_gid(): p for p in axis.patches}
        assert ids["tree-arrow-B5-B6"].get_edgecolor() == ids["tree-arrow-B2-B4"].get_edgecolor()
        assert (
            sum((t.get_gid() or "").startswith("tree-optimal-choice-B1-") for t in axis.texts) == 2
        )
        assert any("Plany optymalne" in text for text, _ in tree_legend(figure))


def test_direct_rejections_do_not_create_empty_or_duplicate_cut_mode():
    result = evaluate_esm_methods(load_esm_jobs("data/esm/esm_jobs.csv"), ["MOST"])[0]
    views = tree_views(result, "START")
    assert CUT_TREE not in {v.variant for v in views}
    assert sum(len(n.cut_orders) for n in views[0].nodes) == 8
    assert [n.edge_label for n in views[0].nodes if n.chosen] == ["", "Z3", "Z1", "Z4"]


def test_legend_follows_actual_mt_color_when_isolating_a_branch():
    result = evaluate_esm_methods(load_esm_jobs("data/esm/esm_jobs.csv"), ["MOST"])[0]
    full, details, first, best = tree_views(result, "START")
    assert details.variant == CUT_DETAILS

    def shows_mt(figure):
        return any("MT" in text for text, _ in tree_legend(figure))

    assert shows_mt(full.render())
    assert not shows_mt(first.render())
    assert not shows_mt(best.render())
    branches = tree_branch_views(full.nodes, full.render)
    assert {label.split()[2]: shows_mt(draw()) for label, draw in branches.items()} == {
        "Z3": False,
        "Z1": True,
    }


def test_other_methods_show_each_scheduled_job_once_after_the_last_machine():
    methods = ["MT", "MO", "MZO", "ECO_WASTE", "COMPONENT_READY_EDD", "ROBUST_MC"]
    results = evaluate_esm_methods(load_esm_jobs("data/esm/esm_jobs.csv"), methods, n_machines=3)
    for result in results:
        (view,) = tree_views(result, "własny.csv")
        assert view.variant == "Ścieżka planu"
        assert view.machines == 3
        assert [node.edge_label for node in view.nodes[1:]] == result["scheduled_order"]
        assert [node.parent_id for node in view.nodes[1:]] == [n.node_id for n in view.nodes[:-1]]
        assert f"STO {result['sto']:g} min" in view.nodes[-1].details
        assert f"Koniec {result['completion_total']:g} min" in view.nodes[-1].details
        assert view.nodes[-1].leaf
        assert "MOpt" not in view.render().axes[0].get_title()


def test_sheet_and_partial_plans_keep_their_own_units_and_admitted_jobs():
    jobs = load_esm_jobs("data/esm/article/mper_2014_sheet_waste.csv")
    for result in evaluate_esm_methods(jobs, ["MT", "MOPT", "ECO_WASTE"], objective="waste"):
        view = tree_views(result, "arkusze")[0]
        assert view.metric == f"Odpad {result['sheet_waste_pct']:g} %"
        if view.method != "MOPT":
            assert "Arkusz" in view.nodes[-1].details
    jobs = load_esm_jobs("data/esm/two_stage/03_missing/03_missing.csv")
    partial = evaluate_esm_methods(jobs, ["MT"], n_machines=2)[0]
    (view,) = tree_views(partial, "braki")
    assert partial["blocked_jobs"] and "Poza planem" in view.note
    assert not set(partial["blocked_jobs"]).intersection(n.edge_label for n in view.nodes)
    assert not tree_views({"scheduled_order": []}, "brak")


def test_reverse_accounting_preserves_idle_interval_and_excludes_blocked():
    for name in ("14_x2_min8", "11_no_x2"):
        jobs = load_esm_jobs(f"data/esm/two_stage/{name}/{name}.csv")
        for result in evaluate_esm_methods(
            jobs, ["MT", "MO", "MZO", "ECO_WASTE", "COMPONENT_READY_EDD", "MOPT"]
        ):
            views = tree_views(result, name)
            if name == "11_no_x2" and result["method"] == "MOPT":
                assert views[0].nodes[0].article_lines
                continue
            backward = views[-1]
            assert backward.variant == "Opóźnienia od końca"
            assert [n.edge_label for n in backward.nodes[1:]] == result["scheduled_order"][::-1]
            assert f"STO {result['sto']:g} min" in backward.nodes[-1].details
            if name == "14_x2_min8" and result["method"] == "MOPT":
                assert "C′=12−4−2=6" in backward.nodes[2].details
                assert "p=12−9=3" in backward.nodes[2].details
                assert "STO 4 min · koszt 16 j.p." in backward.nodes[-1].details
