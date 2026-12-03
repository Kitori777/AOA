# Przykłady artykułu MPER 2017-0026

Wszystkie pięć wykorzystanych dokumentów jest zebranych w [sources](sources/README.md).

Źródło: A. Jardzioch, R. Dylewski, „Determining the minimum sum of production
order delays in a two-machine system”, Management and Production Engineering
Review 8(3), 2017, 31–39, DOI: 10.1515/mper-2017-0026.

`mper-2017-0026.pdf` jest niezmienioną kopią PDF dostarczonego przez użytkownika.
Przeniesione CSV zachowują dotychczasowe nazwy i zawartość.

| CSV | Tabela danych | Strona PDF | Maszyny | Zlecenia | Minimalne STO [min] |
|---|---:|---:|---:|---:|---:|
| `esm_paper_01.csv` | 1 | 4 | 2 | 3 | 9 |
| `esm_paper_02.csv` | 3 | 5 | 2 | 3 | 6 |
| `esm_paper_03.csv` | 5 | 6 | 2 | 3 | 1 |
| `esm_paper_04.csv` | 7 | 7 | 2 | 4 | 0 |

W przykładzie 4 tabela 7 podaje termin Z4 równy 50 min. Z tą wartością
powstaje 11 bloków. Rysunek 11 podstawia 40 min. Oddzielny plik
[`mper_2017_rys_11.csv`](mper_2017_rys_11.csv) daje 9 bloków i liście B4,
B7 i B9 jak na rysunku. W obu wariantach minimum STO wynosi 0 min.

W programie wybierz przykład oznaczony „MPER 2017”. Odtworzenie publikacji
wymaga dwóch maszyn i **Oryginalnych czasów etapów z pliku**. Wybranie innej
liczby maszyn przelicza czasy w programie i jest osobnym eksperymentem.

STO oznacza sumę dodatnich opóźnień po ostatniej maszynie. Zgodność ze STO
publikacji sprawdzają testy. MOpt dodatkowo rozstrzyga remis odpadem i czasem
zakończenia; nie gwarantuje wybrania identycznej kolejności spośród wszystkich
równorzędnych pod względem STO kolejności pokazanych w publikacji.
