from __future__ import annotations

import json
from concurrent.futures import Future, ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from queue import Empty, SimpleQueue
from time import perf_counter
from tkinter import TclError, filedialog, messagebox, ttk

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

from AOA.config import BASE_DIR, DATA_DIR
from AOA.core.engineering_components import (
    component_queue_state,
    component_sources_json,
    component_status_label,
)
from AOA.core.esm_costs import (
    OBJECTIVES,
    DelayPenalty,
    cost_parameters,
    job_penalty,
    objective_value,
    with_job_penalties,
)
from AOA.core.esm_project import (
    ESM_DEFAULT_SCENARIO,
    ESM_NOMINAL_METHODS,
    ESM_TIME_MODES,
    esm_csv_has_costs,
    esm_method_warnings,
    esm_tree_counts,
    evaluate_esm_methods,
    list_esm_scenarios,
    load_esm_jobs,
    prepare_esm_flow_jobs,
)
from AOA.core.experiment_catalog import BY_FILE
from AOA.core.flowshop import FLOW_METHODS
from AOA.core.monte_carlo import MonteCarloConfig, SimulationControl
from AOA.core.most import MOST_REQUIREMENTS, most_available
from AOA.core.optimization.models import Job
from AOA.core.sheet_waste import waste_description
from AOA.gui.article_tree import tree_branch_views, tree_legend
from AOA.gui.engineering_cost_editor import EngineeringCostEditor
from AOA.gui.engineering_csv_editor import EngineeringCsvEditor
from AOA.gui.engineering_experimental import ExperimentalEngineering, import_error, ranking_note
from AOA.gui.engineering_exports import (
    METHOD_LABELS,
    PROOF_LABELS,
    EngineeringContext,
    comparison_rows,
    component_rows,
    format_result_description,
    most_plan_description,
    operation_rows,
    write_csv,
)
from AOA.gui.engineering_settings import EngineeringSettingsPanel
from AOA.gui.engineering_trees import (
    SOLUTION_TREE,
    TREE_MODES,
    TreeView,
    most_tree_modes,
    tree_views,
)
from AOA.gui.gantt_window import GanttComparisonWindow
from AOA.gui.theme import COLORS
from AOA.gui.tree_browser import TreeBrowser

METHOD_HELP = {
    "MT": "Najpierw zlecenia z najbliższym terminem realizacji.",
    "MO": "Najpierw zlecenia z najkrótszym czasem obróbki.",
    "MZO": "Najpierw zlecenia z najdłuższym czasem obróbki.",
    "MOPT": "Szuka minimum wybranego celu. Wynik pokazuje, czy optimum zostało potwierdzone.",
    "MOST": "Rozgałęzia od końca według opóźnienia i zapasu czasu. " + MOST_REQUIREMENTS,
    "ECO_WASTE": "W celu Odpad poprawia wykorzystanie arkuszy przy limicie STOmin + ε.",
    "COMPONENT_READY_EDD": "Uwzględnia gotowość komponentów i terminy. Bez kompletu komponentów zlecenie nie ruszy.",
    "ROBUST_MC": "Symuluje awarie i opóźnienia dostaw z magazynu. Osobna seria sprawdza wybraną kolejność.",
}


class EngineeringModePage(ctk.CTkFrame):
    """Focused ESM workspace used for the engineering thesis project."""

    def __init__(self, parent):
        super().__init__(parent, fg_color=COLORS["app_bg"])
        self.scenarios = list_esm_scenarios(DATA_DIR / "esm")
        self.scenarios_by_label = {scenario.label: scenario for scenario in self.scenarios}
        default_path = DATA_DIR / "esm" / ESM_DEFAULT_SCENARIO
        default_label = next(
            (scenario.label for scenario in self.scenarios if scenario.path == default_path),
            "START: esm_jobs.csv - jeden czas zlecenia",
        )
        self.scenario_var = ctk.StringVar(value=default_label)
        self.path_var = ctk.StringVar(value=str(default_path))
        self.machine_var = ctk.StringVar(value="3")
        self.time_mode_var = ctk.StringVar(value=ESM_TIME_MODES["total"])
        self.objective_var = ctk.StringVar(value=OBJECTIVES["sto"])
        self.epsilon_var = ctk.StringVar(value="10")
        self.cost_editor: EngineeringCostEditor | None = None
        self.csv_editor: EngineeringCsvEditor | None = None
        self.whatif_window = None
        self.model_var = ctk.StringVar(value="Model: przeplyw M1 -> M2 -> M3")
        self.status_var = ctk.StringVar(value="Gotowe. Wczytaj przyklad ESM i uruchom obliczenia.")
        self.context_var = ctk.StringVar(value="Dane nie zostały jeszcze wczytane.")
        self.activity_var = ctk.StringVar(value="Gotowe do obliczeń.")
        self.method_vars = {
            method: ctk.BooleanVar(value=method in {"MT", "MO", "MZO", "MOPT"})
            for method in ESM_NOMINAL_METHODS
        }
        self.jobs: list[Job] = []
        self.results: list[dict] = []
        self.current_trees: list[TreeView] = []
        self.tree_history: list[list[TreeView]] = []
        self.tree_browser: TreeBrowser | None = None
        self.gantt_window: GanttComparisonWindow | None = None
        self.result_by_iid: dict[str, dict] = {}
        self.analysis_warnings: list[str] = []
        self.method_checkboxes: dict[str, ctk.CTkCheckBox] = {}
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="esm")
        self._future: Future | None = None
        self._generation = 0
        self._loaded_path: str | None = None
        self._loaded_sha256 = ""
        self._loaded_sources_json = "{}"
        self._source_dirty = False
        self._result_context: EngineeringContext | None = None
        self._run_context: EngineeringContext | None = None
        self._analysis_started = 0.0
        self._poll_timer: str | None = None
        self._mc_control = None
        self._running_method = None
        self._method_progress = SimpleQueue()

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.page = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.page.grid(row=0, column=0, sticky="nsew")
        self.page.grid_columnconfigure(0, weight=1)
        self._configure_tree_style()
        self._build_header()
        self._build_source()
        self._build_methods()
        self._build_charts()
        self._build_results()
        self.experimental = ExperimentalEngineering(self, self._header, self._source, self._export_actions)
        self._path_trace = self.path_var.trace_add("write", self._source_path_changed)
        self.after(50, self.load_default_data)

    def _configure_tree_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Esm.Treeview",
            background="#0f172a",
            foreground="#e5eef9",
            fieldbackground="#0f172a",
            rowheight=28,
            borderwidth=0,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Esm.Treeview.Heading",
            background="#17263a",
            foreground="#f8fafc",
            borderwidth=0,
            font=("Segoe UI", 10, "bold"),
        )

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self.page, corner_radius=16, fg_color="#0f1d2b")
        self._header = header
        header.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 7))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header,
            text="Praca inżynierska – szeregowanie zleceń ESM",
            font=("Segoe UI", 24, "bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=0, sticky="w", padx=18, pady=(14, 2))
        ctk.CTkLabel(
            header,
            text=(
                "Wybierz przykład lub własny CSV. Porównuj wyniki, drzewa i wykresy Gantta "
                "dla 1–8 maszyn i maksymalnie 10 zleceń."
            ),
            text_color=COLORS["text_muted"],
        ).grid(row=1, column=0, sticky="w", padx=18, pady=(0, 14))
        ctk.CTkLabel(
            header,
            text="ESM  |  lokalnie i offline",
            fg_color="#0f766e",
            corner_radius=12,
            font=("Segoe UI", 11, "bold"),
        ).grid(row=0, column=1, rowspan=2, padx=18, pady=16)

    def _build_source(self) -> None:
        card = ctk.CTkFrame(self.page, corner_radius=14, fg_color=COLORS["surface"])
        self._source = card
        card.grid(row=1, column=0, sticky="ew", padx=18, pady=7)
        card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(card, text="1. Dane projektu", font=("Segoe UI", 16, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 6)
        )
        ctk.CTkButton(
            card, text="Nowy CSV…", command=self.create_csv, width=108,
            fg_color="transparent", border_width=1, border_color="#37536c",
        ).grid(row=0, column=2, sticky="e", padx=14, pady=(12, 6))
        self.experiment_labels = [
            s.label for s in self.scenarios if s.path.name in BY_FILE
        ]
        self.experiment_filter = ctk.CTkCheckBox(
            card, text=f"Tylko eksperymenty ({len(self.experiment_labels)})",
            command=self.filter_examples,
        )
        self.experiment_filter.grid(row=0, column=1, sticky="e", padx=12, pady=(12, 6))
        self.scenario_label = ctk.CTkLabel(card, text="Przykład", text_color=COLORS["text_muted"])
        self.scenario_label.grid(row=1, column=0, sticky="w", padx=(14, 6), pady=6)
        scenario_values = list(self.scenarios_by_label) or [self.scenario_var.get()]
        self.scenario_menu = ctk.CTkOptionMenu(
            card,
            variable=self.scenario_var,
            values=scenario_values,
            command=self.select_scenario,
        )
        self.scenario_menu.grid(row=1, column=1, columnspan=2, sticky="ew", padx=(6, 14), pady=6)
        ctk.CTkButton(card, text="Wybierz CSV", command=self.choose_file, width=115).grid(
            row=2, column=0, padx=(14, 6), pady=6
        )
        ctk.CTkEntry(card, textvariable=self.path_var).grid(
            row=2, column=1, padx=6, pady=6, sticky="ew"
        )
        ctk.CTkButton(card, text="Wczytaj", command=self.load_selected_data, width=100).grid(
            row=2, column=2, padx=(6, 14), pady=6
        )
        description = ctk.CTkFrame(card, fg_color="transparent")
        description.grid(row=3, column=0, columnspan=3, sticky="ew", padx=14, pady=4)
        description.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(description, textvariable=self.model_var, text_color="#8ddbd1").grid(
            row=0, column=0, sticky="w"
        )
        self.example_hint = ctk.CTkLabel(description, anchor="w", justify="left", wraplength=760)
        self.example_button = ctk.CTkButton(
            description, text="Porównaj warianty", command=self.preview_experiment,
            fg_color="#0f766e", hover_color="#115e59", width=166, height=34,
        )
        self.input_tree = ttk.Treeview(
            card,
            columns=("job", "processing", "deadline", "ready", "material", "rate", "grace", "area"),
            show="headings",
            height=10,
            style="Esm.Treeview",
        )
        for name, title, width in (
            ("job", "Zlecenie", 180),
            ("processing", "Czas obrobki [min]", 210),
            ("deadline", "Wymagany termin [min]", 240),
            ("ready", "Komponenty od [min]", 160),
            ("material", "Material / ksztalt", 180),
            ("rate", "Stawka [j.p./min]", 130),
            ("grace", "Tolerancja [min]", 130),
            ("area", "Powierzchnia [% arkusza]", 180),
        ):
            self.input_tree.heading(name, text=title)
            self.input_tree.column(name, width=width, anchor="center", stretch=True)
        self.input_tree.grid(row=4, column=0, columnspan=3, sticky="ew", padx=14, pady=(6, 12))
        ctk.CTkLabel(
            card,
            textvariable=self.context_var,
            anchor="w",
            justify="left",
            wraplength=1000,
            text_color="#8ddbd1",
        ).grid(row=5, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 12))
        self.component_status_var = ctk.StringVar(value="Pierwsza kolejka — komponenty")
        ctk.CTkLabel(
            card,
            textvariable=self.component_status_var,
            font=("Segoe UI", 14, "bold"),
            wraplength=1100,
            justify="left",
        ).grid(row=6, column=0, columnspan=3, sticky="w", padx=14, pady=8)
        self.component_tree = ttk.Treeview(
            card,
            columns=("job", "product", "quantity", "status", "ready", "missing", "reservations"),
            show="headings",
            height=5,
            style="Esm.Treeview",
        )
        for key, label, width in [
            ("job", "Zlecenie", 85),
            ("product", "Produkt", 85),
            ("quantity", "Ilość", 65),
            ("status", "Komponenty", 160),
            ("ready", "Gotowe od [min]", 120),
            ("missing", "Braki", 160),
            ("reservations", "Rezerwacje partii", 300),
        ]:
            self.component_tree.heading(key, text=label)
            self.component_tree.column(
                key, width=width, anchor="center", stretch=key == "reservations"
            )
        self.component_tree.grid(row=7, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 8))
        scroll = ttk.Scrollbar(card, orient="horizontal", command=self.component_tree.xview)
        self.component_tree.configure(xscrollcommand=scroll.set)
        scroll.grid(row=8, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 8))

    def _build_methods(self) -> None:
        card = ctk.CTkFrame(self.page, corner_radius=14, fg_color=COLORS["surface"])
        card.grid(row=2, column=0, sticky="ew", padx=18, pady=7)
        card.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkLabel(card, text="2. Ustawienia i algorytmy", font=("Segoe UI", 16, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 6)
        )
        self.settings_panel = EngineeringSettingsPanel(
            card,
            machine_var=self.machine_var,
            time_mode_var=self.time_mode_var,
            objective_var=self.objective_var,
            method_vars=self.method_vars,
            on_machine=self._machine_changed,
            on_time_mode=self._time_mode_changed,
            on_objective=self._objective_changed,
            on_costs=self.show_cost_editor,
            on_preset=self.select_method_preset,
            epsilon_var=self.epsilon_var,
            on_epsilon=self._epsilon_changed,
        )
        self.settings_panel.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(8, 10))
        # Keep existing loading, editor and preset entry points on the page.
        self.time_mode_menu = self.settings_panel.time_mode_menu
        self.cost_button = self.settings_panel.cost_button
        self.preset_buttons = self.settings_panel.preset_buttons
        self._method_shells = []
        self._method_notes = []
        for index, method in enumerate(ESM_NOMINAL_METHODS):
            row, column = divmod(index, 2)
            shell = ctk.CTkFrame(card, corner_radius=10, fg_color="#102333")
            shell.grid(row=row + 2, column=column, sticky="nsew", padx=7, pady=6)
            self._method_shells.append(shell)
            checkbox = ctk.CTkCheckBox(
                shell,
                text=METHOD_LABELS[method],
                variable=self.method_vars[method],
                command=self._methods_changed,
                font=("Segoe UI", 13, "bold"),
            )
            checkbox.pack(anchor="w", padx=12, pady=(10, 2))
            self.method_checkboxes[method] = checkbox
            note = ctk.CTkLabel(
                shell,
                text=METHOD_HELP[method],
                text_color=COLORS["text_muted"],
                wraplength=500,
                justify="left",
            )
            note.pack(anchor="w", padx=40, pady=(0, 10))
            self._method_notes.append(note)
            if method == "ROBUST_MC":
                self.mc_iterations = ctk.CTkOptionMenu(
                    shell, values=["1000 prób na serię", "5000 prób na serię", "20000 prób na serię"],
                    command=lambda _: self._clear_results(), width=190,
                )
                self.mc_iterations.pack(anchor="w", padx=40, pady=(0, 10))
                self.mc_disk = ctk.CTkCheckBox(
                    shell, text="Zapisuj i wznawiaj serie z dysku",
                )
                self.mc_disk.pack(anchor="w", padx=40, pady=(0, 12))
        action_row = 2 + (len(ESM_NOMINAL_METHODS) + 1) // 2
        self.run_button = ctk.CTkButton(
            card,
            text="Oblicz i porównaj",
            command=self.run_analysis,
            height=42,
            font=("Segoe UI", 13, "bold"),
        )
        self.run_button.grid(
            row=action_row,
            column=0,
            columnspan=2,
            sticky="ew",
            padx=14,
            pady=(10, 12),
        )
        self.progress = ctk.CTkProgressBar(card, mode="indeterminate")
        self.progress.grid(row=action_row + 1, column=0, columnspan=2, sticky="ew", padx=14)
        self.progress.grid_remove()
        self.activity_label = ctk.CTkLabel(card, textvariable=self.activity_var, anchor="w")
        self.activity_label.grid(
            row=action_row + 2, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 10)
        )
        self._methods_card_wide: bool | None = None
        card.bind("<Configure>", lambda event: self._layout_methods(event.width))

    def _layout_methods(self, width: int) -> None:
        width = int(self._reverse_widget_scaling(width))
        wide = width >= 1060
        columns = 2 if wide else 1
        if wide != self._methods_card_wide:
            self._methods_card_wide = wide
            for index, shell in enumerate(self._method_shells):
                row, column = divmod(index, columns)
                shell.grid(row=row + 2, column=column, columnspan=1 if wide else 2)
            action_row = 2 + (len(ESM_NOMINAL_METHODS) + columns - 1) // columns
            self.run_button.grid(row=action_row)
            progress_visible = bool(self.progress.winfo_manager())
            self.progress.grid_configure(row=action_row + 1)
            if not progress_visible:
                self.progress.grid_remove()
            self.activity_label.grid(row=action_row + 2)
        for note in self._method_notes:
            note.configure(wraplength=max(220, width // columns - 110))

    def _build_charts(self) -> None:
        card = ctk.CTkFrame(self.page, corner_radius=14, fg_color=COLORS["surface"])
        card.grid(row=3, column=0, sticky="ew", padx=18, pady=(7, 16))
        card.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkLabel(card, text="3. Wykresy", font=("Segoe UI", 16, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 2)
        )
        ctk.CTkLabel(
            card,
            text=(
                "W oknie Gantta wybierz do czterech metod do porównania w układzie 2 × 2."
            ),
            text_color=COLORS["text_muted"],
            justify="left",
            wraplength=1100,
        ).grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=(0, 8))

        tree_card = ctk.CTkFrame(card, corner_radius=12, fg_color="#0d2a3a")
        tree_card.grid(row=2, column=0, sticky="nsew", padx=(14, 7), pady=(4, 14))
        gantt_card = ctk.CTkFrame(card, corner_radius=12, fg_color="#102333")
        gantt_card.grid(row=2, column=1, sticky="nsew", padx=(7, 14), pady=(4, 14))
        for chart_card in (tree_card, gantt_card):
            chart_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            tree_card,
            text="Drzewa rozwiązań i ścieżki planów",
            font=("Segoe UI", 14, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 2))
        ctk.CTkLabel(
            tree_card,
            text="MOpt i MOST pokazują rozgałęzienia. Pozostałe metody pokazują kolejne zlecenia.",
            text_color=COLORS["text_muted"],
            justify="left",
            wraplength=520,
        ).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))
        ctk.CTkButton(
            tree_card,
            text="UTWÓRZ DRZEWO MOPT",
            command=self.show_mopt_tree,
            height=44,
            font=("Segoe UI", 13, "bold"),
            fg_color="#0f766e",
            hover_color="#115e59",
        ).grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 14))

        self.most_tree_button = ctk.CTkButton(
            tree_card,
            text="UTWÓRZ DRZEWO MOST",
            command=self.show_most_tree,
            height=44,
            font=("Segoe UI", 13, "bold"),
            fg_color="#0f766e",
            hover_color="#115e59",
        )
        self.most_tree_button.grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 14))

        ctk.CTkLabel(
            gantt_card,
            text="Porównanie harmonogramów Gantta (2 × 2)",
            font=("Segoe UI", 14, "bold"),
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 2))
        ctk.CTkLabel(
            gantt_card,
            text="Przeplyw: kazde zlecenie przechodzi przez wszystkie wybrane maszyny (1-8).",
            text_color=COLORS["text_muted"],
            justify="left",
            wraplength=520,
        ).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))
        ctk.CTkButton(
            tree_card,
            text="WSZYSTKIE DRZEWA I PORÓWNANIE",
            command=self.show_tree_browser,
            height=44,
            font=("Segoe UI", 13, "bold"),
            fg_color="#155e75",
            hover_color="#164e63",
        ).grid(row=4, column=0, sticky="ew", padx=14, pady=(0, 14))

        self.gantt_button = ctk.CTkButton(
            gantt_card,
            text="UTWORZ WYKRESY GANTTA (2 x 2)",
            command=self.show_gantt,
            height=44,
            font=("Segoe UI", 13, "bold"),
            fg_color="#155e75",
            hover_color="#164e63",
        )
        self.gantt_button.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 14))
        ctk.CTkButton(
            gantt_card, text="BADANIE MONTE CARLO I RAPORT",
            command=self.show_study, height=44, fg_color="#0f766e", hover_color="#115e59",
            font=("Segoe UI", 13, "bold"),
        ).grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 14))

        self.whatif_button = ctk.CTkButton(
            card,
            text="CO JEŚLI I DLACZEGO — TERMINY, KOSZTY, DOSTAWY I ODPAD",
            command=self.show_scenarios,
            height=42,
            fg_color="#0f766e",
            hover_color="#115e59",
        )
        self.whatif_button.grid(row=4, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 14))

    def show_study(self) -> None:
        from AOA.gui.engineering_study import StudyWindow

        if self._future is None and self._source_ready():
            StudyWindow(
                self, self._example_label(), Path(self.path_var.get()), list(self.jobs),
                int(self.machine_var.get()), self.time_mode_code(), self.objective_code(),
            )

    def show_scenarios(self) -> None:
        from AOA.core.engineering_scenarios import load_scenario_component_case
        from AOA.gui.engineering_scenarios import EngineeringScenariosWindow

        if self.whatif_window is not None and self.whatif_window.winfo_exists():
            if self.whatif_window.experimental != self.experimental.enabled.get():
                self.whatif_window.destroy()
                self.whatif_window = None
        if self.whatif_window is not None and self.whatif_window.winfo_exists():
            self.status_var.set(
                "Okno co jeśli zachowuje kopię danych z chwili otwarcia. Zamknij je i otwórz ponownie, aby pobrać nowe dane."
            )
            self.whatif_window.lift()
            self.whatif_window.focus_force()
            return
        if not self._source_ready():
            return
        try:
            case = load_scenario_component_case(self.path_var.get(), self.jobs)
            if component_sources_json(self.path_var.get()) != self._loaded_sources_json:
                self._source_path_changed()
                raise ValueError(
                    "Źródła zmieniły się podczas otwierania analizy co jeśli. Wczytaj dane ponownie."
                )
            self.whatif_window = EngineeringScenariosWindow(
                self,
                list(self.jobs),
                n_machines=int(self.machine_var.get()),
                time_mode=self.time_mode_code(),
                objective=self.objective_code(),
                epsilon_min=self.epsilon_value(),
                component_case=case,
                source_label=Path(self.path_var.get()).name,
                **({"experimental": True} if self.experimental.enabled.get() else {}),
            )
            if self.experimental.enabled.get():
                self.experimental.watch(self.whatif_window, self.experimental.context.get())
        except (OSError, ValueError) as exc:
            self.status_var.set(f"Nie otwarto analizy co jeśli: {exc}")

    def _build_results(self) -> None:
        card = ctk.CTkFrame(self.page, corner_radius=14, fg_color=COLORS["surface"])
        card.grid(row=4, column=0, sticky="ew", padx=18, pady=(7, 16))
        card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            card, text="4. Druga kolejka — plan produkcji i wyniki", font=("Segoe UI", 16, "bold")
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 6))
        self.result_tree = ttk.Treeview(
            card,
            columns=(
                "rank",
                "method",
                "tree_blocks",
                "tree_labels",
                "order",
                "sto",
                "cost",
                "finish",
                "waste",
                "p90",
                "p90_cost",
                "time",
                "proof",
                "value",
                "delta",
            ),
            show="headings",
            height=7,
            style="Esm.Treeview",
        )
        self.result_tree.configure(displaycolumns=self.result_tree["columns"][:-2])
        headings = (
            ("rank", "Miejsce", 75),
            ("method", "Metoda", 120),
            ("tree_blocks", "Bloki B", 78),
            ("tree_labels", "Etykiety (Z)", 92),
            ("order", "Kolejnosc", 270),
            ("sto", "Suma opoznien", 145),
            ("cost", "Koszt [j.p.]", 120),
            ("finish", "Koniec [min]", 130),
            ("waste", "Odpad [kg]", 95),
            ("p90", "P90 konca [min]", 120),
            ("p90_cost", "P90 kosztu [j.p.]", 130),
            ("time", "Obliczenia [s]", 110),
            ("proof", "Optimum", 160),
            ("value", "Wartość celu", 140),
            ("delta", "Względem lidera", 305),
        )
        for name, title, width in headings:
            self.result_tree.heading(name, text=title)
            self.result_tree.column(name, width=width, anchor="center", stretch=name == "order")
        self.result_tree.grid(row=1, column=0, sticky="ew", padx=14, pady=6)
        result_scroll = ttk.Scrollbar(card, orient="horizontal", command=self.result_tree.xview)
        self.result_tree.configure(xscrollcommand=result_scroll.set)
        result_scroll.grid(row=2, column=0, sticky="ew", padx=14)
        self.result_tree.bind("<<TreeviewSelect>>", self._on_result_selected)
        self.summary = ctk.CTkTextbox(
            card,
            height=185,
            wrap="word",
            fg_color="#101f2d",
            font=("Segoe UI", 11),
        )
        self.summary.grid(row=3, column=0, sticky="ew", padx=14, pady=6)
        self.summary.insert(
            "1.0", "Po obliczeniu tutaj pojawi sie interpretacja najlepszego wyniku."
        )
        self.summary.configure(state="disabled")
        actions = ctk.CTkFrame(card, fg_color="transparent")
        self._export_actions = actions
        actions.grid(row=4, column=0, sticky="ew", padx=10, pady=6)
        actions.grid_columnconfigure((0, 1, 2), weight=1)
        self.export_buttons = []
        for column, (label, command) in enumerate(
            (
                ("Zapisz porównanie CSV", lambda: self.export_results("comparison")),
                ("Zapisz operacje CSV", lambda: self.export_results("operations")),
                ("Kopiuj opis wyniku", self.copy_result_description),
            )
        ):
            button = ctk.CTkButton(actions, text=label, command=command, state="disabled")
            button.grid(row=0, column=column, sticky="ew", padx=4, pady=4)
            self.export_buttons.append(button)
        ctk.CTkLabel(
            card,
            textvariable=self.status_var,
            text_color="#8ddbd1",
            anchor="w",
        ).grid(row=5, column=0, sticky="ew", padx=14, pady=(6, 12))
        button = ctk.CTkButton(
            actions,
            text="Zapisz kolejkę komponentów CSV",
            command=lambda: self.export_results("components"),
            state="disabled",
        )
        button.grid(row=1, column=0, columnspan=3, sticky="ew", padx=4, pady=4)
        self.export_buttons.append(button)
        self.production_tree = ttk.Treeview(
            card,
            columns=("job", "machine", "ready", "start", "end", "late", "cost"),
            show="headings",
            height=6,
            style="Esm.Treeview",
        )
        for key, label in [
            ("job", "Zlecenie"),
            ("machine", "Maszyna"),
            ("ready", "Komplet od [min]"),
            ("start", "Start [min]"),
            ("end", "Koniec [min]"),
            ("late", "Opóźnienie [min]"),
            ("cost", "Kara [j.p.]"),
        ]:
            self.production_tree.heading(key, text=label)
            self.production_tree.column(key, width=140, anchor="center")
        self.production_tree.grid(row=6, column=0, sticky="ew", padx=14, pady=(0, 12))

    def create_csv(self) -> None:
        if self.csv_editor is not None and self.csv_editor.winfo_exists():
            self.csv_editor.lift()
            return
        self.csv_editor = EngineeringCsvEditor(self, self._open_csv)

    def alice_context(self) -> dict:
        dirty = self._source_dirty
        if self.results and not dirty:
            try:
                self._current_result_context()
            except (OSError, ValueError):
                dirty = True
        return {
            "source": Path(self.path_var.get()).name,
            "machines": self.machine_var.get(),
            "jobs": len(self.jobs),
            "objective": self.objective_code(),
            "generation": self._generation,
            "results": self.results,
            "dirty": dirty,
            "busy": self._future is not None,
        }

    def alice_action(self, name: str) -> str:
        if name == "csv":
            self.create_csv()
            return "Edytor Nowy CSV jest otwarty. Wprowadź zlecenia i wybierz Zapisz i wczytaj CSV."
        if name == "load":
            self.choose_file()
            return self.status_var.get()
        if name == "audit":
            if not self.experimental.enabled.get():
                self.experimental.switch.toggle()
            return "Tryb eksperymentalny jest włączony."
        if name not in {"run", "run_most", "run_mopt", "gantt", "mopt", "most", "scenario"}:
            return "Nie rozpoznaję tej operacji w trybie inżynierskim."
        if not self._source_ready():
            return self.status_var.get()
        if self._future is not None:
            return "Obliczenia już trwają. Poczekaj na wynik i ponów polecenie."
        if name in {"most", "run_most"} and self.most_tree_button.cget("state") == "disabled":
            return MOST_REQUIREMENTS
        if name.startswith("run"):
            method = {"run_most": "MOST", "run_mopt": "MOPT"}.get(name)
            self.run_analysis(required_method=method)
            return self.status_var.get()
        if name == "scenario":
            self.show_scenarios()
            return ("Okno Co jeśli jest otwarte." if self.whatif_window and self.whatif_window.winfo_exists()
                    else self.status_var.get())
        actions = {"gantt": self.show_gantt, "mopt": self.show_mopt_tree, "most": self.show_most_tree}
        actions[name]()
        if self._future is not None:
            return "Najpierw liczę wyniki. Widok otworzy się po zakończeniu obliczeń."
        return {"gantt": "Widok Gantta został wywołany.", "mopt": "Widok drzewa MOpt został wywołany.",
                "most": "Widok drzewa MOST został wywołany."}[name]

    def _open_csv(self, path: str | Path) -> None:
        self.scenario_var.set("Własny plik CSV")
        self.path_var.set(str(path))
        self.load_selected_data()

    def choose_file(self) -> None:
        selected = filedialog.askopenfilename(
            title="Wybierz dane ESM",
            initialdir=str(DATA_DIR / "esm"),
            filetypes=[("CSV", "*.csv")],
        )
        if selected:
            self._open_csv(selected)

    def filter_examples(self) -> None:
        labels = self.experiment_labels if self.experiment_filter.get() else list(self.scenarios_by_label)
        if labels:
            self.scenario_menu.configure(values=labels)
            if self.experiment_filter.get() and self.scenario_var.get() not in labels:
                self.select_scenario(labels[0])

    def preview_experiment(self) -> None:
        if not self._source_ready():
            return
        source = Path(self.path_var.get())
        try:
            if source.stem in ("shared_risk", "14_robust"):
                from AOA.gui.engineering_study import StudyWindow

                window = StudyWindow(
                    self, self._example_label(), source, list(self.jobs),
                    int(self.machine_var.get()), self.time_mode_code(), self.objective_code(),
                )
                if window.example_button is not None:
                    window.example_button.invoke()
            else:
                from AOA.gui.experiment_preview import ExperimentPreview

                ExperimentPreview(self, source)
        except Exception as exc:
            messagebox.showerror("Porównanie wariantów", str(exc), parent=self)

    def select_scenario(self, label: str) -> None:
        scenario = self.scenarios_by_label.get(label)
        if scenario is None:
            return
        path = scenario.path
        self.scenario_var.set(label)
        self.path_var.set(str(path))
        # A scalar CSV must not inherit the stage count of the previous example.
        self.machine_var.set(str(scenario.machine_count))
        self.load_selected_data()
        if self.jobs and path.resolve().is_relative_to((DATA_DIR / "esm/article").resolve()):
            self.method_vars["MOPT"].set(True)

    def load_default_data(self) -> None:
        if Path(self.path_var.get()).is_file():
            self.load_selected_data(show_error=False)

    def _source_path_changed(self, *_args) -> None:
        self.example_hint.grid_remove()
        self.example_button.grid_remove()
        self._generation += 1
        self._source_dirty = True
        self.jobs = []
        self._loaded_path = None
        self._loaded_sha256 = ""
        self._loaded_sources_json = "{}"
        self.settings_panel.refresh([])
        self._clear_results()
        self._replace_rows(self.input_tree, [])
        self._replace_rows(self.component_tree, [])
        self.model_var.set("Dane wymagają ponownego wczytania.")
        self.context_var.set("Zmieniono ścieżkę. Kliknij Wczytaj, aby użyć nowego pliku.")
        self.status_var.set("Zmieniono ścieżkę — najpierw wczytaj dane.")

    def _source_ready(self) -> bool:
        if self._source_dirty:
            self.status_var.set("Najpierw kliknij Wczytaj — ścieżka została zmieniona.")
            return False
        if not self.jobs:
            self.load_selected_data()
        if not self.jobs:
            return False
        try:
            source_changed = self._loaded_sources_json != component_sources_json(
                self.path_var.get()
            )
        except OSError as exc:
            self._source_path_changed()
            self.status_var.set(f"Nie można odczytać danych źródłowych. Wczytaj ponownie. {exc}")
            return False
        if source_changed:
            self._source_path_changed()
            self.status_var.set(
                "Zamówienia, BOM lub magazyn zmieniły się. Kliknij Wczytaj, aby przeliczyć rezerwacje."
            )
            return False
        return True

    def select_method_preset(self, name: str) -> None:
        basic = {"MT", "MO", "MZO", "MOPT"}
        all_methods = set(ESM_NOMINAL_METHODS)
        chosen = {"basic": basic, "extra": all_methods - basic, "all": all_methods}[name]
        for method, variable in self.method_vars.items():
            variable.set(
                method in chosen and self.method_checkboxes[method].cget("state") != "disabled"
            )
        self._methods_changed()

    def _methods_changed(self) -> None:
        self._generation += 1
        self._clear_results()
        self._update_model_label()
        count = sum(variable.get() for variable in self.method_vars.values())
        self.status_var.set(f"Wybrano {count} metod. Uruchom nowe porównanie.")

    def load_selected_data(self, *, show_error: bool = True, time_mode: str | None = None) -> None:
        self.example_hint.grid_remove()
        self.example_button.grid_remove()
        try:
            source = Path(self.path_var.get()).resolve()
            source_bytes = source.read_bytes()
            source_files = component_sources_json(source)
            jobs = load_esm_jobs(source)
            if (
                source.read_bytes() != source_bytes
                or component_sources_json(source) != source_files
            ):
                raise ValueError(
                    "Zamówienia, BOM lub magazyn zmieniły się podczas wczytywania. Wczytaj ponownie."
                )
            self._generation += 1
            self.jobs = jobs
            self._loaded_path = str(source)
            self._loaded_sha256 = sha256(source_bytes).hexdigest()
            self._loaded_sources_json = source_files
            self._source_dirty = False
            sheet_data = all(getattr(job, "sheet_area_pct", None) is not None for job in jobs) and len(
                {job.material for job in jobs if job.stock_status != "UNSCHEDULABLE"}
            ) <= 1
            self.objective_var.set(
                OBJECTIVES[
                    "waste" if sheet_data else "cost" if esm_csv_has_costs(source_bytes) else "sto"
                ]
            )
            if sheet_data:
                self.epsilon_var.set("10")
            self._clear_results()
            flow = bool(jobs[0].machine_times)
            stages = len(jobs[0].machine_times)
            if flow:
                self.machine_var.set(str(stages))
            elif esm_csv_has_costs(source_bytes) or sheet_data:
                self.machine_var.set("1")
            self.time_mode_var.set(ESM_TIME_MODES[time_mode or ("file" if flow else "total")])
            self.time_mode_menu.configure(
                values=[
                    ESM_TIME_MODES[key]
                    for key in (
                        ["total", "per_machine", "file"] if flow else ["total", "per_machine"]
                    )
                ]
            )
            self._update_model_label()
            self.input_tree.heading(
                "processing", text="Czasy M1 / M2 / ... [min]" if flow else "Czas obrobki [min]"
            )
            for method, checkbox in self.method_checkboxes.items():
                if method == "MOST":
                    continue
                enabled = (not flow or method in FLOW_METHODS) and not (
                    sheet_data and method == "ROBUST_MC"
                )
                checkbox.configure(state="normal" if enabled else "disabled")
                if not enabled:
                    self.method_vars[method].set(False)
            self._replace_rows(
                self.input_tree,
                [
                    (
                        job.job_id,
                        " / ".join(f"{t:g}" for t in job.machine_times)
                        if flow
                        else f"{job.processing_time:g}",
                        f"{job.deadline:g}",
                        "BRAK"
                        if job.stock_status == "UNSCHEDULABLE"
                        else f"{job.components_ready_h:g}",
                        " / ".join(filter(None, (job.material, job.shape))) or "-",
                        f"{job_penalty(job).rate_per_min:g}",
                        f"{job_penalty(job).grace_min:g}",
                        f"{getattr(job, 'sheet_area_pct', 0):g}"
                        if getattr(job, "sheet_area_pct", None) is not None
                        else "-",
                    )
                    for job in self.jobs
                ],
            )
            self.mc_iterations.configure(state="disabled" if sheet_data or self._future is not None else "normal")
            self._replace_rows(self.result_tree, [])
            self.result_tree.heading(
                "waste", text="Odpad [% / ark.]" if sheet_data else "Odpad [kg]"
            )
            queue = component_queue_state(self.jobs)
            self.component_status_var.set(
                (
                    "Pierwsza kolejka — sprawdzono BOM i magazyn. Rezerwacje według terminu i identyfikatora. "
                    if queue.verified
                    else "Pierwsza kolejka — dostępność zadeklarowana w CSV, bez weryfikacji BOM. "
                )
                + f"Dopuszczone: {len(queue.admitted)}, zablokowane: {len(queue.blocked)}."
            )
            self._replace_rows(
                self.component_tree,
                [
                    (
                        r["job_id"],
                        r["product_id"] or "—",
                        f"{r['quantity']:g}",
                        component_status_label(r["status"]),
                        f"{r['ready_min']:g}" if r["ready_min"] is not None else "—",
                        r["missing_components"] or "—",
                        "; ".join(
                            f"{a['sku']} ({a['lot_id']}): {a['quantity']:g} "
                            + ("z magazynu" if not a["available_at_min"] else f"od {a['available_at_min']:g} min")
                            + (f" (Robust: {a['delay_probability']:.1%} na +{a['delay_min']:g} min)"
                               if a.get("delay_probability") else "")
                            for a in r["reservations"]
                        )
                        or "—",
                    )
                    for r in sorted(queue.rows, key=lambda row: row.get("queue_position", 0))
                ],
            )
            has_risk = any(a.get("delay_probability") for r in queue.rows for a in r["reservations"])
            hint = " Aby zbadać ryzyko dostaw, wybierz STO lub koszt i zaznacz Robust Monte Carlo." if has_risk else ""
            self.status_var.set(f"Wczytano {len(self.jobs)} zleceń." + hint)
            example = BY_FILE.get(source.name)
            if example and source.is_relative_to((DATA_DIR / "esm/experiments").resolve()):
                self.example_hint.configure(text=example.hint)
                self.example_hint.grid(row=1, column=0, sticky="w", pady=3)
                study = source.stem in ("shared_risk", "14_robust")
                self.example_button.configure(text="Pokaż badanie" if study else "Porównaj warianty")
                self.example_button.grid(row=0, column=1, rowspan=2, sticky="e", padx=6)
        except Exception as exc:
            self._generation += 1
            self.jobs = []
            self._loaded_path = None
            self._loaded_sha256 = ""
            self._source_dirty = True
            self._clear_results()
            self._replace_rows(self.input_tree, [])
            self._replace_rows(self.component_tree, [])
            self.context_var.set(
                "Brak poprawnie wczytanych danych. Popraw ścieżkę i kliknij Wczytaj."
            )
            self.status_var.set("Nie udalo sie wczytac danych ESM.")
            if show_error:
                messagebox.showerror("Dane ESM", import_error(self.path_var.get(), exc)
                                     if self.experimental.enabled.get() else str(exc))

    def _clear_results(self) -> None:
        self.results = []
        self.current_trees = []
        self._result_context = None
        self.result_by_iid = {}
        self.analysis_warnings = []
        self._replace_rows(self.result_tree, [])
        self._replace_rows(self.production_tree, [])
        self._set_summary(
            "Wczytaj dane i uruchom porownanie. Wynik dotyczy wybranej liczby maszyn."
        )
        for button in self.export_buttons:
            button.configure(state="disabled")

    def _set_busy(self, busy: bool) -> None:
        self.mc_disk.configure(state="disabled" if busy else "normal")
        self.mc_iterations.configure(state="disabled" if busy or self.objective_code() == "waste" else "normal")
        self.run_button.configure(state="disabled" if busy else "normal",
                                  text="Oblicz i porównaj", command=self.run_analysis)
        if busy:
            self._analysis_started = perf_counter()
            self.progress.grid()
            self.progress.start()
            self.activity_var.set("Obliczenia trwają: 0.0 s — okno pozostaje aktywne.")
        else:
            self.progress.stop()
            self.progress.grid_remove()
            elapsed = perf_counter() - self._analysis_started
            self.activity_var.set(f"Zakończono obliczenia po {elapsed:.1f} s.")

    def _current_result_context(self) -> EngineeringContext:
        context = self._result_context
        if self._future is not None or not self.results or context is None:
            raise ValueError("Najpierw zakończ obliczenia dla bieżących danych.")
        if (
            self._source_dirty
            or str(Path(self.path_var.get()).resolve()) != context.source_path
            or int(self.machine_var.get()) != context.machine_count
            or self.time_mode_code() != context.time_mode
            or self.objective_code() != context.objective
            or (context.objective == "waste" and self.epsilon_value() != context.epsilon_min)
            or json.loads(context.cost_parameters_json) != cost_parameters(self.jobs)
            or (
                context.source_files_json != "{}"
                and context.source_files_json != component_sources_json(context.source_path)
            )
        ):
            raise ValueError("Wyniki dotyczą poprzednich ustawień. Wczytaj dane i oblicz ponownie.")
        return context

    def export_results(self, kind: str) -> None:
        try:
            context = self._current_result_context()
            rows = {
                "comparison": comparison_rows,
                "operations": operation_rows,
                "components": component_rows,
            }[kind](self.results, context)
            suffix = {
                "comparison": "porownanie",
                "operations": "operacje",
                "components": "komponenty",
            }[kind]
            initial_dir = BASE_DIR / "output"
            selected = filedialog.asksaveasfilename(
                parent=self,
                title="Zapisz wyniki ESM",
                initialdir=str(initial_dir if initial_dir.is_dir() else BASE_DIR),
                initialfile=f"{Path(context.source_path).stem}_{suffix}.csv",
                defaultextension=".csv",
                filetypes=[("CSV dla Excela", "*.csv")],
            )
            if not selected:
                return
            target = Path(selected).resolve()
            if target.is_relative_to((DATA_DIR / "esm").resolve()):
                raise ValueError("Zapisz wyniki poza data/esm, aby zachować dane wejściowe.")
            path = write_csv(target, rows, source_path=context.source_path)
            self.status_var.set(f"Zapisano {len(rows)} wierszy: {path}")
        except (OSError, ValueError) as exc:
            messagebox.showerror("Eksport ESM", str(exc), parent=self)

    def copy_result_description(self) -> None:
        try:
            context = self._current_result_context()
            text = format_result_description(self._selected_result(), context)
            self.clipboard_clear()
            self.clipboard_append(text)
            self.status_var.set("Skopiowano opis wybranego wyniku do schowka.")
        except (OSError, ValueError, TclError) as exc:
            messagebox.showerror("Opis wyniku", str(exc), parent=self)

    def run_analysis(self, *, then=None, required_method: str | None = None) -> None:
        if self._future is not None:
            self.status_var.set("Obliczenia trwaja. Poczekaj na zakonczenie biezacego porownania.")
            return
        started = False
        try:
            if not self._source_ready():
                return
            selected = [method for method in ESM_NOMINAL_METHODS if self.method_vars[method].get()]
            if required_method and required_method not in selected:
                selected.append(required_method)
            if not selected:
                raise ValueError("Wybierz przynajmniej jedna metode.")
            self._clear_results()
            generation = self._generation
            warning_jobs = [j for j in self.jobs if j.stock_status != "UNSCHEDULABLE"]
            prepared = (
                prepare_esm_flow_jobs(
                    warning_jobs,
                    n_machines=int(self.machine_var.get()),
                    time_mode=self.time_mode_code(),
                )
                if warning_jobs
                else []
            )
            self.analysis_warnings = esm_method_warnings(prepared, selected)
            self._run_context = EngineeringContext(
                source_path=self._loaded_path or str(Path(self.path_var.get()).resolve()),
                machine_count=int(self.machine_var.get()),
                time_mode=self.time_mode_code(),
                source_sha256=self._loaded_sha256,
                source_files_json=self._loaded_sources_json,
                objective=self.objective_code(),
                epsilon_min=self.epsilon_value(),
                cost_parameters_json=json.dumps(
                    cost_parameters(self.jobs), ensure_ascii=False, sort_keys=True
                ),
            )
            save_path = Path.home() / ".aoa" / "robust.sqlite3" if self.mc_disk.get() else None
            self._mc_control = SimulationControl(save_path) if "ROBUST_MC" in selected else None
            self.status_var.set(
                "Obliczanie w tle. MOpt i MOST: do 10 s / 100 000 stanów na metodę."
            )
            self._set_busy(True)
            started = True
            self._future = self._executor.submit(
                evaluate_esm_methods,
                list(self.jobs),
                selected,
                n_machines=int(self.machine_var.get()),
                time_mode=self.time_mode_code(),
                objective=self.objective_code(),
                epsilon_min=self.epsilon_value(),
                on_method=self._method_progress.put,
                mc_control=self._mc_control,
                mc_config=MonteCarloConfig(iterations=int(self.mc_iterations.get().split()[0])),
            )
            self._poll_timer = self.after(60, lambda: self._poll_analysis(generation, then))
        except Exception as exc:
            if started and self._future is None:
                self._mc_control = None
                self._set_busy(False)
            messagebox.showerror("Obliczenia ESM", str(exc))
            self.status_var.set("Obliczenia nie zostaly wykonane.")

    def _toggle_mc(self) -> None:
        control = self._mc_control
        if control is not None:
            if control.paused:
                control.resume()
            else:
                control.pause()

    def _poll_analysis(self, generation: int, then) -> None:
        self._poll_timer = None
        future = self._future
        if future is None:
            return
        if not future.done():
            while True:
                try:
                    self._running_method = self._method_progress.get_nowait()
                except Empty:
                    break
            title = METHOD_LABELS.get(self._running_method, "Wyznaczanie minimum STO")
            phase = f"{title} · " if self.experimental.enabled.get() and self._running_method else ""
            self.activity_var.set(phase +
                f"Obliczenia trwają: {perf_counter() - self._analysis_started:.1f} s — "
                "okno pozostaje aktywne."
            )
            control = self._mc_control
            if control is not None:
                done, total = control.progress
                if self._running_method == "ROBUST_MC" and done < total:
                    label = "Wznów Monte Carlo" if control.paused else "Wstrzymaj Monte Carlo"
                    if self.run_button.cget("text") != label:
                        self.run_button.configure(state="normal", command=self._toggle_mc, text=label)
                    state = "Pauza" if control.paused else "Monte Carlo"
                    self.activity_var.set(f"{state} · {done} z {total} prób łącznie z weryfikacją · z dysku {control.restored}")
                elif self.run_button.cget("state") != "disabled":
                    self.run_button.configure(state="disabled", text="Oblicz i porównaj")
            self._poll_timer = self.after(60, lambda: self._poll_analysis(generation, then))
            return
        self._future = None
        restored = self._mc_control.restored if self._mc_control else 0
        self._mc_control = None
        self._running_method = None
        self._method_progress = SimpleQueue()
        self._set_busy(False)
        if generation != self._generation:
            self.status_var.set("Pominieto poprzedni wynik po zmianie danych lub liczby maszyn.")
            return
        try:
            files_changed = (
                self._run_context is not None
                and self._run_context.source_files_json
                != component_sources_json(self.path_var.get())
            )
        except OSError:
            files_changed = True
        if files_changed:
            self._source_path_changed()
            self.status_var.set(
                "Pominieto wynik po zmianie zamówień, BOM lub magazynu. Wczytaj ponownie."
            )
            return
        try:
            self.results = future.result()
            self._result_context = self._run_context
            self._render_result_rows()
            best = self.results[0]
            first_iid = next(iter(self.result_by_iid), "")
            if first_iid:
                self.result_tree.selection_set(first_iid)
            self._set_summary_for_result(best, self.analysis_warnings)
            self.status_var.set(f"Porównano metody ({len(self.results)}). Wyniki są gotowe." +
                                (f" Wczytano z dysku {restored} prób." if restored else ""))
            for button in self.export_buttons:
                button.configure(state="normal")
            self._record_trees()
            if then:
                then()
        except Exception as exc:
            self._clear_results()
            messagebox.showerror("Obliczenia ESM", str(exc))
            self.status_var.set("Obliczenia nie zostaly wykonane.")

    def _render_result_rows(self) -> None:
        previous = self._selected_result() if self.results else None
        self._replace_rows(self.result_tree, [])
        self.result_by_iid.clear()
        sheets = any("sheet_waste_pct" in r for r in self.results)
        self.result_tree.heading("waste", text="Odpad [% / ark.]" if sheets else "Odpad [kg]")
        for index, result in enumerate(self.results, start=1):
            risk = result.get("risk_validation_summary", result.get("risk_summary", {}))
            counts = esm_tree_counts(result)
            iid = self.result_tree.insert(
                "",
                "end",
                values=(
                    index,
                    METHOD_LABELS[result["method"]],
                    counts.get("liscie", "—"),
                    counts.get("etykiety_galezi", "—"),
                    " → ".join(result["scheduled_order"]) or "Brak produkcji",
                    f"{result['sto']:g}",
                    f"{result['total_tardiness_cost']:.2f}",
                    f"{result['completion_total']:g}",
                    (
                        "—" if not result["scheduled_order"] else
                        f"{result['sheet_waste_pct']:g}% / {result['sheets_used']} ark."
                        if "sheet_waste_pct" in result
                        else f"{result.get('total_waste_kg', 0):.2f}"
                    ),
                    f"{risk['p90_makespan_min']:.2f}" if risk.get("available") else "-",
                    f"{risk['p90_tardiness_cost']:.2f}"
                    if risk.get("available") and "p90_tardiness_cost" in risk
                    else "-",
                    f"{result['elapsed_s']:.3f}" if "elapsed_s" in result else "-",
                    {
                        "OPTIMAL_CONFIRMED": "potwierdzone",
                        "GAP_TO_OPTIMUM": "gorszy wynik",
                        "BEST_KNOWN": "niepotwierdzone",
                        "CANDIDATE": "kandydat",
                        "PARTIAL_PLAN": "niepełny, poza limitem STO"
                        if result.get("admitted_optimality_status") == "OUTSIDE_STO_LIMIT"
                        else "plan niepełny",
                        "OUTSIDE_STO_LIMIT": "poza limitem STO",
                        "RISK_ASSESSED": "ocena ryzyka",
                    }.get(result.get("optimality_status", ""), "-"),
                    f"{objective_value(result):g}" if result["scheduled_order"] else "—",
                    ranking_note(result, self.results[0]) if self.experimental.enabled.get() else "",
                ),
            )
            self.result_by_iid[iid] = result
        for iid, result in self.result_by_iid.items():
            if result is previous:
                self.result_tree.selection_set(iid)
                break

    def _example_label(self) -> str:
        source = Path(self._loaded_path or self.path_var.get())
        return next(
            (item.label for item in self.scenarios if item.path.resolve() == source),
            source.name,
        )

    def _record_trees(self) -> None:
        example = self._example_label()
        self.current_trees = [view for result in self.results for view in tree_views(result, example)]
        if self.current_trees:
            self.tree_history.append(self.current_trees)
            if self.tree_browser is not None and self.tree_browser.winfo_exists():
                self.tree_browser.reload(self.tree_history)

    def show_tree_browser(self) -> None:
        if (
            not self.results
            and self._future is None
            and self._source_ready()
            and any(v.get() for v in self.method_vars.values())
        ):
            self.run_analysis(then=self.show_tree_browser)
            return
        if not self.tree_history:
            self.status_var.set("Brak planów. Wybierz metody i sprawdź dostępność zleceń.")
            return
        if self.tree_browser is None or not self.tree_browser.winfo_exists():
            self.tree_browser = TreeBrowser(self, self.tree_history, self._open_tree_views)
        else:
            self.tree_browser.deiconify()
            self.tree_browser.lift()

    def show_mopt_tree(self) -> None:
        self._show_method_tree("MOPT")

    def show_most_tree(self) -> None:
        self._show_method_tree("MOST")

    def _show_method_tree(self, method: str) -> None:
        try:
            if not self._source_ready():
                return
            result = next((r for r in self.results if r["method"] == method), None)
            if result is None:
                self.run_analysis(then=lambda: self._show_method_tree(method), required_method=method)
                return
            if not result.get("flowshop_solution") or not result["scheduled_order"]:
                raise ValueError("Brak dopuszczonych zleceń do drzewa.")
            view = next(
                v for v in self.current_trees if v.method == method and v.variant == SOLUTION_TREE
            )
            self._open_tree_views([view])
        except Exception as exc:
            messagebox.showerror(f"Drzewo {METHOD_LABELS[method]}", str(exc), parent=self)

    def _open_tree_views(self, views: list[TreeView]) -> None:
        single = len(views) == 1
        window = ctk.CTkToplevel(self)
        try:
            comparison = "Porównanie · " + " / ".join(
                dict.fromkeys(METHOD_LABELS[v.method] for v in views)
            ) + " — " + " / ".join(dict.fromkeys(v.example for v in views))
            window.title(views[0].title if single else comparison)
            window.geometry("1180x760" if single else "1380x860")
            window.minsize(900, 600)
            if not single:
                window.grid_columnconfigure((0, 1), weight=1, uniform="panel")
                window.grid_rowconfigure(0 if len(views) <= 2 else (0, 1), weight=1, uniform="row")
            for index, view in enumerate(views):
                panel = window
                if not single:
                    panel = ctk.CTkFrame(window, corner_radius=8)
                    panel.grid(row=index // 2, column=index % 2, sticky="nsew", padx=4, pady=4)
                    panel.pack_propagate(False)
                    ctk.CTkLabel(
                        panel,
                        text=f"{view.title}\nMaszyny: {view.machines} · {view.metric} · {view.order}",
                        font=("Segoe UI", 13, "bold"),
                        wraplength=590,
                    ).pack(fill="x", padx=8, pady=4)
                inspection = None
                if (
                    single
                    and self.experimental.enabled.get()
                    and view.variant in TREE_MODES
                    and any(view is v for v in self.current_trees)
                ):
                    result = next((r for r in self.results if r["method"] == view.method), None)
                    inspection = result
                self._tree_panel(
                    panel,
                    view,
                    compact=not single,
                    inspection=inspection,
                )
            window.lift()
        except Exception as exc:
            window.destroy()
            messagebox.showerror("Drzewa rozwiązań", str(exc), parent=self)

    def show_gantt(self, *, focus_method=None) -> None:
        try:
            if not self._source_ready():
                return
            selected = [method for method in ESM_NOMINAL_METHODS if self.method_vars[method].get()]
            available = {result["method"]: result for result in self.results}
            if any(method not in available for method in selected):
                self.run_analysis(then=lambda: self.show_gantt(focus_method=focus_method))
                return
            methods = [
                method
                for method in ESM_NOMINAL_METHODS
                if self.method_checkboxes[method].cget("state") != "disabled"
            ]
            experimental = self.experimental.enabled.get()
            if experimental and focus_method in available:
                selected = [focus_method, *(m for m in selected if m != focus_method)][:4]
            jobs = list(self.jobs)
            options = {
                "n_machines": int(self.machine_var.get()),
                "time_mode": self.time_mode_code(),
                "objective": self.objective_code(),
                "epsilon_min": self.epsilon_value(),
            }
            self.gantt_window = GanttComparisonWindow(
                self,
                [available[method] for method in selected],
                methods=methods,
                **({"on_job": self.experimental.highlight} if experimental else {}),
                load_methods=lambda missing: self._executor.submit(
                    evaluate_esm_methods, jobs, missing, **options
                ),
            )
            if experimental:
                self.experimental.watch(self.gantt_window, self.experimental.context.get())
                self.gantt_window.highlight_job(self.experimental.highlighted_job)
        except Exception as exc:
            messagebox.showerror("Wykres Gantta", str(exc))

    def _tree_panel(
        self,
        window,
        view: TreeView,
        *,
        compact: bool,
        inspection=None,
    ) -> None:
        figure = view.render()
        branch_views = tree_branch_views(view.nodes, view.render)
        modes = {} if compact else most_tree_modes(view, self.tree_history)
        update_inspector = None
        active_view = view
        toolbar_frame = ttk.Frame(window)
        toolbar_frame.pack(fill="x")
        viewport = ttk.Frame(window)
        footer = ctk.CTkFrame(window, fg_color=COLORS["surface"], corner_radius=8)
        footer.pack(side="bottom", fill="x", padx=8, pady=(2, 6))
        if not compact:
            summary = ctk.CTkLabel(
                footer, font=("Segoe UI", 13, "bold"), anchor="w", justify="left",
                text_color=COLORS["text"], height=21, wraplength=825,
            )
            summary.pack(fill="x", padx=14, pady=(6, 0))
            rule = ctk.CTkLabel(
                footer, font=("Segoe UI", 12), anchor="w", justify="left",
                text_color="#c0cfdd", height=20, wraplength=825,
            )
            rule.pack(fill="x", padx=14)
        legend = ctk.CTkFrame(footer, fg_color="transparent", height=1)
        legend.pack(fill="x", padx=10, pady=(2, 4))

        def refresh_footer() -> None:
            if not compact:
                headline, _, detail = active_view.note.partition("\n")
                summary.configure(text=headline)
                rule.configure(text=detail)
            for widget in legend.winfo_children():
                widget.destroy()
            for label, color in tree_legend(figure):
                if compact:
                    label = label.replace("Opcja odrzucona po sprawdzeniu", "Blok O")
                ctk.CTkLabel(
                    legend, text=label, text_color=color,
                    font=("Segoe UI", 11 if compact else 12, "bold"), height=18,
                ).pack(side="left", padx=4 if compact else 8)
            if not compact:
                ctk.CTkLabel(
                    legend, text="Przeciągnij, aby przesunąć drzewo",
                    font=("Segoe UI", 11), text_color=COLORS["text_muted"], height=18,
                ).pack(side="right", padx=4)

        refresh_footer()
        viewport.pack(fill="both", expand=True, padx=8, pady=4)
        viewport.rowconfigure(0, weight=1)
        viewport.columnconfigure(0, weight=1)
        from tkinter import Canvas

        scroller = Canvas(viewport, background="#f8fafc", highlightthickness=0)
        scroller.grid(row=0, column=0, sticky="nsew")
        horizontal = ttk.Scrollbar(viewport, orient="horizontal", command=scroller.xview)
        vertical = ttk.Scrollbar(viewport, orient="vertical", command=scroller.yview)
        horizontal.grid(row=1, column=0, sticky="ew")
        vertical.grid(row=0, column=1, sticky="ns")
        scroller.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
        host = ttk.Frame(scroller)
        scroller.create_window((0, 0), window=host, anchor="nw")
        full_figure = figure
        base_width, base_height = figure.bbox.size
        base_dpi = figure.dpi
        scale = min(1.0, 1100 / base_width, 570 / base_height)
        figure.set_dpi(base_dpi * scale)
        canvas = FigureCanvasTkAgg(figure, master=host)
        canvas.draw()
        plot = canvas.get_tk_widget()
        plot.pack()
        host.bind("<Configure>", lambda _e: scroller.configure(scrollregion=scroller.bbox("all")))

        def resize_chart(zoom: float, *, overview: bool = False) -> None:
            nonlocal scale
            view_w, view_h = scroller.winfo_width(), scroller.winfo_height()
            old_w, old_h = max(1, plot.winfo_width()), max(1, plot.winfo_height())
            focus_x = scroller.canvasx(view_w / 2) / old_w
            focus_y = scroller.canvasy(view_h / 2) / old_h
            fit = min(1.0, max(1, view_w - 2) / base_width, max(1, view_h - 2) / base_height)
            scale = min(1.0, max(fit, zoom))
            width, height = round(base_width * scale), round(base_height * scale)
            figure.set_dpi(base_dpi * scale)
            figure.set_size_inches(base_width / base_dpi, base_height / base_dpi, forward=False)
            plot.configure(width=width, height=height)
            canvas.draw_idle()

            def restore_view() -> None:
                scroller.configure(scrollregion=(0, 0, width, height))
                scroller.xview_moveto(0 if overview else max(0.0, focus_x - view_w / (2 * width)))
                scroller.yview_moveto(0 if overview else max(0.0, focus_y - view_h / (2 * height)))

            window.after_idle(restore_view)

        def fit_chart() -> None:
            available_width = scroller.winfo_width() - 2
            available_height = scroller.winfo_height() - 2
            if min(available_width, available_height) <= 0:
                return
            resize_chart(
                min(1.0, available_width / base_width, available_height / base_height),
                overview=True,
            )

        toolbar = NavigationToolbar2Tk(canvas, toolbar_frame, pack_toolbar=False)
        if not compact:
            toolbar.pack(side="left", fill="x", expand=True)
        toolbar.update()
        ttk.Button(
            toolbar_frame, text="+", width=4, command=lambda: resize_chart(scale * 1.25)
        ).pack(side="right", padx=2)
        ttk.Button(
            toolbar_frame, text="−", width=4, command=lambda: resize_chart(scale / 1.25)
        ).pack(side="right", padx=2)
        ttk.Button(toolbar_frame, text="100%", command=lambda: resize_chart(1.0)).pack(
            side="right", padx=4
        )
        ttk.Button(toolbar_frame, text="Dopasuj drzewo", command=fit_chart).pack(
            side="right", padx=4
        )
        if branch_views or len(modes) > 1:
            controls = ctk.CTkFrame(window, fg_color="transparent")
            controls.pack(before=viewport, fill="x", padx=8, pady=(4, 0))
            all_branches = "Całe drzewo"
            branch = ttk.Combobox(
                controls,
                values=(all_branches, *branch_views),
                state="readonly",
                width=34,
            )
            branch.set(all_branches)
            full_size = (base_width, base_height, base_dpi)

            def change_branch(_event) -> None:
                nonlocal figure, base_width, base_height, base_dpi
                if branch.get() == all_branches:
                    figure = full_figure
                    base_width, base_height, base_dpi = full_size
                else:
                    figure = branch_views[branch.get()]()
                    base_width, base_height = figure.bbox.size
                    base_dpi = figure.dpi
                canvas.figure = figure
                figure.set_canvas(canvas)
                refresh_footer()
                toolbar.update()
                fit_chart()

            def change_mode(name: str) -> None:
                nonlocal full_figure, full_size, branch_views, active_view
                selected = modes[name]
                active_view = selected
                full_figure = selected.render()
                full_size = (*full_figure.bbox.size, full_figure.dpi)
                branch_views = tree_branch_views(selected.nodes, selected.render)
                previous = branch.get()
                branch.configure(values=(all_branches, *branch_views))
                branch.set(previous if previous in branch_views else all_branches)
                if branch_views:
                    branch.pack(side="left", padx=8)
                else:
                    branch.pack_forget()
                window.title(selected.title)
                if update_inspector:
                    update_inspector(selected.nodes)
                change_branch(None)

            if len(modes) > 1:
                switch = ctk.CTkSegmentedButton(controls, values=list(modes), command=change_mode)
                switch.set(view.variant)
                switch.pack(side="left")
            if branch_views:
                branch.pack(side="left", padx=8)
            branch.bind("<<ComboboxSelected>>", change_branch)

        def fit_initial_view(event) -> None:
            if min(event.width, event.height) > 2:
                scroller.unbind("<Configure>", initial_fit)
                fit_chart()

        initial_fit = scroller.bind("<Configure>", fit_initial_view, add="+")
        if inspection is not None:
            update_inspector = self.experimental.add_tree_inspector(
                window, plot, scroller, canvas, lambda: figure, resize_chart, inspection, view.nodes
            )
        dragging = False

        def start_drag(event) -> None:
            nonlocal dragging
            dragging = not bool(toolbar.mode)
            if dragging:
                scroller.scan_mark(event.x_root, event.y_root)

        def move_drag(event) -> None:
            if dragging and event.state & 0x0100 and not toolbar.mode:
                # Screen coordinates stay stable while the embedded plot moves.
                # Scroll the existing bitmap; do not redraw the Matplotlib tree.
                scroller.scan_dragto(event.x_root, event.y_root, gain=1)

        def stop_drag(_event) -> None:
            nonlocal dragging
            dragging = False

        for widget in (scroller, plot):
            widget.bind("<ButtonPress-1>", start_drag, add="+")
            widget.bind("<Double-Button-1>", start_drag, add="+")
            widget.bind("<Motion>", move_drag, add="+")
            widget.bind("<ButtonRelease-1>", stop_drag, add="+")

    def _set_summary(self, text: str) -> None:
        self.summary.configure(state="normal")
        self.summary.delete("1.0", "end")
        self.summary.insert("1.0", text)
        self.summary.configure(state="disabled")

    def _selected_result(self) -> dict:
        selected = self.result_tree.selection()
        if selected and selected[0] in self.result_by_iid:
            return self.result_by_iid[selected[0]]
        if self.results:
            return self.results[0]
        raise ValueError("Najpierw uruchom porownanie metod.")

    def _on_result_selected(self, _event=None) -> None:
        try:
            self._set_summary_for_result(self._selected_result(), self.analysis_warnings)
        except ValueError:
            return

    def _set_summary_for_result(self, result: dict, warnings: list[str]) -> None:
        lines = [
            f"Metoda: {METHOD_LABELS[result['method']]}",
            f"Kryterium: {OBJECTIVES[result.get('objective', 'sto')]}; koszt: {result.get('total_tardiness_cost', 0):g} j.p.",
            f"Kolejność wykonania: {' → '.join(result['scheduled_order'])}",
            (
                f"STO: {result['sto']:g} min; koniec: {result['completion_total']:g} min; "
                f"{waste_description(result)}."
            ),
        ]
        if result["method"] == "MOST" and "initial_order" in result:
            lines.append(most_plan_description(result))
        if result.get("heuristic_seed"):
            lines.append("Kolejność przed poprawą lokalną: " + " → ".join(result["heuristic_seed"]))
        self._replace_rows(
            self.production_tree,
            [
                (
                    s["job_id"],
                    f"M{s['machine_id']}",
                    f"{s.get('components_ready_min', 0):g}",
                    f"{s['start_time']:g}",
                    f"{s['completion_time']:g}",
                    f"{s.get('tardiness_positive', 0):g}",
                    f"{s.get('tardiness_cost', 0):g}",
                )
                for s in result["steps"]
                if s.get("scheduled", True)
            ],
        )
        if result.get("component_verified"):
            lines.append(
                "Komponenty zarezerwowano wspólnie przed porównaniem metod. "
                + (
                    "Plan niepełny. Wyniki dotyczą tylko dopuszczonych zleceń."
                    if result["unscheduled_count"]
                    else "Wszystkie zlecenia dopuszczono do produkcji."
                )
            )
        if result.get("waste_model") == "sheets" and result.get("minimum_sto_min") is not None:
            lines.append(
                f"STOmin={result['minimum_sto_min']:g} min; ε={result['epsilon_min']:g} min; "
                f"limit STO={result['sto_limit_min']:g} min. "
                + ("Wynik w limicie." if result["within_sto_limit"] else "WYNIK POZA LIMITEM STO.")
            )
        if result.get("model") == "flowshop":
            proof = result.get("admitted_optimality_status", result.get("optimality_status"))
            lines.append(
                f"Liczba maszyn: {result['machine_count']}. "
                + ("Dla dopuszczonych zleceń: " if result["unscheduled_count"] and result["scheduled_order"] else "")
                + PROOF_LABELS.get(proof, "brak oceny optimum") + "."
            )
            if "search_states" in result:
                lines.append(
                    f"{METHOD_LABELS[result['method']]}: "
                    f"{result['search_states']} stanów, {result['search_pruned']} odcięć, "
                    f"{result['elapsed_s']:.3f} s. {result.get('search_stop_reason', '')}"
                )
            lines.append(
                "Opóźnienie liczymy po ostatniej operacji. Kolejność jest wspólna dla wszystkich etapów."
            )
        risk = result.get("risk_summary")
        if risk:
            if risk.get("available"):
                lines.append(
                    f"Wybór planu · {risk['iterations']} prób na kolejność, ziarno {risk['seed']}. "
                    f"Średnie STO {risk['mean_lateness_min']:.2f} min, P90 STO {risk['p90_lateness_min']:.2f} min. "
                    "Gantt przedstawia harmonogram nominalny."
                )
                if "selection_score" in risk:
                    metric, unit = ("kosztu", "j.p.") if risk["selection_metric"] == "cost" else ("STO", "min")
                    lines.append(
                        f"Ocena ryzyka {metric} dla wybranej kolejności wynosi "
                        f"{risk['selection_score']:.3f} {unit} ({result['risk_candidate_count']} wariantów)."
                    )
            else:
                lines.append("Monte Carlo: brak dopuszczonych operacji do symulacji.")
        unscheduled = int(result.get("unscheduled_count", 0))
        validation = result.get("risk_validation_summary", {})
        if validation.get("available") and "mean_tardiness_cost" in validation:
            lines.append(
                f"Koszt w weryfikacji · średnia {validation['mean_tardiness_cost']:.2f} j.p., "
                f"P90 {validation['p90_tardiness_cost']:.2f} j.p."
            )
        if validation.get("available"):
            lines.append(
                f"Niezależna weryfikacja · {validation['iterations']} prób, "
                f"ziarno {validation['seed']}. Średnie STO "
                f"{validation['mean_lateness_min']:.2f} min, P90 STO {validation['p90_lateness_min']:.2f} min. "
                f"Średni czas zakończenia {validation['mean_makespan_min']:.2f} min, "
                f"P90 końca {validation['p90_makespan_min']:.2f} min."
            )
            if validation.get("delivery_lots"):
                lines.append(
                    f"Partie z ryzykiem opóźnienia: {validation['delivery_lots']}. "
                    f"Co najmniej jedna spóźniona dostawa w {validation['delivery_delay_probability']:.1%} prób. "
                    "Wspólna partia ma jeden termin dla wszystkich rezerwacji."
                )
            if validation.get("mean_ci_available"):
                low, high = validation["mean_lateness_ci95_min"]
                lines.append(
                    f"Przybliżony 95% przedział ufności dla średniej STO wynosi "
                    f"od {low:.2f} do {high:.2f} min."
                )
        if unscheduled:
            lines.append(f"Niezaplanowane zlecenia: {unscheduled}.")
            if result.get("blocked_jobs"):
                lines.append("Brak kompletu komponentow: " + ", ".join(result["blocked_jobs"]))
        if self.experimental.enabled.get():
            lines.extend(self.experimental.result_details(result))
            self.experimental.update_result()
        lines.extend(f"Uwaga: {warning}" for warning in warnings)
        self._set_summary("\n".join(lines))

    def time_mode_code(self) -> str:
        return next(
            key for key, label in ESM_TIME_MODES.items() if label == self.time_mode_var.get()
        )

    def _update_model_label(self) -> None:
        machines = int(self.machine_var.get())
        mode = self.time_mode_code()
        explanation = {
            "total": "Czas zlecenia dzielony na etapy podczas obliczen; CSV bez zmian.",
            "per_machine": "Podany czas wykonywany osobno na kazdej maszynie; CSV bez zmian.",
            "file": "Oryginalne czasy etapow z CSV.",
        }[mode]
        self.model_var.set(f"Przeplyw przez {machines} maszyn. {explanation}")
        self.settings_panel.refresh(self.jobs if not self._source_dirty else [])
        admitted = [job for job in self.jobs if job.stock_status != "UNSCHEDULABLE"]
        supported = bool(admitted) and most_available(admitted, machines, self.objective_code())
        state = "normal" if supported else "disabled"
        self.method_checkboxes["MOST"].configure(state=state)
        self.most_tree_button.configure(state=state)
        if not supported:
            self.method_vars["MOST"].set(False)
        if self._loaded_path is not None and not self._source_dirty:
            self.context_var.set(
                f"Wczytano: {self._loaded_path}\n"
                f"Zlecenia: {len(self.jobs)} | Maszyny: {machines} | {ESM_TIME_MODES[mode]}"
                f" | Kryterium: {OBJECTIVES[self.objective_code()]}"
            )

    def _time_mode_changed(self, _value: str) -> None:
        self._generation += 1
        self._clear_results()
        self._update_model_label()
        self.status_var.set("Zmieniono sposob liczenia czasu. Utworz wykres ponownie.")

    def objective_code(self) -> str:
        return next(key for key, label in OBJECTIVES.items() if label == self.objective_var.get())

    def _objective_changed(self, _value: str) -> None:
        self._generation += 1
        self._clear_results()
        sheets = self.objective_code() == "waste"
        self.mc_iterations.configure(state="disabled" if sheets or self._future is not None else "normal")
        self.method_checkboxes["ROBUST_MC"].configure(state="disabled" if sheets else "normal")
        if sheets:
            self.method_vars["ROBUST_MC"].set(False)
        self.result_tree.heading(
            "waste",
            text="Odpad [% / ark.]"
            if sheets
            or (
                self.jobs and all(getattr(j, "sheet_area_pct", None) is not None for j in self.jobs)
            )
            else "Odpad [kg]",
        )
        self._update_model_label()
        self.status_var.set("Zmieniono kryterium. Uruchom porównanie ponownie.")

    def epsilon_value(self) -> float:
        from math import isfinite

        if self.objective_code() != "waste":
            return 10.0
        try:
            value = float(self.epsilon_var.get().replace(",", "."))
        except ValueError:
            raise ValueError("Podaj ε jako nieujemną liczbę minut.") from None
        if not isfinite(value) or value < 0:
            raise ValueError("ε musi być skończoną, nieujemną liczbą minut.")
        return value

    def _epsilon_changed(self) -> None:
        if hasattr(self, "result_tree"):
            self._generation += 1
            self._clear_results()
            self.status_var.set(
                "Zmieniono ε. Oblicz ponownie; stare wyniki i eksport są nieaktualne."
            )

    def show_cost_editor(self) -> None:
        if not self._source_ready():
            return
        if self.cost_editor is not None and self.cost_editor.winfo_exists():
            self.cost_editor.lift()
            return
        generation = self._generation
        self.cost_editor = EngineeringCostEditor(
            self,
            self.jobs,
            lambda parameters: self.apply_cost_parameters(parameters, generation=generation),
        )

    def apply_cost_parameters(
        self, parameters: dict[str, DelayPenalty], *, generation: int | None = None
    ) -> None:
        if (
            self._source_dirty
            or not self.jobs
            or (generation is not None and generation != self._generation)
        ):
            raise ValueError("Zmieniono dane lub ustawienia. Otwórz edytor kosztów ponownie.")
        self.jobs = with_job_penalties(self.jobs, parameters)
        self._generation += 1
        self._clear_results()
        for iid, job in zip(self.input_tree.get_children(), self.jobs, strict=True):
            self.input_tree.set(iid, "rate", f"{job_penalty(job).rate_per_min:g}")
            self.input_tree.set(iid, "grace", f"{job_penalty(job).grace_min:g}")
        self._update_model_label()
        self.status_var.set(
            "Zmieniono parametry kosztów w pamięci. CSV bez zmian; oblicz ponownie."
        )

    def _machine_changed(self, _value: str) -> None:
        if (
            self.jobs
            and self.time_mode_code() == "file"
            and any(len(job.machine_times) != int(self.machine_var.get()) for job in self.jobs)
        ):
            self.time_mode_var.set(ESM_TIME_MODES["total"])
        self._generation += 1
        self._clear_results()
        self._update_model_label()
        self.status_var.set(
            "Zmieniono liczbe maszyn. Czasy przeliczy program; utworz wykres ponownie."
        )

    def show_theory_gantts(self) -> None:
        try:
            if not self._source_ready():
                return
            top = self.winfo_toplevel()
            if hasattr(top, "show") and hasattr(top, "pages"):
                top.show("TheoryPage")
                top.pages["TheoryPage"].show_esm_comparison(
                    self.path_var.get(),
                    int(self.machine_var.get()),
                    self.time_mode_code(),
                    objective=self.objective_code(),
                    epsilon_min=self.epsilon_value(),
                    penalties={job.job_id: job_penalty(job) for job in self.jobs},
                )
            else:
                from AOA.gui.pages.theory_page.esm_comparison import EsmGanttComparison

                window = ctk.CTkToplevel(self)
                window.title("Teoria ESM - cztery Gantty")
                window.geometry("1280x900")
                comparison = EsmGanttComparison(window)
                comparison.pack(fill="both", expand=True)
                comparison.set_context(
                    self.path_var.get(),
                    int(self.machine_var.get()),
                    self.time_mode_code(),
                    objective=self.objective_code(),
                    epsilon_min=self.epsilon_value(),
                    penalties={job.job_id: job_penalty(job) for job in self.jobs},
                )
                comparison.run_analysis()
        except (OSError, ValueError) as exc:
            messagebox.showerror("Porownanie Ganttow", str(exc))

    def destroy(self) -> None:
        self._generation += 1
        if self.whatif_window is not None and self.whatif_window.winfo_exists():
            self.whatif_window.destroy()
        self.path_var.trace_remove("write", self._path_trace)
        if self._poll_timer is not None:
            self.after_cancel(self._poll_timer)
            self._poll_timer = None
        self.progress.stop()
        if self._mc_control is not None:
            self._mc_control.cancel()
        self._executor.shutdown(wait=False, cancel_futures=True)
        super().destroy()

    @staticmethod
    def _replace_rows(tree: ttk.Treeview, rows: list[tuple]) -> None:
        for item in tree.get_children():
            tree.delete(item)
        for row in rows:
            tree.insert("", "end", values=row)
