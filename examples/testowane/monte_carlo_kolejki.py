"""Porównaj ryzyko awarii na planach z kolejką komponentów i produkcji."""

from __future__ import annotations

from math import expm1, isclose, sqrt
from pathlib import Path

import pandas as pd

from AOA.core.engineering_methods import _events_in_hours
from AOA.core.engineering_scenarios import (
    EngineeringScenario,
    ScenarioEvent,
    apply_engineering_scenario,
    load_scenario_component_case,
)
from AOA.core.esm_costs import DelayPenalty
from AOA.core.esm_project import evaluate_esm_methods, load_esm_jobs
from AOA.core.machine_catalog import MachineSpec, ReliabilitySpec
from AOA.core.monte_carlo import (
    MonteCarloConfig,
    default_queue_machine_specs,
    simulate_schedule_risk,
)

ROOT = Path(__file__).resolve().parent
CONFIG = MonteCarloConfig(iterations=10_000, seed=20261122)
CASES = {
    "06_dostawa_minuta": ScenarioEvent("lot_delay", "LOT-LATE", 1),
    "07_brak_komponentu": ScenarioEvent("lot_quantity_add", "LOT-Z3", -1),
}


def machine_specs(risky: tuple[str, ...]) -> tuple[MachineSpec, ...]:
    return tuple(
        MachineSpec(
            key,
            f"M{key}",
            "QUEUE",
            reliability=ReliabilitySpec(mtbf_h=0.5, mttr_h=0.1)
            if key in risky
            else ReliabilitySpec(),
        )
        for key in ("1", "2")
    )


def simulate_plan(case: str, plan: dict) -> list[dict]:
    events = _events_in_hours(plan)
    assert plan["component_verified"]
    assert set(events["sto_job_id"]) == set(plan["scheduled_order"])
    assert not set(events["sto_job_id"]).intersection(plan["blocked_jobs"])
    assert len(events) == len(plan["scheduled_order"]) * 2
    for step in plan["steps"]:
        if step.get("scheduled", True):
            assert step["setup_start"] >= step["components_ready_min"] - 1e-9
    penalties = {key: DelayPenalty(**value) for key, value in plan["cost_parameters"].items()}
    profiles = {
        "bez_awarii": machine_specs(()),
        "domyslny_AOA": default_queue_machine_specs(["1", "2"]),
        "stres_M1": machine_specs(("1",)),
        "stres_M2": machine_specs(("2",)),
        "stres_obie": machine_specs(("1", "2")),
    }
    rows = []
    for name, profile in profiles.items():
        risk = simulate_schedule_risk(events, profile, CONFIG, delay_penalties=penalties)
        runs = risk.runs
        finish = runs["makespan_h"] * 60
        lateness = runs["total_lateness_h"] * 60
        with_failure = runs["failure_count"] > 0
        delay = finish - plan["completion_total"]
        assert (delay >= -1e-9).all()
        assert (lateness >= plan["sto"] - 1e-9).all()
        assert (delay <= runs["downtime_h"] * 60 + 1e-9).all()
        assert (delay[~with_failure].abs() <= 1e-9).all()
        assert ((lateness[~with_failure] - plan["sto"]).abs() <= 1e-9).all()
        assert (
            (runs.loc[~with_failure, "total_tardiness_cost"] - plan["total_tardiness_cost"]).abs()
            <= 1e-9
        ).all()

        # W tych danych nie ma przezbrojeń, więc P(awarii) wynika wprost z Poissona.
        assert not events["setup_h"].any()
        exposure = sum(
            events.loc[events["machine_id"] == spec.machine_id, "czas_produkcji_h"].sum()
            / spec.reliability.mtbf_h
            for spec in profile
            if spec.reliability.mtbf_h
        )
        expected = -expm1(-exposure)
        observed = with_failure.mean()
        assert isclose(
            observed, expected, rel_tol=0, abs_tol=6 * sqrt(expected * (1 - expected) / len(runs))
        )
        limit = plan.get("sto_limit_min")
        rows.append(
            dict(
                przypadek=case,
                metoda=plan["method"],
                profil=name,
                proby=len(runs),
                ziarno=CONFIG.seed,
                kolejnosc=" > ".join(plan["scheduled_order"]),
                zablokowane=" ".join(plan["blocked_jobs"]),
                arkusze=plan.get("sheets_used"),
                nominalny_koniec_min=plan["completion_total"],
                nominalne_sto_min=plan["sto"],
                udzial_awarii=observed,
                teoretyczne_p_awarii=expected,
                udzial_awarii_bez_wzrostu_konca=(delay[with_failure] <= 1e-9).mean(),
                sredni_przestoj_min=runs["downtime_h"].mean() * 60,
                sredni_koniec_min=finish.mean(),
                p95_konca_min=finish.quantile(0.95),
                p99_konca_min=finish.quantile(0.99),
                p999_konca_min=finish.quantile(0.999),
                maks_koniec_min=finish.max(),
                srednie_sto_min=lateness.mean(),
                p95_sto_min=lateness.quantile(0.95),
                sredni_koszt=runs["total_tardiness_cost"].mean(),
                limit_sto_min=limit,
                udzial_przekroczen_limitu_sto=(lateness > limit + 1e-9).mean()
                if limit is not None
                else None,
            )
        )
    return rows


def main() -> None:
    rows = []
    for case, event in CASES.items():
        path = ROOT / case / "zlecenia.csv"
        jobs = load_esm_jobs(path)
        jobs, _, _ = apply_engineering_scenario(
            jobs,
            EngineeringScenario(case, (event,)),
            n_machines=2,
            time_mode="file",
            component_case=load_scenario_component_case(path, jobs),
        )
        plans = evaluate_esm_methods(
            jobs,
            ["MOPT", "MZO"],
            n_machines=2,
            time_mode="file",
            objective="waste",
            epsilon_min=1 if case == "06_dostawa_minuta" else 0,
        )
        plans += evaluate_esm_methods(jobs, ["ROBUST_MC"], n_machines=2, time_mode="file")
        for plan in plans:
            rows.extend(simulate_plan(case, plan))
    output = pd.DataFrame(rows)
    output.to_csv(
        ROOT / "monte_carlo_kolejki.csv",
        index=False,
        encoding="utf-8-sig",
        sep=";",
        decimal=",",
        float_format="%.6f",
    )
    print(f"Sprawdzono {len(output)} wariantów, {output['proby'].sum():,} prób Monte Carlo.")


if __name__ == "__main__":
    main()
