"""Deterministic, small teaching cases; BOM examples are our own extensions."""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data/esm/two_stage"


def write(path: Path, rows: list[dict], columns: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def generate(directory: Path = OUTPUT) -> None:
    base = [(10, 150, 50), (20, 30, 40), (100, 110, 20), (50, 60, 70)]
    specs = [
        (
            "01_complete",
            [(p, d, a) for p, d, a in base],
            1,
            "Wszystkie komponenty dostępne; czasy i powierzchnie MPER 2014.",
        ),
        (
            "02_delivery",
            [(6, 12, 60), (4, 15, 40), (3, 20, 40)],
            1,
            "Z2 czeka na dostawę do 30 min; pozostałe zlecenia mogą pracować.",
        ),
        (
            "03_missing",
            [(4, 2, 10, 40), (3, 4, 13, 60), (5, 2, 15, 30), (2, 3, 18, 70), (4, 5, 24, 50)],
            2,
            "Z3 nie ma elementu X; jego częściowa rezerwacja nie blokuje innych.",
        ),
        (
            "04_shared",
            [(3, 2, 8, 50), (4, 3, 10, 50), (2, 4, 14, 40), (5, 2, 18, 60)],
            2,
            "Wspólny zapas: teraz 2 szt., dostawa 3 szt. w 20 min; Z4 pozostaje bez kompletu.",
        ),
        (
            "05_tradeoff",
            [(p, d, a) for p, d, a in base],
            1,
            "Czasy ART3/ESM, powierzchnie MPER 2014, wariant stawek ART3 W5; autorska synteza.",
        ),
    ]
    manifest = []
    for name, data, machines, description in specs:
        rows = []
        for i, values in enumerate(data, 1):
            row = {
                "zlecenie": f"Z{i}",
                "produkt_id": f"P{i}",
                "ilosc_szt": 2 if name == "04_shared" and i <= 2 else 1,
            }
            if machines == 1:
                row.update(
                    czas_obrobki_min=values[0],
                    termin_min=values[1],
                    powierzchnia_arkusza_pct=values[2],
                )
            else:
                row.update(
                    czas_m1_min=values[0],
                    czas_m2_min=values[1],
                    termin_min=values[2],
                    powierzchnia_arkusza_pct=values[3],
                )
            row.update(
                koszt_opoznienia_na_min=10 if name == "05_tradeoff" and i == 3 else 1,
                dopuszczalne_opoznienie_min=10 if name == "05_tradeoff" else 0,
            )
            rows.append(row)
        bom = [
            {
                "produkt_id": r["produkt_id"],
                "component_sku": "SHARED" if name == "04_shared" else "KIT",
                "quantity_per_unit": 1,
            }
            for r in rows
        ]
        inventory = [
            {
                "lot_id": "LOT-NOW",
                "component_sku": "SHARED" if name == "04_shared" else "KIT",
                "quantity": len(rows),
                "available_at_min": 0,
            }
        ]
        if name == "02_delivery":
            bom[1]["component_sku"] = "LATE"
            inventory = [
                {"lot_id": "NOW", "component_sku": "KIT", "quantity": 2, "available_at_min": 0},
                {
                    "lot_id": "DELIVERY",
                    "component_sku": "LATE",
                    "quantity": 1,
                    "available_at_min": 30,
                },
            ]
        if name == "03_missing":
            bom.append({"produkt_id": "P3", "component_sku": "X", "quantity_per_unit": 1})
            inventory[0]["quantity"] = 4
        if name == "04_shared":
            inventory = [
                {"lot_id": "NOW", "component_sku": "SHARED", "quantity": 2, "available_at_min": 0},
                {
                    "lot_id": "DELIVERY",
                    "component_sku": "SHARED",
                    "quantity": 3,
                    "available_at_min": 20,
                },
            ]
        folder = directory / name
        write(folder / f"{name}.csv", rows)
        write(folder / "bom.csv", bom)
        write(folder / "inventory.csv", inventory)
        (folder / "README.md").write_text(
            f"# {name}\n\n{description}\n\n{len(rows)} zlecenia, {machines} maszyna/maszyny. "
            "Dane magazynowe są demonstracyjne. KIT/SHARED to komponenty montażowe; dostępność surowych arkuszy jest założeniem modelu publikacji. "
            "Rezerwacje porządkujemy po terminie, następnie identyfikatorze, a partie po chwili dostępności i numerze. "
            "Pliki nie są zmieniane przez obliczenia.\n",
            encoding="utf-8",
        )
        manifest.append(
            {
                "id": name,
                "file": f"{name}/{name}.csv",
                "machines": machines,
                "jobs": len(rows),
                "description": description,
                "synthetic_components": True,
            }
        )
    (directory / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    generate()
