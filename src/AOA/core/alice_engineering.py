"""Local answers about ESM and an allowlist of commands for the engineering screen."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from AOA.core.alice_engineering_formulas import (
    EXAMPLES,
    FORMULAS,
    formula_topic,
    most_example,
    plan_example,
)
from AOA.core.esm_costs import OBJECTIVES, objective_value
from AOA.core.esm_project import build_mopt_solution_tree, build_most_solution_tree, esm_tree_counts


@dataclass(frozen=True)
class EngineeringAnswer:
    text: str
    action: str | None = None


CAPABILITIES = (
    "Pomagam w trybie inżynierskim ESM.\n"
    "• Dane i ustawienia — wczytanie lub utworzenie CSV, liczba maszyn, stawki i tolerancje.\n"
    "• Harmonogram — MOpt i MOST, ranking, Gantt 2×2, Co jeśli i komponenty.\n"
    "• Obliczenia — wyjaśniam STO, koszt, p, q, odcięcia, odpad arkuszy oraz P90. "
    "Gdy mam bieżący wynik, podstawiam wartości z projektu.\n"
    "Zapytaj np. „jak wyliczasz q w MOST dla Z5 w B1?”"
)

_BLOCK = re.compile(r"\b[bo]\d+\b")
_JOB = re.compile(r"\bz\d+\b")
_MACHINE = re.compile(r"\bm(\d+)\b")
_RESULT_WORDS = (
    "wynik|wyniki|wynikow|wygral|lider|remis|porownaj|porownanie|optymalny|optymalna|optymalne"
)


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("ł", "l"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def _topic(prompt: str, words: str) -> bool:
    return any(re.search(rf"\b{re.escape(word)}\b", prompt) for word in words.split("|"))


def _methods(results: list[dict], method: str | None) -> list[dict]:
    return [result for result in results if method is None or result["method"] == method]


def _asks_for_formula(prompt: str) -> bool:
    if formula_topic(prompt) and re.match(
        r"^(?:(?:alice|prosze)[ ,]+)?(?:policz|wylicz|oblicz)\b", prompt
    ):
        return True
    return bool(
        re.search(
            r"\b(?:wzor\w*|rownan\w*|obliczyl\w*|wyliczyl\w*|podstaw\w*|"
            r"jak (?:to )?(?:oblicz\w*|wylicz\w*|licz\w*|policz\w*|powst\w*)|"
            r"co (?:to|znaczy|oznacza)|skad (?:sie |to )?\w+|"
            r"wyjasnij (?:mi )?(?:kar\w*|koszt\w*|opoznie\w*|sto|wzor\w*)|"
            r"ile koszt\w*|jaka(?: jest)? kara)",
            prompt,
        )
    )


def _formula_answer(prompt, topic, results, block, job):
    examples = []
    for result in results:
        if topic == "most":
            solution = result.get("flowshop_solution")
            if result["method"] != "MOST" or solution is None:
                continue
            nodes = build_most_solution_tree(solution, show_cut_blocks=True)
            example = most_example(result, nodes, block, job)
        elif topic in {"bound", "mopt"} and block:
            example = _block_answer(result, block, job)
        else:
            machine = _MACHINE.search(prompt)
            example = plan_example(topic, result, job, int(machine[1]) if machine else None)
        if example:
            name = "MOpt" if result["method"] == "MOPT" else result["method"]
            examples.append(f"{name}: {example}")
    if examples:
        return FORMULAS[topic] + "\n\n" + "\n".join(examples)
    if job or block:
        return FORMULAS[topic] + "\n\n" + "W bieżącym wyniku nie mam danych do tego podstawienia."
    return "\n\n".join(filter(None, (FORMULAS[topic], EXAMPLES.get(topic))))


class EngineeringConversation:
    """Keep the last engineering subject inside a single chat and project."""

    def __init__(self):
        self._scope = None
        self._last = None

    def answer(self, question, *, active=False, context=None):
        context = context or {}
        scope = (active, context.get("source"), context.get("generation"), context.get("objective"))
        if scope != self._scope:
            self._last = None
            self._scope = scope
        prompt = _normalize(question)
        is_followup = (
            re.match(r"^(?:a |i |dla |w b\d)", prompt)
            or re.search(
                r"\b(?:jak to|dlaczego tak|skad to|pokaz przyklad|skad sie to|skad \d+|jak \w+ \d+)\b",
                prompt,
            )
            or re.fullmatch(r"(?:[zbom]\d+|mopt|most|dlaczego|czemu|skad)[?.! ]*", prompt)
            or (_JOB.search(prompt) and re.search(r"^(?:dlaczego|czemu|skad)\b", prompt))
        )
        if self._last and is_followup and not _topic(prompt, "csv|bom|gantt|gantta|co jesli"):
            topic, method, block, job = self._last
            follow_topic = formula_topic(prompt)
            inherited = []
            if not _topic(prompt, "mopt|most"):
                inherited.append(method or "")
            if not _BLOCK.search(prompt) and (follow_topic in {None, topic, "most", "bound"}):
                inherited.append(block or "")
            if not _JOB.search(prompt) and not _BLOCK.search(prompt):
                inherited.append(job or "")
            subject = follow_topic or topic
            if subject == "result" and _asks_for_formula(prompt):
                subject = context.get("objective")
            if subject in FORMULAS:
                aliases = {
                    "most": "priorytet q",
                    "mopt": "MOpt",
                    "flow": "koniec operacji",
                    "bound": "dolna granica",
                    "scenario": "efekt przeplanowania",
                    "cost": "koszt",
                    "waste": "epsilon",
                }
                prompt = " ".join(("wzór", aliases.get(subject, subject), *inherited, prompt))
            elif subject == "result":
                prompt = " ".join(("porównaj wyniki", *inherited, prompt))
            elif block or _BLOCK.search(prompt):
                prompt = " ".join(("wyjaśnij", *inherited, prompt))
        if active and not self._last and re.fullmatch(r"(?:a )?(?:dla )?[zbom]\d+[?.! ]*", prompt):
            return EngineeringAnswer(
                "Podaj, co mam wyjaśnić dla tego zlecenia lub bloku, np. „jak liczysz karę dla Z4?” albo „wyjaśnij B2 w MOST”."
            )
        answer = engineering_answer(prompt, active=active, context=context)
        if answer is None or answer.action is not None:
            self._last = None
        else:
            prompt = _normalize(prompt)
            current_block = _BLOCK.search(prompt)
            current_job = _JOB.search(prompt)
            topic = formula_topic(prompt) if _asks_for_formula(prompt) else None
            most, mopt = _topic(prompt, "most"), _topic(prompt, "mopt")
            method = ("most" if most else "mopt") if most != mopt else None
            if not topic and _asks_for_formula(prompt) and method == "most":
                topic = "most"
            if _asks_for_formula(prompt) and method == "mopt" and topic in {None, "most"}:
                topic = "mopt"
            if not topic and not current_block and _topic(prompt, _RESULT_WORDS):
                topic = "result"
            if topic or current_block:
                self._last = (
                    topic,
                    method,
                    current_block[0] if current_block else None,
                    current_job[0] if current_job else None,
                )
            else:
                self._last = None
        return answer


def _result_text(result: dict) -> str:
    method = result["method"]
    label = "MOpt" if method == "MOPT" else method
    objective = result["objective"]
    unit = {"sto": "min", "cost": "j.p.", "waste": "% arkusza"}[objective]
    score = objective_value(result)
    order = " → ".join(result["order"]) or "brak zleceń dopuszczonych do produkcji"
    proof = result["optimality_status"] == "OPTIMAL_CONFIRMED"
    status = "optimum potwierdzone" if proof else "optymalność pełnego planu niepotwierdzona"
    text = f"{label} · {score:g} {unit} · {status}\nKolejność: {order}."
    if result.get("unscheduled_count"):
        text += f" Poza planem: {', '.join(result.get('blocked_jobs', [])) or result['unscheduled_count']}."
    counts = esm_tree_counts(result)
    if counts:
        text += (
            f"\nW widocznym drzewie: {counts['liscie']} bloków B, "
            f"{counts['pelne_plany']} pełnych planów, {counts['odciete_galezie']} odcięć."
        )
        if first := counts.get("pierwszy_blok_z_wynikiem"):
            text += f" Pierwszy blok z najlepszym wynikiem: {first}."
    if "initial_objective" in result:
        text += f" Pierwsza ścieżka MOST: {result['initial_objective']:g} {unit}."
    return text


def _block_answer(result: dict, block: str, order: str | None) -> str | None:
    solution = result.get("flowshop_solution")
    if solution is None:
        return None
    nodes = (
        build_most_solution_tree(solution, show_cut_blocks=True)
        if result["method"] == "MOST"
        else build_mopt_solution_tree(
            list(solution.source_jobs), solution=solution, n_machines=result["machine_count"]
        )
    )
    source = next((node for node in nodes if node.node_id == block), None)
    if source is None:
        return None
    if order:
        destination = next(
            (node for node in nodes if node.parent_id == block and node.edge_label == order), None
        )
        if destination:
            return f"{result['method']} · {block} → {order} → {destination.node_id}\n{destination.details}"
        if order not in source.cut_orders:
            return f"{result['method']} · {block} nie pokazuje gałęzi {order}."
        lines = (
            *source.article_lines,
            *(line for line in source.details.splitlines() if line.startswith("Odcięto:")),
        )
        details = "\n".join(lines) if lines else source.details
        return f"{result['method']} · {block} → {order} · odcięcie\n{details}"
    return f"{result['method']} · {block}\n{source.details}"


def engineering_answer(
    question: str, *, active: bool = False, context: dict | None = None
) -> EngineeringAnswer | None:
    prompt = _normalize(question)
    if re.fullmatch(
        r"(?:alice[ ,]+)?(?:co umiesz(?: robic)?|co potrafisz|w czym (?:mi )?pomozesz|"
        r"jakie masz mozliwosci|co mozesz(?: zrobic)?)(?: w (?:(?:tej )?aplikacji|.{0,26}inzyniersk\w*))?[?.! ]*",
        prompt,
    ):
        return EngineeringAnswer(CAPABILITIES)
    most, mopt = _topic(prompt, "most"), _topic(prompt, "mopt")
    method = ("MOST" if most else "MOPT") if most != mopt else None
    block = _BLOCK.search(prompt)
    job = _JOB.search(prompt)
    topic = formula_topic(prompt)
    engineering_topic = _topic(
        prompt,
        "esm|inzynierski|inzynierskim|mopt|most|art3|dylewski|gantt|gantta|eksperymentalne|dwie kolejki",
    )
    if _asks_for_formula(prompt) and _topic(prompt, "sto|stomin|epsilon|lb|p90|flowshop"):
        engineering_topic = True
    if not (active or engineering_topic):
        return None
    if not engineering_topic and _topic(
        prompt, "main|visual|results|report|analytics|diagrams|trening|tabpfn"
    ):
        return None
    context = context or {}
    results = context.get("results", [])
    if _asks_for_formula(prompt):
        if topic is None and most:
            topic = "most"
        if topic in {None, "most"} and mopt and not most:
            topic = "mopt"
        if topic in FORMULAS:
            selected = (
                _methods(results, method)
                if not context.get("dirty") and not context.get("busy")
                else []
            )
            if topic not in {"most", "mopt", "bound"}:
                selected = selected[:1] if method is None and not (mopt and most) else selected
            return EngineeringAnswer(
                _formula_answer(
                    prompt,
                    topic,
                    selected,
                    block[0].upper() if block else None,
                    job[0].upper() if job else None,
                )
            )
    commands = {
        "csv": (
            "Otwieram edytor zleceń. Plik powstanie po wybraniu miejsca zapisu.",
            "W sekcji Dane projektu wybierz Nowy CSV.",
        ),
        "load": ("Otwieram wybór danych.", "W sekcji Dane projektu wybierz Wybierz CSV."),
        "gantt": ("Otwieram porównanie Gantta.", "W sekcji Wykresy wybierz Utwórz wykresy Gantta."),
        "most": ("Uruchamiam widok drzewa MOST.", "W sekcji Wykresy wybierz Utwórz drzewo MOST."),
        "mopt": ("Uruchamiam widok drzewa MOpt.", "W sekcji Wykresy wybierz Utwórz drzewo MOpt."),
        "scenario": ("Otwieram analizę Co jeśli.", "W sekcji Wykresy wybierz Co jeśli i dlaczego."),
        "run": (
            "Sprawdzam dane i uruchamiam obliczenia.",
            "Wybierz metody i kliknij Oblicz i porównaj.",
        ),
        "audit": (
            "Otwieram tryb eksperymentalny.",
            "U góry trybu inżynierskiego włącz Eksperymentalne.",
        ),
    }
    if re.match(
        r"^(?:(?:alice|prosze)[ ,]+)?(?:otworz|wczytaj|pokaz|utworz|stworz|zrob|uruchom|oblicz|wlacz|przelicz)\b",
        prompt,
    ) and not re.search(r"\b(jak|dlaczego|czemu|czy)\b", prompt):
        action = None
        if _topic(prompt, "csv") and not re.search(r"\b(?:eksport\w*|wynik\w*)\b", prompt):
            if _topic(prompt, "utworz|stworz|zrob|nowy"):
                action = "csv"
            elif _topic(prompt, "otworz|wczytaj"):
                action = "load"
        elif _topic(prompt, "gantt|gantta|ganta"):
            action = "gantt"
        elif _topic(prompt, "drzewo") and method:
            action = method.lower()
        elif "co jesli" in prompt:
            action = "scenario"
        elif "eksperymentaln" in prompt:
            action = "audit"
        elif _topic(prompt, "oblicz|przelicz") and not block:
            action = f"run_{method.lower()}" if method else "run"
        if action and not block:
            response, instruction = commands["run" if action.startswith("run_") else action]
            return EngineeringAnswer(f"{response}\n{instruction}", action)

    if (
        active
        and _topic(prompt, "wczytane|wczytany|ustawienia|kontekst")
        and context.get("objective")
    ):
        objective = OBJECTIVES[context["objective"]]
        detail = " Dane wymagają ponownego wczytania." if context.get("dirty") else ""
        return EngineeringAnswer(
            f"{context['source']} · {context['jobs']} zleceń · {context['machines']} masz. · {objective}.{detail}"
        )
    if block:
        order = re.search(r"\bz\d+\b", prompt)
        if context.get("dirty"):
            return EngineeringAnswer(
                "Dane zmieniły się od ostatniego obliczenia. Wczytaj plik i uruchom porównanie ponownie."
            )
        answers = [
            _block_answer(result, block[0].upper(), order[0].upper() if order else None)
            for result in _methods(results, method)
        ]
        if descriptions := [answer for answer in answers if answer]:
            return EngineeringAnswer("\n\n".join(descriptions))
        return EngineeringAnswer(
            "Nie widzę tego bloku w bieżącym wyniku. Oblicz MOpt lub MOST i podaj numer bloku, np. „wyjaśnij B2 w MOST”."
        )
    if _topic(prompt, "csv|plik") and _topic(
        prompt, "nowy|stworz|utworz|zrobic|stworzyc|wczytac|blad|zapisac|zalozyc|dane|jak"
    ):
        return EngineeringAnswer(
            "W trybie inżynierskim kliknij Nowy CSV. Dodaj zlecenia z identyfikatorem, czasem obróbki i terminem w minutach. "
            "Dla osobnych czasów operacji wybierz Czasy na maszynach. Możesz dołączyć stawki, tolerancje, dane arkuszy oraz powiązania z istniejącym BOM. "
            "Zapisz i wczytaj CSV sprawdza poprawność danych i otwiera plik w projekcie."
        )
    if _topic(prompt, _RESULT_WORDS):
        if context.get("busy"):
            return EngineeringAnswer(
                "Obliczenia trwają. Po ich zakończeniu zapytaj ponownie o wynik."
            )
        selected = _methods(results, method)
        if selected and not context.get("dirty"):
            source = context["source"]
            return EngineeringAnswer(
                f"{source} · {context['machines']} masz. · {OBJECTIVES[selected[0]['objective']]}\n\n"
                + "\n\n".join(_result_text(result) for result in selected)
            )
        if active:
            return EngineeringAnswer(
                "Brak aktualnego wyniku dla tego pytania. Wczytaj dane, zaznacz odpowiednie metody i kliknij Oblicz i porównaj."
            )
    if "co jesli" in prompt or _topic(prompt, "przeplanowanie|wrazliwosc|awaria"):
        return EngineeringAnswer(
            "Co jeśli porównuje plan bazowy, skutki zdarzenia przy starej kolejności oraz wynik po przeplanowaniu. "
            "Wybierz zmianę, np. awarię maszyny, termin lub dostawę, dodaj ją do wariantu i kliknij Oblicz wariant."
        )
    if _topic(prompt, "bom|magazyn|komponenty|dostawa|dwie kolejki"):
        return EngineeringAnswer(
            "Pierwsza kolejka sprawdza dostępność komponentów i wyznacza gotowość. Druga planuje produkcję dopuszczonych zleceń. "
            "BOM i magazyn wczytują się z plików bom.csv i inventory.csv obok CSV zleceń. Braki ograniczają zakres wyniku."
        )
    if _topic(prompt, "p90|robust|monte carlo"):
        robust = next((r for r in results if r["method"] == "ROBUST_MC"), {})
        validation = robust.get("risk_validation_summary", {})
        if not context.get("dirty"):
            chosen = validation if validation.get("available") else robust.get("risk_summary", {})
            if chosen.get("available"):
                series = "weryfikacja" if chosen is validation else "ocena ryzyka"
                return EngineeringAnswer(
                    f"P90 zakończenia: {chosen['p90_makespan_min']:g} min. "
                    f"P90 sumy opóźnień: {chosen['p90_lateness_min']:g} min. "
                    f"Seria: {series}, {chosen['iterations']} prób. Gantt pokazuje plan nominalny."
                )
        return EngineeringAnswer(
            "Robust ocenia kolejności w symulacjach awarii i osobno weryfikuje wybrany plan. P90 to 90. percentyl wyników symulacji. Gantt przedstawia harmonogram nominalny."
        )
    if _topic(prompt, "odpad|arkusze|epsilon"):
        return EngineeringAnswer(
            "Odpad arkuszy porównuje wykorzystanie materiału przy ograniczeniu STO ≤ STOmin + ε. ε określa, o ile minut suma opóźnień może wzrosnąć."
        )
    if _topic(prompt, "gantt|gantta|ganta"):
        return EngineeringAnswer(
            "Gantt 2×2 porównuje do czterech metod. W Eksperymentalnych osie czasu są zsynchronizowane, a kliknięcie operacji podświetla zlecenie na wykresach i w tabelach."
        )
    if _topic(prompt, "eksperymentalne|eksperymentalny"):
        return EngineeringAnswer(
            "Przełącznik Eksperymentalne włącza bibliotekę przykładów, krótszy ranking, inspektor drzewa, zsynchronizowanego Gantta i pakiet wyników. Jest domyślnie wyłączony."
        )
    if _topic(prompt, "mt|mo|mzo|edd|spt|lpt|eco"):
        return EngineeringAnswer(
            "MT / EDD porządkuje według terminów, MO / SPT od najkrótszego czasu, a MZO / LPT od najdłuższego. ECO Waste uwzględnia odpad i materiał. "
            "Porównaj wynik według tego samego kryterium oraz liczby dopuszczonych zleceń."
        )
    if most or mopt or _topic(prompt, "drzewo|blok|odciecie|stawka|sto"):
        return EngineeringAnswer(
            "MOpt i MOST szukają harmonogramu dla aktywnego kryterium. W MOST przy koszcie p to stawka × opóźnienie ponad tolerancję, a q = p + zapas czasu. "
            "Wartość q ustala kolejność sprawdzania gałęzi. Odcięcia wynikają z dolnej granicy wartości celu. "
            "Na jednej maszynie MOST tworzy blok B, jeśli suma częściowa po wyborze zlecenia nie przekracza bieżącego wyniku. "
            "Równość pozwala znaleźć inny plan o tym samym koszcie lub STO."
        )
    return EngineeringAnswer(
        "W trybie inżynierskim pomogę Ci przygotować CSV, wyjaśnić ustawienia, odczytać bieżący ranking albo rozłożyć obliczenia w bloku MOpt lub MOST. "
        "Przykłady poleceń: „otwórz Gantt”, „porównaj wyniki”, „wyjaśnij B2 w MOST”, „otwórz Co jeśli”."
    )
