# Analiza co jeśli w pracy inżynierskiej

Moduł porównuje skutki konkretnego zdarzenia i skutki ponownego planowania. Działa na kopii danych załadowanych w trybie **Praca inżynierska**. Zmiana w tym oknie nie nadpisuje zamówień, BOM ani magazynu.

## Trzy warianty tego samego badania

1. **Plan bazowy** — wynik wybranej metody dla danych początkowych.
2. **Zdarzenie, stara kolejność** — nowe parametry przy zachowaniu priorytetów planu bazowego. Czasy rozpoczęcia są przeliczane, aby respektować nowe dostawy i zajętość maszyn.
3. **Zdarzenie, nowy plan** — ponowne uruchomienie tej samej metody dla zmienionych danych.

Dla dowolnego wskaźnika F wyświetlane są różnice:

`skutek zdarzenia = F(stara kolejność po zmianie) − F(bazowy)`

`skutek planowania = F(nowy plan) − F(stara kolejność po zmianie)`

Ich suma jest równa łącznej zmianie względem planu bazowego. Ujemna różnica oznacza spadek wskaźnika. Dla STO, kary i odpadu zwykle jest pożądana, lecz wymaga sprawdzenia liczby dopuszczonych zleceń. Wstrzymanie zamówienia może obniżyć koszt tylko dlatego, że zamówienia nie wykonano.

Jeżeli nowy przydział komponentów dopuszcza zlecenie wcześniej zablokowane, wariant starej kolejności dołącza je po pierwotnie zaplanowanych zleceniach, zachowując kolejność wejściową dla nowo dopuszczonych. Jest to jawna reguła porównania, a nie optymalizacja.

## Przyczyny i parametry

| Zdarzenie | Wartość | Znaczenie |
|---|---|---|
| Zmiana terminu klienta | min, dodatnie lub ujemne | Przesunięcie terminu wybranego zlecenia albo wszystkich zleceń. |
| Zmiana stawki kary | mnożnik ≥ 0 | 2 oznacza dwukrotną karę, 0 znosi karę. |
| Zmiana tolerancji | min | Przesunięcie chwili naliczania kary; termin w STO pozostaje bez zmian. |
| Zmiana wydajności | mnożnik czasu > 0 | 1,5 wydłuża obróbkę o 50%, 0,8 skraca ją o 20%. Można wskazać etap M1/M2. |
| Awaria lub przestój maszyny | maszyna, początek i czas trwania w min | Rezerwuje okno niedostępności w ustalonej kolejności produkcji. |
| Przezbrojenie | min na etap | Dodatek do parametru przezbrojenia; faktyczny czas wynika też ze zmiany materiału lub kształtu. |
| Gotowość kompletu | min | Dodatkowy transport lub kontrola. Przyspieszenie nie może wyprzedzać potwierdzonej dostawy. |
| Strata arkusza | % jednego arkusza na zlecenie | Dodatkowo uszkodzona powierzchnia materiału. |
| Odpad masowy | kg na zlecenie | Dodatek do odpadu masowego, bez konwersji na powierzchnię. |
| Odpad przezbrojenia | kg | Dodatek do parametru istniejącej reguły przezbrojeń. |
| Wstrzymanie jakościowe | 1 | Całe zlecenie pozostaje poza produkcją w tym wariancie. |
| Dostawa wcześniej lub później | min | Zmiana czasu dostępności konkretnej partii magazynowej. |
| Większa lub mniejsza partia | mnożnik ≥ 0 | 0 anuluje partię; mnożenie ilości 0 nie uzupełni braku. |
| Uzupełnienie lub ubytek części | szt., dodatnie lub ujemne | Zmiana ilości o konkretną liczbę, również z 0 na 1. |
| Zmiana ε | min | Zmiana dopuszczalnego wzrostu STO w kryterium odpadu. |

Gotowe przypadki zawierają nazwaną przyczynę i konkretną wartość. Ich liczba zależy od danych: scenariusz arkuszy wymaga powierzchni, a dostaw — BOM i magazynu. Formularz pozwala zastąpić zdarzenie albo dodać następne do wariantu. W jednym wariancie może być do 20 zdarzeń.

Terminy i dostawy są stosowane przed ponownym przydziałem zapasu EDD. Dopiero po tym przydziale stosowane są dodatkowe kontrole gotowości i wstrzymania jakościowe. Różne terminy mogą więc zmienić odbiorcę ograniczonego zapasu. Wstrzymanie jakościowe nie zwalnia automatycznie wcześniej przypisanych części.

## Awaria i zapas czasu pomiędzy operacjami

Wybierz **Awaria lub przestój maszyny**. Podaj numer maszyny, początek w minutach od startu planu oraz czas trwania. Początek i długość dotyczą czasu kalendarzowego planu. Jeśli M2 pracuje do 11. minuty, a na kolejne zlecenie czeka do 12. minuty, przestój `11–12` zmieści się w całości w przerwie. Jeżeli minutowa awaria wystąpi podczas wcześniejszej operacji, może opóźnić jej koniec do 12. minuty i zostawić start kolejnej bez przesunięcia.

Gantt pokazuje przedział awarii oraz odcinki pracy przed i po nim. Przezbrojenie i obróbka zachowują już wykonaną część pracy. Następne etapy uwzględniają gotowość kompletu, koniec poprzedniej operacji i zajętość maszyny. Nakładające się przestoje tej samej maszyny tworzą jedno okno. Możesz dodać przestoje na kilku maszynach i porównać różne długości przyciskiem **Wrażliwość na wartości**.

Wariant z samymi przestojami porównuje plan nominalny z odtworzeniem jego kolejności podczas awarii. Gdy połączysz przestój ze zmianą terminu lub dostawy, trzecia kolumna pokazuje tę samą awarię na kolejności wybranej dla zmienionych danych. Zachowane są nominalne ograniczenia odpadu i terminy klienta. W trybie arkuszy wynik informuje o przekroczeniu nominalnego limitu STO. Przykład z czterema zleceniami jest w [09_przestoj_M2](../examples/testowane/09_przestoj_M2/README.md).

## Strata procesu i odpad arkuszy

Dla zlecenia j podana powierzchnia A_j nadal oznacza poprawny wyrób. Dodatkowa strata L_j zwiększa zajętą powierzchnię do A_j + L_j. Obowiązuje ten sam model całych zleceń i reguła next fit, co w dotychczasowym trybie odpadu. Gdy zlecenie nie mieści się w pozostałej powierzchni, otwierany jest następny arkusz.

Bilans całego planu ma postać:

`100 × liczba arkuszy = suma A_j + suma L_j + niewykorzystana powierzchnia`

`łączny odpad = suma L_j + niewykorzystana powierzchnia`

Nie dodajemy L_j ponownie do różnicy `100 × liczba arkuszy − suma A_j`, bo oznaczałoby to podwójne naliczenie. Przykładowo wyroby o powierzchniach 50 i 40% mieszczą się na jednym arkuszu, pozostawiając 10% odpadu. Dodatkowa strata po 10% dla każdego zlecenia wymaga dwóch arkuszy: wyrób zajmuje 90%, strata procesu 20%, a niewykorzystana powierzchnia 90%. Łączny odpad wynosi 110% powierzchni jednego arkusza.

Mniejsza strata może jedynie zużyć powierzchnię, która wcześniej pozostałaby niewykorzystana. Wtedy zmienia się struktura odpadu, lecz łączny odpad pozostaje taki sam. Jeśli A_j + L_j przekracza jeden arkusz, wariant jest odrzucany; ten model nie dzieli zlecenia na części ani nie rozwiązuje geometrycznego nestingu.

## Sposoby porównania

**Wszystkie przyczyny** uruchamia gotowe warianty oddzielnie, zawsze względem tych samych danych bazowych. Nie łączy ich w jedną sekwencję awarii.

**Porównaj algorytmy** uruchamia aktualny wariant przez siedem dostępnych metod. Dla każdej pokazuje jej własny plan bazowy i reakcję na zdarzenie. Robust Monte Carlo nie obsługuje deterministycznego kryterium arkuszy; taki wiersz podaje powód niedostępności.

**Rozłóż przyczyny** bada kolejne prefiksy aktualnego wariantu: pierwsze zdarzenie, pierwsze dwa, pierwsze trzy itd. Wszystkie wiersze nadal odnoszą się do wspólnego planu bazowego. Interakcje sprawiają, że suma wyników osobnych przyczyn nie musi dawać wyniku ich połączenia.

**Wrażliwość na wartości** bada jeden parametr dla maksymalnie 20 wartości. Lista używa przecinków lub średników jako separatorów, a kropki dziesiętnej, np. `0.5, 1, 1.5, 2`. Wykres łączy punkty tylko dla tego samego zmienianego parametru. Wykres różnych przyczyn pokazuje osobne punkty, bez sugerowania ciągłej zależności.

Można też użyć polskich przecinków dziesiętnych, oddzielając wartości średnikami, np. `0,5; 1; 1,5`. Porównanie długości awarii dotyczy tej samej maszyny i tego samego momentu początku. Przegląd i wykres pokazują także czas końca produkcji.

W zakładce **Zlecenia i komponenty** widać termin i gotowość przed oraz po zmianie, czasy ukończenia i zmianę względem planu bazowego. Eksport `zlecenia.csv` zawiera te dane osobno dla każdego etapu porównania, wraz z opóźnieniem, kosztem i przyczyną blokady.

Zakładka **Operacje** pokazuje plan wybrany z listy oraz start, koniec i przesunięcie każdej operacji względem planu bazowego. **Wolny czas przed** to dostępny czas maszyny od końca poprzedniej operacji do rozpoczęcia bieżącej, po odjęciu czasu awarii w tym przedziale. **Awaria przed** pokazuje odjętą część, a **Przerwa w operacji** obejmuje niedostępność pomiędzy pierwszą pracą nad operacją a jej końcem, także pomiędzy przezbrojeniem i obróbką. `operacje.csv` zawiera te same informacje dla wszystkich faz, w tym osobne odcinki przezbrojenia i obróbki.

Informacja „między 10 i 20 zmienia się liczba arkuszy” dotyczy wyłącznie sprawdzonych punktów. Nie stwierdza, że dokładny próg wynosi 10 albo 20.

## Obsługa i zapis

1. Wczytaj jeden z [małych przykładów](../data/esm/what_if/README.md) albo dotychczasowy przykład dwóch kolejek.
2. Otwórz **Co jeśli i dlaczego**, wybierz algorytm i kryterium.
3. Wybierz gotowy przypadek albo zmień formularz. Dla pojedynczego zdarzenia **Oblicz wariant** zastosuje nowe wartości od razu. Przy kilku zdarzeniach użyj **Użyj tylko tego**, aby zastąpić całą listę, albo **Dodaj do wariantu**, aby dołączyć przyczynę.
4. Uruchom porównanie. Zakładki pokazują wskaźniki, skutki dla zleceń, rezerwacje, Gantty i serię przyczyn. **Zwiń ustawienia** daje więcej miejsca na wyniki.
5. Zapisz porównanie do wybranego folderu. Paczka zawiera CSV, JSON, wyjaśnienie tekstowe oraz wykresy PNG/SVG. Dla serii zapisuje także wszystkie wyniki i wykres wrażliwości.

Eksport powstaje w folderze tymczasowym i jest publikowany jako kompletna paczka. Nie może zastąpić danych w `data/esm`. JSON zawiera parametry przed i po zmianie, opis zdarzeń, wyniki i kopię wejść BOM/magazynu, jeśli były dostępne. Skróty źródeł identyfikują pliki bazowe, nie zmodyfikowany wariant w pamięci.

## Opracowane eksperymenty

W zakładce **Eksperymenty** wybierz pytanie i użyj **Otwórz i oblicz przykład**. Przykład otwiera osobne okno z właściwymi danymi, liczbą maszyn i kryterium. Opis podaje oczekiwany wynik dla oryginalnego zestawu; tabela przedstawia wynik faktycznie obliczony. Dotychczasowa kopia danych pozostaje w poprzednim oknie.

| Eksperyment | Pytanie | Wynik dla oryginalnego zestawu |
|---|---|---|
| Wybór maszyny do usprawnienia | Czy skrócenie tej samej operacji o połowę zawsze pomaga? | Z3 na M1: koniec 42 min i STO 8 min. Z3 na M2: koniec 37 min i STO 4 min. |
| Termin i przydział zapasu | Czy dodatkowy czas gwarantuje zachowanie komponentów? | Termin Z1 +100 min zmienia dopuszczony zbiór z Z1/Z2/Z3 na Z2/Z3/Z4. |
| Zmiana lidera MT/MO | Czy lepsza reguła pozostaje lepsza przy innej karze? | Mnożnik Z1 0,25: MO 7,25 < MT 11; mnożnik 1: remis 14; mnożnik 4: MT 26 < MO 41 j.p. |
| Wspólny wpływ przyczyn | Czy można dodać oszczędność po zmianie terminu do wzrostu kary? | Koszt bazowy 520; po A 220; po B 1020; po A+B 420 j.p. Efekt wspólny −300 j.p. |

### Wspólny wpływ dwóch zdarzeń

Na własnych danych dodaj dokładnie dwa zdarzenia do listy. **Wspólny wpływ 2 zdarzeń** liczy A, B oraz A+B względem tej samej bazy. Osobno przedstawia zachowaną kolejność i ponowne planowanie. W każdej fazie:

`I = F(A+B) − F(A) − F(B) + F(0)`

Przewidywany wynik przy dodawaniu oddzielnych zmian wynosi `F(A)+F(B)−F(0)`. I=0 oznacza zgodność z dodawaniem dla tego zestawu i tej metody. Wartość ujemna oznacza wynik mniejszy od przewidywanego; nie jest samodzielną oceną całego portfela ani dowodem przyczynowości poza modelem.

W czwartym eksperymencie stosujemy MT. A oznacza termin Z3 +30 min, a B dwukrotną stawkę kary Z3. Dodawanie przewidywałoby koszt `220+1020−520=720`, lecz łącznie uzyskujemy 420 j.p. Zmiana terminu ma większy wpływ na kwotę kary przy wyższej stawce. A+B stosuje zdarzenia w podanej kolejności według dotychczasowej reguły przydziału komponentów i kontroli gotowości. Po wyborze innego algorytmu wartości i efekt wspólny mogą być inne.

Jeśli choć jeden plan jest częściowy, zmienił się wykonany zbiór zleceń albo przekroczono limit STO, I pozostaje niewyznaczone. Tabela pokazuje przyczynę i dostępne wartości, zamiast pozornego I=0.

### Lider dla kolejnych wartości

**Lider dla wartości z formularza** porównuje wskazane heurystyki dla jednego parametru. Można wybrać MT/MO, MT/MO/MZO lub pięć metod deterministycznych. Wartości są porządkowane rosnąco, powtórzenia usuwane; limit wynosi 20 punktów.

Lider jest wyznaczany według głównego kryterium: STO, kary albo odpadu przy dopuszczalnym STO. Równe wyniki dają remis. MOpt jest osobnym odniesieniem, ze statusem potwierdzenia minimum. Plan częściowy lub przekraczający limit nie otrzymuje tytułu lidera. Metody niedostępne mają podany powód w Przeglądzie przyczyn; ranking dotyczy metod, które udało się obliczyć i dopuścić.

Wykres prowadzi osobną linię dla każdej metody, a MOpt pokazuje linią przerywaną. Brak wyniku nie jest zerem. Zmiana lidera między dwiema sprawdzonymi wartościami wyznacza przedział obserwacji, nie dokładny próg. Przerwana seria zachowuje ukończone punkty; niedokończony punkt nie otrzymuje lidera.

Eksport zawiera dodatkowo `eksperyment.csv`, `eksperyment.json` i wyjaśnienie tekstowe. JSON zachowuje wszystkie plany A/B/A+B albo wszystkie metody dla wszystkich obliczonych punktów, także informacje o niedostępności i przerwaniu.

## Zakres obliczeń i sprawdzanie

To analiza przed rozpoczęciem produkcji. Zmiana czasu operacji reprezentuje przyjęty spadek wydajności; nie symuluje przerwania operacji o wskazanej minucie ani naprawy w toku. Koszt oznacza karę za opóźnienie, nie zakup materiału, energię lub pełną księgowość zakładu. Gantty dla Robust MC przedstawiają harmonogram nominalny.

Heurystyka po zmianie danych nie musi poprawić każdego wskaźnika. MOpt podaje status potwierdzenia optimum, a kryterium odpadu wymaga potwierdzenia nowego STOmin przed zastosowaniem ε. Każde zadanie MOpt w oknie ma limit 5 s; seria może być zatrzymana między przypadkami. Okno zachowuje kopię danych z chwili otwarcia.

Sprawdzenie obliczeń: `.venv/Scripts/python.exe scripts/report_engineering_scenarios.py`. Niezależny kalkulator odtwarza trzy plany i sprawdza MOpt przez pełny przegląd permutacji. Sprawdzenie przycisków i eksportu: `.venv/Scripts/python.exe scripts/check_engineering_scenarios.py`. Wyniki trafiają do `output/engineering-whatif`.

Cztery lekcje i ich eksporty sprawdza `.venv/Scripts/python.exe scripts/check_engineering_experiments.py`. Testy obliczeń są w `tests/core/test_engineering_experiments.py`.
