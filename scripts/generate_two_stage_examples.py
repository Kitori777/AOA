"""Deterministic, small teaching cases; BOM examples are our own extensions."""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data/esm/two_stage"

# One source of data for the comparison. None means no stock and no confirmed shipment.
STOCK_EXAMPLES = {
    "10_x123": ((0, 0, 0), "Pełny magazyn. X1, X2 i X3 dostępne od początku."),
    "11_no_x2": ((0, None, 0), "X1 i X3 dostępne. Brak X2 i dostawy do Z2."),
    "12_x2_min4": ((0, 4, 0), "X2 dociera w 4. minucie, podczas wykonania Z1."),
    "13_x2_min6": ((0, 6, 0), "X2 dociera dokładnie przy zakończeniu Z1 w 6. minucie."),
    "14_x2_min8": ((0, 8, 0), "X2 dociera w 8. minucie. Porównaj oczekiwanie z rozpoczęciem Z3."),
    "15_x2_min25": ((0, 25, 0), "Późna dostawa X2 w 25. minucie. Z1 i Z3 można wykonać wcześniej."),
    "16_no_x1": ((None, 0, 0), "Brak X1. Dostępne X2 i X3."),
    "17_no_x3": ((0, 0, None), "Brak X3. Dostępne X1 i X2."),
    "18_only_x2": ((None, 0, None), "Tylko X2 na stanie. Można wykonać wyłącznie Z2."),
    "19_empty": ((None, None, None), "Pusty magazyn bez dostaw. Żadne zlecenie nie może ruszyć."),
}


# Probability of a late shipment and the additional minutes if it is late.
DELIVERY_RISKS = {
    "08_split_delivery": {"PART2": (0.25, 12), "EXTRA": (0.5, 6)},
    "09_missing_x": {"PART2": (0.25, 12)},
    "12_x2_min4": {"LOT-X2": (0.5, 2)},
    "13_x2_min6": {"LOT-X2": (0.5, 2)},
    "14_x2_min8": {"LOT-X2": (0.25, 10)},
    "15_x2_min25": {"LOT-X2": (1.0, 5)},
}


def write(path: Path, rows: list[dict], columns: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def generate(directory: Path = OUTPUT) -> None:
    base = [(10, 150, 50), (20, 30, 40), (100, 110, 20), (50, 60, 70)]
    # M1 and M2 are identical across the pair. Only M3 is added in case 07.
    line = [(2, 9, 2, 13, 40), (6, 2, 11, 15, 60), (3, 7, 3, 14, 30), (4, 3, 6, 22, 50)]
    gated = [(2, 3, 5, 12, 50), (3, 4, 2, 14, 50), (4, 1, 4, 17, 40), (1, 5, 3, 20, 60)]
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
        (
            "06_line_m2",
            [(a, b, d, area) for a, b, _, d, area in line],
            2,
            "Pełny magazyn. Porównaj oczekiwanie na M2 i karę za Z2 z przykładem 07.",
        ),
        (
            "07_line_m3",
            line,
            3,
            "Do linii z 06 dochodzi M3. Z2 zajmuje ją przez 11 minut i ma stawkę 5 j.p./min.",
        ),
        (
            "08_split_delivery",
            gated,
            3,
            "Z1 potrzebuje dwóch KIT i jednego X. Drugi KIT dociera w 8. minucie, X w 16.",
        ),
        (
            "09_missing_x",
            gated,
            3,
            "Jak w 08, lecz bez X. Z1 nie pobiera KIT, więc Z2 może ruszyć od razu.",
        ),
    ]
    # Z1 + Z3 fill one sheet. Z2 needs a separate sheet and carries a higher penalty.
    stock_jobs = [(6, 6, 60), (4, 9, 70), (5, 16, 40)]
    specs.extend((name, stock_jobs, 1, desc) for name, (_, desc) in STOCK_EXAMPLES.items())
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
                row.update({f"czas_m{k + 1}_min": values[k] for k in range(machines)})
                row.update(termin_min=values[-2], powierzchnia_arkusza_pct=values[-1])
            row.update(
                koszt_opoznienia_na_min=10 if name == "05_tradeoff" and i == 3 else 1,
                dopuszczalne_opoznienie_min=10 if name == "05_tradeoff" else 0,
            )
            if name in {"06_line_m2", "07_line_m3"} and i == 2:
                row["koszt_opoznienia_na_min"] = 5
            if name in STOCK_EXAMPLES and i == 2:
                row["koszt_opoznienia_na_min"] = 5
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
        if name in {"08_split_delivery", "09_missing_x"}:
            bom[0]["quantity_per_unit"] = 2
            bom.append({"produkt_id": "P1", "component_sku": "X", "quantity_per_unit": 1})
            inventory = [
                {"lot_id": "START", "component_sku": "KIT", "quantity": 1, "available_at_min": 0},
                {"lot_id": "PART2", "component_sku": "KIT", "quantity": 4, "available_at_min": 8},
            ]
            if name == "08_split_delivery":
                inventory.append(
                    {"lot_id": "EXTRA", "component_sku": "X", "quantity": 1, "available_at_min": 16}
                )
        if name in STOCK_EXAMPLES:
            inventory = []
            for k, arrival in enumerate(STOCK_EXAMPLES[name][0], 1):
                bom[k - 1]["component_sku"] = f"X{k}"
                inventory.append(
                    {
                        "lot_id": f"LOT-X{k}",
                        "component_sku": f"X{k}",
                        "quantity": int(arrival is not None),
                        "available_at_min": arrival or 0,
                    }
                )
        risk_note = ""
        if name in DELIVERY_RISKS:
            risk_note = (
                "W Robust Monte Carlo obowiązują następujące założenia dotyczące dostaw.\n\n"
            )
            for lot in inventory:
                probability, delay = DELIVERY_RISKS[name].get(lot["lot_id"], (0, 0))
                lot.update(delay_probability=probability, delay_min=delay)
                if probability:
                    risk_note += f"- {lot['lot_id']} może przyjechać {delay} min później z prawdopodobieństwem {probability:.0%}.\n"
            risk_note += "\nPozostałe metody korzystają z planowanych chwil dostaw.\n\n"
        folder = directory / name
        write(folder / f"{name}.csv", rows)
        write(folder / "bom.csv", bom)
        write(folder / "inventory.csv", inventory)
        (folder / "README.md").write_text(
            f"# {name}\n\n{description}\n\n"
            f"Wczytaj [{name}.csv]({name}.csv). Liczba zleceń wynosi {len(rows)}, "
            f"a liczba maszyn wynosi {machines}. Pozostaw pliki `bom.csv` i `inventory.csv` "
            "w tym samym katalogu.\n\n"
            "Dane magazynowe są demonstracyjne. Program rezerwuje komponenty według terminu "
            "i identyfikatora zlecenia. Partie pobiera według chwili dostępności i numeru. "
            "Obliczenia nie zmieniają plików.\n\n"
            f"{risk_note}"
            "[Instrukcja i oczekiwane wyniki](../README.md)\n",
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
