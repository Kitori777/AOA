from __future__ import annotations

import math
from collections.abc import Mapping
from concurrent.futures import CancelledError
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Event
from typing import Any

import numpy as np
import pandas as pd

from AOA.core.esm_costs import DelayPenalty
from AOA.core.machine_catalog import MachineSpec, ReliabilitySpec
from AOA.core.simulation_store import SeriesStore, signature


class SimulationControl:
    """Cooperative pause between trials. The worker keeps both RNGs and its results."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.restored = 0
        self._running = Event()
        self._running.set()
        self._cancelled = Event()
        self.progress = (0, 0)

    @property
    def paused(self) -> bool:
        return not self._running.is_set()

    def pause(self) -> None:
        self._running.clear()

    def resume(self) -> None:
        self._running.set()

    def cancel(self) -> None:
        self._cancelled.set()
        self.resume()

    @property
    def stopping(self):
        return self.paused or self._cancelled.is_set()

    def checkpoint(self, completed: int, total: int) -> None:
        self.progress = (completed, total)
        # At completion the GUI has already removed the resume button.
        if completed < total and self.paused:
            self._running.wait()
        if self._cancelled.is_set():
            raise CancelledError()


@dataclass(frozen=True)
class DeliveryRisk:
    lot_id: str
    arrival_min: float
    probability: float
    delay_min: float

    def __post_init__(self):
        if (
            not self.lot_id
            or not 0 <= self.probability <= 1
            or not math.isfinite(self.arrival_min + self.delay_min)
            or self.arrival_min <= 0
            or self.delay_min <= 0
        ):
            raise ValueError("Nieprawidłowe parametry ryzyka dostawy.")


@dataclass(frozen=True)
class MonteCarloConfig:
    iterations: int = 1000
    seed: int = 42
    risk_aversion: float = 0.5
    repair_sigma: float = 0.35

    def normalized(self) -> MonteCarloConfig:
        iterations = int(self.iterations)
        if iterations < 1 or iterations > 100_000:
            raise ValueError("Liczba symulacji Monte Carlo musi byc w zakresie 1..100000.")
        risk_aversion = float(self.risk_aversion)
        if not math.isfinite(risk_aversion) or risk_aversion < 0:
            raise ValueError("Wspolczynnik ostroznosci musi byc liczba nieujemna.")
        repair_sigma = float(self.repair_sigma)
        if not math.isfinite(repair_sigma) or repair_sigma < 0:
            raise ValueError("Zmiennosc czasu naprawy musi byc liczba nieujemna.")
        seed = int(self.seed)
        if seed < 0 or seed != self.seed or iterations != self.iterations:
            raise ValueError("Liczba prób i ziarno muszą być całkowite, a ziarno nieujemne.")
        return MonteCarloConfig(iterations, seed, risk_aversion, repair_sigma)


@dataclass(frozen=True)
class MachineRiskResult:
    machine_id: str
    mean_downtime_h: float
    p50_downtime_h: float
    p90_downtime_h: float
    p95_downtime_h: float
    downtime_probability: float


@dataclass(frozen=True)
class MonteCarloResult:
    runs: pd.DataFrame
    machine_summary: pd.DataFrame
    summary: dict[str, float | int]


def default_queue_machine_specs(machine_ids: list[str]) -> tuple[MachineSpec, ...]:
    """Return conservative defaults used only by the ROBUST_MC queue method."""

    return tuple(
        MachineSpec(
            machine_id=machine_id,
            name=f"Maszyna {machine_id}",
            station_id="QUEUE",
            reliability=ReliabilitySpec(
                mtbf_h=80.0,
                mttr_h=2.0,
                post_changeover_failure_probability=0.03,
                post_changeover_risk_window_h=2.0,
                post_changeover_downtime_h=1.0,
            ),
        ).normalized(index)
        for index, machine_id in enumerate(machine_ids, 1)
    )


def simulate_schedule_risk(
    events: pd.DataFrame,
    machines: tuple[MachineSpec, ...] | list[MachineSpec],
    config: MonteCarloConfig | None = None,
    *,
    delay_penalties: Mapping[str, DelayPenalty] | None = None,
    deliveries: Mapping[str, tuple[DeliveryRisk, ...]] | None = None,
    control: SimulationControl | None = None,
    series_index: int = 0,
    series_count: int = 1,
) -> MonteCarloResult:
    """Simulate pause-and-resume failures while preserving job and machine order."""

    if events is None or events.empty:
        raise ValueError("Monte Carlo wymaga niepustego harmonogramu zdarzen.")
    required = {"machine_id", "sto_job_id", "t_start", "t_end"}
    missing = sorted(required - set(events.columns))
    if missing:
        raise ValueError("Brak kolumn wymaganych przez Monte Carlo: " + ", ".join(missing))
    configuration = (config or MonteCarloConfig()).normalized()
    normalized_machines = tuple(
        machine.normalized(index) for index, machine in enumerate(machines, 1)
    )
    machine_by_id = {machine.machine_id: machine for machine in normalized_machines}
    if len(machine_by_id) != len(normalized_machines):
        raise ValueError("Powtórzony identyfikator maszyny w profilach ryzyka.")
    event_machine_ids = {str(value) for value in events["machine_id"].tolist()}
    unknown = sorted(event_machine_ids - set(machine_by_id))
    if unknown:
        raise ValueError("Brak parametrow niezawodnosci dla maszyn: " + ", ".join(unknown))

    prepared = events.reset_index(drop=True).copy()
    prepared["_event_order"] = range(len(prepared))
    prepared = prepared.sort_values(
        ["t_start", "t_end", "_event_order"], kind="stable"
    ).reset_index(drop=True)
    event_records: list[dict[str, Any]] = []
    final_events: dict[str, dict[str, Any]] = {}
    for record in prepared.to_dict("records"):
        machine_id = str(record["machine_id"])
        job_id = str(record["sto_job_id"])
        production_start = _number(record["t_start"])
        setup_h = max(0.0, _number(record.get("setup_h"), 0.0))
        processing_h = max(
            0.0,
            _number(
                record.get("czas_produkcji_h"),
                _number(record["t_end"]) - production_start,
            ),
        )
        compact = {
            "machine_id": machine_id,
            "job_id": job_id,
            "event_order": int(record["_event_order"]),
            "setup_h": setup_h,
            "processing_h": processing_h,
            "baseline_release": _number(record.get("setup_start"), production_start - setup_h),
            "baseline_end": _number(record["t_end"]),
            "deadline": _number(record.get("termin_h"), 0.0),
            "has_deadline": pd.notna(record.get("termin_h")),
        }
        event_records.append(compact)
        current = final_events.get(job_id)
        if current is None or (compact["baseline_end"], compact["event_order"]) > (
            current["baseline_end"],
            current["event_order"],
        ):
            final_events[job_id] = compact
    rng = np.random.default_rng(configuration.seed)
    # Independent stream per physical lot. Reordering candidates or adding a
    # different lot must not alter this lot's draws or the machine failures.
    lots: dict[str, DeliveryRisk] = {}
    lot_draws: dict[str, np.ndarray] = {}
    release_draws: dict[str, np.ndarray] = {}
    for job, reservations in (deliveries or {}).items():
        if job not in final_events:
            raise ValueError("Ryzyko dostawy przypisano poza harmonogramem.")
        for lot in reservations:
            if lots.setdefault(lot.lot_id, lot) != lot:
                raise ValueError("Sprzeczne parametry tej samej partii.")
            if lot.lot_id not in lot_draws:
                stream = np.random.SeedSequence(
                    configuration.seed, spawn_key=(1, *lot.lot_id.encode("utf8"))
                )
                lot_draws[lot.lot_id] = (
                    np.random.default_rng(stream).random(configuration.iterations) < lot.probability
                )
            arrival = (lot.arrival_min + lot.delay_min * lot_draws[lot.lot_id]) / 60
            release_draws[job] = np.maximum(release_draws.get(job, 0), arrival)
    delayed = np.sum(list(lot_draws.values()), axis=0) if lots else None
    if delay_penalties is not None:
        if set(final_events) - set(delay_penalties):
            raise ValueError("Brak parametrów kosztów dla symulowanych zleceń.")
        for penalty in delay_penalties.values():
            if not isinstance(penalty, DelayPenalty):
                raise ValueError("Parametry kosztów muszą mieć typ DelayPenalty (minuty).")
    run_rows: list[dict[str, float | int]] = []
    downtime_by_machine: dict[str, list[float]] = {
        machine_id: [] for machine_id in sorted(machine_by_id)
    }

    store = None
    if control is not None and control.path is not None:
        key = signature(
            [
                1,
                np.__version__,
                asdict(configuration),
                event_records,
                {k: asdict(m.reliability) for k, m in machine_by_id.items()},
                {k: [asdict(lot) for lot in v] for k, v in (deliveries or {}).items()},
                {k: asdict(v) for k, v in (delay_penalties or {}).items()},
            ]
        )
        store = SeriesStore(control.path, key)
        run_rows = store.read(rng, configuration.iterations)
        control.restored += len(run_rows)
        for row in run_rows:
            for key_id, duration in row.pop("_machines").items():
                downtime_by_machine[key_id].append(duration)
    saved = len(run_rows)
    for run_index in range(saved, configuration.iterations):
        if control is not None:
            if store and (run_index - saved >= 250 or control.stopping):
                store.append(saved, run_rows[saved:], rng)
                saved = run_index
            try:
                control.checkpoint(
                    series_index * configuration.iterations + run_index,
                    series_count * configuration.iterations,
                )
            except CancelledError:
                if store:
                    store.append(saved, run_rows[saved:], rng)
                raise
        machine_ready: dict[str, float] = {}
        job_ready: dict[str, float] = {}
        completion_by_event: dict[int, float] = {}
        machine_downtime = {machine_id: 0.0 for machine_id in machine_by_id}
        failure_count = 0
        for event in event_records:
            machine_id = event["machine_id"]
            job_id = event["job_id"]
            machine = machine_by_id[machine_id]
            start = max(
                event["baseline_release"],
                machine_ready.get(machine_id, 0.0),
                job_ready.get(job_id, 0.0),
            )
            if job_id not in job_ready and job_id in release_draws:
                start = max(start, float(release_draws[job_id][run_index]))
            downtime_h, failures = _sample_downtime(
                rng,
                machine.reliability,
                processing_h=event["processing_h"],
                setup_h=event["setup_h"],
                repair_sigma=configuration.repair_sigma,
            )
            end = start + event["setup_h"] + event["processing_h"] + downtime_h
            machine_ready[machine_id] = end
            job_ready[job_id] = end
            completion_by_event[event["event_order"]] = end
            machine_downtime[machine_id] += downtime_h
            failure_count += failures

        makespan = max(completion_by_event.values(), default=0.0)
        total_lateness = 0.0
        late_jobs = 0
        total_cost = 0.0
        for final_event in final_events.values():
            deadline = final_event["deadline"]
            completion = completion_by_event[final_event["event_order"]]
            # Replaying a schedule can reorder floating-point additions around the deadline.
            if math.isclose(completion, deadline, rel_tol=0.0, abs_tol=1e-12):
                completion = deadline
            lateness = max(0.0, completion - deadline) if final_event["has_deadline"] else 0.0
            total_lateness += lateness
            late_jobs += int(lateness > 0)
            if delay_penalties is not None:
                total_cost += delay_penalties[final_event["job_id"]].charge(
                    completion * 60,
                    deadline * 60,
                )
        if not math.isfinite(total_cost):
            raise ValueError("Suma kosztów symulacji przekracza zakres obliczeń.")
        total_downtime = sum(machine_downtime.values())
        run_rows.append(
            {
                "run": run_index + 1,
                "makespan_h": makespan,
                "total_lateness_h": total_lateness,
                "late_jobs": late_jobs,
                "downtime_h": total_downtime,
                "failure_count": failure_count,
            }
        )
        if delay_penalties is not None:
            run_rows[-1]["total_tardiness_cost"] = total_cost
        if delayed is not None:
            run_rows[-1]["delayed_lots"] = int(delayed[run_index])
        if store:
            run_rows[-1]["_machines"] = machine_downtime
        for machine_id, downtime_h in machine_downtime.items():
            downtime_by_machine[machine_id].append(downtime_h)

    if store:
        store.append(saved, run_rows[saved:], rng)
        for row in run_rows:
            row.pop("_machines", None)
    runs = pd.DataFrame(run_rows)
    if control is not None:
        control.checkpoint(
            (series_index + 1) * configuration.iterations, series_count * configuration.iterations
        )
    machine_results = [
        _machine_result(machine_id, np.asarray(values, dtype=float))
        for machine_id, values in downtime_by_machine.items()
    ]
    machine_summary = pd.DataFrame([result.__dict__ for result in machine_results])
    mean_makespan = float(runs["makespan_h"].mean())
    p90_makespan = float(runs["makespan_h"].quantile(0.9))
    summary: dict[str, float | int] = {
        "iterations": configuration.iterations,
        "seed": configuration.seed,
        "mean_makespan_h": round(mean_makespan, 6),
        "p50_makespan_h": round(float(runs["makespan_h"].quantile(0.5)), 6),
        "p90_makespan_h": round(p90_makespan, 6),
        "p95_makespan_h": round(float(runs["makespan_h"].quantile(0.95)), 6),
        "mean_lateness_h": round(float(runs["total_lateness_h"].mean()), 6),
        "p90_lateness_h": round(float(runs["total_lateness_h"].quantile(0.9)), 6),
        "mean_downtime_h": round(float(runs["downtime_h"].mean()), 6),
        "p90_downtime_h": round(float(runs["downtime_h"].quantile(0.9)), 6),
        "failure_probability": round(float((runs["failure_count"] > 0).mean()), 6),
        "risk_score_h": round(
            mean_makespan + configuration.risk_aversion * max(0.0, p90_makespan - mean_makespan),
            6,
        ),
    }
    if delayed is not None:
        summary["delivery_lots"] = len(lots)
        summary["delivery_delay_probability"] = float(np.mean(delayed > 0))
        summary["mean_delayed_lots"] = float(delayed.mean())
    if delay_penalties is not None:
        summary["mean_tardiness_cost"] = float(runs["total_tardiness_cost"].mean())
        summary["p90_tardiness_cost"] = float(runs["total_tardiness_cost"].quantile(0.9))
    return MonteCarloResult(runs, machine_summary, summary)


def _sample_downtime(
    rng: np.random.Generator,
    reliability: ReliabilitySpec,
    *,
    processing_h: float,
    setup_h: float,
    repair_sigma: float,
) -> tuple[float, int]:
    value = reliability.normalized()
    downtime = 0.0
    failures = 0
    if value.mtbf_h > 0 and processing_h > 0:
        failures = int(rng.poisson(processing_h / value.mtbf_h))
        if failures:
            if repair_sigma == 0:
                downtime += failures * value.mttr_h
            else:
                mu = math.log(value.mttr_h) - repair_sigma**2 / 2
                downtime += float(rng.lognormal(mu, repair_sigma, failures).sum())
    if setup_h > 0 and value.post_changeover_failure_probability > 0:
        exposure = 1.0
        if value.post_changeover_risk_window_h > 0:
            exposure = (
                min(processing_h, value.post_changeover_risk_window_h)
                / value.post_changeover_risk_window_h
            )
        if rng.random() < value.post_changeover_failure_probability * exposure:
            failures += 1
            downtime += value.post_changeover_downtime_h or value.mttr_h
    return downtime, failures


def _machine_result(machine_id: str, values: np.ndarray) -> MachineRiskResult:
    return MachineRiskResult(
        machine_id=machine_id,
        mean_downtime_h=round(float(values.mean()), 6),
        p50_downtime_h=round(float(np.quantile(values, 0.5)), 6),
        p90_downtime_h=round(float(np.quantile(values, 0.9)), 6),
        p95_downtime_h=round(float(np.quantile(values, 0.95)), 6),
        downtime_probability=round(float((values > 0).mean()), 6),
    )


def _number(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default
