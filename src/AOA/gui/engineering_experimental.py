"""Opt-in controls and result inspection for the engineering workspace."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from AOA.core.engineering_components import component_queue_state
from AOA.core.esm_costs import OBJECTIVES, job_penalty, objective_value
from AOA.core.esm_project import (
    build_mopt_solution_tree,
    build_most_solution_tree,
    esm_tree_counts,
    load_esm_jobs,
)
from AOA.core.flowshop import flowshop_key
from AOA.gui.article_tree import build_article_tree_figure
from AOA.gui.engineering_charts import build_esm_gantt_grid_figure
from AOA.gui.engineering_exports import (
    METHOD_LABELS,
    comparison_rows,
    component_rows,
    format_result_description,
    operation_rows,
    write_csv,
)


def describe_context(source, machines, objective, epsilon):
    detail = f" · ε = {epsilon:g} min" if objective == "waste" else ""
    return f"{Path(source).name} · {machines} masz. · {OBJECTIVES[objective]}{detail}"


def import_error(path, error):
    message = str(error)
    match = re.search(r"Wiersz (\d+): (\w+)", message)
    if match:
        row, column = int(match[1]), match[2]
        try:
            with Path(path).open(encoding="utf-8-sig", newline="") as stream:
                record = next(
                    value for i, value in enumerate(csv.DictReader(stream), 2) if i == row
                )
            if column in record:
                return f"{message}\nKolumna: {column}. Wartość: {record[column]!r}."
        except (OSError, UnicodeError, csv.Error, StopIteration):
            pass
    return message


def ranking_note(result, leader):
    key, lead_key = flowshop_key(result), flowshop_key(leader)
    if result is leader:
        return "Najwyżej w rankingu"
    if key[0] != lead_key[0]:
        return f"Niezaplanowane: {key[0]} wobec {lead_key[0]} u lidera"
    sheets = result.get("waste_model") == "sheets"
    if sheets and (not result.get("within_sto_limit") or not leader.get("within_sto_limit")):
        limit = result.get("sto_limit_min")
        return (
            f"Przekroczenie limitu STO: {max(0, result['sto'] - limit):g} min"
            if limit is not None
            else "Brak wyznaczonego limitu STO"
        )
    delta = objective_value(result) - objective_value(leader)
    if round(delta, 9):
        return f"{delta:+g} względem lidera"
    for metric, title in (
        ("sto", "suma opóźnień")
        if sheets or result.get("objective") == "waste"
        else ("total_waste_kg", "odpad"),
        ("completion_total", "koniec produkcji"),
    ):
        if round(result.get(metric, 0) - leader.get(metric, 0), 9):
            return f"Remis celu · rozstrzyga {title}"
    return "Remis wszystkich kryteriów"


class ExperimentalEngineering:
    def __init__(self, page, header, source, exports):
        self.page = page
        self.enabled = ctk.BooleanVar(value=False)
        self.windows = []
        self.original_columns = page.result_tree.cget("displaycolumns")
        self.switch = ctk.CTkSwitch(
            header, text="Eksperymentalne", variable=self.enabled, command=self.toggle
        )
        self.switch.grid(row=2, column=1, padx=18, pady=(0, 10), sticky="e")
        self.context = ctk.StringVar()
        self.context_bar = ctk.CTkLabel(
            header, textvariable=self.context, anchor="w", wraplength=950
        )
        self.context_bar.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 10))
        self.browser_button = ctk.CTkButton(
            source, text="Biblioteka przykładów", command=self.browse
        )
        self.browser_button.grid(row=1, column=0, columnspan=3, sticky="w", padx=14, pady=6)
        self.package_button = ctk.CTkButton(
            exports,
            text="Pakiet wyników…",
            command=self.export_dialog,
            fg_color="transparent",
            border_width=1,
            border_color="#37536c",
        )
        self.package_button.grid(row=1, column=2, sticky="ew", padx=4, pady=4)
        self.job_notice = ctk.StringVar()
        self.job_label = ctk.CTkLabel(
            source, textvariable=self.job_notice, anchor="w", justify="left", wraplength=930
        )
        self.job_label.grid(row=10, column=0, columnspan=3, sticky="ew", padx=14, pady=4)
        self.highlighted_job = None
        for table in (page.component_tree, page.production_tree):
            table.tag_configure("experimental-job", background="#14505b")
            table.bind("<<TreeviewSelect>>", lambda e: self.select_job(e.widget), add="+")
        for variable in (
            page.path_var,
            page.machine_var,
            page.objective_var,
            page.epsilon_var,
            page.context_var,
            page.status_var,
            page.activity_var,
        ):
            variable.trace_add("write", self.refresh)
        self.toggle()

    def toggle(self):
        widgets = (self.context_bar, self.browser_button, self.package_button, self.job_label)
        if self.enabled.get():
            self.page.export_buttons[-1].grid_configure(columnspan=2)
            self.page.scenario_label.grid_remove()
            self.page.scenario_menu.grid_remove()
            for widget in widgets:
                widget.grid()
        else:
            for widget in widgets:
                widget.grid_remove()
            self.page.export_buttons[-1].grid_configure(columnspan=3)
            self.page.scenario_label.grid()
            self.page.scenario_menu.grid()
            for window in self.windows:
                if window.winfo_exists():
                    window.destroy()
            self.windows.clear()
            self.highlight(None)
            self.page.settings_panel.refresh()
        self.page._render_result_rows()
        self.refresh()
        if self.page.results:
            self.page._on_result_selected()

    def refresh(self, *_):
        page = self.page
        enabled = self.enabled.get()
        page.result_tree.configure(
            displaycolumns=("rank", "method", "value", "delta", "proof")
            if enabled
            else self.original_columns
        )
        if not enabled:
            return
        extra = [
            METHOD_LABELS[name]
            for name, widget in page.method_checkboxes.items()
            if name not in {"MT", "MO", "MZO", "MOPT"} and widget.cget("state") != "disabled"
        ]
        page.settings_panel.methods_note.configure(
            text="Rozszerzone · " + (", ".join(extra) or "brak")
        )
        epsilon = 10.0
        try:
            epsilon = page.epsilon_value()
        except ValueError:
            pass
        self.context.set(
            describe_context(
                page.path_var.get(), page.machine_var.get(), page.objective_code(), epsilon
            )
        )
        title = {"sto": "STO [min]", "cost": "Koszt [j.p.]", "waste": "Odpad [% arkusza]"}
        page.result_tree.heading("value", text=title[page.objective_code()])
        self.package_button.configure(state="normal" if page.results else "disabled")

    def update_result(self):
        self.highlight(self.highlighted_job)

    def watch(self, window, text):
        self.windows = [item for item in self.windows if item.winfo_exists()]
        self.windows.append(window)
        generation = self.page._generation
        window.engineering_generation = generation
        label = ctk.CTkLabel(window, text=text, anchor="w", wraplength=1050)
        if window.grid_slaves():
            columns, rows = window.grid_size()
            label.grid(row=rows, column=0, columnspan=columns, sticky="ew", padx=14, pady=5)
        else:
            label.pack(side="top", before=window.winfo_children()[0], fill="x", padx=14, pady=5)

        def check(*_):
            if self.page._generation != generation:
                label.configure(text=text + " · Wynik sprzed zmiany danych lub ustawień")
            else:
                label.configure(text=text)

        trace = self.page.status_var.trace_add("write", check)

        def detach(event):
            if event.widget is window:
                self.page.status_var.trace_remove("write", trace)

        window.bind("<Destroy>", detach, add="+")

    def result_details(self, result):
        counts = esm_tree_counts(result)
        lines = []
        if counts:
            lines.extend(
                (
                    f"Pierwszy blok z najlepszym wynikiem: {counts.get('pierwszy_blok_z_wynikiem') or '—'}"
                    f" · Bloki najlepszej ścieżki: {counts['bloki_najlepszej_sciezki']}.",
                    f"Drzewo: {counts['liscie']} bloków B · {counts['pelne_plany']} pełnych planów · "
                    f"{counts['odciete_galezie']} odcięć · {counts['etykiety_galezi']} etykiet Z. "
                    + counts["zakres_drzewa"],
                )
            )
        if counts:
            reason = result.get("search_stop_reason") or "zakończono przeszukiwanie"
            lines.append(f"Zakończenie wyszukiwania: {reason}.")
        if result.get("sto_limit_min") is not None:
            margin = result["sto_limit_min"] - result["sto"]
            lines.append(
                f"Arkusze: {result['sheets_used']} · Zapas do limitu STO: {margin:+g} min."
            )
        if result.get("risk_validation_summary", {}).get("available"):
            lines.append("P90 — niezależna weryfikacja. Gantt — harmonogram nominalny.")
        elif result.get("risk_summary", {}).get("available"):
            lines.append("P90 — seria oceny ryzyka. Gantt — harmonogram nominalny.")
        return lines

    def add_tree_inspector(self, window, plot, scroller, canvas, figure, resize, result, nodes):
        self.watch(window, self.context.get() + " · " + METHOD_LABELS[result["method"]])
        options = ctk.CTkFrame(window, fg_color="transparent")
        options.pack(fill="x", padx=12, pady=4)
        note = ctk.StringVar(value="Kliknij blok B lub etykietę Z, aby sprawdzić obliczenia.")
        ctk.CTkLabel(options, textvariable=note, justify="left", wraplength=940).pack(
            side="left", padx=6
        )
        by_id = {node.node_id: node for node in nodes}
        branches = {(node.parent_id, node.edge_label): node for node in nodes if node.parent_id}
        counts = esm_tree_counts(result)
        best = counts.get("pierwszy_blok_z_wynikiem")

        def find_block():
            patch = next(
                (
                    p
                    for ax in figure().axes
                    for p in ax.patches
                    if p.get_gid() == f"tree-block-{best}"
                ),
                None,
            )
            if patch is None:
                note.set("Ten blok jest w widoku „Całe drzewo”.")
                return
            resize(1)

            def focus():
                bbox = patch.get_window_extent()
                width, height = figure().bbox.size
                x = (bbox.x0 + bbox.x1) / 2
                y = height - (bbox.y0 + bbox.y1) / 2
                scroller.xview_moveto(max(0, (x - scroller.winfo_width() / 2) / width))
                scroller.yview_moveto(max(0, (y - scroller.winfo_height() / 2) / height))

            plot.after_idle(focus)
            note.set(by_id[best].details)

        if best:
            ctk.CTkButton(options, text=f"Przejdź do {best}", command=find_block).pack(side="right")

        def inspect(event):
            point = (event.x, canvas.figure.bbox.height - event.y)
            for axis in figure().axes:
                for patch in reversed(axis.patches):
                    gid = patch.get_gid() or ""
                    if not gid.startswith(
                        ("tree-block-", "tree-branch-")
                    ) or not patch.contains_point(point):
                        continue
                    if gid.startswith("tree-block-"):
                        note.set(by_id[gid.removeprefix("tree-block-")].details)
                        return
                    parent_id, label = gid.removeprefix("tree-branch-").split(":", 1)
                    node = branches.get((parent_id, label))
                    parent = by_id[parent_id]
                    if node:
                        reason = f"\n{node.cut_reason}" if node.cut_reason else ""
                        note.set(f"{label} → {node.node_id}\n{node.details}{reason}")
                    else:
                        calculations = parent.article_lines or (parent.details,)
                        if parent.article_lines:
                            calculations += tuple(
                                line
                                for line in parent.details.splitlines()
                                if line.startswith("Odcięto:")
                            )
                        note.set(f"{parent_id} → {label} · odcięcie\n" + "\n".join(calculations))
                    return

        plot.bind("<ButtonRelease-1>", inspect, add="+")

    def select_job(self, table):
        if self.enabled.get() and table.selection():
            self.highlight(table.set(table.selection()[0], "job"))

    def highlight(self, job):
        self.highlighted_job = job
        for table in (self.page.component_tree, self.page.production_tree):
            for iid in table.get_children():
                tags = tuple(tag for tag in table.item(iid, "tags") if tag != "experimental-job")
                if table.set(iid, "job") == job:
                    tags += ("experimental-job",)
                table.item(iid, tags=tags)
        if self.enabled.get():
            for window in self.windows:
                if (
                    window.winfo_exists()
                    and hasattr(window, "highlight_job")
                    and window.engineering_generation == self.page._generation
                ):
                    window.highlight_job(job)
        row = next(
            (r for r in component_queue_state(self.page.jobs).rows if r["job_id"] == job), None
        )
        if row:
            ready = (
                f"{row['ready_min']:g} min"
                if row["ready_min"] is not None
                else "brak dostawy zapewniającej komplet"
            )
            missing = (row["missing_components"] or "—").replace("|", " · ").replace(":", ": ")
            deliveries = sorted(
                {
                    part["available_at_min"]
                    for part in row["reservations"]
                    if part.get("available_at_min", 0) > 0
                }
            )
            delivery_note = (
                " · Dostawy: " + ", ".join(f"{time:g} min" for time in deliveries)
                if deliveries
                else ""
            )
            self.job_notice.set(f"{job} · Komplet: {ready} · Braki: {missing}{delivery_note}")
        else:
            self.job_notice.set("")

    def browse(self):
        window = ctk.CTkToplevel(self.page)
        window.title("Biblioteka przykładów")
        window.geometry("930x610")
        self.windows.append(window)
        search, group = ctk.StringVar(), ctk.StringVar(value="Wszystkie")
        filters = ctk.CTkFrame(window)
        filters.pack(fill="x", padx=12, pady=8)
        ctk.CTkEntry(filters, textvariable=search, placeholder_text="Szukaj przykładu").pack(
            side="left", fill="x", expand=True, padx=8, pady=8
        )
        groups = ("Wszystkie", "ART3", "Dylewski", "Dwie kolejki", "Co jeśli", "Pozostałe")
        ctk.CTkOptionMenu(filters, variable=group, values=list(groups)).pack(side="right", padx=8)
        listing = ctk.CTkFrame(window, fg_color="transparent")
        listing.pack(fill="both", expand=True, padx=12)
        table = ttk.Treeview(
            listing, columns=("name", "machines", "jobs"), show="headings", style="Esm.Treeview"
        )
        scroller = ttk.Scrollbar(listing, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=scroller.set)
        scroller.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        for column, title, width in (
            ("name", "Przykład", 590),
            ("machines", "Maszyny", 90),
            ("jobs", "Zlecenia", 90),
        ):
            table.heading(column, text=title)
            table.column(column, width=width, stretch=column == "name")
        preview = ctk.StringVar(value="Wybierz przykład, aby zobaczyć dane.")
        ctk.CTkLabel(window, textvariable=preview, wraplength=855, justify="left").pack(
            fill="x", padx=12, pady=8
        )
        scenarios = {str(i): item for i, item in enumerate(self.page.scenarios)}

        def filtered(*_):
            table.delete(*table.get_children())
            preview.set("Wybierz przykład, aby zobaczyć dane.")
            for iid, scenario in scenarios.items():
                family = next(
                    (
                        name
                        for name in groups[1:-1]
                        if scenario.label.casefold().startswith(name.casefold())
                    ),
                    "Pozostałe",
                )
                if (
                    group.get() in {"Wszystkie", family}
                    and search.get().strip().casefold()
                    in f"{scenario.label} {scenario.path.name}".casefold()
                ):
                    table.insert(
                        "",
                        "end",
                        iid=iid,
                        values=(scenario.label, scenario.machine_count, scenario.job_count),
                    )

        def inspect(_=None):
            if not table.selection():
                return
            scenario = scenarios[table.selection()[0]]
            try:
                jobs = load_esm_jobs(scenario.path)
                penalties = [
                    f"{j.job_id}: {job_penalty(j).rate_per_min:g} / {job_penalty(j).grace_min:g}"
                    for j in jobs
                ]
                parts = [
                    name
                    for name in ("bom.csv", "inventory.csv")
                    if scenario.path.with_name(name).is_file()
                ]
                preview.set(
                    f"{scenario.path.name} · Stawka [j.p./min] / tolerancja [min]\n"
                    + ", ".join(penalties)
                    + "\nPliki komponentów: "
                    + (", ".join(parts) or "—")
                )
            except (OSError, ValueError) as exc:
                preview.set(import_error(scenario.path, exc))

        def load(_=None):
            if table.selection():
                self.page.scenario_var.set(scenarios[table.selection()[0]].label)
                self.page.select_scenario(self.page.scenario_var.get())
                window.destroy()

        filtered()
        search.trace_add("write", filtered)
        group.trace_add("write", filtered)
        table.bind("<<TreeviewSelect>>", inspect)
        table.bind("<Double-1>", load)
        buttons = ctk.CTkFrame(window, fg_color="transparent")
        buttons.pack(pady=8)
        ctk.CTkButton(buttons, text="Wczytaj przykład", command=load).pack(side="left", padx=4)
        ctk.CTkButton(buttons, text="Własny CSV…", command=self.page.choose_file).pack(
            side="left", padx=4
        )

    def export_dialog(self):
        window = ctk.CTkToplevel(self.page)
        window.title("Pakiet wyników")
        window.geometry("430x330")
        self.windows.append(window)
        choices = {}
        for key, label in (
            ("comparison", "Porównanie metod CSV"),
            ("operations", "Operacje CSV"),
            ("components", "Komponenty CSV"),
            ("gantt", "Gantty PNG i SVG"),
            ("tree", "Drzewa MOpt i MOST PNG oraz SVG"),
        ):
            choices[key] = ctk.BooleanVar(value=True)
            ctk.CTkCheckBox(window, text=label, variable=choices[key]).pack(
                anchor="w", padx=16, pady=6
            )
        ctk.CTkLabel(window, text="Pakiet zawiera również ustawienia i opis źródeł.").pack(pady=8)

        def save():
            folder = filedialog.askdirectory(parent=window, mustexist=True)
            if folder:
                try:
                    destination = self.export_bundle(
                        Path(folder), {k for k, v in choices.items() if v.get()}
                    )
                    self.page.status_var.set(f"Zapisano pakiet: {destination}")
                    window.destroy()
                except (OSError, ValueError, RuntimeError) as exc:
                    messagebox.showerror("Pakiet wyników", str(exc), parent=window)

        ctk.CTkButton(window, text="Zapisz pakiet…", command=save).pack(pady=8)

    def export_bundle(self, folder, choices):
        context = self.page._current_result_context()
        results = self.page.results
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        with TemporaryDirectory(dir=folder, prefix=".esm-") as temporary:
            stage = Path(temporary) / f"esm_{stamp}"
            stage.mkdir()
            (stage / "ustawienia.json").write_text(
                json.dumps(asdict(context), ensure_ascii=False, indent=2), encoding="utf-8"
            )
            (stage / "opis.txt").write_text(
                "\n\n".join(format_result_description(result, context) for result in results),
                encoding="utf-8",
            )
            for key, rows in (
                ("comparison", comparison_rows),
                ("operations", operation_rows),
                ("components", component_rows),
            ):
                if key in choices and (values := rows(results, context)):
                    write_csv(stage / f"{key}.csv", values, source_path=context.source_path)
            figures = {}
            if "gantt" in choices:
                for i in range(0, len(results), 4):
                    figures[f"gantty_{i // 4 + 1}"] = build_esm_gantt_grid_figure(
                        results[i : i + 4], context_results=results
                    )
            if "tree" in choices:
                for result in results:
                    solution = result.get("flowshop_solution")
                    if solution is None:
                        continue
                    most = result["method"] == "MOST"
                    nodes = (
                        build_most_solution_tree(solution)
                        if most
                        else build_mopt_solution_tree(
                            list(solution.source_jobs),
                            n_machines=result["machine_count"],
                            solution=solution,
                        )
                    )
                    figures[f"drzewo_{result['method'].lower()}"] = build_article_tree_figure(
                        nodes, method="MOST" if most else "MOpt"
                    )
            for name, figure in figures.items():
                for extension in ("png", "svg"):
                    figure.savefig(stage / f"{name}.{extension}", dpi=120)
            return stage.rename(folder / stage.name)
