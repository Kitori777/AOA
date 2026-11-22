# Dziewięć lekcji na istniejących danych AOA

Wybierz **Praca inżynierska → Co jeśli i dlaczego → Eksperymenty** i uruchom lekcję o podanym numerze. Każda wczytuje oryginalny zestaw zamówień, BOM i magazynu. Zdarzenia zmieniają kopię danych na czas obliczeń. Skrót **STO** oznacza sumę dodatnich opóźnień zleceń.

## 7. Awaria w trakcie przezbrojenia

**Dane:** [Proces i przezbrojenia](../data/esm/what_if/01_process/whatif_process.csv). **Ustawienia:** MT, M1, STO.

| Wariant | Odcinki przezbrojenia Z2 [min] | Koniec planu [min] | STO [min] |
|---|---|---:|---:|
| Bazowy | 8–9,8 | 33,05 | 0 |
| Awaria od 9 do 12 min | 8–9 i 12–12,8 | 36,05 | 2,75 |
| Awaria od 40 do 43 min | 8–9,8 | 33,05 | 0 |

W **Operacjach** widać, że po naprawie pozostaje 0,8 min przezbrojenia. Po ostatnim zleceniu nie ma już operacji, którą przestój mógłby przesunąć.

## 8. Wcześniejsza dostawa wpada w okno awarii

**Dane:** [Dostawa do Z2](../data/esm/two_stage/02_delivery/02_delivery.csv). **Ustawienia:** MT, M1, STO. Dostawa przyjeżdża bazowo w 30. minucie. Kolejność MT to `Z1 → Z2 → Z3`.

| Wariant | Gotowość Z2 [min] | Start Z2 [min] | Koniec planu [min] | STO [min] |
|---|---:|---:|---:|---:|
| Bazowy | 30 | 30 | 37 | 36 |
| Dostawa wcześniej o 10 min | 20 | 20 | 27 | 16 |
| Awaria M1 od 20 do 25 min | 30 | 30 | 37 | 36 |
| Wcześniejsza dostawa i awaria | 20 | 25 | 32 | 26 |

W bazowym planie awaria mieści się w oczekiwaniu na dostawę. Gdy dostawa przyjeżdża wcześniej, zatrzymanie zabiera 5 z 10 możliwych minut skrócenia produkcji. Efekt wspólny dla STO wynosi **+10 min**.

## 9. Z3 wraca do planu przed awarią

**Dane:** [Brak X i uzupełnienie](../data/esm/what_if/02_recovery/whatif_recovery.csv). **Ustawienia:** MT, M1 i M2, STO. Dodanie jednostki do partii `MISSING_X` udostępnia komplet Z3 w 15. minucie.

| Wariant | Zlecenia w planie | Koniec planu [min] | STO [min] |
|---|---:|---:|---:|
| Brak X | 4/5 | 28,8 | 0 |
| Uzupełnienie X | 5/5 | 32,6 | 7,1 |
| Uzupełnienie X i awaria M1 od 16 do 20 min | 5/5 | 36,6 | 19,1 |
| Uzupełnienie X i awaria M2 od 16 do 20 min | 5/5 | 32,6 | 7,1 |

Wpływ maszyn porównuj między trzema pełnymi planami. W bazie z zerowym STO brakuje Z3, którego komplet jest nieosiągalny.

## 10. Kiedy MOpt i MZO mieszczą się w limicie?

**Dane:** [Kompromis między terminem i odpadem](../data/esm/two_stage/05_tradeoff/05_tradeoff.csv). **Ustawienia:** M1, odpad arkuszy, MT, MO, MZO oraz MOpt jako odniesienie. Minimum STO wynosi 80 min, a limit to `80 + ε`.

| ε [min] | Limit STO [min] | Arkusze MOpt | Dopuszczalne heurystyki z najmniejszym odpadem |
|---:|---:|---:|---|
| 0 | 80 | 3 | Brak |
| 9 | 89 | 3 | Brak |
| 10 | 90 | 2 | MO |
| 20 | 100 | 2 | MO |
| 179 | 259 | 2 | MO |
| 180 | 260 | 2 | MO i MZO |

MZO zawsze układa `Z3 → Z4 → Z2 → Z1`, zużywa 2 arkusze i ma STO 260 min. Dopiero ε=180 czyni go dopuszczalnym. W ostatnim punkcie remis MO i MZO dotyczy odpadu. MO ma STO 90 min.

## 11. Tolerancja kary podczas awarii

**Dane:** [Zmiana lidera](../data/esm/what_if/04_leaders/whatif_leaders.csv). **Ustawienia:** MT, M1, koszt opóźnień. Z1 dostaje 8 minut tolerancji, a przestój wypada od 3. do 7. minuty.

| Wariant | Koniec planu [min] | STO [min] | Koszt [j.p.] |
|---|---:|---:|---:|
| Bazowy | 23 | 14 | 14 |
| Sama tolerancja | 23 | 14 | 10 |
| Sama awaria | 27 | 30 | 30 |
| Tolerancja i awaria | 27 | 30 | 22 |

Tolerancja przesuwa początek naliczania kary dla Z1. Pozostałe terminy i czasy wykonania można sprawdzić w zakładce **Zlecenia i komponenty**.

## 12. Ułamek procenta i dodatkowy arkusz

**Dane:** [Proces i przezbrojenia](../data/esm/what_if/01_process/whatif_process.csv). **Ustawienia:** MOpt, M1, odpad arkuszy i bazowe ε=0. Strata jest podawana jako procent powierzchni jednego arkusza.

| Strata Z2 | ε [min] | Arkusze w starej kolejności | Arkusze w nowym planie | STO nowego planu [min] |
|---:|---:|---:|---:|---:|
| 20% | 0 | 2 | 2 | 0 |
| 20,01% | 0 | 3 | 3 | 0 |
| 20,01% | 4,8 | 3 | 2 | 4,8 |

Z1 zajmuje 45%, a Z2 35% arkusza. Przy 20% straty para zajmuje dokładnie 100%. W ostatnim wariancie MOpt zmienia kolejność na `Z1 → Z3 → Z2 → Z4`, żeby Z1 i Z3 zajęły pierwszy arkusz.

## 13. Krótszy plan po utracie materiału

**Dane:** [Wspólny zapas](../data/esm/two_stage/04_shared/04_shared.csv). **Ustawienia:** MT, M1 i M2, STO. Partia `NOW` zawiera dwie sztuki, `DELIVERY` trzy sztuki.

| Wariant | Zlecenia w planie | Koniec planu [min] | STO [min] |
|---|---|---:|---:|
| Bazowy | Z1, Z2, Z3 | 31 | 34 |
| Brak `DELIVERY` | Z1 | 5 | 0 |
| Brak obu partii | Żadne | 0 | 0 |
| Dodatkowa sztuka w `DELIVERY` | Z1, Z2, Z3, Z4 | 33 | 49 |

Tabela zestawia terminowość z pokryciem zamówień. Zero w pustym planie oznacza brak naliczonych opóźnień dla dopuszczonych operacji.

## 14. Równoczesny przestój dwóch maszyn

**Dane:** [Wąskie gardło](../data/esm/what_if/03_bottleneck/whatif_bottleneck.csv). **Ustawienia:** MT, M1 i M2, STO. Każda awaria zaczyna się w 1. i kończy w 7. minucie.

| Wariant | Koniec planu [min] | STO [min] |
|---|---:|---:|
| Bazowy | 42 | 8 |
| Tylko M1 | 48 | 32 |
| Tylko M2 | 47 | 28 |
| M1 i M2 jednocześnie | 48 | 32 |

Przy dwóch awariach M2 jest gotowa w 7. minucie, a Z1 opuszcza M1 w 8. minucie. Wspólny wzrost STO to 24 min. Suma wzrostów w oddzielnych próbach wynosi 44 min, więc efekt wspólny to **−20 min**.

## 15. Ten sam koniec, więcej opóźnień

**Dane:** [Brak X i uzupełnienie](../data/esm/what_if/02_recovery/whatif_recovery.csv). **Ustawienia:** MT, M1 i M2, STO. W każdej próbie dodajemy jedną sztukę X, więc porównujemy trzy pełne plany z tymi samymi pięcioma zleceniami.

| Wariant pełnego planu | Koniec Z2 [min] | Koniec planu [min] | STO [min] |
|---|---:|---:|---:|
| Bez awarii | 13,8 | 32,6 | 7,1 |
| Awaria M1 od 4 do 8 min | 17,8 | 32,6 | 8,9 |
| Awaria M2 od 4 do 8 min | 16,9 | 32,6 | 8,0 |

Termin Z2 to 16 min. Wolny czas przed Z3 pochłania opóźnienie w przepływie do kolejnych zleceń, ale Z2 staje się spóźnione. Między wariantami końca planu nie ma różnicy, a terminowość pojedynczych zleceń się zmienia.
