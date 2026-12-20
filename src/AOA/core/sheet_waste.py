"""Next-fit sheet accounting from Dylewski/Jardzioch, MPER 2014, stage IV.

Percentages refer to the area of ONE standard sheet; total scrap can exceed
100%. The model uses compatible sheets and whole, indivisible orders. It is
an area model, not geometric nesting or a conversion to mass.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class SheetUsage:
    sheets: int
    waste_pct: float
    assignments: tuple[dict, ...]


def evaluate_sheet_usage(
    areas_pct: Sequence[float], *, losses_pct: Sequence[float] | None = None
) -> SheetUsage:
    losses = list(losses_pct) if losses_pct is not None else [0.0] * len(areas_pct)
    if len(losses) != len(areas_pct):
        raise ValueError("Każde zlecenie musi mieć określoną dodatkową stratę arkusza.")
    sheets = 0
    reserve = 0.0
    closed_waste = 0.0
    rows = []
    for area, loss in zip(areas_pct, losses, strict=True):
        if isinstance(area, bool) or not isfinite(area) or not 0 < area <= 100:
            raise ValueError(
                "Powierzchnia zlecenia musi być skończona, większa od 0 i do 100% arkusza."
            )
        if isinstance(loss, bool) or not isfinite(loss) or loss < 0 or area + loss > 100:
            raise ValueError(
                "Powierzchnia wyrobu i dodatkowa strata muszą mieścić się na jednym arkuszu (do 100%)."
            )
        footprint = area + loss
        discarded = 0.0
        if sheets == 0 or footprint > reserve + 1e-9:
            discarded = reserve
            closed_waste += reserve
            sheets += 1
            reserve = 100.0
        reserve = max(0.0, reserve - footprint)
        closed_waste += loss
        rows.append(
            {
                "sheet_number": sheets,
                "sheet_area_pct": area,
                "sheet_loss_pct": loss,
                "sheet_footprint_pct": footprint,
                "sheet_reserve_pct": reserve,
                "sheet_discarded_pct": discarded,
            }
        )
    if rows:
        rows[-1]["sheet_discarded_pct"] += reserve
    return SheetUsage(sheets, closed_waste + reserve, tuple(rows))


def attach_sheet_usage(result: dict, jobs: Sequence) -> dict:
    """Account for useful output, process losses and residual area separately."""
    by_id = {job.job_id: job for job in jobs}
    order = [by_id[name] for name in result["scheduled_order"]]
    if not all(getattr(job, "sheet_area_pct", None) is not None for job in order):
        return result
    if len({job.material for job in order}) > 1:
        # A remainder of one material cannot be reused for another.
        return result
    usage = evaluate_sheet_usage(
        [job.sheet_area_pct for job in order],
        losses_pct=[getattr(job, "sheet_loss_pct", 0.0) for job in order],
    )
    loss = sum(getattr(job, "sheet_loss_pct", 0.0) for job in order)
    result.update(
        sheet_waste_pct=usage.waste_pct,
        sheets_used=usage.sheets,
        sheet_process_loss_pct=loss,
        sheet_unused_pct=max(0.0, usage.waste_pct - loss),
    )
    assignments = dict(zip(result["scheduled_order"], usage.assignments, strict=True))
    for step in result["steps"]:
        if step.get("scheduled") and step.get("final_operation"):
            step.update(assignments[step["job_id"]])
    return result


def waste_description(result: dict) -> str:
    if result.get("scheduled_order") == []:
        return "brak dopuszczonych zleceń, odpad niewyznaczony"
    if "sheet_waste_pct" in result:
        text = f"odpad {result['sheet_waste_pct']:g}% arkusza; arkusze: {result['sheets_used']}"
        if result.get("total_waste_kg"):
            text += f", odpad masowy {result['total_waste_kg']:g} kg"
        return text
    return f"odpad {result.get('total_waste_kg', 0):g} kg"
