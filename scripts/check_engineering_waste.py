"""Native checks of the updated, existing waste mode against MPER 2014."""

from __future__ import annotations

import csv
import json
import time
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import customtkinter as ctk
from PIL import ImageGrab

import AOA.gui.pages.engineering_mode_page as module
from AOA.config import DATA_DIR
from AOA.core.esm_costs import OBJECTIVES
from AOA.gui.pages.engineering_mode_page import EngineeringModePage
from AOA.gui.pages.theory_page import TheoryPage


def main() -> None:
    output = Path(__file__).resolve().parents[1] / "output/engineering-waste"
    output.mkdir(parents=True, exist_ok=True)
    before = {
        p: sha256(p.read_bytes()).hexdigest() for p in (DATA_DIR / "esm").rglob("*") if p.is_file()
    }
    root = ctk.CTk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda *error: errors.append(str(error))
    page = EngineeringModePage(root)
    page.pack(fill="both", expand=True)
    windows = []
    original = module.GanttComparisonWindow
    records = []

    def wait(predicate):
        deadline = time.monotonic() + 120
        while not predicate():
            assert time.monotonic() < deadline, (page.status_var.get(), errors)
            root.update()
            time.sleep(0.01)
        root.update_idletasks()

    def capture(parent, results):
        window = original(parent, results)
        window.withdraw()
        windows.append(window)
        return window

    def calculate(epsilon, sto, waste, sheets):
        page.epsilon_var.set(str(epsilon))
        page.run_button.invoke()
        wait(lambda: bool(page.results))
        result = next(r for r in page.results if r["method"] == "MOPT")
        assert (result["sto"], result["sheet_waste_pct"], result["sheets_used"]) == (
            sto,
            waste,
            sheets,
        )
        assert result["optimality_status"] == "OPTIMAL_CONFIRMED"
        records.append(
            {
                "epsilon_min": epsilon,
                "sto": sto,
                "sheet_waste_pct": waste,
                "sheets_used": sheets,
                "order": result["order"],
            }
        )
        return result

    try:
        wait(lambda: bool(page.jobs))
        label = next(s.label for s in page.scenarios if s.path.name == "mper_2014_sheet_waste.csv")
        page.scenario_var.set(label)
        page.select_scenario(label)
        assert page.objective_code() == "waste" and page.machine_var.get() == "1"
        assert page.epsilon_var.get() == "10"
        assert page.method_checkboxes["ROBUST_MC"].cget("state") == "disabled"
        page.select_method_preset("basic")
        calculate(0, 80, 120, 3)
        calculate(10, 90, 20, 2)
        assert "%" in page.result_tree.heading("waste")["text"]
        page.select_method_preset("all")
        assert sum(v.get() for v in page.method_vars.values()) == 6
        with patch.object(module, "GanttComparisonWindow", capture):
            page.gantt_button.invoke()
            wait(lambda: bool(windows))
        assert len(page.results) == 6 and len(windows[0].figures) == 2
        for index, figure in enumerate(windows[0].figures, 1):
            assert all("arkusz" in ax.get_title() for ax in figure.axes if ax.axison)
            figure.savefig(output / f"gantt-{index}.png", dpi=120)
            figure.savefig(output / f"gantt-{index}.svg")

        def tree_capture(_title, figure, note):
            assert "20%" in note and "arkusze: 2" in note
            figure.savefig(output / "tree-waste.png", dpi=120)
            figure.savefig(output / "tree-waste.svg")

        with patch.object(page, "_show_figure", tree_capture):
            page.show_mopt_tree()
        for kind in ("comparison", "operations"):
            destination = output / f"{kind}.csv"
            with patch.object(
                module.filedialog, "asksaveasfilename", return_value=str(destination)
            ):
                page.export_results(kind)
            with destination.open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream, delimiter=";"))
            assert rows and all(row["kryterium"] == "waste" for row in rows)
            assert all(float(row["epsilon_min"].replace(",", ".")) == 10 for row in rows)
            if kind == "comparison":
                assert any(row["liczba_arkuszy"] == "2" for row in rows)
            else:
                assert any(row["numer_arkusza"] == "2" for row in rows)

        theory = TheoryPage(root)
        with (
            patch.object(
                root, "pages", {"EngineeringModePage": page, "TheoryPage": theory}, create=True
            ),
            patch.object(root, "show", create=True),
        ):
            page.show_theory_gantts()
        wait(lambda: bool(theory.esm_comparison.results))
        comparison = theory.esm_comparison
        assert comparison.epsilon_var.get() == "10"
        assert next(r for r in comparison.results if r["method"] == "MOPT")["sheet_waste_pct"] == 20
        comparison.epsilon_var.set("0")
        assert not comparison.results
        comparison.run_analysis()
        wait(lambda: bool(comparison.results))
        assert (
            next(r for r in comparison.results if r["method"] == "MOPT")["sheet_waste_pct"] == 120
        )

        root.geometry("1400x1000+20+20")
        root.deiconify()
        root.update()
        page.page._parent_canvas.yview_moveto(0.27)
        root.update()
        x, y = root.winfo_rootx(), root.winfo_rooty()
        ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save(
            output / "panel.png"
        )
        root.withdraw()
        page.epsilon_var.set("0")
        assert not page.results and all(b.cget("state") == "disabled" for b in page.export_buttons)
        calculate(10, 90, 20, 2)
        page.epsilon_var.set("0")
        page.run_button.invoke()
        page.epsilon_var.set("10")
        wait(lambda: page._future is None)
        assert not page.results and "Pominieto" in page.status_var.get()
        page.objective_var.set(OBJECTIVES["sto"])
        page._objective_changed("")
        assert page.method_checkboxes["ROBUST_MC"].cget("state") == "normal"
        assert all(sha256(p.read_bytes()).hexdigest() == digest for p, digest in before.items())
        assert not errors, errors
        (output / "verification.json").write_text(
            json.dumps(
                {
                    "native_gui": "passed",
                    "cases": records,
                    "methods": 6,
                    "gantt_pages": 2,
                    "theory_epsilon_preserved": True,
                    "stale_epsilon_results_discarded": True,
                    "unchanged_data_files": len(before),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        (output / "raport.md").write_text(
            """# Zaktualizowany tryb Odpad według MPER 2014

Istniejący cel Odpad porównuje teraz wykorzystanie arkuszy przy ograniczeniu STOmin + ε.
Wybierz przykład MPER 2014. Automatycznie ustawia 1 maszynę, cel Odpad oraz ε=10 min.

| ε | STO | Arkusze | Odpad względem powierzchni jednego arkusza |
|---|---:|---:|---:|
| 0 min | 80 min | 3 | 120% (1,2 arkusza) |
| 10 min | 90 min | 2 | 20% (0,2 arkusza) |

Dla ε=10 równorzędne kolejności to Z1 → Z2 → Z4 → Z3 i Z2 → Z1 → Z4 → Z3.
Program wybiera pierwszą. ε dotyczy sumy minut opóźnienia, nie tolerancji kosztowej każdego zlecenia.
MT daje STO 100 i jest poza limitem 90 min. MZO także jest oznaczone poza limitem.
Wyniki poza limitem pozostają widoczne do porównania i nie otrzymują potwierdzenia optimum.

![Panel istniejącego celu Odpad](panel.png)

![Gantty metod podstawowych](gantt-1.png)

![Gantty ECO i Component](gantt-2.png)

[Drzewo MOpt z progiem STO i odcięciami](tree-waste.svg).

Model arkusza jest modelem powierzchniowym z publikacji, nie geometrycznym nestingiem.
Zlecenie zajmuje od 0 do 100% arkusza (0 wykluczone) i nie jest dzielone.
Zlecenie, które nie mieści się w pozostałej powierzchni, rozpoczyna nowy arkusz.
Rezerwa ostatniego arkusza również stanowi odpad. 120% oznacza odpad równy
1,2 powierzchni arkusza; nie 120% całej kupionej blachy. Nie przeliczamy go na kg.
Wspólne arkusze muszą być materiałowo zgodne. Koszty i STO zachowują dotychczasową logikę.

Pierwszy etap musi potwierdzić minimum STO. Jeśli zabraknie budżetu, nie ustalamy
pozornego minimum. Przerwany drugi etap daje wynik w limicie, ale bez dowodu
najmniejszego odpadu. Drzewo przedstawia rzeczywiste przeszukiwanie w przód,
a nie identyczną numerację bloków z publikacji. Limit widoku nie ogranicza obliczeń.
Robust jest wyłączony tylko w celu Odpad; nie potwierdzamy ε dla losowych awarii.

Test przycisków obejmuje ε=0 i 10, sześć metod, Gantty na dwóch stronach,
eksport CSV/PNG/SVG, drzewo, przekazanie ε do Theory, odrzucenie wyniku
po zmianie ε w trakcie obliczeń oraz niezmienność danych. Szczegóły: [verification.json](verification.json).
""",
            encoding="utf-8",
        )
        print(
            "ENGINEERING_WASTE_GUI_OK MPER2014 epsilon0=80min_120pct_3sheets epsilon10=90min_20pct_2sheets methods=6 theory=OK stale_epsilon=discarded exports=OK sources=unchanged"
        )
    finally:
        root.destroy()


if __name__ == "__main__":
    main()
