# Materiały źródłowe trybu inżynierskiego

W tym folderze zebrano pięć dokumentów używanych podczas rozwoju trybu inżynierskiego AOA.
Kopie zachowują oryginalną treść. Dane CSV pozostają w dotychczasowych folderach,
aby aplikacja, testy i zapisane ścieżki nadal działały.

| Dokument | Co z niego wykorzystujemy | Dane do wyboru w programie |
|---|---|---|
| [ESM (2).pdf](<ESM (2).pdf>) | Przykład czterech zleceń, STO i obliczenia drzewa jednomaszynowego | [esm_jobs.csv](../../esm_jobs.csv); odtworzenie notatki wymaga **1 maszyny**, minimum STO 80 min |
| [mper-2017-0026.pdf](mper-2017-0026.pdf) | A. Jardzioch, R. Dylewski, „Determining the minimum sum of production order delays in a two-machine system”, MPER 8(3), 2017, 31–39, DOI 10.1515/mper-2017-0026 | [4 przykłady MPER 2017](../README.md), **2 maszyny**, oryginalne czasy etapów; minima STO: 9, 6, 1, 0 min |
| [Art3 -v12pp.docx](<Art3 -v12pp.docx>) | Koszty opóźnień, stawki i dopuszczalne opóźnienia na jednej maszynie | [7 wariantów ART3](../costs/README.md), **1 maszyna**, cel kosztowy; minima: 80, 60, 50, 30, 110, 160, 300 j.p. |
| [Art-Dylewski_J_D.docx](Art-Dylewski_J_D.docx) | Koszty opóźnień na dwóch maszynach | [9 wariantów DYLEWSKI](../costs/README.md), **2 maszyny**, oryginalne czasy etapów i cel kosztowy; minima: 9, 9, 16, 11, 16, 154, 183, 219, 248 j.p. |
| [Dylewski_Jardzioch-MPER-2014.pdf](Dylewski_Jardzioch-MPER-2014.pdf) | MOpt-ε, wykorzystanie arkuszy i ograniczenie STOmin + ε | [Przykład MPER 2014](../mper_2014_sheet_waste.csv), **1 maszyna**, cel Odpad; ε=0: STO 80, 3 arkusze, odpad 120%; ε=10: STO 90, 2 arkusze, odpad 20% |

## Różnice, które trzeba uwzględnić

- ART3, przykład 2/W2: tabela 4 wskazuje 330 jako minimum. Dla tych samych danych
  kolejność Z1 → Z3 → Z5 → Z4 → Z2 daje 300. Manifest danych zachowuje obie wartości.
  Spośród 120 permutacji tylko ta kolejność osiąga 300 j.p. Pełny przebieg AOA
  wyznacza 13 bloków, z rozwiązaniem bazowym 350 j.p. w B5 i optimum w B8.
  Artykuł publikuje dla tego wariantu tabelę wyników. Rysunki 2–6 dotyczą
  wcześniejszego przykładu z czterema zleceniami.
- Przy stałych czasach obróbki, gotowości od startu i potwierdzonym optimum
  widok odtwarza rozgałęzianie od końca według ART3, MPER 2017 oraz
  dwumaszynowego wariantu kosztowego. Jednomaszynowy MOpt-ε stosuje etapy
  MPER 2014. Rysunek używa prostokątnych bloków Bᵢ i przekreślonych etykiet
  dla odciętych gałęzi. Pozostałe konfiguracje pokazują ślad solvera AOA.
- MPER 2017, przykład 4 ma różne terminy Z4 w tabeli 7 (50 min, 11 bloków)
  i na rysunku 11 (40 min, 9 bloków). Każdy wariant ma osobny CSV.
- Dwumaszynowy przykład kosztowy P3 odtwarza 19, 23, 32 i 44 bloki dla W1–W4.
  Dla W4 AOA wyświetla osiem ukończonych liści, w tym grupy równoważnych
  prefiksów. Tabela 6 podaje siedem liści. Dolne ograniczenie i rzeczywiste
  koszty pozostają widoczne w blokach.
- ESM jest przykładem jednomaszynowym. Trzy maszyny dla tego samego pliku
  to rozszerzenie modelu, które można wybrać w ustawieniach.
- Notatka ESM zawiera także przykład (a) z 3 zleceniami (minimum STO 10 min).
  Nie ma go jako oddzielnej pozycji na liście przykładów. Jej reguła MZa
  sortuje według `termin − czas`; MZO w programie jest regułą LPT, według
  malejącego czasu. To różne definicje metod.
- Obsługa 3–8 maszyn, gotowości komponentów, dodatkowych przezbrojeń
  i awarii jest rozszerzeniem AOA. Te pięć dokumentów nie potwierdzają wszystkich
  założeń rozszerzonego modelu.

Sposób działania zaktualizowanego istniejącego celu Odpad opisuje [instrukcja](../../../../docs/engineering-waste.md).

Zastosowanie tych materiałów wraz z BOM pokazuje [pięć przykładów dwóch kolejek](../../two_stage/README.md).
Ich magazyny są danymi dydaktycznymi, a nie tabelami z publikacji. Opracowanie
porównawcze w Wordzie i PDF jest zapisywane w `output/two-stage/`.

## Integralność i audyt

Test `test_collected_sources_preserve_the_original_documents` utrwala SHA-256
każdego dokumentu. Dotychczasowy PDF MPER w folderze nadrzędnym pozostaje
dla zgodności ścieżek; jest identyczny z kopią w tym folderze.

Raport kontroli z 7 listopada 2026 jest zapisywany lokalnie w
`output/source-audit/raport.md`. Raporty w `output/` nie są śledzone przez Git.
