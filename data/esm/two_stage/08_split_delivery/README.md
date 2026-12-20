# 08_split_delivery

Z1 potrzebuje dwóch KIT i jednego X. Drugi KIT dociera w 8. minucie, X w 16.

Wczytaj [08_split_delivery.csv](08_split_delivery.csv). Liczba zleceń wynosi 4, a liczba maszyn wynosi 3. Pozostaw pliki `bom.csv` i `inventory.csv` w tym samym katalogu.

Dane magazynowe są demonstracyjne. Program rezerwuje komponenty według terminu i identyfikatora zlecenia. Partie pobiera według chwili dostępności i numeru. Obliczenia nie zmieniają plików.

W Robust Monte Carlo obowiązują następujące założenia dotyczące dostaw.

- PART2 może przyjechać 12 min później z prawdopodobieństwem 25%.
- EXTRA może przyjechać 6 min później z prawdopodobieństwem 50%.

Pozostałe metody korzystają z planowanych chwil dostaw.

[Instrukcja i oczekiwane wyniki](../README.md)
