# Dwie kolejki w trybie Praca inżynierska

Pięć demonstracji: 3–5 zleceń i 1–2 maszyny. Wybierz pozycję „Dwie kolejki”
na liście przykładów. Każdy katalog zawiera CSV zleceń, bom.csv i inventory.csv.
Pierwszy etap wspólnie rezerwuje komponenty dla wszystkich metod. Drugi układa
tylko dopuszczone zlecenia, według terminu, kosztu lub odpadu przy limicie STOmin + ε.

| Plik zamówień | Zlecenia | Maszyny | Co sprawdzasz |
|---|---:|---:|---|
| [01_complete.csv](01_complete/01_complete.csv) | 4 | 1 | Odtworzenie MPER 2014 przy pełnej dostępności komponentów |
| [02_delivery.csv](02_delivery/02_delivery.csv) | 3 | 1 | Z2 czeka do 30 min; Z1 i Z3 mogą być wcześniej wykonywane |
| [03_missing.csv](03_missing/03_missing.csv) | 5 | 2 | Z3 nie ma X, nie jest produkowane i nie zabiera częściowego zapasu |
| [04_shared.csv](04_shared/04_shared.csv) | 4 | 2 | Wspólny zapas i dostawa w 20 min; brak dla Z4 |
| [05_tradeoff.csv](05_tradeoff/05_tradeoff.csv) | 4 | 1 | Konflikt STO, kosztu i oszczędności arkuszy |

Zapas KIT/SHARED reprezentuje komponenty montażowe; surowe arkusze pozostają
założeniem modelu powierzchni z publikacji, a nie tym samym zapasem magazynowym.
BOM i magazyn są autorskimi demonstracjami. Nie przedstawiamy ich jako danych
pomiarowych ani oryginalnych tabel autorów. Czasy, terminy, stawki i powierzchnie
w przykładach 01/05 odwołują się do osobno zebranych źródeł.

Rezerwujemy w kolejności terminu i identyfikatora. Partie pobieramy według chwili
dostępności i numeru partii. Brak jakiegokolwiek składnika blokuje całe zlecenie
bez zużywania częściowego kompletu. Potwierdzona dostawa daje chwilę gotowości;
żadna metoda nie może rozpocząć obróbki przed nią. Rezerwacje są symulacją
w pamięci. Obliczenia nie zapisują zmian do plików źródłowych.

Czasy inventory.csv są w available_at_min. Obsługiwane jest także available_at_h,
jawnie przeliczane na minuty, ale nie obie kolumny naraz. Nieznany produkt w BOM,
nieprawidłowa liczba, powtórzona partia i brak jednego z dwóch plików zgłaszają błąd.
Zmiana zamówień/BOM/magazynu unieważnia obliczenia oraz eksport.

Jeśli część zamówień jest zablokowana, cały plan ma status niepełny. Potwierdzenie
minimum i próg ε odnoszą się tylko do wspólnego zbioru dopuszczonych zleceń.
Źródłowe przykłady bez BOM pozostają dostępne z opisem „gotowość zadeklarowana”.
