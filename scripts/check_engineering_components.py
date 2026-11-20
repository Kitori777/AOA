"""Native, button-driven two-queue checks; creates evidence for the study."""

from __future__ import annotations

import csv
import json
import shutil
import time
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import customtkinter as ctk
from PIL import ImageGrab

import AOA.gui.pages.engineering_mode_page as module
from AOA.core.esm_costs import OBJECTIVES
from AOA.gui.pages.engineering_mode_page import EngineeringModePage
from AOA.gui.pages.theory_page import TheoryPage

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    output = ROOT / "output/two-stage"
    output.mkdir(parents=True, exist_ok=True)
    before = {
        p: sha256(p.read_bytes()).hexdigest() for p in (ROOT / "data/esm").rglob("*") if p.is_file()
    }
    cases = json.loads((ROOT / "data/esm/two_stage/manifest.json").read_text(encoding="utf-8"))
    root = ctk.CTk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda *error: errors.append(str(error))
    page = EngineeringModePage(root)
    page.pack(fill="both", expand=True)
    records = []

    def wait(predicate):
        deadline = time.monotonic() + 120
        while not predicate():
            assert time.monotonic() < deadline, (page.status_var.get(), errors)
            root.update()
            time.sleep(0.01)
        root.update_idletasks()

    try:
        wait(lambda: bool(page.jobs))
        for case in cases:
            scenario = next(s for s in page.scenarios if s.path.name == Path(case["file"]).name)
            page.scenario_var.set(scenario.label)
            page.select_scenario(scenario.label)
            assert int(page.machine_var.get()) == case["machines"]
            assert len(page.component_tree.get_children()) == case["jobs"]
            assert "sprawdzono BOM" in page.component_status_var.get()
            for method, var in page.method_vars.items():
                var.set(method in {"MOPT", "COMPONENT_READY_EDD"})
            for objective in ("sto", "cost", "waste"):
                page.objective_var.set(OBJECTIVES[objective])
                page._objective_changed("")
                page.run_button.invoke()
                wait(lambda: bool(page.results))
                mopt = next(r for r in page.results if r["method"] == "MOPT")
                assert (
                    len(page.production_tree.get_children())
                    == len(mopt["scheduled_order"]) * case["machines"]
                )
                assert all(s["start_time"] >= s["components_ready_min"] for s in mopt["steps"])
                record = {
                    k: mopt.get(k)
                    for k in (
                        "order",
                        "sto",
                        "total_tardiness_cost",
                        "sheet_waste_pct",
                        "sheets_used",
                        "unscheduled_count",
                        "blocked_jobs",
                        "optimality_status",
                        "admitted_optimality_status",
                        "minimum_sto_min",
                        "sto_limit_min",
                    )
                }
                records.append({"case": case["id"], "objective": objective, **record})
                if case["id"] == "05_tradeoff":
                    figure_paths = []

                    def capture(
                        _title,
                        figure,
                        _note,
                        case_id=case["id"],
                        selected_objective=objective,
                        paths=figure_paths,
                    ):
                        destination = output / f"{case_id}-{selected_objective}-tree.png"
                        figure.savefig(destination, dpi=110)
                        paths.append(str(destination))

                    with patch.object(page, "_show_figure", capture):
                        page.show_mopt_tree()
                    assert figure_paths
                if case["id"] == "03_missing" and objective == "waste":
                    assert (
                        mopt["blocked_jobs"] == ["Z3"]
                        and mopt["optimality_status"] == "PARTIAL_PLAN"
                    )
                    for kind in ("components", "operations", "comparison"):
                        destination = output / f"gui-{kind}.csv"
                        with patch.object(
                            module.filedialog, "asksaveasfilename", return_value=str(destination)
                        ):
                            page.export_results(kind)
                        with destination.open(encoding="utf-8-sig", newline="") as handle:
                            rows = list(csv.DictReader(handle, delimiter=";"))
                        assert rows
                        if kind == "components":
                            assert len(rows) == 5 and any(
                                r["status_komponentow"] == "UNSCHEDULABLE" for r in rows
                            )
                        if kind == "operations":
                            assert any(
                                r["zaplanowane"] == "nie" and r["zlecenie"] == "Z3" for r in rows
                            )
        assert (
            records[-3]["sto"] == 80
            and records[-2]["total_tardiness_cost"] == 110
            and records[-1]["sheet_waste_pct"] == 20
        )
        root.geometry("1450x980+10+10")
        root.deiconify()
        root.update()
        for label, position in [("queue-components", 0.15), ("queue-production", 1.0)]:
            page.page._parent_canvas.yview_moveto(position)
            root.update()
            x, y = root.winfo_rootx(), root.winfo_rooty()
            ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save(
                output / f"{label}.png"
            )
        root.withdraw()
        theory = TheoryPage(root)
        with (
            patch.object(
                root, "pages", {"EngineeringModePage": page, "TheoryPage": theory}, create=True
            ),
            patch.object(root, "show", create=True),
        ):
            page.show_theory_gantts()
        wait(lambda: bool(theory.esm_comparison.results))
        assert all(r["component_verified"] for r in theory.esm_comparison.results)
        assert (
            next(r for r in theory.esm_comparison.results if r["method"] == "MOPT")[
                "sheet_waste_pct"
            ]
            == 20
        )
        with TemporaryDirectory(dir=ROOT / "tmp") as temporary:
            target = Path(temporary) / "case"
            shutil.copytree(ROOT / "data/esm/two_stage/02_delivery", target)
            page.path_var.set(str(target / "02_delivery.csv"))
            page.load_selected_data()
            page.run_button.invoke()
            wait(lambda: bool(page.results))
            old = (target / "inventory.csv").read_text(encoding="utf-8")
            (target / "inventory.csv").write_text(old.replace(",30", ",40"), encoding="utf-8")
            try:
                page._current_result_context()
            except ValueError:
                pass
            else:
                raise AssertionError("stale inventory allowed export")
            page.run_button.invoke()
            assert not page.results and page._source_dirty
            page.load_selected_data()
            assert page.jobs[1].components_ready_h == 40
            page.run_button.invoke()
            (target / "inventory.csv").write_text(old, encoding="utf-8")
            wait(lambda: page._future is None)
            assert not page.results and page._source_dirty and "Pominieto" in page.status_var.get()
            (target / "inventory.csv").write_text(old.splitlines()[0] + "\n", encoding="utf-8")
            page.load_selected_data()
            for objective in ("sto", "cost", "waste"):
                page.objective_var.set(OBJECTIVES[objective])
                page._objective_changed("")
                page.run_button.invoke()
                wait(lambda: bool(page.results))
                assert all(r["unscheduled_count"] == 3 for r in page.results)
                assert all(r["optimality_status"] == "PARTIAL_PLAN" for r in page.results)
                assert not page.production_tree.get_children()
                assert "niepełny" in page.summary.get("1.0", "end").lower()
        assert all(sha256(p.read_bytes()).hexdigest() == value for p, value in before.items())
        assert not errors, errors
        (output / "gui-verification.json").write_text(
            json.dumps(
                {
                    "gui": "passed",
                    "cases": records,
                    "source_files_unchanged": len(before),
                    "stale_inventory": "blocked",
                    "all_blocked": "explicit_partial_plan",
                    "callbacks": errors,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(
            "ENGINEERING_COMPONENT_GUI_OK cases=5 objectives=3 jobs=3-5 machines=1-2 stage1=OK stage2=OK theory=OK exports=OK stale_inventory=blocked"
        )
    finally:
        root.destroy()


if __name__ == "__main__":
    main()
