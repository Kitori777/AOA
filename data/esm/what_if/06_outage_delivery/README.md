# Późna dostawa i przestój M2

W AOA otwórz **Praca inżynierska → Co jeśli i dlaczego → Eksperymenty → 6. Późna dostawa i przestój M2**. Przykład używa metody MT oraz dwóch maszyn. Zlecenie Z2 potrzebuje komponentu `SPEC` z partii `DELIVERY`. Plan bazowy zakłada dostawę w 4. minucie.

| Wariant | Gotowość Z2 [min] | Start Z2 na M2 [min] | Koniec planu [min] | STO [min] |
|---|---:|---:|---:|---:|
| Bazowy | 4 | 6 | 14 | 0 |
| A. Tylko przestój M2 od 5. do 7. minuty | 4 | 7 | 15 | 1 |
| B. Tylko dostawa późniejsza o 2 min | 6 | 8 | 16 | 3 |
| A+B. Przestój i późna dostawa | 6 | 8 | 16 | 3 |

Po późniejszej dostawie Z2 dociera na M2 w 8. minucie, minutę po wznowieniu pracy. Suma oddzielnych przyrostów STO wynosi 4 min, wspólny przyrost wynosi 3 min, więc efekt wspólny to −1 min.

Porównaj gotowość Z2 w **Zleceniach i komponentach**, a jego wejście na M2 w **Operacjach**. Dane wejściowe to [zamówienia](whatif_outage_delivery.csv), [BOM](bom.csv) i [magazyn](inventory.csv).
