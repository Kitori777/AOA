# Architecture

## High-level structure

Projekt jest podzielony na trzy warstwy:

- `AOA.core`: logika domenowa i serwisy aplikacyjne.
- `AOA.gui`: warstwa prezentacji (CustomTkinter).
- `AOA.cli`: warstwa terminalowa, używająca tej samej logiki `core`.

To pozwala rozwijać GUI i CLI niezależnie, bez duplikowania reguł biznesowych.

## Package responsibilities

### `AOA.core`

- generowanie, ładowanie i walidacja danych tabelarycznych,
- przygotowanie cech, trening i inferencja modeli ML,
- heurystyki STO i raportowanie wyników,
- budowanie danych pod widoki `Visual` i `Results`,
- serwisy orkiestracji (`core/services`) używane przez GUI i CLI.
- wspólny katalog fizycznych maszyn i tras produktów,
- deterministyczna ocena harmonogramów oraz probabilistyczna warstwa Monte Carlo,
- raportowanie wykorzystania, strat i szacowanego OEE per maszyna.

### `AOA.gui`

- układ okien i stron aplikacji,
- obsługa akcji użytkownika,
- renderowanie podglądów i raportów,
- brak logiki domenowej poza lekką walidacją UX.

### `AOA.cli`

- parser poleceń i przepływy terminalowe,
- wywoływanie tych samych serwisów co GUI.

## Data flow

1. Dane wejściowe (`csv/txt/tsv`) są ładowane przez `core.data_io`.
2. Serwisy `core.services` przygotowują dane do treningu / solve / STO.
3. Wyniki trafiają do GUI/CLI jako komunikaty i DataFrame.
4. GUI/CLI odpowiada tylko za prezentację i zapis działań użytkownika.

## Planowanie maszyn i ryzyka

- `machine_catalog.py` definiuje parametry, możliwości i niezawodność maszyny.
- `product_routing.py` waliduje szeregową trasę produktu i dozwolone maszyny.
- `planning/` oraz `scheduling.py` korzystają z tych samych profili przy
  przydziale operacji.
- `monte_carlo.py` nakłada awarie na gotowy plan, zachowując kolejność operacji
  zlecenia i maszyny; rozpoczęta operacja jest wznawiana po naprawie.
- `machine_efficiency.py` buduje jedną tabelę wynikową dla GUI i eksportu.

Monte Carlo jest warstwą ryzyka, a nie zamiennikiem deterministycznej walidacji.
`ROBUST_MC` generuje kandydatów istniejącymi heurystykami i wybiera kolejkę na
podstawie wyniku średniego oraz P90.

## Tryb inżynierski w plikach

| Obszar | Pliki |
|---|---|
| Odczyt CSV i uruchamianie metod | `src/AOA/core/esm_project.py` |
| BOM, magazyn i gotowość kompletu | `src/AOA/core/engineering_components.py` |
| Operacje na kolejnych maszynach, MOpt i kryterium odpadu | `flowshop.py` i `sheet_epsilon.py` w `src/AOA/core/` |
| Przestoje deterministyczne, porównania i lekcje „Co jeśli” | `src/AOA/core/engineering_scenarios.py` |
| Awarie losowe i ocena Robust MC | `monte_carlo.py` i `engineering_methods.py` w `src/AOA/core/` |
| Główny ekran, okno scenariuszy i eksport | `pages/engineering_mode_page.py`, `engineering_scenarios.py` i `engineering_exports.py` w `src/AOA/gui/` |
| Dane demonstracyjne i dodatkowe próby | [Mapa danych ESM](../data/esm/README.md) |

## Current design rules

- logika mapowania kolumn i transformacji danych jest utrzymywana w `core.services`,
- GUI nie powinno implementować obliczeń ML/STO,
- nowe funkcje powinny najpierw dostać testy w `tests/core`,
- pliki wynikowe i modele są zapisywane przez serwisy `core/services/*`.

## Production-readiness checklist

- modularny podział (`core`/`gui`/`cli`) jest zachowany,
- testy jednostkowe obejmują krytyczne przepływy,
- błędy są logowane do `logs/`,
- wejście danych jest walidowane przed treningiem i solve,
- nowe mapowanie kolumn jest testowane i wspólne dla GUI.


## Warstwa mlstack (modulowa)
- core/mlstack/models: wspolny interfejs fit/predict/score/export.
- core/mlstack/pipelines: gotowe workflow (dane -> model -> metryki -> raport).
- core/mlstack/evaluation: benchmarki k-fold i regresja jakosci modeli.
- core/mlstack/visual: helpery raportowe pod UI i HTML.

