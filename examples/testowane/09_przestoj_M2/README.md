# Awaria M2 i zapas przed Z3

Przykład przyjmuje 1440 min za dzień i terminy Z1–Z4 odpowiednio 5, 7, 8 i 11 dni. Dla Z4 przyjęto po jednym dniu pracy na każdej maszynie. Kolejka komponentów rezerwuje cztery komplety dostępne od początku.

W **Praca inżynierska** wczytaj `zlecenia.csv` z sąsiednimi plikami `bom.csv` i `inventory.csv`. Ustaw **2 maszyny** i czasy etapów z pliku. Otwórz **Co jeśli i dlaczego**, wybierz **MT**, kryterium **Suma opóźnień** oraz zdarzenie **Awaria lub przestój maszyny**. Ustaw **M2** i oblicz każdy wariant oddzielnie. Wykres zaznaczy przestój kreskowaniem oraz pokaże oba odcinki przerwanej operacji.

| Początek [min] | Przestój [min] | Koniec Z2 [dni] | Start Z3 na M2 [dni] | Koniec Z4 [dni] | Suma opóźnień [dni] |
|---:|---:|---:|---:|---:|---:|
| Plan bazowy | — | 11 | 12 | 14 | 12 |
| 11520 | 1440 | 12 | 12 | 14 | 13 |
| 11520 | 2880 | 13 | 13 | 15 | 16 |
| 15840 | 1440 | 11 | 12 | 14 | 12 |
| 16560 | 1440 | 11 | 12,5 | 14,5 | 13 |

Przestój podczas Z2 może zwiększyć jego opóźnienie i nadal zmieścić się w przerwie przed Z3. Przestój dokładnie od dnia 11 do 12 przypada w całości na wolny czas M2. Czasy zakończenia są liczone na końcu ostatniego etapu każdego zlecenia.

W zakładce **Operacje** wybierz **Awaria, bazowa kolejność**. Dla awarii rozpoczynającej się w dniu 8 i trwającej jeden dzień wiersz Z2/M2 pokaże 1440 min przerwy w operacji. Wiersz Z3/M2 pokaże zmianę wolnego czasu z 1440 do 0 min oraz zmianę startu równą 0. Przy awarii od dnia 11 do 12 wiersz Z3/M2 pokaże 1440 min w kolumnie **Awaria przed**, także przy zmianie startu równej 0.
