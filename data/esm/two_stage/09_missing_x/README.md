# 09_missing_x

Jak w 08, lecz bez X. Z1 nie pobiera KIT, więc Z2 może ruszyć od razu.

Wczytaj [09_missing_x.csv](09_missing_x.csv). Liczba zleceń wynosi 4, a liczba maszyn wynosi 3. Pozostaw pliki `bom.csv` i `inventory.csv` w tym samym katalogu.

Dane magazynowe są demonstracyjne. Program rezerwuje komponenty według terminu i identyfikatora zlecenia. Partie pobiera według chwili dostępności i numeru. Obliczenia nie zmieniają plików.

W Robust Monte Carlo obowiązują następujące założenia dotyczące dostaw.

- PART2 może przyjechać 12 min później z prawdopodobieństwem 25%.

Pozostałe metody korzystają z planowanych chwil dostaw.

[Instrukcja i oczekiwane wyniki](../README.md)
