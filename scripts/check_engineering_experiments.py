"""Native checks of the teaching experiments, drill-down and complete exports."""

from __future__ import annotations

import csv
import json
import time
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import customtkinter as ctk
from PIL import ImageGrab
from report_engineering_scenarios import verify

from AOA.core.engineering_scenarios import EventInteractionComparison, MethodSweepComparison
from AOA.gui.pages.engineering_mode_page import EngineeringModePage

INTERACTION_COSTS = {
    "interaction": -300,
    "outage_delivery": -1,
    "advanced_delivery_outage": 10,
    "grace_outage": -4,
    "simultaneous_outages": -20,
}

ROOT = Path(__file__).resolve().parents[1]


def main():
    output = ROOT / "output/engineering-experiments"
    output.mkdir(parents=True, exist_ok=True)
    before = {
        p: sha256(p.read_bytes()).hexdigest() for p in (ROOT / "data/esm").rglob("*") if p.is_file()
    }
    root = ctk.CTk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda *error: errors.append(str(error))
    page = EngineeringModePage(root)
    page.pack(fill="both", expand=True)

    def settle():
        end = time.monotonic() + 0.22
        while time.monotonic() < end:
            root.update()
            time.sleep(0.01)

    def wait(predicate):
        end = time.monotonic() + 120
        while not predicate():
            assert time.monotonic() < end, errors
            root.update()
            time.sleep(0.01)
        settle()
        assert not errors, errors

    records = []
    try:
        wait(lambda: bool(page.jobs))
        source = next(s for s in page.scenarios if s.path.name == "05_tradeoff.csv")
        page.select_scenario(source.label)
        page.whatif_button.invoke()
        parent = page.whatif_window
        original = parent.jobs
        for title, experiment in parent.experiments.items():
            parent.experiment_var.set(title)
            parent._describe_experiment(title)
            parent.open_teaching_experiment()
            child = parent.teaching_windows[experiment.key]
            assert child.future is not None, child.status_var.get()
            wait(lambda child=child: child.future is None)
            assert child.suite_rows, child.status_var.get()
            assert child.n_machines == experiment.machines
            assert parent.jobs == original
            assert child.study_tree.get_children(), (experiment.key, child.status_var.get())
            assert child._analysis_options()["epsilon_min"] == experiment.epsilon_min
            for row in child.suite_rows:
                if "comparison" in row:
                    verify(row["comparison"], experiment.machines)
            result = child.study_result
            if experiment.key == "bottleneck":
                assert [
                    r["comparison"].replanned["completion_total"] for r in child.suite_rows
                ] == [42, 37]
            elif experiment.key == "stock_priority":
                assert child.suite_rows[0]["comparison"].replanned["scheduled_order"] == [
                    "Z2",
                    "Z3",
                    "Z4",
                ]
            elif experiment.key == "leader_change":
                assert isinstance(result, MethodSweepComparison)
                assert [p["leaders"] for p in result.points] == [
                    ("MO",),
                    ("MO",),
                    ("MT", "MO"),
                    ("MT",),
                    ("MT",),
                ]
                assert len(child.series_figure.axes[0].lines) == 3
            elif experiment.key == "outage_transfer":
                assert [
                    r["comparison"].replanned["completion_total"] for r in child.suite_rows
                ] == [19, 16, 21]
            elif experiment.analysis == "interactions":
                assert isinstance(result, EventInteractionComparison)
                expected = INTERACTION_COSTS[experiment.key]
                assert all(
                    r["interaction"] == expected
                    for r in result.metrics
                    if r["metric"] == "total_tardiness_cost"
                )
            elif experiment.key == "epsilon_admission":
                assert isinstance(result, MethodSweepComparison)
                assert result.methods == ("MT", "MO", "MZO")
                assert result.points[0]["reference_score"] == 120
                assert result.points[-1]["leaders"] == ("MO", "MZO")
                assert child.leader_methods_var.get() == "MT, MO, MZO"
            elif experiment.key == "scrap_threshold":
                assert "sheets1" in child.study_tree.cget("columns")
                assert [r["comparison"].replanned["sheets_used"] for r in child.suite_rows] == [
                    2,
                    3,
                    2,
                ]
            with TemporaryDirectory(dir=ROOT / "tmp") as temporary:
                with patch(
                    "AOA.gui.engineering_scenarios.filedialog.askdirectory", return_value=temporary
                ):
                    child.export_bundle()
                bundle = next(Path(temporary).glob("esm_co_jesli_*"), None)
                assert bundle is not None, child.status_var.get()
                assert (bundle / "przeglad_przyczyn.json").exists()
                payload = json.loads(
                    (bundle / "przeglad_przyczyn.json").read_text(encoding="utf-8")
                )
                assert payload
                if result is not None:
                    payload = json.loads((bundle / "eksperyment.json").read_text(encoding="utf-8"))
                    assert payload["analysis"] in {"method_leaders", "event_interactions"}
                    assert (bundle / "eksperyment.csv").exists()
                    with (bundle / "eksperyment.csv").open(
                        encoding="utf-8-sig", newline=""
                    ) as handle:
                        exported_rows = list(csv.DictReader(handle, delimiter=";"))
                    if isinstance(result, EventInteractionComparison):
                        cost_rows = [r for r in exported_rows if r["wskaznik"] == "Koszt opóźnień"]
                        expected = INTERACTION_COSTS[experiment.key]
                        assert len(cost_rows) == 2 and all(
                            float(r["efekt_wspolny_I"].replace(",", ".")) == expected
                            for r in cost_rows
                        )
                    elif experiment.key == "leader_change":
                        assert exported_rows[0]["liderzy"] == "MO"
                        assert exported_rows[2]["liderzy"] == "MT, MO"
                        assert float(exported_rows[0]["wynik"].replace(",", ".")) == 7.25
                    else:
                        assert exported_rows[-1]["liderzy"] == "MO, MZO"
            # Inspect a real row after analysis; traces must not discard the full analysis.
            child.suite_tree.selection_set("0")
            settle()
            assert child.comparison is not None
            assert child.study_result is result
            child.tabs.set("Eksperymenty")
            settle()
            child.lift()
            settle()
            x, y = child.winfo_rootx(), child.winfo_rooty()
            ImageGrab.grab(bbox=(x, y, x + child.winfo_width(), y + child.winfo_height())).save(
                output / f"{experiment.key}.png"
            )
            if experiment.key == "leader_change":
                child.tabs.set("Wrażliwość")
                settle()
                ImageGrab.grab(bbox=(x, y, x + child.winfo_width(), y + child.winfo_height())).save(
                    output / "leader-curves.png"
                )
            records.append(
                dict(
                    experiment=experiment.key,
                    plans=len(child.suite_rows),
                    status="PASS",
                    independent_oracle="PASS",
                )
            )
            child.destroy()
            settle()
        assert all(sha256(p.read_bytes()).hexdigest() == digest for p, digest in before.items())
        (output / "gui-verification.json").write_text(
            json.dumps(dict(records=records, errors=errors, sources_unchanged=True), indent=2),
            encoding="utf-8",
        )
        print("TEACHING_GUI_OK", json.dumps(records), flush=True)
    finally:
        root.destroy()


if __name__ == "__main__":
    main()
