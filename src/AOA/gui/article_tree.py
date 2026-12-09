"""Draw the block-and-arrow notation used in the scheduling papers."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from textwrap import wrap

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.patches import FancyArrowPatch, Rectangle
from matplotlib.path import Path
from matplotlib.textpath import TextToPath

from AOA.core.esm_project import EsmTreeNode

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


def build_article_tree_figure(nodes: list[EsmTreeNode], *, method: str = "MOpt") -> Figure:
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
    widths: dict[str, float] = {}
    box_heights: dict[str, float] = {}
    heights: dict[int, float] = defaultdict(float)
    label_widths: dict[str, float] = {}
    for node in nodes:
        # Keep individual formulas intact when there are many candidates.
        if article:
            first, candidates, *result = node.article_lines
            parts = re.split(r", (?=p\()", candidates)
            grouped: list[str] = []
            for part in parts:
                joined = f"{grouped[-1]}, {part}" if grouped else part
                formula = _formula(joined)
                if grouped and measure(formula, font, "$" in formula)[0] <= 295:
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
                node.edge_label or "Przepływ od początku",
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
            measure(line, font, "$" in line)[0] + (prefix if i == 0 else 0)
            for i, line in enumerate(text)
        )
        box_heights[node.node_id] = 16 + 14 * len(text)
        heights[node.depth] = max(heights[node.depth], box_heights[node.node_id])
        for label in (*node.cut_orders, node.edge_label):
            label_widths[label] = max(24, measure(_job_label(label), font, False)[0] + 12)

    branches = {
        node.node_id: sorted(
            [(child.edge_label, child.node_id) for child in children[node.node_id]]
            + [(label, "") for label in node.cut_orders]
        )
        for node in nodes
    }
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
    top = 42
    figure = Figure(figsize=(width / 72, (top - bottom) / 72), dpi=110)
    FigureCanvasAgg(figure)
    ax = figure.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, width), ylim=(bottom, top))
    ax.set_axis_off()
    title = "Drzewo rozwiazania MOpt" if article else "Drzewo MOpt · przepływ od początku"
    if method == "MOST":
        title = "Drzewo rozwiązania MOST"
    ax.set_title(
        title,
        y=1 - 24 / (top - bottom),
        pad=0,
        fontsize=11,
        fontfamily="serif",
    )
    by_id = {node.node_id: node for node in nodes}
    green, yellow, red = "#16803c", "#b47700", "#b52222"
    for node in nodes:
        node_id = node.node_id
        x = centers[node_id]
        y = tops[node.depth]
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
            ax.text(
                left + 9 + (shift if i == 0 else 0),
                y - 9 - i * 14,
                line,
                va="top",
                fontproperties=font,
            )

        spokes = branches[node_id]
        tags_width = sum(label_widths[label] for label, _ in spokes)
        gaps = max(0, len(spokes) - 1)
        gap = max(8, (0.78 * box_width - tags_width) / max(1, gaps))
        tag_left = x - (tags_width + gap * gaps) / 2
        for i, ((label, child), end_x) in enumerate(zip(spokes, ends[node_id], strict=True)):
            destination = by_id.get(child)
            color = (
                green
                if destination and destination.chosen
                else yellow
                if destination and destination.mt_reference
                else red
            )
            tag_width = label_widths[label]
            tag_x = tag_left + tag_width / 2
            tag_left += tag_width + gap
            start_y = y - row_height
            tag_y = start_y - 21
            ax.plot((tag_x, tag_x), (y - box_height, tag_y + 9), color=color, lw=1.2)
            stem = (tag_x, tag_y - 9)
            if child:
                # The diagonal starts below all cutoff tips on this level.
                end_y = tops[node.depth + 1]
                route = [stem, (tag_x, start_y - 47), (end_x, end_y + 7), (end_x, end_y)]
            else:
                route = [stem, (tag_x, start_y - 41)]
            ax.add_patch(
                FancyArrowPatch(
                    path=Path(route),
                    arrowstyle="-|>",
                    linewidth=1.1,
                    mutation_scale=9,
                    joinstyle="round",
                    capstyle="round",
                    color=color,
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
