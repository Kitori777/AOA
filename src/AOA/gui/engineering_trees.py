"""Small, self-contained views of completed ESM runs. Render only on demand."""

from __future__ import annotations

from dataclasses import dataclass, replace

from matplotlib.figure import Figure

from AOA.core.esm_costs import objective_value
from AOA.core.esm_project import (
    ESM_TREE_VIEW_LIMIT,
    EsmTreeNode,
    build_mopt_solution_tree,
    build_most_solution_tree,
)
from AOA.core.sheet_waste import waste_description
from AOA.gui.article_tree import build_article_tree_figure
from AOA.gui.engineering_exports import METHOD_LABELS, PROOF_LABELS

SOLUTION_TREE = "Drzewo rozwiązań"
CUT_TREE = "Drzewo z blokami O"
CUT_DETAILS = "Drzewo z obliczeniami odcięć"
TREE_MODES = (SOLUTION_TREE, CUT_TREE, CUT_DETAILS)


@dataclass(frozen=True)
class TreeView:
    example: str
    method: str
    variant: str
    machines: int
    metric: str
    order: str
    note: str
    nodes: list[EsmTreeNode]

    @property
    def title(self) -> str:
        return f"{METHOD_LABELS[self.method]} · {self.variant} — {self.example}"

    @property
    def export_name(self) -> str:
        prefix = {
            SOLUTION_TREE: "drzewo",
            CUT_TREE: "drzewo_z_blokami_o",
            CUT_DETAILS: "drzewo_z_odcieciami",
            "Ścieżka planu": "plan",
            "Pierwsza ścieżka": "pierwsza_sciezka",
            "Najlepsza ścieżka": "najlepsza_sciezka",
        }[self.variant]
        return f"{prefix}_{self.method.lower()}"

    def render(self, branch: list[EsmTreeNode] | None = None) -> Figure:
        return build_article_tree_figure(
            branch or self.nodes, method=METHOD_LABELS[self.method], title=self.title
        )


def most_tree_modes(view: TreeView, history: list[list[TreeView]]) -> dict[str, TreeView]:
    """Keep the switch tied to the selected run even after reloading the same CSV."""
    if view.method != "MOST" or view.variant not in TREE_MODES:
        return {}
    for run in reversed(history):
        if any(item is view for item in run):
            return {
                item.variant: item
                for item in run
                if item.method == "MOST" and item.variant in TREE_MODES
            }
    return {}


def _schedule_nodes(result: dict, *, backward: bool = False) -> list[EsmTreeNode]:
    """A chain of actual completions, without invented search decisions."""
    first = {
        step["job_id"]: step
        for step in result["steps"]
        if step.get("scheduled", True) and step["machine_id"] == 1
    }
    final = {
        step["job_id"]: step
        for step in result["steps"]
        if step.get("scheduled", True) and step.get("final_operation", True)
    }
    plan = result["scheduled_order"]
    order = plan[::-1] if backward else plan
    nodes = [
        EsmTreeNode(
            "B1",
            "",
            "",
            "Start",
            ("Plan wykonania\n" if backward else "Kolejność od początku\n") + " → ".join(plan),
            0,
            True,
            status="best",
        )
    ]
    sto = cost = 0.0
    for i, job_id in enumerate(order, 1):
        step = final[job_id]
        sto += step["tardiness_positive"]
        cost += step["tardiness_cost"]
        details = [
            f"Gotowość {first[job_id].get('components_ready_min', 0):g} min · "
            f"start M1 {first[job_id]['start_time']:g} min",
            f"Koniec {step['completion_time']:g} min · termin {step['deadline']:g} min",
            f"Opóźnienie {step['tardiness_positive']:g} min · koszt {step['tardiness_cost']:g} j.p.",
            f"Łącznie: STO {sto:g} min · koszt {cost:g} j.p.",
        ]
        if backward:
            # Remove the last operation and its preceding idle/setup interval.
            end = step["completion_time"]
            earlier = final[order[i]]["completion_time"] if i < len(order) else 0
            duration = step["processing_time"]
            gap = max(0, end - duration - earlier)
            deduction = f"−{gap:g}" if gap > 1e-9 else ""
            details[1] = (
                f"p={end:g}−{step['deadline']:g}={end - step['deadline']:g} · op={step['tardiness_positive']:g}"
            )
            details.insert(2, f"C′={end:g}−{duration:g}{deduction}={earlier:g} min")
            details[3] = f"Koszt zlecenia {step['tardiness_cost']:g} j.p."
        if "sheet_number" in step:
            details.append(
                f"Arkusz {step['sheet_number']} · pozostało {step['sheet_reserve_pct']:g}%"
            )
        if i == len(order):
            details.append(waste_description(result))
        nodes.append(
            EsmTreeNode(
                f"B{i + 1}",
                f"B{i}",
                job_id,
                job_id,
                "\n".join(details),
                i,
                True,
                leaf=i == len(order),
                status="best",
            )
        )
    return nodes


def tree_views(result: dict, example: str) -> list[TreeView]:
    if not result["scheduled_order"]:
        return []
    method = result["method"]
    solution = result.get("flowshop_solution")
    objective = result["objective"]
    name, unit = {"sto": ("STO", "min"), "cost": ("Koszt", "j.p."), "waste": ("Odpad", "%")}[
        objective
    ]

    def view(variant, nodes, note, *, initial=False):
        value = result["initial_objective"] if initial else objective_value(result)
        order = result["initial_order"] if initial else result["scheduled_order"]
        if result.get("unscheduled_count"):
            note += f"  ·  Poza planem: {', '.join(result['blocked_jobs'])}."
        return TreeView(
            example,
            method,
            variant,
            result["machine_count"],
            f"{name} {value:g} {unit}",
            " → ".join(order),
            note,
            nodes,
        )

    def backward_view():
        return view(
            "Opóźnienia od końca",
            _schedule_nodes(result, backward=True),
            "Odczyt gotowego planu od ostatniej pozycji  ·  op = max(0, p)\n"
            "C′ uwzględnia odjęcie czasu obróbki, przezbrojenia i oczekiwania.",
        )

    if solution is None:
        status = PROOF_LABELS.get(
            result.get("admitted_optimality_status", result.get("optimality_status")), ""
        )
        scope = "Dopuszczone zlecenia" if result.get("unscheduled_count") else "Wynik nominalny"
        note = f"{scope}  ·  {status}\nKolejność zgodna z przebiegiem produkcji."
        if result.get("sto_limit_min") is not None:
            note += f"  ·  STO {result['sto']:g} min przy limicie {result['sto_limit_min']:g} min"
        views = [view("Ścieżka planu", _schedule_nodes(result), note)]
        if result["machine_count"] == 1:
            views.append(backward_view())
        return views
    most = method == "MOST"
    nodes = (
        build_most_solution_tree(solution)
        if most
        else build_mopt_solution_tree(
            list(solution.source_jobs),
            solution=solution,
            n_machines=result["machine_count"],
            max_nodes=ESM_TREE_VIEW_LIMIT,
            show_mt=True,
        )
    )
    direction = "Budowa od końca" if nodes[0].article_lines else "Budowa od początku"
    if not most and result["machine_count"] == 2 and nodes[0].article_lines:
        direction += "  ·  Sbr to dolna granica. Wynik w liściu uwzględnia oczekiwanie na M2."
    if most:
        priority = (
            "bez opóźnienia" if result["machine_count"] == 1 else "a = 0 według dolnej granicy C"
        )
        direction += f"  ·  Najpierw {priority}  ·  W grupie rosnąco według q = p + r"
    status = result["search_status"]
    summary = [status[:1].upper() + status[1:], f"STO {result['sto']:g} min"]
    if result["objective"] == "cost" or result["total_tardiness_cost"] != result["sto"]:
        summary.append(f"Koszt {result['total_tardiness_cost']:g} j.p.")
    if result.get("total_waste_kg") or result.get("sheet_waste_pct") is not None:
        summary.append(waste_description(result))
    first = ""
    if most:
        first = f"Pierwszy plan {result['initial_objective']:g} {unit}"
        summary.extend([first, f"Odwiedzone stany {result['search_states']}"])
    note = "  ·  ".join(summary) + "\n" + direction
    full_note = note
    if most:
        optimal = sum(n.chosen and n.leaf for n in nodes)
        if optimal > 1:
            full_note += f"\nWidoczne plany optymalne: {optimal}  ·  To samo minimum ({name})."
            full_note += " O wyborze planu decydują następnie odpad i czas zakończenia."
        if result.get("ties_truncated"):
            full_note += "\nOsiągnięto limit prezentacji remisów. Mogą istnieć inne równorzędne plany."
    views = [view(SOLUTION_TREE, nodes, full_note)]
    if most:
        if any(n.cut_orders for n in nodes):
            detailed = build_most_solution_tree(solution, show_cut_blocks=True)
            variant = CUT_TREE if any(n.cut_reason for n in detailed) else CUT_DETAILS
            views.append(view(variant, detailed, full_note))
        views.append(
            view(
                "Pierwsza ścieżka",
                build_most_solution_tree(solution, initial_path_only=True, show_mt=False),
                f"{first}\n{direction}",
                initial=True,
            )
        )
    # Keep block IDs from the full tree so the same decision can be located in both panels.
    best = [
        replace(
            n, cut_orders=(), article_lines=n.article_lines[:2] if not n.leaf else n.article_lines
        )
        for n in nodes
        if n.chosen and n.status != "alternative"
    ]
    if best:
        views.append(view("Najlepsza ścieżka", best, note))
    if result["machine_count"] == 1 and not nodes[0].article_lines:
        views.append(backward_view())
    return views
