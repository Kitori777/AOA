from pathlib import Path

from AOA.core.alice_engineering import EngineeringConversation, engineering_answer
from AOA.core.assistant_service import AssistantService
from AOA.core.esm_project import evaluate_esm_methods, load_esm_jobs


def test_alice_explains_current_art3_comparison():
    path = next(Path("data/esm/article").rglob("*W2_koszt_300_zamiast_330.csv"))
    results = evaluate_esm_methods(load_esm_jobs(path), ["MOST", "MOPT"], objective="cost")
    context = {"results": results, "source": path.name, "machines": 1}
    answer = engineering_answer("Porównaj MOST z MOpt", active=True, context=context)
    assert "MOST · 300 j.p." in answer.text
    assert "MOpt · 300 j.p." in answer.text
    assert answer.text.count("Pierwszy blok z najlepszym wynikiem: B8.") == 2
    cut = engineering_answer("Dlaczego w MOST B1 odcięto Z5?", active=True, context=context)
    assert "Z5 ×  0+320=320 > 300" in cut.text
    branch = engineering_answer("Dlaczego w MOST B2 odcięto Z5?", active=True, context=context)
    assert "B2 → Z5 → B9" in branch.text
    assert "Kop=140+160=300" in branch.text


def test_alice_distinguishes_csv_guidance_from_action_and_stays_local(monkeypatch):
    service = AssistantService()
    monkeypatch.setattr(service.airi, "available", lambda: False)
    question = engineering_answer("Jak utworzyć CSV w trybie inżynierskim?")
    assert question.action is None and "Nowy CSV" in question.text
    command = engineering_answer("Utwórz CSV", active=True)
    assert command.action == "csv"
    response, hits, online = service.answer("Jak działa MOST?")
    assert "dolnej granicy" in response and not hits and not online


def test_alice_keeps_method_and_block_in_formula_followups():
    path = next(Path("data/esm/article").rglob("*W2_koszt_300_zamiast_330.csv"))
    results = evaluate_esm_methods(load_esm_jobs(path), ["MOST", "MOPT"], objective="cost")
    context = {
        "results": results,
        "source": path.name,
        "machines": 1,
        "objective": "cost",
        "generation": 1,
    }
    chat = EngineeringConversation()
    answer = chat.answer("Jak obliczyłaś q dla Z5 w B1 w MOST?", active=True, context=context)
    assert answer.action is None
    assert "q = 320 + 60 = 380" in answer.text
    followup = chat.answer("A dla Z4?", active=True, context=context)
    assert "B1, Z4" in followup.text and "q = 240 + 30 = 270" in followup.text
    gantt = chat.answer("A jak działa Gantt?", active=True, context=context)
    assert "Gantt 2×2" in gantt.text and "q =" not in gantt.text
    other_project = chat.answer("A dla Z4?", active=True, context={**context, "generation": 2})
    assert "Podaj, co mam wyjaśnić" in other_project.text


def test_alice_explains_cost_total_from_result_and_uses_sto_without_rates():
    path = next(Path("data/esm/article").rglob("*W2_koszt_300_zamiast_330.csv"))
    results = evaluate_esm_methods(load_esm_jobs(path), ["MOST"], objective="cost")
    context = {"results": results, "source": path.name, "machines": 1, "objective": "cost"}
    chat = EngineeringConversation()
    chat.answer("Pokaż wynik MOST", active=True, context=context)
    detail = chat.answer("A skąd 300?", active=True, context=context)
    assert detail.action is None
    assert "Koszt planu = 0 + 0 + 0 + 160 + 140 = 300 j.p." in detail.text
    sto = chat.answer("A jak liczysz STO dla Z4?", active=True, context=context)
    assert "max(0, 160 − 80) = 80 min" in sto.text
    assert "STO planu wynosi 220 min." in sto.text
