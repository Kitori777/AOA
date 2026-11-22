"""Odtwórz porównanie ryzyka na istniejących danych z trybu inżynierskiego."""

from __future__ import annotations

from math import expm1, sqrt
from pathlib import Path

import pandas as pd

from AOA.core.engineering_methods import _events_in_hours, evaluate_robust_flowshop
from AOA.core.engineering_scenarios import (
    EngineeringScenario,
    ScenarioEvent,
    apply_engineering_scenario,
    load_scenario_component_case,
)
from AOA.core.esm_costs import DelayPenalty
from AOA.core.esm_project import evaluate_esm_methods, load_esm_jobs, prepare_esm_flow_jobs
from AOA.core.machine_catalog import MachineSpec, ReliabilitySpec
from AOA.core.monte_carlo import MonteCarloConfig, simulate_schedule_risk

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "data" / "esm" / "what_if"
RANKING = MonteCarloConfig(iterations=2500, seed=20261123)
VALIDATION = MonteCarloConfig(iterations=20_000, seed=20261125)


def profiles(mtbf_min: tuple[float, float], mttr_min: float) -> tuple[MachineSpec, ...]:
    return tuple(
        MachineSpec(
            str(i),
            f"M{i}",
            "QUEUE",
            reliability=ReliabilitySpec(
                mtbf_h=mtbf / 60,
                mttr_h=mttr_min / 60 if mtbf else 0,
            ),
        )
        for i, mtbf in enumerate(mtbf_min, 1)
    )


def measure(case: str, profile_name: str, plan: dict, machines: tuple[MachineSpec, ...]) -> dict:
    events = _events_in_hours(plan)
    penalties = {job: DelayPenalty(**settings) for job, settings in plan["cost_parameters"].items()}
    risk = simulate_schedule_risk(events, machines, VALIDATION, delay_penalties=penalties)
    runs = risk.runs
    failed = runs["failure_count"] > 0
    finish = runs["makespan_h"] * 60
    sto = runs["total_lateness_h"] * 60
    extra = finish - plan["completion_total"]
    nominal = ~failed
    assert (extra[nominal].abs() < 1e-8).all()
    assert ((sto[nominal] - plan["sto"]).abs() < 1e-8).all()
    assert (
        (runs.loc[nominal, "total_tardiness_cost"] - plan["total_tardiness_cost"]).abs() < 1e-8
    ).all()
    assert (extra <= runs["downtime_h"] * 60 + 1e-8).all()
    exposure = sum(
        events.loc[events["machine_id"] == spec.machine_id, "czas_produkcji_h"].sum()
        / spec.reliability.mtbf_h
        for spec in machines
        if spec.reliability.mtbf_h
    )
    expected = -expm1(-exposure)
    assert abs(failed.mean() - expected) <= 6 * sqrt(expected * (1 - expected) / len(runs))
    row = dict(
        przypadek=case,
        profil=profile_name,
        metoda=plan["method"],
        zlecenia_wykonane=len(plan["scheduled_order"]),
        zlecenia_poza_planem=plan["unscheduled_count"],
        kolejnosc=" > ".join(plan["scheduled_order"]),
        wybor_robust_ziarno=RANKING.seed if plan["method"] == "ROBUST_MC" else None,
        proby=len(runs),
        ziarno=VALIDATION.seed,
        mtbf_m1_min=machines[0].reliability.mtbf_h * 60,
        mtbf_m2_min=machines[1].reliability.mtbf_h * 60,
        mttr_min=max(spec.reliability.mttr_h for spec in machines) * 60,
        prawdopodobienstwo_awarii=failed.mean(),
        teoretyczne_p_awarii=expected,
        udzial_awarii_bez_zmiany_konca=(extra[failed] <= 1e-8).mean(),
        koniec_nominalny_min=plan["completion_total"],
        sredni_koniec_min=finish.mean(),
        p90_konca_min=finish.quantile(0.9),
        p99_konca_min=finish.quantile(0.99),
        sto_nominalne_min=plan["sto"],
        srednie_sto_min=sto.mean(),
        p90_sto_min=sto.quantile(0.9),
        koszt_nominalny_jp=plan["total_tardiness_cost"],
        sredni_koszt_jp=runs["total_tardiness_cost"].mean(),
        p90_kosztu_jp=runs["total_tardiness_cost"].quantile(0.9),
    )
    print(
        f"{case} / {profile_name} / {plan['method']}: STO P90 = {row['p90_sto_min']:.2f} min",
        flush=True,
    )
    return row


def bottleneck_results() -> list[dict]:
    jobs = load_esm_jobs(DATA / "03_bottleneck" / "whatif_bottleneck.csv")
    (plan,) = evaluate_esm_methods(jobs, ["MT"], n_machines=2, time_mode="file", objective="cost")
    return [
        measure("waskie_gardlo", "tylko_M1", plan, profiles((8, 0), 5)),
        measure("waskie_gardlo", "tylko_M2", plan, profiles((0, 40), 5)),
    ]


def component_results() -> list[dict]:
    source = DATA / "02_recovery" / "whatif_recovery.csv"
    before = load_esm_jobs(source)
    restored, _, _ = apply_engineering_scenario(
        before,
        EngineeringScenario("Uzupełnienie X", (ScenarioEvent("lot_quantity_add", "MISSING_X", 1),)),
        n_machines=2,
        time_mode="file",
        component_case=load_scenario_component_case(source, before),
    )
    machines = profiles((25, 25), 3)
    rows = []
    for name, jobs in (("brak_X", before), ("uzupelnione_X", restored)):
        admitted = [job for job in jobs if job.stock_status != "UNSCHEDULABLE"]
        prepared = prepare_esm_flow_jobs(admitted, n_machines=2, time_mode="file")
        robust = evaluate_robust_flowshop(
            prepared, n_machines=2, objective="cost", machines=machines, config=RANKING
        )
        robust["unscheduled_count"] = len(jobs) - len(admitted)
        nominal = evaluate_esm_methods(
            jobs, ["MT", "MOPT"], n_machines=2, time_mode="file", objective="cost"
        )
        assert robust["risk_validation_summary"]["seed"] == RANKING.seed + 1
        assert {frozenset(r["scheduled_order"]) for r in [*nominal, robust]} == {
            frozenset(j.job_id for j in admitted)
        }
        rows.extend(measure(name, "obie_maszyny", plan, machines) for plan in [*nominal, robust])
    return rows


def main() -> None:
    rows = bottleneck_results() + component_results()
    result = pd.DataFrame(rows)
    result["wybor_robust_ziarno"] = result["wybor_robust_ziarno"].astype("Int64")
    result.to_csv(
        HERE / "wyniki.csv",
        index=False,
        encoding="utf-8-sig",
        sep=";",
        decimal=",",
        float_format="%.6f",
    )


if __name__ == "__main__":
    main()
