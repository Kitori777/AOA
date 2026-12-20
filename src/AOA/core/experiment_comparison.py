"""Short reproducible comparisons for the built-in teaching files."""

from dataclasses import dataclass
from itertools import permutations
from pathlib import Path

from AOA.core.engineering_study import supplier_options
from AOA.core.esm_project import evaluate_esm_methods, load_esm_jobs, prepare_esm_flow_jobs
from AOA.core.flowshop import FlowShopJob
from AOA.core.study_replay import Replay, StudyConfig


@dataclass
class ExamplePlan:
    caption: str
    machines: int
    run: dict
    purchase: float = 0

    @property
    def setup(self):
        return sum(b - a for step in self.run["steps"] for a, b in step["setup"])


def _replay(jobs, machines):
    prepared = prepare_esm_flow_jobs(jobs, n_machines=machines)
    prepared = [j if isinstance(j, FlowShopJob) else FlowShopJob(**vars(j)) for j in prepared]
    # Isolate scheduling effects in the deterministic examples.
    return Replay(prepared, StudyConfig(loss_kg=0))


def _best_continuation(replay, fixed, remaining, events):
    if len(remaining) > 5:
        raise ValueError("Ten przykład porównuje najwyżej pięć pozostałych zleceń.")
    plans = (replay.simulate((*fixed, *tail), events, False) for tail in permutations(remaining))
    return min(plans, key=lambda r: (r["sto"], r["end"], r["order"]))


def compare_example(path: Path) -> list[ExamplePlan]:
    """Use original CSV settings independently of any changes in the main editor."""
    jobs = load_esm_jobs(path)
    machines = len(jobs[0].machine_times) or 1
    key = path.stem
    plans = []

    def add(caption, method="MOPT", *, group=jobs, m=machines, objective="sto", eps=10, purchase=0):
        result = evaluate_esm_methods(
            group, [method], n_machines=m, objective=objective, epsilon_min=eps
        )[0]
        model = _replay(group, m)

        def record(name, order):
            run = model.simulate(order, [], False)
            run["sheets_used"] = result.get("sheets_used")
            run["cost"] += purchase
            plans.append(ExamplePlan(name, m, run, purchase))

        if key == "most_3m" and method == "MOST":
            record("MOST • pierwszy plan", result["initial_order"])
        record(caption, result["scheduled_order"])

    if key in ("most_3m", "06_remis"):
        add("MOST", "MOST")
        add("MOpt")
    elif key in ("two_thresholds", "13_arkusze_kary"):
        for eps in (0, 1, 2, 9, 10) if key == "two_thresholds" else (0, 6, 7, 10):
            add(f"MOpt • ε = {eps} min", objective="waste", eps=eps)
    elif key == "grace":
        for objective in ("sto", "cost"):
            for method in ("MOPT", "MOST"):
                add(
                    ("MOpt" if method == "MOPT" else "MOST")
                    + (" • STO" if objective == "sto" else " • koszt"),
                    method,
                    objective=objective,
                )
    elif key in ("eco_tie", "07_najkrotsze"):
        for method in ("MO", "MT", "MZO", "MOPT"):
            add("MOpt" if method == "MOPT" else method, method)
        if key == "eco_tie":
            add("ECO Waste", "ECO_WASTE")
    elif key == "08_trzeci_etap":
        for stages in (2, 3):
            add(f"MOpt • M1–M{stages}", m=stages)
    elif key == "09_czekanie":
        model = _replay(jobs, machines)
        # Compare with the best of all feasible permutations starting at t=0.
        immediate = min(
            (
                _best_continuation(
                    model, (name,), [other for other in model.jobs if other != name], []
                )
                for name, j in model.jobs.items()
                if not j.components_ready_h
            ),
            key=lambda r: (r["sto"], r["end"], r["order"]),
        )
        plans.append(ExamplePlan("Najlepszy start od razu", machines, immediate))
        add("MOpt • oczekiwanie")
    elif key == "10_dostawcy":
        for name, group, price in supplier_options(path, jobs):
            add(name, group=group, purchase=price, objective="cost")
    elif key in ("11_zapas_czasu", "12_minuta_awarii"):
        add("MOpt • bez awarii")
        base = plans[0].run
        model = _replay(jobs, machines)
        order = base["order"]
        fixed = tuple(name for name in order if base["first"][name] < 3)
        remaining = order[len(fixed) :]
        for duration in (9, 10) if key == "11_zapas_czasu" else (5, 6):
            events = [(3, "M", 1, 3 + duration)]
            original = model.simulate(order, events, False)
            plans.append(ExamplePlan(f"{duration} min • bez zmian", machines, original))
            if key == "12_minuta_awarii":
                best = _best_continuation(model, fixed, remaining, events)
                plans.append(ExamplePlan(f"{duration} min • najlepszy plan", machines, best))
    elif key == "15_przezbrojenia":
        add("MT • według terminów", "MT")
        add("MOpt")
    else:
        raise ValueError("Wybierz przykład z porównaniem deterministycznym.")
    return plans
