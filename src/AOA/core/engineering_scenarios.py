"""Deterministic, isolated engineering what-if experiments, in minutes.

An experiment changes assumptions before production starts. It is not a live
rescheduler: no completed operation is replayed and no sensor data is inferred.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, fields, replace
from math import isfinite
from pathlib import Path
from typing import Any

import pandas as pd

from AOA.core.engineering_components import (
    EngineeringComponentCase,
    component_queue_state,
    load_component_case,
    prepare_component_queue,
)
from AOA.core.esm_costs import OBJECTIVES
from AOA.core.esm_project import ESM_METHODS, evaluate_esm_methods, prepare_esm_flow_jobs
from AOA.core.flowshop import FlowShopJob, evaluate_flowshop
from AOA.core.optimization.models import Job
from AOA.core.sheet_epsilon import sheet_evaluation
from AOA.core.sheet_waste import attach_sheet_usage, evaluate_sheet_usage

DETERMINISTIC_HEURISTICS = ("MT", "MO", "MZO", "ECO_WASTE", "COMPONENT_READY_EDD")


@dataclass(frozen=True)
class ScenarioKind:
    label: str
    unit: str
    default: float
    description: str


SCENARIO_KINDS = {
    "deadline_shift": ScenarioKind(
        "Zmiana terminu klienta",
        "min (+ później, − wcześniej)",
        30,
        "Klient przesuwa termin. Czas obróbki i stawka kary pozostają takie same.",
    ),
    "rate_factor": ScenarioKind(
        "Zmiana stawki kary",
        "mnożnik (2 = dwukrotnie)",
        2,
        "Zmiana warunków umowy zwiększa lub zmniejsza karę za minutę opóźnienia.",
    ),
    "grace_shift": ScenarioKind(
        "Zmiana tolerancji kary",
        "min",
        10,
        "Zmienia się chwila naliczania kary, ale termin używany w STO pozostaje bez zmian.",
    ),
    "processing_factor": ScenarioKind(
        "Zmiana wydajności maszyny",
        "mnożnik czasu",
        1.5,
        "Wolniejsza praca lub usprawnienie zmienia czas obróbki na wskazanym etapie.",
    ),
    "setup_shift": ScenarioKind(
        "Dłuższe lub krótsze przezbrojenie",
        "min na etap",
        5,
        "Regulacja lub przygotowanie maszyny zmienia czas przezbrojenia. Obowiązuje istniejąca reguła zmian materiału.",
    ),
    "ready_shift": ScenarioKind(
        "Przesunięcie gotowości kompletu",
        "min",
        20,
        "Dodatkowy transport lub kontrola kompletu przesuwa jego gotowość. Nie uzupełnia brakujących części.",
    ),
    "sheet_loss": ScenarioKind(
        "Błąd maszyny — strata arkusza",
        "% powierzchni jednego arkusza / zlecenie",
        10,
        "Uszkodzony materiał zajmuje miejsce na arkuszu. Liczony jest jako odpad, oddzielnie od poprawnego wyrobu.",
    ),
    "waste_kg": ScenarioKind(
        "Dodatkowy odpad masowy",
        "kg / zlecenie",
        2,
        "Dodatkowe braki produkcyjne zwiększają odpad masowy. Nie przeliczamy kilogramów na powierzchnię arkusza.",
    ),
    "changeover_waste": ScenarioKind(
        "Odpad przy zmianie materiału",
        "kg / przezbrojenie",
        1,
        "Próby ustawienia maszyny zwiększają odpad według istniejącej reguły przezbrojeń.",
    ),
    "block_job": ScenarioKind(
        "Wstrzymanie zlecenia przez kontrolę",
        "1 = wstrzymaj",
        1,
        "Zlecenie jest wstrzymane w tym wariancie. Wynik dla pozostałych zleceń jest planem częściowym.",
    ),
    "lot_delay": ScenarioKind(
        "Opóźnienie lub przyspieszenie dostawy",
        "min",
        20,
        "Zmienia się czas dostępności partii. Kolejka komponentów jest liczona ponownie z BOM i magazynu.",
    ),
    "lot_quantity": ScenarioKind(
        "Zmiana ilości w partii dostawy",
        "mnożnik (0 = brak partii)",
        0.5,
        "Dostawca przywozi mniej lub więcej części. Ponownie sprawdzamy kompletność i rezerwacje wszystkich zamówień.",
    ),
    "lot_quantity_add": ScenarioKind(
        "Uzupełnienie lub ubytek części",
        "szt. (+ dodaj, − odejmij)",
        1,
        "Zmienia bezwzględną ilość w partii, także gdy początkowo było zero części. Przydział BOM jest liczony ponownie.",
    ),
    "epsilon_shift": ScenarioKind(
        "Zmiana dopuszczalnego wzrostu STO",
        "min",
        10,
        "Zmienia się polityka kompromisu termin–odpad: limit to aktualne STOmin + ε.",
    ),
}


@dataclass(frozen=True)
class ScenarioEvent:
    kind: str
    target: str
    value: float
    machine: int | None = None
    cause: str = ""

    def __post_init__(self):
        if self.kind not in SCENARIO_KINDS:
            raise ValueError("Nieznany rodzaj zdarzenia.")
        if (
            isinstance(self.value, bool)
            or not isinstance(self.value, (int, float))
            or not isfinite(self.value)
        ):
            raise ValueError("Wartość zdarzenia musi być skończoną liczbą.")
        if self.machine is not None and (
            isinstance(self.machine, bool) or not isinstance(self.machine, int) or self.machine < 1
        ):
            raise ValueError("Numer maszyny musi być dodatnią liczbą całkowitą.")
        if self.kind == "processing_factor" and self.value <= 0:
            raise ValueError("Mnożnik czasu musi być większy od zera.")
        if (
            self.kind
            in {"rate_factor", "lot_quantity", "sheet_loss", "waste_kg", "changeover_waste"}
            and self.value < 0
        ):
            raise ValueError("Mnożnik lub dodatkowa strata nie może być ujemna.")
        if self.kind == "block_job" and self.value != 1:
            raise ValueError("Wstrzymanie zlecenia wymaga wartości 1.")
        if not self.target.strip() and self.kind != "epsilon_shift":
            raise ValueError("Wybierz zlecenie, partię albo wszystkie zlecenia (*).")
        if self.kind not in {"processing_factor", "setup_shift"} and self.machine is not None:
            raise ValueError("Wybór maszyny dotyczy czasu obróbki i przezbrojenia.")


@dataclass(frozen=True)
class EngineeringScenario:
    name: str
    events: tuple[ScenarioEvent, ...]

    def __post_init__(self):
        if not self.name.strip() or not 1 <= len(self.events) <= 20:
            raise ValueError("Nazwij wariant i dodaj od 1 do 20 zdarzeń.")


@dataclass(frozen=True)
class ScenarioComparison:
    scenario: EngineeringScenario
    method: str
    objective: str
    baseline: dict
    unchanged_order: dict
    replanned: dict
    changes: tuple[dict, ...]
    job_effects: tuple[dict, ...]
    explanations: tuple[str, ...]
    input_jobs: tuple[Job, ...]
    changed_jobs: tuple[Job, ...]
    epsilon_before: float
    epsilon_after: float
    component_inputs: dict | None = None

    @property
    def results(self) -> tuple[dict, dict, dict]:
        return self.baseline, self.unchanged_order, self.replanned


def load_scenario_component_case(
    path: str | Path, jobs: Sequence[Job]
) -> EngineeringComponentCase | None:
    source = Path(path)
    content = source.read_bytes()
    import io

    orders = pd.read_csv(
        io.BytesIO(content), encoding="utf-8-sig", dtype=str, keep_default_na=False
    )
    return load_component_case(source, list(jobs), orders, content)


def _flow_job(job: Job) -> FlowShopJob:
    return (
        job
        if isinstance(job, FlowShopJob)
        else FlowShopJob(**{f.name: getattr(job, f.name) for f in fields(Job)})
    )


def _checked(value: float, label: str, *, positive=False) -> float:
    if not isfinite(value) or (value <= 0 if positive else value < 0):
        raise ValueError(
            f"{label}: wynik musi być skończony i {'dodatni' if positive else 'nieujemny'}."
        )
    return value


def _annotate(job: FlowShopJob, **updates) -> FlowShopJob:
    updated = replace(job, **updates)
    if job.component_record_json:
        record = json.loads(job.component_record_json)
        record.update(
            status=updated.stock_status,
            ready_min=updated.components_ready_h
            if updated.stock_status != "UNSCHEDULABLE"
            else None,
            missing_components=updated.missing_components,
            scenario_override=True,
        )
        updated = replace(updated, component_record_json=json.dumps(record, ensure_ascii=False))
    return updated


def apply_engineering_scenario(
    jobs: Sequence[Job],
    scenario: EngineeringScenario,
    *,
    n_machines: int,
    time_mode: str | None = None,
    epsilon_min: float = 10,
    component_case: EngineeringComponentCase | None = None,
) -> tuple[list[FlowShopJob], float, tuple[dict, ...]]:
    """Apply in listed order, rerun admission, then apply job-level holds/releases."""
    # Normalize blocked jobs too: a changed delivery can later admit them.
    blocked_reasons = {
        j.job_id: j.missing_components for j in jobs if j.stock_status == "UNSCHEDULABLE"
    }
    timing_jobs = [
        replace(j, missing_components="") if j.stock_status == "UNSCHEDULABLE" else j for j in jobs
    ]
    prepared = [
        _flow_job(j)
        for j in prepare_esm_flow_jobs(timing_jobs, n_machines=n_machines, time_mode=time_mode)
    ]
    prepared = [
        replace(j, missing_components=blocked_reasons[j.job_id])
        if j.job_id in blocked_reasons
        else j
        for j in prepared
    ]
    inventory = component_case.inventory.copy(deep=True) if component_case is not None else None
    changes: list[dict] = []
    delayed = []
    before: Any
    after: Any
    for event in scenario.events:
        kind, value = event.kind, event.value
        if event.machine is not None and event.machine > n_machines:
            raise ValueError("Wskazana maszyna nie występuje w tym modelu.")
        if kind == "epsilon_shift":
            before = epsilon_min
            epsilon_min = _checked(epsilon_min + value, "ε")
            changes.append(
                dict(kind=kind, target="ε", before=before, after=epsilon_min, cause=event.cause)
            )
            continue
        if kind.startswith("lot_"):
            if inventory is None:
                raise ValueError("Zmiana dostawy wymaga wczytanych plików BOM i magazynu.")
            mask = inventory["lot_id"].eq(event.target)
            if not mask.any():
                raise ValueError(f"Nieznana partia: {event.target}.")
            column = "available_at_h" if kind == "lot_delay" else "quantity"
            for index in inventory.index[mask]:
                before = float(inventory.at[index, column])
                after = _checked(
                    before + value if kind in {"lot_delay", "lot_quantity_add"} else before * value,
                    "Dostawa",
                )
                inventory.at[index, column] = after
                changes.append(
                    dict(
                        kind=kind,
                        target=event.target,
                        before=before,
                        after=after,
                        cause=event.cause,
                    )
                )
            continue
        targets = [i for i, job in enumerate(prepared) if event.target in {"*", job.job_id}]
        if not targets:
            raise ValueError(f"Nieznane zlecenie: {event.target}.")
        if kind in {"ready_shift", "block_job"}:
            delayed.append(event)
            continue
        for i in targets:
            job = prepared[i]
            if kind == "deadline_shift":
                field, after = "deadline", _checked(job.deadline + value, "Termin", positive=True)
            elif kind == "rate_factor":
                field, after = (
                    "tardiness_cost_per_min",
                    _checked(job.tardiness_cost_per_min * value, "Stawka"),
                )
            elif kind == "grace_shift":
                field, after = (
                    "allowed_tardiness_min",
                    _checked(job.allowed_tardiness_min + value, "Tolerancja"),
                )
            elif kind == "processing_factor":
                field = "machine_times"
                after = tuple(
                    _checked(t * value, "Czas obróbki", positive=True)
                    if event.machine in {None, m + 1}
                    else t
                    for m, t in enumerate(job.machine_times)
                )
            elif kind == "setup_shift":
                field = "machine_setup_times"
                before_times = job.machine_setup_times or (job.setup_time,) * n_machines
                after = tuple(
                    _checked(t + value, "Przezbrojenie") if event.machine in {None, m + 1} else t
                    for m, t in enumerate(before_times)
                )
            elif kind == "sheet_loss":
                if job.sheet_area_pct is None:
                    raise ValueError(
                        f"{job.job_id}: strata arkusza wymaga powierzchnia_arkusza_pct; kg to osobny scenariusz."
                    )
                field, after = (
                    "sheet_loss_pct",
                    _checked(job.sheet_loss_pct + value, "Strata arkusza"),
                )
                evaluate_sheet_usage([job.sheet_area_pct], losses_pct=[after])
            else:
                field = "waste_kg" if kind == "waste_kg" else "changeover_waste_kg"
                after = _checked(getattr(job, field) + value, "Odpad")
            before = getattr(job, field)
            prepared[i] = replace(job, **{field: after})
            if field == "machine_times":
                prepared[i] = replace(prepared[i], processing_time=sum(after))
            changes.append(
                dict(
                    kind=kind,
                    target=job.job_id,
                    machine=event.machine,
                    before=before,
                    after=after,
                    cause=event.cause,
                )
            )
    if component_case is not None:
        prepared = [
            _flow_job(j)
            for j in prepare_component_queue(
                replace(component_case, jobs=tuple(prepared), inventory=inventory)
            ).jobs
        ]
    for event in delayed:
        for i, job in enumerate(prepared):
            if event.target not in {"*", job.job_id}:
                continue
            before = job.stock_status if event.kind == "block_job" else job.components_ready_h
            if event.kind == "block_job":
                prepared[i] = _annotate(
                    job,
                    stock_status="UNSCHEDULABLE",
                    missing_components="Wstrzymanie w scenariuszu: "
                    + (event.cause or "kontrola jakości"),
                )
                after = "UNSCHEDULABLE"
            else:
                if job.stock_status == "UNSCHEDULABLE":
                    raise ValueError(
                        f"{job.job_id}: nie można przesunąć gotowości bez pełnego kompletu. Zmień dostawę."
                    )
                after = _checked(job.components_ready_h + event.value, "Gotowość")
                # A complete kit cannot precede its confirmed physical supplies.
                record = json.loads(job.component_record_json) if job.component_record_json else {}
                floor = max(
                    (r.get("available_at_min", 0) for r in record.get("reservations", [])),
                    default=0,
                )
                if after < floor:
                    raise ValueError(
                        "Komplet nie może być gotowy przed dostawą. Przyspiesz partię dostawy."
                    )
                prepared[i] = _annotate(
                    job,
                    components_ready_h=after,
                    material_wait_h=after,
                    stock_status="READY" if after == 0 else "WAITING_COMPONENTS",
                )
            changes.append(
                dict(
                    kind=event.kind,
                    target=job.job_id,
                    before=before,
                    after=after,
                    cause=event.cause,
                )
            )
    return prepared, epsilon_min, tuple(changes)


METRICS = {
    "sto": ("Suma opóźnień", "min"),
    "total_tardiness_cost": ("Koszt opóźnień", "j.p."),
    "completion_total": ("Koniec produkcji", "min"),
    "sheet_waste_pct": ("Łączny odpad arkuszy", "% jednego arkusza"),
    "sheet_process_loss_pct": ("Strata wskutek błędu", "% jednego arkusza"),
    "sheet_unused_pct": ("Niewykorzystana powierzchnia", "% jednego arkusza"),
    "sheets_used": ("Zużyte arkusze", "szt."),
    "total_waste_kg": ("Odpad masowy", "kg"),
    "unscheduled_count": ("Niezaplanowane zlecenia", "szt."),
}


def scenario_metric_rows(comparison: ScenarioComparison) -> list[dict]:
    rows = []
    for key, (label, unit) in METRICS.items():
        if not all(key in r for r in comparison.results):
            continue
        base, fixed, replanned = (r[key] for r in comparison.results)
        rows.append(
            dict(
                metric=key,
                label=label,
                unit=unit,
                baseline=base,
                unchanged_order=fixed,
                replanned=replanned,
                event_delta=fixed - base,
                replan_delta=replanned - fixed,
                total_delta=replanned - base,
            )
        )
    return rows


def _gate(result: dict, jobs: Sequence[Job]) -> dict:
    queue = component_queue_state(list(jobs))
    result.update(
        component_queue=list(queue.rows),
        component_verified=queue.verified,
        blocked_jobs=list(queue.blocked),
        unscheduled_count=len(queue.blocked),
    )
    if queue.blocked:
        result["admitted_optimality_status"] = result.get("optimality_status", "FIXED_ORDER")
        result["optimality_status"] = "PARTIAL_PLAN"
        result["search_status"] = (
            result.get("search_status", "") + "; plan częściowy — część zleceń wstrzymana"
        )
    return result


def _plan(jobs: Sequence[Job], method: str, **options) -> dict:
    admitted = [j for j in jobs if j.stock_status != "UNSCHEDULABLE"]
    if admitted:
        result = evaluate_esm_methods(admitted, [method], **options)[0]
    else:
        result = dict(
            order=[],
            scheduled_order=[],
            steps=[],
            sto=0.0,
            completion_total=0.0,
            total_tardiness_cost=0.0,
            total_waste_kg=0.0,
            method=method,
            objective=options["objective"],
            machine_count=options["n_machines"],
            model="flowshop",
            optimality_status="NO_ADMITTED_JOBS",
            unscheduled_count=len(jobs),
            search_status="Brak dopuszczonych zleceń",
            elapsed_s=0.0,
        )
        if all(getattr(j, "sheet_area_pct", None) is not None for j in jobs):
            result.update(
                sheet_waste_pct=0.0, sheets_used=0, sheet_process_loss_pct=0.0, sheet_unused_pct=0.0
            )
        if options["objective"] == "waste":
            result.update(
                waste_model="sheets",
                minimum_sto_min=None,
                epsilon_min=options["epsilon_min"],
                sto_limit_min=None,
                within_sto_limit=False,
            )
    return _gate(result, jobs)


def _job_effects(results: Sequence[dict], jobs: Sequence[Job]) -> tuple[dict, ...]:
    lookup = [
        {s["job_id"]: s for s in r["steps"] if s.get("scheduled") and s.get("final_operation")}
        for r in results
    ]
    return tuple(
        {
            "job_id": j.job_id,
            **{
                name: mapping.get(j.job_id)
                for name, mapping in zip(
                    ("baseline", "unchanged_order", "replanned"), lookup, strict=True
                )
            },
        }
        for j in jobs
    )


def compare_engineering_scenario(
    jobs: Sequence[Job],
    scenario: EngineeringScenario,
    *,
    method: str = "MT",
    n_machines: int = 1,
    time_mode: str | None = None,
    objective: str = "sto",
    epsilon_min: float = 10,
    component_case: EngineeringComponentCase | None = None,
    time_limit_s: float = 10,
    max_states: int = 100_000,
) -> ScenarioComparison:
    if method not in ESM_METHODS or objective not in OBJECTIVES:
        raise ValueError("Wybierz dostępną metodę i kryterium.")
    _checked(epsilon_min, "ε")
    if objective != "waste" and any(e.kind == "epsilon_shift" for e in scenario.events):
        raise ValueError("Zmiana ε dotyczy kryterium Odpad arkuszy.")
    baseline_jobs = list(jobs)
    if component_case is not None:
        baseline_jobs = list(
            prepare_component_queue(replace(component_case, jobs=tuple(jobs))).jobs
        )
    changed, changed_epsilon, changes = apply_engineering_scenario(
        baseline_jobs,
        scenario,
        n_machines=n_machines,
        time_mode=time_mode,
        epsilon_min=epsilon_min,
        component_case=component_case,
    )
    options = dict(
        n_machines=n_machines, objective=objective, time_limit_s=time_limit_s, max_states=max_states
    )
    baseline = _plan(baseline_jobs, method, time_mode=time_mode, epsilon_min=epsilon_min, **options)
    replanned = _plan(changed, method, time_mode="file", epsilon_min=changed_epsilon, **options)
    # Preserve baseline priorities, even if admission changes after a new BOM allocation.
    ids = list(dict.fromkeys([*baseline["order"], *(j.job_id for j in changed)]))
    by_id = {j.job_id: j for j in changed}
    order = [by_id[name] for name in ids if by_id[name].stock_status != "UNSCHEDULABLE"]
    if not order:
        fixed = {**replanned, "steps": [], "order": [], "scheduled_order": []}
    elif objective == "waste":
        fixed = sheet_evaluation(
            order,
            n_machines=n_machines,
            minimum_sto=replanned["minimum_sto_min"],
            epsilon_min=changed_epsilon,
        )
    else:
        fixed = evaluate_flowshop(order, n_machines=n_machines, objective=objective)
        if all(j.sheet_area_pct is not None for j in order):
            attach_sheet_usage(fixed, order)
    fixed.update(
        method=method,
        optimality_status="FIXED_ORDER",
        search_status="Ocena zachowanej kolejności; bez optymalizacji",
    )
    _gate(fixed, changed)
    for result, label in zip(
        (baseline, fixed, replanned),
        ("Plan bazowy", "Zdarzenie, stara kolejność", "Zdarzenie, nowy plan"),
        strict=True,
    ):
        result["scenario_label"] = label
    explanations = [
        "Skutek zdarzenia = stara kolejność po zmianie − plan bazowy. Skutek ponownego planowania = nowy plan − stara kolejność po zmianie.",
        "Porównujemy założenia przed rozpoczęciem produkcji; nie jest to wznowienie pracy od minuty awarii.",
    ]
    for event in scenario.events:
        explanations.append(
            f"{event.cause or SCENARIO_KINDS[event.kind].description} [{SCENARIO_KINDS[event.kind].label}; {event.target}; {event.value:g} {SCENARIO_KINDS[event.kind].unit}]"
        )
    if component_case is not None:
        explanations.append(
            "Przydział komponentów przeliczono według terminów EDD na kopii tego samego BOM i magazynu. Zmiana terminu może zmienić także odbiorcę ograniczonego zapasu."
        )
    else:
        explanations.append(
            "Gotowość komponentów pochodzi z wczytanych danych. Bez plików BOM i magazynu ten wariant nie potwierdza pokrycia rzeczywistym zapasem."
        )
    if set(baseline.get("scheduled_order", [])) != set(replanned.get("scheduled_order", [])):
        explanations.append(
            "Zmienił się zbiór dopuszczonych zleceń. Mniejsze STO lub koszt nie oznacza poprawy całego portfela — sprawdź zlecenia niezaplanowane."
        )
    if objective == "waste":
        explanations.append(
            "Próg STOmin + ε wyznaczono osobno dla nowych danych. Zachowana kolejność może przekroczyć ten próg; jest wtedy oznaczona jako niedopuszczalna."
        )
    if method != "MOPT":
        explanations.append(
            "Ponowne uruchomienie heurystyki nie gwarantuje poprawy każdego wskaźnika ani znalezienia optimum."
        )
    if baseline["scheduled_order"] == replanned["scheduled_order"]:
        explanations.append(
            "Wybrana metoda zachowała tę samą kolejność. Zmiana wskaźników pochodzi ze zmienionych danych i gotowości, a nie z przestawienia zleceń."
        )
    if any(e.kind in {"rate_factor", "grace_shift"} for e in scenario.events):
        explanations.append(
            "Stawka i tolerancja zmieniają karę dopiero po przekroczeniu terminu + tolerancji. Sama zmiana stawki nie wydłuża operacji. MT/MO/MZO nie wybierają kolejności według kosztu."
        )
    if any(e.kind in {"setup_shift", "changeover_waste"} for e in scenario.events):
        explanations.append(
            "Przezbrojenie występuje według zmiany materiału lub kształtu. Gdy w danych nie ma takiej zmiany, większy parametr przezbrojenia może nie wpłynąć na wynik."
        )
    if any(e.kind == "sheet_loss" for e in scenario.events):
        explanations.append(
            "Bilans: arkusze × 100% = poprawny wyrób + strata procesu + niewykorzystana powierzchnia. Odpad może wzrosnąć skokowo po otwarciu następnego arkusza."
        )
        explanations.append(
            "Strata materiału nie wydłuża automatycznie operacji. Jeżeli błąd powoduje także dodatkową obróbkę, dodaj zdarzenie zmiany wydajności. Koszt w tabeli pozostaje karą za opóźnienie."
        )
        if fixed.get("sheet_waste_pct") == baseline.get("sheet_waste_pct"):
            explanations.append(
                "Łączny odpad nie wzrósł: strata procesu zużyła powierzchnię, która wcześniej pozostałaby niewykorzystana. Zmieniła się struktura odpadu, a nie liczba arkuszy."
            )
    if method == "ROBUST_MC":
        explanations.append(
            "Wskaźniki porównania i Gantty dotyczą harmonogramu nominalnego. Monte Carlo wybiera kolejność na podstawie własnej symulacji ryzyka; stara kolejność nie otrzymuje nowej oceny probabilistycznej."
        )
    if len(scenario.events) > 1:
        explanations.append(
            "Wariant łączy kilka przyczyn. Ich skutki mogą na siebie oddziaływać i nie muszą sumować się jak wyniki oddzielnych prób."
        )
    if all(c["before"] == c["after"] for c in changes):
        explanations.append(
            "Ten wariant nie zmienił danych liczbowych (np. mnożnik 1 albo stawka bazowa 0)."
        )
    return ScenarioComparison(
        scenario,
        method,
        objective,
        baseline,
        fixed,
        replanned,
        changes,
        _job_effects((baseline, fixed, replanned), jobs),
        tuple(explanations),
        tuple(baseline_jobs),
        tuple(changed),
        epsilon_min,
        changed_epsilon,
        {
            "orders": component_case.orders.to_dict(orient="records"),
            "bom": component_case.bom.to_dict(orient="records"),
            "inventory_minutes": component_case.inventory.to_dict(orient="records"),
            "source_hashes": json.loads(component_case.sources_json),
        }
        if component_case is not None
        else None,
    )


def build_scenario_presets(
    jobs: Sequence[Job], component_case: EngineeringComponentCase | None = None
) -> tuple[EngineeringScenario, ...]:
    """Small, explicit causes, each starting independently from the baseline."""
    active = [j for j in jobs if j.stock_status != "UNSCHEDULABLE"]
    target = max(active or list(jobs), key=lambda j: j.processing_time).job_id
    presets = []
    definitions = [
        ("Klient daje więcej czasu", "deadline_shift", 30, "Klient wydłużył termin o 30 min."),
        ("Pilne zamówienie", "deadline_shift", -5, "Klient poprosił o wcześniejszą realizację."),
        (
            "Wyższa kara umowna",
            "rate_factor",
            2,
            "Zmiana umowy podwoiła karę za minutę opóźnienia.",
        ),
        ("Niższa kara umowna", "rate_factor", 0.5, "Negocjacje zmniejszyły stawkę kary o połowę."),
        (
            "Okres bez naliczania kary",
            "grace_shift",
            10,
            "Klient dopuszcza dodatkowe 10 min bez kary.",
        ),
        (
            "Maszyna pracuje wolniej",
            "processing_factor",
            1.5,
            "Zużyte narzędzie wydłuża obróbkę o 50%.",
        ),
        (
            "Usprawnienie obróbki",
            "processing_factor",
            0.8,
            "Lepsze ustawienie skraca obróbkę o 20%.",
        ),
        (
            "Dodatkowa regulacja",
            "setup_shift",
            5,
            "Regulacja maszyny wymaga dodatkowych 5 min przezbrojenia.",
        ),
        (
            "Kontrola kompletu",
            "ready_shift",
            20,
            "Kontrola komponentów przesuwa ich gotowość o 20 min.",
        ),
        ("Wstrzymanie jakościowe", "block_job", 1, "Kontrola jakości wstrzymuje całe zlecenie."),
        ("Dodatkowe braki masowe", "waste_kg", 2, "Uszkodzone detale zwiększają odpad o 2 kg."),
        (
            "Więcej prób przy przezbrojeniu",
            "changeover_waste",
            1,
            "Ustawienie po zmianie materiału wymaga dodatkowej próby.",
        ),
    ]
    by_id = {j.job_id: j for j in jobs}
    for name, kind, value, cause in definitions:
        if kind == "deadline_shift" and by_id[target].deadline + value <= 0:
            value = -by_id[target].deadline / 2
        presets.append(
            EngineeringScenario(name, (ScenarioEvent(kind, target, value, cause=cause),))
        )
    sheet_candidates = [
        j
        for j in active
        if getattr(j, "sheet_area_pct", None) is not None
        and getattr(j, "sheet_area_pct", 0) + getattr(j, "sheet_loss_pct", 0) < 100
    ]
    if sheet_candidates:
        job = max(sheet_candidates, key=lambda j: j.processing_time)
        for value in (5, 10, 20):
            loss = min(
                value, 100 - getattr(job, "sheet_area_pct", 0) - getattr(job, "sheet_loss_pct", 0)
            )
            presets.append(
                EngineeringScenario(
                    f"Błąd maszyny — strata {loss:g}% arkusza",
                    (
                        ScenarioEvent(
                            "sheet_loss",
                            job.job_id,
                            loss,
                            cause="Rozregulowane narzędzie niszczy dodatkowy materiał.",
                        ),
                    ),
                )
            )
        presets.append(
            EngineeringScenario(
                "Większa swoboda terminu przy redukcji odpadu",
                (
                    ScenarioEvent(
                        "epsilon_shift",
                        "*",
                        10,
                        cause="Planista dopuszcza większy wzrost łącznego opóźnienia.",
                    ),
                ),
            )
        )
    if component_case is not None and not component_case.inventory.empty:
        lot = component_case.inventory.sort_values(["available_at_h", "lot_id"]).iloc[-1]
        for name, kind, value, cause in [
            ("Spóźniona dostawa", "lot_delay", 20, "Transport partii opóźnił się o 20 min."),
            ("Połowa dostawy", "lot_quantity", 0.5, "Dostawca przysłał tylko połowę partii."),
            ("Dostawa nie dotarła", "lot_quantity", 0, "Cała partia została anulowana."),
            ("Dodatkowa partia części", "lot_quantity", 2, "Dostawca podwoił ilość w partii."),
        ]:
            presets.append(
                EngineeringScenario(
                    name, (ScenarioEvent(kind, str(lot["lot_id"]), value, cause=cause),)
                )
            )
        if float(lot["available_at_h"]) > 0:
            presets.append(
                EngineeringScenario(
                    "Dostawa przed czasem",
                    (
                        ScenarioEvent(
                            "lot_delay",
                            str(lot["lot_id"]),
                            -float(lot["available_at_h"]) / 2,
                            cause="Transport dotarł wcześniej niż planowano.",
                        ),
                    ),
                )
            )
        empty_lots = component_case.inventory[component_case.inventory["quantity"].eq(0)]
        refill_lot = empty_lots.iloc[0] if not empty_lots.empty else lot
        presets.append(
            EngineeringScenario(
                "Uzupełnienie brakujących części",
                (
                    ScenarioEvent(
                        "lot_quantity_add",
                        str(refill_lot["lot_id"]),
                        1,
                        cause="Dostawca potwierdził dodatkową sztukę komponentu w partii.",
                    ),
                ),
            )
        )
    presets.append(
        EngineeringScenario(
            "Kumulacja: zmiana terminu i wolniejsza obróbka",
            (
                ScenarioEvent("deadline_shift", target, 10, cause="Klient skorygował termin."),
                ScenarioEvent(
                    "processing_factor", target, 1.5, cause="Równocześnie spadła wydajność obróbki."
                ),
                ScenarioEvent("rate_factor", target, 2, cause="Obowiązuje wyższa kara umowna."),
            ),
        )
    )
    return tuple(presets)


def run_scenario_suite(
    jobs: Sequence[Job],
    scenarios: Sequence[EngineeringScenario],
    *,
    progress: Callable[[int, int, str], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
    **options,
) -> list[dict]:
    """Independent experiments; a failed case does not replace a previous result."""
    rows = []
    for index, scenario in enumerate(scenarios, 1):
        if cancelled is not None and cancelled():
            break
        try:
            result = compare_engineering_scenario(jobs, scenario, **options)
            rows.append(dict(name=scenario.name, status="OK", comparison=result))
        except ValueError as exc:
            rows.append(dict(name=scenario.name, status="NIEDOSTĘPNY", reason=str(exc)))
        if progress:
            progress(index, len(scenarios), scenario.name)
    return rows


def comparison_payload(comparison: ScenarioComparison) -> dict:
    """JSON-safe, inspectable snapshot, excluding solver objects and UI state."""

    def clean(result):
        return {k: v for k, v in result.items() if k != "flowshop_solution"}

    return dict(
        schema_version=1,
        scenario=asdict(comparison.scenario),
        method=comparison.method,
        objective=comparison.objective,
        epsilon_before=comparison.epsilon_before,
        epsilon_after=comparison.epsilon_after,
        changes=list(comparison.changes),
        metrics=scenario_metric_rows(comparison),
        explanations=list(comparison.explanations),
        jobs_before=[asdict(j) for j in comparison.input_jobs],
        jobs_after=[asdict(j) for j in comparison.changed_jobs],
        results={
            name: clean(result)
            for name, result in zip(
                ("baseline", "unchanged_order", "replanned"), comparison.results, strict=True
            )
        },
        job_effects=list(comparison.job_effects),
        component_inputs=comparison.component_inputs,
        experiment_scope="before_production",
    )


def build_cumulative_scenarios(scenario: EngineeringScenario) -> tuple[EngineeringScenario, ...]:
    """Prefix comparisons show order-dependent interactions, not causal proof."""
    return tuple(
        EngineeringScenario(
            f"Krok {i}: {SCENARIO_KINDS[scenario.events[i - 1].kind].label}", scenario.events[:i]
        )
        for i in range(1, len(scenario.events) + 1)
    )


def sensitivity_transitions(rows: Sequence[dict]) -> list[str]:
    comparisons = [row["comparison"] for row in rows if row.get("status") == "OK"]
    if len(comparisons) < 2 or any(len(c.scenario.events) != 1 for c in comparisons):
        return []
    events = [c.scenario.events[0] for c in comparisons]
    if (
        len({(e.kind, e.target, e.machine) for e in events}) != 1
        or len({e.value for e in events}) < 2
    ):
        return []
    ordered = sorted(comparisons, key=lambda c: c.scenario.events[0].value)
    lines = []
    for left, right in zip(ordered, ordered[1:], strict=False):
        changes = []
        if left.replanned["scheduled_order"] != right.replanned["scheduled_order"]:
            changes.append("kolejność lub zbiór dopuszczonych zleceń")
        if left.replanned.get("sheets_used") != right.replanned.get("sheets_used"):
            changes.append("liczba arkuszy")
        if left.replanned["unscheduled_count"] != right.replanned["unscheduled_count"]:
            changes.append("liczba niezaplanowanych zleceń")
        if changes:
            lines.append(
                f"Między sprawdzonymi wartościami {left.scenario.events[0].value:g} i {right.scenario.events[0].value:g} zmienia się: {', '.join(changes)}. To przedział, nie dokładnie wyznaczony próg."
            )
    if not lines:
        lines.append(
            "W sprawdzonych punktach nie zmieniły się kolejność, liczba arkuszy ani kompletność planu. Czasy i koszty mogą nadal zmieniać się liczbowo."
        )
    return lines


@dataclass(frozen=True)
class EventInteractionComparison:
    """Ordered A, B and A→B contrasts, each against the same original inputs."""

    first: ScenarioEvent
    second: ScenarioEvent
    comparisons: tuple[ScenarioComparison, ScenarioComparison, ScenarioComparison]
    metrics: tuple[dict, ...]


def compare_event_interactions(
    jobs: Sequence[Job],
    first: ScenarioEvent,
    second: ScenarioEvent,
    *,
    cancelled: Callable[[], bool] | None = None,
    progress: Callable[[int, int, str], None] | None = None,
    **options,
) -> EventInteractionComparison:
    comparisons = []
    for index, (name, events) in enumerate(
        (("Tylko A", (first,)), ("Tylko B", (second,)), ("A i B razem", (first, second))), 1
    ):
        if cancelled is not None and cancelled():
            raise ValueError(
                "Przerwano analizę współdziałania; nie wyznaczono pełnego zestawu A, B, A+B."
            )
        comparison = compare_engineering_scenario(
            jobs, EngineeringScenario(name, events), **options
        )
        comparisons.append(comparison)
        if progress:
            progress(index, 3, name)
    a, b, ab = comparisons
    rows = []
    for phase in ("unchanged_order", "replanned"):
        plans = (ab.baseline, getattr(a, phase), getattr(b, phase), getattr(ab, phase))
        members = [set(p["scheduled_order"]) for p in plans]
        reason = ""
        if not members[0] or any(m != members[0] for m in members):
            reason = "Zmienił się zbiór wykonanych zleceń albo brak produkcji. Nie interpretujemy różnic jako efektu wspólnego dla tego samego portfela."
        elif any(p["unscheduled_count"] for p in plans):
            reason = "Co najmniej jeden plan nie obejmuje całego portfela. Efekt wspólny dla pełnego planu pozostaje niewyznaczony."
        elif any(p.get("within_sto_limit") is False for p in plans):
            reason = "Co najmniej jeden wariant przekracza limit STO. Brak porównania czterech dopuszczalnych planów."
        for key, (label, unit) in METRICS.items():
            if not all(key in p for p in plans):
                continue
            f0, fa, fb, fab = (p[key] for p in plans)
            prediction = fa + (fb - f0) if not reason else None
            effect = (fab - fa) - (fb - f0) if not reason else None
            if (
                prediction is not None
                and effect is not None
                and (not isfinite(prediction) or not isfinite(effect))
            ):
                raise ValueError(
                    "Efekt wspólny przekracza zakres liczb. Zmniejsz skalę parametrów."
                )
            rows.append(
                dict(
                    phase=phase,
                    metric=key,
                    label=label,
                    unit=unit,
                    baseline=f0,
                    a=fa,
                    b=fb,
                    ab=fab,
                    additive_prediction=prediction,
                    interaction=effect,
                    comparable=not reason,
                    reason=reason,
                )
            )
    return EventInteractionComparison(first, second, (a, b, ab), tuple(rows))


@dataclass(frozen=True)
class MethodSweepComparison:
    event: ScenarioEvent
    values: tuple[float, ...]
    methods: tuple[str, ...]
    rows: tuple[dict, ...]
    points: tuple[dict, ...]
    transitions: tuple[dict, ...]
    completed: bool
    objective: str = "sto"


def _ranking_score(result: dict, objective: str) -> float:
    return result[
        {"sto": "sto", "cost": "total_tardiness_cost", "waste": "sheet_waste_pct"}[objective]
    ]


def compare_methods_over_values(
    jobs: Sequence[Job],
    event: ScenarioEvent,
    values: Sequence[float],
    *,
    methods: Sequence[str] = DETERMINISTIC_HEURISTICS,
    include_reference: bool = True,
    cancelled: Callable[[], bool] | None = None,
    progress: Callable[[int, int, str], None] | None = None,
    **options,
) -> MethodSweepComparison:
    """Rank primary scores only; preserve ties, and never crown a partial plan.

    MOpt is an explicit reference, not a competing heuristic. A transition is
    bounded by two evaluated points; no interpolation or exact threshold claim.
    """
    if not 1 <= len(values) <= 20 or any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v) for v in values
    ):
        raise ValueError("Podaj od 1 do 20 skończonych wartości liczbowych.")
    selected = tuple(dict.fromkeys(methods))
    if not selected or any(m not in ESM_METHODS or m == "MOPT" for m in selected):
        raise ValueError(
            "Wybierz co najmniej jedną dostępną heurystykę. MOpt jest osobnym punktem odniesienia."
        )
    ordered = tuple(sorted(set(values)))
    events = [replace(event, value=v) for v in ordered]  # Validate before starting any experiment.
    options = dict(options)
    options.pop("method", None)
    objective = options.get("objective", "sto")
    if objective not in OBJECTIVES:
        raise ValueError("Nieznane kryterium porównania metod.")
    run_methods = (*selected, "MOPT") if include_reference else selected
    rows: list[dict] = []
    points: list[dict] = []
    transitions: list[dict] = []
    completed = True
    for event_at_value in events:
        group: list[dict] = []
        row: dict
        for method in run_methods:
            if cancelled is not None and cancelled():
                completed = False
                break
            try:
                comparison = compare_engineering_scenario(
                    jobs,
                    EngineeringScenario(
                        f"{SCENARIO_KINDS[event.kind].label}: {event_at_value.value:g} | {method}",
                        (event_at_value,),
                    ),
                    method=method,
                    **options,
                )
                row = dict(
                    name=f"{event_at_value.value:g} | {method}",
                    value=event_at_value.value,
                    method=method,
                    reference=method == "MOPT",
                    status="OK",
                    comparison=comparison,
                )
            except ValueError as exc:
                row = dict(
                    name=f"{event_at_value.value:g} | {method}",
                    value=event_at_value.value,
                    method=method,
                    reference=method == "MOPT",
                    status="NIEDOSTĘPNY",
                    reason=str(exc),
                )
            rows.append(row)
            group.append(row)
            if progress:
                progress(len(rows), len(events) * len(run_methods), row["name"])
        candidates = [r for r in group if r["status"] == "OK" and not r["reference"]]
        eligible = [
            r
            for r in candidates
            if r["comparison"].replanned["unscheduled_count"] == 0
            and r["comparison"].replanned.get("within_sto_limit") is not False
        ]
        members = [set(r["comparison"].replanned["scheduled_order"]) for r in eligible]
        same_members = bool(members) and bool(members[0]) and all(m == members[0] for m in members)
        score = min(
            (_ranking_score(r["comparison"].replanned, objective) for r in eligible), default=None
        )
        leaders = (
            tuple(
                r["method"]
                for r in eligible
                if score is not None
                and abs(_ranking_score(r["comparison"].replanned, objective) - score) <= 1e-8
            )
            if completed and same_members
            else ()
        )
        ref = next(
            (r["comparison"].replanned for r in group if r["reference"] and r["status"] == "OK"),
            None,
        )
        reference_score = (
            _ranking_score(ref, objective)
            if ref is not None
            and ref["unscheduled_count"] == 0
            and ref.get("within_sto_limit") is not False
            else None
        )
        status = "OK" if leaders else "PRZERWANO" if not completed else "BEZ_PEŁNEGO_PLANU"
        point = dict(
            value=event_at_value.value,
            leaders=leaders,
            score=score if leaders else None,
            status=status,
            reference_score=reference_score,
            reference_confirmed=bool(
                ref is not None and ref.get("optimality_status") == "OPTIMAL_CONFIRMED"
            ),
            unavailable_methods=tuple(r["method"] for r in group if r["status"] != "OK"),
        )
        if (
            points
            and points[-1]["leaders"]
            and leaders
            and set(points[-1]["leaders"]) != set(leaders)
        ):
            transitions.append(
                dict(
                    lower=points[-1]["value"],
                    upper=point["value"],
                    before=points[-1]["leaders"],
                    after=leaders,
                )
            )
        points.append(point)
        if not completed:
            break
    return MethodSweepComparison(
        event,
        ordered,
        selected,
        tuple(rows),
        tuple(points),
        tuple(transitions),
        completed,
        objective,
    )


@dataclass(frozen=True)
class TeachingExperiment:
    key: str
    title: str
    source: str
    machines: int
    method: str
    objective: str
    question: str
    expectation: str
    analysis: str
    scenarios: tuple[EngineeringScenario, ...]
    values: tuple[float, ...] = ()
    methods: tuple[str, ...] = ("MT", "MO")


def teaching_experiments() -> tuple[TeachingExperiment, ...]:
    return (
        TeachingExperiment(
            "bottleneck",
            "1. Którą maszynę warto przyspieszyć?",
            "what_if/03_bottleneck/whatif_bottleneck.csv",
            2,
            "MOPT",
            "sto",
            "Czy dwukrotne przyspieszenie obróbki Z3 daje taki sam efekt na M1 i M2?",
            "Dla M1 koniec pozostaje 42 min i STO 8 min. Dla M2 koniec spada do 37 min, a STO do 4 min. To wynik tych konkretnych danych.",
            "scenarios",
            tuple(
                EngineeringScenario(
                    f"Obróbka Z3 dwa razy szybciej na M{m}",
                    (
                        ScenarioEvent(
                            "processing_factor",
                            "Z3",
                            0.5,
                            m,
                            "Usprawnienie skraca wybraną operację Z3 o połowę.",
                        ),
                    ),
                )
                for m in (1, 2)
            ),
        ),
        TeachingExperiment(
            "stock_priority",
            "2. Więcej czasu, ale bez komponentów",
            "two_stage/04_shared/04_shared.csv",
            2,
            "MT",
            "sto",
            "Czy wydłużenie terminu Z1 może odebrać mu pokrycie zapasem?",
            "Po przesunięciu terminu Z1 o 100 min pierwsza kolejka dopuszcza Z2, Z3 i Z4, zamiast Z1, Z2 i Z3. To zmiana odbiorcy zapasu, nie poprawa całego portfela.",
            "scenarios",
            (
                EngineeringScenario(
                    "Klient daje Z1 dodatkowe 100 min",
                    (
                        ScenarioEvent(
                            "deadline_shift",
                            "Z1",
                            100,
                            cause="Klient wydłuża termin; przydział ograniczonego zapasu EDD jest liczony ponownie.",
                        ),
                    ),
                ),
            ),
        ),
        TeachingExperiment(
            "leader_change",
            "3. Kiedy zmienia się najlepsza heurystyka?",
            "what_if/04_leaders/whatif_leaders.csv",
            1,
            "MT",
            "cost",
            "Czy zwiększenie kary Z1 zmieni wybór między MT i MO?",
            "Przy mnożniku 0,25 wygrywa MO: 7,25 zamiast 11 j.p. Przy 1 jest remis: 14 j.p. Przy 4 wygrywa MT: 26 zamiast 41 j.p. MOpt jest osobnym odniesieniem.",
            "leaders",
            (
                EngineeringScenario(
                    "Zmiana stawki Z1",
                    (
                        ScenarioEvent(
                            "rate_factor",
                            "Z1",
                            1,
                            cause="Negocjacje zmieniają karę za minutę opóźnienia Z1.",
                        ),
                    ),
                ),
            ),
            (0.25, 0.5, 1, 2, 4),
        ),
        TeachingExperiment(
            "interaction",
            "4. Dlaczego skutki dwóch przyczyn się nie sumują?",
            "two_stage/05_tradeoff/05_tradeoff.csv",
            1,
            "MT",
            "cost",
            "Jak wspólnie działają wydłużenie terminu Z3 i podwojenie jego stawki kary?",
            "Koszt bazowy wynosi 520 j.p.; po samym A: 220, po samym B: 1020, a po A+B: 420. Efekt wspólny wynosi −300 j.p.; suma oddzielnych zmian nie opisuje połączenia.",
            "interactions",
            (
                EngineeringScenario(
                    "Termin Z3 +30 min i kara ×2",
                    (
                        ScenarioEvent(
                            "deadline_shift", "Z3", 30, cause="Klient daje dodatkowe 30 min."
                        ),
                        ScenarioEvent(
                            "rate_factor",
                            "Z3",
                            2,
                            cause="Jednocześnie obowiązuje dwukrotna stawka kary.",
                        ),
                    ),
                ),
            ),
        ),
    )


def interaction_payload(result: EventInteractionComparison) -> dict:
    return dict(
        schema_version=1,
        analysis="event_interactions",
        first=asdict(result.first),
        second=asdict(result.second),
        metrics=list(result.metrics),
        comparisons=[comparison_payload(c) for c in result.comparisons],
    )


def method_sweep_payload(result: MethodSweepComparison) -> dict:
    return dict(
        schema_version=1,
        analysis="method_leaders",
        objective=result.objective,
        event=asdict(result.event),
        values=list(result.values),
        methods=list(result.methods),
        points=list(result.points),
        transitions=list(result.transitions),
        completed=result.completed,
        rows=[
            {
                **{k: v for k, v in r.items() if k != "comparison"},
                **(
                    {"comparison": comparison_payload(r["comparison"])} if "comparison" in r else {}
                ),
            }
            for r in result.rows
        ],
    )
