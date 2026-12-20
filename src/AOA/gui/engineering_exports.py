"""Presentation and CSV export of already computed engineering results."""

from __future__ import annotations

import csv
import json
import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from AOA.core.esm_costs import OBJECTIVES
from AOA.core.esm_project import ESM_TIME_MODES, esm_tree_counts
from AOA.core.flowshop import FlowShopResult
from AOA.core.sheet_waste import waste_description

METHOD_LABELS = {
    "MT": "MT / EDD",
    "MO": "MO / SPT",
    "MZO": "MZO / LPT",
    "MOPT": "MOpt",
    "MOST": "MOST",
    "ECO_WASTE": "ECO Waste",
    "COMPONENT_READY_EDD": "Component Ready + EDD",
    "ROBUST_MC": "Robust Monte Carlo",
}

PROOF_LABELS = {
    "NO_ADMITTED_JOBS": "brak dopuszczonych zleceń",
    "OUTSIDE_STO_LIMIT": "poza dopuszczalnym limitem STO + ε",
    "OPTIMAL_CONFIRMED": "optimum potwierdzone",
    "GAP_TO_OPTIMUM": "wynik gorszy od potwierdzonego optimum",
    "BEST_KNOWN": "najlepszy znany wynik; optimum niepotwierdzone",
    "CANDIDATE": "wynik heurystyczny; optimum niepotwierdzone",
    "PARTIAL_PLAN": "plan niepełny; brak potwierdzenia optimum pełnego planu",
    "RISK_ASSESSED": "ocena ryzyka; brak dowodu optimum probabilistycznego",
}


@dataclass(frozen=True)
class EngineeringContext:
    source_path: str
    machine_count: int
    time_mode: str
    source_sha256: str
    objective: str = "sto"
    cost_parameters_json: str = "{}"
    epsilon_min: float = 10.0
    source_files_json: str = "{}"


def _context_row(context: EngineeringContext) -> dict:
    return {
        "plik_zrodlowy": context.source_path,
        "sha256_csv": context.source_sha256,
        "liczba_maszyn": context.machine_count,
        "interpretacja_czasu": context.time_mode,
        "kryterium": context.objective,
        "parametry_kosztow_json": context.cost_parameters_json,
        "epsilon_min": context.epsilon_min if context.objective == "waste" else "",
        "sha256_zamowien_bom_magazynu_json": context.source_files_json,
    }


def _risk(result: dict) -> tuple[dict, str]:
    if "risk_validation_summary" in result:
        return result["risk_validation_summary"], "niezależna weryfikacja"
    return result.get("risk_summary", {}), "wybór kolejności"


def comparison_rows(results: list[dict], context: EngineeringContext) -> list[dict]:
    rows = []
    for rank, result in enumerate(results, 1):
        solution = result.get("flowshop_solution")
        if not isinstance(solution, FlowShopResult):
            solution = None
        counts = esm_tree_counts(result) if solution else {}
        risk, series = _risk(result)
        available = risk.get("available", False)
        rows.append(
            {
                **_context_row(context),
                "miejsce": rank,
                "metoda": METHOD_LABELS[result["method"]],
                "kolejnosc": " -> ".join(result.get("scheduled_order", result["order"])),
                "kolejnosc_poczatkowa_heurystyki": " -> ".join(result.get("heuristic_seed", [])),
                "sto_min": result["sto"],
                "koszt_opoznien_jp": result.get("total_tardiness_cost", ""),
                "koniec_min": result["completion_total"],
                "odpad_kg": result.get("total_waste_kg", 0),
                "odpad_arkuszy_pct": result.get("sheet_waste_pct", "") if result["order"] else "",
                "strata_procesu_arkuszy_pct": result.get("sheet_process_loss_pct", ""),
                "niewykorzystana_powierzchnia_pct": result.get("sheet_unused_pct", ""),
                "liczba_arkuszy": result.get("sheets_used", ""),
                "minimum_sto_min": result.get("minimum_sto_min", ""),
                "limit_sto_min": result.get("sto_limit_min", ""),
                "w_limicie_sto": result.get("within_sto_limit", ""),
                "czas_obliczen_s": result.get("elapsed_s", ""),
                "czas_do_pierwszego_planu_s": result.get("first_plan_s", ""),
                "czas_do_najlepszego_wyniku_s": result.get("best_found_s", ""),
                "stany_do_najlepszego_wyniku": result.get("best_found_states", ""),
                "liscie": counts.get("liscie", ""),
                "bloki_najlepszej_sciezki": counts.get("bloki_najlepszej_sciezki", ""),
                "bloki_pierwszej_sciezki_most": len(solution.initial_trace)
                if result["method"] == "MOST" and solution
                else "",
                "wartosc_celu_pierwszej_sciezki_most": result["initial_objective"]
                if result["method"] == "MOST" and solution
                else "",
                "kolejnosc_pierwszej_sciezki_most": " -> ".join(result.get("initial_order", ())),
                "pierwszy_blok_z_wynikiem": counts.get("pierwszy_blok_z_wynikiem", ""),
                "etykiety_galezi": counts.get("etykiety_galezi", ""),
                "pelne_plany": counts.get("pelne_plany", ""),
                "odciete_galezie": counts.get("odciete_galezie", ""),
                "zakres_drzewa": counts.get("zakres_drzewa", ""),
                "pelne_plany_przeszukania": solution.leaves if solution else "",
                "odciecia_przeszukania": solution.pruned if solution else "",
                "status_optimum": result.get("optimality_status", ""),
                "opis_statusu": PROOF_LABELS.get(result.get("optimality_status", ""), "brak oceny"),
                "status_dopuszczonej_czesci": result.get("admitted_optimality_status", ""),
                "powod_zatrzymania_mopt": result.get("search_stop_reason", ""),
                "niezaplanowane_zlecenia": result.get("unscheduled_count", 0),
                "zablokowane_zlecenia": " -> ".join(result.get("blocked_jobs", [])),
                "p90_konca_min": risk.get("p90_makespan_min", "") if available else "",
                "p90_sto_min": risk.get("p90_lateness_min", "") if available else "",
                "sredni_koszt_jp": risk.get("mean_tardiness_cost", "") if available else "",
                "p90_kosztu_jp": risk.get("p90_tardiness_cost", "") if available else "",
                "srednie_sto_mc_min": risk.get("mean_lateness_min", "") if available else "",
                "kryterium_ryzyka_wyboru": result.get("risk_summary", {}).get("selection_metric", ""),
                "ocena_ryzyka_wyboru": result.get("risk_summary", {}).get("selection_score", ""),
                "partie_z_ryzykiem": risk.get("delivery_lots", 0) if available else "",
                "udzial_prob_z_opozniona_dostawa": risk.get("delivery_delay_probability", "")
                if available
                else "",
                "seria_mc": series if available else "",
                "liczba_symulacji": risk.get("iterations", "") if available else "",
                "ziarno_mc": risk.get("seed", "") if available else "",
            }
        )
    return rows


def operation_rows(results: list[dict], context: EngineeringContext) -> list[dict]:
    rows = []
    for result in results:
        recorded = {s["job_id"] for s in result["steps"]}
        steps = [
            *result["steps"],
            *(
                {
                    "job_id": r["job_id"],
                    "scheduled": False,
                    "unscheduled_reason": r["missing_components"] or "Brak kompletu komponentów.",
                }
                for r in result.get("component_queue", [])
                if r["status"] == "UNSCHEDULABLE" and r["job_id"] not in recorded
            ),
        ]
        for step in steps:
            scheduled = step.get("scheduled", True)
            rows.append(
                {
                    **_context_row(context),
                    "metoda": METHOD_LABELS[result["method"]],
                    "status_optimum": result.get("optimality_status", ""),
                    "zlecenie": step["job_id"],
                    "stawka_jp_na_min": step.get("tardiness_cost_per_min", ""),
                    "tolerancja_min": step.get("allowed_tardiness_min", ""),
                    "koszt_opoznienia_jp": step.get("tardiness_cost", "") if scheduled else "",
                    "zaplanowane": "tak" if scheduled else "nie",
                    "powod_braku": step.get("unscheduled_reason", ""),
                    "maszyna": step.get("machine_id", "") if scheduled else "",
                    "start_min": step.get("start_time", "") if scheduled else "",
                    "koniec_min": step.get("completion_time", "") if scheduled else "",
                    "obrobka_min": step.get("processing_time", "") if scheduled else "",
                    "start_przezbrojenia_min": step.get("setup_start", "") if scheduled else "",
                    "przezbrojenie_min": step.get("setup_time", "") if scheduled else "",
                    "termin_min": step.get("deadline", ""),
                    "komponenty_od_min": step.get("components_ready_min", ""),
                    "opoznienie_po_ostatniej_maszynie_min": step.get("tardiness_positive", "")
                    if scheduled
                    else "",
                    "odpad_kg": step.get("waste_kg", "") if scheduled else "",
                    "numer_arkusza": step.get("sheet_number", ""),
                    "powierzchnia_arkusza_pct": step.get("sheet_area_pct", ""),
                    "strata_procesu_arkusza_pct": step.get("sheet_loss_pct", ""),
                    "rezerwa_arkusza_pct": step.get("sheet_reserve_pct", ""),
                    "odpad_arkusza_pct": step.get("sheet_discarded_pct", ""),
                }
            )
    return rows


def most_plan_description(result: dict) -> str:
    unit = "j.p." if result["objective"] == "cost" else "min"
    first = " → ".join(result["initial_order"])
    rule = (
        "Najpierw sprawdzamy zlecenia bez opóźnienia w oszacowaniu dla ostatniej maszyny"
        if result.get("machine_count", 1) > 1
        else "Najpierw sprawdzamy zlecenia bez opóźnienia"
    )
    return (
        f"Pierwszy plan MOST: {first} ({result['initial_objective']:g} {unit}). "
        f"Drzewo budujemy od końca. {rule}, "
        "a w każdej grupie wybieramy najmniejsze q = p + r."
    )


def format_result_description(result: dict, context: EngineeringContext) -> str:
    status = PROOF_LABELS.get(result.get("optimality_status", ""), "brak oceny optimum")
    lines = [
        f"Metoda: {METHOD_LABELS[result['method']]}; {status}.",
        f"Dane: {context.source_path}",
        f"SHA-256 CSV: {context.source_sha256}",
        f"Maszyny: {context.machine_count}; {ESM_TIME_MODES[context.time_mode]}.",
        f"Kryterium: {OBJECTIVES[context.objective]}; koszt opóźnień: {result.get('total_tardiness_cost', 0):g} j.p.",
        "Stawki i tolerancje: "
        + "; ".join(
            f"{job_id}: {p['rate_per_min']:g} j.p./min, {p['grace_min']:g} min"
            for job_id, p in json.loads(context.cost_parameters_json).items()
        ),
        f"Kolejność: {' -> '.join(result.get('scheduled_order', result['order']))}.",
        f"STO: {result['sto']:g} min; koniec produkcji: {result['completion_total']:g} min; "
        f"{waste_description(result)}.",
    ]
    if result["method"] == "MOST" and "initial_order" in result:
        lines.append(most_plan_description(result))
    if result.get("waste_model") == "sheets" and result.get("minimum_sto_min") is not None:
        lines.append(
            f"STOmin={result['minimum_sto_min']:g} min; ε={result['epsilon_min']:g} min; "
            f"limit STO={result['sto_limit_min']:g} min; "
            + ("wynik w limicie." if result["within_sto_limit"] else "WYNIK POZA LIMITEM.")
        )
    if "elapsed_s" in result:
        lines.append(f"Czas obliczeń: {result['elapsed_s']:.3f} s.")
    if result.get("search_stop_reason"):
        lines.append(
            f"{METHOD_LABELS[result['method']]} — zatrzymanie: {result['search_stop_reason']}."
        )
    if result.get("unscheduled_count"):
        lines.append(
            f"Niezaplanowane zlecenia: {result['unscheduled_count']} "
            f"({', '.join(result.get('blocked_jobs', []))}). "
            "STO, koszt i odpad dotyczą tylko zaplanowanej części."
        )
    risk, series = _risk(result)
    if risk.get("available"):
        if risk.get("delivery_lots"):
            lines.append(
                f"Partie z ryzykiem opóźnienia: {risk['delivery_lots']}. "
                f"Co najmniej jedna spóźniona dostawa w {risk['delivery_delay_probability']:.1%} prób."
            )
        if "mean_tardiness_cost" in risk:
            lines.append(
                f"Monte Carlo — {series}: średni koszt {risk['mean_tardiness_cost']:.2f} j.p.; P90 kosztu {risk['p90_tardiness_cost']:.2f} j.p."
            )
        lines.append(
            f"Monte Carlo — {series}: {risk['iterations']} symulacji, ziarno {risk['seed']}; "
            f"P90 końca: {risk['p90_makespan_min']:.2f} min; "
            f"P90 STO: {risk['p90_lateness_min']:.2f} min. "
            "Gantt przedstawia harmonogram nominalny."
        )
    return "\n".join(lines)


def component_rows(results: list[dict], context: EngineeringContext) -> list[dict]:
    return (
        [
            {
                **_context_row(context),
                "pozycja_rezerwacji": r.get("queue_position", ""),
                "zlecenie": r["job_id"],
                "produkt": r["product_id"],
                "ilosc": r["quantity"],
                "status_komponentow": r["status"],
                "gotowe_od_min": r["ready_min"],
                "braki": r["missing_components"],
                "rezerwacje_json": json.dumps(r["reservations"], ensure_ascii=False),
                "zweryfikowano_bom": r["verified"],
            }
            for r in sorted(
                results[0].get("component_queue", []), key=lambda row: row.get("queue_position", 0)
            )
        ]
        if results
        else []
    )


def write_csv(path: str | Path, rows: list[dict], *, source_path: str) -> Path:
    """Write an Excel-friendly CSV atomically, preserving any previous file on failure."""
    target = Path(path).resolve()
    source = Path(source_path).resolve()
    if target in {source, source.with_name("bom.csv"), source.with_name("inventory.csv")}:
        raise ValueError("Eksport nie może zastąpić źródłowego CSV (zamówienia, BOM lub magazyn).")
    if not rows:
        raise ValueError("Brak wyników do zapisania.")
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8-sig",
            newline="",
            dir=target.parent,
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter=";")
            writer.writeheader()
            for row in rows:
                writer.writerow(
                    {
                        key: str(value).replace(".", ",") if isinstance(value, float) else value
                        for key, value in row.items()
                    }
                )
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return target
