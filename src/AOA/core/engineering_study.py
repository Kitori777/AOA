"""Paired experiments on actual engineering method plans with resumable sample batches."""

from __future__ import annotations

import json
from collections import defaultdict
from concurrent.futures import CancelledError
from dataclasses import asdict, dataclass, replace
from math import isfinite
from pathlib import Path

import numpy as np
import pandas as pd

from AOA.core.engineering_components import (
    component_sources_json,
    load_component_case,
    prepare_component_queue,
)
from AOA.core.esm_project import evaluate_esm_methods, prepare_esm_flow_jobs
from AOA.core.flowshop import FLOW_METHODS, FlowShopJob, validate_flowshop
from AOA.core.monte_carlo import SimulationControl
from AOA.core.most import most_available
from AOA.core.simulation_store import database, encoded, signature
from AOA.core.study_replay import Replay, StudyConfig, calendar, delivery_events

VERSION = 1
METRICS = ("sto", "cost", "waste", "end", "loss", "penalty", "changes", "sheet_pct")


def supplier_options(source, jobs):
    """Offer = extra future lots for one purchasing option. Price only reserved units."""
    yield "Bez zakupu", jobs, 0.0
    path = source.with_name("suppliers.csv")
    if not path.exists():
        return
    rows = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    required = {
        "supplier",
        "lot_id",
        "component_sku",
        "quantity",
        "available_at_min",
        "unit_price",
        "delay_probability",
        "delay_min",
    }
    if rows.empty or not required.issubset(rows):
        raise ValueError("suppliers.csv wymaga kolumn " + ", ".join(sorted(required)))
    for col in required:
        rows[col] = rows[col].str.strip()
        if rows[col].eq("").any():
            raise ValueError("Pusta kolumna w ofercie: " + col)
    orders = pd.read_csv(source, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    case = load_component_case(source, jobs, orders, source.read_bytes())
    if not case:
        raise ValueError("Dostawcy wymagają BOM i magazynu.")
    if not set(rows.component_sku) <= set(case.bom.component_sku):
        raise ValueError("Nieznany komponent w ofercie dostawcy.")
    if rows.lot_id.duplicated().any() or set(rows.lot_id) & set(case.inventory.lot_id):
        raise ValueError("Identyfikatory partii muszą być unikalne w ofertach i magazynie.")
    if "Bez zakupu" in set(rows.supplier):
        raise ValueError("Zastrzeżona nazwa wariantu dostawcy.")
    for col in required - {"supplier", "component_sku", "lot_id"}:
        rows[col] = rows[col].str.replace(",", ".", regex=False).astype(float)
        if not all(isfinite(x) and x >= 0 for x in rows[col]):
            raise ValueError("Nieprawidłowa oferta: " + col)
    if (
        (rows.quantity <= 0).any()
        or (rows.available_at_min <= 0).any()
        or (rows.delay_probability > 1).any()
        or ((rows.delay_min == 0) & (rows.delay_probability > 0)).any()
        or not all(isfinite(x) for x in rows.available_at_min + rows.delay_min)
    ):
        raise ValueError("Sprawdź ilości, czasy i ryzyko w ofertach.")
    rows["available_at_h"] = rows.available_at_min
    for name, lots in rows.groupby("supplier", sort=True):
        inv = pd.concat([case.inventory, lots], ignore_index=True)
        for col in ("delay_probability", "delay_min"):
            inv[col] = inv[col].fillna(0.0)
        q = prepare_component_queue(replace(case, inventory=inv))
        prices = dict(zip(lots.lot_id, lots.unit_price, strict=True))
        price = sum(
            r["quantity"] * prices.get(r["lot_id"], 0.0)
            for job in q.rows
            for r in job["reservations"]
        )
        if not isfinite(price):
            raise ValueError("Przekroczony zakres kosztu zakupu.")
        yield name, list(q.jobs), price


@dataclass
class Variant:
    name: str
    jobs: list
    blocked: list
    price: float
    plans: dict
    statuses: dict


@dataclass
class Study:
    title: str
    config: StudyConfig
    machines: int
    variants: list[Variant]
    inputs: dict
    warnings: list

    def snapshot(self):
        return json.loads(encoded(dict(version=VERSION, **asdict(self))))

    @classmethod
    def restore(cls, data):
        if data.get("version") != VERSION:
            raise ValueError("Nieobsługiwana wersja badania.")
        variants = []
        for row in data["variants"]:
            jobs = []
            for obj in row["jobs"]:
                values = dict(obj)
                for key in ("machine_times", "machine_setup_times", "eligible_machines"):
                    values[key] = tuple(values[key])
                values["setup_transitions"] = tuple(map(tuple, values["setup_transitions"]))
                jobs.append(FlowShopJob(**values))
            validate_flowshop(jobs, data["machines"])
            if any(
                sorted(order) != sorted(j.job_id for j in jobs) for order in row["plans"].values()
            ):
                raise ValueError("Nieprawidłowa kolejność w zapisie.")
            variants.append(Variant(**{**row, "jobs": jobs}))
        return cls(
            data["title"],
            StudyConfig(**data["config"]),
            data["machines"],
            variants,
            data["inputs"],
            data["warnings"],
        )


def prepare_study(title, source, jobs, machines, time_mode, cfg, control=None):
    if cfg.machine > machines:
        raise ValueError("Wskazana maszyna nie istnieje w tym przykładzie.")
    source = Path(source)
    inputs = json.loads(component_sources_json(source))
    variants = []
    warnings = []
    for name, group, price in supplier_options(source, jobs):
        if control:
            control.checkpoint(0, 1)
        blocked = [j.job_id for j in group if j.stock_status == "UNSCHEDULABLE"]
        active = [j for j in group if j.stock_status != "UNSCHEDULABLE"]
        if not active:
            warnings.append(name + " — brak dopuszczonych zleceń.")
            continue
        planned = prepare_esm_flow_jobs(active, n_machines=machines, time_mode=time_mode)
        planned = [j if isinstance(j, FlowShopJob) else FlowShopJob(**vars(j)) for j in planned]
        methods = list(FLOW_METHODS)
        if not most_available(planned, machines, cfg.objective):
            methods.remove("MOST")
            warnings.append(name + " — MOST pominięto ze względu na dostępność lub przezbrojenia.")
        results = evaluate_esm_methods(
            group,
            methods,
            n_machines=machines,
            time_mode=time_mode,
            objective=cfg.objective,
            mc_control=control,
        )
        plans = {r["method"]: r["scheduled_order"] for r in results}
        statuses = {
            r["method"]: r.get("admitted_optimality_status", r["optimality_status"])
            for r in results
        }
        # A sheet limit defines another initial plan only. Its nominal bound
        # need not hold in a disturbed trial.
        if (
            all(j.sheet_area_pct is not None for j in planned)
            and len({j.material for j in planned}) == 1
        ):
            baseline = next(r for r in results if r["method"] == "MOPT")
            if baseline["flowshop_solution"].confirmed or cfg.objective == "cost":
                try:
                    sheet = evaluate_esm_methods(
                        group,
                        ["MOPT"],
                        n_machines=machines,
                        time_mode=time_mode,
                        objective="waste",
                        epsilon_min=cfg.epsilon_min,
                    )[0]
                except ValueError as exc:
                    if "Nie potwierdzono minimum STO" not in str(exc):
                        raise
                    warnings.append(
                        name + " — MOpt-ε pominięto z powodu niepotwierdzonego minimum STO."
                    )
                else:
                    plans["MOPT_EPS"] = sheet["scheduled_order"]
                    statuses["MOPT_EPS"] = sheet.get(
                        "admitted_optimality_status", sheet["optimality_status"]
                    )
            else:
                warnings.append(
                    name + " — MOpt-ε pominięto z powodu niepotwierdzonego minimum STO."
                )
        variants.append(Variant(name, planned, blocked, price, plans, statuses))
    if not variants:
        raise ValueError("Żaden wariant nie pokrywa potrzeb materiałowych zleceń.")
    if inputs != json.loads(component_sources_json(source)):
        raise ValueError("Pliki zmieniły się podczas przygotowania badania.")
    if any(v.blocked for v in variants):
        warnings.append(
            "Porównaj zakres zamówień. Warianty częściowe zawierają wyłącznie dopuszczone zlecenia."
        )
    if (
        any(all(j.sheet_area_pct is not None for j in v.jobs) for v in variants)
        and not cfg.sheet_mass_kg
    ):
        warnings.append(
            "Nie podano masy arkusza. Bilans powierzchni pokazano osobno poza kryterium odpadu w kg."
        )
    return Study(title, cfg, machines, variants, inputs, warnings)


def create_study(path, study):
    # Exclusive creation prevents overwriting a previous or unrelated file.
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = study.snapshot()
    with path.open("xb"):
        pass
    with database(path) as db:
        db.execute("CREATE TABLE study(data TEXT, checksum TEXT)")
        db.execute("INSERT INTO study VALUES(?,?)", (encoded(data), signature(data)))
        db.execute("CREATE TABLE trials(n INTEGER PRIMARY KEY, payload TEXT, checksum TEXT)")


def load_study(path):
    if not Path(path).is_file():
        raise FileNotFoundError(path)
    with database(Path(path)) as db:
        data, checksum = db.execute("SELECT data,checksum FROM study").fetchone()
        data = json.loads(data)
        if signature(data) != checksum:
            raise ValueError("Uszkodzony opis badania.")
        return Study.restore(data)


def draw(study, variant, trial, p):
    cfg = study.config
    return calendar(cfg, trial, study.machines, p) + delivery_events(variant.jobs, cfg, trial)


def realization(study, index, method, adaptive, trial, p):
    v = study.variants[index]
    result = Replay(v.jobs, study.config).simulate(
        v.plans[method], draw(study, v, trial, p), adaptive
    )
    result["cost"] += v.price
    result.update(
        purchase=v.price,
        trial=trial,
        probability=p,
        method=method,
        supplier=v.name,
        adaptive=adaptive,
    )
    return result


def keys(study):
    return [
        (i, method, a, p)
        for i, v in enumerate(study.variants)
        for method in sorted(v.plans)
        for a in ([False, True] if study.config.adaptive else [False])
        for p in study.config.probabilities
    ]


def samples(study, trial, replays):
    cache = {}
    values = []
    deliveries = [delivery_events(v.jobs, study.config, trial) for v in study.variants]
    for i, method, a, p in keys(study):
        v = study.variants[i]
        events = calendar(study.config, trial, study.machines, p) + deliveries[i]
        order = tuple(v.plans[method])
        key = i, order, a and bool(events), tuple(events)
        if key not in cache:
            plan = replays[i].simulate(order, events, a)
            plan["cost"] += v.price
            plan["changes"] = len(plan["changes"])
            cache[key] = [plan[k] for k in METRICS]
        values.append(cache[key])
    return values


def run_study(path, control=None):
    path = Path(path)
    study = load_study(path)
    control = control or SimulationControl()
    total = study.config.trials
    replays = [Replay(v.jobs, study.config) for v in study.variants]
    with database(path) as db:
        count, last = db.execute("SELECT COUNT(*),coalesce(MAX(n),0) FROM trials").fetchone()
        if last != count or count > total:
            raise ValueError("Nieciągły zapis prób.")
        control.restored = count
        for n in range(count + 1, total + 1):
            if control.stopping:
                db.commit()
            try:
                control.checkpoint(n - 1, total)
            except CancelledError:
                db.commit()
                raise
            values = samples(study, n, replays)
            db.execute(
                "INSERT INTO trials VALUES(?,?,?)", (n, encoded(values), signature([n, values]))
            )
            if n % 10 == 0 or control.stopping:
                db.commit()
        db.commit()
        control.checkpoint(total, total)
    return summarize(path, study)


def interesting_trial(path, study, focus):
    """Find a saved trial with a reschedule, then prefer more interrupted work."""
    target = (focus["variant"], focus["method"], focus["adaptive"], focus["probability"])
    index = keys(study).index(target)
    with database(Path(path)) as db:
        # Index components are derived exclusively from the fixed metric schema.
        change = f"$[{index}][{METRICS.index('changes')}]"
        loss = f"$[{index}][{METRICS.index('loss')}]"
        sto = f"$[{index}][{METRICS.index('sto')}]"
        return db.execute(
            "SELECT n FROM trials ORDER BY json_extract(payload,?) DESC, "
            "json_extract(payload,?) DESC,json_extract(payload,?) DESC,n LIMIT 1",
            (change, loss, sto),
        ).fetchone()[0]


def compromise(rows, weights):
    # Only the largest covered portfolios are eligible. Never compare two different job sets.
    maximum = max(r["coverage"] for r in rows)
    groups = defaultdict(list)
    for r in rows:
        r.update(pareto=False, score=None, selected=False)
        if r["coverage"] == maximum:
            groups[(r["probability"], tuple(r["blocked"]))].append(r)
    for group in groups.values():
        vals = np.array(
            [[r[k] for k in ("sto", "cost", "waste")] for r in group], dtype=float
        ).round(9)
        span = np.ptp(vals, axis=0)
        norm = (vals - vals.min(axis=0)) / np.where(span > 1e-10, span, 1.0)
        for r, v, row in zip(group, vals, norm, strict=True):
            r["pareto"] = not bool(np.any(np.all(vals <= v, axis=1) & np.any(vals < v, axis=1)))
            r["score"] = float(np.average(row, weights=weights))
        winner = min(
            (r for r in group if r["pareto"]),
            key=lambda r: (
                r["score"],
                r["sto"],
                r["cost"],
                r["waste"],
                r["end"],
                r["adaptive"],
                r["method"],
            ),
        )
        winner["selected"] = True
    return rows


def summarize(path, study):
    options = keys(study)
    # Store only STO samples for the quantile, stream the other means.
    means = np.zeros((len(options), len(METRICS)))
    count = 0
    with database(Path(path)) as db:
        if db.execute("SELECT COUNT(*) FROM trials").fetchone()[0] != study.config.trials:
            raise ValueError("Nieukończone badanie.")
        sto = np.empty((study.config.trials, len(options)))
        for n, raw, checksum in db.execute("SELECT n,payload,checksum FROM trials ORDER BY n"):
            values = json.loads(raw)
            if n != count + 1 or signature([n, values]) != checksum or len(values) != len(options):
                raise ValueError("Niepoprawny zapis próby.")
            arr = np.array(values, dtype=float)
            if arr.shape != means.shape or not np.isfinite(arr[:, :-1]).all():
                raise ValueError("Nieprawidłowe miary w zapisie próby.")
            means += arr
            sto[count] = arr[:, 0]
            count += 1
    out = []
    columns = {option: index for index, option in enumerate(options)}
    for (i, m, a, p), metrics, series in zip(options, means / count, sto.T, strict=True):
        v = study.variants[i]
        row = dict(zip(METRICS, map(float, metrics), strict=True))
        if not isfinite(row["sheet_pct"]):
            row["sheet_pct"] = None
        if a:
            differences = series - sto[:, columns[(i, m, False, p)]]
            row.update(
                paired_sto=float(differences.mean()),
                paired_ci=float(1.96 * differences.std(ddof=1) / np.sqrt(count))
                if count > 1
                else None,
                better=int(np.count_nonzero(differences < -1e-9)),
                worse=int(np.count_nonzero(differences > 1e-9)),
                improvement_trial=int(differences.argmin()) + 1
                if differences.min() < -1e-9
                else None,
                deterioration_trial=int(differences.argmax()) + 1
                if differences.max() > 1e-9
                else None,
            )
        row.update(
            variant=i,
            supplier=v.name,
            method=m,
            adaptive=a,
            probability=p,
            blocked=sorted(v.blocked),
            coverage=len(v.jobs),
            purchase=v.price,
            p90=float(np.quantile(series, 0.9)),
            peak_trial=int(series.argmax()) + 1,
            order=v.plans[m],
            ci95=float(1.96 * np.std(series, ddof=1) / np.sqrt(count)) if count > 1 else None,
        )
        out.append(row)
    return compromise(out, study.config.weights)
