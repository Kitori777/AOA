"""Backward branch-and-bound ordered by the MOST reserve rule."""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from itertools import pairwise, permutations
from math import isfinite
from time import perf_counter

from AOA.core.esm_costs import DelayPenalty, job_penalty, objective_value
from AOA.core.flowshop import (
    ESM_TREE_VIEW_LIMIT,
    FlowShopResult,
    changeover_factor,
    evaluate_flowshop,
    flowshop_order,
    validate_flowshop,
)
from AOA.core.optimization.models import Job

MOST_REQUIREMENTS = (
    "MOST wymaga od 1 do 8 maszyn, kryterium STO lub kosztu oraz zleceń gotowych od chwili 0 "
    "bez czasów przezbrojeń."
)


def most_available(jobs: Sequence[Job], n_machines: int, objective: str) -> bool:
    return (
        1 <= n_machines <= 8
        and objective in {"sto", "cost"}
        and all(
            job.stock_status == "READY"
            and not (job.components_ready_h or job.setup_time)
            and not any(getattr(job, "machine_setup_times", ()))
            and not getattr(job, "setup_transitions", ())
            for job in jobs
        )
    )


@dataclass(frozen=True)
class MostCandidate:
    index: int
    tardiness: float
    reserve: float
    charge: float
    completion_bound: float

    @property
    def priority(self) -> float:
        return self.charge + self.reserve


def solve_most(
    jobs: Sequence[Job],
    *,
    n_machines: int = 1,
    objective: str = "sto",
    time_limit_s: float = 10.0,
    max_states: int = 100_000,
) -> FlowShopResult:
    """Use reserve for branch ordering and actual penalties for safe pruning."""
    if not most_available(jobs, n_machines, objective):
        raise ValueError(MOST_REQUIREMENTS)
    validate_flowshop(jobs, n_machines)
    if not isfinite(time_limit_s) or time_limit_s < 0 or max_states < 0:
        raise ValueError("Limity obliczeń muszą być nieujemne i skończone.")

    started = perf_counter()
    operations = [j.machine_times[:n_machines] for j in jobs]
    durations = [times[0] for times in operations]
    downstream = [sum(times[1:]) for times in operations]
    heads = [tuple(sum(times[:k]) for k in range(n_machines)) for times in operations]
    penalties = [job_penalty(j) if objective == "cost" else DelayPenalty() for j in jobs]
    reserves = [
        j.deadline + p.grace_min - duration - tail
        for j, p, duration, tail in zip(jobs, penalties, durations, downstream, strict=True)
    ]
    all_jobs = tuple(range(len(jobs)))
    result = FlowShopResult(evaluation={}, source_jobs=tuple(jobs))
    rates = [p.rate_per_min for p in penalties]
    dues = [job.deadline + p.grace_min for job, p in zip(jobs, penalties, strict=True)]
    fixed_waste = not any(job.changeover_waste_kg for job in jobs)
    base_waste = sum(job.waste_kg for job in jobs)
    transitions = (
        tuple(tuple(changeover_factor(a, b) * b.changeover_waste_kg for b in jobs) for a in jobs)
        if not fixed_waste
        else ()
    )

    def advance(i: int, available: list[float]) -> float:
        upstream = 0.0
        for k, duration in enumerate(operations[i]):
            upstream = available[k] = max(available[k], upstream) + duration
        return upstream

    @cache
    def prefix_availability(prefix: tuple[int, ...]) -> tuple[float, ...]:
        ends = [0.0] * n_machines
        if prefix:
            ends[0] = sum(durations[i] for i in prefix)
            for k in range(1, n_machines):
                ends[k] = max(
                    ends[k - 1] + min(operations[i][k] for i in prefix),
                    min(heads[i][k] for i in prefix) + sum(operations[i][k] for i in prefix),
                )
        return tuple(ends)

    @cache
    def candidates(remaining: tuple[int, ...], total: float) -> tuple[MostCandidate, ...]:
        rows = []
        for i in remaining:
            completion = total
            if n_machines > 1:
                prefix = tuple(j for j in remaining if j != i)
                completion = advance(i, list(prefix_availability(prefix)))
            difference = max(0.0, completion - dues[i])
            rows.append(
                MostCandidate(
                    i,
                    difference,
                    reserves[i],
                    penalties[i].charge(completion, jobs[i].deadline),
                    completion,
                )
            )
        return tuple(
            sorted(rows, key=lambda row: (row.tardiness > 0, row.priority, jobs[row.index].job_id))
        )

    def evaluate(backward: tuple[int, ...]) -> dict:
        return evaluate_flowshop(
            [jobs[i] for i in reversed(backward)], n_machines=n_machines, objective=objective
        )

    def score_order(backward: tuple[int, ...]) -> tuple[float, float, float]:
        available = [0.0] * n_machines
        score = waste = 0.0
        previous = None
        for i in reversed(backward):
            job = jobs[i]
            score += penalties[i].charge(advance(i, available), job.deadline)
            waste += job.waste_kg
            if not fixed_waste:
                waste += changeover_factor(previous, job) * job.changeover_waste_kg
            previous = job
        return round(score, 9), round(waste, 9), round(available[-1], 9)

    def block(remaining: tuple[int, ...], accumulated: float) -> dict:
        total = sum(durations[i] for i in remaining)
        rows = candidates(remaining, total)
        return {
            "remaining_time": total,
            "accumulated": accumulated,
            "candidates": rows,
            "bound": accumulated + min(row.charge for row in rows),
            "cuts": {},
            "choice_cuts": set(),
        }

    # The first full path supplies a feasible result even with a zero search budget.
    seed_trace = result.initial_trace
    remaining = all_jobs
    path: tuple[int, ...] = ()
    accumulated = 0.0
    while remaining:
        state = block(remaining, accumulated)
        seed_trace[path] = state
        first = state["candidates"][0]
        remaining = tuple(i for i in remaining if i != first.index)
        path += (first.index,)
        accumulated += first.charge
    best_key = score_order(path)
    first_plan_s = best_found_s = perf_counter() - started
    best_found_states = 0
    best_order = path
    prefixes_of_seed = set(seed_trace)
    initial_path = path
    # On one machine the first MOST plan sets the limit. A different method's
    # solution would close branches before MOST reaches its own better leaf.
    if n_machines > 1:
        by_id = {job.job_id: i for i, job in enumerate(jobs)}
        seeds = [flowshop_order(jobs, method, n_machines) for method in ("MT", "MO", "MZO")]
        if not fixed_waste:
            seeds.append(
                sorted(jobs, key=lambda job: (job.material, job.shape, job.deadline, job.job_id))
            )
        for order in seeds:
            candidate = tuple(by_id[job.job_id] for job in reversed(order))
            key = score_order(candidate)
            if key < best_key:
                if key[0] < best_key[0]:
                    best_found_s = perf_counter() - started
                best_key, best_order = key, candidate
    if n_machines >= 3 and len(jobs) >= 6:
        # A stronger incumbent matters when several stages can delay a
        # promising tail. Try relocating jobs before proving the result.
        improved = True
        while improved and perf_counter() - started < time_limit_s:
            improved = False
            for i in reversed(range(len(jobs))):
                for position in reversed(range(len(jobs))):
                    if position == i:
                        continue
                    rest = best_order[:i] + best_order[i + 1 :]
                    candidate = (*rest[:position], best_order[i], *rest[position:])
                    key = score_order(candidate)
                    if key < best_key:
                        if key[0] < best_key[0]:
                            best_found_s = perf_counter() - started
                        best_key, best_order = key, candidate
                        improved = True
    best_path = best_order[:-1]
    prefixes_of_seed.update(best_path[:i] for i in range(len(best_path) + 1))

    @cache
    def prefix_bound(prefix: tuple[int, ...]) -> tuple[tuple[float, ...], float]:
        available = list(prefix_availability(prefix))
        score = 0.0
        if n_machines >= 4 and len(jobs) >= 6 and 1 < len(prefix) <= 4:
            # Enumerating a handful of prefix permutations once per subset
            # gives exact per-stage minima and an exact prefix score bound.
            earliest = [float("inf")] * n_machines
            minimum = float("inf")
            for order in permutations(prefix):
                ends = [0.0] * n_machines
                score = sum(penalties[i].charge(advance(i, ends), jobs[i].deadline) for i in order)
                minimum = min(minimum, score)
                earliest = [min(a, b) for a, b in zip(earliest, ends, strict=True)]
            return tuple(earliest), minimum
        if prefix:
            score = min(
                penalties[i].charge(
                    max(available[-1], available[0] + downstream[i]), jobs[i].deadline
                )
                for i in prefix
            )
            if n_machines >= 3:
                # The rth completion on any stage needs at least the r
                # shortest operations there, plus optimistic head and tail.
                ranked = [0.0] * len(prefix)
                for k in range(n_machines):
                    tail = min(sum(operations[i][k + 1 :]) for i in prefix)
                    end = min(heads[i][k] for i in prefix)
                    for rank, duration in enumerate(sorted(operations[i][k] for i in prefix)):
                        end += duration
                        ranked[rank] = max(ranked[rank], end + tail)
                available[-1] = max(available[-1], ranked[-1])
                ranked_score = sum(
                    max(0.0, end - due)
                    for end, due in zip(ranked, sorted(dues[i] for i in prefix), strict=True)
                ) * min(rates[i] for i in prefix)
                score = max(score, ranked_score)
        return tuple(available), score

    def suffix_bound(suffix: tuple[int, ...], prefix: tuple[int, ...]) -> tuple[float, float]:
        ends, score = prefix_bound(prefix)
        available = list(ends)
        for i in reversed(suffix):
            score += penalties[i].charge(advance(i, available), jobs[i].deadline)
        return score, available[-1]

    @cache
    def prefix_waste_bound(prefix: tuple[int, ...]) -> float:
        # A path through all remaining jobs must pay at least the weight
        # of a spanning tree, using the cheaper direction for each edge.
        first, *rest = prefix
        costs = {i: min(transitions[first][i], transitions[i][first]) for i in rest}
        total = 0.0
        while costs:
            i = min(costs, key=costs.__getitem__)
            total += costs.pop(i)
            for j in costs:
                costs[j] = min(costs[j], transitions[i][j], transitions[j][i])
        return total

    # Branches which can tie but cannot improve the chosen schedule are
    # explored after the proof, within the remaining display and search budgets.
    deferred: deque[tuple[tuple[int, ...], tuple[int, ...], float, float]] = deque()
    trace_limit = 500
    collecting_ties = False
    ties_truncated = False

    def cut(state: dict, index: int, partial: float, bound: float) -> None:
        state["cuts"][index] = (bound, best_key[0])
        if round(partial, 9) <= best_key[0]:
            state["choice_cuts"].add(index)
        result.pruned += 1

    def visit(path: tuple[int, ...], remaining: tuple[int, ...], accumulated: float) -> None:
        nonlocal best_key, best_path, best_found_s, best_found_states, ties_truncated
        state_limit = result.visited >= max_states
        time_limit = perf_counter() - started >= time_limit_s
        if collecting_ties and (
            len(result.trace) >= ESM_TREE_VIEW_LIMIT or state_limit or time_limit
        ):
            ties_truncated = True
            return
        if state_limit:
            result.stop_reason = "limit stanów"
            return
        if time_limit:
            result.stop_reason = "limit czasu"
            return
        result.visited += 1
        state = block(remaining, accumulated)
        # A sibling may improve the incumbent before this block is revisited.
        state["entry_limit"] = best_key[0]
        if len(result.trace) < trace_limit:
            result.trace[path] = state
        rows = state["candidates"]
        if len(rows) == 1:
            result.leaves += 1
            key = score_order((*path, rows[0].index))
            state["score"] = key[0]
            if key < best_key:
                if key[0] < best_key[0]:
                    best_found_s = perf_counter() - started
                    best_found_states = result.visited
                best_key, best_path = key, path
                result.improvements += 1
            return
        interchangeable = n_machines == 1 and fixed_waste and all(r.tardiness == 0 for r in rows)
        for row in rows:
            next_score = accumulated + row.charge
            child = (*path, row.index)
            rest = tuple(i for i in remaining if i != row.index)
            bound = next_score
            threshold, _, end_bound = best_key
            if n_machines > 1:
                if len(rest) == 1:
                    bound, end_bound = suffix_bound((*child, rest[0]), ())
                else:
                    bound, end_bound = suffix_bound(child, rest)
            # On one machine compare only the charge of this decision.
            # The next job's penalty belongs in the child block.
            higher = round(bound, 9) > threshold
            tie = False
            if (
                not collecting_ties
                and n_machines > 1
                and round(bound, 9) == threshold
                and child not in prefixes_of_seed
            ):
                waste = base_waste
                if not fixed_waste:
                    waste += prefix_waste_bound(rest)
                    waste += min(transitions[i][row.index] for i in rest)
                    waste += sum(transitions[a][b] for b, a in pairwise(child))
                tie = (round(waste, 9), round(end_bound, 9)) >= best_key[1:]
            # The first MOST descent was already evaluated before trying MT/MO/MZO.
            # A better external incumbent must not turn its edges into cuts.
            if child not in seed_trace and higher:
                cut(state, row.index, next_score, bound)
                continue
            if not collecting_ties and (tie or (interchangeable and row != rows[0])):
                if path in result.trace:
                    deferred.append((child, rest, next_score, bound))
                else:
                    ties_truncated = True
                continue
            visit(child, rest, next_score)
            if result.stop_reason or (collecting_ties and ties_truncated):
                break

    visit((), all_jobs, 0.0)
    collecting_ties = True
    while deferred and not result.stop_reason:
        child, rest, partial, bound = deferred.popleft()
        if round(bound, 9) > best_key[0]:
            cut(result.trace[child[:-1]], child[-1], partial, bound)
        elif not ties_truncated:
            visit(child, rest, partial)
    remaining = all_jobs
    accumulated = 0.0
    for depth in range(len(best_path) + 1):
        prefix = best_path[:depth]
        if prefix not in result.trace:
            result.trace[prefix] = seed_trace.get(prefix) or block(remaining, accumulated)
        if depth < len(best_path):
            i = best_path[depth]
            row = next(row for row in result.trace[prefix]["candidates"] if row.index == i)
            accumulated += row.charge
            remaining = tuple(j for j in remaining if j != i)

    best = evaluate((*best_path, remaining[0]))
    initial = (
        best
        if tuple(best["scheduled_order"]) == tuple(jobs[i].job_id for i in reversed(initial_path))
        else evaluate(initial_path)
    )
    result.confirmed = not result.stop_reason
    result.lower_bound = objective_value(best) if result.confirmed else result.trace[()]["bound"]
    result.elapsed_s = perf_counter() - started
    result.evaluation = {
        **best,
        "method": "MOST",
        "optimality_status": "OPTIMAL_CONFIRMED" if result.confirmed else "BEST_KNOWN",
        "search_status": "optimum potwierdzone" if result.confirmed else "optimum niepotwierdzone",
        "search_stop_reason": result.stop_reason,
        "search_states": result.visited,
        "search_pruned": result.pruned,
        "search_improvements": result.improvements,
        "ties_truncated": ties_truncated,
        "first_plan_s": first_plan_s,
        "best_found_s": best_found_s,
        "best_found_states": best_found_states,
        "lower_bound": result.lower_bound,
        "initial_sto": initial["sto"],
        "initial_objective": objective_value(initial),
        "initial_order": initial["scheduled_order"],
    }
    return result
