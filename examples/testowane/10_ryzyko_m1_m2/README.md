# Monte Carlo na istniejących danych AOA

Te przykłady używają danych z trybu inżynierskiego i celowo dobranych, syntetycznych parametrów awarii. Celem jest porównanie reakcji harmonogramów. Wyników nie należy traktować jako estymacji awaryjności rzeczywistej maszyny.

## A. Taka sama szansa awarii na M1 i M2

Dane pochodzą z zestawu [Wąskie gardło](../../../data/esm/what_if/03_bottleneck/whatif_bottleneck.csv). Kolejność MT wykorzystuje 8 min pracy M1 i 40 min pracy M2. W osobnych wariantach wprowadzono awarie wyłącznie na M1 lub wyłącznie na M2 i ustawiono MTBF na odpowiednio 8 i 40 min. W obu wariantach oczekiwana liczba awarii wynosi 1 na plan, więc teoretyczne prawdopodobieństwo co najmniej jednej awarii wynosi około 63,2%. Średnia naprawa trwa 5 min.

| Profil | Próby z awarią | Bez przesunięcia końca wśród prób z awarią | Średni koniec [min] | P90 końca [min] | P90 STO [min] |
|---|---:|---:|---:|---:|---:|
| Tylko M1 | 63,06% | 60,93% | 43,33 | 47,38 | 29,24 |
| Tylko M2 | 63,06% | 0,00% | 46,94 | 54,22 | 40,25 |

Nominalny koniec to 42 min, a nominalne STO to 8 min. W tym planie M2 pracuje bez przerwy po wejściu pierwszego zlecenia. Zapas między etapami może pochłonąć część przestojów M1. Identyczny model liczby awarii daje więc różny rozkład skutków.

## B. Ten sam nominalny koszt, różna podatność na awarie

Dane pochodzą z zestawu [Uzupełnienie X](../../../data/esm/what_if/02_recovery/whatif_recovery.csv). Porównano MT, kosztowy MOpt i Robust Monte Carlo na obu maszynach przy MTBF 25 min i średniej naprawie 3 min. Wariant **brak X** obejmuje 4 z 5 zleceń. Wariant **uzupełnione X** dopuszcza piąte zlecenie dzięki dodaniu jednej sztuki do partii `MISSING_X` w kopii danych.

| Stan zapasu | Metoda | Zlecenia w planie | Koszt nominalny [j.p.] | Średni koszt [j.p.] | P90 kosztu [j.p.] |
|---|---|---:|---:|---:|---:|
| Brak X | MOpt | 4/5 | 0,00 | 3,30 | 9,83 |
| Brak X | MT | 4/5 | 0,00 | 0,76 | 1,97 |
| Brak X | Robust MC | 4/5 | 0,00 | 0,76 | 1,97 |
| Uzupełnione X | MOpt | 5/5 | 11,35 | 20,37 | 38,01 |
| Uzupełnione X | MT | 5/5 | 21,70 | 31,51 | 52,86 |
| Uzupełnione X | Robust MC | 5/5 | 11,35 | 20,37 | 38,01 |

Przy braku X kosztowy MOpt zwraca kolejność `Z1 → Z4 → Z2 → Z5`, a Robust wybiera kolejność MT `Z1 → Z2 → Z4 → Z5`. Obie kolejności mają nominalny koszt 0 j.p. W symulacji Robust i MT osiągają mniejszy koszt. Po przywróceniu Z3 Robust i MOpt wybrały tę samą kolejność, `Z2 → Z1 → Z3 → Z4 → Z5`. Porównuj metody w obrębie jednego stanu zapasu, ponieważ po uzupełnieniu X zmienia się liczba wykonywanych zleceń.

## Jak odtworzyć

Każdy z ośmiu wierszy opiera się na 20 000 próbach z ziarnem `20261125`. Robust wybiera kolejność spośród kandydatów w osobnej próbie 2500 symulacji z ziarnem `20261123`. Częstości sprawdzono względem rozkładu Poissona. AOA wznawia przerwane operacje, zachowując kolejność zleceń, a czasy napraw mają rozkład lognormalny z domyślną wartością `repair_sigma = 0,35`. [Pełne wyniki CSV](wyniki.csv)

Dodatkowa kontrola użyła trzech niezależnych ziaren walidacyjnych `20261126–20261128`, po 5000 prób dla każdego wiersza. W każdej serii P90 końca był wyższy przy awariach M2 niż M1, a przy braku X P90 kosztu Robust był niższy niż kosztowego MOpt.

```powershell
.\.venv\Scripts\python.exe examples/testowane/10_ryzyko_m1_m2/przelicz.py
```
