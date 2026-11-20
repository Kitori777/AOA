# Zaktualizowany tryb Odpad według MPER 2014

Istniejący cel Odpad porównuje teraz wykorzystanie arkuszy przy ograniczeniu STOmin + ε.
Wybierz przykład MPER 2014. Automatycznie ustawia 1 maszynę, cel Odpad oraz ε=10 min.

| ε | STO | Arkusze | Odpad względem powierzchni jednego arkusza |
|---|---:|---:|---:|
| 0 min | 80 min | 3 | 120% (1,2 arkusza) |
| 10 min | 90 min | 2 | 20% (0,2 arkusza) |

Dla ε=10 równorzędne kolejności to Z1 → Z2 → Z4 → Z3 i Z2 → Z1 → Z4 → Z3.
Program wybiera pierwszą. ε dotyczy sumy minut opóźnienia, nie tolerancji kosztowej każdego zlecenia.
MT daje STO 100 i jest poza limitem 90 min. MZO także jest oznaczone poza limitem.
Wyniki poza limitem pozostają widoczne do porównania i nie otrzymują potwierdzenia optimum.

![Panel istniejącego celu Odpad](panel.png)

![Gantty metod podstawowych](gantt-1.png)

![Gantty ECO i Component](gantt-2.png)

[Drzewo MOpt z progiem STO i odcięciami](tree-waste.svg).

Model arkusza jest modelem powierzchniowym z publikacji, nie geometrycznym nestingiem.
Zlecenie zajmuje od 0 do 100% arkusza (0 wykluczone) i nie jest dzielone.
Zlecenie, które nie mieści się w pozostałej powierzchni, rozpoczyna nowy arkusz.
Rezerwa ostatniego arkusza również stanowi odpad. 120% oznacza odpad równy
1,2 powierzchni arkusza; nie 120% całej kupionej blachy. Nie przeliczamy go na kg.
Wspólne arkusze muszą być materiałowo zgodne. Koszty i STO zachowują dotychczasową logikę.

Pierwszy etap musi potwierdzić minimum STO. Jeśli zabraknie budżetu, nie ustalamy
pozornego minimum. Przerwany drugi etap daje wynik w limicie, ale bez dowodu
najmniejszego odpadu. Drzewo przedstawia rzeczywiste przeszukiwanie w przód,
a nie identyczną numerację bloków z publikacji. Limit widoku nie ogranicza obliczeń.
Robust jest wyłączony tylko w celu Odpad; nie potwierdzamy ε dla losowych awarii.

Test przycisków obejmuje ε=0 i 10, sześć metod, Gantty na dwóch stronach,
eksport CSV/PNG/SVG, drzewo, przekazanie ε do Theory, odrzucenie wyniku
po zmianie ε w trakcie obliczeń oraz niezmienność danych. Szczegóły: [verification.json](verification.json).
