"""Verify opt-in engineering UI, linked charts, and export in native Tk."""

import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import customtkinter as ctk

from AOA.config import DATA_DIR
from AOA.gui.engineering_csv_editor import save_esm_draft
from AOA.gui.pages.engineering_mode_page import EngineeringModePage


def fail_dialog(title, text, **_):
    raise AssertionError(f"{title}: {text}")


def main():
    root = ctk.CTk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda *error: errors.append(error)

    def wait(predicate):
        deadline = time.monotonic() + 15
        while not predicate():
            assert time.monotonic() < deadline, "Upłynął limit oczekiwania na widok."
            root.update()
            time.sleep(0.01)

    try:
        page = EngineeringModePage(root)
        page.pack()
        wait(lambda: bool(page.jobs))
        view = page.experimental
        assert not view.enabled.get() and not view.browser_button.winfo_manager()
        assert "value" not in page.result_tree["displaycolumns"]
        view.switch.toggle()
        assert "value" in page.result_tree["displaycolumns"]
        assert not page.scenario_menu.winfo_manager()
        assert view.package_button.master == page._export_actions
        assert not hasattr(view, "actions")
        with TemporaryDirectory() as output:
            page.alice_action("csv")
            editor = page.csv_editor
            editor.flow.set("Czasy na maszynach")
            editor._configure_fields()
            editor.rows["1"].update(czas_m1_min="2,5", czas_m2_min="3", termin_min="8")
            csv_path = Path(output) / "zlecenia.csv"
            with patch("tkinter.filedialog.asksaveasfilename", return_value=str(csv_path)):
                editor.save()
            assert page.jobs[0].machine_times == (2.5, 3.0)
            assert page.machine_var.get() == "2"
            original = csv_path.read_bytes()
            try:
                save_esm_draft(
                    csv_path,
                    ("zlecenie", "czas_obrobki_min", "termin_min"),
                    [{"zlecenie": "Z1", "czas_obrobki_min": "-1", "termin_min": "8"}],
                )
            except ValueError:
                assert csv_path.read_bytes() == original
            else:
                raise AssertionError("Zapis zaakceptował ujemny czas operacji.")
        source = next((DATA_DIR / "esm/article").rglob("*W2_koszt_300_zamiast_330.csv"))
        page.path_var.set(str(source))
        page.load_selected_data()
        page.method_vars["MOST"].set(True)
        page.run_analysis()
        wait(lambda: page._future is None)
        assert page.result_tree.set(page.result_tree.get_children()[0], "value") == "300"
        page.show_most_tree()
        tree = view.windows[-1]
        assert any(
            isinstance(child, ctk.CTkButton) and child.cget("text") == "Przejdź do B8"
            for frame in tree.winfo_children()
            for child in frame.winfo_children()
        )
        page.show_gantt(focus_method="MOST")
        gantt = page.gantt_window
        axes = gantt.figure.axes
        assert axes[0].get_shared_x_axes().joined(axes[0], axes[1])
        view.highlight("Z1")
        assert gantt._highlight == "Z1"
        assert any(bar.get_gid() == "Z2" and bar.get_alpha() == 0.26 for bar in axes[0].patches)
        page.show_scenarios()
        scenario = page.whatif_window
        assert scenario.experimental
        scenario.select_preset(next(iter(scenario.presets)))
        scenario.events_tree.selection_set(scenario.events_tree.get_children()[0])
        previous_count = len(scenario.events)
        scenario._remove_selected_event()
        assert len(scenario.events) == previous_count - 1
        with TemporaryDirectory() as output:
            bundle = view.export_bundle(Path(output), {"comparison", "operations", "gantt", "tree"})
            assert len(list(bundle.glob("drzewo_*.svg"))) == 2
            assert (bundle / "ustawienia.json").is_file()
            assert (bundle / "comparison.csv").is_file()
        page._machine_changed(page.machine_var.get())
        assert any(
            "sprzed zmiany" in child.cget("text")
            for child in gantt.winfo_children()
            if isinstance(child, ctk.CTkLabel) and not child.cget("textvariable")
        )
        view.switch.toggle()
        root.update()
        assert page.scenario_menu.winfo_manager() == "grid"
        assert "value" not in page.result_tree["displaycolumns"]
        assert not scenario.winfo_exists() and not gantt.winfo_exists()
        assert not errors, errors
        print("ENGINEERING_EXPERIMENTAL_OK")
    finally:
        root.destroy()


if __name__ == "__main__":
    with patch("tkinter.messagebox.showerror", side_effect=fail_dialog):
        main()
