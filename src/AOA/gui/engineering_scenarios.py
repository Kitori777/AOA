"""Cause-driven what-if workspace for the existing engineering page."""

from __future__ import annotations

import csv
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime
from math import isfinite
from pathlib import Path
from queue import Empty, Queue
from tempfile import TemporaryDirectory
from threading import Event
from tkinter import filedialog, ttk

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

from AOA.config import DATA_DIR
from AOA.core.engineering_components import component_sources_json, component_status_label
from AOA.core.engineering_scenarios import (
    SCENARIO_KINDS,
    EngineeringScenario,
    EventInteractionComparison,
    MethodSweepComparison,
    ScenarioComparison,
    ScenarioEvent,
    build_cumulative_scenarios,
    build_scenario_presets,
    compare_engineering_scenario,
    compare_event_interactions,
    compare_methods_over_values,
    comparison_payload,
    interaction_payload,
    is_sensitivity_series,
    load_scenario_component_case,
    method_sweep_payload,
    run_scenario_suite,
    scenario_job_rows,
    scenario_metric_rows,
    scenario_operation_rows,
    sensitivity_transitions,
    teaching_experiments,
)
from AOA.core.esm_costs import OBJECTIVES
from AOA.core.esm_project import ESM_METHODS, load_esm_jobs
from AOA.gui.engineering_charts import COLORS, GANTT_METHOD_LABELS, _draw_gantt
from AOA.gui.engineering_exports import PROOF_LABELS

LEADER_METHOD_GROUPS = {
    "MT i MO": ("MT", "MO"),
    "MT, MO, MZO": ("MT", "MO", "MZO"),
    "5 metod deterministycznych": ("MT", "MO", "MZO", "ECO_WASTE", "COMPONENT_READY_EDD"),
}


def build_scenario_figure(
    comparison: ScenarioComparison, *, figure: Figure | None = None
) -> Figure:
    """Native Gantt primitives; changed costs and admissions are intentional."""
    if figure is None:
        figure = Figure(figsize=(13, 8.2), dpi=100, facecolor="#071019")
    else:
        figure.clear()
    colors = {
        j.job_id: COLORS[i % len(COLORS)]
        for i, j in enumerate(sorted(comparison.input_jobs, key=lambda j: j.job_id))
    }
    horizon = max(r["completion_total"] for r in comparison.results) or 1
    outage_only = all(event.kind == "machine_outage" for event in comparison.scenario.events)
    grid = figure.add_gridspec(2, 2)
    displayed = comparison.results[:2] if outage_only else comparison.results
    for i, result in enumerate(displayed):
        _draw_gantt(
            figure.add_subplot(grid[i // 2, i % 2]),
            result,
            result["scenario_label"],
            job_colors=colors,
            horizon=horizon,
            compact=True,
        )
    axis = figure.add_subplot(grid[1, :] if outage_only else grid[1, 1])
    axis.set_axis_off()
    lines = ["SKUTEK PRZESTOJU" if outage_only else "SKUTEK ZDARZENIA | NOWEGO PLANU", ""]
    for row in scenario_metric_rows(comparison):
        if row["metric"] in {
            "sto",
            "total_tardiness_cost",
            "sheet_waste_pct",
            "unscheduled_count",
            "completion_total",
        }:
            short = {
                "sto": "STO [min]",
                "total_tardiness_cost": "Koszt [j.p.]",
                "sheet_waste_pct": "Odpad [% ark.]",
                "unscheduled_count": "Poza planem [szt.]",
                "completion_total": "Koniec produkcji [min]",
            }[row["metric"]]
            change = f"{short}:  {row['event_delta']:+g}"
            lines.append(change if outage_only else f"{change}  |  {row['replan_delta']:+g}")
    lines.extend(["", "Sprawdź kompletność planu produkcji."])
    axis.text(
        0.03,
        0.95,
        "\n".join(lines),
        va="top",
        color="#e2e8f0",
        fontsize=9,
        linespacing=1.3,
        transform=axis.transAxes,
    )
    figure.suptitle(
        f"Co jeśli — {GANTT_METHOD_LABELS[comparison.method]} | {OBJECTIVES[comparison.objective]}",
        color="white",
        fontsize=14,
    )
    legend = [Patch(facecolor=color, label=job) for job, color in colors.items()]
    if comparison.unchanged_order.get("machine_outages"):
        legend.append(Patch(facecolor="#451a1a", edgecolor="#f87171", hatch="xx", label="Przestój"))
    figure.legend(
        handles=legend,
        loc="lower center",
        ncol=min(len(legend), 10),
        facecolor="#0f172a",
        labelcolor="white",
    )
    figure.subplots_adjust(left=0.04, right=0.98, bottom=0.14, top=0.77, wspace=0.15, hspace=1.15)
    return figure


def _table(parent, columns, *, height=8):
    frame = ctk.CTkFrame(parent, fg_color="transparent")
    frame.grid_columnconfigure(0, weight=1)
    frame.grid_rowconfigure(0, weight=1)
    tree = ttk.Treeview(
        frame, columns=[c[0] for c in columns], show="headings", height=height, style="Esm.Treeview"
    )
    for name, title, width in columns:
        tree.heading(name, text=title)
        tree.column(
            name,
            width=width,
            minwidth=70,
            anchor="w" if name in {"label", "name", "reason"} else "center",
        )
    tree.grid(row=0, column=0, sticky="nsew")
    vscroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    vscroll.grid(row=0, column=1, sticky="ns")
    hscroll = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
    hscroll.grid(row=1, column=0, sticky="ew")
    tree.configure(yscrollcommand=vscroll.set, xscrollcommand=hscroll.set)
    return frame, tree


def build_scenario_suite_figure(rows: list[dict], *, figure: Figure | None = None) -> Figure:
    """Only join points when they are values of the same controlled change."""
    if figure is None:
        figure = Figure(figsize=(13, 8), dpi=100, facecolor="#071019")
    else:
        figure.clear()
    successful = [(i, r["comparison"]) for i, r in enumerate(rows, 1) if r["status"] == "OK"]
    comparable = is_sensitivity_series([comparison for _, comparison in successful])
    if comparable:
        successful.sort(key=lambda item: item[1].scenario.events[0].value)
    xs = [c.scenario.events[0].value if comparable else i for i, c in successful]
    stages = (
        ("baseline", "Bazowy", "#94a3b8"),
        ("unchanged_order", "Zdarzenie, stara kolejność", "#f59e0b"),
        ("replanned", "Zdarzenie, nowy plan", "#22c55e"),
    )
    if successful and all(
        all(event.kind == "machine_outage" for event in c.scenario.events) for _, c in successful
    ):
        stages = (stages[0], ("unchanged_order", "Po przestoju", "#f59e0b"))
    metrics = (
        ("sto", "Suma opóźnień [min]"),
        ("completion_total", "Koniec produkcji [min]"),
        ("total_tardiness_cost", "Koszt opóźnień [j.p.]"),
        ("sheet_waste_pct", "Łączny odpad [% jednego arkusza]"),
        ("late_jobs", "Spóźnione zlecenia [szt.]"),
        ("unscheduled_count", "Niezaplanowane zlecenia [szt.]"),
    )
    for index, (key, title) in enumerate(metrics, 1):
        axis = figure.add_subplot(2, 3, index)
        axis.set_facecolor("#0f172a")
        axis.tick_params(colors="#cbd5e1", labelsize=8)
        axis.set_title(title, color="#e2e8f0", fontsize=11)
        axis.set_xlabel(
            SCENARIO_KINDS[successful[0][1].scenario.events[0].kind].unit
            if comparable
            else "Numer wiersza w przeglądzie przyczyn",
            color="#cbd5e1",
            fontsize=9,
        )
        axis.grid(alpha=0.18)
        any_values = False
        for name, label, color in stages:
            points = [
                (x, getattr(c, name)[key])
                for x, (_, c) in zip(xs, successful, strict=True)
                if key in getattr(c, name)
            ]
            if points:
                any_values = True
                axis.plot(
                    [p[0] for p in points],
                    [p[1] for p in points],
                    color=color,
                    marker="o",
                    markersize=4,
                    linewidth=1.4,
                    linestyle="-" if comparable else "None",
                    label=label,
                )
        if not any_values:
            axis.text(
                0.5,
                0.5,
                "Brak wyników dla wskaźnika",
                ha="center",
                color="#94a3b8",
                transform=axis.transAxes,
            )
        largest = max(
            (getattr(c, name).get(key, 0) for _, c in successful for name, _, _ in stages),
            default=0,
        )
        axis.set_ylim(0, max(1, largest * 1.08))
        if key in {"unscheduled_count", "late_jobs"}:
            axis.yaxis.set_major_locator(MaxNLocator(integer=True))
            axis.set_ylim(0, max(1, largest + 1))
        if xs and len(xs) <= 21:
            axis.set_xticks(xs)
    title = "Skutki różnych przyczyn - osobne próby"
    if comparable:
        event = successful[0][1].scenario.events[0]
        target = (
            f"M{event.machine}, od {event.start_min:g} min"
            if event.start_min is not None
            else event.target
        )
        title = f"Wrażliwość - {SCENARIO_KINDS[event.kind].label} | {target}"
    figure.suptitle(
        title,
        color="white",
        fontsize=15,
    )
    figure.legend(
        handles=[Patch(facecolor=color, label=label) for _, label, color in stages],
        loc="lower center",
        ncol=3,
        labelcolor="white",
        facecolor="#0f172a",
    )
    figure.subplots_adjust(left=0.055, right=0.98, bottom=0.20, top=0.84, wspace=0.2, hspace=0.65)
    return figure


def _text(widget, text):
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", text)
    widget.configure(state="disabled")


def build_method_leader_figure(
    result: MethodSweepComparison, *, figure: Figure | None = None
) -> Figure:
    if figure is None:
        figure = Figure(figsize=(13, 8), dpi=100, facecolor="#071019")
    else:
        figure.clear()
    objective_key = {"sto": "sto", "cost": "total_tardiness_cost", "waste": "sheet_waste_pct"}[
        result.objective
    ]
    metrics = [
        (objective_key, OBJECTIVES[result.objective]),
        ("sto", "Suma opóźnień [min]"),
        ("sheet_waste_pct", "Odpad [% jednego arkusza]"),
        ("unscheduled_count", "Poza planem [szt.]"),
    ]
    if objective_key == "sto":
        metrics[1] = ("total_tardiness_cost", "Koszt opóźnień [j.p.]")
    elif objective_key == "sheet_waste_pct":
        metrics[2] = ("total_tardiness_cost", "Koszt opóźnień [j.p.]")
    lookup = {
        (r["value"], r["method"]): r["comparison"].replanned
        for r in result.rows
        if r["status"] == "OK"
    }
    methods = [*result.methods, *(["MOPT"] if any(r.get("reference") for r in result.rows) else [])]
    colors = {method: COLORS[i % len(COLORS)] for i, method in enumerate(result.methods)}
    colors["MOPT"] = "#e2e8f0"
    extra_legend = ([], [])
    for index, (key, label) in enumerate(metrics, 1):
        axis = figure.add_subplot(2, 2, index)
        axis.set_facecolor("#0f172a")
        axis.tick_params(colors="#cbd5e1", labelsize=8)
        axis.set_title(label, color="white", fontsize=11)
        axis.set_xlabel(SCENARIO_KINDS[result.event.kind].unit, color="#cbd5e1", fontsize=9)
        maximum = 0.0
        show_sto_limit = result.objective == "waste" and key == "sto"
        excluded_marker = None
        for method in methods:
            values = []
            excluded = []
            for value in result.values:
                plan = lookup.get((value, method), {})
                if (
                    show_sto_limit
                    and plan.get("within_sto_limit") is False
                    and not plan.get("unscheduled_count")
                ):
                    excluded.append((value, plan[key]))
                valid = key in plan
                if key != "unscheduled_count":
                    valid = (
                        valid
                        and not plan.get("unscheduled_count")
                        and plan.get("within_sto_limit") is not False
                    )
                number = plan[key] if valid else float("nan")
                if valid:
                    maximum = max(maximum, number)
                values.append(number)
            axis.plot(
                result.values,
                values,
                color=colors[method],
                marker="o",
                markersize=4,
                linestyle="--" if method == "MOPT" else "-",
                linewidth=1.6,
                label="MOpt — odniesienie" if method == "MOPT" else GANTT_METHOD_LABELS[method],
            )
            if excluded:
                xs, ys = zip(*excluded, strict=True)
                maximum = max(maximum, *ys)
                excluded_marker = axis.scatter(xs, ys, marker="x", s=28, color=colors[method])
        if show_sto_limit:
            limits = {
                value: plan["sto_limit_min"]
                for (value, _), plan in lookup.items()
                if plan.get("sto_limit_min") is not None
            }
            if limits:
                maximum = max(maximum, *limits.values())
                (limit_line,) = axis.plot(
                    result.values,
                    [limits.get(value, float("nan")) for value in result.values],
                    color="#94a3b8",
                    linestyle=":",
                    linewidth=1.5,
                )
                extra_legend[0].append(limit_line)
                extra_legend[1].append("Limit STO")
            if excluded_marker is not None:
                extra_legend[0].append(excluded_marker)
                extra_legend[1].append("Poza limitem STO")
        axis.set_ylim(0, max(1, maximum * 1.1))
        values = result.values
        if len(values) > 1 and (values[-1] - values[0]) / 35 > min(
            b - a for a, b in zip(values, values[1:], strict=False)
        ):
            axis.xaxis.set_major_locator(MaxNLocator(nbins=9))
        else:
            axis.set_xticks(values)
        axis.grid(alpha=0.18)
        if key == "unscheduled_count":
            axis.yaxis.set_major_locator(MaxNLocator(integer=True))
    figure.suptitle(
        f"Zmiana lidera heurystyk | {SCENARIO_KINDS[result.event.kind].label} | {result.event.target}",
        color="white",
        fontsize=14,
    )
    handles, labels = figure.axes[0].get_legend_handles_labels()
    figure.legend(
        handles + extra_legend[0],
        labels + extra_legend[1],
        loc="lower center",
        ncol=min(6, len(methods) + len(extra_legend[0])),
        facecolor="#0f172a",
        labelcolor="white",
        fontsize=9,
    )
    figure.subplots_adjust(left=0.055, right=0.98, bottom=0.20, top=0.84, wspace=0.2, hspace=0.65)
    return figure


def _number(value):
    return "—" if value is None else f"{value:g}" if isinstance(value, (float, int)) else str(value)


def _transition(before, after):
    return _number(before) if before == after else f"{_number(before)} → {_number(after)}"


def _segment_text(segments):
    return "; ".join(f"{start:g}–{end:g}" for start, end in segments) or "–"


def _parameter_values(text):
    # A semicolon makes decimal commas unambiguous, while existing comma lists still work.
    separator = ";" if ";" in text else ","
    try:
        values = [float(value.strip().replace(",", ".")) for value in text.split(separator)]
    except ValueError:
        raise ValueError("Podaj wartości np. 0.5, 1, 2 albo 0,5; 1; 2.") from None
    if not 1 <= len(values) <= 20 or not all(isfinite(value) for value in values):
        raise ValueError("Podaj od 1 do 20 skończonych wartości.")
    return sorted(set(values))


class EngineeringScenariosWindow(ctk.CTkToplevel):
    def __init__(
        self,
        parent,
        jobs,
        *,
        n_machines,
        time_mode,
        objective,
        epsilon_min,
        component_case=None,
        source_label="",
        teaching_key="",
        experimental=False,
    ):
        super().__init__(parent)
        self.title("Praca inżynierska — Co jeśli i dlaczego")
        scale = self._get_window_scaling()
        width = min(1420, max(1000, int(self.winfo_screenwidth() / scale) - 70))
        height = min(980, max(580, int(self.winfo_screenheight() / scale) - 80))
        self.geometry(f"{width}x{height}")
        self.minsize(1000, 580)
        self.jobs = tuple(jobs)
        self.component_case = component_case
        self.n_machines = n_machines
        self.time_mode = time_mode
        self.teaching_key = teaching_key
        self.experimental = experimental
        self.teaching_windows: dict[str, EngineeringScenariosWindow] = {}
        self.study_result: EventInteractionComparison | MethodSweepComparison | None = None
        self.presets = {s.name: s for s in build_scenario_presets(jobs, component_case)}
        self.events: list[ScenarioEvent] = []
        self.comparison: ScenarioComparison | None = None
        self.suite_rows: list[dict] = []
        self.figure = None
        self.canvas = None
        self.toolbar = None
        self.series_figure = None
        self.series_canvas = None
        self.series_toolbar = None
        self._chart_layout_timer = None
        self._series_layout_timer = None
        self.future = None
        self._poll_timer = None
        self._closed = False
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="esm-whatif")
        self._cancel = Event()
        self._progress: Queue[str] = Queue()
        self._controls = []
        self.method_var = ctk.StringVar(value="MT")
        self.objective_var = ctk.StringVar(value=OBJECTIVES[objective])
        self.epsilon_var = ctk.StringVar(value=f"{epsilon_min:g}")
        self.preset_var = ctk.StringVar(value=next(iter(self.presets)))
        self.kind_var = ctk.StringVar(value=SCENARIO_KINDS["deadline_shift"].label)
        self.target_var = ctk.StringVar(value=jobs[0].job_id)
        self.machine_var = ctk.StringVar(value="Wszystkie etapy")
        self.outage_start_var = ctk.StringVar(value="0")
        self.value_var = ctk.StringVar(value="30")
        self.value_label_var = ctk.StringVar()
        self.cause_var = ctk.StringVar(value="Klient wydłużył termin realizacji.")
        self.sweep_var = ctk.StringVar(value="-10, 0, 10, 20, 30")
        self.description_var = ctk.StringVar()
        self.status_var = ctk.StringVar(value="Wybierz gotową przyczynę lub zbuduj własny wariant.")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        header = ctk.CTkFrame(self, fg_color="#0f1d2b")
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text="Co jeśli i dlaczego", font=("Segoe UI", 22, "bold")).grid(
            row=0, column=0, sticky="w", padx=14, pady=(8, 0)
        )
        ctk.CTkLabel(
            header,
            text=f"Kopia danych: {source_label} | {len(jobs)} {'zlecenie' if len(jobs) == 1 else 'zlecenia' if 2 <= len(jobs) <= 4 else 'zleceń'} | {n_machines} {'maszyna' if n_machines == 1 else 'maszyny' if 2 <= n_machines <= 4 else 'maszyn'} | analiza przed produkcją",
            anchor="w",
            text_color="#94a3b8",
        ).grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 8))
        self.collapse_button = ctk.CTkButton(
            header, text="Zwiń ustawienia", command=self.toggle_controls, width=150
        )
        self.collapse_button.grid(row=0, column=1, rowspan=2, padx=12)
        self._build_controls()
        self.tabs = ctk.CTkTabview(self)
        self.tabs.grid(row=2, column=0, sticky="nsew", padx=10, pady=2)
        for name in (
            "Porównanie",
            "Zlecenia i komponenty",
            "Operacje",
            "Gantty",
            "Przegląd przyczyn",
            "Wrażliwość",
            "Eksperymenty",
        ):
            tab = self.tabs.add(name)
            tab.grid_columnconfigure(0, weight=1)
            tab.grid_rowconfigure(0, weight=1)
        self._build_results()
        self._build_details()
        self._build_operations()
        self._build_suite()
        self._build_study()
        chart = self.tabs.tab("Gantty")
        chart.grid_rowconfigure(1, weight=1)
        chart.grid_rowconfigure(0, weight=0)
        self.chart_toolbar = ctk.CTkFrame(chart, fg_color="transparent")
        self.chart_toolbar.grid(row=0, column=0, sticky="ew")
        self.chart_body = ctk.CTkFrame(chart, fg_color="#071019")
        self.chart_body.grid(row=1, column=0, sticky="nsew")
        self.chart_body.grid_columnconfigure(0, weight=1)
        self.chart_body.grid_rowconfigure(0, weight=1)
        series = self.tabs.tab("Wrażliwość")
        series.grid_rowconfigure(0, weight=0)
        series.grid_rowconfigure(1, weight=1)
        self.series_toolbar_frame = ctk.CTkFrame(series, fg_color="transparent")
        self.series_toolbar_frame.grid(row=0, column=0, sticky="ew")
        self.series_body = ctk.CTkFrame(series, fg_color="#071019")
        self.series_body.grid(row=1, column=0, sticky="nsew")
        self.series_body.grid_rowconfigure(0, weight=1)
        self.series_body.grid_columnconfigure(0, weight=1)
        self.transitions_var = ctk.StringVar(
            value="Uruchom serię prób, aby zobaczyć wykresy zmian wskaźników."
        )
        ctk.CTkLabel(
            series, textvariable=self.transitions_var, wraplength=1240, justify="left", anchor="w"
        ).grid(row=2, column=0, sticky="ew", padx=8, pady=6)
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=3, column=0, sticky="ew", padx=14, pady=8)
        footer.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            footer, textvariable=self.status_var, anchor="w", justify="left", wraplength=1030
        ).grid(row=0, column=0, sticky="ew")
        self.cancel_button = ctk.CTkButton(
            footer, text="Zatrzymaj serię", width=130, command=self._cancel.set, state="disabled"
        )
        self.cancel_button.grid(row=0, column=1, padx=6)
        self.export_button = ctk.CTkButton(
            footer,
            text="Zapisz porównanie",
            width=150,
            command=self.export_bundle,
            state="disabled",
        )
        self.export_button.grid(row=0, column=2, padx=6)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.select_preset(self.preset_var.get())
        self._selection_traces = [
            (var, var.trace_add("write", lambda *_args: self._invalidate()))
            for var in (
                self.method_var,
                self.objective_var,
                self.epsilon_var,
                self.kind_var,
                self.target_var,
                self.value_var,
                self.cause_var,
                self.machine_var,
                self.outage_start_var,
            )
        ]
        self.lift()

    def _track(self, widget):
        self._controls.append(widget)
        return widget

    def _build_controls(self):
        card = ctk.CTkFrame(self)
        self.controls_card = card
        card.grid(row=1, column=0, sticky="ew", padx=12, pady=4)
        card.grid_columnconfigure(1, weight=2)
        card.grid_columnconfigure(3, weight=2)
        ctk.CTkLabel(card, text="Algorytm").grid(row=0, column=0, padx=8, pady=5)
        self._track(
            ctk.CTkOptionMenu(
                card, values=list(ESM_METHODS), variable=self.method_var, command=self._invalidate
            )
        ).grid(row=0, column=1, sticky="ew", padx=5)
        ctk.CTkLabel(card, text="Kryterium").grid(row=0, column=2, padx=8)
        self._track(
            ctk.CTkOptionMenu(
                card,
                values=list(OBJECTIVES.values()),
                variable=self.objective_var,
                command=self._invalidate,
            )
        ).grid(row=0, column=3, sticky="ew", padx=5)
        ctk.CTkLabel(card, text="ε [min]").grid(row=0, column=4, padx=8)
        self._track(ctk.CTkEntry(card, textvariable=self.epsilon_var, width=70)).grid(
            row=0, column=5, padx=5
        )
        ctk.CTkLabel(card, text="Gotowy przypadek").grid(row=1, column=0, padx=8, pady=5)
        self._track(
            ctk.CTkOptionMenu(
                card,
                variable=self.preset_var,
                values=list(self.presets),
                command=self.select_preset,
            )
        ).grid(row=1, column=1, columnspan=3, sticky="ew", padx=5)
        self._track(
            ctk.CTkButton(
                card,
                text="Wczytaj przypadek",
                command=lambda: self.select_preset(self.preset_var.get()),
            )
        ).grid(row=1, column=4, columnspan=2, padx=5)
        ctk.CTkLabel(card, text="Zdarzenie").grid(row=2, column=0, padx=8, pady=5)
        self._track(
            ctk.CTkOptionMenu(
                card,
                variable=self.kind_var,
                values=[k.label for k in SCENARIO_KINDS.values()],
                command=self._kind_changed,
            )
        ).grid(row=2, column=1, sticky="ew", padx=5)
        self.target_label = ctk.CTkLabel(card, text="Dotyczy")
        self.target_label.grid(row=2, column=2, padx=8)
        self.target_menu = self._track(
            ctk.CTkOptionMenu(card, variable=self.target_var, values=[j.job_id for j in self.jobs])
        )
        self.target_menu.grid(row=2, column=3, sticky="ew", padx=5)
        self.outage_start_entry = self._track(
            ctk.CTkEntry(card, textvariable=self.outage_start_var)
        )
        self.outage_start_entry.grid(row=2, column=3, sticky="ew", padx=5)
        self.outage_start_entry.grid_remove()
        value_frame = ctk.CTkFrame(card, fg_color="transparent")
        value_frame.grid(row=2, column=4, padx=5)
        ctk.CTkLabel(value_frame, textvariable=self.value_label_var).pack()
        self.value_entry = self._track(
            ctk.CTkEntry(value_frame, textvariable=self.value_var, width=90)
        )
        self.value_entry.pack()
        self.machine_menu = self._track(
            ctk.CTkOptionMenu(
                card,
                variable=self.machine_var,
                values=["Wszystkie etapy", *(f"M{i}" for i in range(1, self.n_machines + 1))],
            )
        )
        self.machine_menu.grid(row=2, column=5, padx=5)
        ctk.CTkLabel(
            card,
            textvariable=self.description_var,
            text_color="#94a3b8",
            justify="left",
            anchor="w",
            wraplength=1200,
        ).grid(row=3, column=0, columnspan=6, sticky="ew", padx=12, pady=3)
        ctk.CTkLabel(card, text="Przyczyna").grid(row=4, column=0, padx=8)
        self._track(ctk.CTkEntry(card, textvariable=self.cause_var)).grid(
            row=4, column=1, columnspan=3, sticky="ew", padx=5
        )
        self._track(ctk.CTkButton(card, text="Użyj tylko tego", command=self.replace_event)).grid(
            row=4, column=4, padx=5, pady=3
        )
        self._track(ctk.CTkButton(card, text="Dodaj do wariantu", command=self.add_event)).grid(
            row=4, column=5, padx=5
        )
        self.events_var = ctk.StringVar()
        if self.experimental:
            self._build_experimental_controls(card)
            return
        ctk.CTkLabel(
            card, textvariable=self.events_var, anchor="w", justify="left", wraplength=1170
        ).grid(row=5, column=0, columnspan=5, sticky="ew", padx=12, pady=3)
        self._track(ctk.CTkButton(card, text="Usuń ostatnie", command=self.remove_event)).grid(
            row=5, column=5, padx=5
        )
        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=6, column=0, columnspan=6, sticky="ew", padx=6, pady=6)
        for i, (label, callback) in enumerate(
            (
                ("Oblicz wariant", self.run_one),
                ("Wszystkie przyczyny", self.run_all),
                ("Porównaj algorytmy", self.run_methods),
            )
        ):
            self._track(
                ctk.CTkButton(
                    actions,
                    text=label,
                    command=callback,
                    fg_color="#0f766e" if i == 0 else "#155e75",
                )
            ).pack(side="left", padx=5)
        self._track(ctk.CTkButton(actions, text="Rozłóż przyczyny", command=self.run_steps)).pack(
            side="left", padx=5
        )
        self._track(ctk.CTkEntry(actions, textvariable=self.sweep_var, width=180)).pack(
            side="left", padx=5
        )
        self._track(
            ctk.CTkButton(actions, text="Wrażliwość na wartości", command=self.run_sweep)
        ).pack(side="left", padx=5)

    def _build_experimental_controls(self, card):
        events = ctk.CTkFrame(card, fg_color="transparent")
        events.grid(row=5, column=0, columnspan=6, sticky="ew", padx=8, pady=4)
        events.grid_columnconfigure(0, weight=1)
        self.events_tree = ttk.Treeview(events, columns=("event", "target", "value"), show="headings", height=3)
        for column, title, width in (("event", "Zdarzenie", 260), ("target", "Dotyczy", 150), ("value", "Wartość", 120)):
            self.events_tree.heading(column, text=title)
            self.events_tree.column(column, width=width)
        self.events_tree.grid(row=0, column=0, rowspan=3, sticky="nsew")
        scroller = ttk.Scrollbar(events, orient="vertical", command=self.events_tree.yview)
        self.events_tree.configure(yscrollcommand=scroller.set)
        scroller.grid(row=0, column=1, rowspan=3, sticky="ns")
        self.events_tree.bind("<<TreeviewSelect>>", self._edit_selected_event)
        for row, (label, action) in enumerate((
            ("Zapisz w zaznaczonym", self._save_selected_event),
            ("Usuń zaznaczone", self._remove_selected_event),
        )):
            self._track(ctk.CTkButton(events, text=label, command=action)).grid(
                row=row, column=2, sticky="ew", padx=6, pady=3
            )
        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.grid(row=6, column=0, columnspan=6, sticky="ew", padx=8, pady=6)
        self._track(ctk.CTkButton(actions, text="Oblicz wariant", command=self.run_one, fg_color="#0f766e")).pack(side="left", padx=5)
        advanced = ctk.CTkFrame(card, fg_color="transparent")
        advanced.grid(row=7, column=0, columnspan=6, sticky="ew", padx=8, pady=6)
        advanced.grid_remove()
        def toggle():
            if advanced.winfo_manager():
                advanced.grid_remove()
            else:
                advanced.grid()
        ctk.CTkButton(actions, text="Analizy zaawansowane", command=toggle).pack(side="left", padx=5)
        for label, callback in (
            ("Wszystkie przyczyny", self.run_all), ("Porównaj algorytmy", self.run_methods),
            ("Rozłóż przyczyny", self.run_steps), ("Eksperymenty", lambda: self.tabs.set("Eksperymenty")),
        ):
            self._track(ctk.CTkButton(advanced, text=label, command=callback)).pack(side="left", padx=4)
        self._track(ctk.CTkEntry(advanced, textvariable=self.sweep_var, width=135)).pack(side="left", padx=4)
        self._track(ctk.CTkButton(advanced, text="Wrażliwość", command=self.run_sweep)).pack(side="left", padx=4)

    def _edit_selected_event(self, _event=None):
        if self.future is None and self.events_tree.selection():
            self._load_event_form(self.events[int(self.events_tree.selection()[0])])

    def _save_selected_event(self):
        if self.events_tree.selection():
            try:
                self.events[int(self.events_tree.selection()[0])] = self._event_from_form()
                self._events_changed()
            except ValueError as exc:
                self.status_var.set(str(exc))

    def _remove_selected_event(self):
        if self.events_tree.selection():
            del self.events[int(self.events_tree.selection()[0])]
            self._events_changed()

    def _kind(self):
        return next(k for k, spec in SCENARIO_KINDS.items() if spec.label == self.kind_var.get())

    def _kind_changed(self, _value=None):
        kind = self._kind()
        spec = SCENARIO_KINDS[kind]
        self.cause_var.set("")
        self.value_label_var.set("Czas przestoju [min]" if kind == "machine_outage" else "Wartość")
        self.value_var.set(f"{spec.default:g}")
        self.value_entry.configure(state="disabled" if kind == "block_job" else "normal")
        self.description_var.set(f"{spec.unit} — {spec.description}")
        if kind.startswith("lot_"):
            targets = (
                self.component_case.inventory["lot_id"].astype(str).drop_duplicates().tolist()
                if self.component_case is not None
                else []
            ) or ["Brak partii magazynowych"]
        elif kind == "epsilon_shift":
            targets = ["*"]
        else:
            targets = ["*", *(j.job_id for j in self.jobs)]
        self.target_menu.configure(values=targets)
        if self.target_var.get() not in targets:
            self.target_var.set(targets[0])
        is_outage = kind == "machine_outage"
        self.target_label.configure(text="Początek [min]" if is_outage else "Dotyczy")
        if is_outage:
            self.target_menu.grid_remove()
            self.outage_start_entry.grid()
            self.outage_start_var.set("0")
        else:
            self.outage_start_entry.grid_remove()
            self.target_menu.grid()
        self.machine_var.set("M1" if is_outage else "Wszystkie etapy")
        self.machine_menu.configure(
            values=[f"M{i}" for i in range(1, self.n_machines + 1)]
            if is_outage
            else ["Wszystkie etapy", *(f"M{i}" for i in range(1, self.n_machines + 1))],
            state="normal"
            if kind in {"processing_factor", "setup_shift", "machine_outage"}
            else "disabled",
        )
        self.sweep_var.set(
            "0.5, 0.75, 1, 1.25, 1.5"
            if kind in {"processing_factor", "rate_factor", "lot_quantity"}
            else "15, 30, 60, 120"
            if is_outage
            else "0, 5, 10, 20, 30"
        )

    def select_preset(self, name):
        preset = self.presets.get(name)
        if preset is None:
            self.status_var.set("Wybierz gotowy przypadek z listy.")
            return
        self.events = list(preset.events)
        self._load_event_form(self.events[-1])
        self._events_changed()

    def _load_event_form(self, event):
        self.kind_var.set(SCENARIO_KINDS[event.kind].label)
        self._kind_changed()
        self.target_var.set(event.target)
        self.value_var.set(str(event.value))
        self.cause_var.set(event.cause)
        self.machine_var.set(f"M{event.machine}" if event.machine else "Wszystkie etapy")
        if event.start_min is not None:
            self.outage_start_var.set(str(event.start_min))

    def _event_from_form(self):
        try:
            value = float(self.value_var.get().strip().replace(",", "."))
        except ValueError:
            raise ValueError("Podaj liczbę w polu wartości zdarzenia.") from None
        machine = self.machine_var.get()
        kind = self._kind()
        if kind.startswith("lot_") and self.target_var.get() == "Brak partii magazynowych":
            raise ValueError("Wczytaj BOM i magazyn zawierający partie, aby zmienić dostawę.")
        start_min = None
        if kind == "machine_outage":
            try:
                start_min = float(self.outage_start_var.get().strip().replace(",", "."))
            except ValueError:
                raise ValueError("Podaj początek przestoju w minutach od startu planu.") from None
        return ScenarioEvent(
            kind,
            "" if kind == "machine_outage" else self.target_var.get(),
            value,
            int(machine[1:])
            if machine.startswith("M")
            and kind in {"processing_factor", "setup_shift", "machine_outage"}
            else None,
            self.cause_var.get().strip(),
            start_min=start_min,
        )

    def replace_event(self):
        try:
            self.events = [self._event_from_form()]
            self._events_changed()
        except ValueError as exc:
            self.status_var.set(str(exc))

    def add_event(self):
        try:
            if len(self.events) >= 20:
                raise ValueError("Jeden wariant może obejmować najwyżej 20 zdarzeń.")
            self.events.append(self._event_from_form())
            self._events_changed()
        except ValueError as exc:
            self.status_var.set(str(exc))

    def remove_event(self):
        if self.events:
            self.events.pop()
            if self.events:
                self._load_event_form(self.events[-1])
            self._events_changed()

    def _events_changed(self):
        if self.experimental:
            self.events_tree.delete(*self.events_tree.get_children())
            for index, event in enumerate(self.events):
                target = f"M{event.machine}" if event.start_min is not None else event.target
                value = (
                    f"od {event.start_min:g} min, przez {event.value:g} min"
                    if event.start_min is not None else f"{event.value:g}"
                )
                self.events_tree.insert("", "end", iid=str(index), values=(
                    SCENARIO_KINDS[event.kind].label, target, value,
                ))
        summary = [
            f"{i}. {SCENARIO_KINDS[e.kind].label}: "
            + (
                f"M{e.machine}, od {e.start_min:g} min, przez {e.value:g} min"
                if e.start_min is not None
                else f"{e.target}, {e.value:g}" + (f", M{e.machine}" if e.machine else "")
            )
            for i, e in enumerate(self.events, 1)
        ]
        text = "  →  ".join(summary)
        self.events_var.set(
            text if len(text) < 500 else text[:490] + f"… ({len(self.events)} zdarzeń)"
        )
        self._invalidate()

    def _invalidate(self, _value=None):
        self.comparison = None
        if hasattr(self, "export_button"):
            self.export_button.configure(state="disabled")
        self.status_var.set(
            "Zmieniono parametry. Oblicz ponownie. Przy kilku zdarzeniach użyj Dodaj do wariantu lub Użyj tylko tego."
        )

    def _objective_code(self):
        return next(key for key, label in OBJECTIVES.items() if label == self.objective_var.get())

    def _analysis_options(self):
        try:
            epsilon = float(self.epsilon_var.get().strip().replace(",", "."))
        except ValueError:
            raise ValueError("Podaj liczbę minut ε.") from None
        if not isfinite(epsilon) or epsilon < 0:
            raise ValueError("ε musi być skończone i nieujemne.")
        return dict(
            method=self.method_var.get(),
            n_machines=self.n_machines,
            time_mode=self.time_mode,
            objective=self._objective_code(),
            epsilon_min=epsilon,
            component_case=self.component_case,
            time_limit_s=5,
        )

    def toggle_controls(self):
        if self.controls_card.winfo_manager():
            self.controls_card.grid_remove()
            self.collapse_button.configure(text="Pokaż ustawienia")
        else:
            self.controls_card.grid()
            self.collapse_button.configure(text="Zwiń ustawienia")

    def run_steps(self):
        try:
            scenarios, options = (
                build_cumulative_scenarios(self._scenario()),
                self._analysis_options(),
            )
            jobs, progress, cancelled = self._worker_inputs()
            self._start(
                lambda: run_scenario_suite(
                    jobs,
                    scenarios,
                    progress=progress,
                    cancelled=cancelled,
                    **options,
                ),
                "suite",
            )
        except ValueError as exc:
            self.status_var.set(str(exc))

    def _scenario(self):
        event = self._event_from_form()
        if len(self.events) <= 1 and self.events != [event]:
            self.events = [event]
            self._events_changed()
        elif len(self.events) > 1 and event != self.events[-1]:
            raise ValueError(
                "Formularz różni się od listy zdarzeń. Wybierz Dodaj do wariantu albo Użyj tylko tego, aby określić sposób zastosowania zmiany."
            )
        name = (
            SCENARIO_KINDS[event.kind].label
            if len(self.events) == 1
            else f"Wariant łączony ({len(self.events)} zdarzeń)"
        )
        return EngineeringScenario(name, tuple(self.events))

    def run_one(self):
        try:
            scenario, options = self._scenario(), self._analysis_options()
            jobs = self.jobs
            self._start(lambda: compare_engineering_scenario(jobs, scenario, **options), "single")
        except ValueError as exc:
            self.status_var.set(str(exc))

    def run_all(self):
        try:
            options = self._analysis_options()
            jobs, progress, cancelled = self._worker_inputs()
            scenarios = tuple(self.presets.values())
            self._start(
                lambda: run_scenario_suite(
                    jobs,
                    scenarios,
                    progress=progress,
                    cancelled=cancelled,
                    **options,
                ),
                "suite",
            )
        except ValueError as exc:
            self.status_var.set(str(exc))

    def run_sweep(self):
        try:
            event = self._event_from_form()
            values = _parameter_values(self.sweep_var.get())
            scenarios = [
                EngineeringScenario(
                    f"{SCENARIO_KINDS[event.kind].label}: {v:g}",
                    (replace(event, value=v),),
                )
                for v in values
            ]
            options = self._analysis_options()
            jobs, progress, cancelled = self._worker_inputs()
            self._start(
                lambda: run_scenario_suite(
                    jobs,
                    scenarios,
                    progress=progress,
                    cancelled=cancelled,
                    **options,
                ),
                "suite",
            )
        except ValueError as exc:
            self.status_var.set(str(exc))

    def run_methods(self):
        try:
            scenario, options = self._scenario(), self._analysis_options()
            jobs, progress, cancelled = self._worker_inputs()

            def calculate():
                rows = []
                for i, method in enumerate(ESM_METHODS, 1):
                    if cancelled():
                        break
                    try:
                        result = compare_engineering_scenario(
                            jobs, scenario, **{**options, "method": method}
                        )
                        rows.append(
                            dict(name=GANTT_METHOD_LABELS[method], status="OK", comparison=result)
                        )
                    except ValueError as exc:
                        rows.append(
                            dict(
                                name=GANTT_METHOD_LABELS[method],
                                status="NIEDOSTĘPNY",
                                reason=str(exc),
                            )
                        )
                    progress(i, len(ESM_METHODS), method)
                return rows

            self._start(calculate, "suite")
        except ValueError as exc:
            self.status_var.set(str(exc))

    def _worker_inputs(self):
        queue = self._progress

        def progress(done, total, name):
            queue.put(f"Przypadek {done}/{total}: {name}")

        return self.jobs, progress, self._cancel.is_set

    def _start(self, calculate, mode):
        if self.future is not None:
            return
        self._cancel.clear()
        self.comparison = None
        self.study_result = None
        self.suite_rows = []
        self.suite_tree.delete(*self.suite_tree.get_children())
        self.study_tree.delete(*self.study_tree.get_children())
        _text(self.study_text, "Obliczanie na aktualnej kopii danych…")
        self.export_button.configure(state="disabled")
        for widget in self._controls:
            widget.configure(state="disabled")
        self.cancel_button.configure(state="normal" if mode != "single" else "disabled")
        self.status_var.set(
            "Obliczanie w tle. Każdy przypadek zaczyna się od tych samych danych bazowych."
        )
        self.future = self._executor.submit(calculate)
        self._poll_timer = self.after(80, lambda: self._poll(mode))

    def _poll(self, mode):
        self._poll_timer = None
        if self._closed or self.future is None:
            return
        try:
            while True:
                self.status_var.set(self._progress.get_nowait())
        except Empty:
            pass
        if not self.future.done():
            self._poll_timer = self.after(80, lambda: self._poll(mode))
            return
        future, self.future = self.future, None
        for widget in self._controls:
            widget.configure(state="normal")
        self.value_entry.configure(state="disabled" if self._kind() == "block_job" else "normal")
        self.machine_menu.configure(
            state="normal"
            if self._kind() in {"processing_factor", "setup_shift", "machine_outage"}
            else "disabled"
        )
        self.cancel_button.configure(state="disabled")
        try:
            result = future.result()
            if mode == "single":
                self.suite_rows = []
                self.suite_tree.delete(*self.suite_tree.get_children())
                if self.series_figure is not None and self.series_canvas is not None:
                    self.series_figure.clear()
                    self.series_canvas.draw_idle()
                self.transitions_var.set(
                    "Uruchom serię prób, aby zobaczyć wykresy zmian wskaźników."
                )
                self._display(result)
                self.tabs.set("Porównanie")
            else:
                if mode == "interactions":
                    self.study_result = result
                    self.suite_rows = [
                        dict(name=c.scenario.name, status="OK", comparison=c)
                        for c in result.comparisons
                    ]
                elif mode == "leaders":
                    self.study_result = result
                    self.suite_rows = list(result.rows)
                else:
                    self.suite_rows = result
                self._display_suite()
                if mode in {"interactions", "leaders", "teaching"}:
                    if mode == "teaching":
                        self._display_teaching_results()
                    else:
                        self._display_study()
                    if self.controls_card.winfo_manager():
                        self.toggle_controls()
                    self.tabs.set("Eksperymenty")
                else:
                    self.tabs.set("Przegląd przyczyn")
                ok = sum(r["status"] == "OK" for r in self.suite_rows)
                self.status_var.set(
                    f"{'Zatrzymano serię' if self._cancel.is_set() else 'Seria zakończona'}: {len(self.suite_rows)} planów, {ok} obliczonych. Szczegóły planów: Przegląd przyczyn."
                )
                self.export_button.configure(state="normal" if self.suite_rows else "disabled")
        except Exception as exc:
            self.status_var.set(f"Nie obliczono wariantu: {exc}")

    def _build_study(self):
        tab = self.tabs.tab("Eksperymenty")
        tab.grid_rowconfigure(0, weight=0)
        tab.grid_rowconfigure(3, weight=1)
        tab.grid_rowconfigure(4, weight=1)
        self.experiments = {e.title: e for e in teaching_experiments()}
        selected = next(
            (e.title for e in self.experiments.values() if e.key == self.teaching_key),
            next(iter(self.experiments)),
        )
        self.experiment_var = ctk.StringVar(value=selected)
        controls = ctk.CTkFrame(tab, fg_color="transparent")
        controls.grid(row=0, column=0, sticky="ew", padx=6, pady=4)
        controls.grid_columnconfigure(0, weight=1)
        self._track(
            ctk.CTkOptionMenu(
                controls,
                variable=self.experiment_var,
                values=list(self.experiments),
                command=self._describe_experiment,
            )
        ).grid(row=0, column=0, sticky="ew", padx=4)
        self._track(
            ctk.CTkButton(
                controls, text="Otwórz i oblicz przykład", command=self.open_teaching_experiment
            )
        ).grid(row=0, column=1, padx=5)
        self.teaching_text = ctk.CTkTextbox(tab, height=95, wrap="word", font=("Segoe UI", 12))
        self.teaching_text.grid(row=1, column=0, sticky="ew", padx=8, pady=3)
        self._describe_experiment(selected)
        actions = ctk.CTkFrame(tab, fg_color="transparent")
        actions.grid(row=2, column=0, sticky="ew", padx=6, pady=5)
        self._track(
            ctk.CTkButton(actions, text="Wspólny wpływ 2 zdarzeń", command=self.run_interactions)
        ).pack(side="left", padx=4)
        self._track(
            ctk.CTkButton(actions, text="Lider dla wartości z formularza", command=self.run_leaders)
        ).pack(side="left", padx=4)
        self.leader_methods_var = ctk.StringVar(value="MT i MO")
        self._track(
            ctk.CTkOptionMenu(
                actions,
                variable=self.leader_methods_var,
                values=list(LEADER_METHOD_GROUPS),
            )
        ).pack(side="left", padx=4)
        ctk.CTkLabel(actions, text="MOpt: osobne odniesienie", text_color="#94a3b8").pack(
            side="left", padx=6
        )
        frame, self.study_tree = _table(tab, [("label", "Wyniki eksperymentu", 1000)], height=6)
        frame.grid(row=3, column=0, sticky="nsew", padx=6, pady=3)
        self.study_text = ctk.CTkTextbox(tab, height=95, wrap="word", font=("Segoe UI", 12))
        self.study_text.grid(row=4, column=0, sticky="nsew", padx=8, pady=3)
        _text(
            self.study_text,
            "Gotowy przykład otwiera osobne okno z własnymi danymi. Dwa przyciski poniżej opisu działają na aktualnej kopii danych: wspólny wpływ wymaga dwóch zdarzeń na liście; lider używa jednego parametru i wartości z formularza. Szczegóły każdego planu są w Przeglądzie przyczyn.",
        )

    def _describe_experiment(self, name):
        experiment = self.experiments[name]
        methods = (
            ", ".join(experiment.methods) + " oraz MOpt"
            if experiment.analysis == "leaders"
            else GANTT_METHOD_LABELS[experiment.method]
        )
        epsilon = (
            f", bazowe ε = {experiment.epsilon_min:g} min"
            if experiment.objective == "waste"
            else ""
        )
        _text(
            self.teaching_text,
            f"{experiment.question}\n{methods}, {OBJECTIVES[experiment.objective]}{epsilon}.\n\n{experiment.expectation}",
        )

    def open_teaching_experiment(self):
        if self.future is not None:
            return
        experiment = self.experiments[self.experiment_var.get()]
        if self.teaching_key == experiment.key:
            self._run_teaching(experiment)
            return
        previous = self.teaching_windows.get(experiment.key)
        if previous is not None and previous.winfo_exists():
            previous.lift()
            return
        try:
            source = DATA_DIR / "esm" / experiment.source
            before = component_sources_json(source)
            jobs = load_esm_jobs(source)
            case = load_scenario_component_case(source, jobs)
            if component_sources_json(source) != before:
                raise ValueError("Przykład zmienił się podczas odczytu. Otwórz ponownie.")
            child = EngineeringScenariosWindow(
                self,
                jobs,
                n_machines=experiment.machines,
                time_mode="file" if all(j.machine_times for j in jobs) else "total",
                objective=experiment.objective,
                epsilon_min=experiment.epsilon_min,
                component_case=case,
                source_label=source.name,
                teaching_key=experiment.key,
                experimental=self.experimental,
            )
            self.teaching_windows[experiment.key] = child
            child._run_teaching(experiment)
        except (OSError, ValueError) as exc:
            self.status_var.set(f"Nie otwarto eksperymentu: {exc}")

    def _run_teaching(self, experiment):
        self.method_var.set(experiment.method)
        self.objective_var.set(OBJECTIVES[experiment.objective])
        self.epsilon_var.set(f"{experiment.epsilon_min:g}")
        self.events = list(experiment.scenarios[-1].events)
        self._load_event_form(self.events[-1])
        self._events_changed()
        if experiment.analysis == "interactions":
            self.run_interactions()
        elif experiment.analysis == "leaders":
            self.sweep_var.set(", ".join(f"{v:g}" for v in experiment.values))
            self.leader_methods_var.set(
                next(
                    label
                    for label, methods in LEADER_METHOD_GROUPS.items()
                    if methods == experiment.methods
                )
            )
            self.run_leaders()
        else:
            jobs, progress, cancelled = self._worker_inputs()
            options = self._analysis_options()
            scenarios = experiment.scenarios
            self._start(
                lambda: run_scenario_suite(
                    jobs, scenarios, progress=progress, cancelled=cancelled, **options
                ),
                "teaching",
            )

    def run_interactions(self):
        try:
            scenario = self._scenario()
            if len(scenario.events) != 2:
                raise ValueError(
                    "Wspólny wpływ wymaga dokładnie dwóch zdarzeń na liście. Dodaj drugą przyczynę albo usuń nadmiarowe."
                )
            jobs, progress, cancelled = self._worker_inputs()
            options = self._analysis_options()
            first, second = scenario.events
            self._start(
                lambda: compare_event_interactions(
                    jobs, first, second, progress=progress, cancelled=cancelled, **options
                ),
                "interactions",
            )
        except ValueError as exc:
            self.status_var.set(str(exc))

    def run_leaders(self):
        try:
            event, options = self._event_from_form(), self._analysis_options()
            values = _parameter_values(self.sweep_var.get())
            methods = LEADER_METHOD_GROUPS[self.leader_methods_var.get()]
            jobs, progress, cancelled = self._worker_inputs()
            self._start(
                lambda: compare_methods_over_values(
                    jobs,
                    event,
                    values,
                    methods=methods,
                    progress=progress,
                    cancelled=cancelled,
                    **options,
                ),
                "leaders",
            )
        except ValueError as exc:
            self.status_var.set(str(exc))

    def _study_columns(self, columns):
        self.study_tree.delete(*self.study_tree.get_children())
        self.study_tree.configure(columns=[c[0] for c in columns], displaycolumns="#all")
        for name, title, width in columns:
            self.study_tree.heading(name, text=title)
            self.study_tree.column(name, width=width, minwidth=70, anchor="w")

    def _display_study(self):
        result = self.study_result
        if isinstance(result, EventInteractionComparison):
            self._study_columns(
                [
                    ("phase", "Plan", 130),
                    ("label", "Wskaźnik / jednostka", 280),
                    ("base", "Bazowy", 90),
                    ("a", "Tylko A", 85),
                    ("b", "Tylko B", 85),
                    ("ab", "A+B", 85),
                    ("sum", "Przewidywany wynik", 150),
                    ("i", "Efekt wspólny I", 120),
                    ("note", "Uwagi", 260),
                ]
            )
            for row in result.metrics:
                self.study_tree.insert(
                    "",
                    "end",
                    values=(
                        "Stara kolejność" if row["phase"] == "unchanged_order" else "Nowy plan",
                        f"{row['label']} [{row['unit']}]",
                        *(
                            _number(row[k])
                            for k in (
                                "baseline",
                                "a",
                                "b",
                                "ab",
                                "additive_prediction",
                                "interaction",
                            )
                        ),
                        row["reason"],
                    ),
                )
            first, second = result.first, result.second
            text = f"Metoda: {GANTT_METHOD_LABELS[result.comparisons[0].method]}; kryterium: {OBJECTIVES[result.comparisons[0].objective]}.\nA: {SCENARIO_KINDS[first.kind].label}, {first.target}, {first.value:g}.\nB: {SCENARIO_KINDS[second.kind].label}, {second.target}, {second.value:g}.\n\nI = F(A+B) − F(A) − F(B) + F(0). Kolumna Przewidywany wynik pokazuje F(A)+F(B)−F(0). I=0 oznacza zgodność z dodawaniem w tym konkretnym porównaniu. Wartość ujemna to wynik mniejszy od takiego przewidywania. A+B stosuje zdarzenia w podanej kolejności. Osobno pokazujemy zachowaną kolejność i ponowne planowanie.\n\nJeżeli zmienił się portfel zleceń lub przekroczono limit STO, efekt I pozostaje niewyznaczony. Nie zastępujemy go zerem."
        elif isinstance(result, MethodSweepComparison):
            self._study_columns(
                [
                    ("value", "Wartość", 100),
                    ("leaders", "Liderzy / remis", 240),
                    ("score", "Najlepszy wynik", 130),
                    ("reference", "MOpt — odniesienie", 170),
                    ("proof", "Minimum potwierdzone?", 160),
                    ("status", "Status", 220),
                ]
            )
            for point in result.points:
                self.study_tree.insert(
                    "",
                    "end",
                    values=(
                        _number(point["value"]),
                        ", ".join(GANTT_METHOD_LABELS[m] for m in point["leaders"]) or "—",
                        _number(point["score"]),
                        _number(point["reference_score"]),
                        "tak" if point["reference_confirmed"] else "nie / brak",
                        {
                            "OK": "Obliczono",
                            "PRZERWANO": "Punkt przerwany",
                            "BEZ_PEŁNEGO_PLANU": "Brak dopuszczalnej heurystyki",
                        }.get(point["status"], point["status"]),
                    ),
                )
            changes = [
                f"Między {t['lower']:g} i {t['upper']:g}: {', '.join(t['before'])} → {', '.join(t['after'])}."
                for t in result.transitions
            ]
            text = (
                f"Kryterium: {OBJECTIVES[result.objective]}. Porównywane metody: {', '.join(result.methods)}. MOpt jest osobnym odniesieniem. Wybieramy według głównego wskaźnika; remisów nie rozstrzygamy sztucznie innym wskaźnikiem.\n\n"
                + (
                    "\n".join(changes)
                    if changes
                    else "W obliczonych sąsiednich punktach nie stwierdzono zmiany zbioru liderów."
                )
                + "\n\nTo przedziały między sprawdzonymi wartościami, nie dokładne progi. Nie wskazujemy lidera dla niepełnego portfela, przerwanego punktu ani braku dopuszczalnych planów. W Przeglądzie przyczyn są wszystkie metody i powody niedostępności; wykresy są w zakładce Wrażliwość."
            )
        else:
            return
        _text(self.study_text, text)

    def _display_teaching_results(self):
        objective = self._objective_code()
        extra = (
            [
                ("sheets0", "Arkusze przed", 100),
                ("sheets1", "Arkusze po", 100),
                ("limit", "Limit STO po", 105),
            ]
            if objective == "waste"
            else [("cost0", "Koszt przed", 100), ("cost1", "Koszt po", 100)]
            if objective == "cost"
            else []
        )
        self._study_columns(
            [
                ("name", "Wariant", 280),
                ("sto0", "STO przed", 100),
                ("sto1", "STO po", 100),
                ("end0", "Koniec przed", 110),
                ("end1", "Koniec po", 110),
                *extra,
                ("before", "Dopuszczone przed", 230),
                ("after", "Dopuszczone po", 230),
                ("status", "Uwagi", 220),
            ]
        )
        for row in self.suite_rows:
            c = row.get("comparison")
            if c is None:
                self.study_tree.insert(
                    "",
                    "end",
                    values=(
                        row["name"],
                        *([""] * (6 + len(extra))),
                        row.get("reason", "Brak wyniku"),
                    ),
                )
            else:
                self.study_tree.insert(
                    "",
                    "end",
                    values=(
                        row["name"],
                        _number(c.baseline["sto"]),
                        _number(c.replanned["sto"]),
                        _number(c.baseline["completion_total"]),
                        _number(c.replanned["completion_total"]),
                        *(
                            (
                                _number(c.baseline.get("sheets_used")),
                                _number(c.replanned.get("sheets_used")),
                                _number(c.replanned.get("sto_limit_min")),
                            )
                            if objective == "waste"
                            else (
                                _number(c.baseline.get("total_tardiness_cost")),
                                _number(c.replanned.get("total_tardiness_cost")),
                            )
                            if objective == "cost"
                            else ()
                        ),
                        ", ".join(c.baseline["scheduled_order"]),
                        ", ".join(c.replanned["scheduled_order"]),
                        "Plan częściowy"
                        if c.replanned["unscheduled_count"]
                        else "Poza limitem STO"
                        if c.replanned.get("within_sto_limit") is False
                        else "",
                    ),
                )
        _text(
            self.study_text,
            "Tabela powyżej to obliczony wynik, a opis u góry podaje wynik oczekiwany dla oryginalnych danych. Każdy wariant zaczyna się od tej samej bazy. Jeśli zmieniły się dopuszczone zlecenia, nie interpretuj samego spadku STO jako poprawy realizacji całego portfela. W Przeglądzie przyczyn wybierz plan, aby zobaczyć trzy harmonogramy, rezerwacje i szczegóły zleceń.",
        )

    def _build_results(self):
        tab = self.tabs.tab("Porównanie")
        tab.grid_rowconfigure(1, weight=2)
        frame, self.metrics_tree = _table(
            tab,
            [
                ("label", "Wskaźnik / jednostka", 260),
                ("base", "Bazowy", 110),
                ("fixed", "Stara kolejność", 125),
                ("new", "Nowy plan", 110),
                ("event", "Skutek zdarzenia", 140),
                ("replan", "Skutek planowania", 145),
                ("total", "Łączna zmiana", 130),
            ],
            height=4,
        )
        frame.grid(row=0, column=0, sticky="nsew", pady=5)
        self.result_text = ctk.CTkTextbox(tab, wrap="word", font=("Segoe UI", 13), height=100)
        self.result_text.grid(row=1, column=0, sticky="nsew", pady=5)
        _text(
            self.result_text,
            "Plan bazowy → zmiana bez zmiany priorytetów → ponowne planowanie.\nOblicz przypadek, aby zobaczyć jego przyczyny i skutki.",
        )

    def _build_details(self):
        tab = self.tabs.tab("Zlecenia i komponenty")
        frame, self.jobs_tree = _table(
            tab,
            [
                ("job", "Zlecenie", 85),
                ("deadline", "Termin [min]", 115),
                ("base", "Koniec bazowy", 115),
                ("fixed", "Koniec / stara kolejność", 160),
                ("new", "Koniec / nowy plan", 150),
                ("delta", "Zmiana końca [min]", 125),
                ("t", "Opóźnienie po", 125),
                ("cost", "Koszt po", 100),
                ("ready", "Gotowość przed → po", 160),
                ("status", "Status po", 165),
            ],
            height=7,
        )
        frame.grid(row=0, column=0, sticky="nsew", pady=5)
        tab.grid_rowconfigure(1, weight=1)
        self.changes_text = ctk.CTkTextbox(tab, wrap="word", font=("Segoe UI", 13))
        self.changes_text.grid(row=1, column=0, sticky="nsew", pady=5)

    def _build_operations(self):
        tab = self.tabs.tab("Operacje")
        tab.grid_rowconfigure(0, weight=0)
        tab.grid_rowconfigure(1, weight=1)
        filters = ctk.CTkFrame(tab, fg_color="transparent")
        filters.grid(row=0, column=0, sticky="ew", padx=8, pady=4)
        ctk.CTkLabel(filters, text="Plan").pack(side="left", padx=(0, 8))
        self.operation_plan_var = ctk.StringVar(value="Plan bazowy")
        self.operation_plan_menu = self._track(
            ctk.CTkOptionMenu(
                filters,
                variable=self.operation_plan_var,
                values=["Plan bazowy"],
                command=self._display_operations,
            )
        )
        self.operation_plan_menu.pack(side="left")
        frame, self.operations_tree = _table(
            tab,
            [
                ("machine", "Maszyna", 85),
                ("job", "Zlecenie", 85),
                ("start", "Start pracy", 90),
                ("end", "Koniec", 85),
                ("start_delta", "Zmiana startu", 110),
                ("end_delta", "Zmiana końca", 110),
                ("idle", "Wolny czas przed", 125),
                ("idle_outage", "Awaria przed", 105),
                ("interruption", "Przerwa w operacji", 130),
                ("setup", "Przezbrojenie", 130),
                ("processing", "Odcinki obróbki", 175),
            ],
            height=12,
        )
        frame.grid(row=1, column=0, sticky="nsew", padx=4, pady=4)
        self.operations_status = ctk.StringVar(value="Oblicz wariant, aby zobaczyć operacje.")
        ctk.CTkLabel(
            tab, textvariable=self.operations_status, anchor="w", justify="left", wraplength=1000
        ).grid(row=2, column=0, sticky="ew", padx=8, pady=5)

    def _display_operations(self, _choice=None):
        self.operations_tree.delete(*self.operations_tree.get_children())
        if self.comparison is None:
            self.operations_status.set("Brak operacji do wyświetlenia dla tego wariantu.")
            return
        selected = self.operation_plan_var.get()
        rows = [row for row in scenario_operation_rows(self.comparison) if row["label"] == selected]
        for row in rows:
            self.operations_tree.insert(
                "",
                "end",
                values=(
                    f"M{row['machine']}",
                    row["job_id"],
                    _number(row["start_min"]),
                    _number(row["completion_min"]),
                    _number(row["start_delta_min"]),
                    _number(row["completion_delta_min"]),
                    _transition(row["baseline_machine_idle_min"], row["machine_idle_min"]),
                    _number(row["idle_outage_min"]),
                    _number(row["interruption_min"]),
                    _segment_text(row["setup_segments"]),
                    _segment_text(row["processing_segments"]),
                ),
            )
        self.operations_status.set(
            "Czasy w minutach. Wolny czas przed operacją pomija okres awarii. Zmiany startu i końca są względem planu bazowego."
            if rows
            else "W tym planie nie zaplanowano żadnej operacji."
        )

    def _build_suite(self):
        tab = self.tabs.tab("Przegląd przyczyn")
        frame, self.suite_tree = _table(
            tab,
            [
                ("name", "Przyczyna / wartość / algorytm", 290),
                ("status", "Status", 130),
                ("sto", "STO po [min]", 105),
                ("end", "Koniec po [min]", 110),
                ("cost", "Koszt po [j.p.]", 110),
                ("waste", "Odpad po [% ark.]", 125),
                ("blocked", "Poza planem", 95),
                ("delta", "Zmiana STO", 110),
                ("reason", "Uwagi", 300),
            ],
            height=12,
        )
        frame.grid(row=0, column=0, sticky="nsew", pady=5)
        self.suite_tree.bind("<<TreeviewSelect>>", self._select_suite)
        self.suite_tree.tag_configure("partial", foreground="#fbbf24")
        self.suite_tree.tag_configure("outside", foreground="#f87171")
        self.suite_tree.tag_configure("unavailable", foreground="#94a3b8")
        ctk.CTkLabel(
            tab,
            text="Każdy wiersz jest niezależnym porównaniem z planem bazowym. Podwójne kliknięcie otwiera pełne wyniki.",
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=8, pady=8)
        self.suite_tree.bind(
            "<Double-1>", lambda _e: self.tabs.set("Porównanie") if self.comparison else None
        )

    def _display_suite(self):
        self.suite_tree.delete(*self.suite_tree.get_children())
        for i, row in enumerate(self.suite_rows):
            r = row.get("comparison")
            result = r.replanned if r else {}
            self.suite_tree.insert(
                "",
                "end",
                iid=str(i),
                tags=("partial",)
                if result.get("unscheduled_count")
                else ("outside",)
                if r and result.get("within_sto_limit") is False
                else ("unavailable",)
                if not r
                else (),
                values=(
                    f"{i + 1}. {row['name']}",
                    "Plan częściowy"
                    if r and result.get("unscheduled_count")
                    else "Poza limitem STO"
                    if r and result.get("within_sto_limit") is False
                    else row["status"],
                    _number(result.get("sto")),
                    _number(result.get("completion_total")),
                    _number(result.get("total_tardiness_cost")),
                    _number(result.get("sheet_waste_pct")),
                    _number(result.get("unscheduled_count")),
                    _number(result.get("sto", 0) - r.baseline["sto"]) if r else "—",
                    row.get(
                        "reason",
                        "STO i koszt dotyczą dopuszczonej części"
                        if result.get("unscheduled_count")
                        else "Przekroczono aktualne STOmin + ε"
                        if result.get("within_sto_limit") is False
                        else "",
                    ),
                ),
            )
        self._draw_series()
        if isinstance(self.study_result, MethodSweepComparison):
            self.transitions_var.set(
                "Liderzy i przedziały ich zmian są w Eksperymentach. MOpt jest przerywaną linią odniesienia; plany częściowe nie są podstawą wskazania lidera."
            )
            return
        transitions = sensitivity_transitions(self.suite_rows)
        self.transitions_var.set(
            "\n".join(transitions[:3])
            if transitions
            else "Punkty oznaczają osobne przypadki. Skutki różnych przyczyn nie są łączone linią; ich numer odpowiada wierszowi tabeli."
        )

    def _draw_series(self):
        def render(figure: Figure | None = None) -> Figure:
            if isinstance(self.study_result, MethodSweepComparison):
                return build_method_leader_figure(self.study_result, figure=figure)
            return build_scenario_suite_figure(self.suite_rows, figure=figure)

        if self.series_figure is None:
            self.series_figure = render()
            self.series_canvas = FigureCanvasTkAgg(self.series_figure, master=self.series_body)
            self.series_canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")
            self.series_canvas.get_tk_widget().bind(
                "<Configure>", lambda _e: self._schedule_chart_layout(True), add="+"
            )
            self.series_toolbar = NavigationToolbar2Tk(
                self.series_canvas, self.series_toolbar_frame
            )
        else:
            render(self.series_figure)
        if self.series_toolbar is not None and self.series_canvas is not None:
            self.series_toolbar.update()
            self.series_canvas.draw()

    def _select_suite(self, _event=None):
        if self.future is not None:
            return
        selection = self.suite_tree.selection()
        if not selection:
            return
        index = int(selection[0])
        if index >= len(self.suite_rows):
            return
        row = self.suite_rows[index]
        if "comparison" in row:
            comparison = row["comparison"]
            self.events = list(comparison.scenario.events)
            sweep_values = self.sweep_var.get()
            self._load_event_form(self.events[-1])
            self.sweep_var.set(sweep_values)
            self.method_var.set(comparison.method)
            self.objective_var.set(OBJECTIVES[comparison.objective])
            self.epsilon_var.set(f"{comparison.epsilon_before:g}")
            self._events_changed()
            self._display(comparison)
        else:
            self.comparison = None
            self.metrics_tree.delete(*self.metrics_tree.get_children())
            self.jobs_tree.delete(*self.jobs_tree.get_children())
            self._display_operations()
            _text(
                self.result_text,
                row["name"] + "\n\n" + row.get("reason", "Nie obliczono przypadku."),
            )
            _text(self.changes_text, "Brak wyników dla tego przypadku.")
            if self.figure is not None and self.canvas is not None:
                from textwrap import fill

                self.figure.clear()
                self.figure.text(
                    0.5,
                    0.5,
                    fill(row.get("reason", "Nie obliczono przypadku."), width=80),
                    ha="center",
                    va="center",
                    color="#cbd5e1",
                    fontsize=12,
                )
                self.canvas.draw_idle()
            self.status_var.set(row.get("reason", "Nie obliczono przypadku."))
            self.export_button.configure(state="normal")

    def _display(self, comparison):
        self.comparison = comparison
        outage_only = all(event.kind == "machine_outage" for event in comparison.scenario.events)
        plans = comparison.results[:2] if outage_only else comparison.results
        self.operation_plan_menu.configure(values=[plan["scenario_label"] for plan in plans])
        self.operation_plan_var.set(plans[-1]["scenario_label"])
        self._display_operations()
        self.metrics_tree.configure(
            displaycolumns=("label", "base", "fixed", "event") if outage_only else "#all"
        )
        self.jobs_tree.configure(
            displaycolumns=(
                "job",
                "deadline",
                "base",
                "fixed",
                "delta",
                "t",
                "cost",
                "ready",
                "status",
            )
            if outage_only
            else "#all"
        )
        self.metrics_tree.heading(
            "fixed", text="Po przestoju" if outage_only else "Stara kolejność"
        )
        self.jobs_tree.heading(
            "fixed", text="Koniec po przestoju" if outage_only else "Koniec / stara kolejność"
        )
        self.metrics_tree.delete(*self.metrics_tree.get_children())
        metrics = scenario_metric_rows(comparison)
        for row in metrics:
            self.metrics_tree.insert(
                "",
                "end",
                values=(
                    f"{row['label']} [{row['unit']}]",
                    *(_number(row[k]) for k in ("baseline", "unchanged_order", "replanned")),
                    *(f"{row[k]:+g}" for k in ("event_delta", "replan_delta", "total_delta")),
                ),
            )
        lines = [comparison.scenario.name, ""]
        if self.experimental and metrics:
            primary = {"sto": "sto", "cost": "total_tardiness_cost", "waste": "sheet_waste_pct"}
            metric_key = primary.get(self._objective_code())
            row = next((row for row in metrics if row["metric"] == metric_key), metrics[0])
            lines.insert(0,
                f"{row['label']} [{row['unit']}] · Bazowy {_number(row['baseline'])} → "
                f"Po zdarzeniu {_number(row['unchanged_order'])} → Po przeplanowaniu {_number(row['replanned'])}"
            )
        for result in comparison.results[:2] if outage_only else comparison.results:
            lines.append(
                f"{result['scenario_label']}: {' → '.join(result['scheduled_order']) or 'brak dopuszczonych zleceń'}"
            )
            status = result.get("optimality_status", "")
            lines.append(
                "  "
                + (
                    "Ocena zachowanej kolejności, bez wyszukiwania nowego planu."
                    if status == "FIXED_ORDER"
                    else PROOF_LABELS.get(status, status)
                )
            )
            if result.get("search_stop_reason"):
                lines.append("  Zatrzymanie wyszukiwania: " + result["search_stop_reason"])
            if result.get("blocked_jobs"):
                lines.append("  Poza planem: " + ", ".join(result["blocked_jobs"]))
            if result.get("within_sto_limit") is False:
                lines.append("  POZA DOPUSZCZALNYM LIMITEM STO")
        lines.extend(["", *comparison.explanations])
        _text(self.result_text, "\n\n".join(lines))
        self.jobs_tree.delete(*self.jobs_tree.get_children())
        jobs = {}
        for row in scenario_job_rows(comparison):
            jobs.setdefault(row["job_id"], {})[row["phase"]] = row
        for job_id, phases in jobs.items():
            base, fixed, new = (phases[key] for key in ("baseline", "unchanged_order", "replanned"))
            self.jobs_tree.insert(
                "",
                "end",
                values=(
                    job_id,
                    _transition(base["deadline_min"], new["deadline_min"]),
                    _number(base["completion_min"]),
                    _number(fixed["completion_min"]),
                    _number(new["completion_min"]),
                    _number(new["completion_delta_min"]),
                    _number(new["tardiness_min"]),
                    _number(new["tardiness_cost"]),
                    _transition(base["ready_min"], new["ready_min"]),
                    component_status_label(new["stock_status"]),
                ),
            )
        changes = [
            f"{SCENARIO_KINDS[c['kind']].label} | {c['target']}: "
            + (
                f"od {c['start_min']:g} min, przez {c['after']:g} min"
                if "start_min" in c
                else f"{c['before']} → {c['after']}"
            )
            + f"\nPrzyczyna: {c.get('cause') or SCENARIO_KINDS[c['kind']].description}"
            for c in comparison.changes
        ]
        for label, result in (
            ("Rezerwacje bazowe", comparison.baseline),
            ("Rezerwacje po zmianie", comparison.replanned),
        ):
            changes.append(label)
            for record in result.get("component_queue", []):
                lots = "; ".join(
                    f"{r['sku']}: {r['quantity']:g} szt. z partii {r['lot_id']}, od {r['available_at_min']:g} min"
                    for r in record.get("reservations", [])
                )
                ready = (
                    "brak kompletu"
                    if record.get("ready_min") is None
                    else f"{record['ready_min']:g} min"
                )
                changes.append(
                    f"{record['job_id']}: {component_status_label(record['status'])}; gotowość: {ready}.\n"
                    + (lots or "Bez rezerwacji partii.")
                    + (
                        "\nUwaga: " + record["missing_components"]
                        if record.get("missing_components")
                        else ""
                    )
                )
        _text(self.changes_text, "\n\n".join(changes))
        self._draw(comparison)
        self.export_button.configure(state="normal")
        self.status_var.set(
            "Gotowe. Na wykresie zaznaczono okno przestoju. W zakładce zleceń porównasz ich terminy i czasy zakończenia."
            if outage_only
            else "Gotowe. Skutek zdarzenia i skutek ponownego planowania pokazano oddzielnie; wartości ujemne oznaczają spadek wskaźnika."
        )

    def _draw(self, comparison):
        if self.figure is None:
            self.figure = build_scenario_figure(comparison)
            self.canvas = FigureCanvasTkAgg(self.figure, master=self.chart_body)
            self.canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew")
            self.canvas.get_tk_widget().bind(
                "<Configure>", lambda _e: self._schedule_chart_layout(False), add="+"
            )
            self.toolbar = NavigationToolbar2Tk(self.canvas, self.chart_toolbar)
        else:
            build_scenario_figure(comparison, figure=self.figure)
        if self.toolbar is not None and self.canvas is not None:
            self.toolbar.update()
            self.canvas.draw()

    def _schedule_chart_layout(self, series):
        attr = "_series_layout_timer" if series else "_chart_layout_timer"
        previous = getattr(self, attr)
        if previous is not None:
            self.after_cancel(previous)

        def layout():
            setattr(self, attr, None)
            canvas = self.series_canvas if series else self.canvas
            figure = self.series_figure if series else self.figure
            if not self._closed and canvas is not None and figure is not None:
                canvas.draw_idle()

        setattr(self, attr, self.after(120, layout))

    def export_bundle(self):
        if self.future is not None:
            return
        if self.comparison is None and not self.suite_rows:
            return
        directory = filedialog.askdirectory(
            parent=self, title="Folder na porównanie co jeśli", mustexist=True
        )
        if not directory:
            return
        try:
            destination = Path(directory).resolve()
            if destination.is_relative_to((DATA_DIR / "esm").resolve()):
                raise ValueError("Zapisz porównanie poza folderem danych źródłowych data/esm.")
            name = "esm_co_jesli_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            with TemporaryDirectory(prefix=".esm-whatif-", dir=destination) as temporary:
                staging = Path(temporary) / name
                staging.mkdir()
                if self.comparison is not None:
                    if self.figure is None:
                        raise ValueError("Brak wykresu porównania. Oblicz wariant ponownie.")
                    payload = comparison_payload(self.comparison)
                    (staging / "porownanie.json").write_text(
                        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False),
                        encoding="utf-8",
                    )
                    self._csv(
                        staging / "wskazniki.csv",
                        [
                            dict(
                                wskaznik=r["label"],
                                jednostka=r["unit"],
                                bazowy=r["baseline"],
                                stara_kolejnosc_po_zmianie=r["unchanged_order"],
                                nowy_plan=r["replanned"],
                                skutek_zdarzenia=r["event_delta"],
                                skutek_planowania=r["replan_delta"],
                                laczna_zmiana=r["total_delta"],
                            )
                            for r in scenario_metric_rows(self.comparison)
                        ],
                    )
                    self._csv(
                        staging / "zmiany.csv",
                        [
                            dict(
                                rodzaj=SCENARIO_KINDS[c["kind"]].label,
                                dotyczy=c["target"],
                                przed=c["before"],
                                po=c["after"],
                                przyczyna=c.get("cause", ""),
                                **(
                                    {"poczatek_przestoju_min": c.get("start_min", "")}
                                    if self.comparison.unchanged_order.get("machine_outages")
                                    else {}
                                ),
                            )
                            for c in self.comparison.changes
                        ],
                    )
                    self._csv(
                        staging / "zlecenia.csv",
                        [
                            dict(
                                zlecenie=row["job_id"],
                                plan=row["label"],
                                termin_min=row["deadline_min"],
                                koniec_min=row["completion_min"],
                                zmiana_konca_min=row["completion_delta_min"],
                                opoznienie_min=row["tardiness_min"],
                                koszt_jp=row["tardiness_cost"],
                                gotowosc_min=row["ready_min"],
                                status=component_status_label(row["stock_status"]),
                                braki_lub_blokada=row["missing_components"],
                            )
                            for row in scenario_job_rows(self.comparison)
                        ],
                    )
                    self._csv(
                        staging / "operacje.csv",
                        [
                            dict(
                                plan=row["label"],
                                maszyna=f"M{row['machine']}",
                                zlecenie=row["job_id"],
                                start_pracy_min=row["start_min"],
                                start_obrobki_min=row["processing_start_min"],
                                koniec_min=row["completion_min"],
                                zmiana_startu_min=row["start_delta_min"],
                                zmiana_konca_min=row["completion_delta_min"],
                                wolny_czas_bazowy_min=row["baseline_machine_idle_min"],
                                wolny_czas_przed_min=row["machine_idle_min"],
                                awaria_przed_min=row["idle_outage_min"],
                                przerwa_w_operacji_min=row["interruption_min"],
                                odcinki_przezbrojenia_json=json.dumps(
                                    row["setup_segments"], allow_nan=False
                                ),
                                odcinki_obrobki_json=json.dumps(
                                    row["processing_segments"], allow_nan=False
                                ),
                            )
                            for row in scenario_operation_rows(self.comparison)
                        ],
                    )
                    (staging / "wyjasnienie.txt").write_text(
                        self.result_text.get("1.0", "end"), encoding="utf-8"
                    )
                    export_figure = build_scenario_figure(self.comparison)
                    export_figure.savefig(staging / "gantty.png", dpi=150)
                    export_figure.savefig(staging / "gantty.svg")
                if self.suite_rows:
                    rows, payloads = [], []
                    for item in self.suite_rows:
                        comparison = item.get("comparison")
                        rows.append(
                            dict(
                                przypadek=item["name"],
                                status=item["status"],
                                status_planu=comparison.replanned.get("optimality_status", "")
                                if comparison
                                else "",
                                w_limicie_sto=comparison.replanned.get("within_sto_limit", "")
                                if comparison
                                else "",
                                powod=item.get("reason", ""),
                                metoda=comparison.method if comparison else "",
                                sto=comparison.replanned["sto"] if comparison else "",
                                koniec_min=comparison.replanned["completion_total"]
                                if comparison
                                else "",
                                koszt=comparison.replanned["total_tardiness_cost"]
                                if comparison
                                else "",
                                odpad_arkusza_pct=comparison.replanned.get("sheet_waste_pct", "")
                                if comparison
                                else "",
                                niezaplanowane=comparison.replanned["unscheduled_count"]
                                if comparison
                                else "",
                            )
                        )
                        payloads.append(comparison_payload(comparison) if comparison else item)
                    self._csv(staging / "przeglad_przyczyn.csv", rows)
                    (staging / "przeglad_przyczyn.json").write_text(
                        json.dumps(payloads, ensure_ascii=False, indent=2, allow_nan=False),
                        encoding="utf-8",
                    )
                    series_figure = (
                        build_method_leader_figure(self.study_result)
                        if isinstance(self.study_result, MethodSweepComparison)
                        else build_scenario_suite_figure(self.suite_rows)
                    )
                    series_figure.savefig(staging / "wrazliwosc.png", dpi=150)
                    series_figure.savefig(staging / "wrazliwosc.svg")
                study = getattr(self, "study_result", None)
                if isinstance(study, (EventInteractionComparison, MethodSweepComparison)):
                    payload = (
                        interaction_payload(study)
                        if isinstance(study, EventInteractionComparison)
                        else method_sweep_payload(study)
                    )
                    (staging / "eksperyment.json").write_text(
                        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False),
                        encoding="utf-8",
                    )
                    if isinstance(study, EventInteractionComparison):
                        study_rows = [
                            dict(
                                plan="Stara kolejność"
                                if r["phase"] == "unchanged_order"
                                else "Nowy plan",
                                wskaznik=r["label"],
                                jednostka=r["unit"],
                                bazowy=r["baseline"],
                                tylko_A=r["a"],
                                tylko_B=r["b"],
                                razem_AB=r["ab"],
                                przewidywany_wynik=r["additive_prediction"],
                                efekt_wspolny_I=r["interaction"],
                                porownywalne=r["comparable"],
                                uwagi=r["reason"],
                            )
                            for r in study.metrics
                        ]
                    else:
                        study_rows = [
                            dict(
                                wartosc=p["value"],
                                kryterium=OBJECTIVES[study.objective],
                                liderzy=", ".join(p["leaders"]),
                                wynik=p["score"],
                                mopt_odniesienie=p["reference_score"],
                                minimum_potwierdzone=p["reference_confirmed"],
                                status=p["status"],
                                niedostepne_metody=", ".join(p["unavailable_methods"]),
                            )
                            for p in study.points
                        ]
                    self._csv(staging / "eksperyment.csv", study_rows)
                    (staging / "eksperyment_wyjasnienie.txt").write_text(
                        self.study_text.get("1.0", "end"), encoding="utf-8"
                    )
                staging.rename(destination / name)
            self.status_var.set(f"Zapisano porównanie: {destination / name}")
        except (OSError, ValueError, RuntimeError) as exc:
            self.status_var.set(f"Nie zapisano porównania: {exc}")

    @staticmethod
    def _csv(path, rows):
        if not rows:
            return
        columns = list(dict.fromkeys(k for row in rows for k in row))
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, delimiter=";")
            writer.writeheader()
            for row in rows:
                writer.writerow(
                    {
                        k: str(v).replace(".", ",")
                        if isinstance(v, float)
                        else "'" + v
                        if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@"))
                        else v
                        for k, v in row.items()
                    }
                )

    def destroy(self):
        if self._closed:
            return
        self._closed = True
        self._cancel.set()
        for window in self.teaching_windows.values():
            if window.winfo_exists():
                window.destroy()
        for var, trace in getattr(self, "_selection_traces", []):
            var.trace_remove("write", trace)
        if self._poll_timer is not None:
            self.after_cancel(self._poll_timer)
        for timer in (self._chart_layout_timer, self._series_layout_timer):
            if timer is not None:
                self.after_cancel(timer)
        self._executor.shutdown(wait=False, cancel_futures=True)
        if self.figure is not None:
            self.figure.canvas.toolbar = None
            self.figure.clear()
        if self.series_figure is not None:
            self.series_figure.canvas.toolbar = None
            self.series_figure.clear()
        super().destroy()
