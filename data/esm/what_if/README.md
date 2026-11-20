# Małe przykłady analizy co jeśli

Te cztery zestawy są przykładami autorskimi do obsługi modułu, nie danymi z publikacji. Każdy ma osobne zamówienia, BOM i magazyn. Pierwsza kolejka rezerwuje komponenty, druga ustala produkcję.

| Przykład w programie | Zlecenia | Maszyny | Co sprawdzić |
|---|---:|---:|---|
| Co jeśli 1 — wydajność, przezbrojenia i straty | 4 | 1 | Wolniejszą obróbkę, regulację narzędzia, większy odpad, zmianę terminu i kary. |
| Co jeśli 2 — dostawy i uzupełnienie braków | 5 | 2 | Opóźnienie transportu, zmniejszenie partii, utratę dostawy i przywrócenie Z3 po dostarczeniu X. |
| Co jeśli 3 — którą maszynę usprawnić? | 4 | 2 | Przyspieszenie M1 bez poprawy końca planu i skuteczne usprawnienie M2. |
| Co jeśli 4 — kiedy zmienia się lider? | 4 | 1 | Zmianę rankingu MT/MO wskutek innej stawki kary Z1. |

Zakładka **Eksperymenty** zawiera cztery opracowane lekcje. Dwie korzystają z nowych zestawów powyżej, a dwie z dotychczasowych danych `two_stage/04_shared` i `two_stage/05_tradeoff`: wpływ terminu na odbiorcę zapasu oraz wspólny wpływ terminu i kary. Przykład otwiera osobne okno, więc nie zmienia bieżącej kopii danych.

Wybierz zestaw w **Praca inżynierska**, a następnie **Co jeśli i dlaczego**. W oknie można wybrać algorytm, kryterium i gotową przyczynę. **Wszystkie przyczyny** sprawdza je oddzielnie, **Rozłóż przyczyny** kolejno dołącza zdarzenia aktualnego wariantu, a **Wrażliwość na wartości** bada wskazany parametr.

W pierwszych dwóch zestawach materiał arkusza jest zgodny, lecz kształty A/B są różne. Dzięki temu przezbrojenia i ich odpad mogą faktycznie wpływać na wynik. Kilogramy i powierzchnia arkuszy stanowią dwa osobne bilanse; nie służą do przeliczania jednych jednostek na drugie.

Opis obliczeń i ograniczeń: [Analiza co jeśli](../../../docs/engineering-what-if.md).
