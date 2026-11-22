"""Exercise the engineering what-if window through its real button callbacks."""

from __future__ import annotations

import argparse
import json
import time
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

import customtkinter as ctk
from PIL import ImageGrab

from AOA.core.engineering_scenarios import SCENARIO_KINDS, scenario_metric_rows
from AOA.core.esm_costs import OBJECTIVES
from AOA.gui.pages.engineering_mode_page import EngineeringModePage

ROOT = Path(__file__).resolve().parents[1]


def main(preview=False):
    output = ROOT / "output/engineering-whatif"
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

    def wait(predicate, timeout=120):
        deadline = time.monotonic() + timeout
        while not predicate():
            assert time.monotonic() < deadline, (page.status_var.get(), errors)
            root.update()
            time.sleep(0.01)
        root.update_idletasks()

    def result(window, callback):
        callback()
        assert window.future is not None, window.status_var.get()
        wait(lambda: window.future is None)
        until = time.monotonic() + 0.18
        while time.monotonic() < until:
            root.update()
            time.sleep(0.01)
        assert not errors, errors

    try:
        wait(lambda: bool(page.jobs))
        target = next(s for s in page.scenarios if s.path.name == "05_tradeoff.csv")
        page.select_scenario(target.label)
        page.objective_var.set(OBJECTIVES["sto"])
        page.whatif_button.invoke()
        window = page.whatif_window
        assert window is not None
        result(window, window.run_one)
        assert window.comparison.method == "MT"
        assert len(window.metrics_tree.get_children()) == len(
            scenario_metric_rows(window.comparison)
        )
        assert len(window.jobs_tree.get_children()) == 4
        assert len(window.figure.axes) == 4
        window.value_var.set("50")
        result(window, window.run_one)
        assert window.comparison.scenario.events[0].value == 50
        window.figure.savefig(output / "gantt-deadline.png", dpi=130)
        window.method_var.set("MOPT")
        window.objective_var.set(OBJECTIVES["waste"])
        window.kind_var.set(SCENARIO_KINDS["sheet_loss"].label)
        window._kind_changed()
        window.target_var.set("Z3")
        window.value_var.set("10")
        window.cause_var.set("Próba: rozregulowane narzędzie uszkadza materiał.")
        window.replace_event()
        result(window, window.run_one)
        assert window.comparison.replanned["sheet_process_loss_pct"] == 10
        assert len(window.figure.axes) == 4
        window.figure.savefig(output / "gantt-machine-loss.png", dpi=130)
        window.sweep_var.set("0, 5, 10, 20, 30")
        result(window, window.run_sweep)
        assert len(window.suite_rows) == 5
        assert all(row["status"] == "OK" for row in window.suite_rows)
        window.tabs.set("Wrażliwość")
        window.toggle_controls()
        root.update()
        time.sleep(0.2)
        root.update()
        x, y = window.winfo_rootx(), window.winfo_rooty()
        ImageGrab.grab(bbox=(x, y, x + window.winfo_width(), y + window.winfo_height())).save(
            output / "window-sensitivity.png"
        )
        window.toggle_controls()
        window.suite_tree.selection_set("2")
        window._select_suite()
        assert window.comparison.changed_jobs[2].sheet_loss_pct == 10
        with TemporaryDirectory(dir=ROOT / "tmp") as temporary:
            with patch(
                "AOA.gui.engineering_scenarios.filedialog.askdirectory", return_value=temporary
            ):
                window.export_bundle()
            bundles = list(Path(temporary).glob("esm_co_jesli_*"))
            assert len(bundles) == 1, window.status_var.get()
            exported = {p.name for p in bundles[0].iterdir()}
            assert {
                "porownanie.json",
                "wskazniki.csv",
                "zmiany.csv",
                "zlecenia.csv",
                "operacje.csv",
                "gantty.png",
                "gantty.svg",
                "przeglad_przyczyn.json",
                "przeglad_przyczyn.csv",
            } <= exported
            payload = json.loads((bundles[0] / "porownanie.json").read_text(encoding="utf-8"))
            assert payload["schema_version"] == 1
        result(window, window.run_methods)
        assert len(window.suite_rows) == 7
        assert window.suite_rows[-1]["status"] == "NIEDOSTĘPNY"
        window.suite_tree.selection_set("6")
        window._select_suite()
        assert window.comparison is None
        assert not window.metrics_tree.get_children()
        window.objective_var.set(OBJECTIVES["sto"])
        result(window, window.run_all)
        assert len(window.suite_rows) >= 20
        assert sum(row["status"] == "OK" for row in window.suite_rows) >= 19
        for tab in ("Przegląd przyczyn", "Porównanie", "Gantty"):
            if tab != "Przegląd przyczyn":
                window.suite_tree.selection_set("0")
                window._select_suite()
            window.tabs.set(tab)
            if tab == "Gantty":
                window.toggle_controls()
            root.update()
            time.sleep(0.2)
            root.update()
            x, y = window.winfo_rootx(), window.winfo_rooty()
            ImageGrab.grab(bbox=(x, y, x + window.winfo_width(), y + window.winfo_height())).save(
                output
                / f"window-{ {'Przegląd przyczyn': 'causes', 'Porównanie': 'comparison', 'Gantty': 'gantts'}[tab] }.png"
            )
        window.toggle_controls()
        record = {
            "cases": len(window.suite_rows),
            "ok": sum(r["status"] == "OK" for r in window.suite_rows),
            "errors": errors,
            "source_files_unchanged": all(
                sha256(p.read_bytes()).hexdigest() == digest for p, digest in before.items()
            ),
        }
        assert record["source_files_unchanged"] and not errors
        combined = next(name for name in window.presets if name.startswith("Kumulacja"))
        window.select_preset(combined)
        result(window, window.run_steps)
        assert [len(r["comparison"].scenario.events) for r in window.suite_rows] == [1, 2, 3]
        result(window, window.run_one)
        assert not window.suite_tree.get_children()
        assert window.suite_rows == []
        window.run_all()
        window._cancel.set()
        wait(lambda: window.future is None)
        assert len(window.suite_rows) <= 1
        import AOA.gui.engineering_scenarios as window_module

        entered, release = Event(), Event()
        real_compare = window_module.compare_engineering_scenario

        def held_compare(*args, **kwargs):
            entered.set()
            assert release.wait(10)
            return real_compare(*args, **kwargs)

        with patch.object(window_module, "compare_engineering_scenario", held_compare):
            window.run_one()
            old_future = window.future
            wait(entered.is_set)
            assert not old_future.done()
            window.destroy()
            release.set()
            wait(old_future.done)
            old_future.result()
        assert not errors, errors
        page.whatif_button.invoke()
        window = page.whatif_window
        result(window, window.run_one)
        assert len(window.metrics_tree.get_children()) == len(
            scenario_metric_rows(window.comparison)
        )
        record.update(
            cumulative_steps=3, cancellation="PASS", close_while_busy="PASS", reopen="PASS"
        )
        (output / "gui-verification.json").write_text(
            json.dumps(record, indent=2), encoding="utf-8"
        )
        print("WHATIF_GUI_OK", json.dumps(record), flush=True)
        if preview:
            window.select_preset(next(name for name in window.presets if "strata 10%" in name))
            window.objective_var.set(OBJECTIVES["waste"])
            result(window, window.run_one)
            window.tabs.set("Gantty")
            window.geometry("1420x980+30+10")
            window.lift()
            root.after(600_000, root.quit)
            print("PREVIEW_READY", flush=True)
            root.mainloop()
    finally:
        root.destroy()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true")
    main(parser.parse_args().preview)
