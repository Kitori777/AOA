"""Direct comparisons of bundled example settings, independent of the working plan."""

from tkinter import ttk

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from AOA.core.experiment_catalog import BY_FILE, EXPERIMENT_LABELS
from AOA.core.experiment_comparison import compare_example
from AOA.gui.study_report import draw_gantt, parameter


class ExperimentPreview(ctk.CTkToplevel):
    def __init__(self, parent, source):
        plans = compare_example(source)
        super().__init__(parent)
        self.plans = plans
        self.title(EXPERIMENT_LABELS[source.name])
        self.geometry(
            f"{min(1120, self.winfo_screenwidth() - 60)}x{min(720, self.winfo_screenheight() - 90)}"
        )
        self.minsize(800, 550)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)
        ctk.CTkLabel(
            self, text=EXPERIMENT_LABELS[source.name], font=("Segoe UI", 18, "bold"), anchor="w"
        ).grid(row=0, column=0, padx=16, pady=(12, 2), sticky="ew")
        ctk.CTkLabel(
            self, text=BY_FILE[source.name].hint, justify="left", wraplength=760, anchor="w"
        ).grid(row=1, column=0, padx=16, pady=(0, 8), sticky="ew")

        columns = [
            ("Wariant", 178, lambda r: r.caption),
            ("Kolejność", 212, lambda r: " → ".join(r.run["order"])),
            ("Start [min]", 85, lambda r: parameter(min(r.run["first"].values()))),
            ("Koniec [min]", 97, lambda r: parameter(r.run["end"])),
            ("STO [min]", 85, lambda r: parameter(r.run["sto"])),
        ]
        if any(r.purchase for r in plans):
            columns.extend(
                [
                    ("Zakup [j.p.]", 92, lambda r: parameter(r.purchase)),
                    ("Kary [j.p.]", 89, lambda r: parameter(r.run["penalty"])),
                ]
            )
        if any(r.purchase or r.run["cost"] != r.run["sto"] for r in plans):
            columns.append(("Koszt [j.p.]", 94, lambda r: parameter(r.run["cost"])))
        if any(r.setup for r in plans):
            columns.append(("Przezbrojenia [min]", 149, lambda r: parameter(r.setup)))
        if plans[0].run["sheet_pct"] is not None:
            columns.extend(
                [
                    ("Arkusze", 79, lambda r: r.run["sheets_used"]),
                    ("Odpad [% ark.]", 119, lambda r: parameter(r.run["sheet_pct"])),
                ]
            )
        elif any(r.run["waste"] for r in plans):
            columns.append(("Odpad [kg]", 95, lambda r: parameter(r.run["waste"])))
        table = self.table = ttk.Treeview(
            self,
            show="headings",
            style="Esm.Treeview",
            selectmode="browse",
            columns=[c[0] for c in columns],
            height=len(plans),
        )
        for title, width, _ in columns:
            table.heading(title, text=title)
            table.column(title, width=width, minwidth=width, anchor="center")
        for i, row in enumerate(plans):
            table.insert("", "end", iid=str(i), values=[f(row) for _, _, f in columns])
        table.grid(row=2, column=0, padx=16, sticky="ew")
        scroll = ttk.Scrollbar(self, orient="horizontal", command=table.xview)
        table.configure(xscrollcommand=scroll.set)
        scroll.grid(row=3, column=0, padx=16, sticky="ew")
        self.fig = Figure(figsize=(9, 3.8), dpi=96)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().grid(row=4, column=0, padx=16, pady=8, sticky="nsew")
        ctk.CTkLabel(
            self,
            text="Wybierz wiersz, aby zmienić wykres. Porównanie korzysta z danych przykładu i wspólnej skali czasu.",
            wraplength=760,
            anchor="w",
            justify="left",
        ).grid(row=5, column=0, padx=16, pady=(0, 8), sticky="ew")
        table.bind("<<TreeviewSelect>>", self.draw)
        table.selection_set("0")
        self.after(120, self.lift)

    def draw(self, event=None):
        if not self.table.selection():
            return
        selected = self.plans[int(self.table.selection()[0])]
        self.fig.clear()
        ax = self.fig.add_axes([0.065, 0.31, 0.91, 0.53])
        draw_gantt(ax, selected.run, selected.machines)
        ax.set_xlim(0, 1.025 * max(p.run["end"] for p in self.plans))
        ax.set_title(selected.caption, fontsize=11, pad=10)
        self.canvas.draw_idle()
