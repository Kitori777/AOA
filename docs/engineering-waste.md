# Tryb Odpad według MPER 2014

Istniejący cel **Odpad** w trybie inżynierskim został zaktualizowany według
R. Dylewskiego i A. Jardziocha, „Scheduling production orders, taking into
account delays and waste”, MPER 5(3), 2014, 3–8, DOI 10.2478/mper-2014-0021.
[Oryginalny PDF](../data/esm/article/sources/Dylewski_Jardzioch-MPER-2014.pdf).

## Jak używać

1. Wybierz **MPER 2014 | odpad arkuszy** na liście przykładów. Wczytuje
   powierzchnie 50%, 40%, 20%, 70% oraz czasy i terminy z tabeli 1.
   Ustawia jedną maszynę, istniejący cel **Odpad** i ε=10 min.
2. W tej samej sekcji **Odpad** ustaw **Dopuszczalny wzrost STO · ε [min]**.
3. Wybierz metody i kliknij **Oblicz i porównaj**. Dostępnych jest sześć metod
   deterministycznych. Robust jest niedostępny wyłącznie dla tego celu.
4. Otwórz Gantty, drzewo MOpt lub Theory. Wszystkie widoki i eksport
   korzystają z tego samego ε. Zmiana ε unieważnia poprzednie wyniki.

Nie powstał osobny tryb ani dodatkowa opcja celu. Poprzednie kryteria STO
oraz kosztów opóźnień pozostają dostępne i zachowują swoją logikę.

## Kolejność obliczeń

Najpierw MOpt potwierdza minimum sumy rzeczywistych opóźnień STO. Następnie
szuka najmniejszego odpadu arkuszy pod warunkiem:

`STO ≤ potwierdzone minimum STO + ε`

ε jest tolerancją **całej sumy minut STO**. Nie jest tolerancją kosztową
poszczególnych zleceń, procentem optimum ani kwotą pieniężną. Przy remisie
odpadu wybieramy mniejsze STO, następnie wcześniejszy koniec produkcji.
Identyfikatory zapewniają powtarzalny wybór jednego z równorzędnych wyników.

MT/EDD, MO/SPT i MZO/LPT zachowują swoje reguły. ECO i Component poprawiają
kolejności z uwzględnieniem tego samego limitu. Wyniki przekraczające limit
pozostają w porównaniu z oznaczeniem **poza limitem STO**; nie są optimum
tego kryterium, nawet jeśli mają mały odpad.

## Arkusze i jednostki

Zlecenia wykonujemy w ich kolejności. Każde zajmuje podaną powierzchnię
jednego standardowego arkusza. Gdy zlecenie nie mieści się na pozostałej
powierzchni, reszta staje się odpadem i otwieramy nowy arkusz. Zlecenia nie
są dzielone. Pozostałość ostatniego arkusza także liczymy jako odpad.

`odpad [% arkusza] = liczba arkuszy × 100 − suma powierzchni zleceń [%]`

**120% to 1,2 powierzchni jednego arkusza**, a nie 120% zakupionej blachy.
Dla 3 wykorzystanych arkuszy jest to 40% łącznej zakupionej powierzchni.
Nie przeliczamy tej miary na kg bez grubości i gęstości materiału.
Model dotyczy powierzchni i nie wyznacza geometrycznego nestingu.

Nowa opcjonalna kolumna CSV: `powierzchnia_arkusza_pct`. Przy celu Odpad
jest wymagana dla każdego zlecenia; musi być skończona, większa od 0 i nie
większa niż 100. Brak wartości nie jest zastępowany zerem ani odpadem w kg.
Arkusze muszą być zgodne materiałowo; pole materiału identyfikuje również
grupę grubości. Zlecenia zablokowane muszą zostać uzupełnione przed analizą
pełnego planu. Samo uzupełnienie powierzchni nie nadpisuje kosztów ani czasów.

Pola wcześniejszego modelu odpadu produkcyjnego i przezbrojeń w kg nadal
pozostają w danych i ocenie STO/kosztów oraz w pełnym module planowania.
W istniejącym celu Odpad nie rozstrzygają jednak rankingu; stosujemy model
arkuszy i ograniczenie ε z publikacji.

## Odtworzenie tabeli 2

| Kolejność | STO [min] | Arkusze | Odpad [% arkusza] |
|---|---:|---:|---:|
| U1: Z2 → Z4 → Z3 → Z1 | 100 | 3 | 120 |
| U2: Z2 → Z4 → Z1 → Z3 | 80 | 3 | 120 |
| U3: Z1 → Z2 → Z4 → Z3 | 90 | 2 | 20 |
| U4: Z2 → Z1 → Z4 → Z3 | 90 | 2 | 20 |

Dla ε=0 otrzymujemy U2. Dla ε=10 wybieramy U3, a U4 jest równorzędnym
rozwiązaniem. Obie kolejności pojawiają się w zapisie odwiedzonych kandydatów.
U1 przekracza limit 90 min. Tym samym publikacja pokazuje oszczędność jednego
arkusza kosztem 10 dodatkowych minut sumy opóźnień.

## Maszyny, drzewo i ograniczenia obliczeń

Publikacja dotyczy jednej maszyny. Dla 2–8 maszyn używamy obecnego modelu
przepływowego AOA i identycznego ograniczenia STOmin + ε; to rozszerzenie
programu, sprawdzane niezależnie dla małych przykładów.

Drzewo pokazuje rzeczywiste przeszukiwanie w przód, dolną granicę odpadu,
STO, pozostałą powierzchnię i odcięcia przez próg ε lub granicę odpadu.
Nie odtwarza numeracji bloków wstecznego algorytmu z publikacji. Odpad
prefiksu obejmuje reszty zamkniętych arkuszy; w liściu dodajemy końcową rezerwę.
Zielona ścieżka jest zachowywana także przy skróceniu widoku drzewa.

Domyślny łączny budżet obu faz to 10 s i 100000 stanów. Gdy minimum STO nie
zostało potwierdzone, analiza zgłasza brak podstaw do ustalenia progu ε.
Jeżeli przerwano drugi etap, wynik pozostaje dopuszczalny, ale nie otrzymuje
potwierdzenia najmniejszego odpadu. Limit zapisu śladu i limit widoku nie
zmniejszają zakresu obliczeń. Heurystyki nie stanowią osobnego dowodu optimum.

## Weryfikacja

`tests/core/test_sheet_epsilon.py` obejmuje tabelę publikacji, wszystkie
24 kolejności przykładu, dokładne zapełnienie arkuszy, zerowe i błędne dane,
limity obliczeń oraz porównania z niezależnym przeglądem małych problemów
dla 1, 2, 3 i 8 maszyn, z gotowością i przezbrojeniami.

Uruchom `python scripts/check_engineering_waste.py`, aby sprawdzić przyciski
programu, ε=0/10, unieważnianie wyników, Theory, dwie strony Ganttów, drzewo,
eksport oraz niezmienność źródeł. Raport i podglądy trafiają do
`output/engineering-waste/raport.md`.
