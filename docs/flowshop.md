# Praca inżynierska: przepływ przez 1–8 maszyn

Główny plik: `data/esm/esm_jobs.csv`. Zachowuje jeden czas na zlecenie.
Po uruchomieniu strony wybrane są 3 maszyny i metody MT, MO, MZO, MOpt.
Wybór przykładu z listy ustawia przypisaną mu liczbę maszyn. Aby odtworzyć
jednomaszynowy przykład MOST, wybierz **START** z listy lub ustaw 1 maszynę.
Program tworzy operacje w pamięci bez zmiany CSV.

## Jeden plik i liczba maszyn wybierana w programie

Przycisk **Utwórz wykresy Gantta (2 × 2)** uruchamia obliczenia, jeżeli nie ma
wyników dla wszystkich zaznaczonych metod. W oknie wykresów zaznacz od jednej
do czterech metod i kliknij **Pokaż wybrane**. Wybór jednego wiersza w rankingu
nie ogranicza tego porównania. Wykresy mają wspólną skalę czasu i kolory zleceń.
Każde zlecenie przechodzi kolejno przez wszystkie wybrane maszyny.
Nie są to maszyny równoległe przyjmujące po jednym całym zleceniu.

Wybór sposobu liczenia czasu pozwala porównać dwa jawne założenia:

* **Łączny czas podzielony na maszyny**: dla czasu p i m maszyn operacja na
  każdym etapie trwa p/m. Suma czasów operacji zlecenia pozostaje równa p.
* **Pełny czas na każdej maszynie**: każdy etap trwa p, więc suma wynosi m·p.

Oba warianty wybiera się w ustawieniach czasu; czytają ten sam
`esm_jobs.csv`. [Lista 52 przykładów](../data/esm/README.md) obejmuje też
przypadki z dwiema kolejkami i analizę „co jeśli”.
Podział jest założeniem modelowym, a nie wyznaczeniem nieznanych
technologicznych czasów z pomiarów. Czasy nie są zaokrąglane przed obliczeniami.
Gotowość komponentów nadal blokuje M1, a STO naliczamy tylko po ostatnim etapie.
Pojedynczy czas przezbrojenia jest dzielony w wariancie łącznym i powtarzany
w wariancie pełnego czasu. Odpad całej linii nalicza się raz na zlecenie.

Przykłady posiadające kolumny czasów etapów domyślnie zachowują je bez zmian,
dzięki czemu przykłady artykułu odtwarzają swoje wyniki. Zmiana liczby maszyn
w interfejsie przełącza je na przeliczenie łącznego czasu przez program.
Dla danych z etapów sumujemy też bazowe czasy przezbrojeń przed podziałem.

W **Theory → ESM: 4 Gantty** pojawiają się MT, MO, MZO i MOpt w układzie 2 × 2.
Można wejść tam przyciskiem z trybu inżynierskiego, przekazując bieżący plik,
liczbę maszyn i sposób liczenia czasu. Cztery metody używają jednego snapshotu
danych i wspólnej skali oraz kolorów. Panel działa w tle; zmiana parametrów
unieważnia wykres i nie pozwala wyświetlić wyniku dla poprzednich danych.

## Model i wzory

Zlecenie j przechodzi przez każdą maszynę M1…Mm. Wszystkie maszyny stosują
tę samą kolejność zleceń (permutation flow shop). Operacje są nieprzerywalne,
każda maszyna wykonuje najwyżej jedną operację naraz. Zlecenie może czekać
między operacjami; czekanie nie blokuje poprzedniej maszyny. W podstawowych
przykładach zlecenia są gotowe w chwili 0 i czasy obejmują stałe przygotowanie.
Rozszerzony przykład dodaje jawne terminy gotowości i dodatkowe przezbrojenia.

Niech p[j,k] oznacza czas operacji, d[j] termin, C[j,k] chwilę zakończenia.
Dla ustalonej kolejności:

`C[j,k] = max(C[j-1,k], C[j,k-1]) + p[j,k]`, z zerowymi warunkami brzegowymi.

`T[j] = max(0, C[j,m] - d[j])`; `STO = suma T[j]`.

Najpierw minimalizujemy STO, potem odpad, następnie `Cmax = C[n,m]`. Przy braku
zmiennych odpadów jest to dotychczasowe kryterium STO/Cmax. Wcześniejsze etapy
nie naliczają dodatkowych kar za to samo zlecenie. Jeden kolor na Gantcie
oznacza to samo zlecenie na wszystkich maszynach. Czerwone obramowanie
ostatniej operacji wskazuje spóźnienie; pionowe linie to terminy.

## Podstawowe algorytmy

| Metoda | Ustalanie kolejności | Gwarancja |
|---|---|---|
| MT / EDD | rosnący termin | heurystyka |
| MO / SPT | rosnąca suma czasów na wybranych maszynach | heurystyka |
| MZO / LPT | malejąca suma czasów na wybranych maszynach | heurystyka |
| MOpt | podział i ograniczenia, dolne granice, dominacja | optimum po ukończeniu przeglądu |
| MOST | rozgałęzianie od końca według opóźnienia i zapasu czasu | optimum po ukończeniu przeglądu |
| ECO Waste | grupowanie materiałów/kształtów i poprawianie kolejności według STO/odpadu/Cmax | heurystyka |
| Component Ready + EDD | gotowe komponenty, termin, następnie poprawianie kolejności | heurystyka |
| Robust Monte Carlo | wybór spośród kandydatów według ryzyka opóźnień | ocena ryzyka, bez dowodu optimum |

MOpt zaczyna od najlepszej reguły oraz poprawiania przez przenoszenie zleceń.
Następnie rozbudowuje prefiksy kolejności od początku. Granica opóźnień
uwzględnia niezależne najwcześniejsze zakończenia pozostałych zleceń oraz
optymistyczne zakończenia uporządkowane na podstawie najkrótszych operacji.
Przypisanie ich do rosnących terminów daje dolną granicę sumy kar.
Granica Cmax uwzględnia pracę pozostałą na każdej maszynie.

Dla identycznego zbioru pozostałych zleceń oraz ostatniego zlecenia, jeśli
przezbrojenia/odpad zależą od kolejności, odrzucamy stan z nie mniejszym STO
i odpadem oraz nie wcześniejszą dostępnością każdej maszyny. Rekurencja
czasów jest monotoniczna, więc taki stan nie da lepszego wyniku.

Limit domyślny: 10 sekund i 100 000 odwiedzonych stanów. Zapis szczegółowego
śladu obejmuje do 2500 stanów i pełną najlepszą ścieżkę. Widok wybiera do 45
węzłów w GUI. To niezależne limity: rozmiar rysunku nie ucina optymalizacji.
Pomocnicza poprawa rozwiązania początkowego jest wykonywana także przy
zerowym budżecie przeszukiwania. Solver nie wylicza wszystkich remisujących
kolejności i nie gwarantuje leksykograficznie pierwszego optimum.

Gdy najlepszy wynik pochodzi z rozwiązania początkowego, odtworzone prefiksy
są tak oznaczone. Status w korzeniu mówi, czy optimum potwierdzono. Gałęzie
pominięte przez limit widoku nie są oznaczane jako odcięte.

## MOST dla 1–8 maszyn

MOST obsługuje STO i koszt opóźnień na 1–8 maszynach. Zlecenia muszą być gotowe
od chwili 0, a czasy przezbrojeń równe 0. Niech S oznacza sumę czasów jeszcze
nieustawionych zleceń, tᵢ czas obróbki, a Dᵢ termin. Dla kosztu do terminu
dolicza się tolerancję, a kᵢ oznacza stawkę kary. Dla STO kᵢ = 1.

- Bieżące opóźnienie wynosi aᵢ = max(0, S − Dᵢ), a składnik celu pᵢ = kᵢ · aᵢ.
- Zapas czasu wynosi rᵢ = Dᵢ − tᵢ. W pierwszej kolejności sprawdzane są
  zlecenia z aᵢ = 0. W ramach każdej grupy decyduje rosnący priorytet
  qᵢ = pᵢ + rᵢ, a przy remisie identyfikator zlecenia. W wariancie
  kosztowym qᵢ jest wskaźnikiem kolejności łączącym karę i zapas.
- Na jednej maszynie pierwszy pełny plan MOST wyznacza granicę U.
  Przy każdym wyborze, również po powrocie do wcześniejszego bloku,
  porównujemy Kₒₚ + pᵢ (dla STO odpowiednio Sₒₚ + pᵢ) z aktualnym U.
  Jeśli suma jest mniejsza lub równa U, tworzymy blok B. Dopiero w tym
  bloku sprawdzamy kolejne zlecenia. Przy sumie większej od U przekreślamy
  zlecenie w bloku rodzica.
- Jeżeli wszystkie pozostałe zlecenia mieszczą się w terminie w dowolnej
  kolejności i odpad jest stały, po pierwszym planie pozostałe permutacje
  sprawdzamy na końcu. Mogą dać remis, ale nie obniżą wyniku tej gałęzi.

Na wielu maszynach dla każdego kandydata oblicza się optymistyczne
chwile zwolnienia maszyn po pozostałych zleceniach. Następnie symuluje
się jego przejście maszynę po maszynie, z uwzględnieniem oczekiwania,
gdy maszyna zwolni się później. Uzyskany czas służy do obliczenia aᵢ.
Zapas czasu uwzględnia wszystkie operacje kandydata. Dolne ograniczenie
odtwarza sufiks od optymistycznych chwil zwolnienia każdej maszyny po
prefiksie. Wartość pełnego planu pochodzi z harmonogramu całej trasy.
Zapis „C≥12” oznacza, że zlecenie zakończy się najwcześniej w 12. minucie.
Wartość a = 0 przy takim oszacowaniu daje pierwszeństwo przy wyborze, ale
ostateczne oczekiwanie na kolejnych maszynach może zwiększyć opóźnienie.
Przykłady [Dwie kolejki 6 i 7](../data/esm/two_stage/README.md) pozwalają
sprawdzić tę samą produkcję przed dodaniem M3 i po jej dodaniu.
Definicje i uzasadnienie ograniczeń opisuje [podrozdział MOST](Podrozdzial_MOST.pdf).

### Jak czytać drzewo MOST

Kliknij **Utwórz drzewo MOST**. Tytuł okna zawiera metodę, rodzaj widoku i nazwę
przykładu. Numery B pokazują kolejność rozwijania widocznych bloków. Po potwierdzeniu
optimum zielone ścieżki wskazują wszystkie widoczne
plany o minimalnym koszcie lub STO. Widok **Najlepsza ścieżka** pokazuje
tylko harmonogram wybrany do realizacji. Gdy plany mają ten sam koszt lub STO,
o wyborze decyduje następnie mniejszy odpad i wcześniejsze zakończenie
produkcji. Jeżeli dana gałąź może jedynie wyrównać wynik główny i nie poprawi
pozostałych kryteriów, MOST może sprawdzić ją po potwierdzeniu optimum.
Po wyczerpaniu limitu czasu, stanów lub miejsca na dodatkowe plany widok
informuje, że lista remisów może być niepełna. Gdy w danym bloku metoda
najpierw rozwinęła inną gałąź, dopisek „pierwszy wybór” wskazuje tę gałąź.
Drzewo powstaje od końca, a kolejność w liściu czyta się od początku produkcji.
Legenda zmienia się wraz z widokiem. Oznaczenie MT pojawia się tylko wtedy,
gdy widać żółty fragment drzewa.

- **Drzewo rozwiązań** zawiera bloki B. Przekreślone zlecenie oznacza odcięcie.
- **Drzewo z obliczeniami odcięć** podaje przy każdym odcięciu rachunek
  i granicę obowiązującą w chwili sprawdzenia.
- Gdy na wielu maszynach dopiero dodatkowe oszacowanie wyklucza wybór,
  widok szczegółowy nosi nazwę **Drzewo z blokami O**. Taka gałąź prowadzi
  do bloku O z obliczeniem dolnej granicy. Bezpośrednie odcięcia pozostają
  przekreślone.

W **ART3, przykład 2, W2** przy wejściu do B3 obowiązuje granica 350 j.p.
Tylko Z5 mieści się w tej granicy (270 + 80 = 350) i prowadzi do B4.
Z4 (270 + 120 = 390) i Z3 (270 + 140 = 410) odpadają od razu.
Po poprawie planu w B8 kolejne wybory są porównywane z granicą 300 j.p.

W **Wszystkie drzewa i porównanie** można zestawić od jednego do czterech
widoków z bieżącej sesji, także z różnych przykładów. Dla MOST dostępne są
również **Pierwsza ścieżka** i **Najlepsza ścieżka**. Metody bez drzewa
przeszukiwania pokazują kolejność wykonania zleceń w widoku **Ścieżka planu**.
MOST zapisuje do 500 stanów oraz uzupełnia najlepszą ścieżkę. Rysunek pokazuje
do 45 bloków B. Limit widoku nie ogranicza obliczeń.

### START i ART3 na jednej maszynie

W `esm_jobs.csv` priorytety początkowe dla Z1–Z4 wynoszą 170, 160, 80 i 130.
MOST ustawia od końca Z3, Z1 i Z4. Pełny plan Z2 → Z4 → Z1 → Z3 daje STO 80 min.
Blok po ustawieniu Z1 na końcu ma bieżące STO 30 min. Jego trzy kontynuacje
dają co najmniej 170, 90 i 140 min, więc zostają odcięte. Drzewo ma pięć
bloków, w tym jeden liść z pełnym planem.

Pierwsza ścieżka START obejmuje B1–B4. Drzewo rozwiązań pokazuje również B5.
W tym przykładzie nie ma odcięć wymagających bloku O.

**ART3, przykład 2, W1.** Po wybraniu Z5 i Z4 pozostaje S = 90, a dotychczasowy
koszt wynosi 140 j.p. Wszystkie trzy zlecenia w B3 mają dodatnie opóźnienie.

| Zlecenie w B3 | p | r | q = p + r | Dalszy przebieg |
|---|---:|---:|---:|---|
| Z2 | 90 − 60 = 30 | 20 | 50 | Pierwszy wybór do B4, potem Z3 do B5. Koszt 170 j.p. |
| Z3 | 90 − 70 = 20 | 40 | 60 | Po powrocie do B3 przejście do B6, potem Z2 do B7. Koszt 160 j.p. |
| Z1 | 90 − 30 = 60 | 10 | 70 | Odcięcie, bo 140 + 60 > 160. |

Pierwszy plan to Z1 → Z3 → Z2 → Z4 → Z5. Minimum **160 j.p.** osiąga
Z1 → Z2 → Z3 → Z4 → Z5. Drzewo ma **13 bloków B**.
Po powrocie do B2 wybór Z2 prowadzi do B8 (80 + 80 = 160), a Z3 do B9
(80 + 70 = 150). Z B10 wybór Z5 prowadzi do B11 (120 + 30 = 150).
Żadne z tych przejść nie jest przekreślone.

**ART3, przykład 2, W2.** Dla kosztu opóźnień wartości pᵢ w B1 wynoszą
170, 140, 260, 240 i 320 j.p., a wartości qᵢ wynoszą 180, 160, 300, 270
i 380. Pierwsza ścieżka wybiera Z2 na koniec i daje 350 j.p. w B5.
W B7 Z3 ma zerowe opóźnienie i q = 40, więc ma pierwszeństwo przed spóźnionym
Z1 z q = 30. Przejście przez Z3 do B8 daje potwierdzone minimum **300 j.p.**
Drzewo ma **13 bloków B**. Z B2 wybór Z5 prowadzi do B9 (140 + 160 = 300),
a z B10 wybór Z2 do B11 (170 + 120 = 290). Po powrocie z B8 odcinamy
bezpośrednio Z1 w B7, Z3 w B2 oraz Z5 w B1. Każda z tych trzech sum wynosi
320 j.p. i przekracza nową granicę 300 j.p.

W B6 obie alternatywy Z1 i Z3 dają po 380 j.p. Już przy wejściu
przekraczają 350 j.p., dlatego widnieją przy nich tylko przekreślenia.

**Dylewski, przykład 1.** W B4 plan Z2 → Z1 → Z3 daje STO = 11 min.
W B5 po wyborze Z1 suma 9 + 2 = 11 pozwala utworzyć B6. Plan
Z3 → Z1 → Z2 ma to samo STO. Obie ścieżki są optymalne.

**Dylewski, przykład 4.** Po B8 obowiązuje STO = 160 min. W B7 wybór
Z3 daje 160 + 10 = 170, więc wystarcza przekreślenie. Natomiast Z1 prowadzi
z B9 do B10 (120 + 40 = 160) i z B11 do B12 (110 + 50 = 160).

### Kontrola drzew MOST na przykładach z aplikacji

[Zestawienie wyników](Weryfikacja_drzew_MOST.csv) porównuje drzewa z wersji
`808dd9d` z poprawionymi drzewami przy domyślnej liczbie maszyn każdego
przykładu. Dla 51 przykładów sprawdzono oddzielnie STO i koszt opóźnień.
W każdej z 102 prób przeliczono wszystkie kolejności dopuszczonych zleceń.
Przy dwóch kolejkach wynik dotyczy tylko zleceń, które przeszły kontrolę
komponentów. Pozostałe 17 przykładów oznaczono jako niedostępne dla MOST.

W 22 przykładach zmieniła się liczba bloków B lub O. W 15 z nich wcześniejsze
drzewo pomijało co najmniej jeden plan o minimalnym STO lub koszcie.
Wartość minimum i wybrana kolejność pozostały bez zmian. W przykładzie 4
z MPER 2017 na dwóch maszynach cztery plany mają STO równe 0 min. Dwa kończą
się po 51 min, a pozostałe dwa po 52 min. Widok najlepszej ścieżki wskazuje
jeden z planów trwających 51 min.

### Jak czytać wyniki porównania

W eksporcie historyczna kolumna `liscie` liczy widoczne bloki B, a
`pelne_plany` liczy kompletne harmonogramy. Pierwszy plan MOST i jego wartość
są osobnymi polami. W W1 pierwszy plan jest w B5, a pierwszy plan z minimum w B7.

W porównaniu czasu `czas_do_pierwszego_planu_s` oznacza pierwszą wykonalną
kolejność. `czas_do_najlepszego_wyniku_s` oznacza chwilę, w której metoda
po raz pierwszy uzyskała końcową wartość głównego kryterium. Czas całych
obliczeń obejmuje również sprawdzanie odcięć i potwierdzanie optimum.
Jeżeli wyszukiwanie zakończył limit, status wyniku wskazuje brak potwierdzenia.
MOST zapamiętuje granice dla powtarzających się zbiorów zleceń. Przy
większych instancjach wielomaszynowych poprawia również plan początkowy
przez przenoszenie zleceń przed sprawdzaniem gałęzi.
Przy co najmniej czterech maszynach dolne ograniczenia dla prefiksów
od dwóch do czterech zleceń mogą zostać obliczone przez przegląd
ich kolejności. Najwcześniejszą chwilę zwolnienia każdej maszyny i
minimalny koszt prefiksu wyznacza się osobno, co daje dolne ograniczenia.
[Porównanie czasów MOST i MOpt](Porownanie_MOST_MOpt.csv) zawiera mediany
dla 41 wariantów zmierzone przed poprawką priorytetu kosztowego.

Kolumna `pierwszy_blok_z_wynikiem` oznacza pierwszy blok z końcową wartością
celu w numeracji widocznego drzewa rozgałęzianego od końca. Dla MOpt na
większej liczbie maszyn numeracja widoku nie jest kolejnością odwiedzania.
`stany_do_najlepszego_wyniku` liczy faktycznie odwiedzone stany
przeszukania do uzyskania tej wartości. Zero oznacza wynik uzyskany
w fazie budowania lub poprawiania planu początkowego. Wyniki zestawiono
w [porównaniu bloków](Porownanie_blokow_MOST_MOpt.csv).

Na wielu maszynach przy równym koszcie lub STO dodatkowa dolna granica odpadu obejmuje
znane przejścia w sufiksie, najtańsze wejście z prefiksu do sufiksu
i wagę najtańszego drzewa rozpinającego pozostałe zlecenia. Każde
połączenie tego drzewa wycenia się w tańszym z dwóch kierunków.

## Zgodność drzewa MOpt z artykułem

Komplet pięciu wykorzystanych dokumentów: [materiały źródłowe](../data/esm/article/sources/README.md).
Notatka ESM zawiera też przykład z 3 zleceniami, który nie ma oddzielnej pozycji
na liście. Jej reguła MZa (`termin − czas`) różni się od MZO/LPT w programie.
Przykład czterozleceniowy odtwarzamy na jednej maszynie z minimum STO 80 min.
Wybranie trzech maszyn dla tych danych uruchamia rozszerzenie modelu AOA.
Przy potwierdzonym optimum, gotowości od startu i stałych czasach operacji
widok STO i kosztu dla jednej lub dwóch maszyn buduje kolejność od końca.
Numer `Bᵢ` odpowiada kolejności wyznaczenia bloku. Przekreślone zlecenie ma
krótką strzałkę zakończoną bez kolejnego bloku. Na jednej maszynie blok
pokazuje pozostały czas, sumę naliczonych kar i wartość `p(i)` dla kandydatów.
Na dwóch maszynach liść podaje zarówno ograniczenie `Sbrk`, jak i właściwe
STO lub koszt po uwzględnieniu oczekiwania na M2. ART3 1/W1 daje 7 bloków.
Jednomaszynowy widok MOpt-ε najpierw ustala minimum STO, a następnie rozwija
dodatkowe gałęzie dopuszczone przez ε i rozlicza arkusze w liściach.
W pozostałych konfiguracjach widok korzysta ze śladu solvera AOA i pokazuje
kolejność od początku. Drzewo powstaje po każdym przeliczeniu z bieżących
danych i ustawień. Zielona gałąź wskazuje plan MOpt, żółta plan MT, a
czerwona pozostałą alternatywę. Przekreślenie oznacza rzeczywiste odcięcie.
W widoku publikacji żółty pokazuje tylko fragmenty MT obecne w jej drzewie.

Źródło: A. Jardzioch, R. Dylewski, “Determining the minimum sum of production
order delays in a two-machine system”, MPER 8(3), 2017, 31–39,
DOI 10.1515/mper-2017-0026. Folder `data/esm/article` zawiera źródłowy PDF
i pliki `esm_paper_01.csv`…`04.csv`, które przepisują
dane z tabel 1, 3, 5 i 7. Minimalne STO: 9, 6, 1, 0 minut.

Publikacja używa określenia blokowania/czekania na M2, lecz wyniki tabel
i harmonogramy odtwarzamy powyższą rekurencją z czekaniem między etapami.
Nie jest to odrębny wariant bez bufora blokujący poprzednią maszynę.
Rozszerzenie na m maszyn stosuje własne, weryfikowane granice i rozgałęzianie
od początku; nie przedstawia dwumaszynowego wzoru publikacji jako dowodu dla m.

## Dane, warianty i granice

CSV UTF-8: `zlecenie`, ciąg `czas_m1_min`…`czas_mm_min`, `termin_min`.
Każdy czas i termin musi być dodatni i skończony, identyfikatory unikalne.
Wymagane są czasy wszystkich etapów. Nie ma dopisywania fikcyjnych maszyn.
Wybranie m mniejszego niż liczba kolumn używa pierwszych m etapów; termin
odnosi się wtedy do ostatniego wybranego etapu. Dla porównań raportowych
używamy wszystkich etapów zapisanych w danym scenariuszu.

Przykłady są syntetyczne, oprócz jawnie oznaczonych danych publikacji.
Nazwy wcześniejszych CSV zachowano dla skrótów. Aktualne opisy widać na liście
przykładów. `esm_jobs_10_mixed_constraints.csv` przedstawia teraz konflikt
STO–odpad, a `esm_flow_10_urgent.csv` porównanie MOpt z limitem i bez przerwania.
Regeneracja: `python scripts/generate_esm_examples.py`.

CSV `czas_obrobki_min` uruchamia przepływ z podziałem czasu w programie.
W zależności od danych i celu dostępnych jest do ośmiu metod. Dla odpadu
arkuszy dostępnych jest sześć metod, bez MOST i Robust Monte Carlo.
Ograniczenia dowolnego wyboru dozwolonych maszyn pozostają niedostępne:
przepływ ma stałą trasę M1…Mm, a nie przydział do maszyn równoległych.

## Trzy dodatkowe metody: przykład 3 maszyn / 10 zleceń

Testy i raporty korzystają z `tests/fixtures/esm/esm_flow_10_eco_components.csv`.
To zestaw syntetyczny, poza listą przykładów programu. Podstawowe dane
artykułów pozostają w `data/esm`.

* `components_ready_min` blokuje start przygotowania na M1 do wskazanej chwili.
  `UNSCHEDULABLE` oznacza trwały brak komponentów: żaden etap tego zlecenia
  nie jest uruchamiany. Wynik wskazuje brakujące zlecenia i plan częściowy.
* `czas_przezbrojenia_m1_min`…`czas_przezbrojenia_mm_min` określają bazowe
  dodatkowe przygotowanie na każdym etapie. Brakujące opcjonalne etapy mają 0.
  Bez tych kolumn `czas_przezbrojenia_min` jest wspólną wartością dla każdego
  etapu. Pierwsze zlecenie nie ma dodatkowego przezbrojenia. Zmiana materiału
  daje mnożnik 1, samego kształtu 0.45, obu naraz 1.2; bez zmiany mnożnik to 0.
* Przygotowanie jest nieantycypacyjne: zaczyna się dopiero po zwolnieniu
  maszyny i zakończeniu poprzedniego etapu danego zlecenia.
* `odpad_kg` naliczamy raz na wykonane zlecenie. `odpad_przezbrojenia_kg`
  oznacza łączny odpad zmiany dla całej linii, pomnożony przez powyższy mnożnik;
  nie jest ponownie dodawany na każdej maszynie.

Te zasady obowiązują wszystkie porównywane metody, także MT/MO/MZO/MOpt.
MOpt na rozszerzonych danych stosuje kontekst ostatniego zlecenia w dominacji
i dodatkową granicę odpadu. Potwierdzenie dla dopuszczonych zleceń nie oznacza
wykonalności całego zamówienia, jeśli inne zlecenia mają brak komponentów.

**Badanie Monte Carlo i raport** w sekcji **3. Wykresy** pozwala porównać
metody na wspólnych kalendarzach, włączyć straty materiału i przeplanowanie
oraz sprawdzić różne oferty dostaw. [Opis doświadczenia i gotowy zapis](../examples/badanie_AOA/README.md)
zawiera także format macierzy przezbrojeń używanej w planie nominalnym.

Poniższy opis dotyczy metody **Robust MC** wybierającej plan początkowy.
Robust MC domyślnie porównuje różne kolejności w 1000 symulacjach z ziarnem 42.
W oknie obliczeń można wybrać także 5000 lub 20 000 prób na każdą kolejność.
Pauza działa między próbami. Opcja **Zapisuj i wznawiaj serie z dysku**
zachowuje próby i stan generatora w `~/.aoa/robust.sqlite3`. Po ponownym
uruchomieniu zaznacz tę samą opcję i uruchom obliczenia dla tych samych danych.
Pula obejmuje również wcześniejsze wyniki ECO/Component sprzed dodatkowych
przebiegów poprawiania: nominalne optimum nie musi minimalizować ryzyka.
Wybraną kolejność ocenia ponownie na osobnej serii tej samej długości z ziarnem 43.
Ta seria nie wybiera nowego zwycięzcy. Kolumna P90 w GUI pochodzi z weryfikacji,
a szczegóły pokazują obie serie i przybliżony przedział 95% dla średniego STO.
Przedział nie opisuje pojedynczego wykonania ani niepewności parametrów modelu.
Domyślne profile są syntetyczne: MTBF=80 h, MTTR=2 h oraz 3% ryzyka po
przezbrojeniu z oknem 2 h i przestojem 1 h. Te wartości nie są pomiarami
konkretnej fabryki. Do silnika symulacji przekazujemy godziny, a wyniki
przeliczamy na minuty; poprawiono również adapter starego CSV inżynierskiego.
Awaria wstrzymuje i wznawia operację; jej opóźnienie propaguje się na dalsze
etapy. Ryzyko oceniamy przy ustalonej kolejności, bez dynamicznego przeplanowania.

Dla dwóch kolejek najpierw sprawdza się magazyn i rezerwuje dostępne części.
W każdej próbie losuje się opóźnienie każdej wykorzystanej przyszłej partii
według opcjonalnych kolumn `delay_probability` i `delay_min` w `inventory.csv`.
Ustalony przydział pozostaje wspólny dla wszystkich metod. Zlecenie czeka
na najpóźniejszą wymaganą partię. Zlecenia bez pełnego pokrycia pozostają poza planem.
[Przykłady 08, 09 oraz 12–15](../data/esm/two_stage/README.md) obejmują również
opóźnienie mieszczące się w zapasie czasu i zmianę preferowanej kolejności.

Po uwzględnieniu liczby niezaplanowanych zleceń kryterium wyboru dla STO lub
kosztu Y ma postać R(Y) = średnia(Y) + 0,5 × max(0, P90(Y) − średnia(Y)).
Remisy rozstrzygają odpad masowy i analogiczna miara czasu zakończenia.
Przy celu masowym odpad ma pierwszeństwo przed R(STO). Same przerwy
nie powodują utraty materiału ani powtórzenia zakończonych czynności.
Główna tabela nadal porównuje nominalne STO, odpad i czas zakończenia,
obok pokazuje P90 czasu zakończenia, a opis wyniku także średnie/P90 STO.
Gantt jest nominalny i nie przedstawia jednej wylosowanej awarii.
Brak dopuszczonych operacji oznacza brak oceny ryzyka, nie zerowe ryzyko.

Raport ośmiu przypadków odtwarza `scripts/report_engineering_methods.py` i zapisuje
go w `output/engineering-case-studies`. [Opis przykładów](engineering-cases.md).

ECO i Component w modelu przepływowym zaczynają od wcześniejszej poprawy
wstawianiem (po dwa przebiegi dla trzech wybranych startów), potem kontynuują
wstawianie i zamiany do lokalnej zbieżności lub limitu 3000 różnych ocen
kolejności na metodę. Cache jest lokalny dla wywołania. Wynik pozostaje
heurystyczny; osiągnięcie optimum można potwierdzić przez porównanie z ukończonym MOpt.

Nie zmieniono zainstalowanej aplikacji ani instalatora. Istniejące pliki w
katalogu danych zainstalowanej aplikacji nadal nie są automatycznie nadpisywane.

## Sprawdzenie

### Wygodna praca z wynikami

1. Wybierz przykład lub wskaż CSV. Po ręcznej edycji ścieżki kliknij **Wczytaj**.
   Podgląd i poprzednie wyniki zostają wyczyszczone, aby nie użyć danych innego
   pliku. Pod tabelą wejściową widać faktycznie wczytany plik i ustawienia.
2. Wybierz **Podstawowe**, **Rozszerzone** lub **Wszystkie**. Licznik przy
   nazwie pokazuje liczbę dostępnych metod. Możesz zaznaczać je pojedynczo.
   Zmiana zestawu wymaga nowego porównania.
3. Uruchom obliczenia. Animowany pasek oznacza pracę, a licznik pokazuje czas od
   uruchomienia, bez szacowania procentu ukończenia. Przycisk obliczeń pozostaje
   nieaktywny do zakończenia zadania. Zmiana danych podczas pracy unieważnia
   poprzedni wynik; nie przerywa obliczeń silnika.
4. **Zapisz porównanie CSV** eksportuje ranking wszystkich obliczonych metod.
   **Zapisz operacje CSV** zapisuje operacje każdej metody wraz z maszyną,
   czasami, przezbrojeniami i opóźnieniem po ostatniej maszynie. Zablokowane
   zlecenie ma powód braku i puste czasy, zamiast pozornego wykonania w chwili 0.
5. Zaznacz wiersz rankingu i kliknij **Kopiuj opis wyniku**. Opis zawiera
   kolejność, kryteria, parametry i status optimum. Dla planu niepełnego zaznacza,
   że STO dotyczy tylko zaplanowanej części. Przerwany MOpt nie otrzymuje
   potwierdzenia optimum, a Robust nie otrzymuje dowodu optimum ryzyka.
6. W oknie Ganttów kliknij **Zapisz układ** i wybierz folder.
   W podfolderze `esm_gantty_<czas>` znajdziesz aktualny układ w plikach
   `gantty_01.png` i `gantty_01.svg`.

Kolumna `liscie` liczy wszystkie widoczne bloki B według przyjętej
nazwy w eksporcie. `etykiety_galezi` liczy wszystkie pola Z między blokami,
w tym pola przekreślone. `odciete_galezie` podaje liczbę przekreślonych
pól, a `pelne_plany` liczbę bloków z kompletnym harmonogramem. Widok
obejmuje do 45 bloków. Kolumny `pelne_plany_przeszukania` i
`odciecia_przeszukania` podają liczniki faktycznego przeszukania niezależnie
od limitu widoku. Dla odpadu arkuszy liczniki przeszukania dotyczą etapu
minimalizacji odpadu w granicy STO.

CSV wynikowy ma kodowanie UTF-8 z BOM, separator średnik i przecinek dziesiętny,
aby łatwo otwierał się w polskim Excelu. Eksport zawiera ścieżkę źródła, SHA-256
wczytanych bajtów, liczbę maszyn i kod interpretacji czasu (`total`, `per_machine`
lub `file`). Wartości ryzyka pochodzą z niezależnej weryfikacji, jeżeli jest
dostępna; kolumny serii, liczby symulacji i ziarna wskazują ich pochodzenie.

Eksport i kopiowanie korzystają z gotowego wyniku, bez ponownego obliczania.
CSV zapisywany jest przez plik tymczasowy, więc nieudany zapis nie zastępuje
poprzedniego raportu. Dane w `data/esm` oraz własny źródłowy CSV są chronione
przed zastąpieniem eksportem. Anulowanie okna wyboru niczego nie zapisuje.
Jeśli plik zmienisz w innym programie, kliknij **Wczytaj**, by użyć nowej treści;
dotychczasowe wyniki nadal opisują wcześniej wczytany zestaw.

### Zakres weryfikacji

Testy obejmują cztery przykłady artykułu, niezależny pełny przegląd małych
przypadków dla 1/2/3/8 maszyn, brak nakładania operacji i naruszeń kolejności,
sumowanie kar tylko na ostatnim etapie, limity, błędne CSV, spójność drzewa
i wszystkie dołączone scenariusze. Osobno sprawdzamy rzeczywiste okno Tk.

Raport z obliczeniami i obrazami generuje `scripts/report_esm_flowshop.py`.
Zmierzony czas silnika nie jest pomiarem uruchamiania ani renderowania GUI.

## Kierunek obliczeń w drzewach

W modelu jednomaszynowym bez przerw ostatnie zlecenie kończy się w chwili S równej sumie pozostałych czasów obróbki. W zapisie MPER 2014 p(i) = S − d(i), op(i) = max(0, p(i)). Po zapisaniu opóźnienia odejmuje się czas obróbki. EDD, SPT i LPT zwracają kolejność produkcyjną. Do rozliczania od końca pobiera się jej elementy w odwrotnej kolejności. Dla kosztu ART3 stosuje się tolerancję i stawkę. W MOST priorytet q służy wyłącznie do porządkowania wyborów.

Przy dwóch maszynach w drzewie MOpt z MPER 2017 sumuje się dodatnie części p(i) = S1 + t2(i) − d(i). Daje to dolną granicę. Wynik w liściu uwzględnia rzeczywisty koniec na M2. MOST stosuje wzmocnione oszacowanie dostępności kolejnych maszyn. Dla wielu etapów, przezbrojeń i oczekiwania na dostawy program oblicza harmonogram z pełnych czasów operacji. Jednomaszynowy widok „Opóźnienia od końca” rozlicza gotową kolejność z odjęciem przerw.

[Zestawy 10–19](../data/esm/two_stage/README.md) obejmują zapas początkowy, dostawy przed zakończeniem pierwszego zlecenia i po nim, braki oraz pusty magazyn.
