"""Compact vector trees for the academic report. Reuse ESM block and cut semantics."""

import json
from collections import defaultdict
from dataclasses import dataclass
from itertools import product
from math import prod

from AOA.core.esm_project import build_mopt_solution_tree, build_most_solution_tree
from AOA.core.flowshop import solve_flowshop
from AOA.core.most import solve_most
from AOA.core.study_replay import Replay


def delivery_branches(v, cfg, method):
    """Enumerate independent lots once, even if a lot covers multiple jobs."""
    lots = {}
    for j in v.jobs:
        for item in json.loads(j.component_record_json or "{}").get("reservations", []):
            if item.get("delay_probability"):
                lots[item["lot_id"]] = item
    if not lots or len(lots) > 2 or method not in v.plans:
        return []
    simulator = Replay(v.jobs, cfg)
    cases = []
    for bits in product([False, True], repeat=len(lots)):
        events = []
        labels = []
        weights = []
        for (lot, item), late in zip(sorted(lots.items()), bits, strict=True):
            risk = item["delay_probability"]
            weights.append(risk if late else 1 - risk)
            start = item["available_at_min"]
            end = start + item["delay_min"] if late else start
            if late:
                events.append((start, "D", lot, end))
            labels.append(lot + "  " + f"{end:g}".replace(".", ",") + " min")
        if prod(weights) > 0:
            values = [
                simulator.simulate(v.plans[method], events, adaptive)["sto"]
                for adaptive in ([False, True] if cfg.adaptive else [False])
            ]
            cases.append((labels, prod(weights), values))
    return cases


def draw_deliveries(ax, cases):
    ax.set_xlim(0, 100)
    ax.set_ylim(len(cases) - 0.43, -1.25)
    ax.set_axis_off()
    depth = len(cases[0][0])
    x = [4, 27, 51] if depth == 2 else [4, 42]
    anchors = defaultdict(list)
    for i, (labels, weight, values) in enumerate(cases):
        for k in range(depth + 1):
            anchors[tuple(labels[:k])].append(i)
        ax.plot([x[-1], 95], [i, i], lw=0.35, c="#a5a5a5", ls=":", zorder=0)
        for col, val in zip((67, 80, 94), (weight * 100, *values), strict=False):
            ax.text(
                col,
                i,
                f"{val:.2f}".replace(".", ","),
                ha="center",
                va="center",
                fontsize=9.6,
                bbox=dict(fc="white", ec="none", pad=1),
            )
    headings = ["P [%]", "Stała"]
    if len(cases[0][2]) == 2:
        headings.append("Korekta")
    for col, name in zip((67, 80, 94), headings, strict=False):
        ax.text(col, -0.88, name, ha="center", va="center", fontsize=9.5, fontweight="bold")
    for path, ys in anchors.items():
        y = (ys[0] + ys[-1]) / 2
        k = len(path)
        if path:
            group = anchors[path[:-1]]
            prev = (group[0] + group[-1]) / 2
            mid = (x[k] + x[k - 1]) / 2
            ax.plot([x[k - 1], mid, mid, x[k]], [prev, prev, y, y], c="#444444", lw=0.8, zorder=1)
        name = path[-1] if path else "Start"
        ax.text(
            x[k],
            y,
            name,
            ha="center",
            va="center",
            fontsize=min(9.4, 148 / len(name)),
            bbox=dict(boxstyle="square,pad=0.32", ec="#333333", fc="white", lw=0.65),
            parse_math=False,
        )


@dataclass
class SearchView:
    method: str
    variant: str
    nodes: list
    result: dict
    limited: bool


def search_views(study, focus):
    """Only print a reconstruction if it reproduces the saved permutation."""
    indices = list(range(len(study.variants)))
    indices.remove(focus["variant"])
    for idx in [focus["variant"], *indices[:2]]:
        v = study.variants[idx]
        # Larger cases use the recorded plans in the comparative tree.
        if len(v.jobs) > 6 or (idx != focus["variant"] and v.blocked):
            continue
        for method, solve in (("MOPT", solve_flowshop), ("MOST", solve_most)):
            if method not in v.plans:
                continue
            solution = solve(v.jobs, n_machines=study.machines, objective=study.config.objective)
            result = solution.evaluation
            if not solution.confirmed or list(result["scheduled_order"]) != list(v.plans[method]):
                continue

            def blocks(limit, method=method, solution=solution, v=v):
                if method == "MOST":
                    return build_most_solution_tree(solution, max_nodes=limit, show_mt=False)
                return build_mopt_solution_tree(
                    v.jobs, solution=solution, n_machines=study.machines, max_nodes=limit
                )

            nodes = blocks(45)
            parents = {n.parent_id for n in nodes}
            limited = sum(n.node_id not in parents for n in nodes) > 15
            if limited:
                nodes = blocks(16)
            limited |= len(nodes) >= 45 or (
                not nodes[0].article_lines and len(nodes) < len(solution.trace)
            )
            yield SearchView(method, v.name, nodes, result, limited)


def draw_blocks(ax, nodes):
    children = defaultdict(list)
    for n in nodes:
        children[n.parent_id].append(n)
    positions = {}
    leaves = 0

    def place(n):
        nonlocal leaves
        if children[n.node_id]:
            ys = [place(c) for c in children[n.node_id]]
            y = (ys[0] + ys[-1]) / 2
        else:
            y = leaves
            leaves += 1
        positions[n.node_id] = (n.depth, y)
        return y

    place(nodes[0])
    depth = max(n.depth for n in nodes)
    ax.set_xlim(-0.49, max(1, depth) + 0.49)
    ax.set_ylim(leaves - 0.44, -0.56)
    ax.set_axis_off()
    ink = "#174f37"
    for n in nodes[1:]:
        a, b = positions[n.parent_id]
        x, y = positions[n.node_id]
        ax.plot(
            [a, a + 0.5, a + 0.5, x],
            [b, b, y, y],
            c=ink if n.chosen else "#808080",
            lw=1.6 if n.chosen else 0.65,
            zorder=2 if n.chosen else 1,
        )
    for n in nodes:
        x, y = positions[n.node_id]
        cut = n.status == "odrzucony"
        color = ink if n.chosen else "#8a2f28" if cut else "#252525"
        name = n.node_id + (("  " + n.edge_label) if n.edge_label else "")
        if cut:
            name += " ×"
        if n.leaf and not cut:
            key, value = "F", n.score
        elif n.lower_bound is not None:
            key, value = "LB", n.lower_bound
        else:
            key, value = "S", n.score
        txt = name + "\n" + key + " = " + f"{value:.5g}".replace(".", ",")
        fs = min(
            9, 8.1 if leaves > 12 else 9, 630 / ((depth + 1) * max(map(len, txt.splitlines())))
        )
        ax.text(
            x,
            y,
            txt,
            fontsize=fs,
            ha="center",
            va="center",
            color=color,
            fontweight="bold" if n.chosen else "normal",
            linespacing=1.02,
            parse_math=False,
            bbox=dict(
                boxstyle="square,pad=0.25",
                fc="#f0f7f2" if n.chosen else "white",
                ec=color,
                lw=1.2 if n.chosen else 0.6,
            ),
        )


def draw_methods(ax, groups):
    """Trie of recorded initial orders. Distinct from the solver search tree."""
    ax.set_axis_off()
    depth = max(map(len, groups))
    ax.set_xlim(-0.6, depth + 1.25)
    ax.set_ylim(len(groups) - 0.5, -0.5)
    occupied = defaultdict(list)
    for y, order in enumerate(sorted(groups)):
        for k in range(len(order) + 1):
            occupied[order[:k]].append(y)
    points = {path: (len(path), (min(ys) + max(ys)) / 2) for path, ys in occupied.items()}
    for path, (x, y) in points.items():
        if path:
            a, b = points[path[:-1]]
            ax.plot([a, a + 0.5, a + 0.5, x], [b, b, y, y], c="#696969", lw=0.8, zorder=1)
        if path in groups:
            ax.text(x + 0.42, y, groups[path], ha="left", va="center", fontsize=9)
        name = path[-1] if path else "Start"
        ax.text(
            x,
            y,
            name,
            ha="center",
            va="center",
            fontsize=min(9, 420 / ((depth + 2) * len(name))),
            bbox=dict(boxstyle="square,pad=0.32", ec="#333333", fc="white", lw=0.7),
            zorder=2,
            parse_math=False,
        )
