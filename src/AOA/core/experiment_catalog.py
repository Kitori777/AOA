"""Teaching examples in presentation order. Captions describe the question, not the answer."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Experiment:
    file: str
    title: str
    hint: str


EXPERIMENTS = (
    Experiment(
        "most_3m.csv",
        "MOST i MOpt na trzech maszynach",
        "Porównaj pierwszą kolejność MOST z końcowymi planami MOST i MOpt.",
    ),
    Experiment(
        "two_thresholds.csv",
        "MOpt-ε • kiedy wystarczą trzy arkusze?",
        "Zwiększaj ε od 0 do 10 min. Sprawdź, przy jakich wartościach zmienia się liczba arkuszy.",
    ),
    Experiment(
        "grace.csv",
        "Koszt czy termin? Pięć minut tolerancji",
        "Z1 ma pięć minut tolerancji. Sprawdź różnicę między najmniejszym STO i najmniejszą karą.",
    ),
    Experiment(
        "eco_tie.csv",
        "ECO Waste • zero spóźnień, różny odpad",
        "Porównaj odpad po zmianach aluminium na miedź i odwrotnie.",
    ),
    Experiment(
        "shared_risk.csv",
        "Dwie kolejki • jedna dostawa czy dwie?",
        "Bez zakupu brakuje X2 dla Z2 i Z3. W gotowym badaniu porównaj jedną partię z dwiema przy p = 0%.",
    ),
    Experiment(
        "06_remis.csv",
        "Remis MOST i MOpt • różne kolejności",
        "Sprawdź, czy obie metody uzyskują to samo STO, choć inaczej ustawiają każde zlecenie.",
    ),
    Experiment(
        "07_najkrotsze.csv",
        "MO • najkrótsze zlecenie opóźnia resztę",
        "Porównaj MO, MT, MZO i MOpt. Najkrótsze Z1 ma najpóźniejszy termin.",
    ),
    Experiment(
        "08_trzeci_etap.csv",
        "MOpt • dwa etapy kontra trzy",
        "Porównaj M1–M2 z M1–M3. Trzecia maszyna to dodatkowa operacja każdego zlecenia.",
    ),
    Experiment(
        "09_czekanie.csv",
        "Dwie kolejki • czy opłaca się czekać na X2?",
        "Z1, Z3 i Z4 są gotowe. Z2 czeka na X2 do 2. minuty. Porównaj start od razu z oczekiwaniem.",
    ),
    Experiment(
        "10_dostawcy.csv",
        "Dostawcy • tani zakup, wysoka kara",
        "Porównaj planową dostawę i dwie oferty zakupu X2. Koszt łączny obejmuje zakup i kary za spóźnienie.",
    ),
    Experiment(
        "11_zapas_czasu.csv",
        "Awaria M1 • ile postoju pochłonie zapas czasu?",
        "M1 zatrzymuje się w 3. minucie. Sprawdź, kiedy przestój zacznie opóźniać pracę M2.",
    ),
    Experiment(
        "12_minuta_awarii.csv",
        "Awaria M1 • 5 czy 6 minut naprawy?",
        "Po 3 minutach Z3 jest już rozpoczęte. Porównaj najlepszą z 24 kolejności pozostałych zleceń dla obu napraw.",
    ),
    Experiment(
        "13_arkusze_kary.csv",
        "MOpt-ε • mniej arkuszy, wyższe kary",
        "Zestaw liczbę arkuszy i wysokość kar przy ε = 0 oraz ε = 10 min.",
    ),
    Experiment(
        "14_robust.csv",
        "Robust MC kontra MOpt • częste awarie",
        "W gotowym badaniu porównaj średnie STO MOpt i Robust MC przy p = 0% oraz 100%. Każdy poziom obejmuje 200 prób.",
    ),
    Experiment(
        "15_przezbrojenia.csv",
        "Przezbrojenia • A–B–A czy A–A–B?",
        "Z1 i Z3 to produkt A, a Z2 i Z4 produkt B. Zmiana A → B trwa 5 min, B → A trwa 12 min.",
    ),
)

BY_FILE = {case.file: case for case in EXPERIMENTS}
EXPERIMENT_LABELS = {
    case.file: f"Eksperyment {i:02d} | {case.title}" for i, case in enumerate(EXPERIMENTS, 1)
}
