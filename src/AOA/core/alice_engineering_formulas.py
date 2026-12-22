"""Explanations backed by the same scheduling results used by the ESM views."""

import re

from AOA.core.esm_costs import DelayPenalty, job_penalty

FORMULAS = {
    "sto": (
        "Opóźnienie zlecenia Tᵢ = max(0, Cᵢ − dᵢ). Cᵢ to koniec ostatniej operacji, dᵢ to termin. "
        "STO = suma Tᵢ dla zleceń w harmonogramie, w minutach. Wcześniejsze zakończenie daje 0 min."
    ),
    "cost": (
        "Kara Kᵢ = sᵢ × max(0, Cᵢ − dᵢ − gᵢ). Cᵢ to koniec ostatniej operacji, dᵢ to termin, "
        "gᵢ to tolerancja w minutach, a sᵢ to stawka w j.p./min. Koszt planu to suma kar Kᵢ."
    ),
    "flow": (
        "Koniec operacji = max(dostępność maszyny, koniec poprzedniego etapu zlecenia) "
        "+ przezbrojenie + czas obróbki. Na pierwszej maszynie zamiast końca poprzedniego etapu "
        "używamy czasu gotowości komponentów. Opóźnienie zlecenia liczymy po ostatniej operacji."
    ),
    "most": (
        "MOST ustala kolejność sprawdzania gałęzi od końca harmonogramu. "
        "rᵢ = termin + tolerancja − suma czasów obróbki zlecenia. "
        "pᵢ to kara oszacowana w danej gałęzi przy celu kosztowym albo oszacowane opóźnienie przy celu STO. "
        "qᵢ = pᵢ + rᵢ. Najpierw sprawdzane są zlecenia bez opóźnienia względem terminu "
        "użytego przez algorytm, potem rosnące qᵢ. Przy celu STO tolerancja w tym wzorze wynosi 0."
    ),
    "mopt": (
        "MOpt rozgałęzia harmonogram i porównuje dolną granicę wartości celu z najlepszym pełnym planem. "
        "W drzewie liczonym od końca pᵢ to kara albo opóźnienie kandydata na następną pozycję od końca. "
        "Po przyjęciu kandydata do ustalonego końca kolejki suma częściowa rośnie o pᵢ. "
        "Przy wielu maszynach koszt częściowy zależy od oszacowania czasów zakończenia."
    ),
    "bound": (
        "Dolna granica LB określa najmniejszą wartość celu, jaką gałąź może jeszcze osiągnąć. "
        "Jeśli LB > U, gdzie U to najlepszy dotychczas wynik pełnego planu, gałąź można odciąć. "
        "Na jednej maszynie MOST zachowuje blok B także przy równości sumy częściowej i U. "
        "Na wielu maszynach przy LB = U MOST może odłożyć sprawdzenie remisu, jeżeli nie obniży on odpadu ani czasu zakończenia. "
        "Priorytet q określa kolejność sprawdzania gałęzi, podczas gdy LB służy do odcięć."
    ),
    "waste": (
        "Najpierw obliczamy minimalne STO, czyli STOmin. Następnie szukamy najmniejszego odpadu "
        "wśród harmonogramów spełniających STO ≤ STOmin + ε. ε określa dopuszczalny wzrost "
        "STO w minutach. Zapas do limitu to (STOmin + ε) − STO bieżącego planu."
    ),
    "scenario": (
        "Wpływ zdarzenia = wynik przy starej kolejności po zdarzeniu − wynik bazowy. "
        "Efekt przeplanowania = wynik nowego planu − wynik starej kolejności po zdarzeniu. "
        "Suma tych różnic daje całkowitą zmianę względem planu bazowego."
    ),
    "p90": (
        "P90 to 90. percentyl wyników wielu symulacji. Dla czasu zakończenia P90 = 200 min oznacza, "
        "że około 90% symulowanych planów kończy się do 200 min. W aplikacji seria walidacyjna "
        "ocenia wybraną kolejność niezależnie od serii użytej do jej wyboru."
    ),
}

EXAMPLES = {
    "sto": "Przykład: przy końcu w 110. minucie i terminie 100 min opóźnienie wynosi max(0, 110 − 100) = 10 min.",
    "cost": "Przykład: przy końcu 110 min, terminie 100 min, tolerancji 3 min i stawce 2 j.p./min kara wynosi 2 × (110 − 100 − 3) = 14 j.p.",
    "flow": "Przykład: gdy maszyna jest wolna od 20 min, zlecenie dociera w 25. minucie, a przezbrojenie i obróbka trwają 2 i 6 min, operacja kończy się w max(20, 25) + 2 + 6 = 33. minucie.",
    "most": "Przykład: przy koszcie kandydata p = 320 i zapasie r = 60 priorytet wynosi q = 380.",
    "bound": "Przykład: jeśli LB = 320 j.p., a znaleziony plan kosztuje 300 j.p., można odciąć gałąź.",
    "waste": "Przykład: jeśli STOmin = 80 min, a ε = 10 min, do porównania odpadu dopuszczamy plany ze STO do 90 min.",
    "scenario": "Przykład: przy wartościach 80 → 100 → 90 min zdarzenie dodaje 20 min, a przeplanowanie odzyskuje 10 min. Całkowity wzrost to 10 min.",
}

_TERMS = (
    ("bound", r"doln\w* granic\w*|\blb\b|odcie\w*"),
    ("most", r"(?<![.\w])[prq](?:\s*\(|\b)|priorytet\w*|zapas\w* czas\w*"),
    ("waste", r"\bstomin\b|\blimit\w* sto\b|\bepsilon\b|ε|odpad\w* arkusz\w*"),
    ("scenario", r"przeplanow\w*|wplyw\w* zdarzen\w*"),
    ("p90", r"\bp90\b|percentyl\w*"),
    ("cost", r"\bkar\w*\b|\bkoszt\w*\b|stawk\w*|toleranc\w*"),
    ("flow", r"\bstart\w*\b|\bkoniec\b|czas\w* zakonczen\w*|flow[ -]?shop"),
    ("sto", r"\bsto\b|opoznie\w*|\bt\s*\(|\bmax\s*\(\s*0"),
)


def formula_topic(prompt: str) -> str | None:
    return next((topic for topic, pattern in _TERMS if re.search(pattern, prompt)), None)


def plan_example(topic, result, job, machine):
    if topic == "waste" and result.get("sto_limit_min") is not None:
        return (
            f"Z bieżącego planu: {result['minimum_sto_min']:g} + {result['epsilon_min']:g} "
            f"= {result['sto_limit_min']:g} min. Przy STO = {result['sto']:g} min zapas "
            f"to {result['sto_limit_min'] - result['sto']:g} min."
        )
    if topic == "p90":
        risk = result.get("risk_validation_summary", {})
        if not risk.get("available"):
            risk = result.get("risk_summary", {})
        if risk.get("available"):
            return f"W tym wyniku P90 zakończenia to {risk['p90_makespan_min']:g} min."
    if topic not in {"sto", "cost", "flow"}:
        return None
    steps = [
        step
        for step in result.get("steps", [])
        if step.get("scheduled")
        and (job is None or step["job_id"].upper() == job)
        and (topic == "flow" or step.get("final_operation"))
        and (machine is None or topic != "flow" or step["machine_id"] == machine)
    ]
    if not steps:
        return None
    step = (
        steps[0]
        if job or machine or topic == "flow"
        else max(steps, key=lambda row: row["tardiness_positive"])
    )
    label = step["job_id"]
    end = step["completion_time"]
    if topic == "flow":
        return (
            f"Z planu, {label} na M{step['machine_id']}: "
            f"{step['setup_start']:g} + {step['setup_time']:g} + {step['processing_time']:g} "
            f"= {end:g} min. Obróbka zaczyna się w {step['start_time']:g} min."
        )
    deadline = step["deadline"]
    if topic == "sto":
        terms = " + ".join(f"{row['tardiness_positive']:g}" for row in steps) if job is None else ""
        return (
            f"Z planu, {label}: max(0, {end:g} − {deadline:g}) "
            f"= {step['tardiness_positive']:g} min. "
            + (
                f"STO planu = {terms} = {result['sto']:g} min."
                if terms
                else f"STO planu wynosi {result['sto']:g} min."
            )
        )
    terms = " + ".join(f"{row['tardiness_cost']:g}" for row in steps) if job is None else ""
    return (
        f"Z planu, {label}: {step['tardiness_cost_per_min']:g} × max(0, {end:g} − {deadline:g} "
        f"− {step['allowed_tardiness_min']:g}) = {step['tardiness_cost']:g} j.p. "
        + (
            f"Koszt planu = {terms} = {result['total_tardiness_cost']:g} j.p."
            if terms
            else f"Koszt planu wynosi {result['total_tardiness_cost']:g} j.p."
        )
    )


def most_example(result, nodes, block, job):
    solution = result["flowshop_solution"]
    by_id = {node.node_id: node for node in nodes}
    if (node := by_id.get(block or "B1")) is None or node.cut_reason:
        return None
    index = {item.job_id: i for i, item in enumerate(solution.source_jobs)}
    path = []
    while node.parent_id:
        path.append(index[node.edge_label])
        node = by_id[node.parent_id]
    state = solution.trace.get(tuple(reversed(path)))
    if not state or not state["candidates"]:
        return None
    candidate = (
        next(
            (
                row
                for row in state["candidates"]
                if solution.source_jobs[row.index].job_id.upper() == job
            ),
            None,
        )
        if job
        else state["candidates"][0]
    )
    if candidate is None:
        return None
    item = solution.source_jobs[candidate.index]
    penalty = job_penalty(item) if result["objective"] == "cost" else DelayPenalty()
    duration = sum(item.machine_times[: result["machine_count"]])
    return (
        f"{block or 'B1'}, {item.job_id}: r = {item.deadline:g} + {penalty.grace_min:g} − {duration:g} "
        f"= {candidate.reserve:g}. p = {candidate.tardiness:g} × {penalty.rate_per_min:g} "
        f"= {candidate.charge:g}. q = {candidate.charge:g} + {candidate.reserve:g} "
        f"= {candidate.priority:g}."
    )
