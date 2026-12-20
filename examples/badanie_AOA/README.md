# Dostawa X2 i przezbrojenia na dwóch maszynach

[Zapis doświadczenia](Dostawa_X2.aoa) · [Raport](Badanie_AOA.pdf) · [Pełna tabela porównawcza](Porownanie_AOA.csv) · [Dane wejściowe](../../data/esm/study)

## Trzy badania do prezentacji

Wybierz w aplikacji **BADANIE**, **Eksperyment 01** albo **Eksperyment 05**. W sekcji **3. Wykresy** otwórz **Badanie Monte Carlo i raport**. Przycisk **Otwórz gotowe badanie** wczyta wyniki, ustawi metodę i pokaże próbę z PDF. Poniższe ustawienia pozwalają odtworzyć ten sam widok po ręcznym otwarciu pliku.

| Materiały | Jak odtworzyć wybór w oknie „Porównanie i Gantt” | Co sprawdzić w raporcie |
|---|---|---|
| [Badanie_AOA.pdf](Badanie_AOA.pdf) · [Dostawa_X2.aoa](Dostawa_X2.aoa) | Ekonomiczny, MOpt, p = 50%, reakcja dynamiczna, próba 25 | Na stronach 6–10 porównaj drzewa planów, trzy drzewa MOpt i terminy dostaw. Na stronach 11–12 widać odmienny skutek korekty w próbach 25 i 16. |
| [MOST_3M.pdf](MOST_3M.pdf) · [MOST_3M.aoa](MOST_3M.aoa) | Bez zakupu, MOST, p = 50%, reakcja dynamiczna, próba 51 | Na stronach 7–8 porównaj kierunki budowy drzew MOpt i MOST. W MOST pierwszy pełny plan kończy się w B4, a najlepszy w B6. |
| [Dostawy_wspolne.pdf](Dostawy_wspolne.pdf) · [Dostawy_wspolne.aoa](Dostawy_wspolne.aoa) | Rozdzielone, MOpt, p = 0%, reakcja dynamiczna, próba 17 | Na stronie 9 porównaj dokładne wartości oczekiwane z oszacowaniami ze 100 prób. Postoje są wyłączone przy p = 0%, opóźnienia dostaw pozostają aktywne. |

Przykłady są syntetyczne. [Dane oraz wyniki kontrolne dla 15 eksperymentów](../../data/esm/README.md#eksperymenty-z-danymi-syntetycznymi) obejmują też koszt, ECO Waste i MOpt-ε. Dodatkowy zapis [Robust_14.aoa](Robust_14.aoa) porównuje Robust MC i MOpt przy pięciu poziomach ryzyka. Wybierz **Eksperyment 14** i **Pokaż badanie**.

W dwóch dodatkowych badaniach wybrano czasy z pliku, kryterium STO, 100 prób na poziom, ziarno 2026, horyzont 24 min, naprawę 6 min, wszystkie maszyny, stratę 0,5 kg oraz cenę 5 j.p./kg. Wagi wynoszą 1, 1, 1. Dla trzech maszyn poziomy ryzyka wynoszą 0, 25, 50 i 100%, a dla wspólnych dostaw 0, 25 i 50%.

### Jeden termin dostawy a dwa niezależne terminy

Z2 i Z3 potrzebują po jednej sztuce X2. Wspólna partia D1 przyjeżdża w minucie 5 lub 15 z równymi prawdopodobieństwami. Przy dwóch partiach D2 i D3 każda może spóźnić się niezależnie. Każda z czterech kombinacji ma prawdopodobieństwo 1/4. Po podjęciu decyzji produkcyjnej przydział partii pozostaje stały.

| Wariant | STO przy stałym planie [min] | STO z korektą [min] |
|---|---:|---:|
| Wspólna partia | (0 + 27) / 2 = 13,50 | (0 + 20) / 2 = 10,00 |
| Dwie partie | (0 + 9 + 27 + 27) / 4 = 15,75 | (0 + 6 + 10 + 20) / 4 = 9,00 |

Przy stałej kolejności spóźnienie pierwszej partii blokuje wejście Z2, nawet gdy materiał do Z3 już czeka. Po dopuszczeniu korekty można rozpocząć Z3 i wykorzystać oczekiwanie na Z2.

### Zakres generowanych drzew

Raport grupuje wszystkie zapisane kolejności wybranego wariantu według wspólnego początku. Dla maksymalnie sześciu zleceń odtwarza też drzewa MOpt oraz dostępnego MOST dla wybranego wariantu i maksymalnie dwóch kolejnych. Uwzględnia wyłącznie potwierdzone rozwiązanie zgodne z zapisaną kolejnością. W przypadku dużej liczby bloków zachowuje ścieżkę rozwiązania i oznacza skrócony widok. Drzewa prawdopodobieństwa obejmują maksymalnie trzy porównywalne warianty, każdy z jedną lub dwiema partiami narażonymi na spóźnienie.

## Jak odtworzyć wynik

1. W trybie **Praca inżynierska** wybierz przykład **BADANIE | X2 na stanie częściowo**.
2. W sekcji **3. Wykresy** wybierz **Badanie Monte Carlo i raport**. Kliknij **Otwórz / wznów badanie** i wskaż plik `Dostawa_X2.aoa`.
3. Ustaw **p = 50%**, wybierz wariant **Ekonomiczny**, metodę **MOpt** i wiersz z przeplanowaniem. Wpisz **25** i kliknij **Pokaż próbę**. Przycisk **Znajdź zakłócenie** wyszukuje próbę z największą liczbą zmian kolejności, a przy remisie uwzględnia stratę i STO.
4. **Raport PDF** opisuje badanie oraz wybraną realizację. **Eksport CSV** zapisuje wszystkie poziomy ryzyka i wszystkie warianty, także niewidoczne po filtrowaniu tabeli.

Aby powtórzyć obliczenia od początku, wybierz czasy z pliku i dwie maszyny. W parametrach badania ustaw plan bazowy według kosztu, 100 prób, ziarno 2026, poziomy `0 25 50 100`, przedział 30 min, naprawę 10 min i maszynę 0 (wszystkie). Zaznacz przeplanowanie. Wpisz stratę 0,5 kg, cenę 5 j.p./kg, masę arkusza 0 i wagi `1 1 1`. Zapisz pod nową nazwą.

## Kiedy zmiana kolejności szkodzi

W próbie 25 postój M2 rozpoczął się w chwili 0,39 min. Z1 było już w obróbce. Korekta przesunęła Z4 na koniec. W chwili 20,03 min zatrzymała się M1, która po zmianie kolejności obrabiała Z3.

| Decyzja | Kolejność | STO [min] | Koszt [j.p.] | Odpad [kg] | W tym strata awaryjna [kg] |
|---|---|---:|---:|---:|---:|
| Bez korekty | Z1 → Z4 → Z2 → Z3 | 14,18 | 43,14 | 1,505 | 0 |
| Z korektą | Z1 → Z2 → Z3 → Z4 | 34,39 | 74,29 | 2,275 | 0,5 |

W 100 parach tej serii STO spadło 2 razy, wzrosło raz i pozostało takie samo 97 razy. Średnia różnica wyniosła +0,14 min. Przybliżony przedział ufności 95% dla średniej różnicy od −0,27 do +0,55 min obejmuje zero. Jedna wybrana próba ilustruje mechanizm, a do oceny skuteczności służy cała seria.

## Zapas, dostawy i przezbrojenia

Z2 potrzebuje dwóch sztuk X2. Magazyn dostarcza jedną. Druga sztuka pochodzi z pierwszej dostępnej planowo partii w danym wariancie. Przydział jest stały w obrębie wariantu. Spóźnienie partii przesuwa dostępność wszystkim korzystającym z niej zleceniom.

| Wariant | Partia | Plan [min] | Ryzyko zwłoki | Zwłoka [min] | Dopłata za sztukę [j.p.] |
|---|---|---:|---:|---:|---:|
| Bez zakupu | D2 | 17 | 40% | 12 | 0 |
| Ekonomiczny | E2 | 10 | 30% | 6 | 4 |
| Ekspresowy | F2 | 5 | 5% | 3 | 18 |

Własne dane umieść w osobnym katalogu. Zachowaj nagłówki jak w przykładzie, kodowanie UTF-8 i przecinek między kolumnami.

- `study_supply.csv` zawiera zamówienia. `bom.csv` określa zużycie jednostkowe, a `inventory.csv` zapas i zapowiedziane dostawy. Czas 0 oznacza dostępność od początku.
- Opcjonalny `suppliers.csv` grupuje oferty według `supplier`. Każdy dostawca stanowi osobny wariant uzupełnienia zapasu. Koszt obejmuje tylko zarezerwowaną ilość razy `unit_price`. Identyfikator `lot_id` musi być unikalny. W plikach ryzyko `delay_probability` wpisuje się jako ułamek od 0 do 1.
- Opcjonalny `setup_matrix.csv` podaje `from_product,to_product,machine,setup_min`. Na M1 przejście P1 → P2 trwa 2 min, odwrotne 6 min. Wpis zastępuje zwykły czas dla danej pary i maszyny. Dla brakujących wpisów działa dotychczasowa reguła materiału i kształtu. Pierwsze zlecenie ma zerowy czas przezbrojenia. Bez `produkt_id` użyj identyfikatora zlecenia.

## Jak interpretować obliczenia

- Dla każdej maszyny objętej badaniem losuje się co najwyżej jeden postój z prawdopodobieństwem p. Jego początek ma rozkład jednostajny w zadanym przedziale, także podczas bezczynności. Te same liczby losowe służą wszystkim metodom i poziomom ryzyka. Przy p = 0 nadal mogą spóźniać się dostawy. Robust MC dobiera swój plan początkowy w odrębnej symulacji zależnej od czasu pracy maszyn.
- Po ujawnieniu zdarzenia program zachowuje rozpoczęte operacje i sprawdza wszystkie pojedyncze przesunięcia w pozostałej kolejce. Decyzję podejmuje bez wiedzy o przyszłych awariach. Jest to heurystyka. Po naprawie obrabia się pozostałą część produktu. Strata powstaje wyłącznie przy przerwaniu obróbki w jej trakcie.
- STO sumuje dodatnie przekroczenia terminów po ostatniej operacji. Koszt obejmuje kary po odjęciu tolerancji, zakup i wartość straconego materiału. Odpad obejmuje odpad nominalny i stratę awaryjną. Podanie masy arkusza dla zgodnych danych arkuszowych zastępuje nominalny odpad masowy przeliczeniem powierzchni. Ograniczenie MOpt-ε dotyczy planu początkowego.
- Dla każdego p program porównuje warianty o największym pokryciu zamówień, osobno dla każdego identycznego zbioru zleceń. Trzy średnie sprowadza do zakresu od 0 do 1, a cechy stałe do 0. Wygrywa niezdominowany wariant o najniższej średniej ważonej. Wynik zależy od wag i zbioru porównywanych planów.
- W tym przykładzie porównano siedem metod, trzy warianty dostaw i dwie zasady reakcji na czterech poziomach p. Daje to 168 wierszy i 16 800 ocen. MOST wymaga spełnienia warunków dostępności i przezbrojeń. Przykład START pozwala porównać także MOST.

## Zapis i wznowienie

Plik `.aoa` powstaje po przygotowaniu planów początkowych. Zawiera parametry, przetworzone dane zleceń, rezerwacje, kolejności i wyniki prób. Po przerwaniu wybierz **Otwórz / wznów badanie**. Program korzysta z danych zapisanych w pliku. Zatwierdza wyniki co 10 prób oraz przy obsłudze pauzy lub zamknięcia. Po nagłym wyłączeniu powtarza niezatwierdzoną część serii z tymi samymi losowaniami.

W zwykłym **Robust MC** włącz **Zapisuj i wznawiaj serie z dysku**. Program zapisuje próbki i stan generatora w `~/.aoa/robust.sqlite3` co 250 prób i po obsłużeniu przerwania. Ponowne uruchomienie z tymi samymi danymi i ustawieniami wczytuje pasujące serie.
