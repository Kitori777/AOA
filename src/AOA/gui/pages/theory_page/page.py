from __future__ import annotations

import customtkinter as ctk

from .animation import ModelAnimationCard
from .data import ModelFamily, TheoryModel, find_theory_model, get_theory_models
from .widgets import BLUE, label, make_card


class TheoryPage(ctk.CTkFrame):
    """Jedna strona teorii: wybór modelu i jedna filmowa animacja."""

    def __init__(self, parent):
        super().__init__(parent, fg_color="#08111a")
        self.family = "ml"
        self.models = list(get_theory_models("ml"))
        self.selected_key = self.models[0].key
        self.model_labels: dict[str, str] = {}
        self.family_buttons: dict[str, ctk.CTkButton] = {}
        self.hero_value_labels: dict[str, ctk.CTkLabel] = {}
        self.example_values = {"mt": 0.60, "mo": 0.30, "mzo": 0.10, "gen": 0.20}
        self.esm_comparison = None

        self._build_layout()
        self._show_model(find_theory_model(self.selected_key))

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.page = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.page.grid(row=0, column=0, sticky="nsew", padx=0, pady=0)
        self.page.grid_columnconfigure(0, weight=1)

        header = make_card(self.page, radius=16, fg_color="#0d1a26")
        header.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 6))
        header.grid_columnconfigure(0, weight=1)
        label(header, "Teoria modeli i porownanie harmonogramow", size=24, weight="bold").grid(
            row=0, column=0, sticky="w", padx=24, pady=(14, 2)
        )
        label(
            header,
            "Wybierz animacje modelu albo porownaj cztery harmonogramy ESM na tych samych danych.",
            size=13,
            color="#cbd5e1",
        ).grid(row=1, column=0, sticky="w", padx=24, pady=(0, 14))
        self._build_hero_stats(header)

        top = make_card(self.page, radius=14, fg_color="#0d1a26")
        top.grid(row=1, column=0, sticky="ew", padx=14, pady=(6, 8))
        top.grid_columnconfigure(1, weight=1)

        family_box = ctk.CTkFrame(top, fg_color="transparent")
        family_box.grid(row=0, column=0, sticky="w", padx=12, pady=10)
        self.family_buttons["ml"] = ctk.CTkButton(
            family_box, text="ML", width=150, height=34, command=lambda: self._set_family("ml")
        )
        self.family_buttons["ml"].grid(row=0, column=0, padx=(0, 6))
        self.family_buttons["mh"] = ctk.CTkButton(
            family_box,
            text="Heurystyki",
            width=210,
            height=34,
            command=lambda: self._set_family("mh"),
        )
        self.family_buttons["mh"].grid(row=0, column=1)
        self.family_buttons["line"] = ctk.CTkButton(
            family_box,
            text="Linia produkcyjna",
            width=230,
            height=34,
            command=lambda: self._set_family("line"),
        )
        self.family_buttons["line"].grid(row=0, column=2, padx=(6, 0))
        self.esm_button = ctk.CTkButton(
            family_box,
            text="ESM: 4 Gantty",
            width=160,
            height=34,
            command=self.show_esm_comparison,
        )
        self.esm_button.grid(row=0, column=3, padx=(6, 0))

        label(top, "Animacja lub Gantty 2 x 2", size=12, weight="bold", color="#93c5fd").grid(
            row=0, column=2, sticky="e", padx=18, pady=10
        )

        selector = ctk.CTkFrame(top, fg_color="transparent")
        selector.grid(row=1, column=0, columnspan=3, sticky="ew", padx=12, pady=(0, 10))
        selector.grid_columnconfigure(1, weight=1)
        label(selector, "Wybierz model:", size=12, weight="bold").grid(
            row=0, column=0, padx=(2, 10), pady=6, sticky="w"
        )
        self.model_menu = ctk.CTkOptionMenu(
            selector,
            values=["-"],
            command=self._select_model_label,
            height=38,
            anchor="w",
        )
        self.model_menu.grid(row=0, column=1, sticky="ew", padx=(0, 4), pady=6)

        body = ctk.CTkFrame(self.page, fg_color="transparent")
        self.body = body
        body.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 14))
        body.grid_columnconfigure(0, weight=1)

        self.animation = ModelAnimationCard(body, on_step_changed=self._on_step_changed)
        self.animation.grid(row=0, column=0, sticky="ew")
        self._build_learning_details(body)
        self.bind("<Map>", lambda _event: self.animation.start_autoplay())

    def _build_learning_details(self, parent: ctk.CTkFrame) -> None:
        details = make_card(parent, radius=14, fg_color="#0d1a26")
        self.learning_details = details
        details.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        details.grid_columnconfigure(0, weight=1)
        label(details, "Wyjaśnienie krok po kroku", size=19, weight="bold").grid(
            row=0, column=0, sticky="w", padx=20, pady=(16, 4)
        )
        self.detail_goal = label(details, "", size=12, color="#cbd5e1", wraplength=1380)
        self.detail_goal.grid(row=1, column=0, sticky="w", padx=20, pady=(0, 12))

        formula = ctk.CTkFrame(details, fg_color="#102438", corner_radius=12)
        formula.grid(row=2, column=0, sticky="ew", padx=20, pady=6)
        formula.grid_columnconfigure(0, weight=1)
        label(formula, "Wzór i oznaczenia", size=13, weight="bold", color="#93c5fd").grid(
            row=0, column=0, sticky="w", padx=14, pady=(10, 3)
        )
        self.detail_formula = label(formula, "", size=12, wraplength=1340)
        self.detail_formula.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))

        example = ctk.CTkFrame(details, fg_color="#102438", corner_radius=12)
        example.grid(row=3, column=0, sticky="ew", padx=20, pady=6)
        example.grid_columnconfigure(0, weight=1)
        label(example, "Policzony przykład", size=13, weight="bold", color="#86efac").grid(
            row=0, column=0, sticky="w", padx=14, pady=(10, 3)
        )
        self.detail_example = label(example, "", size=12, wraplength=1340)
        self.detail_example.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))

        label(details, "Pseudokod", size=13, weight="bold", color="#93c5fd").grid(
            row=4, column=0, sticky="w", padx=20, pady=(10, 4)
        )
        self.detail_pseudocode = ctk.CTkTextbox(
            details, height=125, wrap="word", fg_color="#091827", font=("Consolas", 11)
        )
        self.detail_pseudocode.grid(row=5, column=0, sticky="ew", padx=20, pady=(0, 8))
        self.detail_pseudocode.configure(state="disabled")

        decision = ctk.CTkFrame(details, fg_color="#102438", corner_radius=12)
        decision.grid(row=6, column=0, sticky="ew", padx=20, pady=(6, 18))
        decision.grid_columnconfigure(0, weight=1)
        label(decision, "Kiedy użyć i na co uważać", size=13, weight="bold", color="#fbbf24").grid(
            row=0, column=0, sticky="w", padx=14, pady=(10, 3)
        )
        self.detail_decision = label(decision, "", size=12, wraplength=1340)
        self.detail_decision.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))

    def _build_hero_stats(self, parent: ctk.CTkFrame) -> None:
        stats = ctk.CTkFrame(parent, fg_color="transparent")
        stats.grid(row=0, column=1, rowspan=2, sticky="e", padx=18, pady=12)
        for col, (title, value) in enumerate((("Tryb", "ML"), ("Model", "-"), ("Kroki", "12"))):
            card = ctk.CTkFrame(
                stats,
                fg_color="#102438",
                corner_radius=12,
                border_width=1,
                border_color="#26435f",
            )
            card.grid(row=0, column=col, padx=4)
            label(card, title, size=10, color="#93c5fd").grid(
                row=0, column=0, sticky="w", padx=8, pady=(6, 0)
            )
            out = label(card, value, size=12, weight="bold")
            out.grid(row=1, column=0, sticky="w", padx=8, pady=(0, 6))
            self.hero_value_labels[title] = out

    def _set_family(self, family: ModelFamily) -> None:
        self.family = family
        self.models = list(get_theory_models(family))
        self.selected_key = self.models[0].key
        self._show_model(self.models[0])

    def _show_model(self, model: TheoryModel) -> None:
        if self.esm_comparison is not None:
            self.esm_comparison.grid_remove()
        self.animation.grid()
        self.learning_details.grid()
        self.model_menu.configure(state="normal")
        self.esm_button.configure(fg_color="#111f2d")
        self.selected_key = model.key
        self._refresh_model_menu()
        self._refresh_family_buttons()
        self._update_hero_stats(model)
        self._update_learning_details(model)
        self.animation.set_model(model)
        self.animation.set_example_values(self.example_values)

    def show_esm_comparison(
        self,
        path=None,
        machines=3,
        time_mode=None,
        *,
        objective=None,
        penalties=None,
        epsilon_min=10.0,
    ) -> None:
        from AOA.core.esm_costs import job_penalty

        from .esm_comparison import EsmGanttComparison

        if path is None:
            engineering = getattr(self.winfo_toplevel(), "pages", {}).get("EngineeringModePage")
            if engineering is not None:
                path = engineering.path_var.get()
                machines = int(engineering.machine_var.get())
                time_mode = engineering.time_mode_code()
                objective = engineering.objective_code()
                epsilon_min = engineering.epsilon_value()
                penalties = {job.job_id: job_penalty(job) for job in engineering.jobs}
        if self.esm_comparison is None:
            self.esm_comparison = EsmGanttComparison(self.body)
        if path is not None:
            self.esm_comparison.set_context(
                path,
                machines,
                time_mode,
                objective=objective,
                penalties=penalties,
                epsilon_min=epsilon_min,
            )
        self.animation.grid_remove()
        self.learning_details.grid_remove()
        self.model_menu.configure(state="disabled")
        self.esm_button.configure(fg_color=BLUE)
        for button in self.family_buttons.values():
            button.configure(fg_color="#111f2d")
        self.hero_value_labels["Tryb"].configure(text="ESM")
        self.hero_value_labels["Model"].configure(text="4 Gantty")
        self.hero_value_labels["Kroki"].configure(text="—")
        self.esm_comparison.grid(row=0, column=0, sticky="ew")
        self.esm_comparison.run_analysis()

    def _refresh_model_menu(self) -> None:
        self.model_labels = {model.title: model.key for model in self.models}
        values = list(self.model_labels) or ["-"]
        self.model_menu.configure(values=values)
        current = next(
            (model.title for model in self.models if model.key == self.selected_key), values[0]
        )
        self.model_menu.set(current)

    def _select_model_label(self, value: str) -> None:
        key = self.model_labels.get(value)
        if key is not None:
            self._select_model(key)

    def _select_model(self, key: str) -> None:
        self.selected_key = key
        self._show_model(find_theory_model(key))

    def _refresh_family_buttons(self) -> None:
        for key, btn in self.family_buttons.items():
            active = key == self.family
            btn.configure(
                fg_color=BLUE if active else "#111f2d",
                hover_color="#176ab8" if active else "#17324d",
                border_width=1,
                border_color="#5eb1ff" if active else "#28384a",
            )

    def _update_hero_stats(self, model: TheoryModel) -> None:
        mode = {"ml": "ML", "mh": "STO", "tabpfn": "ML", "line": "LINIA"}.get(model.family, "ML")
        self.hero_value_labels["Tryb"].configure(text=mode)
        self.hero_value_labels["Model"].configure(text=model.short_title[:16])
        self.hero_value_labels["Kroki"].configure(text=str(len(model.steps)))

    def _update_learning_details(self, model: TheoryModel) -> None:
        self.detail_goal.configure(
            text=f"Cel: {model.goal}\nMechanizm: {model.algorithm}\nMetryka: {model.metric}"
        )
        formula = model.formula or model.metric
        symbols = f" Oznaczenia: {model.symbols}" if model.symbols else ""
        self.detail_formula.configure(text=formula + symbols)
        self.detail_example.configure(text=model.worked_example or model.result)
        self.detail_pseudocode.configure(state="normal")
        self.detail_pseudocode.delete("1.0", "end")
        self.detail_pseudocode.insert(
            "end", "\n".join(f"{index}. {line}" for index, line in enumerate(model.pseudocode, 1))
        )
        self.detail_pseudocode.configure(state="disabled")
        complexity = model.complexity or "Koszt zależy od wielkości danych i parametrów modelu."
        limitation = model.limitation or model.tip
        self.detail_decision.configure(
            text=f"Złożoność / koszt: {complexity}\nOgraniczenie i wskazówka: {limitation}"
        )

    def _on_step_changed(self, _index: int) -> None:
        return
