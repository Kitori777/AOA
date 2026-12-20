"""Existing engineering waste mode: minimize sheet waste within STOmin + epsilon.

The original single-machine paper is generalized using the existing flow-shop
timing recurrence. Search traces describe this forward search, not the paper's
backward block numbering. No dominance across different sheet reserves is used.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from math import ceil, isfinite
from time import perf_counter

from AOA.core.engineering_methods import ready_edd_dispatch
from AOA.core.flowshop import (
    FlowShopResult,
    advance_flowshop,
    evaluate_flowshop,
    flowshop_key,
    flowshop_order,
    solve_flowshop,
    validate_flowshop,
)
from AOA.core.optimization.models import Job
from AOA.core.sheet_waste import attach_sheet_usage, evaluate_sheet_usage


def validate_sheet_jobs(jobs: Sequence[Job], epsilon_min: float) -> list[float]:
    if isinstance(epsilon_min, bool) or not isfinite(epsilon_min) or epsilon_min < 0:
        raise ValueError("ε musi być skończoną, nieujemną liczbą minut STO.")
    if any(j.stock_status == "UNSCHEDULABLE" for j in jobs):
        raise ValueError("Odpad arkuszy wymaga pełnego planu: uzupełnij brakujące komponenty.")
    if len({j.material for j in jobs}) > 1:
        raise ValueError("Model MPER 2014 wymaga jednego zgodnego materiału/grubości arkuszy.")
    areas = []
    for job in jobs:
        area = getattr(job, "sheet_area_pct", None)
        if area is None:
            raise ValueError(
                f"{job.job_id}: brak powierzchnia_arkusza_pct. Wczytaj przykład MPER 2014 lub uzupełnij powierzchnie."
            )
        loss = getattr(job, "sheet_loss_pct", 0.0)
        evaluate_sheet_usage([area], losses_pct=[loss])
        areas.append(area + loss)
    return areas


def sheet_evaluation(
    order: Sequence[Job], *, n_machines: int, minimum_sto: float, epsilon_min: float
) -> dict:
    result = evaluate_flowshop(order, n_machines=n_machines, objective="sto")
    validate_sheet_jobs(order, epsilon_min)
    attach_sheet_usage(result, order)
    limit = minimum_sto + epsilon_min
    if not isfinite(limit):
        raise ValueError("Minimum STO + ε przekracza zakres obliczeń.")
    result.update(
        objective="waste",
        waste_model="sheets",
        minimum_sto_min=minimum_sto,
        epsilon_min=epsilon_min,
        sto_limit_min=limit,
        within_sto_limit=result["sto"] <= limit + 1e-9,
    )
    return result


def evaluate_sheet_methods(
    jobs: Sequence[Job],
    methods: list[str],
    *,
    n_machines: int,
    epsilon_min: float = 10.0,
    time_limit_s: float = 10.0,
    max_states: int = 100_000,
    on_method: Callable[[str], None] | None = None,
) -> list[dict]:
    validate_flowshop(jobs, n_machines)
    areas = validate_sheet_jobs(jobs, epsilon_min)
    if "ROBUST_MC" in methods:
        raise ValueError(
            "W trybie Odpad arkuszy odznacz Robust Monte Carlo: limit ε dotyczy harmonogramu deterministycznego."
        )
    if on_method is not None:
        on_method("STO_MIN")
    started = perf_counter()
    baseline = solve_flowshop(
        jobs,
        n_machines=n_machines,
        objective="sto",
        time_limit_s=time_limit_s,
        max_states=max_states,
    )
    if not baseline.confirmed:
        raise ValueError(
            "Nie potwierdzono minimum STO w limicie obliczeń. Nie można wyznaczyć wiarygodnego progu ε."
        )
    minimum = baseline.evaluation["sto"]
    limit = minimum + epsilon_min
    if not isfinite(limit):
        raise ValueError("Minimum STO + ε przekracza zakres obliczeń.")
    by_id = {j.job_id: i for i, j in enumerate(jobs)}
    incumbent = tuple(by_id[name] for name in baseline.evaluation["order"])

    def evaluate(order: tuple[int, ...]) -> dict:
        return sheet_evaluation(
            [jobs[i] for i in order],
            n_machines=n_machines,
            minimum_sto=minimum,
            epsilon_min=epsilon_min,
        )

    best = evaluate(incumbent)
    best_order = incumbent
    solved = FlowShopResult(evaluation={}, source_jobs=tuple(jobs))
    candidates_kept: list[dict] = []
    eligible_count = 0
    total_area = sum(areas)
    total_loss = sum(getattr(job, "sheet_loss_pct", 0.0) for job in jobs)
    useful_area = total_area - total_loss

    def visit(
        path: tuple[int, ...],
        mask: int,
        ends: tuple[float, ...],
        sto: float,
        sheets: int,
        reserve: float,
        closed: float,
    ) -> None:
        nonlocal best, best_order, eligible_count
        if solved.stop_reason:
            return
        if (
            baseline.visited + solved.visited >= max_states
            or perf_counter() - started >= time_limit_s
        ):
            solved.stop_reason = (
                "limit stanow" if baseline.visited + solved.visited >= max_states else "limit czasu"
            )
            return
        solved.visited += 1
        remaining_area = sum(areas[i] for i in range(len(jobs)) if mask & (1 << i))
        extra = max(0, ceil((remaining_area - reserve - 1e-9) / 100))
        lower_waste = max(closed + total_loss, (sheets + extra) * 100 - useful_area, 0.0)
        # Ignoring competition and all future setups gives an optimistic STO bound.
        lower_sto = sto
        for i, job in enumerate(jobs):
            if mask & (1 << i):
                upstream = job.components_ready_h
                for ready, duration in zip(ends, job.machine_times[:n_machines], strict=True):
                    upstream = max(ready, upstream) + duration
                lower_sto += max(0.0, upstream - job.deadline)
        cut = lower_sto > limit + 1e-9 or lower_waste > best["sheet_waste_pct"] + 1e-9
        state = {
            "available": ends,
            "sto": sto,
            "objective_value": closed + reserve + total_loss
            if mask == 0
            else closed + sum(getattr(jobs[i], "sheet_loss_pct", 0.0) for i in path),
            "bound": lower_waste,
            "status": "pruned" if cut else "visited",
            "cut_reason": "STO > minimum + ε"
            if lower_sto > limit + 1e-9
            else "dolna granica odpadu",
            "sheets": sheets,
            "reserve": reserve,
        }
        if len(solved.trace) < 2500:
            solved.trace[path] = state
        if cut:
            solved.pruned += 1
            return
        if mask == 0:
            solved.leaves += 1
            result = evaluate(path)
            if result["within_sto_limit"]:
                eligible_count += 1
                if len(candidates_kept) < 100:
                    candidates_kept.append(
                        {
                            "order": result["order"],
                            "sto": sto,
                            "sheet_waste_pct": result["sheet_waste_pct"],
                            "sheets_used": sheets,
                        }
                    )
                if (*flowshop_key(result), tuple(result["order"])) < (
                    *flowshop_key(best),
                    tuple(best["order"]),
                ):
                    best, best_order = result, path
                    solved.improvements += 1
                    state["status"] = "improved"
            return
        for i, job in enumerate(jobs):
            if mask & (1 << i):
                next_ends, _ = advance_flowshop(ends, job, jobs[path[-1]] if path else None)
                next_sheets, next_reserve, next_closed = sheets, reserve, closed
                if next_sheets == 0 or areas[i] > next_reserve + 1e-9:
                    next_closed += next_reserve
                    next_sheets += 1
                    next_reserve = 100.0
                next_reserve = max(0, next_reserve - areas[i])
                visit(
                    (*path, i),
                    mask ^ (1 << i),
                    next_ends,
                    sto + max(0, next_ends[-1] - job.deadline),
                    next_sheets,
                    next_reserve,
                    next_closed,
                )
                if solved.stop_reason:
                    break

    visit((), (1 << len(jobs)) - 1, (0.0,) * n_machines, 0.0, 0, 0.0, 0.0)
    solved.confirmed = not solved.stop_reason
    solved.lower_bound = (
        best["sheet_waste_pct"]
        if solved.confirmed
        else max(total_loss, ceil((total_area - 1e-9) / 100) * 100 - useful_area)
    )
    # Preserve the full incumbent even if the trace was capped or time ran out.
    ends = (0.0,) * n_machines
    sto = 0.0
    for depth in range(len(best_order) + 1):
        path = best_order[:depth]
        usage = evaluate_sheet_usage(
            [float(getattr(jobs[i], "sheet_area_pct", 0)) for i in path],
            losses_pct=[getattr(jobs[i], "sheet_loss_pct", 0.0) for i in path],
        )
        reserve = usage.assignments[-1]["sheet_reserve_pct"] if usage.assignments else 0.0
        original = solved.trace.get(path)
        solved.trace[path] = {
            "available": ends,
            "sto": sto,
            "objective_value": usage.waste_pct
            if depth == len(best_order)
            else usage.waste_pct - reserve,
            "bound": solved.lower_bound,
            "status": "best",
            "origin": "search" if original else "incumbent",
            "sheets": usage.sheets,
            "reserve": reserve,
        }
        if depth < len(best_order):
            i = best_order[depth]
            ends, _ = advance_flowshop(ends, jobs[i], jobs[path[-1]] if path else None)
            sto += max(0.0, ends[-1] - jobs[i].deadline)
    solved.elapsed_s = perf_counter() - started
    best.update(
        search_status="optimum potwierdzone"
        if solved.confirmed
        else "najlepszy znaleziony; optimum niepotwierdzone",
        search_stop_reason=solved.stop_reason,
        epsilon_candidates=candidates_kept,
        visited_eligible_count=eligible_count,
        trace_limit=2500,
        search_visited=solved.visited,
        search_pruned=solved.pruned,
    )
    solved.evaluation = best

    def improve(order: tuple[int, ...]) -> dict:
        current = evaluate(order)
        for _ in range(2):
            if perf_counter() - started >= time_limit_s:
                break
            winner, winner_order = current, order
            for i in range(len(order)):
                rest = order[:i] + order[i + 1 :]
                for position in range(len(order)):
                    trial = rest[:position] + (order[i],) + rest[position:]
                    candidate = evaluate(trial)
                    if (*flowshop_key(candidate), tuple(candidate["order"])) < (
                        *flowshop_key(winner),
                        tuple(winner["order"]),
                    ):
                        winner, winner_order = candidate, trial
            if winner_order == order:
                break
            current, order = winner, winner_order
        return current

    results = []
    for method in dict.fromkeys(methods):
        if on_method is not None:
            on_method(method)
        if method == "MOPT":
            result = dict(best)
            result["flowshop_solution"] = solved
        elif method in {"MT", "MO", "MZO"}:
            result = evaluate(
                tuple(by_id[j.job_id] for j in flowshop_order(jobs, method, n_machines))
            )
        else:
            if method == "COMPONENT_READY_EDD":
                primary = tuple(by_id[j.job_id] for j in ready_edd_dispatch(jobs, n_machines))
            elif method == "ECO_WASTE":
                primary = tuple(
                    sorted(
                        range(len(jobs)),
                        key=lambda i: (-areas[i], jobs[i].deadline, jobs[i].job_id),
                    )
                )
            else:
                raise ValueError(f"Metoda {method} nie obsługuje odpadu arkuszy.")
            # Always keep a feasible seed, including when the improvement budget expires.
            seeds = dict.fromkeys((primary, incumbent, tuple(range(len(jobs)))))
            result = min((improve(order) for order in seeds), key=flowshop_key)
            result["heuristic_seed"] = [jobs[i].job_id for i in primary]
        result.update(
            method=method,
            elapsed_s=perf_counter() - started,
            optimality_status=(
                "OUTSIDE_STO_LIMIT"
                if not result["within_sto_limit"]
                else "OPTIMAL_CONFIRMED"
                if solved.confirmed and flowshop_key(result) == flowshop_key(best)
                else "GAP_TO_OPTIMUM"
                if solved.confirmed
                else "BEST_KNOWN"
            ),
        )
        results.append(result)
    results.sort(key=lambda r: (*flowshop_key(r), r["method"]))
    return results
