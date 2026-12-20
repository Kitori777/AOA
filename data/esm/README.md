# Dane trybu pracy inżynierskiej

**BADANIE | X2 na stanie częściowo** obejmuje [dwie maszyny i dwie oferty zakupu](study/study_supply.csv).
[Instrukcja, zapis symulacji i raport PDF](../../examples/badanie_AOA/README.md)
pokazują, jak porównać plany na wspólnych kalendarzach awarii.

**Wszystkie wykorzystane prace:** [pięć dokumentów w jednym folderze](article/sources/README.md).

**Drzewo z wynikiem 300 zamiast 330:** wybierz
[ART3_Przyklad_2_W2_koszt_300_zamiast_330.csv](article/costs/ART3_1_maszyna/Przyklad_2/ART3_Przyklad_2_W2_koszt_300_zamiast_330.csv).
W programie jest to **ART3 | 300 zamiast 330 | przykład 2, W2 | tabela 4**.
Wybór ustawia jedną maszynę, koszt opóźnień i zaznacza MOpt.
Kliknij **Oblicz i porównaj**, a potem **Utwórz drzewo MOpt** lub **Utwórz drzewo MOST**.
W **Wszystkie drzewa i porównanie** można zestawić pierwszą i najlepszą ścieżkę MOST.
W [opisie START, W1 i W2](../../docs/flowshop.md#start-i-art3-na-jednej-maszynie)
znajdziesz obliczenia dla B3 w W1 i wyjaśnienie wyboru Z3 w B7 w W2.

* `esm_jobs.csv` — główny plik, jeden czas na zlecenie. Zawartość zachowana.
* `article/mper_2014_sheet_waste.csv` — powierzchnie arkuszy i dane MPER 2014. Wybór ustawia cel Odpad, 1 maszynę i ε=10 min.
* `article/` — PDF MPER 2017-0026, cztery przykłady z tabel i wariant z rysunku 11.
* `article/dylewski/` — cztery przykłady jednomaszynowe.
* `article/costs/` — [16 wariantów kosztowych](article/costs/README.md) z dwóch dokumentów Word, z opisem rozbieżności w jednym wyniku źródłowym.
  Pliki są fizycznie rozdzielone na `ART3_1_maszyna` i `DYLEWSKI_2_maszyny`,
  a wewnątrz na `Przyklad_1`, `Przyklad_2` i ewentualnie `Przyklad_3`.
* `two_stage/` — [dziewiętnaście przykładów dwóch kolejek](two_stage/README.md).
  Każdy obejmuje 3–5 zleceń, 1–3 maszyny oraz własny BOM i magazyn.

* `what_if/` - [sześć zestawów analizy co jeśli](what_if/README.md). Obejmują m.in. przezbrojenia, uzupełnienie braków, przestoje na M1 i M2 oraz wspólny wpływ dostawy i awarii.
* [`examples/testowane/`](../../examples/testowane/README.md) - dodatkowe przypadki graniczne, m.in. MOpt i MZO przy limicie STO, blokada zlecenia oraz rzadka awaria w Monte Carlo. W programie użyj **Wybierz CSV** i wskaż plik danego przypadku.

Lista programu zawiera 68 zestawów. Są to główny plik, 26 przykładów ze źródeł,
dziewiętnaście demonstracji dwóch kolejek, sześć zestawów co jeśli, badanie dostawy X2 oraz piętnaście eksperymentów.
Pliki pomocnicze magazynu, BOM, ofert oraz przezbrojeń wczytują się razem ze zleceniami. Starsze zestawy techniczne pozostają
w `tests/fixtures/esm` i nie pojawiają się na liście programu.

Program automatycznie wyszukuje CSV w podfolderach. Zmiana liczby maszyn
przelicza harmonogram w pamięci i nie zapisuje zmian w danych.
Na starcie programu wybrane są 3 maszyny. Wybór **START** z listy ustawia
1 maszynę dla przykładu z minimum STO 80 min. Wybór kolejnego przykładu
ustawia jego własną liczbę maszyn, także po przejściu z dwóch maszyn na jedną.

W oknie **Utwórz wykresy Gantta (2 × 2)** zaznacz od jednej do czterech metod
i kliknij **Pokaż wybrane**. Wykresy mają wspólną skalę i kolory zleceń.

Sposób liczenia czasu nadal można zmienić ręcznie. Odtwarzanie publikacji
wymaga liczby maszyn oraz czasów zgodnych z wybranym artykułem.

## Eksperymenty z danymi syntetycznymi

W sekcji **1. Dane projektu** zaznacz **Tylko eksperymenty (15)**. Wybierz numer 01–15.
**Porównaj warianty** oblicza zestawienie na oryginalnych danych CSV. Kliknij wiersz, aby zmienić wykres Gantta.
W przykładach 05 i 14 użyj **Pokaż badanie**. W trybie eksperymentalnym wybierz grupę **Eksperymenty** w bibliotece przykładów.

| Przykład w menu | Jak przeprowadzić doświadczenie | Wynik kontrolny |
|---|---|---|
| [1. MOST i MOpt](experiments/most_3m.csv) | Wybierz trzy maszyny i czasy z pliku. Zestaw pierwszą i najlepszą ścieżkę MOST. | Pierwszy plan ma STO 18 min. MOST i MOpt kończą z wynikiem 12 min. MO uzyskuje 15 min, MZO 19 min, MT 27 min. |
| [2. Dwa progi zużycia arkuszy](experiments/two_thresholds.csv) | Wybierz odpad arkuszy i MOpt. Porównaj ε równe 0, 1, 2, 9 i 10 min. | Zużycie spada z 5 do 4 arkuszy przy 2 min i do 3 przy 10 min. Łączna powierzchnia wyrobów wynosi 290% jednego arkusza. |
| [3. Pięć minut tolerancji](experiments/grace.csv) | Uruchom MOpt i MOST najpierw dla STO, potem dla kosztu. Odczytaj karę Z1. | Minimum STO wynosi 10 min i kosztuje 100 j.p. Minimum kary wynosi 19 j.p. przy STO 23 min. Dwie różne kolejności dają taki sam minimalny koszt. |
| [4. Zero spóźnień i różny odpad](experiments/eco_tie.csv) | Porównaj MT, MO, MZO i ECO Waste. Policz zmiany między aluminium i miedzią. | Wszystkie kończą z STO 0. Odpad wynosi odpowiednio 9, 7, 5 i 3 kg. Każde przejście między materiałami kosztuje 2 kg. |
| [5. Jedna lub dwie partie](experiments/lots/shared_risk.csv) | Otwórz badanie Monte Carlo, ustaw ryzyko awarii 0% i zaznacz przeplanowanie. Sprawdź MOpt dla obu dostawców. | Bez zakupu wykonasz tylko Z1 i Z4. W obu pełnych wariantach zakup kosztuje 6 j.p. Przy stałym planie lepsza jest jedna partia. Po dopuszczeniu korekty przewagę uzyskują dwie. |
| [06. Remis MOST i MOpt](experiments/06_remis.csv) | Porównaj pozycje czterech zleceń w obu planach. | MOpt ustawia Z1, Z4, Z2, Z3. MOST ustawia Z4, Z1, Z3, Z2. W obu STO wynosi 9 min. |
| [07. Najkrótsze zlecenie](experiments/07_najkrotsze.csv) | Z1 ma tylko 4 min obróbki, ale termin dopiero w 33. minucie. | MO uzyskuje STO 23 min, MZO 16, MT 9, a MOpt 5. |
| [08. Trzeci etap](experiments/08_trzeci_etap.csv) | Porównaj pierwsze dwa etapy z kompletną trasą przez trzy maszyny. | STO rośnie z 0 do 18 min. Każdy produkt wymaga dodatkowej operacji na M3. |
| [09. Czekanie na X2](experiments/09_czekanie/09_czekanie.csv) | Porównaj najlepszą z 18 kolejności startujących od razu z oczekiwaniem na Z2 do 2. minuty. | Najlepszy natychmiastowy start daje STO 6 min. Po odczekaniu 2 min STO wynosi 0. |
| [10. Tani zakup](experiments/10_dostawcy/10_dostawcy.csv) | Sprawdź termin dostawy i karę za Z2. | Planowa dostawa kosztuje łącznie 160 j.p. Oferta za 3 j.p. daje 83 j.p. z karą, a oferta za 17 j.p. pozwala ukończyć zlecenia terminowo. |
| [11. Zapas czasu](experiments/11_zapas_czasu.csv) | M1 zatrzymuje się w 3. minucie w trakcie Z2. M2 pracuje nad Z1 do 14. minuty. | Po 9 min postoju produkcja kończy się zgodnie z planem w 22. minucie. Po 10 min postoju kończy się w 23. minucie, a STO wynosi 3 min. |
| [12. Minuta awarii](experiments/12_minuta_awarii.csv) | Awaria M1 zaczyna się w 3. minucie. Po wznowieniu Z3 sprawdzane są wszystkie 24 permutacje pozostałych zleceń. | Przy 5 min naprawy wygrywa Z3 → Z4 → Z2 → Z5 → Z1 (STO 42). Przy 6 min wygrywa Z3 → Z2 → Z1 → Z5 → Z4 (STO 46). |
| [13. Arkusze i kary](experiments/13_arkusze_kary.csv) | Zestaw ε równe 0, 6, 7 i 10 min. | Od ε = 7 min wystarczą dwa arkusze zamiast trzech. Kara rośnie z 4 do 32 j.p. |
| [14. Robust MC](experiments/14_robust.csv) | W [gotowym badaniu](../../examples/badanie_AOA/Robust_14.aoa) przełącz ryzyko z 0% na 100%. Porównaj średnie STO w tabeli. | Przy 0% MOpt wygrywa 531 do 554 min. Przy 100% Robust MC uzyskuje 1080,51 min, a MOpt 1186,68 min. |
| [15. Przezbrojenia](experiments/15_przezbrojenia/15_przezbrojenia.csv) | Z1 i Z3 to produkt A. Z2 i Z4 to produkt B. Przejście A → B trwa 5 min, B → A trwa 12 min. | MT powoduje 22 min przezbrojeń i STO 29 min. MOpt skraca przezbrojenia do 5 min i STO do 4 min. |

W podglądzie 11 i 12 czas naprawy jest znany od początku awarii. Po naprawie wznawia się przerwaną operację bez dodatkowej straty materiału. Pełny przegląd kolejności w przykładzie 12 służy wyznaczeniu wyniku kontrolnego. Dynamiczna symulacja Monte Carlo stosuje szybszą regułę przesuwania jednego zlecenia.

Badanie 14 porównuje stałe plany na tych samych kalendarzach dla 2 maszyn. Przyjęto 200 prób na poziom, ziarno 2026, horyzont 800 min, naprawę 180 min i ryzyko 0, 25, 50, 75 i 100% na maszynę. Przy 100% każda maszyna ma jeden postój w tym przedziale. Wynik dotyczy tego modelu i tych danych.

[Raporty i gotowe badania do otwarcia w aplikacji](../../examples/badanie_AOA/README.md)
