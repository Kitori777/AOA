"""Configurable 2 × 2 Gantt comparison for engineering mode."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import Future
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import filedialog, messagebox

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

from AOA.config import BASE_DIR, DATA_DIR
from AOA.core.esm_project import ESM_NOMINAL_METHODS
from AOA.gui.engineering_charts import build_esm_gantt_grid_figure
from AOA.gui.engineering_exports import METHOD_LABELS


class GanttComparisonWindow(ctk.CTkToplevel):
    def __init__(
        self,
        parent,
        results: list[dict],
        *,
        methods: Sequence[str] = (),
        load_methods: Callable[[list[str]], Future] | None = None,
        on_job: Callable[[str], None] | None = None,
    ):
        super().__init__(parent)
        self.title("Porównanie harmonogramów Gantta (2 × 2)")
        self.geometry("1280x860")
        self.minsize(900, 600)
        self._by_method = {result["method"]: result for result in results}
        self._load_methods = load_methods
        self._on_job = on_job
        self._highlight = None
        self._future: Future | None = None
        self._poll_timer = None
        self._layout_timer = None
        self._closed = False
        self.results = [self._by_method[m] for m in ESM_NOMINAL_METHODS if m in self._by_method][:4]
        self.figure = None
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 4))
        header.grid_columnconfigure(tuple(range(4)), weight=1)
        ctk.CTkLabel(header, text="Metody na wykresie · wybierz od 1 do 4").grid(
            row=0, column=0, columnspan=4, sticky="w"
        )
        self.apply_button = ctk.CTkButton(header, text="Pokaż wybrane", command=self.apply_selection)
        self.apply_button.grid(row=1, column=4, padx=(10, 0), pady=3, sticky="ew")
        self.export_button = ctk.CTkButton(
            header, text="Zapisz układ", command=self.export_all, state="disabled"
        )
        self.export_button.grid(row=2, column=4, padx=(10, 0), pady=3, sticky="ew")
        selected = {result["method"] for result in self.results}
        self.method_vars = {}
        for index, method in enumerate(methods or tuple(self._by_method)):
            variable = ctk.BooleanVar(value=method in selected)
            self.method_vars[method] = variable
            ctk.CTkCheckBox(
                header, text=METHOD_LABELS[method], variable=variable
            ).grid(row=1 + index // 4, column=index % 4, sticky="w", pady=3)

        frame = ctk.CTkFrame(self, fg_color="#071019")
        frame.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(1, weight=1)
        self._chart_frame = frame
        self._toolbar_frame = ctk.CTkFrame(frame, fg_color="#071019")
        self._toolbar_frame.grid(row=0, column=0, sticky="ew")
        self.canvas = None
        self.toolbar = None
        ctk.CTkLabel(
            self,
            text="Czerwone obramowanie: opóźnienie. Linie kropkowane: terminy. "
            "Linie przerywane: terminy z tolerancją kary.",
            wraplength=1000,
            text_color="#cbd5e1",
        ).grid(row=2, column=0, sticky="ew", padx=12, pady=(4, 8))
        self.export_status = ctk.StringVar(value="Wybierz metody i kliknij Pokaż wybrane.")
        ctk.CTkLabel(self, textvariable=self.export_status, anchor="w", wraplength=1100).grid(
            row=3, column=0, sticky="ew", padx=12, pady=(0, 8)
        )
        if self._on_job is not None:
            self.operation_status = ctk.StringVar(value="Najedź na operację. Kliknij, aby wyróżnić zlecenie.")
            ctk.CTkLabel(self, textvariable=self.operation_status, anchor="w", wraplength=1100).grid(
                row=4, column=0, sticky="ew", padx=12, pady=4
            )
        if self.results:
            self._draw_grid(list(selected))
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.lift()

    def apply_selection(self) -> None:
        methods = [method for method, variable in self.method_vars.items() if variable.get()]
        if not 1 <= len(methods) <= 4:
            self.export_status.set("Zaznacz od 1 do 4 metod.")
            return
        missing = [method for method in methods if method not in self._by_method]
        if not missing:
            self._draw_grid(methods)
            return
        if self._load_methods is None:
            return
        self._future = self._load_methods(missing)
        self.apply_button.configure(state="disabled")
        self.export_status.set("Obliczanie harmonogramów…")
        self._poll_timer = self.after(60, lambda: self._poll_methods(methods))

    def _poll_methods(self, methods: list[str]) -> None:
        self._poll_timer = None
        if not self._future.done():
            self._poll_timer = self.after(60, lambda: self._poll_methods(methods))
            return
        try:
            self._by_method.update((result["method"], result) for result in self._future.result())
            self._draw_grid(methods)
        except Exception as exc:
            self.export_status.set(f"Nie udało się obliczyć harmonogramów. {exc}")
        finally:
            self._future = None
            self.apply_button.configure(state="normal")

    def _draw_grid(self, methods: list[str]) -> None:
        self.results = [self._by_method[m] for m in ESM_NOMINAL_METHODS if m in methods]
        if self.canvas is not None:
            self.toolbar.destroy()
            self.canvas.get_tk_widget().destroy()
        self.figure = build_esm_gantt_grid_figure(self.results)
        if self._on_job is not None:
            for axis in self.figure.axes[1:len(self.results)]:
                axis.sharex(self.figure.axes[0])
        self.canvas = FigureCanvasTkAgg(self.figure, master=self._chart_frame)
        widget = self.canvas.get_tk_widget()
        widget.configure(background="#071019", highlightthickness=0)
        widget.grid(row=1, column=0, sticky="nsew")
        widget.bind("<Configure>", self._schedule_layout, add="+")
        self.toolbar = NavigationToolbar2Tk(self.canvas, self._toolbar_frame)
        self.toolbar.update()
        if self._on_job is not None:
            self.canvas.mpl_connect("motion_notify_event", self._inspect_operation)
            self.canvas.mpl_connect("button_release_event", self._select_operation)
            self.highlight_job(self._highlight)
        self._layout()
        self.export_button.configure(state="normal")
        self.export_status.set("Układ można zapisać w PNG i SVG.")

    def highlight_job(self, job):
        self._highlight = job
        if self._on_job is None or self.figure is None:
            return
        for axis in self.figure.axes:
            for bar in axis.patches:
                if bar.get_gid():
                    bar.set_alpha(1 if not job or bar.get_gid() == job else 0.26)
        self.canvas.draw_idle()

    def _operation_at(self, event):
        axis = event.inaxes
        if axis is None or not axis.axison:
            return None
        bar = next((p for p in axis.patches if p.get_gid() and p.contains(event)[0]), None)
        if bar is None:
            return None
        result = self.results[self.figure.axes.index(axis)]
        machine = round(bar.get_y() + bar.get_height() / 2)
        name = axis.get_yticklabels()[machine].get_text()
        return next((step for step in result["steps"] if str(step["job_id"]) == bar.get_gid()
                     and f"M{step['machine_id']}" == name), None)

    def _inspect_operation(self, event):
        step = self._operation_at(event)
        if step is None:
            return
        deadline = step.get("deadline", step.get("deadline_min"))
        due = f"{deadline:g} min" if deadline is not None else "—"
        self.operation_status.set(
            f"{step['job_id']} · M{step['machine_id']} · Start: {step['start_time']:g} min · "
            f"Koniec: {step['completion_time']:g} min · Termin: {due} · "
            f"Kara: {step.get('tardiness_cost', 0):g} j.p."
        )

    def _select_operation(self, event):
        if not self.toolbar.mode and (step := self._operation_at(event)):
            job = str(step["job_id"])
            self._on_job(None if job == self._highlight else job)

    def export_all(self) -> None:
        selected = filedialog.askdirectory(
            parent=self, title="Wybierz folder na Gantty", initialdir=str(BASE_DIR), mustexist=True
        )
        if not selected:
            return
        self.export_button.configure(state="disabled")
        written: list[Path] = []
        bundle: Path | None = None
        try:
            directory = Path(selected).resolve()
            if directory.is_relative_to((DATA_DIR / "esm").resolve()):
                raise ValueError(
                    "Zapisz wykresy poza data/esm, aby zachować folder danych wejściowych."
                )
            # Render first; a failed render must not leave a half-written export.
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            with TemporaryDirectory(prefix=".esm-gantty-", dir=directory) as temporary:
                staging = Path(temporary)
                for extension in ("png", "svg"):
                    self.figure.savefig(staging / f"gantty_01.{extension}", dpi=150)
                candidate = directory / f"esm_gantty_{stamp}"
                candidate.mkdir()
                bundle = candidate
                for source in sorted(staging.iterdir()):
                    destination = bundle / source.name
                    source.rename(destination)
                    written.append(destination)
            self.export_status.set(f"Zapisano {len(written)} plików: {bundle}")
        except (OSError, ValueError, RuntimeError) as exc:
            for path in written:
                path.unlink(missing_ok=True)
            if bundle is not None and bundle.is_dir():
                bundle.rmdir()
            self.export_status.set("Eksport nie został ukończony.")
            messagebox.showerror("Eksport Ganttów", str(exc), parent=self)
        finally:
            self.export_button.configure(state="normal")

    def _schedule_layout(self, _event) -> None:
        if self._layout_timer is not None:
            self.after_cancel(self._layout_timer)
        self._layout_timer = self.after(100, self._layout)

    def _layout(self) -> None:
        if self._layout_timer is not None:
            self.after_cancel(self._layout_timer)
            self._layout_timer = None
        self.figure.tight_layout(rect=(0, 0.055, 1, 0.95), h_pad=3, w_pad=2)
        self.canvas.draw_idle()

    def destroy(self) -> None:
        if self._closed:
            return
        self._closed = True
        for timer in (self._layout_timer, self._poll_timer):
            if timer is not None:
                self.after_cancel(timer)
        if self._future is not None:
            self._future.cancel()
        super().destroy()
