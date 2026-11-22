# Ten sam przestój na M1 i M2

W AOA otwórz **Praca inżynierska → Co jeśli i dlaczego → Eksperymenty → 5. Ta sama awaria na M1 i M2**. Przykład używa metody MT, dwóch maszyn i kryterium sumy opóźnień (STO). Wszystkie cztery komplety są dostępne od początku. Warianty zachowują kolejność `Z1 → Z2 → Z3 → Z4`.

| Wariant | Start Z3 na M2 [min] | Koniec planu [min] | STO [min] |
|---|---:|---:|---:|
| Bazowy | 12 | 16 | 0 |
| M1 stoi od 8. do 11. minuty | 15 | 19 | 6 |
| M2 stoi od 8. do 11. minuty | 12 | 16 | 0 |
| M1 stoi od 8. do 11. i od 10. do 13. minuty | 17 | 21 | 10 |

W bazowym planie Z2 kończy na M2 w 8. minucie, a Z3 jest gotowe do wejścia na M2 w 12. minucie. Zatrzymanie M2 na trzy minuty zużywa trzy z czterech wolnych minut. To samo okno na M1 przerywa obróbkę Z3, więc jego zakończenie na M1 przesuwa się do 15. minuty. Ostatni wariant łączy nakładające się okna w niedostępność `8–13`.

W **Przeglądzie przyczyn** wybierz wariant, a w zakładce **Operacje** porównaj wiersze Z3/M1 i Z3/M2. Dane wejściowe to [zamówienia](whatif_outage_transfer.csv), [BOM](bom.csv) i [magazyn](inventory.csv).
