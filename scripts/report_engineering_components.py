"""Reproduce the study and export charts through the application's own renderers."""

from __future__ import annotations

import csv
import json
import re
from hashlib import sha256
from itertools import permutations
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from math import ceil, floor

import matplotlib.pyplot as plt
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.transforms import Bbox
from PIL import Image

from AOA.core.engineering_components import component_queue_state
from AOA.core.esm_project import (
    ESM_METHODS,
    build_mopt_solution_tree,
    evaluate_esm_methods,
    load_esm_jobs,
    prepare_esm_flow_jobs,
)
from AOA.gui.engineering_charts import COLORS, build_esm_gantt_grid_figure, build_mopt_tree_figure

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output/two-stage"
METHODS = ["MT", "MO", "MZO", "MOPT", "ECO_WASTE", "COMPONENT_READY_EDD"]
EXPORTS: list[dict] = []


def independent(order, machines):
    ends = [0.0] * machines
    sto = cost = area_used = reserve = 0.0
    sheets = 0
    for job in order:
        upstream = job.components_ready_h
        for machine in range(machines):
            ends[machine] = max(ends[machine], upstream) + job.machine_times[machine]
            upstream = ends[machine]
        sto += max(0.0, upstream - job.deadline)
        cost += job.tardiness_cost_per_min * max(
            0.0, upstream - job.deadline - job.allowed_tardiness_min
        )
        if job.sheet_area_pct > reserve + 1e-9:
            sheets += 1
            reserve = 100.0
        reserve -= job.sheet_area_pct
        area_used += job.sheet_area_pct
    return {"sto": sto, "cost": cost, "waste": sheets * 100 - area_used}


def native_gantt(results, destination):
    # Same selected-method order, function, title and export DPI as GanttComparisonWindow.
    selected = [
        next(r for r in results if r["method"] == method)
        for method in ESM_METHODS
        if method in {"MT", "MO", "MOPT", "COMPONENT_READY_EDD"}
    ]
    with matplotlib.rc_context(matplotlib.rcParamsDefault):
        figure = build_esm_gantt_grid_figure(
            selected, context_results=selected, title="Gantty - metody 1-4 z 4"
        )
        full_export = destination.with_name(destination.stem + "-full.png")
        figure.savefig(full_export, dpi=150)
        FigureCanvasAgg(figure).draw()
        axis = figure.axes[next(i for i, r in enumerate(selected) if r["method"] == "MOPT")]
        bounds = axis.get_tightbbox(figure.canvas.get_renderer()).expanded(1.01, 1.02)
        source = Image.open(full_export)
        factor = 150 / figure.dpi
        crop = (
            max(0, floor(bounds.x0 * factor)),
            max(0, floor(source.height - bounds.y1 * factor)),
            min(source.width, ceil(bounds.x1 * factor)),
            min(source.height, ceil(source.height - bounds.y0 * factor)),
        )
        source.crop(crop).save(destination)
    EXPORTS.append(
        {
            "file": destination.name,
            "renderer": "AOA.gui.engineering_charts.build_esm_gantt_grid_figure",
            "dpi": 150,
            "full_export": full_export.name,
            "crop_pixels": crop,
            "panel": "MOPT",
            "methods": [r["method"] for r in selected],
            "objective": results[0]["objective"],
            "sha256": sha256(destination.read_bytes()).hexdigest(),
        }
    )
    plt.close(figure)


def native_tree(solution):
    nodes = build_mopt_solution_tree(
        list(solution.source_jobs),
        n_machines=solution.evaluation["machine_count"],
        solution=solution,
        max_nodes=45,
    )
    with matplotlib.rc_context(matplotlib.rcParamsDefault):
        figure = build_mopt_tree_figure(nodes)
        FigureCanvasAgg(figure).draw()
        destination = OUTPUT / "figures/tree-full.png"
        figure.savefig(destination, dpi=150)
        figure.canvas.draw()
        # A literal viewport of the app's Z2 subtree; never redraw or relabel nodes.
        branch = next(n for n in nodes if n.depth == 1 and n.chosen)
        selected = {branch.node_id}
        for node in nodes:
            if node.parent_id in selected:
                selected.add(node.node_id)
        artists = [
            a
            for a in figure.axes[0].texts
            if (match := re.match(r"(?:X\s+)?(B\d+)\b", a.get_text())) and match[1] in selected
        ]
        renderer = figure.canvas.get_renderer()
        boxes = [a.get_bbox_patch().get_window_extent(renderer) for a in artists]
        viewport = Bbox.union(boxes).expanded(1.07, 1.08)
        source = Image.open(destination)
        factor = 150 / figure.dpi
        crop = (
            max(0, floor(viewport.x0 * factor)),
            max(0, floor(source.height - viewport.y1 * factor)),
            min(source.width, ceil(viewport.x1 * factor)),
            min(source.height, ceil(source.height - viewport.y0 * factor)),
        )
        source.crop(crop).save(OUTPUT / "figures/tree.png")
    EXPORTS.append(
        {
            "file": "tree.png",
            "renderer": "AOA.gui.engineering_charts.build_mopt_tree_figure",
            "full_export": "tree-full.png",
            "crop_pixels": crop,
            "viewport_nodes": sorted(selected),
            "node_limit": 45,
            "sha256": sha256((OUTPUT / "figures/tree.png").read_bytes()).hexdigest(),
        }
    )
    plt.close(figure)


def sheet_figure(results):
    # The app has no sheet-placement diagram. Use its job palette for this explanatory figure.
    figure, axes = plt.subplots(2, 1, figsize=(9, 3.3))
    areas = {"Z1": 50, "Z2": 40, "Z3": 20, "Z4": 70}
    for ax, result in zip(axes, results, strict=True):
        sheet, used = 1, 0
        for job in result["scheduled_order"]:
            area = areas[job]
            if area + used > 100:
                sheet, used = sheet + 1, 0
            ax.barh(
                sheet,
                area,
                left=used,
                color=COLORS[int(job[1:]) - 1],
                height=0.65,
                edgecolor="white",
            )
            ax.text(
                used + area / 2,
                sheet,
                f"{job}  {area}%",
                ha="center",
                va="center",
                color="white",
                fontsize=9,
            )
            used += area
        ax.set(
            xlim=(0, 100),
            ylim=(sheet + 0.6, 0.4),
            yticks=range(1, sheet + 1),
            yticklabels=[f"Arkusz {i}" for i in range(1, sheet + 1)],
        )
        ax.set_title(
            f"STO {result['sto']:g} min   {sheet} arkusze   odpad {result['sheet_waste_pct']:g}%",
            loc="left",
            fontsize=10,
        )
        ax.spines[["top", "right", "left"]].set_visible(False)
    axes[-1].set_xlabel("Powierzchnia jednego arkusza [%]")
    figure.tight_layout()
    figure.savefig(OUTPUT / "figures/sheets.png", dpi=220, facecolor="white")
    plt.close(figure)


def main():
    (OUTPUT / "figures").mkdir(parents=True, exist_ok=True)
    source_root = ROOT / "data/esm"
    before = {p: sha256(p.read_bytes()).hexdigest() for p in source_root.rglob("*") if p.is_file()}
    cases = json.loads((source_root / "two_stage/manifest.json").read_text(encoding="utf-8"))
    evidence, all_rows = [], []
    for case in cases:
        jobs = load_esm_jobs(source_root / "two_stage" / case["file"])
        queue = component_queue_state(jobs)
        active = prepare_esm_flow_jobs(
            [j for j in jobs if j.job_id in queue.admitted], n_machines=case["machines"]
        )
        oracle = [independent(order, case["machines"]) for order in permutations(active)]
        sto_min = min(v["sto"] for v in oracle)
        expected = {
            "sto": sto_min,
            "cost": min(v["cost"] for v in oracle),
            "waste": min(v["waste"] for v in oracle if v["sto"] <= sto_min + 10),
        }
        record = {
            **case,
            "inputs": [j.__dict__ for j in jobs],
            "queue": list(queue.rows),
            "permutations": len(oracle),
            "independent_minima": expected,
            "results": {},
        }
        optimal = []
        for objective in ("sto", "cost", "waste"):
            results = evaluate_esm_methods(
                jobs, METHODS, n_machines=case["machines"], objective=objective, epsilon_min=10
            )
            for result in results:
                fields = (
                    "method",
                    "order",
                    "scheduled_order",
                    "sto",
                    "total_tardiness_cost",
                    "sheet_waste_pct",
                    "sheets_used",
                    "completion_total",
                    "machine_count",
                    "unscheduled_count",
                    "blocked_jobs",
                    "optimality_status",
                    "admitted_optimality_status",
                    "minimum_sto_min",
                    "sto_limit_min",
                    "steps",
                    "objective",
                )
                selected = {k: result.get(k) for k in fields}
                all_rows.append(
                    {"case": case["id"], **{k: v for k, v in selected.items() if k != "steps"}}
                )
                record["results"].setdefault(objective, []).append(selected)
            best = next(r for r in results if r["method"] == "MOPT")
            assert (
                best[
                    {"sto": "sto", "cost": "total_tardiness_cost", "waste": "sheet_waste_pct"}[
                        objective
                    ]
                ]
                == expected[objective]
            )
            optimal.append(best)
            if objective == "sto" or case["id"] == "05_tradeoff":
                native_gantt(results, OUTPUT / "figures" / f"{case['id']}-{objective}-gantt.png")
        if case["id"] == "01_complete":
            sheet_figure([optimal[0], optimal[2]])
            native_tree(optimal[0]["flowshop_solution"])
        evidence.append(record)
    assert before == {p: sha256(p.read_bytes()).hexdigest() for p in before}
    (OUTPUT / "evidence.json").write_text(
        json.dumps(
            {
                "cases": evidence,
                "source_hashes": {str(p.relative_to(ROOT)): v for p, v in before.items()},
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    with (OUTPUT / "results.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)
    (OUTPUT / "native-figure-exports.json").write_text(
        json.dumps(EXPORTS, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        "TWO_STAGE_REPORT_OK cases=5 results=90 independent_permutation_oracle=OK native_app_renderers=OK source_files=unchanged"
    )


if __name__ == "__main__":
    main()
