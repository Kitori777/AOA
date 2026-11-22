# Małe przykłady analizy co jeśli

To sześć autorskich zestawów do nauki obsługi modułu. Każdy folder zawiera zamówienia, BOM, magazyn i instrukcję. Pierwsza kolejka rezerwuje komponenty, druga ustala produkcję.

| Przykład w programie | Zlecenia | Maszyny | Co sprawdzić |
|---|---:|---:|---|
| Co jeśli 1 — wydajność, przezbrojenia i straty | 4 | 1 | Wolniejszą obróbkę, regulację narzędzia, większy odpad, zmianę terminu i kary. |
| Co jeśli 2 — dostawy i uzupełnienie braków | 5 | 2 | Opóźnienie transportu, zmniejszenie partii, utratę dostawy i przywrócenie Z3 po dostarczeniu X. |
| Co jeśli 3 — którą maszynę usprawnić? | 4 | 2 | Przyspieszenie M1 bez poprawy końca planu i skuteczne usprawnienie M2. |
| Co jeśli 4 — kiedy zmienia się lider? | 4 | 1 | Zmianę rankingu MT/MO wskutek innej stawki kary Z1. |
| [Co jeśli 5 – zatrzymanie M1 lub M2](05_outage_transfer/README.md) | 4 | 2 | Ten sam przedział awarii na obu etapach oraz połączenie dwóch nakładających się przestojów. |
| [Co jeśli 6 – dostawa i awaria M2](06_outage_delivery/README.md) | 4 | 2 | Późniejsza dostawa zmienia moment wejścia Z2 na M2 i wpływ awarii na STO. |

Zakładka **Eksperymenty** zawiera 15 lekcji. [Warianty 7–15 na istniejących danych](../../../docs/engineering-variants.md) zawierają parametry, czasy i sposób odczytania wyników. Otwarcie eksperymentu tworzy osobne okno z jego danymi i uruchamia gotowe warianty.

Wybierz zestaw w **Praca inżynierska**, a następnie **Co jeśli i dlaczego**. W oknie można wybrać algorytm, kryterium i gotową przyczynę. **Wszystkie przyczyny** sprawdza je oddzielnie, **Rozłóż przyczyny** kolejno dołącza zdarzenia aktualnego wariantu, a **Wrażliwość na wartości** bada wskazany parametr.

W pierwszych dwóch zestawach materiał arkusza jest zgodny, lecz kształty A/B są różne. Dzięki temu przezbrojenia i ich odpad mogą faktycznie wpływać na wynik. Kilogramy i powierzchnia arkuszy stanowią dwa osobne bilanse; nie służą do przeliczania jednych jednostek na drugie.

Opis obliczeń i ograniczeń: [Analiza co jeśli](../../../docs/engineering-what-if.md).
