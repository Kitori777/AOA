"""Check all small teaching scenarios using an independent schedule oracle."""

from __future__ import annotations

import csv
import json
from hashlib import sha256
from itertools import permutations
from pathlib import Path

from AOA.core.engineering_scenarios import (
    build_scenario_presets,
    compare_engineering_scenario,
    comparison_payload,
    load_scenario_component_case,
)
from AOA.core.esm_project import load_esm_jobs, prepare_esm_flow_jobs

ROOT = Path(__file__).resolve().parents[1]


def independent(order, machines, outages=()):
    has_sheet_data = all(job.sheet_area_pct is not None for job in order)
    ends = [0.0] * machines
    sto = cost = waste_kg = useful = losses = 0.0
    sheets, reserve, late_jobs = 0, 0.0, 0
    previous = None
    for job in order:
        material = previous is not None and previous.material != job.material
        shape = previous is not None and previous.shape != job.shape
        factor = 1.2 if material and shape else 1 if material else 0.45 if shape else 0
        setup = job.machine_setup_times or (job.setup_time,) * machines
        upstream = job.components_ready_h
        for m in range(machines):
            ready = max(ends[m], upstream)
            finish = ready + factor * setup[m] + job.machine_times[m]
            for window in outages:
                start, end = window["start_min"], window["end_min"]
                if window["machine"] == m + 1 and start < finish and ready < end:
                    finish += end - max(start, ready)
            ends[m] = upstream = finish
        sto += max(0, ends[-1] - job.deadline)
        late_jobs += ends[-1] > job.deadline + 1e-9
        cost += job.tardiness_cost_per_min * max(
            0, ends[-1] - job.deadline - job.allowed_tardiness_min
        )
        waste_kg += job.waste_kg + factor * job.changeover_waste_kg
        if has_sheet_data:
            area = job.sheet_area_pct + job.sheet_loss_pct
            if area > reserve + 1e-9:
                sheets, reserve = sheets + 1, 100.0
            reserve -= area
            useful += job.sheet_area_pct
            losses += job.sheet_loss_pct
        previous = job
    return dict(
        sto=sto,
        late_jobs=late_jobs,
        total_tardiness_cost=cost,
        completion_total=ends[-1],
        total_waste_kg=waste_kg,
        **dict(
            sheets_used=sheets,
            sheet_waste_pct=100 * sheets - useful,
            sheet_process_loss_pct=losses,
            sheet_unused_pct=100 * sheets - useful - losses,
        )
        if has_sheet_data
        else {},
    )


def verify(comparison, machines):
    for result, jobs in zip(
        comparison.results,
        (comparison.input_jobs, comparison.changed_jobs, comparison.changed_jobs),
        strict=True,
    ):
        admitted = [j for j in jobs if j.stock_status != "UNSCHEDULABLE"]
        prepared = (
            prepare_esm_flow_jobs(admitted, n_machines=machines, time_mode=result.get("time_mode"))
            if admitted
            else []
        )
        by_id = {j.job_id: j for j in prepared}
        expected = independent(
            [by_id[job] for job in result["scheduled_order"]],
            machines,
            result.get("machine_outages", ()),
        )
        for key, value in expected.items():
            if key in result:
                assert abs(result[key] - value) < 1e-7, (
                    comparison.scenario.name,
                    key,
                    result[key],
                    value,
                )
        assert len(admitted) == len(result["scheduled_order"])
        assert result["unscheduled_count"] == len(jobs) - len(admitted)
    if comparison.method != "MOPT":
        return
    active = [j for j in comparison.changed_jobs if j.stock_status != "UNSCHEDULABLE"]
    if not active:
        assert comparison.replanned["optimality_status"] == "PARTIAL_PLAN"
        return
    scores = [independent(order, machines) for order in permutations(active)]
    result = comparison.replanned
    # MOpt chooses an order on the nominal inputs. Compare its nominal objective to the oracle.
    by_id = {job.job_id: job for job in active}
    nominal = independent([by_id[job] for job in result["scheduled_order"]], machines)
    if comparison.objective == "waste":
        minimum = min(s["sto"] for s in scores)
        assert abs(result["minimum_sto_min"] - minimum) < 1e-7
        expected = min(
            s["sheet_waste_pct"]
            for s in scores
            if s["sto"] <= minimum + comparison.epsilon_after + 1e-9
        )
        assert nominal["sheet_waste_pct"] == expected
    else:
        key = "sto" if comparison.objective == "sto" else "total_tardiness_cost"
        assert abs(nominal[key] - min(s[key] for s in scores)) < 1e-7


def main():
    output = ROOT / "output/engineering-whatif"
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT / "data/esm"
    before = {p: sha256(p.read_bytes()).hexdigest() for p in source.rglob("*") if p.is_file()}
    cases = [
        dict(folder=folder, **case)
        for folder in ("two_stage", "what_if")
        for case in json.loads((source / folder / "manifest.json").read_text(encoding="utf-8"))
    ]
    rows, payloads = [], []
    for case in cases:
        path = source / case["folder"] / case["file"]
        jobs = load_esm_jobs(path)
        context = load_scenario_component_case(path, jobs)
        scenarios = build_scenario_presets(jobs, context)
        for method in ("MT", "MOPT", "COMPONENT_READY_EDD"):
            for objective in ("sto", "cost", "waste"):
                for scenario in scenarios:
                    row = dict(
                        case=case["id"],
                        jobs=len(jobs),
                        machines=case["machines"],
                        method=method,
                        objective=objective,
                        scenario=scenario.name,
                    )
                    try:
                        comparison = compare_engineering_scenario(
                            jobs,
                            scenario,
                            method=method,
                            objective=objective,
                            n_machines=case["machines"],
                            component_case=context,
                        )
                    except ValueError as exc:
                        row.update(status="NIEDOSTĘPNY", reason=str(exc))
                    else:
                        verify(comparison, case["machines"])
                        result = comparison.replanned
                        row.update(
                            status="OK",
                            baseline_sto=comparison.baseline["sto"],
                            fixed_sto=comparison.unchanged_order["sto"],
                            new_sto=result["sto"],
                            new_cost=result["total_tardiness_cost"],
                            new_waste=result.get("sheet_waste_pct", ""),
                            blocked=result["unscheduled_count"],
                        )
                        payloads.append(dict(case=case["id"], **comparison_payload(comparison)))
                    rows.append(row)
        print(f"CASE_OK {case['id']} scenarios={len(scenarios)}", flush=True)
    assert all(sha256(p.read_bytes()).hexdigest() == digest for p, digest in before.items())
    columns = list(dict.fromkeys(key for row in rows for key in row))
    with (output / "all-cases.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    (output / "all-cases.json").write_text(
        json.dumps(payloads, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    summary = dict(
        total=len(rows),
        calculated=sum(r["status"] == "OK" for r in rows),
        unavailable=sum(r["status"] != "OK" for r in rows),
        independent_oracle="PASS",
        sources_unchanged=True,
        cases=len(cases),
        jobs_range=[3, 5],
        machines_range=[1, 2],
    )
    (output / "numeric-verification.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print("WHATIF_ALL_CASES_OK", json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
