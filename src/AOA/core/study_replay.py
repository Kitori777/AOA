"""Common-calendar replay. All times in minutes. Production order is a permutation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from math import isfinite
from random import Random

from AOA.core.engineering_scenarios import _work_segments
from AOA.core.esm_costs import job_penalty
from AOA.core.flowshop import changeover_factor, transition_times
from AOA.core.sheet_waste import evaluate_sheet_usage


@dataclass(frozen=True)
class StudyConfig:
    trials: int = 100
    seed: int = 2026
    probabilities: tuple[float, ...] = (0.0, 0.25, 0.5, 1.0)
    repair_min: float = 10.0
    horizon_min: float = 60.0
    loss_kg: float = 0.5
    price_kg: float = 5.0
    sheet_mass_kg: float = 0.0
    epsilon_min: float = 10.0
    weights: tuple[float, ...] = (1.0, 1.0, 1.0)
    adaptive: bool = True
    objective: str = "sto"
    machine: int = 0

    def __post_init__(self):
        if (
            not isinstance(self.trials, int)
            or not 1 <= self.trials <= 100000
            or not isinstance(self.seed, int)
            or self.seed < 0
        ):
            raise ValueError("Podaj liczbę prób 1–100 000 i nieujemne całkowite ziarno.")
        if (
            not isinstance(self.machine, int)
            or not 0 <= self.machine <= 8
            or self.objective not in ("sto", "cost")
        ):
            raise ValueError("Wybierz maszynę i kryterium STO lub kosztu.")
        if (
            not 1 <= len(self.probabilities) <= 15
            or len(set(self.probabilities)) != len(self.probabilities)
            or any(not 0 <= p <= 1 for p in self.probabilities)
        ):
            raise ValueError("Podaj od 1 do 15 różnych prawdopodobieństw z zakresu 0–100%.")
        if any(
            not isfinite(x) or x < 0
            for x in (
                self.repair_min,
                self.horizon_min,
                self.loss_kg,
                self.price_kg,
                self.sheet_mass_kg,
                self.epsilon_min,
                *self.weights,
            )
        ):
            raise ValueError("Parametry muszą być skończone i nieujemne.")
        if (
            not self.repair_min
            or not self.horizon_min
            or len(self.weights) != 3
            or not 0 < sum(self.weights) < float("inf")
        ):
            raise ValueError("Czasy muszą być dodatnie, a suma trzech wag większa od zera.")


def calendar(cfg, trial, n_machines, probability):
    if not 1 <= trial <= cfg.trials or cfg.machine > n_machines or not 0 <= probability <= 1:
        raise ValueError("Sprawdź numer próby, maszynę i prawdopodobieństwo.")
    events = []
    for k in range(1, n_machines + 1):
        rng = Random(f"machine/{cfg.seed}/{trial}/{k}")
        if rng.random() < probability and cfg.machine in (0, k):
            start = rng.random() * cfg.horizon_min
            events.append((start, "M", k, start + cfg.repair_min))
    return events


def delivery_events(jobs, cfg, trial):
    lots = {}
    for job in jobs:
        for r in json.loads(job.component_record_json or "{}").get("reservations", []):
            if r.get("delay_probability"):
                lot = r["lot_id"]
                if Random(f"lot/{cfg.seed}/{trial}/{lot}").random() < r["delay_probability"]:
                    a = r["available_at_min"]
                    lots[lot] = (a, "D", lot, a + r["delay_min"])
    return list(lots.values())


class Replay:
    def __init__(self, jobs, cfg):
        self.jobs = {j.job_id: j for j in jobs}
        self.cfg = cfg
        self.m = len(jobs[0].machine_times)
        self.rates = {j.job_id: job_penalty(j) for j in jobs}
        self.lots = {
            j.job_id: {
                r["lot_id"]
                for r in json.loads(j.component_record_json or "{}").get("reservations", [])
            }
            for j in jobs
        }
        self.transitions = {
            (prev.job_id if prev else None, j.job_id): (
                transition_times(prev, j, self.m),
                changeover_factor(prev, j) * j.changeover_waste_kg,
            )
            for prev in [None, *jobs]
            for j in jobs
            if prev != j
        }
        self.sheets = (
            all(j.sheet_area_pct is not None for j in jobs) and len({j.material for j in jobs}) == 1
        )

    def schedule(self, order, events, floors, *, detail=True):
        cfg = self.cfg
        outages = [[] for _ in range(self.m)]
        arrivals = {}
        for start, kind, key, end in events:
            if kind == "M":
                outages[key - 1].append((start, end))
            else:
                arrivals[key] = end
        ready = [0.0] * self.m
        first = {}
        previous = None
        sto = cost = mass = loss = 0.0
        steps = []
        for name in order:
            j = self.jobs[name]
            t = max(
                j.components_ready_h,
                floors.get(name, 0.0),
                max((arrivals.get(lot, 0.0) for lot in self.lots[name]), default=0.0),
            )
            setups, waste = self.transitions[previous, name]
            mass += j.waste_kg + waste
            previous = name
            for k, (setup, duration) in enumerate(zip(setups, j.machine_times, strict=True)):
                t = max(ready[k], t)
                prep = []
                if setup:
                    prep, t = _work_segments(t, setup, outages[k])
                work, t = _work_segments(t, duration, outages[k])
                # A cut interrupted strictly inside processing consumes extra material.
                scrap = cfg.loss_kg * (len(work) - 1)
                loss += scrap
                if k == 0:
                    first[name] = (prep or work)[0][0]
                ready[k] = t
                if detail:
                    steps.append(
                        dict(job=name, machine=k + 1, setup=prep, work=work, loss=scrap, end=t)
                    )
            sto += max(0.0, t - j.deadline)
            cost += self.rates[name].charge(t, j.deadline)
        sheet_pct = None
        if self.sheets:
            sheet_pct = evaluate_sheet_usage(
                [self.jobs[n].sheet_area_pct for n in order],
                losses_pct=[self.jobs[n].sheet_loss_pct for n in order],
            ).waste_pct
        # A sheet mass is an explicit conversion, replacing the nominal mass model.
        nominal = (
            sheet_pct * cfg.sheet_mass_kg / 100
            if sheet_pct is not None and cfg.sheet_mass_kg
            else mass
        )
        total = cost + loss * cfg.price_kg
        if not all(map(isfinite, (sto, total, nominal + loss))):
            raise ValueError("Przekroczony zakres wartości symulacji.")
        return dict(
            order=tuple(order),
            steps=steps,
            first=first,
            sto=sto,
            penalty=cost,
            cost=total,
            end=ready[-1],
            loss=loss,
            waste=nominal + loss,
            sheet_pct=sheet_pct,
        )

    def simulate(self, order, events, adaptive=True):
        # Reveal disruptions only at their actual start / promised delivery time.
        from itertools import groupby

        order = tuple(order)
        floors = {}
        known = []
        changes = []
        events = sorted(events)
        if adaptive:
            for now, group in groupby(events, key=lambda e: e[0]):
                old = self.schedule(order, known, floors, detail=False)
                known.extend(group)
                fixed = sum(t < now for t in old["first"].values())
                if fixed >= len(order) - 1:
                    continue
                floors.update(dict.fromkeys(order[fixed:], now))

                def key(candidate):
                    plan = self.schedule(candidate, known, floors, detail=False)
                    return tuple(
                        round(plan[x], 9) for x in (self.cfg.objective, "sto", "waste", "end")
                    )

                best = order
                score = key(best)
                # One insertion neighbourhood, including the unchanged continuation.
                seen = {order}
                for i in range(fixed, len(order)):
                    rest = order[:i] + order[i + 1 :]
                    for j in range(fixed, len(order)):
                        candidate = rest[:j] + (order[i],) + rest[j:]
                        if candidate in seen:
                            continue
                        seen.add(candidate)
                        trial_score = key(candidate)
                        if trial_score < score:
                            best, score = candidate, trial_score
                if best != order:
                    changes.append(dict(time=now, frozen=order[:fixed], before=order, after=best))
                    order = best
        result = self.schedule(order, events, floors)
        result.update(changes=changes, events=events)
        return result
