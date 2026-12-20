"""Engineering research window. Long computations run off the Tk thread."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from AOA.config import DATA_DIR, RESOURCE_ROOT
from AOA.core.engineering_components import component_sources_json
from AOA.core.engineering_study import (
    StudyConfig,
    create_study,
    interesting_trial,
    load_study,
    prepare_study,
    realization,
    run_study,
)
from AOA.core.monte_carlo import SimulationControl
from AOA.gui.study_report import export_table, label, notes, num, report, trial_figure

# File, supplier, method, outage probability and trial shown in the accompanying PDF.
REPORT_EXAMPLES = {
    "study/study_supply.csv": ("Dostawa_X2.aoa", "Ekonomiczny", "MOPT", 0.5, 25),
    "experiments/most_3m.csv": ("MOST_3M.aoa", "Bez zakupu", "MOST", 0.5, 51),
    "experiments/lots/shared_risk.csv": ("Dostawy_wspolne.aoa", "Rozdzielone", "MOPT", 0.0, 17),
    "experiments/14_robust.csv": ("Robust_14.aoa", "Bez zakupu", "ROBUST_MC", 1.0, 5),
}


def _entry(parent, value, width=97):
    box = ctk.CTkEntry(parent, width=width)
    box.insert(0, value)
    return box


class StudyWindow(ctk.CTkToplevel):
    def __init__(self, parent, title, source, jobs, machines, time_mode, objective):
        super().__init__(parent)
        self.title("Badanie Monte Carlo — " + title)
        self.geometry(
            f"{min(1210, self.winfo_screenwidth() - 65)}x{min(855, self.winfo_screenheight() - 95)}"
        )
        self.minsize(890, 610)
        self.folder = Path.home() / ".aoa" / "badania"
        self.origin = (title, source, jobs, machines, time_mode)
        self.sources = component_sources_json(source)
        self.control = None
        self.future = None
        self.tick = None
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.rows = []
        self.canvas = None
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(self)
        bar.grid(row=0, column=0, sticky="ew", pady=(10, 0), padx=12)
        self.open_btn = ctk.CTkButton(
            bar, text="Otwórz / wznów badanie", command=self.open_study, width=174
        )
        self.open_btn.pack(side="right", padx=10, pady=9)
        self.pause_btn = ctk.CTkButton(
            bar, text="Wstrzymaj", command=self.pause, state="disabled", width=110
        )
        self.pause_btn.pack(side="right", padx=4)
        self.status = ctk.CTkLabel(
            bar, text="Nowe badanie   ·   " + title, anchor="w", wraplength=550, justify="left"
        )
        self.status.pack(side="left", padx=12, fill="x", expand=True)
        self.tabs = ctk.CTkTabview(self)
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        config = self.tabs.add("Parametry")
        self.panel = self.tabs.add("Porównanie i Gantt")
        host = ctk.CTkScrollableFrame(config)
        self.fields = {}

        def line(s, bold=False):
            ctk.CTkLabel(
                host,
                text=s,
                anchor="w",
                justify="left",
                font=("Segoe UI", 15 if bold else 13, "bold" if bold else "normal"),
                wraplength=820,
            ).pack(fill="x", padx=18, pady=(10 if bold else 1, 4))

        def pair(*items):
            box = ctk.CTkFrame(host, fg_color="transparent")
            box.pack(fill="x", padx=14, pady=3)
            for key, caption, default, width in items:
                ctk.CTkLabel(box, text=caption, anchor="w").pack(side="left", padx=(4, 9))
                self.fields[key] = _entry(box, default, width)
                self.fields[key].pack(side="left", padx=(0, 18))

        self.example_button = None
        for relative, example in REPORT_EXAMPLES.items():
            saved = RESOURCE_ROOT / "examples" / "badanie_AOA" / example[0]
            if source.resolve() == (DATA_DIR / "esm" / relative).resolve() and saved.is_file():
                self.example_button = ctk.CTkButton(
                    host,
                    text=f"Otwórz gotowe badanie  ·  próba {example[-1]}",
                    command=lambda path=saved, target=example: self.submit(path, None, target),
                )
                self.example_button.pack(anchor="w", padx=18, pady=8)
                break
        line("1. Wspólne kalendarze awarii", True)
        line(
            f"Nowe badanie   ·   {title}   ·   Liczba maszyn {machines}   ·   Zlecenia {len(jobs)}"
        )
        line(
            "Poniższe ustawienia dotyczą nowego badania. Wznowienie korzysta z parametrów zapisanych w pliku."
        )
        line(
            "Każda metoda otrzymuje te same chwile postoju. Na wybranej maszynie może wystąpić jeden postój w próbie. Początek losowany jest od zera do końca podanego przedziału."
        )
        pair(
            ("trials", "Próby na poziom", "100", 80),
            ("seed", "Ziarno", "2026", 90),
            ("p", "Ryzyko w % (oddziel spacją)", "0 25 50 100", 170),
        )
        pair(
            ("horizon", "Przedział [min]", "30", 80),
            ("repair", "Naprawa [min]", "10", 80),
            ("machine", "Maszyna (0 = wszystkie)", "0", 62),
        )
        line("2. Reakcja na zakłócenia i koszt materiału", True)
        self.adaptive = ctk.CTkCheckBox(
            host, text="Porównaj stałą kolejność z przeplanowaniem po awarii lub spóźnieniu partii"
        )
        self.adaptive.select()
        self.adaptive.pack(anchor="w", padx=18, pady=5)
        pair(
            ("loss", "Strata na przerwę [kg]", "0.5", 70),
            ("price", "Cena [j.p./kg]", "5", 70),
            ("mass", "Masa arkusza [kg]", "0", 70),
        )
        line(
            "Przerwanie obróbki powoduje dodatkową stratę. Dla arkuszy wpisz masę, aby uwzględnić ich odpad w kg. Przy wartości 0 powierzchnia pozostaje oddzielną miarą."
        )
        line("3. Wybór kompromisu", True)
        self.objective = ctk.CTkSegmentedButton(
            host, values=["Plan bazowy według STO", "Plan bazowy według kosztu"]
        )
        self.objective.set(
            "Plan bazowy według kosztu" if objective == "cost" else "Plan bazowy według STO"
        )
        self.objective.pack(anchor="w", padx=18, pady=4)
        pair(("weights", "Wagi STO, kosztu i odpadu (oddziel spacją)", "1 1 1", 130))
        if all(getattr(j, "sheet_area_pct", None) is not None for j in jobs):
            pair(
                (
                    "epsilon",
                    "MOpt-ε dla arkuszy. Dopuszczalny wzrost nominalnego STO [min]",
                    str(parent.epsilon_value()),
                    84,
                )
            )
        line(
            "Wynik 0 oznacza najlepszą ocenę znormalizowaną. Remisy rozstrzygają STO, koszt, odpad i czas zakończenia. Ocena dotyczy porównanych planów."
        )
        line("4. Zapas, dostawy i przezbrojenia", True)
        found = [
            n
            for n in ("bom.csv", "inventory.csv", "suppliers.csv", "setup_matrix.csv")
            if source.with_name(n).is_file()
        ]
        line(
            "Pliki przy zamówieniach — "
            + (", ".join(found) if found else "brak dodatkowych plików")
            + "."
        )
        line(
            "Każda oferta stanowi oddzielny wariant zakupu po wykorzystaniu zapasu. Po zamknięciu okna otwórz zapisane badanie, aby dokończyć obliczenia lub odtworzyć wynik."
        )
        self.run_btn = ctk.CTkButton(
            config,
            text="Zapisz i rozpocznij badanie",
            height=40,
            command=self.start,
            fg_color="#0f766e",
            hover_color="#115e59",
        )
        self.run_btn.pack(side="bottom", fill="x", padx=10, pady=8)
        host.pack(fill="both", expand=True)
        self._results()

    def _results(self):
        panel = self.panel
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=2, minsize=106)
        panel.grid_rowconfigure(4, weight=3, minsize=163)
        bar = ctk.CTkFrame(panel, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", pady=4)
        self.level = ctk.CTkOptionMenu(bar, values=["Ryzyko"], command=self.refresh, width=114)
        self.level.pack(side="left", padx=4)
        self.trial = _entry(bar, "1", 64)
        self.trial.pack(side="left", padx=5)
        for text, cmd in [
            ("Pokaż próbę", self.show_trial),
            ("Znajdź zakłócenie", self.find_event),
            ("Raport PDF", self.pdf),
            ("Eksport CSV", self.csv),
        ]:
            ctk.CTkButton(bar, text=text, command=cmd, width=104).pack(side="left", padx=4)
        self.trial_label = ctk.CTkLabel(bar, text="Wybierz badanie.")
        self.trial_label.pack(side="left", padx=6)
        frame = ttk.Frame(panel)
        frame.grid(row=1, column=0, sticky="nsew")
        cols = [
            "Wybór",
            "Wariant",
            "Metoda",
            "Reakcja",
            "STO",
            "P90 STO",
            "Koszt",
            "Odpad kg",
            "Strata kg",
            "Ocena",
            "Pareto",
            "Zakup",
            "Arkusz %",
            "Koniec",
            "Poza planem",
        ]
        self.tree = ttk.Treeview(
            frame, columns=cols, show="headings", selectmode="browse", height=7
        )
        for key, width in zip(
            cols, [56, 109, 134, 74, 63, 74, 70, 78, 78, 65, 58, 66, 85, 70, 120], strict=True
        ):
            self.tree.heading(key, text=key)
            self.tree.column(key, width=width, minwidth=width, anchor="center")
        sy = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        sx = ttk.Scrollbar(frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        sy.pack(side="right", fill="y")
        sx.pack(side="bottom", fill="x")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.show_trial())
        self.trial.bind("<Return>", lambda _: self.show_trial())
        self.info = ctk.CTkLabel(
            panel,
            anchor="w",
            justify="left",
            text="Wybierz wiersz, aby odtworzyć konkretną próbę.",
            wraplength=990,
        )
        self.info.grid(row=2, column=0, sticky="ew", pady=3)
        self.detail = ctk.CTkTextbox(panel, height=70, wrap="word")
        self.detail.grid(row=3, column=0, sticky="ew")
        self.chart = ctk.CTkFrame(panel, fg_color="white")
        self.chart.grid(row=4, column=0, sticky="nsew", pady=(6, 0))

    def config_values(self):
        vals = {k: e.get().strip().replace(",", ".") for k, e in self.fields.items()}
        return StudyConfig(
            trials=int(vals["trials"]),
            seed=int(vals["seed"]),
            probabilities=tuple(sorted(float(x) / 100 for x in vals["p"].split())),
            repair_min=float(vals["repair"]),
            horizon_min=float(vals["horizon"]),
            machine=int(vals["machine"]),
            loss_kg=float(vals["loss"]),
            price_kg=float(vals["price"]),
            sheet_mass_kg=float(vals["mass"]),
            epsilon_min=float(vals.get("epsilon", 10)),
            weights=tuple(map(float, vals["weights"].split())),
            objective="cost" if self.objective.get().endswith("kosztu") else "sto",
            adaptive=bool(self.adaptive.get()),
        )

    def error(self, exc):
        messagebox.showerror("Badanie Monte Carlo", str(exc), parent=self)

    def start(self):
        try:
            cfg = self.config_values()
            if component_sources_json(self.origin[1]) != self.sources:
                raise ValueError("Pliki zmieniły się. Ponownie wczytaj dane.")
            self.folder.mkdir(parents=True, exist_ok=True)
            path = filedialog.asksaveasfilename(
                parent=self,
                initialdir=self.folder,
                title="Nowy plik badania",
                initialfile=datetime.now().strftime("Badanie_%Y%m%d_%H%M%S.aoa"),
                defaultextension=".aoa",
                filetypes=[("Badanie AOA", "*.aoa")],
            )
            if not path:
                return
            if Path(path).exists():
                raise ValueError("Wybierz nową nazwę pliku lub użyj opcji wznowienia.")
            self.submit(Path(path), cfg)
        except Exception as exc:
            self.error(exc)

    def open_study(self):
        path = filedialog.askopenfilename(
            parent=self,
            initialdir=self.folder if self.folder.exists() else Path.home(),
            filetypes=[("Badanie AOA", "*.aoa")],
        )
        if path:
            self.submit(Path(path), None)

    def submit(self, path, cfg, example=None):
        self.example = example
        if self.example_button:
            self.example_button.configure(state="disabled")
        self.open_btn.configure(state="disabled")
        self.run_btn.configure(state="disabled")
        self.pause_btn.configure(state="normal", text="Wstrzymaj")
        self.status.configure(text="Przygotowanie planów i dostaw…")
        self.rows = []
        self.tree.delete(*self.tree.get_children())
        self.info.configure(text="")
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        if self.canvas:
            self.canvas.get_tk_widget().destroy()
            self.canvas = None
        self.control = control = SimulationControl()
        origin = self.origin

        def worker():
            if cfg:
                st = prepare_study(*origin, cfg, control=control)
                create_study(path, st)
            study = load_study(path)
            return study, run_study(path, control)

        self.future = self.pool.submit(worker)
        self.current_path = path
        self.tick = self.after(125, self.poll)

    def pause(self):
        if self.control.paused:
            self.control.resume()
            self.pause_btn.configure(text="Wstrzymaj")
        else:
            self.control.pause()
            self.pause_btn.configure(text="Wznów")

    def poll(self):
        self.tick = None
        if not self.future.done():
            n, total = self.control.progress
            state = (
                "Pauza"
                if self.control.paused
                else ("Wspólne kalendarze" if self.current_path.is_file() else "Plany początkowe")
            )
            self.status.configure(
                text=f"{state}   ·   {n} / {total}   ·   {self.current_path.name}"
            )
            self.tick = self.after(180, self.poll)
            return
        self.run_btn.configure(state="normal")
        if self.example_button:
            self.example_button.configure(state="normal")
        self.open_btn.configure(state="normal")
        self.pause_btn.configure(state="disabled", text="Wstrzymaj")
        try:
            self.study, self.rows = self.future.result()
            self.status.configure(
                text=f"{self.study.title}   ·   Próby z dysku {self.control.restored}   ·   {self.current_path.name}"
            )
            self.trial_label.configure(text=f"Próby 1–{self.study.config.trials}")
            self.trial.delete(0, "end")
            self.trial.insert(0, "1")
            self.choices = {f"p = {p * 100:g}%": p for p in self.study.config.probabilities}
            self.level.configure(values=list(self.choices))
            self.level.set(next(iter(self.choices)))
            self.tabs.set("Porównanie i Gantt")
            self.refresh()
            if self.example:
                _, supplier, method, probability, trial = self.example
                row = next(
                    (
                        i
                        for i, r in enumerate(self.rows)
                        if r["supplier"] == supplier
                        and r["method"] == method
                        and r["probability"] == probability
                        and r["adaptive"] == self.study.config.adaptive
                    ),
                    None,
                )
                if row is not None and trial <= self.study.config.trials:
                    self.level.set(f"p = {probability * 100:g}%")
                    self.trial.delete(0, "end")
                    self.trial.insert(0, str(trial))
                    self.refresh()
                    self.tree.selection_set(str(row))
                    self.tree.see(str(row))
        except Exception as exc:
            self.status.configure(text="Przerwano badanie.")
            self.error(exc)
        finally:
            self.future = None

    def refresh(self, *_):
        if not self.rows:
            return
        self.tree.delete(*self.tree.get_children())
        group = [
            (i, r)
            for i, r in enumerate(self.rows)
            if r["probability"] == self.choices[self.level.get()]
        ]
        for i, r in sorted(
            group,
            key=lambda x: (
                not x[1]["selected"],
                x[1]["score"] if x[1]["score"] is not None else 2,
                x[1]["supplier"],
            ),
        ):
            self.tree.insert(
                "",
                "end",
                iid=str(i),
                values=(
                    "✓" if r["selected"] else "",
                    r["supplier"],
                    label(r["method"]),
                    "dynamiczna" if r["adaptive"] else "stała",
                    *(num(r[k]) for k in ("sto", "p90", "cost", "waste", "loss", "score")),
                    "tak" if r["pareto"] else "—",
                    num(r["purchase"]),
                    num(r["sheet_pct"]),
                    num(r["end"]),
                    ", ".join(r["blocked"]) or "—",
                ),
            )
        self.tree.selection_set(self.tree.get_children()[0])

    def selected(self):
        trial = int(self.trial.get())
        if not 1 <= trial <= self.study.config.trials:
            raise ValueError(f"Wybierz próbę od 1 do {self.study.config.trials}.")
        return self.rows[int(self.tree.selection()[0])], trial

    def find_event(self):
        if not self.rows or not self.tree.selection():
            return
        try:
            row = self.rows[int(self.tree.selection()[0])]
            n = interesting_trial(self.current_path, self.study, row)
            self.trial.delete(0, "end")
            self.trial.insert(0, str(n))
            self.show_trial()
        except Exception as exc:
            self.error(exc)

    def show_trial(self):
        if not self.rows or not self.tree.selection():
            return
        try:
            r, trial = self.selected()
            plan = realization(
                self.study, r["variant"], r["method"], r["adaptive"], trial, r["probability"]
            )
            series = sorted(
                (
                    x
                    for x in self.rows
                    if all(x[k] == r[k] for k in ("variant", "method", "adaptive"))
                ),
                key=lambda x: x["probability"],
            )
            self.info.configure(
                text="Średnie STO według ryzyka   ·   "
                + "    |    ".join(
                    f"{100 * x['probability']:g}% → {num(x['sto'])} min" for x in series
                )
            )
            lines = [
                f"Próba {trial}   ·   "
                + " → ".join(plan["order"])
                + f"   ·   STO {num(plan['sto'])} min   ·   Koszt {num(plan['cost'])} j.p.   ·   Odpad {num(plan['waste'])} kg   ·   Strata awaryjna {num(plan['loss'])} kg",
                *notes(plan),
                *self.study.warnings,
            ]
            if r["adaptive"]:
                fixed = realization(
                    self.study, r["variant"], r["method"], False, trial, r["probability"]
                )
                lines.insert(
                    1,
                    f"Stała kolejność w tej próbie — STO {num(fixed['sto'])} min, koszt {num(fixed['cost'])} j.p., odpad {num(fixed['waste'])} kg.",
                )
                lines.insert(
                    2,
                    f"W całej serii po zmianach STO było niższe w {r['better']} próbach, wyższe w {r['worse']}. Średnia różnica {num(r['paired_sto'])} min.",
                )
            self.detail.configure(state="normal")
            self.detail.delete("1.0", "end")
            self.detail.insert("end", "\n".join(lines))
            self.detail.configure(state="disabled")
            if self.canvas:
                self.canvas.get_tk_widget().destroy()
            self.canvas = FigureCanvasTkAgg(
                trial_figure(plan, self.study.machines), master=self.chart
            )
            self.canvas.get_tk_widget().pack(fill="both", expand=True)
            self.canvas.draw_idle()
        except Exception as exc:
            self.error(exc)

    def pdf(self):
        if not self.rows or not self.tree.selection():
            return
        try:
            r, n = self.selected()
            filename = filedialog.asksaveasfilename(
                parent=self,
                filetypes=[("Raport PDF", "*.pdf")],
                defaultextension=".pdf",
                initialfile=f"Badanie_AOA_{n}.pdf",
            )
            if filename:
                report(filename, self.study, self.rows, r, n)
        except Exception as exc:
            self.error(exc)

    def csv(self):
        if not self.rows:
            return
        try:
            filename = filedialog.asksaveasfilename(
                parent=self,
                filetypes=[("Wyniki CSV", "*.csv")],
                defaultextension=".csv",
                initialfile="Porownanie_AOA.csv",
            )
            if filename:
                export_table(filename, self.rows)
        except Exception as exc:
            self.error(exc)

    def destroy(self):
        if self.tick:
            self.after_cancel(self.tick)
        if self.control:
            self.control.cancel()
        self.pool.shutdown(wait=False, cancel_futures=True)
        super().destroy()
