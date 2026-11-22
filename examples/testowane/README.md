# Przypadki graniczne AOA

Dziewięć syntetycznych zestawów z 3–4 zleceniami. Przypadki **05–08** łączą dwie kolejki, minimalizację odpadu arkuszy i porównanie MOpt z MZO. Przypadek **09** pokazuje awarię M2 w zadanej minucie. Każdy ma własny CSV do wczytania w AOA.

## MOpt, MZO i odpad przy dwóch kolejkach

Kolejka komponentów rezerwuje części z magazynu według terminów zleceń. Dostępność kompletu ustala najwcześniejszy start produkcji. Kolejka produkcji szereguje dopuszczone zlecenia na dwóch maszynach. MOpt minimalizuje odpad przy ograniczeniu `STO ≤ STOmin + ε`, gdzie STO to suma opóźnień w minutach. MZO ustawia zlecenia według malejącej sumy czasów na obu maszynach. W trybie odpadu aplikacja sprawdza, czy wynik MZO mieści się w tym samym limicie.

W trybie **Praca inżynierska** wybierz `zlecenia.csv`, ustaw **2 maszyny**, czasy etapów z pliku i cel **Odpad arkuszy**. Trzy pliki `zlecenia.csv`, `bom.csv` i `inventory.csv` trzymaj razem. W oknie **Co jeśli i dlaczego** ustaw wartość bazową ε, wybierz zdarzenie, a następnie uruchom **Oblicz wariant** dla MOpt albo MZO.

| Dane wejściowe | Bazowe ε | Zdarzenie |
|---|---:|---|
| [05 — próg ε](05_prog_epsilon/zlecenia.csv) | 2 min | Zmiana dopuszczalnego wzrostu STO o `+1` min |
| [06 — minuta opóźnienia dostawy](06_dostawa_minuta/zlecenia.csv) | 1 min | Opóźnienie lub przyspieszenie dostawy, partia `LOT-LATE`, `+1` min |
| [07 — brak komponentu](07_brak_komponentu/zlecenia.csv) | 0 min | Uzupełnienie lub ubytek części, partia `LOT-Z3`, `-1` szt. |
| [08 — przeplanowanie arkuszy](08_przeplanowanie_arkuszy/zlecenia.csv) | 0 min | Błąd maszyny – strata arkusza, Z1, `1`% powierzchni arkusza |

### Wyniki MOpt

Każda komórka podaje liczbę arkuszy i STO. Szczegóły o gotowości kompletów, limitach oraz wyniki MZO są w [wyniki.csv](wyniki.csv).

| Przypadek | Bazowo | Po zdarzeniu, stara kolejność | Po zdarzeniu, nowy plan |
|---|---|---|---|
| 05 | 3 arkusze, STO 8 min | 3 arkusze, STO 8 min | **2 arkusze, STO 11 min** |
| 06 | 3 arkusze, STO 11 min | 3 arkusze, STO 12 min | **2 arkusze, STO 13 min** |
| 07 | 3 arkusze, STO 1 min, 4/4 zlecenia | 2 arkusze, STO 0 min, 3/4 zlecenia | **2 arkusze, STO 0 min, plan częściowy** |
| 08 | 2 arkusze, STO 12 min | 3 arkusze, STO 12 min | **2 arkusze, STO 12 min** |

- **05. Jedna minuta otwiera drogę do dwóch arkuszy.** Komplet Z3 jest gotowy po 12 min. Przy ε = 2 min limit STO wynosi 10 min i potrzeba trzech arkuszy. Gdy limit rośnie do 11 min, MOpt wybiera `Z2 → Z3 → Z4 → Z1`. Pierwszy arkusz zajmują Z2 i Z3 (95%), drugi Z4 i Z1 (94%). Odpad spada ze 111% do 11% powierzchni jednego arkusza. MZO też używa dwóch arkuszy, przy STO 19 min poza limitem.
- **06. Późniejsza dostawa daje lepszy wynik materiałowy przy tym samym ε.** Gotowość Z1 przesuwa się z 16 na 17 min. Minimum STO rośnie z 11 do 12 min, więc limit rośnie z 12 do 13 min. Plan `Z2 → Z4 → Z3 → Z1` osiąga STO 13 min w obu wariantach dostępności. Mieści się w limicie dopiero po zmianie i zużywa dwa arkusze. MZO po zmianie przekracza limit przy STO 20 min.
- **07. Brak jednej sztuki pozornie oszczędza arkusz.** Do Z3 potrzeba dwóch sztuk `KIT` i jednej `SPEC`. Przy stanie `SPEC` równym zero kolejka komponentów blokuje Z3. Zużycie dwóch arkuszy i STO 0 min dotyczą pozostałych trzech zleceń. Wynik ma status `PARTIAL_PLAN`.
- **08. Przeplanowanie odzyskuje arkusz bez dodatkowego opóźnienia.** Komplet Z1 jest gotowy w 17. minucie. W bazowej kolejności Z4 i Z1 zajmują wspólnie 100% drugiego arkusza. Dodatkowa strata 1% przy Z1 powoduje przekroczenie pojemności w tej parze. Po zamianie Z2 z Z4 MOpt łączy Z3 z Z4 (89%) oraz Z2 z Z1 (95% ze stratą) i utrzymuje STO 12 min. MZO po zmianie zużywa trzy arkusze przy STO 42 min.

## Pozostałe przypadki 01–04

W przypadkach 01–03 zmieniamy jeden parametr i odczytujemy plan bazowy, starą kolejność po zmianie oraz nowy plan. Przypadek 04 pokazuje pojedyncze wyniki z próby walidacyjnej Robust Monte Carlo.

| Dane wejściowe | Przypadek | Wynik |
|---|---|---|
| [01 — termin](01_termin/zlecenia.csv) | Termin Z3 z 31 na 32 min | Lider wśród MT, MO i MZO zmienia się z MT na MO. Koszt ponownie obliczonego MT rośnie z 78 do 184 j.p. |
| [02 — arkusze](02_arkusze/zlecenia.csv) | Z2 zużywa na straty dodatkowy 1% powierzchni arkusza | Zużycie rośnie z 2 do 3 arkuszy, STO nadal wynosi 0 min. |
| [03 — komponenty](03_komponenty/zlecenia.csv) | Z partii `LOT-NOW` wypada 1 komplet | Kara obliczona dla planu spada z 697 do 0 j.p. Z3 wypada z planu i pokrycie zamówień spada z 3/3 do 2/3. |
| [04 — rzadka awaria](04_rzadka_awaria/zlecenia.csv) | Losowe przestoje na dwóch maszynach | Plan nominalny i P95 kończą po 24 min. W najdłuższej symulacji koniec wypada po 176,59 min. |

### Uruchomienie w AOA

W trybie **Praca inżynierska** kliknij **Wybierz CSV**, otwórz plik `zlecenia.csv` i ustaw liczbę maszyn. W przypadkach 01–03 otwórz **Co jeśli i dlaczego**, wybierz zdarzenie z tabeli, ustaw parametr i kliknij **Oblicz wariant**. Dla pierwszego przypadku użyj **Porównaj algorytmy**, żeby zobaczyć wyniki wszystkich metod.

| Przypadek | Maszyny | Kryterium i metoda | Parametr |
|---|---:|---|---|
| 01 | 2 | Koszt opóźnień, MT / MO / MZO / MOpt | Zmiana terminu klienta, Z3, `+1` min |
| 02 | 1 | Odpad arkuszy, MOpt, ε = `0` min | Błąd maszyny – strata arkusza, Z2, `1` |
| 03 | 1 | Koszt opóźnień, MOpt | Uzupełnienie lub ubytek części, `LOT-NOW`, `-1` szt. |
| 04 | 2 | STO, Robust Monte Carlo | Domyślny profil AOA, wyniki ryzyka metody Robust |

W przykładzie 03 trzy pliki muszą leżeć razem. Program automatycznie wczytuje [BOM](03_komponenty/bom.csv) i [magazyn](03_komponenty/inventory.csv) z katalogu zleceń.

### Odczyt wyników

### 01. Jedna minuta zmienia kolejność MT

| Metoda | Bazowo | Po zmianie, stara kolejność | Po zmianie, nowy plan |
|---|---:|---:|---:|
| MT | 78 | 78 | 184 |
| MO | 88 | 88 | 88 |
| MZO | 276 | 260 | 260 |
| MOpt | 48 | 48 | 48 |

Wartości podano w j.p. kary. W bazowym planie MT zlecenia Z3 i Z4 mają ten sam termin. Z3 ma krótszy łączny czas i wchodzi wcześniej. Po zmianie terminu MT ustawia Z4 przed Z3. Koniec Z3 na M2 przesuwa się z 25 do 38 min. Z3 kończy wtedy 6 min po swoim nowym terminie i nalicza 96 j.p. kary. Samo przesunięcie terminu przy zachowaniu starej kolejności pozostawia 78 j.p. MOpt nadal osiąga potwierdzone minimum 48 j.p.

### 02. Jeden punkt procentowy wymusza nowy arkusz

Powierzchnie wyrobów to kolejno 60%, 40%, 60% i 40%. Dwa arkusze są wykorzystane w całości. Po dodaniu straty 1% do Z2 łączne zajęcie rośnie do 201% powierzchni jednego arkusza, więc każda kolejność wymaga co najmniej trzech arkuszy. Wynik po zmianie to 100% odpadu w przeliczeniu na powierzchnię jednego arkusza, w tym 1% straty procesu i 99% niewykorzystanej powierzchni.

### 03. Wynik częściowy daje pozorną oszczędność

Przy trzech kompletach MOpt wykonuje Z3, Z1, Z2 i nalicza 697 j.p. kary. Przy dwóch kompletach kolejka komponentów dopuszcza Z1 i Z2 według terminów. Oba kończą na czas, a Z3 ma status zablokowanego. Kara 0 j.p. dotyczy dwóch z trzech zleceń. W wyniku pojawia się `PARTIAL_PLAN`.

### 04. P95 pomija rzadki, kosztowny czasowo przestój

Robust wybrał kolejność Z4, Z1, Z2, Z3. Nominalny koniec to 24 min, a STO 0 min. W osobnej próbie 1000 symulacji z ziarnem 43 wystąpiło 7 realizacji z awarią, czyli 0,7%. Najdłuższa realizacja, nr 474, kończy się po 176,59 min i ma STO 552,37 min. STO sumuje opóźnienia wszystkich zleceń, więc może przekroczyć czas trwania całego planu. Częstość dotyczy syntetycznego profilu AOA i tej konkretnej próby.

## Przestój w wybranej minucie

[Przypadek 09](09_przestoj_M2/README.md) pokazuje, jak dzień zapasu na M2 pochłania przestój i jak zmieniają się terminy kolejnych zleceń. Przykład działa w trybie inżynierskim z kolejką komponentów, dwiema maszynami i wykresem Gantta.

Na liście **Co jeśli → Eksperymenty** są też gotowe porównania [tego samego przestoju na M1 i M2](../../data/esm/what_if/05_outage_transfer/README.md) oraz [awarii M2 połączonej z późną dostawą](../../data/esm/what_if/06_outage_delivery/README.md). Dane tych przykładów są w katalogu `data/esm/what_if`.

[Warianty 7–15 na istniejących danych](../../docs/engineering-variants.md) obejmują m.in. awarię w trakcie przezbrojenia, powrót Z3 do planu z przestojem M1 lub M2 oraz progi zużycia arkuszy dla MOpt i MZO.

[Przypadek 10 – Monte Carlo na istniejących danych](10_ryzyko_m1_m2/README.md) porównuje skutki awarii M1 i M2 przy tej samej szansie wystąpienia awarii. Zawiera też MOpt, MT i Robust MC przed uzupełnieniem części X i po nim.

## Monte Carlo dla dwóch kolejek

Badanie łączy kolejkę komponentów z przepływem zleceń przez M1 i M2. Przypadek 06 przesuwa dostawę zestawu Z1 z 16. na 17. minutę. Przypadek 07 usuwa część `SPEC`, przez co Z3 pozostaje zablokowane. Dla każdego przypadku porównano plany MOpt, MZO i Robust MC w pięciu profilach po 10 000 prób. Profil stresowy ma MTBF 30 min, średni czas naprawy 6 min i lognormalny rozkład napraw z `sigma = 0,35`. Domyślny profil AOA ma MTBF 80 h i średni czas naprawy 2 h. Parametry są syntetyczne.

| Przypadek i plan | Profil | Próby z awarią | P95 końca [min] | Średnie STO [min] | P(STO ponad limit) |
|---|---|---:|---:|---:|---:|
| 06 MOpt, 2 arkusze | Bez awarii | 0,00% | 26,00 | 13,00 | 0,00% |
| 06 MOpt, 2 arkusze | Domyślny AOA | 0,70% | 26,00 | 14,83 | 0,70% |
| 06 MOpt, 2 arkusze | Stres M1 | 45,07% | 38,66 | 17,83 | 45,07% |
| 06 MOpt, 2 arkusze | Stres M2 | 39,63% | 36,52 | 15,90 | 34,24% |
| 06 MOpt, 2 arkusze | Stres obu maszyn | 66,53% | 43,02 | 20,79 | 63,65% |
| 06 MZO, 2 arkusze | Stres obu maszyn | 66,99% | 43,13 | 28,47 | 100,00% |
| 06 Robust MC, 3 arkusze | Stres obu maszyn | 65,98% | 42,23 | 22,37 | — |
| 07 MOpt, 2 arkusze | Stres obu maszyn | 44,96% | 25,04 | 3,01 | 38,20% |
| 07 Robust MC, 2 arkusze | Stres obu maszyn | 45,41% | 25,76 | 5,10 | — |

W przypadku 06 MOpt ma nominalny koniec w 26. minucie i wykorzystuje cały limit STO 13 min. Przy domyślnym profilu P99 końca wynosi 26 min, a P99,9 około 189 min. W stresie M2 około 13,6% przebiegów z awarią utrzymało nominalny czas zakończenia całego planu. Budowa planu ma znaczenie. Przy stresie obu maszyn MOpt kończy nieco później według P95 niż Robust MC, zużywa o jeden arkusz mniej i ma niższe średnie STO.

MOpt i MZO policzono w trybie odpadu. Robust MC wybrano w trybie STO z domyślnym profilem AOA, a później oceniono jego stałą kolejność we wszystkich profilach. Limity STO pochodzą z planu deterministycznego. Symulacja wstrzymuje i wznawia operacje w ustalonej kolejności, bez ponownego przydzielania części, ponownej optymalizacji i dodatkowego odpadu. W przypadku 07 wyniki obejmują trzy z czterech zleceń.

Skrypt sprawdza odtworzenie nominalnych czasów i kar w realizacjach bez awarii, gotowość komponentów na starcie operacji, zgodność częstotliwości awarii z modelem Poissona i wykluczenie zablokowanych zleceń. W CSV są również P99, P99,9, maksymalny koniec, średni przestój oraz odsetek awarii, które nie przesunęły zakończenia planu.

```powershell
.\.venv\Scripts\python.exe -m examples.testowane.monte_carlo_kolejki
```

[Wyniki Monte Carlo dla dwóch kolejek](monte_carlo_kolejki.csv)

## Pliki z wynikami i ponowne przeliczenie

- [wyniki.csv](wyniki.csv) zawiera kolejności i miary wszystkich 42 planów deterministycznych. Harmonogramy i minima MOpt sprawdzono niezależnym kalkulatorem z pełnym przeglądem kolejności dla wariantów.
- [symulacje.csv](04_rzadka_awaria/symulacje.csv) zawiera wszystkie 1000 prób walidacyjnych. Filtr `awarie > 0` pokazuje siedem nietypowych realizacji.

Z głównego katalogu projektu uruchom:

```powershell
.\.venv\Scripts\python.exe -m examples.testowane.przelicz
```
