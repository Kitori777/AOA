"""Select diagrams from one or more completed analyses in this session."""

from __future__ import annotations

from collections.abc import Callable
from tkinter import ttk

import customtkinter as ctk

from AOA.gui.engineering_exports import METHOD_LABELS
from AOA.gui.engineering_trees import TreeView


class TreeBrowser(ctk.CTkToplevel):
    def __init__(self, parent, history: list[list[TreeView]], show: Callable):
        super().__init__(parent)
        self.title("Drzewa i ścieżki planów · historia obliczeń")
        self.geometry("1140x580")
        self.minsize(800, 420)
        self._show = show
        self._views: dict[str, TreeView] = {}
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(
            self,
            text="Kliknij wiersz, aby zaznaczyć lub odznaczyć widok. Możesz łączyć różne przykłady z tej sesji.",
            font=("Segoe UI", 14, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=16, pady=12)
        frame = ttk.Frame(self)
        frame.grid(row=1, column=0, sticky="nsew", padx=16)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        columns = {
            "run": ("Nr", 42),
            "example": ("Przykład", 350),
            "method": ("Metoda", 158),
            "view": ("Widok", 155),
            "machines": ("Maszyny", 74),
            "value": ("Wynik", 126),
            "order": ("Kolejność wykonania", 245),
        }
        self.table = ttk.Treeview(
            frame, columns=tuple(columns), show="headings", style="Esm.Treeview", selectmode="none"
        )
        for key, (title, width) in columns.items():
            self.table.heading(key, text=title)
            self.table.column(key, width=width, minwidth=width, stretch=key == "example")
        self.table.grid(row=0, column=0, sticky="nsew")
        for vertical in (True, False):
            axis = "y" if vertical else "x"
            bar = ttk.Scrollbar(
                frame,
                orient="vertical" if vertical else "horizontal",
                command=getattr(self.table, axis + "view"),
            )
            bar.grid(row=int(not vertical), column=int(vertical), sticky="ns" if vertical else "ew")
            self.table.configure(**{axis + "scrollcommand": bar.set})
        self.table.bind("<Button-1>", self._click)
        self.table.bind("<space>", lambda _: self._toggle(self.table.focus()))
        self.table.bind("<Return>", lambda _: self._open())
        self.table.bind("<<TreeviewSelect>>", lambda _: self._refresh())
        self.status = ctk.StringVar()
        ctk.CTkLabel(self, textvariable=self.status, anchor="w").grid(
            row=2, column=0, sticky="ew", padx=16, pady=6
        )
        controls = ctk.CTkFrame(self, fg_color="transparent")
        controls.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 14))
        self.open_button = ctk.CTkButton(controls, text="Pokaż wybrane", command=self._open)
        self.open_button.pack(side="right")
        ctk.CTkButton(
            controls,
            text="Odznacz wszystko",
            fg_color="#155e75",
            command=lambda: self.table.selection_set(()),
        ).pack(side="right", padx=10)
        self.reload(history)
        self.lift()

    def reload(self, history: list[list[TreeView]]) -> None:
        selected = {id(self._views[item]) for item in self.table.selection()}
        self.table.delete(*self.table.get_children())
        self._views.clear()
        for number in range(len(history), 0, -1):
            for view in history[number - 1]:
                item = self.table.insert(
                    "",
                    "end",
                    values=(
                        number,
                        view.example,
                        METHOD_LABELS[view.method],
                        view.variant,
                        view.machines,
                        view.metric,
                        view.order,
                    ),
                )
                self._views[item] = view
                if id(view) in selected:
                    self.table.selection_add(item)
        self.table.yview_moveto(0)
        self._refresh()

    def _click(self, event):
        item = self.table.identify_row(event.y)
        if item:
            self.table.focus_set()
            self.table.focus(item)
            self._toggle(item)
            return "break"
        return None

    def _toggle(self, item):
        if not item:
            return
        if item not in self.table.selection() and len(self.table.selection()) >= 4:
            self.status.set("Możesz porównać do 4 widoków. Odznacz jeden z wybranych.")
            return
        self.table.selection_toggle(item)

    def _refresh(self):
        count = len(self.table.selection())
        self.status.set(
            f"Wybrano {count} z 4  ·  Jeden widok otwiera się osobno, od 2 do 4 obok siebie."
        )
        self.open_button.configure(
            text="Otwórz" if count < 2 else f"Porównaj ({count})",
            state="normal" if count else "disabled",
        )

    def _open(self):
        if selected := self.table.selection():
            self._show([self._views[item] for item in selected])
