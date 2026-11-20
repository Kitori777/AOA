# Dwie kolejki w Pracy inżynierskiej

W istniejącym widoku **Praca inżynierska** wybierz przykład **Dwie kolejki 1–5**.
Nowe zestawy mają 3–5 zleceń i 1–2 maszyny. Zawierają zamówienia,
`bom.csv` i `inventory.csv` w jednym katalogu. [Lista i pochodzenie danych](../data/esm/two_stage/README.md).

## Najpierw komponenty

Wspólny allocator sprawdza zapotrzebowanie `ilosc_szt × quantity_per_unit`.
Przydziela zapas zleceniom według terminu i identyfikatora, a partie według
czasu dostępności i numeru partii. Wszystkie metody otrzymują te same rezerwacje.

- `READY`: pełen komplet dostępny teraz.
- `WAITING_COMPONENTS`: pełne pokrycie ze znaną przyszłą dostawą; czas gotowości
  jest najpóźniejszym czasem dostępności potrzebnej partii.
- `UNSCHEDULABLE`: brak pełnego pokrycia. Zlecenie nie pobiera częściowego zapasu
  i nie przechodzi do produkcji.

Pierwsza tabela pokazuje produkt, ilość, stan, gotowość, braki i rezerwacje.
Rezerwacje są symulacją w pamięci; obliczenia nie aktualizują pliku magazynu.
Nie ma transakcyjnej rezerwacji między użytkownikami ani optymalizacji zakupów.

## Następnie produkcja

W drugiej kolejce dobieramy kolejność dopuszczonych zleceń. Start pierwszej
operacji musi być nie wcześniejszy od gotowości komponentów. Dla dwóch maszyn
obowiązuje przepływ M1 → M2 i wspólna kolejność. Tabela produkcji pokazuje
maszynę, start, koniec, opóźnienie i karę operacji wybranego wyniku.

Cel STO minimalizuje sumę dodatnich opóźnień; koszt sumę kar po ostatniej
operacji; [Odpad](engineering-waste.md) minimalizuje niewykorzystaną powierzchnię
arkuszy przy potwierdzonym limicie STOmin + ε. Gdy podano powierzchnie,
STO i koszt również pokazują statystykę arkuszy do porównania między celami.

Component Ready + EDD jest rozwijane przez istniejącą poprawę kolejności
według celu. Nie jest to sam statyczny sort terminów. MOpt stanowi odniesienie
do minimum. Dwie kolejki są etapami decyzji, nie dwiema fizycznymi maszynami.

Jeśli część zleceń zablokowano, cały wynik ma `PARTIAL_PLAN`.
Potwierdzone optimum i STOmin dotyczą tylko dopuszczonej części. Eksport
operacji zawiera także niezaplanowane zlecenia; eksport komponentów pierwszą
kolejkę. Dla całkowitej blokady nie podajemy optimum pustego portfela.

## Pliki i odświeżanie

`available_at_min` to minuty. Dopuszczamy zamiast niego `available_at_h`,
przeliczane na minuty; obie kolumny jednocześnie są błędem. Wiersz zamówienia
podaje czas i powierzchnię całego zlecenia, ilość jest mnożnikiem wyłącznie BOM.
KIT/SHARED to komponenty montażowe; nie są zapasem surowych arkuszy.

Para BOM–magazyn musi być kompletna. Parser odrzuca m.in. nieznane produkty,
pusty BOM, zduplikowane partie, ujemne stany i nieskończone liczby. Pusty
magazyn z nagłówkami oznacza brak zapasu. Stare CSV bez obu plików działają
jak wcześniej, ale gotowość jest opisana jako zadeklarowana, nie sprawdzona.

Zmiana któregokolwiek pliku unieważnia wyniki i eksport. Wczytaj i oblicz
ponownie. Eksport nie pozwala nadpisać zamówień, BOM ani magazynu.

## Opracowanie i odtwarzanie

`scripts/report_engineering_components.py` zapisuje 90 porównań, niezależne
minima z pełnych permutacji, wykresy i sumy SHA-256 w `output/two-stage/`.
`scripts/check_engineering_components.py` sprawdza rzeczywiste przyciski,
oba widoki kolejek, trzy cele, Theory, eksport i zmianę magazynu podczas pracy.

`scripts/build_two_stage_study.py`, uruchamiany z bibliotekami dokumentów
środowiska Codex, tworzy `output/two-stage/Opracowanie_dwie_kolejki_AOA.docx`
na podstawie zapisu liczbowego. PDF powstaje z tego samego dokumentu po kontroli
składu. Materiał porównuje pięć źródeł, pokazuje ręczne obliczenia, Gantty,
fragment drzewa, ograniczenia i bibliografię. Raporty są plikami lokalnymi.
