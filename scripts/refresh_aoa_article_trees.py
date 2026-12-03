"""Refresh the source-based trees embedded in the offline AOA presentations."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from functools import cache
from io import StringIO
from math import isclose
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from matplotlib import rc_context

from AOA.core.esm_project import build_mopt_solution_tree, evaluate_esm_methods, load_esm_jobs
from AOA.core.flowshop import FlowShopJob
from AOA.gui.engineering_charts import build_mopt_tree_figure

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "output" / "prezentacje-aoa"
DATA = ROOT / "data" / "esm"


@dataclass(frozen=True)
class Example:
    filename: str
    machines: int = 1
    epsilon: float = 10
    change: str = ""


PAPER_01 = Example("esm_paper_01.csv", 2)
PAPER_02 = Example("esm_paper_02.csv", 2)
PAPER_03 = Example("esm_paper_03.csv", 2)
PAPER_04 = Example("esm_paper_04.csv", 2)
FIGURE_11 = Example("mper_2017_rys_11.csv", 2)
ART3_W1 = Example("ART3_Przyklad_1_W1_koszt_80.csv")
ART3_W5 = Example("ART3_Przyklad_1_W5_koszt_110.csv")
ART3_P2 = Example("ART3_Przyklad_2_W2_koszt_300_zamiast_330.csv")
ART3_P2_NOTE = "Tabela 4 podaje kolejność za 330 j.p. Przegląd 120 permutacji potwierdza minimum 300 j.p."
SHEETS = "mper_2014_sheet_waste.csv"
COMPLETE = Example("01_complete.csv")
TRADEOFF = Example("05_tradeoff.csv")

REFRESH = {
    "AOA_MOpt": {0: PAPER_04, 1: PAPER_02, 2: ART3_P2, 3: ART3_W5, 4: ART3_W5, 5: ART3_W1},
    "AOA_Porownanie_4": {0: PAPER_04, 1: PAPER_02, 3: PAPER_04},
    "AOA_ECO_Waste": {
        i: Example(SHEETS, epsilon=epsilon) for i, epsilon in enumerate((0, 5, 9, 10, 20, 30))
    },
    "AOA_Dwie_kolejki": {0: COMPLETE, 4: TRADEOFF},
    "AOA_Co_jesli_uzupelnienie": {
        0: ART3_W5,
        1: replace(ART3_W5, change="grace"),
        8: Example(SHEETS, epsilon=0),
        9: Example(SHEETS, epsilon=10),
    },
    "AOA_Co_jesli": {
        i: Example("whatif_bottleneck.csv", 2, change=change)
        for i, change in enumerate(("", "M1", "M2"))
    },
}

MORE_MOPT = [
    (6, "MPER 2017 · przykład 1, rys. 4", "sto", PAPER_01),
    (7, "MPER 2017 · przykład 3, rys. 8", "sto", PAPER_03),
    (8, "MPER 2017 · rys. 11, termin Z4 = 40 min", "sto", FIGURE_11),
    (9, "ART3 1/W2 · rys. 3", "cost", Example("ART3_Przyklad_1_W2_koszt_60.csv")),
    (10, "ART3 1/W3 · rys. 4", "cost", Example("ART3_Przyklad_1_W3_koszt_50.csv")),
    (11, "ART3 1/W4 · rys. 5", "cost", Example("ART3_Przyklad_1_W4_koszt_30.csv")),
    *[
        (
            12 + index,
            f"Dylewski–Jardzioch · P{problem}/W{variant}",
            "cost",
            Example(f"DYLEWSKI_Przyklad_{problem}_W{variant}_koszt_{score}.csv", 2),
        )
        for index, (problem, variant, score) in enumerate(
            (
                (1, 1, 9),
                (1, 2, 9),
                (1, 3, 16),
                (2, 1, 11),
                (2, 2, 16),
                (3, 1, 154),
                (3, 2, 183),
                (3, 3, 219),
                (3, 4, 248),
            )
        )
    ],
]


@cache
def draw(example: Example, criterion: str) -> dict:
    (source,) = DATA.rglob(example.filename)
    jobs = load_esm_jobs(source)
    if example.change == "grace":
        jobs = [
            replace(job, allowed_tardiness_min=job.allowed_tardiness_min + 10)
            if isinstance(job, FlowShopJob) and job.job_id == "Z4"
            else job
            for job in jobs
        ]
    elif example.change in {"M1", "M2"}:
        stage = int(example.change[-1]) - 1
        jobs = [
            replace(
                job,
                machine_times=tuple(
                    time / 2 if i == stage else time for i, time in enumerate(job.machine_times)
                ),
            )
            if job.job_id == "Z3"
            else job
            for job in jobs
        ]
    solution = evaluate_esm_methods(
        jobs,
        ["MOPT"],
        n_machines=example.machines,
        objective=criterion,
        epsilon_min=example.epsilon,
    )[0]["flowshop_solution"]
    nodes = build_mopt_solution_tree(
        list(solution.source_jobs),
        n_machines=example.machines,
        solution=solution,
        max_nodes=45,
        show_mt=True,
    )
    assert nodes[0].article_lines, example
    with rc_context({"svg.fonttype": "path", "svg.hashsalt": "aoa-article"}):
        figure = build_mopt_tree_figure(nodes)
        output = StringIO()
        figure.savefig(output, format="svg", metadata={"Date": None})
    xml = output.getvalue().split("<svg", 1)[1]
    return {
        "graphic": "<svg" + xml,
        "width": round(figure.bbox.width),
        "height": round(figure.bbox.height),
        "center": 0.5,
        "blocks": len(nodes),
        "article": True,
        "order": solution.evaluation["scheduled_order"],
        "sto": solution.evaluation["sto"],
        "cost": solution.evaluation["total_tardiness_cost"],
        "waste": solution.evaluation.get("sheet_waste_pct"),
        "blocked": [],
        "source_note": (
            "Tabela 7 używa terminu Z4 = 50 min. Rysunek 11 używa 40 min i ma 9 bloków."
            if example == PAPER_04
            else "Dane z rysunku 11. W tabeli 7 termin Z4 to 50 min."
            if example == FIGURE_11
            else ART3_P2_NOTE
            if example == ART3_P2
            else ""
        ),
    }


def refresh(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    match = re.search(
        r'(<script type="application/json" id="contents">)(.*?)(</script>)', text, re.S
    )
    assert match is not None, path
    data = json.loads(match[2])
    by_id = dict(REFRESH[path.stem])
    for tree in data["trees"]:
        example = by_id.get(tree["case"])
        if example is None:
            continue
        updated = draw(example, tree["criterion"])
        for metric in ("sto", "cost", "waste"):
            original, generated = tree[metric], updated[metric]
            if original is not None:
                # Several STO demos display sheet usage separately from the tree.
                if metric == "waste" and generated is None and tree["criterion"] != "waste":
                    continue
                assert generated is not None and isclose(original, generated, abs_tol=1e-8), (
                    path.stem,
                    tree["case"],
                    tree["criterion"],
                    metric,
                    original,
                    generated,
                )
        assert tree["order"] == updated["order"] and tree["blocked"] == updated["blocked"], (
            path.stem,
            tree["case"],
            tree["criterion"],
            tree["order"],
            updated["order"],
        )
        for key in ("graphic", "width", "height", "center", "blocks", "article", "source_note"):
            tree[key] = updated[key]
    if path.stem == "AOA_MOpt":
        included = {tree["case"] for tree in data["trees"]}
        for number, label, criterion, example in MORE_MOPT:
            if number not in included:
                data["trees"].append(
                    {
                        "case": number,
                        "case_label": label,
                        "criterion": criterion,
                        "criterion_label": "Koszt opóźnień"
                        if criterion == "cost"
                        else "Suma opóźnień",
                        **draw(example, criterion),
                    }
                )
        data["treeContext"] = (
            "Bloki są numerowane w kolejności wyznaczenia. Rozgałęzianie ustala pozycje od końca."
        )
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", r"<\/")
    text = text[: match.start(2)] + raw + text[match.end(2) :]
    if 'id="tree-article-key"' in text:
        return text
    text = re.sub(
        r'(<p class="tree-key")(?: id="tree-legend")?', r'\1 id="tree-legend"', text, count=1
    )
    text = text.replace(
        '  <div id="tree-scroll"',
        '  <p class="tree-help" id="tree-article-key" hidden>Przekreślona etykieta zlecenia oznacza odcięcie.</p>\n'
        '  <div id="tree-scroll"',
        1,
    )
    text = text.replace(
        '      <button type="button" id="tree-root">Pokaż początek</button>',
        '      <button type="button" id="tree-root">Pokaż początek</button>\n'
        '      <button type="button" id="tree-save">Pobierz SVG</button>',
        1,
    )
    text = text.replace(
        '  $("tree-legend").lastElementChild.hidden=Boolean(activeTree.blocks);\n',
        "",
        1,
    ).replace(
        "  const old=imageURL;",
        '  $("tree-legend").hidden=Boolean(activeTree.article);\n'
        '  $("tree-article-key").hidden=!activeTree.article;\n'
        "  const old=imageURL;",
        1,
    )
    text = re.sub(
        r"  scale=(?:startScale|activeTree.case===5[^;]+);\n  updateSize\(\);",
        "  scale=activeTree.article?Math.max(minScale,Math.min(1,viewport.clientWidth/activeTree.width,"
        "viewport.clientHeight/activeTree.height)):startScale;\n  updateSize();",
        text,
        count=1,
    )
    text = re.sub(
        r'(\$\("tree-result"\).textContent=[^;\n]+);',
        lambda m: m[1].split("+(activeTree.blocks")[0]
        + '+(activeTree.article?" · Bloki: "+activeTree.blocks:"")'
        + '+(activeTree.source_note?" · "+activeTree.source_note:"");',
        text,
        count=1,
    )
    text = text.replace(
        '$("tree-mode").addEventListener',
        '$("tree-save").addEventListener("click",()=>{\n'
        "  if(!imageURL)return;\n"
        '  const a=document.createElement("a");a.href=imageURL;\n'
        '  a.download="Drzewo-MOpt-"+activeTree.case+"-"+activeTree.criterion+".svg";\n'
        "  a.click();\n"
        '});\n$("tree-mode").addEventListener',
        1,
    )
    text = text.replace(
        'alt="Drzewo decyzji MOpt. Zielonym zaznaczono wybraną ścieżkę."',
        'alt="Drzewo decyzji MOpt dla wybranego przykładu i kryterium."',
        1,
    )
    return text


def main() -> None:
    generated = {p: refresh(p) for p in PACK.rglob("*.html") if p.stem in REFRESH}
    for path, text in generated.items():
        path.write_text(text, encoding="utf-8", newline="\n")
    archive_path = PACK / "AOA_Pokazy_offline.zip"
    with ZipFile(archive_path) as source:
        entries = source.namelist()
    temporary = archive_path.with_suffix(".tmp")
    with ZipFile(temporary, "w", ZIP_DEFLATED, compresslevel=6) as archive:
        for filename in entries:
            archive.write(PACK / filename, filename)
    temporary.replace(archive_path)


if __name__ == "__main__":
    main()
