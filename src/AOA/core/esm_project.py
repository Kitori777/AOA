from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from math import isfinite
from pathlib import Path
from time import perf_counter

import pandas as pd

from AOA.core.engineering_methods import (
    evaluate_robust_flowshop,
    sequence_component_ready_flowshop,
    sequence_eco_flowshop,
)
from AOA.core.esm_costs import DelayPenalty, job_penalty, objective_value, validate_objective
from AOA.core.experiment_catalog import EXPERIMENT_LABELS
from AOA.core.flowshop import (
    FLOW_METHODS,
    FlowShopJob,
    FlowShopResult,
    evaluate_flowshop,
    flowshop_key,
    flowshop_order,
    solve_flowshop,
    validate_flowshop,
)
from AOA.core.monte_carlo import MonteCarloConfig, SimulationControl
from AOA.core.most import MOST_REQUIREMENTS, solve_most
from AOA.core.optimization.models import Job
from AOA.core.sheet_waste import attach_sheet_usage

COST_COLUMNS = ("koszt_opoznienia_na_min", "dopuszczalne_opoznienie_min")


def esm_csv_has_costs(content: bytes) -> bool:
    header = next(csv.reader(io.StringIO(content.decode("utf-8-sig"))), [])
    return any(column in header for column in COST_COLUMNS)


ESM_METHODS: tuple[str, ...] = (
    "MT",
    "MO",
    "MZO",
    "MOPT",
    "ECO_WASTE",
    "COMPONENT_READY_EDD",
    "ROBUST_MC",
)
ESM_NOMINAL_METHODS = (*ESM_METHODS[:4], "MOST", *ESM_METHODS[4:])
ESM_COLUMNS: tuple[str, ...] = ("zlecenie", "czas_obrobki_min", "termin_min")
ESM_OPTIONAL_COLUMNS: tuple[str, ...] = (
    "material",
    "ksztalt",
    "odpad_kg",
    "czas_przezbrojenia_min",
    "odpad_przezbrojenia_kg",
    "dozwolone_maszyny",
    "components_ready_min",
    "stock_status",
)
ESM_MAX_JOBS = 10
ESM_MAX_MACHINES = 8
ESM_TREE_VIEW_LIMIT = 45
ESM_DEFAULT_SCENARIO = "esm_jobs.csv"
ESM_COMPARISON_METHODS = ("MT", "MO", "MZO", "MOPT")
ESM_TIME_MODES = {
    "total": "Laczny czas podzielony na maszyny",
    "per_machine": "Pelny czas na kazdej maszynie",
    "file": "Oryginalne czasy etapow z pliku",
}

ESM_SCENARIO_LABELS: dict[str, str] = {
    **EXPERIMENT_LABELS,
    "study_supply.csv": "BADANIE | X2 na stanie częściowo, dwaj dostawcy i macierz przezbrojeń | 2 maszyny",
    **{
        f"Dylewski_1M_Przyklad_{i}.csv": f"Dylewski | przykład {i} | {jobs} zlecenia, 1 maszyna"
        for i, jobs in enumerate((3, 3, 3, 4), start=1)
    },
    "whatif_bottleneck.csv": "Co jeśli 3 | którą maszynę usprawnić? | 4 zlecenia, 2 maszyny",
    "whatif_leaders.csv": "Co jeśli 4 | kiedy zmienia się lider? | 4 zlecenia, 1 maszyna",
    "whatif_outage_transfer.csv": "Co jeśli 5 | zatrzymanie M1 lub M2 | 4 zlecenia, 2 maszyny",
    "whatif_outage_delivery.csv": "Co jeśli 6 | dostawa i awaria M2 | 4 zlecenia, 2 maszyny",
    "whatif_process.csv": "Co jeśli 1 | wydajność, przezbrojenia i straty | 4 zlecenia, 1 maszyna",
    "whatif_recovery.csv": "Co jeśli 2 | dostawy i uzupełnienie braków | 5 zleceń, 2 maszyny",
    "01_complete.csv": "Dwie kolejki 1 | komplet komponentów | 4 zlecenia, 1 maszyna",
    "02_delivery.csv": "Dwie kolejki 2 | dostawa po 30 min | 3 zlecenia, 1 maszyna",
    "03_missing.csv": "Dwie kolejki 3 | brak jednego komponentu | 5 zleceń, 2 maszyny",
    "04_shared.csv": "Dwie kolejki 4 | wspólny zapas | 4 zlecenia, 2 maszyny",
    "05_tradeoff.csv": "Dwie kolejki 5 | termin, koszt i arkusze | 4 zlecenia, 1 maszyna",
    "06_line_m2.csv": "Dwie kolejki 6 | MOST, oczekiwanie na M2 | 4 zlecenia, 2 maszyny",
    "07_line_m3.csv": "Dwie kolejki 7 | MOST, dodatkowa M3 | 4 zlecenia, 3 maszyny",
    "08_split_delivery.csv": "Dwie kolejki 8 | dostawy w 8. i 16. minucie | 4 zlecenia, 3 maszyny",
    "09_missing_x.csv": "Dwie kolejki 9 | brak X i zwolnienie KIT | 4 zlecenia, 3 maszyny",
    "10_x123.csv": "Dwie kolejki 10 | X1, X2, X3 na stanie | 1 maszyna",
    "11_no_x2.csv": "Dwie kolejki 11 | X1 i X3 na stanie, brak X2 | 1 maszyna",
    "12_x2_min4.csv": "Dwie kolejki 12 | dostawa X2 w 4. minucie | podczas Z1",
    "13_x2_min6.csv": "Dwie kolejki 13 | dostawa X2 w 6. minucie | koniec Z1",
    "14_x2_min8.csv": "Dwie kolejki 14 | dostawa X2 w 8. minucie | po Z1",
    "15_x2_min25.csv": "Dwie kolejki 15 | dostawa X2 w 25. minucie | przestój",
    "16_no_x1.csv": "Dwie kolejki 16 | brak X1, dostępne X2 i X3",
    "17_no_x3.csv": "Dwie kolejki 17 | brak X3, dostępne X1 i X2",
    "18_only_x2.csv": "Dwie kolejki 18 | tylko X2 na stanie",
    "19_empty.csv": "Dwie kolejki 19 | pusty magazyn, brak dostaw",
    "mper_2014_sheet_waste.csv": "MPER 2014 | odpad arkuszy | ε=10 min | 2 arkusze, odpad 20%",
    "mper_2017_rys_11.csv": "MPER 2017 | rys. 11, termin Z4=40 min | 2 maszyny | 9 bloków",
    "esm_jobs.csv": "START: esm_jobs.csv - jeden czas zlecenia",
    **{
        f"esm_paper_0{i}.csv": f"MPER 2017 | przykład {i} | 2 maszyny | minimum STO {sto} min"
        for i, sto in enumerate((9, 6, 1, 0), 1)
    },
    **{
        f"ART3_Przyklad_{problem}_W{variant}_koszt_{minimum}{'_zamiast_330' if (problem, variant) == (2, 2) else ''}.csv": (
            "ART3 | 300 zamiast 330 | przykład 2, W2 | tabela 4 | 1 maszyna"
            if (problem, variant) == (2, 2)
            else f"ART3 | przykład {problem}, W{variant} | 1 maszyna | minimum {minimum} j.p."
        )
        for problem, variant, minimum in (
            (1, 1, 80),
            (1, 2, 60),
            (1, 3, 50),
            (1, 4, 30),
            (1, 5, 110),
            (2, 1, 160),
            (2, 2, 300),
        )
    },
    **{
        f"DYLEWSKI_Przyklad_{problem}_W{variant}_koszt_{minimum}.csv": f"DYLEWSKI | przykład {problem}, W{variant} | 2 maszyny | minimum {minimum} j.p."
        for problem, minima in ((1, (9, 9, 16)), (2, (11, 16)), (3, (154, 183, 219, 248)))
        for variant, minimum in enumerate(minima, 1)
    },
}


@dataclass(frozen=True)
class EsmTreeNode:
    node_id: str
    parent_id: str
    edge_label: str
    label: str
    details: str
    depth: int
    chosen: bool
    leaf: bool = False
    status: str = "odrzucony"
    score: float = 0.0
    article_lines: tuple[str, ...] = ()
    cut_orders: tuple[str, ...] = ()
    cut_reason: str = ""
    lower_bound: float | None = None
    mt_reference: bool = False
    decision_rows: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class EsmScenario:
    label: str
    path: Path
    job_count: int
    machine_count: int = 1


def load_esm_jobs(path: str | Path) -> list[Job]:
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"Nie znaleziono pliku ESM: {source}")
    try:
        content = source.read_bytes()
        frame = pd.read_csv(
            io.BytesIO(content), encoding="utf-8-sig", dtype=str, keep_default_na=False
        )
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise ValueError(f"Nie mozna odczytac pliku ESM: {exc}") from exc
    jobs = dataframe_to_esm_jobs(frame)
    from AOA.core.engineering_components import (
        load_component_case,
        load_setup_matrix,
        prepare_component_queue,
    )

    jobs = load_setup_matrix(source, jobs, frame)
    case = load_component_case(source, jobs, frame, content)
    return list(prepare_component_queue(case).jobs) if case is not None else jobs


def list_esm_scenarios(directory: str | Path) -> list[EsmScenario]:
    root = Path(directory)
    if not root.is_dir():
        return []
    scenarios: list[EsmScenario] = []
    for path in sorted(root.rglob("*.csv")):
        try:
            jobs = load_esm_jobs(path)
            job_count = len(jobs)
        except (OSError, ValueError):
            continue
        scenarios.append(
            EsmScenario(
                label=ESM_SCENARIO_LABELS.get(
                    path.name,
                    ("KOSZTY: " if path.parent.name == "costs" else "")
                    + f"{path.stem} ({job_count} zlecen)",
                ),
                path=path,
                job_count=job_count,
                machine_count=len(jobs[0].machine_times) or 1,
            )
        )
    return sorted(
        scenarios,
        key=lambda item: (
            item.path.name != ESM_DEFAULT_SCENARIO,
            item.path.name != "ART3_Przyklad_2_W2_koszt_300_zamiast_330.csv",
            item.path.name not in EXPERIMENT_LABELS,
            EXPERIMENT_LABELS.get(item.path.name, ""),
            not item.label.startswith("ART3 |"),
            item.label.startswith("Dwie kolejki "),
            int(item.path.name[:2]) if item.label.startswith("Dwie kolejki ") else item.job_count,
            item.label,
        ),
    )


def dataframe_to_esm_jobs(frame: pd.DataFrame) -> list[Job]:
    if frame is None or frame.empty:
        raise ValueError("Plik ESM nie zawiera zlecen.")
    stage_columns = [
        f"czas_m{i}_min"
        for i in range(1, ESM_MAX_MACHINES + 1)
        if f"czas_m{i}_min" in frame.columns
    ]
    all_stage_columns = [str(c) for c in frame.columns if str(c).startswith("czas_m")]
    if all_stage_columns and stage_columns != [
        f"czas_m{i}_min" for i in range(1, len(all_stage_columns) + 1)
    ]:
        raise ValueError(
            "Kolumny przeplywu musza stanowic ciag czas_m1_min ... czas_m8_min bez luk."
        )
    required = ("zlecenie", "termin_min") if stage_columns else ESM_COLUMNS
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise ValueError("Brak wymaganych kolumn ESM: " + ", ".join(missing))
    if len(frame) > ESM_MAX_JOBS:
        raise ValueError(f"Tryb pracy inzynierskiej obsluguje maksymalnie {ESM_MAX_JOBS} zlecen.")
    setup_columns = [
        str(c) for c in frame.columns if re.fullmatch(r"czas_przezbrojenia_m\d+_min", str(c))
    ]
    allowed_setups = {f"czas_przezbrojenia_m{i}_min" for i in range(1, len(stage_columns) + 1)}
    if set(setup_columns) - allowed_setups:
        raise ValueError(
            "Przezbrojenia etapow wymagaja odpowiadajacych im czasow operacji M1...Mm."
        )

    jobs: list[Job] = []
    seen: set[str] = set()
    for index, row in frame.reset_index(drop=True).iterrows():
        row_number = index + 2
        job_id = str(row["zlecenie"]).strip()
        if not job_id:
            raise ValueError(f"Wiersz {row_number}: brak identyfikatora zlecenia.")
        if job_id in seen:
            raise ValueError(f"Wiersz {row_number}: powtorzone zlecenie {job_id}.")
        seen.add(job_id)
        machine_times = tuple(_positive_number(row[c], row_number, c) for c in stage_columns)
        processing_time = (
            sum(machine_times)
            if machine_times
            else _positive_number(row["czas_obrobki_min"], row_number, "czas_obrobki_min")
        )
        deadline = _positive_number(row["termin_min"], row_number, "termin_min")
        has_costs = any(
            column in frame.columns
            for column in ("koszt_opoznienia_na_min", "dopuszczalne_opoznienie_min")
        )
        has_sheets = "powierzchnia_arkusza_pct" in frame.columns
        loss = _optional_nonnegative_number(row, "strata_procesu_arkusza_pct", row_number)
        if loss and not has_sheets:
            raise ValueError(f"Wiersz {row_number}: strata wymaga powierzchnia_arkusza_pct.")
        job_type = FlowShopJob if machine_times or has_costs or has_sheets else Job
        jobs.append(
            job_type(
                job_id=job_id,
                processing_time=processing_time,
                deadline=deadline,
                material=str(row.get("material", "")).strip(),
                shape=str(row.get("ksztalt", "")).strip(),
                waste_kg=_optional_nonnegative_number(row, "odpad_kg", row_number),
                setup_time=_optional_nonnegative_number(row, "czas_przezbrojenia_min", row_number),
                changeover_waste_kg=_optional_nonnegative_number(
                    row, "odpad_przezbrojenia_kg", row_number
                ),
                eligible_machines=_eligible_machines(row, row_number),
                components_ready_h=_optional_nonnegative_number(
                    row, "components_ready_min", row_number
                ),
                material_wait_h=_optional_nonnegative_number(
                    row, "components_ready_min", row_number
                ),
                stock_status=str(row.get("stock_status", "READY")).strip().upper() or "READY",
                machine_times=machine_times,
            )
        )
        if has_sheets:
            area = _positive_number(
                row["powierzchnia_arkusza_pct"], row_number, "powierzchnia_arkusza_pct"
            )
            if area > 100:
                raise ValueError(
                    f"Wiersz {row_number}: powierzchnia zlecenia przekracza 100% arkusza."
                )
            sheet_job = jobs[-1]
            assert isinstance(sheet_job, FlowShopJob)
            if area + loss > 100:
                raise ValueError(f"Wiersz {row_number}: wyrób i strata przekraczają 100% arkusza.")
            jobs[-1] = replace(sheet_job, sheet_area_pct=area, sheet_loss_pct=loss)
        if has_costs:
            assert isinstance(jobs[-1], FlowShopJob)
            jobs[-1] = replace(
                jobs[-1],
                tardiness_cost_per_min=_optional_nonnegative_number(
                    row, "koszt_opoznienia_na_min", row_number, default=1.0
                ),
                allowed_tardiness_min=_optional_nonnegative_number(
                    row, "dopuszczalne_opoznienie_min", row_number
                ),
            )
        if machine_times and setup_columns:
            flow_job = jobs[-1]
            assert isinstance(flow_job, FlowShopJob)
            jobs[-1] = replace(
                flow_job,
                machine_setup_times=tuple(
                    _optional_nonnegative_number(row, f"czas_przezbrojenia_m{i}_min", row_number)
                    for i in range(1, len(stage_columns) + 1)
                ),
            )
    if stage_columns:
        validate_flowshop(jobs, len(stage_columns))
    return jobs


def evaluate_esm_methods(
    jobs: list[Job],
    selected_methods: list[str],
    *,
    n_machines: int = 1,
    time_limit_s: float = 10.0,
    max_states: int = 100_000,
    time_mode: str | None = None,
    objective: str = "sto",
    epsilon_min: float = 10.0,
    on_method: Callable[[str], None] | None = None,
    mc_config: MonteCarloConfig | None = None,
    mc_control: SimulationControl | None = None,
) -> list[dict]:
    if not jobs:
        raise ValueError("Brak zlecen do obliczen.")
    unknown = [method for method in selected_methods if method not in ESM_NOMINAL_METHODS]
    if unknown:
        raise ValueError("Tryb pracy inzynierskiej nie udostepnia metod: " + ", ".join(unknown))
    if not 1 <= n_machines <= ESM_MAX_MACHINES:
        raise ValueError(f"Tryb pracy inzynierskiej obsluguje od 1 do {ESM_MAX_MACHINES} maszyn.")
    from AOA.core.engineering_components import component_queue_state

    queue = component_queue_state(jobs)
    verified_gate = queue.verified
    admitted = [job for job in jobs if not verified_gate or job.job_id in queue.admitted]
    if verified_gate and not admitted:
        validate_objective(objective)
        if not selected_methods:
            raise ValueError("Wybierz przynajmniej jedna metode.")
        empty = {
            "order": [],
            "scheduled_order": [],
            "steps": [],
            "sto": 0.0,
            "completion_total": 0.0,
            "total_tardiness_cost": 0.0,
            "total_waste_kg": 0.0,
            "objective": objective,
            "machine_count": n_machines,
            "model": "flowshop",
            "unscheduled_count": len(jobs),
            "blocked_jobs": list(queue.blocked),
            "optimality_status": "PARTIAL_PLAN",
            "elapsed_s": 0.0,
            "component_queue": list(queue.rows),
            "component_verified": True,
            "search_status": "Brak dopuszczonych zleceń; produkcja zablokowana.",
            "admitted_optimality_status": "NO_ADMITTED_JOBS",
        }
        if objective == "waste":
            empty.update(
                waste_model="sheets",
                sheet_waste_pct=0.0,
                sheets_used=0,
                minimum_sto_min=None,
                epsilon_min=epsilon_min,
                sto_limit_min=None,
                within_sto_limit=False,
            )
        return [{**empty, "method": method} for method in dict.fromkeys(selected_methods)]
    prepared = prepare_esm_flow_jobs(admitted, n_machines=n_machines, time_mode=time_mode)
    results = evaluate_flowshop_methods(
        prepared,
        selected_methods,
        n_machines=n_machines,
        time_limit_s=time_limit_s,
        max_states=max_states,
        objective=objective,
        epsilon_min=epsilon_min,
        on_method=on_method,
        mc_config=mc_config,
        mc_control=mc_control,
    )
    effective = esm_time_mode(jobs, n_machines, time_mode)
    for result in results:
        result["time_mode"] = effective
        result["component_queue"] = list(queue.rows)
        result["component_verified"] = verified_gate
        if verified_gate:
            result["admitted_optimality_status"] = result["optimality_status"]
            result["blocked_jobs"] = list(queue.blocked)
            result["unscheduled_count"] = len(queue.blocked)
            if queue.blocked:
                result["optimality_status"] = "PARTIAL_PLAN"
                if "search_status" in result:
                    result["search_status"] += "; tylko dopuszczone zlecenia, cały plan niepełny"
        if (
            all(getattr(job, "sheet_area_pct", None) is not None for job in prepared)
            and result.get("waste_model") != "sheets"
        ):
            attach_sheet_usage(result, prepared)
        if "flowshop_solution" in result:
            result["flowshop_solution"].evaluation["time_mode"] = effective
            if verified_gate:
                result["flowshop_solution"].evaluation.update(
                    component_queue=list(queue.rows),
                    component_verified=True,
                    unscheduled_count=len(queue.blocked),
                    blocked_jobs=list(queue.blocked),
                    admitted_optimality_status=result["admitted_optimality_status"],
                )
                if queue.blocked:
                    result["flowshop_solution"].evaluation["search_status"] = result.get(
                        "search_status", "plan niepełny"
                    )
    return results


def esm_time_mode(jobs: list[Job], n_machines: int, time_mode: str | None = None) -> str:
    """Keep explicit operation data when possible; scalar data always uses flow."""
    if time_mode is not None:
        if time_mode not in ESM_TIME_MODES:
            raise ValueError("Nieznany sposob interpretacji czasu ESM.")
        return time_mode
    return "file" if jobs and all(len(j.machine_times) >= n_machines for j in jobs) else "total"


def prepare_esm_flow_jobs(
    jobs: list[Job], *, n_machines: int, time_mode: str | None = None
) -> list[Job]:
    """Build immutable runtime operations; never write or modify the source CSV.

    total: processing_time is line-wide work, distributed evenly over m stages.
    per_machine: processing_time is repeated at every stage (a separate model).
    file: preserve supplied stage times, including their per-stage setups.
    Scalar setup is line-wide in total mode and per-stage in per_machine mode.
    Explicit setup vectors are summed before redistribution, like processing.
    """
    if isinstance(n_machines, bool) or not isinstance(n_machines, int) or not 1 <= n_machines <= 8:
        raise ValueError("Przeplyw obsluguje od 1 do 8 maszyn.")
    if not jobs:
        raise ValueError("Brak zlecen do obliczen.")
    mode = esm_time_mode(jobs, n_machines, time_mode)
    prepared = []
    for job in jobs:
        if mode == "file":
            if len(job.machine_times) < n_machines:
                raise ValueError("Brak czasow etapow: wybierz podzial lacznego czasu w programie.")
            updated = replace(
                job,
                machine_times=job.machine_times[:n_machines],
                processing_time=sum(job.machine_times[:n_machines]),
            )
            if isinstance(updated, FlowShopJob):
                updated = replace(
                    updated, machine_setup_times=updated.machine_setup_times[:n_machines]
                )
            prepared.append(updated)
        else:
            duration = job.processing_time / n_machines if mode == "total" else job.processing_time
            setup_vector = getattr(job, "machine_setup_times", ())
            setup = sum(setup_vector) if setup_vector else job.setup_time
            setup = setup / n_machines if mode == "total" else setup
            updated = replace(
                job,
                machine_times=(duration,) * n_machines,
                processing_time=duration * n_machines,
                setup_time=setup,
            )
            if isinstance(updated, FlowShopJob):
                updated = replace(updated, machine_setup_times=())
            prepared.append(updated)
    validate_flowshop(prepared, n_machines)
    return prepared


def evaluate_flowshop_methods(
    jobs: list[Job],
    selected_methods: list[str],
    *,
    n_machines: int,
    time_limit_s: float = 10.0,
    max_states: int = 100_000,
    objective: str = "sto",
    epsilon_min: float = 10.0,
    on_method: Callable[[str], None] | None = None,
    mc_config: MonteCarloConfig | None = None,
    mc_control: SimulationControl | None = None,
) -> list[dict]:
    validate_flowshop(jobs, n_machines)
    validate_objective(objective)
    if not selected_methods:
        raise ValueError("Wybierz przynajmniej jedna metode.")
    if unsupported := [m for m in selected_methods if m not in FLOW_METHODS]:
        raise ValueError("Nieznane metody przeplywu: " + ", ".join(unsupported))
    if objective == "waste":
        if "MOST" in selected_methods:
            raise ValueError(MOST_REQUIREMENTS)
        from AOA.core.sheet_epsilon import evaluate_sheet_methods

        return evaluate_sheet_methods(
            jobs,
            selected_methods,
            n_machines=n_machines,
            epsilon_min=epsilon_min,
            time_limit_s=time_limit_s,
            max_states=max_states,
            on_method=on_method,
        )
    results = []
    searches: list[FlowShopResult] = []
    for method in dict.fromkeys(selected_methods):
        if on_method is not None:
            on_method(method)
        started = perf_counter()
        if method in {"MOPT", "MOST"}:
            solve = solve_most if method == "MOST" else solve_flowshop
            solved = solve(
                jobs,
                n_machines=n_machines,
                time_limit_s=time_limit_s,
                max_states=max_states,
                objective=objective,
            )
            evaluation = dict(solved.evaluation)
            evaluation["flowshop_solution"] = solved
            searches.append(solved)
        elif method == "ROBUST_MC":
            evaluation = evaluate_robust_flowshop(
                jobs, n_machines=n_machines, objective=objective, config=mc_config, control=mc_control
            )
        else:
            if method == "ECO_WASTE":
                order = sequence_eco_flowshop(jobs, n_machines=n_machines, objective=objective)
            elif method == "COMPONENT_READY_EDD":
                order = sequence_component_ready_flowshop(
                    jobs, n_machines=n_machines, objective=objective
                )
            else:
                order = flowshop_order(jobs, method, n_machines)
            evaluation = evaluate_flowshop(order, n_machines=n_machines, objective=objective)
        results.append({**evaluation, "method": method, "elapsed_s": perf_counter() - started})
    results.sort(key=lambda r: (*flowshop_key(r), r["method"]))
    confirmed = [s.evaluation for s in searches if s.confirmed]
    reference = min(confirmed, key=flowshop_key) if confirmed else results[0]
    for result in results:
        equal = flowshop_key(result) == flowshop_key(reference)
        result["optimality_status"] = (
            "OPTIMAL_CONFIRMED"
            if confirmed and equal
            else "GAP_TO_OPTIMUM"
            if confirmed
            else "BEST_KNOWN"
            if equal
            else "CANDIDATE"
        )
        if result["unscheduled_count"]:
            result["optimality_status"] = "PARTIAL_PLAN"
        elif result["method"] == "ROBUST_MC":
            result["optimality_status"] = "RISK_ASSESSED"
        result["sto_gap_min"] = max(0.0, result["sto"] - reference["sto"])
        result["cost_gap"] = max(
            0.0, result["total_tardiness_cost"] - reference["total_tardiness_cost"]
        )
        result["waste_gap_kg"] = max(0.0, result["total_waste_kg"] - reference["total_waste_kg"])
    return results


def esm_method_warnings(jobs: list[Job], selected_methods: list[str]) -> list[str]:
    if not jobs:
        return ["Brak dopuszczonych zleceń. Nie wyznaczono harmonogramu ani odpadu."]
    if any(job.machine_times for job in jobs):
        warnings = [
            "Przeplyw: MO/MZO szereguja wedlug sumy czasow na wybranych maszynach. "
            "Opoznienie jest liczone po ostatniej operacji. Gotowosc komponentow i dodatkowe "
            "przezbrojenia obowiazuja wszystkie porownywane metody."
        ]
        if all(getattr(j, "sheet_area_pct", None) is not None for j in jobs):
            if len({j.material for j in jobs}) > 1:
                warnings.append("Różne materiały. Pominięto wspólny bilans arkuszy.")
            else:
                warnings.append(
                    "Odpad arkuszy obejmuje straty procesu i niewykorzystaną powierzchnię. "
                    "100% odpowiada jednemu arkuszowi. Odpad w kg rozlicza się osobno."
                )
        elif "ECO_WASTE" in selected_methods and not any(
            j.material or j.shape or j.changeover_waste_kg for j in jobs
        ):
            warnings.append(
                "ECO Waste: bez zmian materiału i kształtu odpad w kg nie zależy od kolejności."
            )
        if "COMPONENT_READY_EDD" in selected_methods and not any(
            j.components_ready_h or j.stock_status != "READY" for j in jobs
        ):
            warnings.append("Component Ready + EDD: wszystkie komponenty gotowe od 0 min.")
        if "ROBUST_MC" in selected_methods:
            warnings.append(
                "Robust Monte Carlo używa dwóch serii tej samej długości. "
                "Ziarno 42 służy do wyboru, a 43 do weryfikacji. "
                "Profile syntetyczne mają MTBF=80 h i MTTR=2 h. Ranking pokazuje wyniki nominalne."
            )
        return warnings
    warnings = []
    if "ECO_WASTE" in selected_methods and not any(
        job.material
        or job.shape
        or job.waste_kg > 0
        or job.setup_time > 0
        or job.changeover_waste_kg > 0
        for job in jobs
    ):
        warnings.append(
            "ECO Waste: brak danych materialowych i przezbrojen; metoda uzywa wartosci neutralnych."
        )
    if "COMPONENT_READY_EDD" in selected_methods and not any(
        job.components_ready_h > 0 or job.stock_status != "READY" for job in jobs
    ):
        warnings.append(
            "Component Ready + EDD: brak czasow gotowosci; wszystkie zlecenia sa gotowe od 0 min."
        )
    if "ROBUST_MC" in selected_methods:
        warnings.append(
            "Robust Monte Carlo: symulacja korzysta z syntetycznych profili niezawodnosci maszyn "
            "(MTBF=80 h, MTTR=2 h), z poprawna konwersja minut."
        )
    return warnings


def build_esm_gantt_rows(result: dict) -> list[dict[str, float | str]]:
    return [
        {
            "job_id": str(step["job_id"]),
            "machine": f"M{int(step.get('machine_id', 1))}",
            "start": float(step["start_time"]),
            "end": float(step["completion_time"]),
            "duration": float(step["processing_time"]),
            "deadline": float(step["deadline"]),
            "allowed_tardiness_min": float(step.get("allowed_tardiness_min", 0.0)),
            "tardiness_cost": float(step.get("tardiness_cost", 0.0)),
            "tardiness": float(step["tardiness_positive"]),
            "setup": float(step.get("setup_time", 0.0)),
            "final_operation": bool(step.get("final_operation", True)),
        }
        for step in result.get("steps", [])
        if step.get("scheduled", True)
    ]


def build_mopt_solution_tree(
    jobs: list[Job],
    *,
    max_nodes: int = 80,
    n_machines: int = 1,
    solution: FlowShopResult | None = None,
    objective: str | None = None,
    show_mt: bool = False,
) -> list[EsmTreeNode]:
    """Build the article's backward tree where its scheduling assumptions apply."""

    criterion = objective or (solution.evaluation.get("objective", "sto") if solution else "sto")
    validate_objective(criterion)
    if not jobs:
        raise ValueError("Brak zlecen do drzewa MOpt.")
    if len(jobs) > ESM_MAX_JOBS:
        raise ValueError(f"Drzewo MOpt obsluguje maksymalnie {ESM_MAX_JOBS} zlecen.")
    if solution is not None and tuple(jobs) != solution.source_jobs:
        jobs = prepare_esm_flow_jobs(
            jobs, n_machines=n_machines, time_mode=solution.evaluation.get("time_mode")
        )
    elif not any(job.machine_times for job in jobs):
        jobs = prepare_esm_flow_jobs(jobs, n_machines=n_machines)
    if (
        solution is None
        and criterion == "waste"
        and any(getattr(j, "sheet_area_pct", None) is not None for j in jobs)
    ):
        from AOA.core.sheet_epsilon import evaluate_sheet_methods

        result = evaluate_sheet_methods(jobs, ["MOPT"], n_machines=n_machines)[0]
        solution = result["flowshop_solution"]

    solved = solution or solve_flowshop(jobs, n_machines=n_machines, objective=criterion)
    if (
        solved.evaluation["machine_count"] != n_machines
        or solved.source_jobs != tuple(jobs)
        or solved.evaluation.get("objective", "sto") != criterion
    ):
        raise ValueError("Drzewo i wynik musza dotyczyc tych samych danych i liczby maszyn.")
    if (
        n_machines <= 2
        and (
            criterion in {"cost", "sto"}
            or n_machines == 1
            and solved.evaluation.get("waste_model") == "sheets"
        )
        and solved.confirmed
        # A verified stock gate removes blocked jobs before solving. The article
        # model still applies when every job in this subproblem is scheduled.
        and {j.job_id for j in jobs} == set(solved.evaluation["scheduled_order"])
        and all(
            j.stock_status == "READY"
            and not (j.components_ready_h or j.setup_time or j.changeover_waste_kg)
            and not any(getattr(j, "machine_setup_times", ()))
            and not getattr(j, "setup_transitions", ())
            for j in jobs
        )
    ):
        nodes = _article_mopt_tree(jobs, solved, n_machines=n_machines, max_nodes=max_nodes)
        if show_mt:
            order = iter(reversed(_mt_order(jobs, n_machines)))
            parent_id = nodes[0].node_id
            for job_id in order:
                child = next(
                    (
                        i
                        for i, n in enumerate(nodes)
                        if n.parent_id == parent_id and n.edge_label == job_id
                    ),
                    None,
                )
                if child is None:
                    break
                nodes[child] = replace(nodes[child], mt_reference=True)
                parent_id = nodes[child].node_id
        return nodes
    return _flowshop_tree(jobs, solved, max_nodes=max_nodes, show_mt=show_mt)


def build_most_solution_tree(
    solution: FlowShopResult,
    *,
    max_nodes: int = ESM_TREE_VIEW_LIMIT,
    show_mt: bool = True,
    best_path_only: bool = False,
    initial_path_only: bool = False,
    show_cut_blocks: bool = False,
) -> list[EsmTreeNode]:
    """Render the backward blocks and cuts recorded by the MOST search."""
    if solution.evaluation.get("method") != "MOST":
        raise ValueError("Drzewo MOST wymaga wyniku metody MOST.")
    jobs = solution.source_jobs
    by_id = {job.job_id: i for i, job in enumerate(jobs)}
    order = solution.evaluation["initial_order" if initial_path_only else "scheduled_order"]
    trace = solution.initial_trace if initial_path_only else solution.trace
    path_only = best_path_only or initial_path_only
    best = tuple(by_id[job_id] for job_id in reversed(order[1:]))
    preferred = {best[:i] for i in range(len(best) + 1)}
    if len(preferred) > max_nodes:
        raise ValueError("Limit bloków musi pomieścić najlepszą ścieżkę MOST.")
    stages = solution.evaluation["machine_count"]
    objective = solution.evaluation["objective"]
    mt = tuple(by_id[job.job_id] for job in reversed(flowshop_order(jobs, "MT", stages)))
    paths = []
    included = set()
    extra = max_nodes - len(preferred)
    for path in trace:
        if path not in preferred:
            if path_only or not extra or path[:-1] not in included:
                continue
            extra -= 1
        paths.append(path)
        included.add(path)
    ids = {path: f"B{i}" for i, path in enumerate(paths, 1)}
    metric = "Koszt" if objective == "cost" else "STO"
    symbol = "Sbr" if stages > 1 else "Kop" if objective == "cost" else "Sop"
    duration_symbol = "S1" if stages > 1 else "S"
    nodes = []
    cut_nodes = []
    for path in paths:
        state = trace[path]
        total, accumulated = state["remaining_time"], state["accumulated"]
        rows = state["candidates"]
        charges = {row.index: row.charge for row in rows}
        first = f"{duration_symbol}={total:g}, {symbol}={accumulated:g}"
        if path:
            parent = trace[path[:-1]]
            index = path[-1]
            old_score = parent["accumulated"]
            duration = jobs[index].machine_times[0]
            first = (
                f"{duration_symbol}={parent['remaining_time']:g}-{duration:g}={total:g}, "
                f"{symbol}={old_score:g}+{accumulated - old_score:g}={accumulated:g}"
            )
        displayed_rows = rows
        if best_path_only and len(path) < len(best):
            displayed_rows = [row for row in rows if row.index == best[len(path)]]
        comparisons = []
        decision_rows = []
        for row in sorted(displayed_rows, key=lambda row: jobs[row.index].job_id):
            job = jobs[row.index]
            charge = f"{row.charge:g}"
            penalty = job_penalty(job) if objective == "cost" else DelayPenalty()
            if objective == "cost":
                rate = penalty.rate_per_min
                if rate != 1:
                    charge = f"{row.tardiness:g}·{rate:g}={charge}"
            priority = f"q={row.priority:g}"
            if row.tardiness == 0 and len(rows) > 1:
                priority += " (bez opóźnienia)" if stages == 1 else " (a=0 w oszacowaniu)"
            comparisons.append(f"p({job.job_id})={charge}, r={row.reserve:g}, {priority}")
            if stages == 1:
                delta = f"{total:g}−{job.deadline:g}"
                if penalty.grace_min:
                    delta += f"−{penalty.grace_min:g}"
                if row.tardiness == 0:
                    delta = f"max({delta}, 0)"
                if penalty.rate_per_min != 1:
                    delta = f"({delta})·{penalty.rate_per_min:g}"
                charge = f"{delta}={row.charge:g}"
            estimate = f"C≥{row.completion_bound:g}, " if stages > 1 else ""
            decision_rows.append(
                (job.job_id, f"{estimate}p({job.job_id})={charge}, r={row.reserve:g}, {priority}")
            )
        notes = []
        cuts = {} if path_only else state["cuts"]
        expanded = state["choice_cuts"] if show_cut_blocks else set()
        inline = {i: cut for i, cut in cuts.items() if i not in expanded}
        if inline:
            groups = []
            for i, (bound, limit) in inline.items():
                immediate = accumulated + charges[i]
                expression = (
                    f"{accumulated:g}+{charges[i]:g}="
                    if stages == 1 and bound == immediate
                    else "LB="
                )
                relation = "=" if round(bound, 9) == round(limit, 9) else ">"
                if show_cut_blocks:
                    notes.append(f"{jobs[i].job_id} ×  {expression}{bound:g} {relation} {limit:g}")
                else:
                    groups.append(f"{jobs[i].job_id}: {expression}{bound:g}{relation}{limit:g}")
            notes.extend(
                "Odcięcia: " + ", ".join(groups[i : i + 3]) for i in range(0, len(groups), 3)
            )
        leaf = len(rows) == 1
        score = accumulated
        if leaf:
            sequence = [jobs[i] for i in (rows[0].index, *reversed(path))]
            plan = evaluate_flowshop(sequence, n_machines=stages, objective=objective)
            score = objective_value(plan)
            schedule = ", ".join(job.job_id for job in sequence)
            unit = "j.p." if objective == "cost" else "min"
            if stages > 1:
                # The optimistic candidate charges need not add up to the
                # actual schedule once waiting between machines is known.
                final = [step for step in plan["steps"] if step["final_operation"]]
                times = ", ".join(f"{step['completion_time']:g}" for step in final)
                field = "tardiness_cost" if objective == "cost" else "tardiness_positive"
                terms = "+".join(f"{step[field]:g}" for step in final)
                notes.extend(
                    [
                        f"LB={accumulated:g}+{rows[0].charge:g}={state['bound']:g}",
                        f"C na M{stages} = ({times}) min",
                        f"{metric}={terms}={score:g} {unit}",
                    ]
                )
            notes.insert(0, f"({schedule}), {metric}={score:g} {unit}")
        if not path_only and not path and len(paths) < solution.visited:
            notes.append(f"Widok obejmuje {len(paths)} z {solution.visited} odwiedzonych bloków.")
        node_id = ids[path]
        edge = jobs[path[-1]].job_id if path else ""
        lines = (first, ", ".join(comparisons), *notes)
        nodes.append(
            EsmTreeNode(
                node_id=node_id,
                parent_id=ids[path[:-1]] if path else "",
                edge_label=edge,
                label=f"{node_id} | {edge or 'MOST'}",
                details="\n".join(lines),
                depth=len(path),
                chosen=path in preferred,
                leaf=leaf,
                status="best" if path in preferred else "pokonany",
                score=score,
                article_lines=lines,
                cut_orders=tuple(jobs[i].job_id for i in inline),
                decision_rows=tuple(decision_rows),
                lower_bound=state["bound"],
                mt_reference=show_mt and bool(path) and path == mt[: len(path)],
            )
        )
        for i, (bound, limit) in cuts.items():
            if i not in expanded:
                continue
            duration = jobs[i].machine_times[0]
            partial = accumulated + charges[i]
            remaining = sorted(charges.keys() - {i}, key=lambda j: jobs[j].job_id)
            remaining_time = sum(jobs[j].machine_times[0] for j in remaining)
            lines = [f"{duration_symbol}′={total:g}−{duration:g}={remaining_time:g}", ""]
            bound_expression = f"LB={bound:g}"
            lines[0] += f", {symbol}={accumulated:g}+{charges[i]:g}={partial:g}"
            if round(partial, 9) > limit:
                # The alternative was open on entry. No extra operation was
                # needed to reject it after a better plan had been found.
                lines[1] = f"Przy wejściu: {partial:g} ≤ {state['entry_limit']:g}"
                bound_expression = f"Po poprawie: {partial:g}"
                bound = partial
            elif stages > 1:
                lines[1] = f"Po uwzględnieniu kolejności na M1–M{stages}"
            else:
                charges_after_cut = []
                formulas = []
                for j in remaining:
                    job = jobs[j]
                    penalty = job_penalty(job) if objective == "cost" else DelayPenalty()
                    charge = penalty.charge(remaining_time, job.deadline)
                    charges_after_cut.append(charge)
                    difference = f"{remaining_time:g}−{job.deadline:g}"
                    if penalty.grace_min:
                        difference += f"−{penalty.grace_min:g}"
                    if remaining_time < job.deadline + penalty.grace_min:
                        difference = f"max({difference}; 0)"
                    if penalty.rate_per_min != 1:
                        difference = f"{penalty.rate_per_min:g}·({difference})"
                    formulas.append(f"p({job.job_id})={difference}={charge:g}")
                lines[1] = ", ".join(formulas)
                if bound != partial:
                    bound_expression = f"LB={partial:g}+{min(charges_after_cut):g}={bound:g}"
            tied = round(bound, 9) == round(limit, 9)
            relation = "=" if tied else ">"
            reason = (
                "remis celu i brak poprawy kryteriów dodatkowych"
                if tied
                else "ponad najlepszy wynik"
            )
            lines.append(f"{bound_expression}{relation}{limit:g} · {reason}")
            cut_nodes.append(
                EsmTreeNode(
                    node_id=f"O{len(cut_nodes) + 1}",
                    parent_id=node_id,
                    edge_label=jobs[i].job_id,
                    label=f"Odcięcie | {jobs[i].job_id}",
                    details="\n".join(lines),
                    depth=len(path) + 1,
                    chosen=False,
                    leaf=True,
                    article_lines=tuple(lines),
                    cut_reason=reason,
                    lower_bound=bound,
                )
            )
    return nodes + cut_nodes


def esm_tree_counts(result: dict) -> dict[str, int | str]:
    """Count blocks B and branch labels Z in the same scope as the rendered tree."""
    solution = result.get("flowshop_solution")
    if solution is None or result["method"] not in {"MOST", "MOPT"}:
        return {}
    if result["method"] == "MOST":
        nodes = build_most_solution_tree(solution)
    else:
        nodes = build_mopt_solution_tree(
            list(solution.source_jobs),
            n_machines=result["machine_count"],
            solution=solution,
            max_nodes=ESM_TREE_VIEW_LIMIT,
            show_mt=True,
        )
    visible = [node for node in nodes if node.status != "odrzucony" or node.mt_reference]
    cuts = sum(len(node.cut_orders) + bool(node.cut_reason) for node in nodes)
    visible_cut_blocks = sum(bool(node.cut_reason) for node in visible)
    counts = {
        "liscie": len(visible),
        "bloki_najlepszej_sciezki": sum(node.chosen for node in visible),
        "etykiety_galezi": len(visible) - 1 + cuts - visible_cut_blocks,
        "pelne_plany": sum(node.leaf and not node.cut_reason for node in visible),
        "odciete_galezie": cuts,
        "zakres_drzewa": f"Widok drzewa (do {ESM_TREE_VIEW_LIMIT} bloków)",
    }
    if nodes[0].article_lines and result["objective"] in {"cost", "sto"}:
        target = round(objective_value(result), 9)
        first = next(
            (node.node_id for node in visible if node.leaf and round(node.score, 9) == target),
            "",
        )
        counts["pierwszy_blok_z_wynikiem"] = first
    return counts


def _mt_order(jobs: list[Job], n_machines: int) -> list[str]:
    admitted = [job for job in jobs if job.stock_status != "UNSCHEDULABLE"]
    return [job.job_id for job in flowshop_order(admitted, "MT", n_machines)]


def _article_mopt_tree(
    jobs: list[Job], solved: FlowShopResult, *, n_machines: int, max_nodes: int
) -> list[EsmTreeNode]:
    """Branch from the end using ART3 or the two-machine lack-of-slack bound."""
    cost = solved.evaluation["objective"] == "cost"
    sheets = solved.evaluation.get("waste_model") == "sheets"
    two_stages = n_machines == 2
    total_symbol = "SKop" if cost else "Sop"
    bound_symbol = "Sbr" if two_stages else "Kop" if cost else "Sop"
    metric = "Koszt [j.p.]" if cost else "STO [min]"
    penalties = {j.job_id: job_penalty(j) for j in jobs}
    by_id = {j.job_id: j for j in jobs}
    optimum = objective_value(solved.evaluation)
    no_waiting = two_stages and min(j.machine_times[0] for j in jobs) >= max(
        j.machine_times[1] for j in jobs
    )

    def candidate(job_id: str, completion: float) -> tuple[float, str]:
        job = by_id[job_id]
        second = job.machine_times[1] if two_stages else 0
        deadline = job.deadline + (penalties[job_id].grace_min if cost else 0)
        rate = penalties[job_id].rate_per_min if cost else 1
        slack = completion + second - deadline
        amount = slack * rate
        index = job_id[1:] if job_id.startswith(("Z", "z")) and job_id[1:].isdigit() else job_id
        expression = f"{completion:g}" + (f"+{second:g}" if two_stages else "") + f"−{deadline:g}"
        if rate != 1:
            expression = f"({expression})·{rate:g}"
        if two_stages or sheets:
            return amount, f"p({index})={expression}={amount:g}"
        if slack < 0:
            expression = f"max{{{expression}, 0}}"
        return max(0.0, amount), f"p({index})={expression}"

    def candidates(remaining: tuple[str, ...], completion: float) -> list[tuple[float, str]]:
        return sorted((candidate(j, completion)[0], j) for j in remaining)

    def terminal(rows: list[tuple[float, str]]) -> bool:
        # With no contention on M2, nonpositive reserves make all orders
        # of the remaining prefix equivalent for the objective.
        return len(rows) == 1 or (
            not sheets and (not two_stages or no_waiting) and rows[-1][0] <= 0
        )

    def duration(remaining: tuple[str, ...]) -> float:
        return sum(by_id[j].machine_times[0] for j in remaining)

    # Reserve room for the schedule shown in the ranking and Gantt, including
    # when there are many tied branches and the view reaches its block limit.
    preferred: set[tuple[str, ...]] = {()}
    path: tuple[str, ...] = ()
    remaining = tuple(by_id)
    for job_id in reversed(solved.evaluation["scheduled_order"]):
        if terminal(candidates(remaining, duration(remaining))):
            break
        path += (job_id,)
        preferred.add(path)
        remaining = tuple(j for j in remaining if j != job_id)
    if max_nodes < len(preferred):
        raise ValueError("Limit wezlow musi pomiescic pelna najlepsza sciezke.")

    nodes: list[EsmTreeNode] = []
    indices: dict[tuple[str, ...], int] = {}
    incumbent = float("inf")
    truncated = False
    epsilon_pass = False
    limit = solved.evaluation.get("sto_limit_min", float("inf"))

    def visit(
        path: tuple[str, ...],
        remaining: tuple[str, ...],
        kop: float,
        parent_id: str,
        calculation: str,
        article_calculation: str,
    ) -> None:
        nonlocal incumbent, truncated
        previous = path in indices
        index = indices.get(path, len(nodes))
        chosen = nodes[index].chosen if previous else path in preferred
        preferred.discard(path)
        node_id = f"B{index + 1}"
        edge = path[-1] if path else ""
        completion = duration(remaining)
        rows = candidates(remaining, completion)
        leaf = terminal(rows)
        details = [
            calculation,
            "p: "
            + ", ".join(
                f"{j}={max(0, charge):g}" for charge, j in sorted(rows, key=lambda r: r[1])
            ),
        ]
        article_lines = [
            article_calculation,
            ", ".join(candidate(j, completion)[1] for j in sorted(remaining)),
        ]
        if leaf:
            last_charge = max(0, rows[0][0])
            score = kop + last_charge
            prefix = sorted(remaining)
            prefix_label = f"[{', '.join(prefix)}]" if len(prefix) > 1 else prefix[0]
            order = " -> ".join((prefix_label, *reversed(path)))
            article_order = ", ".join((prefix_label, *reversed(path)))
            if two_stages:
                evaluation = evaluate_flowshop(
                    [by_id[j] for j in (*prefix, *reversed(path))],
                    n_machines=2,
                    objective="cost" if cost else "sto",
                )
                score = objective_value(evaluation)
                key = "tardiness_cost" if cost else "tardiness_positive"
                terms = [step[key] for step in evaluation["steps"] if step["final_operation"]]
                article_lines[-1] += f", Sbrk={kop:g}+{last_charge:g}={kop + last_charge:g}"
                expression = "+".join(f"{term:g}" for term in terms)
            else:
                expression = f"{kop:g}+{last_charge:g}"
            best = not sheets and round(score, 9) == round(optimum, 9)
            result_label = "SKopm" if best else "SKop"
            details.append(f"{order} | {result_label}={expression}={score:g}")
            result_symbol = total_symbol + ("m" if best and not two_stages else "")
            article_lines.append(f"({article_order}), {result_symbol}={expression}={score:g}")
            if two_stages:
                details.extend(article_lines[-2:])
            if sheets:
                usage: dict = {"scheduled_order": (*prefix, *reversed(path)), "steps": []}
                attach_sheet_usage(usage, jobs)
                sheet_details = (
                    f"Arkusze={usage['sheets_used']}, odpad={usage['sheet_waste_pct']:g}%"
                )
                if score > limit + 1e-9:
                    sheet_details += " (poza limitem STO)"
                article_lines.append(sheet_details)
                details.extend(article_lines[-2:])
            incumbent = min(incumbent, score)
        if not previous:
            indices[path] = index
            nodes.append(
                EsmTreeNode(
                    node_id=node_id,
                    parent_id=parent_id,
                    edge_label=edge,
                    label=f"{node_id} | {edge or 'Start'}",
                    details="",
                    depth=len(path),
                    chosen=chosen,
                    leaf=leaf,
                    status="best" if chosen else "pokonany",
                    score=usage["sheet_waste_pct"] if leaf and sheets else score if leaf else kop,
                )
            )
        cuts = []
        cut_orders = []
        if not leaf:
            # The first descent picks the smallest penalty at each step.
            # Subsequent branches use the best complete cost found so far.
            for charge, job_id in rows:
                charge = max(0, charge)
                next_kop = kop + charge
                child = (*path, job_id)
                threshold = limit if epsilon_pass else incumbent
                if (
                    round(next_kop, 9) > round(threshold, 9)
                    and child not in indices
                    and (sheets or child not in preferred)
                ):
                    cuts.append(f"{job_id} ({next_kop:g} > {threshold:g})")
                    cut_orders.append(job_id)
                    continue
                if (
                    child not in preferred
                    and child not in indices
                    and len(nodes) + len(preferred) >= max_nodes
                ):
                    truncated = True
                    continue
                rest = tuple(j for j in remaining if j != job_id)
                delta = f"{completion:g}−{by_id[job_id].machine_times[0]:g}={duration(rest):g}"
                visit(
                    child,
                    rest,
                    next_kop,
                    node_id,
                    f"S'={completion:g}-{by_id[job_id].machine_times[0]:g}={duration(rest):g}"
                    f" | Kop={kop:g}+{charge:g}={next_kop:g}",
                    f"{'S₁' if cost and two_stages else 'Sₒ'}′={delta}, "
                    f"{bound_symbol}={kop:g}+{charge:g}={next_kop:g}",
                )
        if cuts:
            details.append("Odcięto: " + ", ".join(cuts))
        nodes[index] = replace(
            nodes[index],
            details="\n".join(details),
            article_lines=tuple(article_lines),
            cut_orders=tuple(sorted(cut_orders)),
        )

    total = duration(tuple(by_id))
    root = f"{'S₁' if cost and two_stages else 'Sₒ'}={total:g}"
    visit((), tuple(by_id), 0.0, "", f"S0={total:g} | Kop=0", root)
    summary = f"{metric}={optimum:g}"
    if cost:
        summary += f" | STO={solved.evaluation['sto']:g} min"
    if sheets:
        minimum = solved.evaluation["minimum_sto_min"]
        epsilon = solved.evaluation["epsilon_min"]
        root += f", STOmin={minimum:g}, ε={epsilon:g}, limit STO={limit:g}"
        if epsilon > 0:
            # Keep blocks from the first search and number the newly admitted
            # branches after them, as in stage III of MPER 2014.
            epsilon_pass = True
            visit((), tuple(by_id), 0.0, "", f"S0={total:g} | Sop=0", root)
        else:
            nodes[0] = replace(nodes[0], article_lines=(root, *nodes[0].article_lines[1:]))
        summary = f"Odpad [% arkusza]={optimum:g} | STOmin={minimum:g}; ε={epsilon:g} min; limit={limit:g}"
    if truncated:
        summary += f" | Widok ograniczony do {max_nodes} bloków."
    nodes[0] = replace(nodes[0], details=f"{nodes[0].details}\n{summary}")
    return nodes


def _flowshop_tree(
    jobs: list[Job], solved: FlowShopResult, *, max_nodes: int, show_mt: bool = False
) -> list[EsmTreeNode]:
    metric = {"sto": "STO [min]", "cost": "Koszt [j.p.]", "waste": "Odpad [kg]"}[
        solved.evaluation.get("objective", "sto")
    ]
    sheets = solved.evaluation.get("waste_model") == "sheets"
    if sheets:
        metric = "Odpad [% arkusza]"
    scheduled_count = len(solved.evaluation["scheduled_order"])
    if max_nodes < scheduled_count + 1:
        raise ValueError("Limit wezlow musi pomiescic pelna najlepsza sciezke.")
    trace = dict(solved.trace)
    selected = {path for path, state in trace.items() if state["status"] == "best"}
    mt_paths: set[tuple[int, ...]] = set()
    if show_mt:
        stages = solved.evaluation["machine_count"]
        objective = solved.evaluation.get("objective", "sto")
        by_id = {job.job_id: i for i, job in enumerate(jobs)}
        mt = tuple(by_id[job_id] for job_id in _mt_order(jobs, stages))
        mt_paths = {mt[:size] for size in range(1, len(mt) + 1)}
        if len(selected | mt_paths) <= max_nodes:
            for path in mt_paths - trace.keys():
                prefix = [jobs[i] for i in path]
                result = evaluate_flowshop(prefix, n_machines=stages, objective=objective)
                if sheets:
                    attach_sheet_usage(result, prefix)
                trace[path] = {
                    "status": "mt",
                    "available": tuple(
                        step["completion_time"] for step in result["steps"][-stages:]
                    ),
                    "sto": result["sto"],
                    "objective_value": result["sheet_waste_pct"] - (
                        result["steps"][-1]["sheet_reserve_pct"] if len(path) < scheduled_count else 0
                    )
                    if sheets
                    else objective_value(result),
                    "bound": None,
                    "sheets": result.get("sheets_used", 0),
                    "reserve": result["steps"][-1].get("sheet_reserve_pct", 0),
                }
            selected.update(mt_paths)
    # Select real alternative branches with their ancestors. Sampling is only
    # presentation; no omitted branch is reclassified as mathematically pruned.
    priorities = {"improved": 0, "visited": 1, "pruned": 2, "dominated": 3}

    def include(path: tuple[int, ...]) -> None:
        ancestors = {path[:d] for d in range(len(path) + 1)}
        if len(selected | ancestors) <= max_nodes and ancestors <= trace.keys():
            selected.update(ancestors)

    # Reserve actual cutoffs before a long yellow branch fills the display.
    for status in ("improved", "pruned", "dominated", "visited"):
        group = [p for p in trace if trace[p]["status"] == status and p not in selected]
        group.sort(
            key=lambda p: (sum(p[:d] not in selected for d in range(len(p) + 1)), -len(p), p)
        )
        for path in group[:2]:
            include(path)
    candidates = sorted(trace, key=lambda p: (priorities.get(trace[p]["status"], 4), -len(p), p))
    for path in candidates:
        include(path)
    ordered = sorted(selected)
    ids = {path: f"B{i + 1}" for i, path in enumerate(ordered)}
    nodes = []
    for path in ordered:
        state = trace[path]
        chosen = state["status"] == "best"
        status = (
            "best"
            if chosen
            else "odrzucony"
            if state["status"] in {"pruned", "dominated"}
            else "pokonany"
        )
        availability = ", ".join(f"M{i + 1}={t:g}" for i, t in enumerate(state["available"]))
        if not path:
            details = (
                f"Liczba maszyn: {solved.evaluation['machine_count']} | {solved.evaluation['search_status']}\n"
                f"{metric}={objective_value(solved.evaluation):g}; LB={solved.lower_bound:g}\n"
                f"STO={solved.evaluation['sto']:g} min\n"
                f"Stany={solved.visited}; odciete={solved.pruned}\n"
                f"Widok {len(ordered)} wezlow; zapis sladu {len(solved.trace)}"
            )
            if sheets:
                details += (
                    f"\nSTOmin={solved.evaluation['minimum_sto_min']:g}; ε={solved.evaluation['epsilon_min']:g} min"
                    f"\nSTO ≤ {solved.evaluation['sto_limit_min']:g}; arkusze={solved.evaluation['sheets_used']}"
                )
        else:
            reason = {
                "pruned": "odciecie: dolna granica",
                "dominated": "odciecie: dominacja",
                "visited": "sprawdzono",
                "improved": "poprawiono wynik",
                "best": "najlepsza sciezka",
                "mt": "plan porównawczy MT",
            }[state["status"]]
            if sheets and state["status"] == "pruned":
                reason = "odciecie: " + state.get("cut_reason", "dolna granica odpadu")
            if state.get("origin") == "incumbent":
                reason += " (rozwiazanie poczatkowe)"
            bound = state["bound"]
            bound_text = f"; LB={bound:g}" if bound is not None else ""
            details = f"{metric} prefiksu={state.get('objective_value', state['sto']):g}{bound_text}\n{availability}\n{reason}"
            if sheets:
                details += f"\nSTO={state['sto']:g}; arkusze={state.get('sheets', 0)}; rezerwa={state.get('reserve', 0):g}%"
            if len(path) == scheduled_count:
                details += "\nkolejnosc: " + " -> ".join(jobs[i].job_id for i in path)
        nodes.append(
            EsmTreeNode(
                node_id=ids[path],
                parent_id=ids[path[:-1]] if path else "",
                edge_label=jobs[path[-1]].job_id if path else "",
                label=f"{ids[path]} | {jobs[path[-1]].job_id}" if path else "B1 | Przeplyw MOpt",
                details=details,
                depth=len(path),
                chosen=chosen,
                leaf=len(path) == scheduled_count or status == "odrzucony",
                status=status,
                score=state.get("objective_value", state["sto"]),
                cut_reason=reason if path and status == "odrzucony" else "",
                lower_bound=state["bound"],
                mt_reference=path in mt_paths,
            )
        )
    return nodes


def _positive_number(value: object, row_number: int, column: str) -> float:
    try:
        number = float(str(value).strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"Wiersz {row_number}: {column} nie jest liczba.") from None
    if not isfinite(number) or number <= 0:
        raise ValueError(f"Wiersz {row_number}: {column} musi byc dodatnie.")
    return number


def _optional_nonnegative_number(
    row: pd.Series, column: str, row_number: int, *, default: float = 0.0
) -> float:
    value = row.get(column, "")
    if column in COST_COLUMNS and pd.isna(value):
        raise ValueError(f"Wiersz {row_number}: {column} musi być skończone i nieujemne.")
    if pd.isna(value) or not str(value).strip():
        return default
    try:
        number = float(str(value).strip().replace(",", "."))
    except ValueError:
        raise ValueError(f"Wiersz {row_number}: {column} nie jest liczba.") from None
    if not isfinite(number) or number < 0:
        raise ValueError(f"Wiersz {row_number}: {column} nie moze byc ujemne.")
    return number


def _eligible_machines(row: pd.Series, row_number: int) -> tuple[int, ...]:
    value = row.get("dozwolone_maszyny", "")
    if pd.isna(value) or not str(value).strip():
        return ()
    parts = str(value).replace(",", "|").split("|")
    machines: list[int] = []
    for part in parts:
        try:
            machine = int(part.strip())
        except ValueError:
            raise ValueError(
                f"Wiersz {row_number}: dozwolone_maszyny musi zawierac numery 1-{ESM_MAX_MACHINES}."
            ) from None
        if not 1 <= machine <= ESM_MAX_MACHINES:
            raise ValueError(
                f"Wiersz {row_number}: numer maszyny musi byc w zakresie 1-{ESM_MAX_MACHINES}."
            )
        machines.append(machine)
    return tuple(dict.fromkeys(machines))
