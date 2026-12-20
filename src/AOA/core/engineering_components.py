"""Read-only BOM admission for engineering-mode comparisons.

All engineering times are minutes. The inventory allocator is shared with Auto
Queue, but its legacy *_h columns receive explicitly normalized MINUTES here.
Reservations are computed once, in deadline/id order, before any optimization.
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass, fields, replace
from hashlib import sha256
from math import isfinite
from pathlib import Path

import pandas as pd

from AOA.core.component_inventory import (
    READY,
    UNSCHEDULABLE,
    WAITING_COMPONENTS,
    annotate_component_readiness,
)
from AOA.core.flowshop import FlowShopJob
from AOA.core.optimization.models import Job


@dataclass(frozen=True)
class EngineeringComponentCase:
    jobs: tuple[Job, ...]
    orders: pd.DataFrame
    bom: pd.DataFrame
    inventory: pd.DataFrame
    sources_json: str


@dataclass(frozen=True)
class EngineeringComponentQueue:
    jobs: tuple[Job, ...]
    rows: tuple[dict, ...]
    admitted: tuple[str, ...]
    blocked: tuple[str, ...]
    verified: bool


def component_sources_json(path: str | Path) -> str:
    source = Path(path)
    files = [source, source.with_name("bom.csv"), source.with_name("inventory.csv")]
    files.extend(
        p
        for name in ("setup_matrix.csv", "suppliers.csv")
        if (p := source.with_name(name)).is_file()
    )
    return json.dumps(
        {p.name: sha256(p.read_bytes()).hexdigest() if p.is_file() else None for p in files},
        sort_keys=True,
    )


def _frame(data: bytes, label: str) -> pd.DataFrame:
    try:
        return pd.read_csv(io.BytesIO(data), encoding="utf-8-sig", dtype=str, keep_default_na=False)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as exc:
        raise ValueError(f"Nie można odczytać {label}: {exc}") from exc


def _columns(frame: pd.DataFrame, columns: set[str], label: str) -> None:
    if missing := columns - set(frame.columns):
        raise ValueError(f"{label}: brak kolumn {', '.join(sorted(missing))}.")
    for column in columns - {"quantity", "quantity_per_unit", "ilosc_szt", "available_at_min"}:
        frame[column] = frame[column].str.strip()
        if (frame[column] == "").any():
            raise ValueError(f"{label}: puste wartości w {column}.")


def _numbers(frame: pd.DataFrame, column: str, *, positive: bool, label: str) -> None:
    try:
        values = frame[column].map(lambda x: float(str(x).replace(",", ".")))
    except (TypeError, ValueError):
        raise ValueError(f"{label}: {column} musi zawierać liczby.") from None
    if any(not isfinite(v) or (v <= 0 if positive else v < 0) for v in values):
        raise ValueError(f"{label}: nieprawidłowa ilość lub czas w {column}.")
    frame[column] = values


def load_setup_matrix(source: Path, jobs: list[Job], orders: pd.DataFrame) -> list[Job]:
    path = source.with_name("setup_matrix.csv")
    if not path.is_file():
        return jobs
    frame = _frame(path.read_bytes(), path.name)
    _columns(frame, {"from_product", "to_product", "machine", "setup_min"}, path.name)
    _numbers(frame, "machine", positive=True, label=path.name)
    _numbers(frame, "setup_min", positive=False, label=path.name)
    products = {
        str(r["zlecenie"]).strip(): str(r.get("produkt_id", "")).strip()
        or str(r["zlecenie"]).strip()
        for r in orders.to_dict("records")
    }
    codes = set(products.values())
    if frame.empty or frame.duplicated(["from_product", "to_product", "machine"]).any():
        raise ValueError("Pusta macierz lub powtórzone przejście dla tej samej maszyny.")
    transitions: dict[str, list] = {}
    for r in frame.itertuples(index=False):
        if r.from_product not in codes or r.to_product not in codes:
            raise ValueError("Nieznany produkt w macierzy przezbrojeń.")
        if not r.machine.is_integer() or r.machine > 8:
            raise ValueError("Numer maszyny w macierzy powinien należeć do 1–8.")
        transitions.setdefault(r.to_product, []).append(
            (r.from_product, int(r.machine), r.setup_min)
        )
    return [
        FlowShopJob(
            **vars(j),
            product_code=products[j.job_id],
            setup_transitions=tuple(transitions.get(products[j.job_id], [])),
        )
        if not isinstance(j, FlowShopJob)
        else replace(
            j,
            product_code=products[j.job_id],
            setup_transitions=tuple(transitions.get(products[j.job_id], [])),
        )
        for j in jobs
    ]


def load_component_case(
    path: str | Path, jobs: list[Job], orders: pd.DataFrame, source_bytes: bytes
) -> EngineeringComponentCase | None:
    source = Path(path)
    bom_path, inventory_path = source.with_name("bom.csv"), source.with_name("inventory.csv")
    if bom_path.exists() != inventory_path.exists():
        raise ValueError("Kolejka komponentów wymaga razem bom.csv i inventory.csv.")
    if not bom_path.exists():
        if {"produkt_id", "ilosc_szt"} <= set(orders) and not any(
            name in orders and orders[name].str.strip().ne("").all()
            for name in ("components_ready_min", "stock_status")
        ):
            raise ValueError(
                "Nie można sprawdzić dostępności produktów. Umieść bom.csv i inventory.csv "
                "obok zamówień albo jawnie podaj dostępność w CSV."
            )
        return None
    before = component_sources_json(source)
    if json.loads(before)[source.name] != sha256(source_bytes).hexdigest():
        raise ValueError("Zamówienia zmieniły się podczas odczytu. Wczytaj ponownie.")
    bom = _frame(bom_path.read_bytes(), "BOM")
    inventory = _frame(inventory_path.read_bytes(), "magazynu")
    orders = orders.copy()
    _columns(orders, {"zlecenie", "produkt_id", "ilosc_szt"}, "Zamówienia")
    _columns(bom, {"produkt_id", "component_sku", "quantity_per_unit"}, "BOM")
    _columns(inventory, {"lot_id", "component_sku", "quantity"}, "Magazyn")
    if bom.empty:
        raise ValueError("BOM nie może być pusty w analizie komponentów.")
    if not set(orders["produkt_id"]).issubset(set(bom["produkt_id"])):
        raise ValueError("Brak produktu w BOM. Nie można założyć gotowości bez jego definicji.")
    if (
        bom.duplicated(["produkt_id", "component_sku"]).any()
        or inventory["lot_id"].duplicated().any()
    ):
        raise ValueError("Powtórzony produkt/SKU w BOM albo identyfikator partii magazynowej.")
    for frame, column, positive, label in [
        (orders, "ilosc_szt", True, "Zamówienia"),
        (bom, "quantity_per_unit", True, "BOM"),
        (inventory, "quantity", False, "Magazyn"),
    ]:
        _numbers(frame, column, positive=positive, label=label)
    # Normalize exactly once; allocator column names are legacy, not its units.
    if "available_at_min" in inventory and "available_at_h" in inventory:
        raise ValueError("Magazyn: podaj czas w minutach albo godzinach, nie w obu jednostkach.")
    if "available_at_min" in inventory:
        _numbers(inventory, "available_at_min", positive=False, label="Magazyn")
        inventory["available_at_h"] = inventory["available_at_min"]
    elif "available_at_h" in inventory:
        _numbers(inventory, "available_at_h", positive=False, label="Magazyn")
        inventory["available_at_h"] *= 60
        if not all(isfinite(v) for v in inventory["available_at_h"]):
            raise ValueError("Czas dostawy przekracza zakres obliczeń.")
    else:
        raise ValueError("Magazyn wymaga available_at_min albo available_at_h.")
    risk_fields = {"delay_probability", "delay_min"}
    if risk_fields.intersection(inventory):
        if not risk_fields.issubset(inventory):
            raise ValueError("Podaj razem delay_probability i delay_min dla dostaw.")
        for column in sorted(risk_fields):
            inventory[column] = inventory[column].replace("", "0")
            _numbers(inventory, column, positive=False, label="Magazyn")
        if (inventory["delay_probability"] > 1).any():
            raise ValueError("Prawdopodobieństwo opóźnienia dostawy musi należeć do [0, 1].")
        for row in inventory.itertuples(index=False):
            if row.delay_probability and (not row.delay_min or not row.available_at_h):
                raise ValueError("Ryzyko dotyczy przyszłej dostawy z dodatnim czasem opóźnienia.")
            if not isfinite(row.available_at_h + row.delay_min):
                raise ValueError("Czas opóźnionej dostawy przekracza zakres obliczeń.")
    if component_sources_json(source) != before:
        raise ValueError(
            "Zamówienia, BOM lub magazyn zmieniły się podczas odczytu. Wczytaj ponownie."
        )
    return EngineeringComponentCase(tuple(jobs), orders, bom, inventory, before)


def prepare_component_queue(case: EngineeringComponentCase) -> EngineeringComponentQueue:
    due = {j.job_id: j.deadline for j in case.jobs}
    orders = case.orders.assign(_deadline=case.orders["zlecenie"].map(due)).sort_values(
        ["_deadline", "zlecenie"], kind="stable"
    )
    # Guard overflow before the shared allocator multiplies quantities.
    for row in case.bom.itertuples(index=False):
        for quantity in orders.loc[orders["produkt_id"] == row.produkt_id, "ilosc_szt"]:
            if not isfinite(float(row.quantity_per_unit) * quantity):
                raise ValueError("Zapotrzebowanie komponentów przekracza zakres obliczeń.")
    annotated = annotate_component_readiness(orders, case.bom, case.inventory, round_values=False)
    positions = {job_id: i for i, job_id in enumerate(annotated["zlecenie"], 1)}
    by_id = {str(row["zlecenie"]): row for _, row in annotated.iterrows()}
    # A shipment can supply several jobs. Keep its identity after allocation.
    risks = {
        row.lot_id: (float(row.delay_probability), float(row.delay_min))
        for row in case.inventory.itertuples(index=False)
        if getattr(row, "delay_probability", 0) and row.available_at_h > 0
    }
    prepared: list[Job] = []
    for job in case.jobs:
        row = by_id[job.job_id]
        status = str(row["stock_status"])
        ready = float(row["components_ready_h"]) if status != UNSCHEDULABLE else 0.0
        reservations = json.loads(row["stock_reservation"])
        for reservation in reservations:
            reservation["available_at_min"] = reservation.pop("available_at_h")
            if reservation["lot_id"] in risks:
                probability, delay = risks[reservation["lot_id"]]
                reservation.update(delay_probability=probability, delay_min=delay)
        record = {
            "queue_position": positions[job.job_id],
            "job_id": job.job_id,
            "product_id": str(row["produkt_id"]),
            "quantity": float(row["ilosc_szt"]),
            "status": status,
            "ready_min": ready if status != UNSCHEDULABLE else None,
            "missing_components": str(row["missing_components"]),
            "reservations": reservations,
            "verified": True,
        }
        base = (
            job
            if isinstance(job, FlowShopJob)
            else FlowShopJob(**{f.name: getattr(job, f.name) for f in fields(Job)})
        )
        prepared.append(
            replace(
                base,
                components_ready_h=ready,
                material_wait_h=ready,
                stock_status=status,
                missing_components=str(row["missing_components"]),
                stock_reservation=json.dumps(reservations, ensure_ascii=False),
                component_record_json=json.dumps(record, ensure_ascii=False),
                component_sources_json=case.sources_json,
            )
        )
    return component_queue_state(prepared)


def component_queue_state(jobs: list[Job]) -> EngineeringComponentQueue:
    rows = []
    for job in jobs:
        raw = getattr(job, "component_record_json", "")
        rows.append(
            json.loads(raw)
            if raw
            else {
                "job_id": job.job_id,
                "product_id": "",
                "quantity": 1,
                "status": job.stock_status,
                "ready_min": job.components_ready_h if job.stock_status != UNSCHEDULABLE else None,
                "missing_components": job.missing_components,
                "reservations": [],
                "verified": False,
            }
        )
    return EngineeringComponentQueue(
        tuple(jobs),
        tuple(rows),
        tuple(j.job_id for j in jobs if j.stock_status != UNSCHEDULABLE),
        tuple(j.job_id for j in jobs if j.stock_status == UNSCHEDULABLE),
        all(r["verified"] for r in rows),
    )


def component_status_label(status: str) -> str:
    return {
        READY: "gotowe",
        WAITING_COMPONENTS: "oczekuje na dostawę",
        UNSCHEDULABLE: "zablokowane",
    }.get(status, status)
