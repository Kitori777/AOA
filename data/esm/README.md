# Dane trybu pracy inżynierskiej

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

Lista programu zawiera 52 zestawy. Są to główny plik, 26 przykładów ze źródeł,
dziewiętnaście demonstracji dwóch kolejek i sześć zestawów co jeśli. Pomocnicze `bom.csv` oraz `inventory.csv`
nie są osobnymi scenariuszami. Starsze zestawy techniczne pozostają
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
