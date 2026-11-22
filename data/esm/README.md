# Dane trybu pracy inżynierskiej

**Wszystkie wykorzystane prace:** [pięć dokumentów w jednym folderze](article/sources/README.md).

**Drzewo z wynikiem 300 zamiast 330:** wybierz
[ART3_Przyklad_2_W2_koszt_300_zamiast_330.csv](article/costs/ART3_1_maszyna/Przyklad_2/ART3_Przyklad_2_W2_koszt_300_zamiast_330.csv).
W programie jest to **ART3 | 300 zamiast 330 | przykład 2, W2 | tabela 4**.
Wybór ustawia jedną maszynę, koszt opóźnień i zaznacza MOpt.
Kliknij **Oblicz i porównaj**, a potem **Utwórz drzewo MOpt**.

* `esm_jobs.csv` — główny plik, jeden czas na zlecenie. Zawartość zachowana.
* `article/mper_2014_sheet_waste.csv` — powierzchnie arkuszy i dane MPER 2014. Wybór ustawia cel Odpad, 1 maszynę i ε=10 min.
* `article/` — źródłowy PDF MPER 2017-0026 i cztery jego przykłady CSV.
* `article/costs/` — [16 wariantów kosztowych](article/costs/README.md) z dwóch dokumentów Word, z opisem rozbieżności w jednym wyniku źródłowym.
  Pliki są fizycznie rozdzielone na `ART3_1_maszyna` i `DYLEWSKI_2_maszyny`,
  a wewnątrz na `Przyklad_1`, `Przyklad_2` i ewentualnie `Przyklad_3`.
* `two_stage/` — [pięć małych demonstracji dwóch kolejek](two_stage/README.md):
  3–5 zleceń, 1–2 maszyny oraz osobne BOM i magazyn.

* `what_if/` - [sześć zestawów analizy co jeśli](what_if/README.md). Obejmują m.in. przezbrojenia, uzupełnienie braków, przestoje na M1 i M2 oraz wspólny wpływ dostawy i awarii.
* [`examples/testowane/`](../../examples/testowane/README.md) - dodatkowe przypadki graniczne, m.in. MOpt i MZO przy limicie STO, blokada zlecenia oraz rzadka awaria w Monte Carlo. W programie użyj **Wybierz CSV** i wskaż plik danego przypadku.

Lista programu zawiera 33 zestawy: główny plik, 21 przykładów ze źródeł,
pięć demonstracji dwóch kolejek i sześć zestawów co jeśli. Pomocnicze `bom.csv` oraz `inventory.csv`
nie są osobnymi scenariuszami. Starsze zestawy techniczne pozostają
w `tests/fixtures/esm` i nie pojawiają się na liście programu.

Program automatycznie wyszukuje CSV w podfolderach. Zmiana liczby maszyn
przelicza harmonogram w pamięci i nie zapisuje zmian w danych.
Przykłady artykułu domyślnie używają oryginalnych czasów M1 i M2.

Przycisk **Utwórz wykresy Gantta (2 × 2)** pokazuje wszystkie wybrane metody,
po cztery na zakładkę. Cztery podstawowe metody mieszczą się na jednej;
wszystkie siedem metod na dwóch. Wykresy mają wspólną skalę i kolory zleceń.

Sposób liczenia czasu nadal można zmienić ręcznie. Odtwarzanie publikacji
wymaga liczby maszyn oraz czasów zgodnych z wybranym artykułem.
