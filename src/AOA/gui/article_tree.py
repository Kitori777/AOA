"""Draw the block-and-arrow notation used in the scheduling papers."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from textwrap import wrap

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_rgba
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.patches import FancyArrowPatch, Rectangle
from matplotlib.path import Path
from matplotlib.textpath import TextToPath

from AOA.core.esm_project import EsmTreeNode

PLAN_COLOR = "#16803c"
MT_COLOR = "#b47700"


def tree_legend(figure: Figure) -> list[tuple[str, str]]:
    """Use the visible artists, including after isolating a single branch."""
    ax = figure.axes[0]
    blocks = [
        p for p in ax.patches if p.get_visible() and (p.get_gid() or "").startswith("tree-block-")
    ]
    colors = {p.get_edgecolor() for p in blocks}
    entries = []
    if to_rgba(PLAN_COLOR) in colors:
        multiple = any(
            t.get_visible() and (t.get_gid() or "").startswith("tree-optimal-choice-")
            for t in ax.texts
        )
        entries.append(("●  Plany optymalne" if multiple else "●  Wybrany plan", "#59d99d"))
    if to_rgba(MT_COLOR) in colors:
        entries.append(("●  Fragment MT", "#f7c553"))
    if any(
        (line.get_gid() or "").startswith("cut-order-") and line.get_visible() for line in ax.lines
    ):
        entries.append(("×  Odcięcie", "#ff9696"))
    if any(p.get_gid().startswith("tree-block-O") for p in blocks):
        entries.append(("O  Opcja odrzucona po sprawdzeniu", "#ffb8ae"))
    return entries


_SUBSCRIPT = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_SYMBOLS = {
    "Sbrk": r"$S_{brk}$",
    "Sbr": r"$S_{br}$",
    "SKopm": r"$SK_{opm}$",
    "SKop": r"$SK_{op}$",
    "Kop": r"$K_{op}$",
    "Sopm": r"$S_{opm}$",
    "Sop": r"$S_{op}$",
    "Sₒ": r"$S_o$",
    "S₁": r"$S_1$",
}


def _job_label(label: str) -> str:
    return re.sub(r"\b[Zz](\d+)\b", lambda m: "z" + m[1].translate(_SUBSCRIPT), label)


def _formula(line: str) -> str:
    line = _job_label(line.replace("$", r"\$"))
    return re.sub(r"\b(?:Sbrk|Sbr|SKopm|SKop|Kop|Sopm|Sop|Sₒ|S₁)\b", lambda m: _SYMBOLS[m[0]], line)


def tree_branch_views(
    nodes: list[EsmTreeNode], render: Callable[[list[EsmTreeNode]], Figure]
) -> dict[str, Callable[[], Figure]]:
    """Offer the first visible split as individually readable subtree views."""
    children: dict[str, list[EsmTreeNode]] = defaultdict(list)
    for node in nodes:
        if (
            node.status != "odrzucony"
            or node.mt_reference
            or (node.article_lines and node.cut_reason)
        ):
            children[node.parent_id].append(node)
    split = next((node for node in nodes if len(children[node.node_id]) > 1), None)
    if split is None:
        return {}
    views = {}
    for branch in children[split.node_id]:
        selected = {branch.node_id}
        subset = [replace(split, parent_id="", edge_label="", depth=0, cut_orders=())]
        for node in nodes:
            if node.node_id == branch.node_id or node.parent_id in selected:
                selected.add(node.node_id)
                subset.append(replace(node, depth=node.depth - split.depth))
        views[f"{split.node_id} → {branch.edge_label} ({branch.node_id})"] = (
            lambda subset=subset: render(subset)
        )
    return views


def build_article_tree_figure(
    nodes: list[EsmTreeNode], *, method: str = "MOpt", title: str = ""
) -> Figure:
    article = bool(nodes[0].article_lines)
    if not article:
        cuts: dict[str, list[EsmTreeNode]] = defaultdict(list)
        for node in nodes:
            if node.status == "odrzucony" and not node.mt_reference:
                cuts[node.parent_id].append(node)
        nodes = [
            replace(node, cut_orders=tuple(cut.edge_label for cut in cuts[node.node_id]))
            for node in nodes
            if node.status != "odrzucony" or node.mt_reference
        ]
    font = FontProperties(family="serif", size=10)
    bold = font.copy()
    bold.set_weight("bold")
    measure = TextToPath().get_text_width_height_descent
    children: dict[str, list[EsmTreeNode]] = defaultdict(list)
    for node in nodes[1:]:
        children[node.parent_id].append(node)
    lines: dict[str, tuple[str, ...]] = {}
    selected_rows: dict[str, set[int]] = defaultdict(set)
    widths: dict[str, float] = {}
    box_heights: dict[str, float] = {}
    heights: dict[int, float] = defaultdict(float)
    label_widths: dict[str, float] = {}
    for node in nodes:
        # Keep individual formulas intact when there are many candidates.
        if node.decision_rows:
            first, _, *notes = node.article_lines
            destinations = {c.edge_label: c.node_id for c in children[node.node_id]}
            selected = {c.edge_label for c in children[node.node_id] if c.chosen}
            # MOST records B blocks in search order. O blocks are never descents.
            if method == "MOST" and selected:
                first_branch = next(c for c in children[node.node_id] if not c.cut_reason)
                if not first_branch.chosen:
                    destinations[first_branch.edge_label] += " (pierwszy wybór)"
            for index, (label, _) in enumerate(node.decision_rows, 1):
                if label in selected:
                    selected_rows[node.node_id].add(index)
            # Keep each candidate's calculation and destination on the same line.
            rows = [
                formula + (f"  → {destinations[label]}" if label in destinations else "")
                for label, formula in node.decision_rows
            ]
            # Show individual inequalities only for cuts present in this view.
            visible_notes = [
                s
                for s in notes
                if not s.startswith("Odcięcia:") and (" ×  " not in s or node.cut_orders)
            ]
            text = tuple(map(_formula, (first, *rows, *visible_notes)))
        elif article:
            first, candidates, *result = node.article_lines
            parts = re.split(r", (?=p\()", candidates)
            grouped: list[str] = []
            for part in parts:
                joined = f"{grouped[-1]}, {part}" if grouped else part
                formula = _formula(joined)
                if (
                    not node.cut_reason
                    and grouped
                    and measure(formula, font, "$" in formula)[0] <= 295
                ):
                    grouped[-1] = joined
                else:
                    grouped.append(part)
            result_lines = []
            for item in result:
                if not item.startswith("Odcięcia:"):
                    result_lines.append(item)
                    continue
                first_cut, *other_cuts = item.split(", ")
                result_lines.append(first_cut)
                for cut in other_cuts:
                    joined = f"{result_lines[-1]}, {cut}"
                    formula = _formula(joined)
                    if measure(formula, font, "$" in formula)[0] <= 295:
                        result_lines[-1] = joined
                    else:
                        result_lines.append("   " + cut)
            block = (
                result_lines
                if node.leaf and result_lines and not node.cut_reason
                else (first, *grouped, *result_lines)
            )
            text = tuple(map(_formula, block))
        else:
            cut_notes = [
                f"{cut.edge_label}: "
                + (
                    "dominacja"
                    if cut.cut_reason.endswith("dominacja")
                    else "limit STO"
                    if "STO" in cut.cut_reason
                    else f"LB={cut.lower_bound:g}"
                    if cut.lower_bound is not None
                    else "odcięto"
                )
                for cut in cuts[node.node_id]
            ]
            raw_lines = (
                node.edge_label or ("Przepływ od początku" if method == "MOpt" else method),
                *node.details.splitlines(),
                *(
                    "Odcięcia · " + " · ".join(cut_notes[i : i + 3])
                    for i in range(0, len(cut_notes), 3)
                ),
            )
            text = tuple(
                line
                for raw in raw_lines
                for line in wrap(raw, 64, break_long_words=False, break_on_hyphens=False)
            )
        lines[node.node_id] = text
        prefix = measure(f"({node.node_id}) ", bold, False)[0]
        widths[node.node_id] = 18 + max(
            measure(line, bold if i in selected_rows[node.node_id] else font, "$" in line)[0]
            + (prefix if i == 0 else 0)
            for i, line in enumerate(text)
        )
        box_heights[node.node_id] = 16 + 14 * len(text)
        heights[node.depth] = max(heights[node.depth], box_heights[node.node_id])
        for label in (*node.cut_orders, node.edge_label):
            label_widths[label] = max(24, measure(_job_label(label), font, False)[0] + 12)

    branches = {}
    for node in nodes:
        spokes = [(child.edge_label, child.node_id) for child in children[node.node_id]]
        spokes.extend((label, "") for label in node.cut_orders)
        # MOST block numbers follow the actual order of exploration.
        if method == "MOST" and len(children[node.node_id]) == 1 and node.cut_orders:
            # Put short crossed exits on both sides of the continuing branch.
            spokes.insert(len(node.cut_orders) // 2, spokes.pop(0))
        branches[node.node_id] = spokes if method == "MOST" else sorted(spokes)
    for node_id, spokes in branches.items():
        if spokes:
            widths[node_id] = max(
                widths[node_id], sum(label_widths[label] + 8 for label, _ in spokes) + 10
            )
    horizontal_gap = 16
    vertical_gap = 80
    offsets: dict[str, list[float]] = {}

    def pack(node_id: str) -> list[tuple[float, float]]:
        # Compare neighboring subtrees only at depths where both have blocks.
        contour: list[tuple[float, float]] = []
        positions = []
        for label, child in branches[node_id]:
            half_tag = label_widths[label] / 2
            branch = pack(child) if child else [(-half_tag, half_tag)]
            shift = max(
                (
                    right - left + horizontal_gap
                    for (_, right), (left, _) in zip(contour, branch, strict=False)
                ),
                default=0.0,
            )
            positions.append(shift)
            for level, (left, right) in enumerate(branch):
                if level < len(contour):
                    contour[level] = (min(contour[level][0], left + shift), right + shift)
                else:
                    contour.append((left + shift, right + shift))
        child_positions = [
            x for (_, child), x in zip(branches[node_id], positions, strict=True) if child
        ]
        anchors = child_positions or positions
        center = (anchors[0] + anchors[-1]) / 2 if anchors else 0.0
        offsets[node_id] = [x - center for x in positions]
        half_box = widths[node_id] / 2
        return [
            (-half_box, half_box),
            *((left - center, right - center) for left, right in contour),
        ]

    centers: dict[str, float] = {}
    ends: dict[str, list[float]] = {}

    def place(node_id: str, center: float) -> None:
        centers[node_id] = center
        ends[node_id] = [center + offset for offset in offsets[node_id]]
        for (_label, child), x in zip(branches[node_id], ends[node_id], strict=True):
            if child:
                place(child, x)

    margin = 16
    root = nodes[0].node_id
    contour = pack(root)
    left = min(left for left, _ in contour)
    right = max(right for _, right in contour)
    width = max(250.0, right - left + 2 * margin)
    place(root, (width - right - left) / 2)
    tops = [0.0]
    for level in range(max(heights)):
        tops.append(tops[-1] - heights[level] - vertical_gap)
    bottom = (
        tops[-1]
        - heights[len(tops) - 1]
        - (vertical_gap - 12 if branches[nodes[-1].node_id] else margin)
    )
    # A limited view can end at a block that only has rejected exits.
    bottom = min(
        [
            bottom,
            *(tops[node.depth] - heights[node.depth] - 46 for node in nodes if node.cut_orders),
        ]
    )
    node_tops = {n.node_id: tops[n.depth] for n in nodes}
    side_edges = {}
    # In a long descent with several short alternatives, place the first
    # subtree on the left and stack the alternatives to the right of the root.
    # Only use this layout if the other branches end after at most one check.
    main, *alternatives = children[root] or [None]
    if (
        method == "MOST"
        and main is not None
        and 2 <= len(alternatives) <= 5
        and any(not c.cut_reason for c in children[main.node_id])
        and all(
            not children[n.node_id]
            or (len(children[n.node_id]) == 1 and children[n.node_id][0].cut_reason)
            for n in alternatives
        )
    ):
        main_id = main.node_id
        contour = pack(main_id)
        main_x = margin - min(lo for lo, _ in contour)
        place(main_id, main_x)
        channel = (
            max(label_widths[n.edge_label] for n in children[root]) + 32 + 10 * len(alternatives)
        )
        root_left = main_x + widths[main_id] / 2 + channel
        centers[root] = root_left + widths[root] / 2
        right_edge = root_left + widths[root]
        side_edges[main_id] = (root_left, -24, root_left - channel, -24)
        for n in nodes[1:]:
            # Keep the second row clear of the root's short downward exits.
            node_tops[n.node_id] -= tops[1] + (
                max(0, heights[0] - heights[1]) if n.depth > 1 else 0
            )
        cursor = 0.0
        # Route each vertical segment outside the entire left subtree, including O blocks.
        channel_start = max(right_edge, main_x + max(hi for _, hi in contour))
        side_left = channel_start + channel
        width = side_left + margin
        for i, n in enumerate(alternatives):
            nid = n.node_id
            group = [n, *children[nid]]
            column_width = max(widths[item.node_id] for item in group)
            width = max(width, side_left + column_width + margin)
            place(nid, side_left + column_width / 2)
            start = -(i + 1) * box_heights[root] / (len(alternatives) + 1)
            end = cursor - box_heights[nid] / 2
            side_edges[nid] = (right_edge, start, centers[nid] - widths[nid] / 2, end)
            for item in group:
                node_tops[item.node_id] = cursor
                cursor -= heights[item.depth] + vertical_gap
        bottom = min(
            node_tops[n.node_id] - heights[n.depth] - (58 if n.cut_orders else margin)
            for n in nodes
        )
    if not title:
        title = (
            f"Drzewo rozwiazania {method}" if article else f"Drzewo {method} · przepływ od początku"
        )
        if method == "MOST":
            title = "Drzewo rozwiązania MOST"
    title_lines = wrap(title, max(24, int((width - 20) / 7)))
    top = 42 + 15 * (len(title_lines) - 1)
    figure = Figure(figsize=(width / 72, (top - bottom) / 72), dpi=110)
    FigureCanvasAgg(figure)
    ax = figure.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, width), ylim=(bottom, top))
    ax.set_axis_off()
    ax.set_title(
        "\n".join(title_lines),
        parse_math=False,
        y=1 - (top - 18) / (top - bottom),
        pad=0,
        fontsize=11,
        fontfamily="serif",
    )
    by_id = {node.node_id: node for node in nodes}
    green, yellow, red = PLAN_COLOR, MT_COLOR, "#b52222"
    for node in nodes:
        node_id = node.node_id
        x = centers[node_id]
        y = node_tops[node_id]
        row_height = heights[node.depth]
        box_height = box_heights[node_id]
        box_width = widths[node_id]
        left = x - box_width / 2
        outline = green if node.chosen else yellow if node.mt_reference else "black"
        if node.cut_reason and article:
            outline = red
        ax.add_patch(
            Rectangle(
                (left, y - box_height),
                box_width,
                box_height,
                fill=False,
                lw=2,
                edgecolor=outline,
                gid=f"tree-block-{node_id}",
            )
        )
        prefix = f"({node_id}) "
        ax.text(left + 9, y - 9, prefix, va="top", fontproperties=bold)
        shift = measure(prefix, bold, False)[0]
        for i, line in enumerate(lines[node_id]):
            active = i in selected_rows[node_id]
            choice_id = f"tree-choice-{node_id}"
            if len(selected_rows[node_id]) > 1:
                choice_id = f"tree-optimal-choice-{node_id}-{i}"
            ax.text(
                left + 9 + (shift if i == 0 else 0),
                y - 9 - i * 14,
                line,
                va="top",
                fontproperties=bold if active else font,
                color="#11632e" if active else red if " ×  " in line else "black",
                gid=choice_id if active else None,
            )

        spokes = branches[node_id]
        downward = [(label, child) for label, child in spokes if child not in side_edges]
        tags_width = sum(label_widths[label] for label, _ in downward)
        gaps = max(0, len(downward) - 1)
        gap = max(8, (0.78 * box_width - tags_width) / max(1, gaps))
        tag_left = x - (tags_width + gap * gaps) / 2
        for i, ((label, child), end_x) in enumerate(zip(spokes, ends[node_id], strict=True)):
            destination = by_id.get(child)
            color = (
                green
                if destination and destination.chosen
                else yellow
                if destination and destination.mt_reference
                else "#334155"
                if method == "MOST" and destination and not destination.cut_reason
                else red
            )
            tag_width = label_widths[label]
            if child in side_edges:
                sx, sy, ex, ey = side_edges[child]
                bend = (sx + ex) / 2 if ex < sx else channel_start + 10 * (len(side_edges) - i)
                route = [(sx, sy), (bend, sy), (bend, ey), (ex, ey)]
                tag_x = (sx + ex) / 2 if ex < sx else ex - tag_width / 2 - 12
                tag_y = ey
            else:
                tag_x = tag_left + tag_width / 2
                tag_left += tag_width + gap
                if (
                    method == "MOST"
                    and child
                    and len(children[node_id]) == 1
                    and abs(tag_x - x) <= gap - 5
                ):
                    tag_x = x
                start_y = y - row_height
                tag_y = start_y - 21
                ax.plot((tag_x, tag_x), (y - box_height, tag_y + 9), color=color, lw=1.2)
                stem = (tag_x, tag_y - 9)
                if child:
                    end_y = node_tops[child]
                    route = [stem, (tag_x, start_y - 47), (end_x, end_y + 7), (end_x, end_y)]
                else:
                    route = [stem, (tag_x, start_y - 41)]
            ax.add_patch(
                FancyArrowPatch(
                    path=Path(route),
                    arrowstyle="-|>",
                    linewidth=1.8 if method == "MOST" and color == green else 1.1,
                    mutation_scale=9,
                    joinstyle="round",
                    capstyle="round",
                    color=color,
                    gid=f"tree-arrow-{node_id}-{child or label}",
                )
            )
            ax.add_patch(
                Rectangle(
                    (tag_x - tag_width / 2, tag_y - 9),
                    tag_width,
                    18,
                    facecolor="white",
                    edgecolor=color,
                    lw=0.85,
                    zorder=3,
                    gid=f"tree-branch-{node_id}:{label}",
                )
            )
            ax.text(
                tag_x,
                tag_y,
                _job_label(label),
                ha="center",
                va="center",
                fontproperties=font,
                zorder=4,
            )
            if not child or (destination is not None and destination.cut_reason):
                text_width = measure(_job_label(label), font, False)[0]
                ax.plot(
                    (tag_x - text_width / 2, tag_x + text_width / 2),
                    (tag_y, tag_y),
                    color=red,
                    lw=0.8,
                    zorder=5,
                    gid=f"cut-order-{node_id}-{i}",
                )
    return figure
