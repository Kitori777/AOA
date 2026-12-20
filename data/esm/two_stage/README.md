# Dwie kolejki w trybie Praca inżynierska

Dziewiętnaście demonstracji obejmuje od 3 do 5 zleceń i od 1 do 3 maszyn. Wybierz pozycję „Dwie kolejki”
na liście przykładów. Każdy katalog zawiera CSV zleceń, bom.csv i inventory.csv.
Pierwszy etap wspólnie rezerwuje komponenty dla wszystkich metod. Drugi układa
tylko dopuszczone zlecenia, według terminu, kosztu lub odpadu przy limicie STOmin + ε.

## Opóźnienia dostaw w Robust Monte Carlo

Wybierz kryterium STO lub kosztu i zaznacz Robust Monte Carlo. Porównaj plan z MOpt.
W kolumnie `delay_probability` pliku `inventory.csv` podaje się prawdopodobieństwo
od 0 do 1, a w `delay_min` dodatkowy czas w minutach. Brak obu kolumn
lub dwie wartości zerowe oznaczają dostawę zgodną z planem. Ryzyko przypisuje się
wyłącznie do przyszłej dostawy. Każda wykorzystana partia ma jeden wspólny
termin dla wszystkich zleceń korzystających z tej partii w danej próbie.

| Zestaw | Co sprawdzić |
|---|---|
| 08 | Dwie dostawy. Prawdopodobieństwo spóźnienia przynajmniej jednej wynosi 62,5%. |
| 09 | Brak X wyklucza Z1. Opóźnienie pozostałej dostawy dotyczy tylko zleceń dopuszczonych. |
| 12 | X2 dociera w chwili 4 albo 6. Obie dostawy mieszczą się w czasie obróbki Z1. |
| 13 | X2 dociera w chwili 6 albo 8. Późniejszy termin powoduje oczekiwanie. |
| 14 | Dostawa X2 w chwili 8 lub 18. Dla STO plan MOpt ma kolejność Z1, Z2, Z3, a domyślny Robust wybiera Z1, Z3, Z2. |
| 15 | Dostawa X2 zawsze opóźnia się o 5 min, z 25 do 30 min. |

Wyniki symulacji obejmują również awarie maszyn. Przycisk „Wstrzymaj Monte Carlo”
zatrzymuje obliczenia między próbami, a „Wznów Monte Carlo” kontynuuje tę samą
serię w otwartym oknie. Zamknięcie okna kończy obliczenia.

## Od magazynu do harmonogramu

1. Najpierw program sprawdza zapotrzebowanie z BOM dla liczby sztuk w zamówieniu.
   Rozpatruje zamówienia według terminu i identyfikatora. Pobiera części najpierw
   z zapasu dostępnego w chwili 0, potem z potwierdzonych dostaw według czasu i numeru partii.
2. Pełny komplet wyznacza chwilę gotowości. Przy braku choć jednego składnika program
   nie rezerwuje pozostałych części. Takie zlecenie nie zajmuje maszyn ani arkuszy.
   Wszystkie metody korzystają z tych samych rezerwacji. Zmiana kolejności produkcji
   nie zmienia przydziału zapasu.
3. Component Ready + EDD przy każdym zwolnieniu M1 wybiera najpilniejsze gotowe
   zlecenie. Przy remisie uwzględnia łączny czas obróbki i identyfikator.
   W kryterium odpadu ECO Waste zaczyna od największej zajętej powierzchni.
   Obie heurystyki porównują też plan minimalizujący STO i kolejność wejściową.
   Przesuwanie zleceń może zmienić kolejność końcową. Eksport zawiera obie kolejności.
4. MOpt najpierw wyznacza minimalne STO, następnie minimalizuje odpad przy zadanym ε.
   MOST obsługuje STO i koszt dla zleceń gotowych od chwili 0 bez przezbrojeń.
   Dla takiego planu można obliczyć zużycie arkuszy jako dodatkowy wskaźnik.

W kolumnie `powierzchnia_arkusza_pct` podaj powierzchnię całego zlecenia.
Opcjonalna `strata_procesu_arkusza_pct` oznacza dodatkową stratę, np. na cięcie.
Suma obu wartości dla zlecenia nie może przekraczać 100%. Program zamyka arkusz,
gdy następne zlecenie się nie mieści. Bilans W to 100 razy liczba otwartych arkuszy
pomniejszona o sumę powierzchni wyrobów. Obejmuje straty procesu i niewykorzystane
resztki. Wartość W może przekroczyć 100%. Odpad masowy w kg stanowi odrębny wskaźnik.

| Plik zamówień | Zlecenia | Maszyny | Co sprawdzasz |
|---|---:|---:|---|
| [01_complete.csv](01_complete/01_complete.csv) | 4 | 1 | Odtworzenie MPER 2014 przy pełnej dostępności komponentów |
| [02_delivery.csv](02_delivery/02_delivery.csv) | 3 | 1 | Z2 czeka do 30 min; Z1 i Z3 mogą być wcześniej wykonywane |
| [03_missing.csv](03_missing/03_missing.csv) | 5 | 2 | Z3 nie ma X, nie jest produkowane i nie zabiera częściowego zapasu |
| [04_shared.csv](04_shared/04_shared.csv) | 4 | 2 | Wspólny zapas i dostawa w 20 min; brak dla Z4 |
| [05_tradeoff.csv](05_tradeoff/05_tradeoff.csv) | 4 | 1 | Konflikt STO, kosztu i oszczędności arkuszy |
| [06_line_m2.csv](06_line_m2/06_line_m2.csv) | 4 | 2 | MOST i MOpt przy oczekiwaniu na M2 |
| [07_line_m3.csv](07_line_m3/07_line_m3.csv) | 4 | 3 | Ta sama linia z dodatkowym etapem M3 i wysoką karą za Z2 |
| [08_split_delivery.csv](08_split_delivery/08_split_delivery.csv) | 4 | 3 | Jeden komplet wymaga pobrania z trzech partii |
| [09_missing_x.csv](09_missing_x/09_missing_x.csv) | 4 | 3 | Brak X zwalnia zapas dla kolejnego zlecenia |
| [10_x123.csv](10_x123/10_x123.csv) | 3 | 1 | Pełny magazyn. X1, X2 i X3 dostępne od początku. |
| [11_no_x2.csv](11_no_x2/11_no_x2.csv) | 3 | 1 | X1 i X3 dostępne. Brak X2 i dostawy do Z2. |
| [12_x2_min4.csv](12_x2_min4/12_x2_min4.csv) | 3 | 1 | X2 dociera w 4. minucie, podczas wykonania Z1. |
| [13_x2_min6.csv](13_x2_min6/13_x2_min6.csv) | 3 | 1 | X2 dociera dokładnie przy zakończeniu Z1 w 6. minucie. |
| [14_x2_min8.csv](14_x2_min8/14_x2_min8.csv) | 3 | 1 | X2 dociera w 8. minucie. Porównaj oczekiwanie z rozpoczęciem Z3. |
| [15_x2_min25.csv](15_x2_min25/15_x2_min25.csv) | 3 | 1 | Późna dostawa X2 w 25. minucie. Z1 i Z3 można wykonać wcześniej. |
| [16_no_x1.csv](16_no_x1/16_no_x1.csv) | 3 | 1 | Brak X1. Dostępne X2 i X3. |
| [17_no_x3.csv](17_no_x3/17_no_x3.csv) | 3 | 1 | Brak X3. Dostępne X1 i X2. |
| [18_only_x2.csv](18_only_x2/18_only_x2.csv) | 3 | 1 | Tylko X2 na stanie. Można wykonać wyłącznie Z2. |
| [19_empty.csv](19_empty/19_empty.csv) | 3 | 1 | Pusty magazyn bez dostaw. Żadne zlecenie nie może ruszyć. |

## Dostępność X1, X2 i X3 na jednej maszynie

Z1 wymaga X1, Z2 wymaga X2, a Z3 wymaga X3. W każdym przykładzie czasy, terminy, stawki i powierzchnie są identyczne. Zmienia się jedynie magazyn. Porównuj cel **STO**, później **koszt**, a następnie **odpad** przy różnych ε. W tabeli podano kolejność wykonania i wyniki dla minimum STO. Indeksy 123 oznaczają Z1 → Z2 → Z3.

| Nr | X1 | X2 | X3 | Plan | STO [min] | Koszt [j.p.] | Odpad [% arkusza] |
|---|---|---|---|---|---:|---:|---:|
| 10 | jest | jest | jest | 123 | 1 | 5 | 130 |
| 11 | jest | brak | jest | 13 | 0 | 0 | 0 |
| 12 | jest | 4 min | jest | 123 | 1 | 5 | 130 |
| 13 | jest | 6 min | jest | 123 | 1 | 5 | 130 |
| 14 | jest | 8 min | jest | 123 | 4 | 16 | 130 |
| 15 | jest | 25 min | jest | 132 | 20 | 100 | 30 |
| 16 | brak | jest | jest | 23 | 0 | 0 | 90 |
| 17 | jest | jest | brak | 12 | 1 | 5 | 70 |
| 18 | brak | jest | brak | 2 | 0 | 0 | 30 |
| 19 | brak | brak | brak | brak produkcji | — | — | — |

- W 10 przy celu kosztowym kolejność 213 daje 4 j.p. i STO 4 min. Przy celu odpadowym granica zmiany z trzech na dwa arkusze wypada przy ε = 3 min.
- W 11 niższe STO wynika z wyłączenia Z2. Oceniane są dwa zlecenia. W 19 nie ma podstawy do wyznaczenia minimum.
- W 12 i 13 dostawa X2 następuje w trakcie lub w chwili zakończenia Z1. Podstawowy MOST wymaga dostępności wszystkich dopuszczonych zleceń od chwili 0, więc przy dostawach w 12–15 stosuj MOpt jako punkt odniesienia.
- W 14 początkowa kolejność Component Ready + EDD to 132. Po poprawie dla STO uzyskuje się 123 z oczekiwaniem na X2 przez 2 min. Przy celu odpadowym porównaj ε = 0, 1 i 2 min. Dla ε = 2 plan 132 ze STO 6 min spełnia ograniczenie i wystarczają dwa arkusze.
- W 15 Z1 i Z3 kończą się w 11. minucie. Po 14 min oczekiwania na X2 rozpoczyna się Z2. Koniec przypada w 29. minucie.

## Jak wykonać test

1. Wybierz przykład w trybie **Praca inżynierska**. Po rozpakowaniu archiwum
   możesz też użyć **Wybierz CSV**. Wskaż plik zleceń i pozostaw obok niego
   `bom.csv` oraz `inventory.csv`. Sprawdź liczbę maszyn i zachowaj czasy z pliku.
2. Sprawdź pierwszą kolejkę. Porównaj stan i chwilę gotowości z tabelą poniżej.
3. Program otwiera te zestawy z celem **Odpad arkuszy**. Aby porównać MOST
   i MOpt, wybierz **Suma opóźnień** albo **Koszt opóźnień**. Zaznacz obie
   metody i kliknij **Oblicz i porównaj**. Przy dostawach po chwili 0 użyj
   MOpt. MOST jest wtedy niedostępny.
4. W drugiej kolejce sprawdź kolejność, start na M1 i koniec na ostatniej
   maszynie. W **Wszystkie drzewa i porównanie** zestaw np. wyniki 06 i 07.
   Do testu odpadu wybierz MOpt i zostaw ε = 10 min.

## Oczekiwane minima dla każdego celu

Każda kolumna wyniku pochodzi z osobnej optymalizacji. Wartości odpadu
wyrażono jako procent powierzchni jednego arkusza. Znak „—” oznacza brak
kompletu. W planach częściowych 03, 04 i 09 wyniki dotyczą wyłącznie
dopuszczonych zleceń. Przy remisie może wystąpić więcej niż jedna kolejność.

| Nr | Gotowość Z1, Z2, … w min | STO (min) | Koszt (j.p.) | Odpad (%) | MOST dla STO i kosztu |
|---|---|---:|---:|---:|---|
| 01 | 0, 0, 0, 0 | 80 | 80 | 20 | tak |
| 02 | 0, 30, 0 | 19 | 19 | 60 | nie |
| 03 | 0, 0, —, 0, 0 | 0 | 0 | 80 | tak, bez Z3 |
| 04 | 0, 20, 20, — | 31 | 31 | 60 | nie |
| 05 | 0, 0, 0, 0 | 80 | 110 | 20 | tak |
| 06 | 0, 0, 0, 0 | 7 | 7 | 20 | tak |
| 07 | 0, 0, 0, 0 | 30 | 49 | 20 | tak |
| 08 | 16, 8, 8, 8 | 28 | 28 | 0 | nie |
| 09 | —, 0, 8, 8 | 1 | 1 | 50 | nie |

### Test A. Wpływ trzeciej maszyny

W 06 plan Z1 → Z2 → Z3 → Z4 kończy się w 23. minucie. W 07 zachowano
czasy M1 i M2, terminy i stawki. Na dodatkowej M3 zlecenie Z2 trwa 11 minut.
Porównaj dwa cele dla przykładu 07.

| Cel | Kolejność od początku produkcji | STO | Koszt | Koniec |
|---|---|---:|---:|---:|
| STO | Z1 → Z4 → Z3 → Z2 | 30 min | 110 j.p. | 35 min |
| Koszt | Z2 → Z1 → Z4 → Z3 | 33 min | 49 j.p. | 30 min |

Każda minuta spóźnienia Z2 kosztuje 5 j.p. Przy celu kosztowym Z2 przesuwa się
na początek. Jego opóźnienie spada z 20 do 4 minut, a koszt całego planu o 61 j.p.

W liściu najlepszego planu kosztowego MOST zobaczysz dolne ograniczenie
LB = 28 + 20 = 48 j.p. Rzeczywiste chwile zakończenia na M3 wynoszą kolejno
19, 21, 27 i 30 min. Koszty zleceń sumują się do 20 + 8 + 5 + 16 = 49 j.p.
Różnica wynika z oczekiwania na dostępność maszyn. Z3 kończy się w 30. minucie,
choć przy wyborze Z3 na koniec można było zagwarantować tylko C ≥ 29.

### Test B. Co się stanie, jeżeli zabraknie X

W 08 Z1 rezerwuje po jednej sztuce KIT z partii START i PART2 oraz X z partii
EXTRA. Komplet jest gotowy w 16. minucie. Dla celu STO produkcja rusza od Z2
w 8. minucie. W 09 usunięto tylko dostawę X. Z1 nie pobiera żadnego KIT,
więc Z2 może wystartować w chwili 0. STO spada do 1 minuty, ale plan pomija Z1.
Do porównania jakości obu planów trzeba więc uwzględnić liczbę zrealizowanych zleceń.

## Zasady rezerwacji

Zapas KIT/SHARED reprezentuje komponenty montażowe; surowe arkusze pozostają
założeniem modelu powierzchni z publikacji, a nie tym samym zapasem magazynowym.
BOM i magazyn są autorskimi demonstracjami. Nie przedstawiamy ich jako danych
pomiarowych ani oryginalnych tabel autorów. Czasy, terminy, stawki i powierzchnie
w przykładach 01/05 odwołują się do osobno zebranych źródeł.

Rezerwujemy w kolejności terminu i identyfikatora. Partie pobieramy według chwili
dostępności i numeru partii. Brak jakiegokolwiek składnika blokuje całe zlecenie
bez zużywania częściowego kompletu. Potwierdzona dostawa daje chwilę gotowości;
żadna metoda nie może rozpocząć obróbki przed nią. Rezerwacje są symulacją
w pamięci. Obliczenia nie zapisują zmian do plików źródłowych.

Czasy inventory.csv są w available_at_min. Obsługiwane jest także available_at_h,
jawnie przeliczane na minuty, ale nie obie kolumny naraz. Nieznany produkt w BOM,
nieprawidłowa liczba, powtórzona partia i brak jednego z dwóch plików zgłaszają błąd.
Zmiana zamówień/BOM/magazynu unieważnia obliczenia oraz eksport.

Jeśli część zamówień jest zablokowana, cały plan ma status niepełny. Potwierdzenie
minimum i próg ε odnoszą się tylko do wspólnego zbioru dopuszczonych zleceń.
Źródłowe przykłady bez BOM pozostają dostępne z opisem „gotowość zadeklarowana”.
