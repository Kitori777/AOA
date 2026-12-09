"""Create a validated ESM input file from a local draft."""

from __future__ import annotations

import csv
from pathlib import Path
from tempfile import NamedTemporaryFile
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from AOA.core.esm_project import ESM_MAX_JOBS, ESM_MAX_MACHINES, load_esm_jobs

EXTRA_FIELDS = {
    "Koszty i tolerancje": (
        ("koszt_opoznienia_na_min", "Stawka [j.p./min]"),
        ("dopuszczalne_opoznienie_min", "Tolerancja [min]"),
    ),
    "Odpad arkuszy": (("powierzchnia_arkusza_pct", "Zajętość arkusza [%]"),),
    "Komponenty": (("produkt_id", "Produkt w BOM"), ("ilosc_szt", "Liczba sztuk")),
}
DEFAULTS = {"koszt_opoznienia_na_min": "1", "dopuszczalne_opoznienie_min": "0", "ilosc_szt": "1"}


def save_esm_draft(path: Path, columns: tuple[str, ...], rows: list[dict[str, str]]) -> Path:
    if path.name.casefold() in {"bom.csv", "inventory.csv"}:
        raise ValueError("Wybierz nazwę pliku zleceń inną niż BOM lub magazyn.")
    if "produkt_id" in columns and not all(
        path.with_name(name).is_file() for name in ("bom.csv", "inventory.csv")
    ):
        raise ValueError("Zlecenia z komponentami zapisz w folderze z bom.csv i inventory.csv.")
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", dir=path.parent, encoding="utf-8-sig", newline="", suffix=".tmp", delete=False
        ) as stream:
            temporary = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        load_esm_jobs(temporary)
        temporary.replace(path)
        return path
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class EngineeringCsvEditor(ctk.CTkToplevel):
    def __init__(self, parent, on_saved):
        super().__init__(parent)
        self.title("Nowy plik zleceń CSV")
        self.geometry("900x660")
        self.minsize(720, 470)
        self.on_saved = on_saved
        self.rows = {}
        self.next_id = 1
        self.flow = ctk.StringVar(value="Jeden czas zlecenia")
        self.machines = ctk.StringVar(value="2")
        self.extras = {label: ctk.BooleanVar(value=False) for label in EXTRA_FIELDS}
        self.notice = ctk.StringVar()
        self.grid_columnconfigure((0, 1), weight=1)
        self.grid_rowconfigure(1, weight=1)
        settings = ctk.CTkFrame(self)
        settings.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=12)
        ctk.CTkOptionMenu(
            settings,
            variable=self.flow,
            values=["Jeden czas zlecenia", "Czasy na maszynach"],
            command=self._configure_fields,
        ).grid(row=0, column=0, padx=8, pady=8)
        self.machine_menu = ctk.CTkOptionMenu(
            settings,
            variable=self.machines,
            values=[str(i) for i in range(1, ESM_MAX_MACHINES + 1)],
            command=self._configure_fields,
            width=65,
        )
        self.machine_menu.grid(row=0, column=1, padx=8)
        for column, (label, value) in enumerate(self.extras.items()):
            ctk.CTkCheckBox(
                settings, text=label, variable=value, command=self._configure_fields
            ).grid(row=1, column=column, padx=8, pady=(0, 8), sticky="w")
        listing = ctk.CTkFrame(self)
        listing.grid(row=1, column=0, sticky="nsew", padx=(12, 6), pady=4)
        listing.grid_columnconfigure(0, weight=1)
        listing.grid_rowconfigure(0, weight=1)
        self.table = ttk.Treeview(
            listing, columns=("job", "time", "due"), show="headings", style="Esm.Treeview"
        )
        self.table.grid(row=0, column=0, columnspan=2, sticky="nsew", padx=6, pady=6)
        for name, title, width in (
            ("job", "Zlecenie", 100),
            ("time", "Czas [min]", 145),
            ("due", "Termin [min]", 105),
        ):
            self.table.heading(name, text=title)
            self.table.column(name, width=width, minwidth=70)
        self.table.bind("<<TreeviewSelect>>", self._show_row)
        ctk.CTkButton(listing, text="Dodaj zlecenie", command=self.add_job).grid(
            row=1, column=0, padx=6, pady=8
        )
        ctk.CTkButton(listing, text="Usuń", command=self.remove_job, width=70).grid(
            row=1, column=1, padx=6
        )
        self.form = ctk.CTkScrollableFrame(self, label_text="Szczegóły zlecenia")
        self.form.grid(row=1, column=1, sticky="nsew", padx=(6, 12), pady=4)
        self.form.grid_columnconfigure(1, weight=1)
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=12)
        footer.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            footer, textvariable=self.notice, anchor="w", justify="left", wraplength=480
        ).grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(footer, text="Zapisz i wczytaj CSV…", command=self.save).grid(row=0, column=1)
        self.add_job()
        self._configure_fields()

    def _time_fields(self):
        if self.flow.get() == "Jeden czas zlecenia":
            return (("czas_obrobki_min", "Czas obróbki [min]"),)
        return tuple(
            (f"czas_m{i}_min", f"Czas M{i} [min]") for i in range(1, int(self.machines.get()) + 1)
        )

    def fields(self):
        return (
            ("zlecenie", "Identyfikator"),
            *self._time_fields(),
            ("termin_min", "Termin [min]"),
            *(
                field
                for label, fields in EXTRA_FIELDS.items()
                if self.extras[label].get()
                for field in fields
            ),
        )

    def _configure_fields(self, _value=None):
        self.machine_menu.configure(
            state="normal" if self.flow.get() == "Czasy na maszynach" else "disabled"
        )
        for iid in self.rows:
            self._update_preview(iid)
        self._show_row()

    def _update_preview(self, iid):
        row = self.rows[iid]
        times = " / ".join(row.get(key) or "—" for key, _ in self._time_fields())
        self.table.item(iid, values=(row["zlecenie"], times, row.get("termin_min") or "—"))

    def add_job(self):
        if len(self.rows) >= ESM_MAX_JOBS:
            self.notice.set(f"Możesz dodać do {ESM_MAX_JOBS} zleceń.")
            return
        iid = str(self.next_id)
        self.next_id += 1
        self.rows[iid] = {**DEFAULTS, "zlecenie": f"Z{iid}"}
        self.table.insert("", "end", iid=iid)
        self._update_preview(iid)
        self.table.selection_set(iid)
        self.table.see(iid)
        self._show_row()

    def remove_job(self):
        if selection := self.table.selection():
            del self.rows[selection[0]]
            self.table.delete(selection[0])
            if self.rows:
                self.table.selection_set(next(iter(self.rows)))
            self._show_row()

    def _show_row(self, _event=None):
        for widget in self.form.winfo_children():
            widget.destroy()
        if not (selection := self.table.selection()):
            return
        iid = selection[0]
        for index, (key, title) in enumerate(self.fields()):
            value = ctk.StringVar(value=self.rows[iid].get(key, ""))
            ctk.CTkLabel(self.form, text=title).grid(
                row=index, column=0, sticky="w", padx=6, pady=4
            )
            entry = ctk.CTkEntry(self.form, textvariable=value, width=100)
            entry.grid(row=index, column=1, sticky="ew", padx=6, pady=4)
            value.trace_add(
                "write", lambda *_args, key=key, value=value: self._edit(iid, key, value.get())
            )
        self.notice.set("Wpisz czasy i terminy w minutach.")

    def _edit(self, iid, key, value):
        if iid in self.rows:
            self.rows[iid][key] = value
            self._update_preview(iid)

    def save(self):
        if not self.rows:
            self.notice.set("Dodaj co najmniej jedno zlecenie.")
            return
        selected = filedialog.asksaveasfilename(
            parent=self,
            title="Zapisz dane ESM",
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
            initialfile="zlecenia.csv",
        )
        if selected:
            try:
                saved = save_esm_draft(
                    Path(selected), tuple(key for key, _ in self.fields()), list(self.rows.values())
                )
            except (OSError, ValueError) as exc:
                messagebox.showerror("Nie zapisano CSV", str(exc), parent=self)
                return
            self.on_saved(saved)
            self.destroy()
