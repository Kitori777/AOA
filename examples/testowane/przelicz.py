"""Odtwórz wyniki przypadków granicznych z katalogu testowane."""

from __future__ import annotations

import csv
from pathlib import Path

from scripts.report_engineering_scenarios import verify

from AOA.core.engineering_methods import _events_in_hours
from AOA.core.engineering_scenarios import (
    EngineeringScenario,
    ScenarioEvent,
    compare_engineering_scenario,
    load_scenario_component_case,
)
from AOA.core.esm_project import evaluate_esm_methods, load_esm_jobs
from AOA.core.monte_carlo import (
    MonteCarloConfig,
    default_queue_machine_specs,
    simulate_schedule_risk,
)

ROOT = Path(__file__).resolve().parent
CASES = (
    (
        "01_termin",
        2,
        "cost",
        ("MT", "MO", "MZO", "MOPT"),
        0,
        ScenarioEvent("deadline_shift", "Z3", 1),
    ),
    ("02_arkusze", 1, "waste", ("MOPT",), 0, ScenarioEvent("sheet_loss", "Z2", 1)),
    ("03_komponenty", 1, "cost", ("MOPT",), 0, ScenarioEvent("lot_quantity_add", "LOT-NOW", -1)),
    ("05_prog_epsilon", 2, "waste", ("MOPT", "MZO"), 2, ScenarioEvent("epsilon_shift", "", 1)),
    (
        "06_dostawa_minuta",
        2,
        "waste",
        ("MOPT", "MZO"),
        1,
        ScenarioEvent("lot_delay", "LOT-LATE", 1),
    ),
    (
        "07_brak_komponentu",
        2,
        "waste",
        ("MOPT", "MZO"),
        0,
        ScenarioEvent("lot_quantity_add", "LOT-Z3", -1),
    ),
    (
        "08_przeplanowanie_arkuszy",
        2,
        "waste",
        ("MOPT", "MZO"),
        0,
        ScenarioEvent("sheet_loss", "Z1", 1),
    ),
)


def deterministic_results() -> list[dict]:
    rows = []
    for name, machines, objective, methods, epsilon_min, event in CASES:
        path = ROOT / name / "zlecenia.csv"
        jobs = load_esm_jobs(path)
        stock = load_scenario_component_case(path, jobs)
        for method in methods:
            comparison = compare_engineering_scenario(
                jobs,
                EngineeringScenario(name, (event,)),
                method=method,
                n_machines=machines,
                time_mode="file",
                objective=objective,
                epsilon_min=epsilon_min,
                component_case=stock,
            )
            verify(comparison, machines)
            phases = ("bazowy", "po zmianie, stara kolejność", "po zmianie, nowy plan")
            for phase, result in zip(phases, comparison.results, strict=True):
                rows.append(
                    dict(
                        przypadek=name,
                        metoda=method,
                        faza=phase,
                        kolejnosc=" > ".join(result["scheduled_order"]),
                        wykonane=len(result["scheduled_order"]),
                        zablokowane=result["unscheduled_count"],
                        zablokowane_zlecenia=" ".join(result["blocked_jobs"]),
                        komplety_od_min=" ".join(
                            f"{row['job_id']}={row['ready_min']:g}"
                            for row in result["component_queue"]
                            if row["verified"] and row["ready_min"] is not None
                        ),
                        sto_min=result["sto"],
                        sto_minimum_min=result.get("minimum_sto_min"),
                        epsilon_min=result.get("epsilon_min"),
                        limit_sto_min=result.get("sto_limit_min"),
                        w_limicie_sto=result.get("within_sto_limit"),
                        kara_jp=result["total_tardiness_cost"],
                        koniec_min=result["completion_total"],
                        arkusze=result.get("sheets_used"),
                        odpad_proc_arkusza=result.get("sheet_waste_pct"),
                        strata_procesu_proc_arkusza=result.get("sheet_process_loss_pct"),
                        niewykorzystane_proc_arkusza=result.get("sheet_unused_pct"),
                        status=result["optimality_status"],
                    )
                )
    return rows


def save_risk_results() -> None:
    jobs = load_esm_jobs(ROOT / "04_rzadka_awaria" / "zlecenia.csv")
    (result,) = evaluate_esm_methods(jobs, ["ROBUST_MC"], n_machines=2, time_mode="file")
    validation = result["risk_validation_summary"]
    risk = simulate_schedule_risk(
        _events_in_hours(result),
        default_queue_machine_specs(["1", "2"]),
        MonteCarloConfig(iterations=validation["iterations"], seed=validation["seed"]),
    )
    if risk.summary["failure_probability"] != validation["failure_probability"]:
        raise ValueError("Odtworzona próba ma inną częstość awarii niż walidacja AOA.")

    runs = risk.runs.assign(
        koniec_min=risk.runs["makespan_h"] * 60,
        sto_min=risk.runs["total_lateness_h"] * 60,
        przestoj_min=risk.runs["downtime_h"] * 60,
    ).rename(columns={"run": "proba", "late_jobs": "spoznione", "failure_count": "awarie"})
    runs[["proba", "awarie", "koniec_min", "sto_min", "przestoj_min", "spoznione"]].to_csv(
        ROOT / "04_rzadka_awaria" / "symulacje.csv",
        index=False,
        encoding="utf-8-sig",
        sep=";",
        decimal=",",
        float_format="%.6f",
    )
    print(
        "Robust:",
        result["scheduled_order"],
        f"nominalnie koniec {result['completion_total']:g} min, STO {result['sto']:g} min",
        f"P95 końca {runs['koniec_min'].quantile(0.95):.2f} min",
    )
    print(
        runs.loc[runs["awarie"] > 0, ["proba", "awarie", "koniec_min", "sto_min"]].to_string(
            index=False
        )
    )


def main() -> None:
    rows = deterministic_results()
    with (ROOT / "wyniki.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Sprawdzone wyniki deterministyczne: {len(rows)}")
    save_risk_results()


if __name__ == "__main__":
    main()
