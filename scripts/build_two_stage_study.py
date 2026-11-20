"""Typeset the Polish mathematical study using the bundled document runtime."""

from __future__ import annotations

import json
import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION_START
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/two-stage"
CASES = json.loads((OUT / "evidence.json").read_text(encoding="utf-8"))["cases"]
DOC = Document()
WIDTH = 6.5
EQUATIONS: list[dict] = []
TABLES: list[str] = []
FIGURES: list[str] = []
LANDSCAPE = False
SECTION = DOC.sections[0]
SECTION.page_width, SECTION.page_height = Inches(8.5), Inches(11)
SECTION.left_margin = SECTION.right_margin = Inches(1)
SECTION.top_margin = Inches(0.8)
SECTION.bottom_margin = Inches(0.75)
SECTION.footer_distance = Inches(0.3)

for style in DOC.styles:
    for border in style.element.xpath(".//w:pBdr"):
        border.getparent().remove(border)
    if style.type == 1:
        style.font.name = "Times New Roman"
        style.font.color.rgb = RGBColor(0, 0, 0)
        fonts = style.element.get_or_add_rPr().find(qn("w:rFonts"))
        if fonts is not None:
            for key in list(fonts.attrib):
                if key.endswith("Theme"):
                    del fonts.attrib[key]
NORMAL = DOC.styles["Normal"]
NORMAL.font.size = Pt(12)
NORMAL.paragraph_format.line_spacing = 1.2
NORMAL.paragraph_format.space_after = Pt(6)
NORMAL.paragraph_format.first_line_indent = Cm(0.65)
NORMAL.paragraph_format.widow_control = True
NORMAL.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
for name, size in (("Title", 17), ("Heading 1", 14), ("Heading 2", 12)):
    style = DOC.styles[name]
    style.font.size = Pt(size)
    style.font.bold = True
    style.paragraph_format.first_line_indent = 0
    style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    style.paragraph_format.keep_with_next = True
    style.paragraph_format.space_before = Pt(13)
    style.paragraph_format.space_after = Pt(6)
    suppress = OxmlElement("w:suppressAutoHyphens")
    suppress.set(qn("w:val"), "true")
    style.element.get_or_add_pPr().append(suppress)
DOC.styles["Title"].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
footer = SECTION.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
footer.paragraph_format.first_line_indent = 0
field = OxmlElement("w:fldSimple")
field.set(qn("w:instr"), "PAGE")
footer._p.append(field)
DOC.core_properties.title = (
    "Szeregowanie zleceń produkcyjnych z uwzględnieniem dostępności komponentów"
)
DOC.core_properties.subject = "Model dwóch kolejek oraz kryteria terminu kosztu i odpadu"
DOC.core_properties.author = ""
DOC.core_properties.keywords = "szeregowanie, komponenty, BOM, EDD, STO, MOpt, odpad"
for name, value in (("autoHyphenation", "true"), ("consecutiveHyphenLimit", "2")):
    setting = OxmlElement(f"w:{name}")
    setting.set(qn("w:val"), value)
    DOC.settings.element.append(setting)

TOKEN = re.compile(r"\\mathrm\{([^{}]+)\}|([_^])\{([^{}]+)\}|([_^])([^\s])|([A-Za-z]+)|.")


def math_runs(paragraph, expression, *, size=12, offset=0.0):
    """Editable mathematical text with actual Word sub/superscript runs.

    Ordinary Unicode math glyphs avoid the renderer's absent OpenSymbol font.
    Underscore and caret notation is consumed here and never appears in output.
    """
    for token in TOKEN.finditer(expression):
        roman, multi_op, multi_index, single_op, single_index, word = token.groups()
        script = multi_op or single_op
        value = roman or multi_index or single_index or word or token.group()
        if script:
            math_runs(
                paragraph,
                value,
                size=size * 0.72,
                offset=offset + (-size * 0.26 if script == "_" else size * 0.34),
            )
            continue
        if not offset and value in {"=", "≤", "≥", "+", "−", "∈", "⊆"}:
            value = " " + value + " "
        run = paragraph.add_run(value)
        run.font.name = "Times New Roman"
        run.font.size = Pt(size + 2 if value == "∑" else size)
        run.italic = bool(
            roman is None
            and (
                script or (word and word not in {"max", "min", "STO", "arg"}) or value in "πστδεℓαβ"
            )
        )
        if offset:
            position = OxmlElement("w:position")
            position.set(qn("w:val"), str(round(offset * 2)))
            run._element.get_or_add_rPr().append(position)


def rich(paragraph, text, *, size=None):
    for index, chunk in enumerate(re.split(r"\$(.*?)\$", text)):
        if index % 2:
            math_runs(paragraph, chunk, size=size or 12)
        elif chunk:
            run = paragraph.add_run(chunk)
            if size:
                run.font.size = Pt(size)
    return paragraph


def orientation(landscape=False):
    global LANDSCAPE
    if LANDSCAPE == landscape:
        return
    section = DOC.add_section(WD_SECTION_START.NEW_PAGE)
    section.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    section.page_width = Inches(11 if landscape else 8.5)
    section.page_height = Inches(8.5 if landscape else 11)
    section.left_margin = section.right_margin = Inches(0.4 if landscape else 1)
    section.top_margin = Inches(0.6 if landscape else 0.8)
    section.bottom_margin = Inches(0.6 if landscape else 0.75)
    section.footer_distance = Inches(0.3)
    LANDSCAPE = landscape


def p(text, *, indent=True, size=None):
    orientation()
    paragraph = DOC.add_paragraph()
    if not indent:
        paragraph.paragraph_format.first_line_indent = 0
    return rich(paragraph, text, size=size)


def h(text, level=1):
    orientation()
    return DOC.add_heading(text, level)


def equation(expression):
    orientation()
    number = len(EQUATIONS) + 1
    DOC.paragraphs[-1].paragraph_format.keep_with_next = True
    paragraph = DOC.add_paragraph()
    fmt = paragraph.paragraph_format
    fmt.first_line_indent = 0
    fmt.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fmt.space_before, fmt.space_after = Pt(4), Pt(5)
    fmt.line_spacing = 1.1
    fmt.keep_with_next = False
    path = OUT / "figures/equations" / f"equation-{number:02d}.png"
    picture = paragraph.add_run().add_picture(str(path), width=Inches(WIDTH))
    picture._inline.docPr.set("descr", f"({number}) {expression}")
    EQUATIONS.append(
        {
            "number": number,
            "expression": expression,
            "image": str(path.relative_to(OUT)),
            "renderer": "MathJax SVG",
        }
    )
    return number


def table(title, headers, rows, widths=None):
    TABLES.append(title)
    caption = p(f"Tabela {len(TABLES)}. {title}", indent=False, size=11)
    caption.paragraph_format.keep_with_next = True
    caption.paragraph_format.space_before = Pt(6)
    caption.paragraph_format.space_after = Pt(4)
    result = DOC.add_table(rows=1, cols=len(headers))
    result.alignment = WD_TABLE_ALIGNMENT.CENTER
    result.autofit = False
    widths = widths or [WIDTH / len(headers)] * len(headers)
    assert abs(sum(widths) - WIDTH) < 0.01
    for column, width in zip(result.columns, widths, strict=True):
        column.width = Inches(width)
    for i, values in enumerate([headers, *rows]):
        cells = result.rows[0].cells if i == 0 else result.add_row().cells
        for j, (cell, value) in enumerate(zip(cells, values, strict=True)):
            cell.width = Inches(widths[j])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            props = cell._tc.get_or_add_tcPr()
            borders = OxmlElement("w:tcBorders")
            for edge in ("top", "left", "bottom", "right"):
                element = OxmlElement(f"w:{edge}")
                for attr, val in (("val", "single"), ("sz", "4"), ("color", "D9D9D9")):
                    element.set(qn(f"w:{attr}"), val)
                borders.append(element)
            props.append(borders)
            margins = OxmlElement("w:tcMar")
            for edge in ("top", "left", "bottom", "right"):
                element = OxmlElement(f"w:{edge}")
                element.set(qn("w:w"), "65")
                element.set(qn("w:type"), "dxa")
                margins.append(element)
            props.append(margins)
            if i == 0:
                shade = OxmlElement("w:shd")
                shade.set(qn("w:fill"), "EEEEEE")
                props.append(shade)
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.first_line_indent = 0
            paragraph.paragraph_format.line_spacing = 1.0
            paragraph.paragraph_format.space_after = Pt(0)
            paragraph.paragraph_format.keep_with_next = i < len(rows)
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            rich(paragraph, str(value), size=10.5)
            if i == 0:
                for run in paragraph.runs:
                    run.bold = True
        tr = result.rows[i]._tr.get_or_add_trPr()
        prevent = OxmlElement("w:cantSplit")
        tr.append(prevent)
        if i == 0:
            tr.append(OxmlElement("w:tblHeader"))
    gap = DOC.add_paragraph()
    gap.paragraph_format.space_after = Pt(0)
    gap.paragraph_format.line_spacing = Pt(3)
    gap.add_run().font.size = Pt(1)


def image(name, caption, *, width=6.35):
    native = name == "tree.png"
    already_landscape = LANDSCAPE
    orientation(native)
    if native and already_landscape:
        DOC.add_page_break()
    if native:
        width = 10.2
    FIGURES.append(caption)
    paragraph = DOC.add_paragraph()
    paragraph.paragraph_format.first_line_indent = 0
    paragraph.paragraph_format.keep_with_next = True
    paragraph.paragraph_format.space_before = Pt(5)
    paragraph.paragraph_format.space_after = Pt(3)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    picture = paragraph.add_run().add_picture(str(OUT / "figures" / name), width=Inches(width))
    picture._inline.docPr.set("descr", caption)
    cap = DOC.add_paragraph()
    cap.paragraph_format.first_line_indent = 0
    rich(cap, f"Rys. {len(FIGURES)}. {caption}", size=10.5)
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_after = Pt(8)


def num(value):
    return f"{value:g}" if isinstance(value, (float, int)) else str(value)


def best(case, objective):
    return next(r for r in case["results"][objective] if r["method"] == "MOPT")


def input_table(case, title, *, costs=False):
    two = case["machines"] == 2
    headers = [
        "Zlecenie",
        "$p_{j1}$ / $p_{j2}$\n[min]" if two else "$p_j$ [min]",
        "$d_j$ [min]",
        "$A_j$ [%]",
    ]
    headers += ["$k_j$ [j.p./min]", "$g_j$ [min]"] if costs else ["$q_j$ [szt.]"]
    rows = []
    for job in case["inputs"]:
        processing = (
            " / ".join(num(v) for v in job["machine_times"]) if two else num(job["processing_time"])
        )
        row = [job["job_id"], processing, num(job["deadline"]), num(job["sheet_area_pct"])]
        row += (
            [num(job["tardiness_cost_per_min"]), num(job["allowed_tardiness_min"])]
            if costs
            else [num(json.loads(job["component_record_json"])["quantity"])]
        )
        rows.append(row)
    table(
        title, headers, rows, [1.05, 1.3, 1.25, 1.35, 1.55] if not costs else [1, 1, 1, 1, 1.5, 1]
    )


def result_table(case, title):
    rows = []
    for objective, label in (("sto", "STO"), ("cost", "Koszt"), ("waste", "Odpad, ε=10")):
        result = best(case, objective)
        rows.append(
            [
                label,
                " → ".join(result["order"]),
                num(result["sto"]),
                num(result["total_tardiness_cost"]),
                num(result["sheet_waste_pct"]),
            ]
        )
    table(
        title,
        ["Kryterium", "Kolejność", "STO [min]", "$K$ [j.p.]", "$W$ [%]"],
        rows,
        [1.2, 2.3, 1, 1, 1],
    )


def create():
    DOC.add_paragraph(
        "Szeregowanie zleceń produkcyjnych z uwzględnieniem dostępności komponentów", "Title"
    )
    abstract = p("Streszczenie", indent=False, size=11)
    abstract.runs[0].bold = True
    p(
        "Rozpatrzono problem szeregowania zleceń w systemie jedno- i dwumaszynowym przy ograniczonej dostępności komponentów. Zaproponowano podział postępowania na przydział zapasu oraz wyznaczenie kolejności produkcji. Pierwszy etap określa zbiór zleceń posiadających pełne pokrycie materiałowe i chwile ich gotowości. W drugim etapie wyznacza się harmonogram według sumy opóźnień, kosztu opóźnień albo odpadu arkuszy. Dla ostatniego kryterium przyjęto ograniczenie dopuszczalnego wzrostu sumy opóźnień. Działanie metody przedstawiono na pięciu przykładach obejmujących od trzech do pięciu zleceń. Wyniki pokazują, że dostępność komponentów wpływa zarówno na zbiór wykonalnych zleceń, jak i na celowość zmiany ich kolejności. Wskazano również różnicę między optymalnością harmonogramu dopuszczonej części zamówień a kompletnością całego planu.",
        indent=False,
        size=11,
    )
    p(
        "Słowa kluczowe: szeregowanie zleceń, dostępność komponentów, EDD, koszty opóźnień, odpad arkuszy.",
        indent=False,
        size=10.5,
    )

    h("1 Wprowadzenie")
    p(
        "Wyznaczenie kolejności zleceń produkcyjnych wymaga uwzględnienia terminów ich realizacji oraz ograniczeń stanowisk wytwórczych. Nawet poprawny harmonogram maszyn może jednak okazać się niemożliwy do wykonania, jeżeli do rozpoczęcia zlecenia brakuje części potrzebnych do jego wytworzenia. W takim przypadku wybór kolejnego zadania wyłącznie na podstawie terminu nie wystarcza. Konieczne jest ustalenie, które zlecenia można rzeczywiście uruchomić i od jakiej chwili."
    )
    p(
        "Punktem wyjścia są metody minimalizacji sumy dodatnich opóźnień przedstawione w notatce ESM [1] i w pracy dotyczącej systemu dwumaszynowego [2]. W tym ujęciu każde przekroczenie terminu powiększa funkcję celu o czas spóźnienia. Znaczenie gospodarcze opóźnień może być jednak różne. Zlecenie o wysokiej karze umownej może wymagać wcześniejszej realizacji niż zlecenie z krótszym terminem. Materiały [3] i [4] uwzględniają tę różnicę przez wprowadzenie stawek i tolerancji opóźnienia."
    )
    p(
        "Przy produkcji z arkuszy kolejność wpływa również na wykorzystanie materiału. Dylewski i Jardzioch [5] rozpatrują ograniczenie odpadu przy dopuszczeniu określonego pogorszenia terminowości. Oznacza to poszukiwanie kompromisu: kolejność z najmniejszą sumą opóźnień stanowi punkt odniesienia, natomiast parametr ε określa, o ile można od tej wartości odejść w celu lepszego wykorzystania arkuszy."
    )
    p(
        "W przedstawionym modelu powyższe kryteria połączono z wcześniejszą kontrolą kompletności komponentów. Przyjmujemy dwa etapy decyzyjne, nazywane dalej dwiema kolejkami. Pierwsza kolejka służy do rozdzielenia zapasu pomiędzy zamówienia. Druga określa kolejność i terminy wykonania zleceń, które otrzymały pełny komplet. Podział ten nie oznacza dwóch równoległych maszyn: ten sam sposób postępowania stosujemy także do pojedynczego stanowiska."
    )
    p(
        "Celem pracy jest opisanie tego postępowania w postaci modelu matematycznego oraz sprawdzenie jego działania na małych przykładach. Analiza obejmuje opóźnioną dostawę, brak jednego składnika, współdzielenie partii magazynowej i różnice między kryteriami optymalizacji. Rozdzielenie obu etapów pozwala wskazać, czy przyczyną niewykonania zlecenia jest brak komponentów, czy przyjęta kolejność produkcji."
    )

    h("2 Założenia i opis problemu")
    p(
        "Rozpatrujemy zbiór zamówień $J={1,…,n}$. Każde zlecenie określa wyrób, ilość i termin zakończenia. Zestawienie materiałowe BOM podaje jednostkowe zużycie komponentów. Magazyn opisujemy jako partie dostępne od początku lub pochodzące z potwierdzonych dostaw. Dla każdej partii znamy ilość i chwilę dostępności."
    )
    p(
        "Przydział komponentów odbywa się według rosnących terminów zleceń. Przy jednakowych terminach stosujemy porządek identyfikatorów. Dla danego komponentu w pierwszej kolejności wykorzystujemy partie dostępne wcześniej, a przy jednakowym czasie dostępności rozstrzyga identyfikator partii. Jest to ustalona polityka przydziału zapasu, a nie dodatkowy problem optymalizacyjny rozwiązywany razem z harmonogramem."
    )
    p(
        "Zlecenie zostaje dopuszczone dopiero wtedy, gdy dostępne i potwierdzone przyszłe partie pokrywają całe zapotrzebowanie na wszystkie składniki. Nie dopuszczamy częściowego wykonania zamówienia. Jeżeli jednego komponentu brakuje, pozostałych składników nie rezerwujemy dla tego zlecenia. Dzięki temu niepełny komplet nie ogranicza wykonania kolejnych zamówień."
    )
    p(
        "Każde dopuszczone zlecenie przechodzi przez $m$ maszyn, gdzie $m∈{1,2}$. Dla dwóch maszyn obowiązuje trasa $M_1→M_2$ i taka sama kolejność zleceń na obu stanowiskach. Maszyna wykonuje najwyżej jedną operację naraz, a rozpoczętej operacji nie przerywamy. Między etapami dopuszczamy oczekiwanie. Maszyny są dostępne od chwili 0. W przykładach nie uwzględniamy przezbrojeń, awarii ani kalendarzy zmianowych."
    )
    p(
        "Czasy, terminy i chwile dostępności wyrażamy w minutach od wspólnego początku planowania. Czas i powierzchnia podane w wierszu danych dotyczą całego zlecenia. Ilość wyrobów służy do wyznaczenia zapotrzebowania komponentowego i nie jest ponownym mnożnikiem czasu obróbki. Podstawowe oznaczenia zestawiono w tabeli 1."
    )
    table(
        "Podstawowe oznaczenia modelu",
        ["Oznaczenie", "Znaczenie", "Jednostka"],
        [
            ["$q_j$", "Ilość wyrobów w zleceniu j", "szt."],
            ["$b_{jk}$", "Zużycie komponentu k na wyrób zlecenia j", "szt./szt."],
            ["$B_ℓ$, $τ_ℓ$", "Ilość i dostępność partii ℓ", "szt.; min"],
            ["$r_j$", "Gotowość pełnego kompletu komponentów", "min"],
            ["$p_{jm}$, $d_j$", "Czas na maszynie m i termin zlecenia", "min"],
            ["$k_j$, $g_j$", "Stawka i tolerancja opóźnienia", "j.p./min; min"],
            ["$A_j$", "Powierzchnia zlecenia względem jednego arkusza", "%"],
            ["$J_A$, $J_B$", "Zlecenia dopuszczone i zablokowane", "—"],
        ],
        [1.25, 4.15, 1.1],
    )

    h("3 Model matematyczny")
    h("3.1 Zapotrzebowanie i przydział komponentów", 2)
    p(
        "Niech $K$ oznacza zbiór rodzajów komponentów, a $L_k$ zbiór partii komponentu $k$. Zapotrzebowanie zlecenia $j$ na składnik $k$ wynosi"
    )
    equation("a_{jk}=q_j b_{jk},  j∈J, k∈K.")
    p(
        "Zakładamy $q_j>0$, $b_{jk}≥0$, $B_ℓ≥0$ i $τ_ℓ≥0$. Przyjmujemy $b_{jk}=0$, jeżeli składnik $k$ nie występuje w BOM wyrobu. Niech $σ(s)$ oznacza zlecenie rozpatrywane na pozycji $s$ pierwszej kolejki. Przed pierwszym przydziałem ilość pozostała w partii wynosi $B_ℓ^{(0)}=B_ℓ$. Podczas rozpatrywania zlecenia wyznaczamy próbne rezerwacje $x_{σ(s),ℓ}$. Pełne pokrycie wymaga spełnienia warunków"
    )
    equation("∑_{ℓ∈L_k} x_{σ(s),ℓ}=a_{σ(s),k},  k∈K,")
    equation("0≤x_{σ(s),ℓ}≤B_ℓ^{(s−1)},  ℓ∈L_k.")
    p(
        "Wartości $x$ wyznaczamy kolejno z najwcześniej dostępnych partii. Jeżeli warunki (2)–(3) są spełnione dla wszystkich potrzebnych składników, zatwierdzamy rezerwacje. Pozostałość partii po rozpatrzeniu zlecenia ma wtedy postać"
    )
    equation("B_ℓ^{(s)}=B_ℓ^{(s−1)}−x_{σ(s),ℓ}.")
    p(
        "Jeżeli pełnego pokrycia nie uzyskano, wszystkie próbne rezerwacje tego zlecenia są odrzucane, a ilości partii pozostają równe $B_ℓ^{(s−1)}$. Takie postępowanie zachowuje nieujemność zapasu i nie pozwala przydzielić tej samej sztuki dwóm zamówieniom. Sumaryczna ilość wydana z każdej partii nie przekracza $B_ℓ$."
    )
    p(
        "Dla zlecenia z pełnym pokryciem chwila gotowości jest najpóźniejszą chwilą dostępności wykorzystanej partii:"
    )
    equation("r_j=max{τ_ℓ : x_{jℓ}>0}.")
    p(
        "Zbiór takich zleceń oznaczamy przez $J_A$, natomiast $J_B=J∖J_A$ zawiera zlecenia zablokowane. Gdy $r_j=0$, komplet jest gotowy od początku. Dla $r_j>0$ zlecenie ma pokrycie w przyszłej dostawie, ale do tego czasu nie może rozpocząć obróbki. Dla $j∈J_B$ chwili $r_j$ nie wyznaczamy; brak dostawy nie jest utożsamiany z gotowością równą zero."
    )

    h("3.2 Harmonogram dopuszczonych zleceń", 2)
    p(
        "Po zakończeniu przydziału otrzymujemy $h=|J_A|$ zleceń do produkcji. Niech $π(i)$ oznacza zlecenie na pozycji $i$ drugiej kolejki, a $Π(J_A)$ zbiór wszystkich permutacji dopuszczonych zleceń. Dla $i=1,…,h$ oraz $u=1,…,m$ wyznaczamy chwile rozpoczęcia $S_{i,u}$ i zakończenia $C_{i,u}$ operacji. Zakładamy $p_{ju}>0$. Indeks $i$ wskazuje pozycję w kolejności, a nie numer zlecenia."
    )
    p(
        "Dla pierwszej maszyny początek operacji ograniczają zajętość stanowiska i dostępność komponentów. Dla kolejnych maszyn dochodzi warunek zakończenia wcześniejszej operacji tego samego zlecenia:"
    )
    equation("S_{i,1}=max(C_{i−1,1},r_{π(i)}),")
    equation("S_{i,u}=max(C_{i−1,u},C_{i,u−1}),  u=2,…,m,")
    equation("C_{i,u}=S_{i,u}+p_{π(i),u}.")
    p(
        "Warunki początkowe mają postać $C_{0,u}=0$. Dla jednej maszyny wykorzystujemy wyłącznie (6) i (8). Chwila ukończenia zlecenia $j=π(i)$ jest równa $C_j(π)=C_{i,m}$. Zależności te gwarantują brak nakładania operacji na jednej maszynie oraz zachowanie trasy technologicznej. Warunek gotowości wystarczy nałożyć na pierwszą operację, ponieważ każda następna zaczyna się po jej zakończeniu."
    )
    p(
        "Otrzymany harmonogram jest najwcześniejszym harmonogramem dla ustalonej permutacji. Opóźnianie operacji bez zmiany kolejności nie zmniejsza żadnego z rozpatrywanych kosztów opóźnienia ani nie poprawia wykorzystania arkuszy. Dlatego w dalszych obliczeniach porównujemy kolejności przy wykonaniu operacji według (6)–(8)."
    )

    h("3.3 Opóźnienie i koszt opóźnienia", 2)
    p("Dodatnie opóźnienie zlecenia określamy tak jak w [1, 2]:")
    equation("T_j(π)=max(0,C_j(π)−d_j).")
    p("Suma opóźnień po ostatniej maszynie wynosi")
    equation("STO(π)=∑_{j∈J_A} T_j(π).")
    p(
        "Zlecenie ukończone przed terminem nie wnosi ujemnego składnika, który mógłby skompensować spóźnienie innego zamówienia. W modelu kosztowym, zgodnie z interpretacją przyjętą w [3, 4], wprowadzamy stawkę $k_j≥0$ i tolerancję $g_j≥0$. Koszt zlecenia oraz całego harmonogramu są równe"
    )
    equation("K_j(π)=k_j max(0,C_j(π)−d_j−g_j),")
    equation("K(π)=∑_{j∈J_A} K_j(π).")
    p(
        "Tolerancja przesuwa początek naliczania kary, lecz nie zmienia terminu $d_j$ w definicji STO. Zlecenie może być więc opóźnione i jednocześnie nie generować kary. Koszt naliczamy raz, po zakończeniu ostatniej operacji. Nie sumujemy oddzielnych kar za przejście przez M1 i M2. Skrót j.p. oznacza umowną jednostkę pieniężną."
    )
    p(
        "W zależności od celu rozpatrujemy zadanie minimalizacji (10) albo (12) na zbiorze $Π(J_A)$. Gdy wszystkie stawki wynoszą 1 j.p./min, a tolerancje są zerowe, koszt i STO mają tę samą wartość liczbową. Dla różnych stawek zgodność ta na ogół zanika."
    )

    h("3.4 Wykorzystanie arkuszy i metoda z parametrem ε", 2)
    p(
        "Przyjmujemy arkusze jednakowego rodzaju i rozmiaru. Powierzchnię potrzebną na całe zlecenie $j$ oznaczamy przez $A_j$, gdzie $0<A_j≤100$. Jednostką jest procent powierzchni jednego arkusza. Następne zlecenie jest umieszczane na aktualnym arkuszu, jeżeli mieści się w pozostającej powierzchni; w przeciwnym razie rozpoczynamy nowy arkusz. Nie wracamy do resztek wcześniej zamkniętych arkuszy. Jest to powierzchniowe uproszczenie problemu opisanego w [5], bez wyznaczania geometrycznego rozmieszczenia detali."
    )
    p(
        "Niech $R_i$ oznacza pozostałość na aktualnym arkuszu po wykonaniu $i$ zleceń, a $N_i$ liczbę rozpoczętych arkuszy. Przyjmujemy $R_0=0$ i $N_0=0$. Jeżeli $A_{π(i)}≤R_{i−1}$, nie otwieramy nowego arkusza:"
    )
    equation("N_i=N_{i−1},  R_i=R_{i−1}−A_{π(i)}.")
    p("Jeżeli $A_{π(i)}>R_{i−1}$, bieżąca resztka nie wystarcza i otrzymujemy")
    equation("N_i=N_{i−1}+1,  R_i=100−A_{π(i)}.")
    p(
        "Łączny odpad obejmuje niewykorzystane końcówki wszystkich zużytych arkuszy, także resztkę ostatniego arkusza:"
    )
    equation("W(π)=100N_h−∑_{j∈J_A} A_j.")
    p(
        "Wartość $W$ odnosi się do powierzchni jednego arkusza i może przekraczać 100%. Na przykład $W=120$ oznacza łącznie 1,2 arkusza odpadu. Udział odpadu w całej zużytej powierzchni to odrębna wielkość $W/(100N_h)$; dla trzech arkuszy i $W=120$ wynosi ona 0,4, czyli 40%."
    )
    p(
        "Minimalizacja samego odpadu mogłaby prowadzić do nadmiernych opóźnień. Stosujemy zatem ograniczenie oparte na minimalnym STO, zgodnie z ideą metody MOpt-ε [5]. Najpierw wyznaczamy"
    )
    equation("STO^*=min_{π∈Π(J_A)} STO(π),")
    p("a następnie dla ustalonego $ε≥0$ rozpatrujemy zbiór")
    equation("Π_ε={π∈Π(J_A) : STO(π)≤STO^*+ε}.")
    p("Ostatecznie szukamy kolejności")
    equation("π_ε∈arg min_{π∈Π_ε} W(π).")
    p(
        "Parametr ε wyrażamy w minutach. Dla ε=0 wybieramy najmniejszy odpad spośród kolejności minimalizujących STO. Dla większej wartości dopuszczamy dodatkowe kolejności. Jeśli $ε_2≥ε_1$, zachodzi $Π_{ε_1}⊆Π_{ε_2}$, a zatem najmniejszy możliwy odpad nie może wzrosnąć. Nie wynika z tego analogiczna monotoniczność kosztu kar, ponieważ koszt nie jest ograniczeniem zadania (18)."
    )

    h("4 Algorytm dwóch kolejek")
    p(
        "Obliczenia rozpoczynamy od uporządkowania zamówień według terminu i identyfikatora. Dla każdego zamówienia obliczamy zapotrzebowanie (1), sprawdzamy pokrycie (2)–(3) i ewentualnie zatwierdzamy rezerwacje (4). Zlecenia bez kompletu zapisujemy w $J_B$. Dla pozostałych wyznaczamy $r_j$ z (5). Ten etap wykonujemy jeden raz, przed porównaniem metod produkcyjnych, dzięki czemu wszystkie metody korzystają z tego samego zbioru $J_A$ i tych samych partii."
    )
    p(
        "Do utworzenia początkowej kolejności produkcji wykorzystujemy regułę Component Ready + EDD. W danej chwili wybieramy najpilniejsze spośród zleceń, których komplet jest już gotowy. Jeżeli żadne pozostałe zlecenie nie jest gotowe, przesuwamy chwilę decyzji do najbliższej dostępności. Dla zbioru niewybranych zleceń $U$ i końca zajętości pierwszej maszyny $v_1$ chwila decyzji wynosi"
    )
    equation("t=max(v_1,min_{j∈U} r_j),  U(t)={j∈U : r_j≤t}.")
    p(
        "Następnie wybieramy z $U(t)$ zlecenie o najmniejszym terminie. Przy remisie porównujemy łączny czas obróbki, a potem identyfikator. Po dopisaniu zlecenia aktualizujemy zajętość maszyn zgodnie z (6)–(8). Reguła pozwala wykorzystać stanowisko do wykonania gotowych zadań przed późną dostawą dla innego zamówienia."
    )
    p(
        "Tak utworzona kolejność jest rozwiązaniem początkowym. W rozpatrywanej implementacji stosowane są również inne początki oraz lokalne przestawienia zleceń. Dla kryteriów STO i kosztu są to wstawienia w inne miejsce i zamiany par. Dla odpadu oceniane są wstawienia przy ograniczeniu (17). Dlatego nazwa Component Ready + EDD opisuje sposób konstrukcji, ale nie oznacza wyłącznie jednego sortowania ani nie daje samodzielnej gwarancji optimum."
    )
    p(
        "Rozwiązanie odniesienia wyznaczamy metodą dokładną MOpt. Dla kryteriów STO i kosztu przeszukiwanie rozwija prefiksy kolejności, ocenia je i odcina gałęzie, których dolna granica nie pozwala poprawić znanego wyniku. Dla celu odpadowego obliczenia mają dwie fazy: potwierdzenie wartości (16) i minimalizację odpadu w (17). Uzyskanie dobrego STO bez potwierdzenia jego minimum nie wystarcza do wyznaczenia progu $STO^*+ε$."
    )
    p(
        "Dla małych zestawów wynik dokładny można dodatkowo sprawdzić przez przegląd wszystkich $h!$ permutacji. Wykorzystujemy ten sposób w części obliczeniowej. Porównujemy wartość funkcji celu, ponieważ może istnieć kilka różnych kolejności o identycznym minimum. Nie zakładamy zgodności numeracji węzłów z drzewami w materiałach [1]–[5]."
    )
    p(
        "Gdy $J_B$ nie jest pusty, otrzymujemy harmonogram częściowy. Optymalność dotyczy wtedy wyłącznie $J_A$ i przyjętego wcześniej przydziału komponentów. Nie jest to optimum całego portfela przy swobodnym wyborze, któremu klientowi przyznać ograniczony zapas. Dla $J_A=∅$ produkcja jest całkowicie zablokowana; nie interpretujemy pustego harmonogramu jako pomyślnego wykonania zamówień."
    )

    h("5 Przykłady obliczeniowe")
    p(
        "Rozpatrzono pięć zestawów obejmujących od trzech do pięciu zleceń na jednej lub dwóch maszynach. Pierwszy zestaw odtwarza czasy i powierzchnie przykładu z [5]. W piątym połączono te dane z układem stawek i tolerancji z [3]. Pozostałe zestawy oraz stany komponentów określono na potrzeby porównania działania algorytmu. Nie są to pomiary z zakładu produkcyjnego. Jeżeli nie wskazano inaczej, przyjmujemy $k_j=1$ j.p./min oraz $g_j=0$."
    )
    h("5.1 Pełna dostępność komponentów", 2)
    case = CASES[0]
    p(
        "Rozpatrujemy cztery zlecenia wykonywane na jednej maszynie. Dane zestawiono w tabeli 2. Każde zlecenie wymaga jednego kompletu KIT. W magazynie znajdują się cztery komplety dostępne od chwili 0. Pierwsza kolejka przyznaje je kolejno zleceniom Z2, Z4, Z3 i Z1, zgodnie z terminami. Wszystkie zlecenia zostają dopuszczone i mają $r_j=0$."
    )
    input_table(case, "Dane czterech zleceń przy pełnym zapasie")
    p(
        "Spośród 24 permutacji najmniejszą sumę opóźnień daje między innymi kolejność Z2 → Z4 → Z1 → Z3. Zakończenia zleceń są równe 20, 70, 80 i 180 min, zatem"
    )
    equation(r"STO=0+(70−60)+0+(180−110)=80 \mathrm{min}.")
    p(
        "Harmonogram przedstawiono na rys. 1. Z4 i Z3 są opóźnione odpowiednio o 10 i 70 min. Ponieważ stawki są jednostkowe i nie ma tolerancji, całkowita kara wynosi 80 j.p."
    )
    image(
        "01_complete-sto-gantt.png",
        "Panel MOpt z programu dla pełnej dostępności komponentów i kryterium STO",
    )
    p(
        "Dla tej samej kolejności powierzchnie wynoszą 40%, 70%, 50% i 20%. Pierwszy arkusz zawiera tylko Z2, drugi tylko Z4, a trzeci Z1 i Z3. Potrzebne są trzy arkusze, więc $W=300−180=120$%. Przy ε=10 min dopuszczalny próg to 90 min. Kolejność Z1 → Z2 → Z4 → Z3 ma STO=90 min i wymaga dwóch arkuszy: pierwszy mieści Z1 i Z2, a drugi Z4 i Z3. Otrzymujemy $W=200−180=20$%. Układ powierzchni pokazano na rys. 2."
    )
    image("sheets.png", "Wykorzystanie arkuszy dla kolejności o STO 80 min oraz 90 min")
    p(
        "Przy pełnym zapasie wcześniejsza kontrola komponentów nie zmienia klasycznego wyniku [5]. Wpływ na kolejność ma dopiero wybrane kryterium i dopuszczalny wzrost STO. Zmiana ze 120% na 20% oznacza zmniejszenie odpadu o powierzchnię jednego arkusza, a nie o 100% całego zużytego materiału."
    )

    h("5.2 Dostawa opóźniająca jedno zlecenie", 2)
    case = CASES[1]
    p(
        "W drugim przykładzie wykonujemy trzy zlecenia na jednej maszynie. Z1 i Z3 wymagają po jednym KIT; oba komplety są dostępne od początku. Z2 wymaga jednego elementu LATE, którego potwierdzona dostawa następuje w 30 min. Pełne pokrycie istnieje dla wszystkich zleceń, ale chwile gotowości są różne: $r_1=r_3=0$, $r_2=30$ min."
    )
    input_table(case, "Dane zleceń przy dostawie w 30 min")
    p(
        "Reguła porządkująca wyłącznie terminy wybiera Z1 → Z2 → Z3. Z1 kończy się w 6 min. Maszyna czeka następnie na komponent Z2, wykonuje je w przedziale 30–34 min, a Z3 w 34–37 min. Powstaje suma opóźnień"
    )
    equation(r"STO_{EDD}=0+(34−15)+(37−20)=36 \mathrm{min}.")
    p(
        "W chwili 6 min Z3 jest jednak gotowe i może zostać wykonane przed dostawą. Kolejność Z1 → Z3 → Z2 zajmuje przedziały 0–6, 6–9 i 30–34 min, co daje"
    )
    equation(r"STO_{CR}=0+0+(34−15)=19 \mathrm{min}.")
    image(
        "02_delivery-sto-gantt.png",
        "Panel MOpt z programu przy dostawie komponentu do Z2 w 30 min",
    )
    p(
        "Przegląd sześciu permutacji potwierdza minimum 19 min. Wykonanie Z3 przed Z2 usuwa 17 min dodatkowego opóźnienia, które powstawało przy oczekiwaniu na bardziej pilne zlecenie. Przerwa od 9 do 30 min pozostaje, ponieważ wszystkie inne gotowe prace zostały już wykonane. Koszt wynosi 19 j.p., a odpad 60% powierzchni jednego arkusza. Przyszła dostawa wpływa więc na chwilę rozpoczęcia, ale nie blokuje na stałe całego zamówienia."
    )

    h("5.3 Brak jednego składnika", 2)
    case = CASES[2]
    p(
        "Trzeci przykład obejmuje pięć zleceń na dwóch maszynach. Każde potrzebuje jednego KIT, a Z3 wymaga dodatkowo jednego elementu X. W magazynie dostępne są cztery KIT, natomiast X nie występuje ani w zapasie, ani w potwierdzonej dostawie. Dane technologiczne podano w tabeli 4."
    )
    input_table(case, "Dane pięciu zleceń w systemie dwumaszynowym")
    p(
        "Z1 i Z2 otrzymują komplety. Przy rozpatrywaniu Z3 można byłoby pobrać KIT, lecz nie można pokryć zapotrzebowania na X. Próbna rezerwacja Z3 zostaje zatem odrzucona. Pozostałe KIT trafiają do Z4 i Z5. Otrzymujemy $J_A={Z1,Z2,Z4,Z5}$ oraz $J_B={Z3}$. Gotowość wszystkich dopuszczonych zleceń wynosi zero."
    )
    result_table(case, "Wyniki dla czterech dopuszczonych zleceń z przykładu 3")
    p(
        "Kolejność Z1 → Z4 → Z2 → Z5 kończy się na M2 odpowiednio w 6, 9, 13 i 18 min. Każde z tych zakończeń mieści się w terminie, dlatego STO=0 i koszt jest zerowy. Harmonogram przedstawiono na rys. 4."
    )
    image(
        "03_missing-sto-gantt.png",
        "Panel MOpt z programu przy zablokowanym Z3 i dwóch maszynach",
    )
    p(
        "Równoważność terminowa nie oznacza równoważności materiałowej. Dla wskazanej kolejności potrzeba czterech arkuszy i powstaje W=180%. Kolejność Z2 → Z1 → Z4 → Z5 wykorzystuje trzy arkusze, dając W=80%, również przy STO=0. Wyniki w tabeli 5 dotyczą wyłącznie czterech dopuszczonych zleceń. Zamówienie Z3 pozostaje niewykonane i nie ma wyznaczonej chwili zakończenia. Zerowego STO nie można więc interpretować jako terminowej realizacji całego pięciozleceniowego portfela."
    )

    h("5.4 Współdzielenie ograniczonego zapasu", 2)
    case = CASES[3]
    p(
        "W czwartym przykładzie każde wyprodukowane urządzenie zużywa jedną sztukę komponentu SHARED. Z1 i Z2 dotyczą po dwóch urządzeń, a Z3 i Z4 po jednym. Łączne zapotrzebowanie wynosi sześć sztuk. Dostępna partia NOW zawiera dwie sztuki od chwili 0, a partia DELIVERY trzy sztuki od 20 min. W tym przypadku ilość wyrobów wpływa na kontrolę zapasu, natomiast czasy w tabeli 6 nadal odnoszą się do całych zleceń."
    )
    input_table(case, "Dane przy wspólnym zapasie komponentu SHARED")
    table(
        "Rezerwacje dwóch partii wspólnego komponentu",
        ["Zlecenie", "Potrzeba [szt.]", "Rezerwacja", "Gotowość [min]"],
        [
            ["Z1", 2, "NOW: 2 szt.", 0],
            ["Z2", 2, "DELIVERY: 2 szt.", 20],
            ["Z3", 1, "DELIVERY: 1 szt.", 20],
            ["Z4", 1, "brak", "—"],
        ],
        [1, 1.4, 2.4, 1.7],
    )
    p(
        "Pierwsza kolejka pozostawia Z4 poza produkcją. Suma rezerwacji partii NOW wynosi 2, a DELIVERY 3 sztuki; żadna sztuka nie została wykorzystana dwukrotnie. Dla zbioru $J_A={Z1,Z2,Z3}$ metoda dokładna wybiera Z1 → Z3 → Z2. M1 pracuje w przedziałach 0–3, 20–22 i 22–26 min. Zależności (7)–(8) dają zakończenia na M2 w 5, 26 i 29 min."
    )
    equation(r"STO=0+(26−14)+(29−10)=31 \mathrm{min}.")
    image(
        "04_shared-sto-gantt.png",
        "Panel MOpt z programu po przydziale wspólnego zapasu i dostawy w 20 min",
    )
    p(
        "Koszt wynosi 31 j.p., a odpad 60%. W tym przykładzie wszystkie trzy kryteria wybierają tę samą kolejność dla dopuszczonej części. Proste EDD daje Z1 → Z2 → Z3 i STO=34 min. Przestawienie dwóch oczekujących zleceń zmniejsza sumę opóźnień o 3 min, lecz nie zmienia braku komponentu dla Z4. Zmiana sposobu przyznawania ograniczonego zapasu mogłaby prowadzić do innego zbioru $J_A$; nie jest ona przedmiotem drugiego etapu."
    )

    h("5.5 Różne kryteria dla tych samych zleceń", 2)
    case = CASES[4]
    p(
        "Ostatni przykład pokazuje różnicę między minimalizacją opóźnienia, kary i odpadu przy jednakowej dostępności komponentów. Czasy, terminy i powierzchnie są takie jak w przykładzie 1. Dla wszystkich zleceń przyjmujemy tolerancję 10 min. Stawka Z3 wynosi 10 j.p./min, a pozostałych zleceń 1 j.p./min. W magazynie są cztery kompletne KIT, zatem $J_A=J$ i $r_j=0$."
    )
    input_table(case, "Dane do porównania trzech funkcji celu", costs=True)
    result_table(case, "Najlepsze kolejności dla tych samych czterech zleceń")
    p(
        "Minimalizacja STO prowadzi do kolejności Z2 → Z4 → Z1 → Z3. Zakończenia wynoszą 20, 70, 80 i 180 min, a suma opóźnień 80 min. Opóźnienie Z4 równe 10 min mieści się w tolerancji. Jedynym składnikiem kosztu jest kara Z3:"
    )
    equation(r"K=10·(180−110−10)=600 \mathrm{j.p.}")
    image("05_tradeoff-sto-gantt.png", "Panel MOpt z programu dla kryterium STO w przykładzie 5")
    p(
        "Minimalizacja kosztu zmienia kolejność na Z2 → Z3 → Z1 → Z4. Z3 kończy się w 120 min, a więc dokładnie na granicy tolerancji, i nie generuje kary. Z4 kończy się w 180 min. Dla tej kolejności otrzymujemy"
    )
    equation(r"STO=0+10+0+120=130 \mathrm{min},")
    equation(r"K=1·(180−60−10)=110 \mathrm{j.p.}")
    image(
        "05_tradeoff-cost-gantt.png", "Panel MOpt z programu dla kryterium kosztu w przykładzie 5"
    )
    p(
        "Przy celu odpadowym i ε=10 min obowiązuje próg 90 min. Wybrana kolejność Z1 → Z2 → Z4 → Z3 daje zakończenia 10, 30, 80 i 180 min. Z4 i Z3 są opóźnione o 20 i 70 min, stąd STO=90 min. Kary wynoszą odpowiednio 10 i 600 j.p.:"
    )
    equation(r"K=1·(80−60−10)+10·(180−110−10)=610 \mathrm{j.p.}")
    p(
        "Dwa arkusze dają W=20%. Wszystkie trzy rozwiązania MOpt mają tę samą chwilę końca 180 min, ale różnią się przypisaniem opóźnień do zleceń. Na rys. 6–8 pokazano bezpośrednie wycinki paneli MOpt z programu dla kolejnych kryteriów. Linie kropkowane oznaczają terminy, przerywane granice tolerancji, a czerwone obramowania opóźnione operacje."
    )
    image(
        "05_tradeoff-waste-gantt.png",
        "Panel MOpt z programu dla kryterium odpadu przy ε=10 min w przykładzie 5",
    )
    p(
        "Wariant kosztowy zmniejsza karę o 490 j.p. względem wariantu STO, jednocześnie zwiększając sumę opóźnień o 50 min. Wariant odpadowy oszczędza jeden arkusz, lecz kara jest o 10 j.p. wyższa od wariantu STO. Ograniczenie (17) kontroluje terminowość; nie nakłada ograniczenia na koszt. Gdy potrzebne jest również ograniczenie kary, należy je sformułować oddzielnie."
    )

    h("6 Analiza wyników")
    p(
        "We wszystkich pięciu zestawach przeliczono każdą permutację dopuszczonych zleceń według zależności (6)–(15). Liczba sprawdzonych kolejności wynosiła odpowiednio 24, 6, 24, 6 i 24. Łącznie oceniono 84 permutacje. Dla każdego zestawu porównano minimum STO, minimum kosztu oraz minimum odpadu przy ε=10 min. Wyniki zestawiono w tabeli 10."
    )
    table(
        "Minima funkcji celu i zakres wykonalnego planu",
        ["Przykład", "Dopuszczone", "STO* [min]", "min K [j.p.]", "min W [%]"],
        [
            [
                str(i),
                f"{len(c['queue']) - best(c, 'sto')['unscheduled_count']}/{c['jobs']}",
                num(c["independent_minima"]["sto"]),
                num(c["independent_minima"]["cost"]),
                num(c["independent_minima"]["waste"]),
            ]
            for i, c in enumerate(CASES, 1)
        ],
        [0.8, 1.3, 1.4, 1.5, 1.5],
    )
    p(
        "Trzy ostatnie kolumny odnoszą się do odrębnych zadań optymalizacyjnych. Nie opisują jednego harmonogramu, który osiąga wszystkie minima jednocześnie. W przykładzie 5 taka wspólna kolejność nie istnieje. W przykładach 3 i 4 dodatkowo zmniejszony jest zbiór zleceń, dla którego liczone są wskaźniki. Liczba wykonanych zamówień musi więc być rozpatrywana razem z wartością funkcji celu."
    )
    p(
        "Na rys. 9 pokazano gałąź drzewa MOpt dla przykładu 1, bezpośrednio z widoku programu po wybraniu Z2. Zielony kolor wskazuje ścieżkę najlepszego rozwiązania, a czerwony odcięcia."
    )
    image("tree.png", "Gałąź Z2 rzeczywistego drzewa MOpt z programu dla przykładu 1")
    p(
        "W węzłach zapisano STO naliczone dla prefiksu i dolną granicę końcowego STO, oznaczoną LB. Po Z2 → Z4 czas wynosi 70 min, naliczone STO to 10 min, a dolna granica 70 min. Po dopisaniu Z1 naliczone STO pozostaje równe 10 min, lecz granica rośnie do 80 min. Z3 zamyka kolejność, dodając 70 min opóźnienia i dając końcowe STO=80 min."
    )
    p(
        "Gałąź Z2 → Z1 ma dolną granicę 90 min, a Z2 → Z3 granicę 120 min. Po znalezieniu pełnej kolejności o wartości 80 min obie gałęzie można odciąć, ponieważ ich dalsze rozwinięcie nie da lepszego STO. Na rysunku pominięto dalsze rozwinięcia części pozostałych gałęzi, ale pokazane wartości i odcięcia pochodzą ze śladu obliczeń. Drzewa w źródłach mogą być budowane od końca kolejności; zgodność minimum nie wymaga więc zgodności kształtu drzewa ani numerów węzłów."
    )
    p(
        "Przykład 2 pokazuje wpływ informacji o gotowości: wykonanie dostępnego zadania przed późną dostawą zmniejsza STO bez dodatkowego zapasu i bez zmiany czasu dostawy. Przykłady 3 i 4 pokazują natomiast znaczenie kompletności. Zarezerwowanie tylko części potrzebnych elementów prowadziłoby do zajęcia materiału bez możliwości rozpoczęcia pracy. Odrzucenie całej próbnej rezerwacji pozostawia ten materiał do dyspozycji kolejnych zleceń."
    )
    p(
        "Wyniki potwierdzają działanie metody w przyjętym modelu deterministycznym. Nie stanowią dowodu, że polityka EDD przydzielająca zapas jest najlepsza dla każdego portfela. Nie uwzględniają też ryzyka opóźnienia dostaw, zakupu brakujących części ani wielopoziomowego BOM. Ponadto komponenty KIT i SHARED opisują komplet montażowy, a nie surowe arkusze. Dostępność arkuszy przyjęto oddzielnie; model odpadu nie kontroluje ich stanu magazynowego."
    )
    p(
        "Powierzchniowe obliczanie odpadu zakłada, że suma powierzchni wystarcza do oceny możliwości umieszczenia kolejnego zlecenia. W rzeczywistym rozkroju potrzebne są również wymiary, kształt detali, szerokość szczeliny cięcia i ewentualne ograniczenia orientacji. Uzyskane minimum W odnosi się zatem do przyjętej reguły wykorzystania arkusza, a nie do rozwiązania pełnego zadania nestingu."
    )

    h("7 Wnioski").paragraph_format.page_break_before = True
    p(
        "Podział na przydział komponentów i szeregowanie produkcji pozwala wyznaczyć harmonogram respektujący zarówno dostępność materiału, jak i zajętość maszyn. Pierwszy etap określa, które zamówienia posiadają pełne pokrycie oraz kiedy może rozpocząć się ich obróbka. Drugi etap porównuje kolejności w ramach tego samego zbioru zleceń i tego samego przydziału zapasu."
    )
    p(
        "Potwierdzona przyszła dostawa nie musi wykluczać zlecenia z planu. Wyznacza jednak najwcześniejszą chwilę rozpoczęcia. Uwzględnienie tej chwili pozwala wykonać inne gotowe prace w czasie, który przy prostym porządku terminowym pozostałby niewykorzystany. Brak pełnego kompletu ma inny skutek: zlecenie pozostaje poza produkcją i wymaga uzupełnienia danych lub zapasu."
    )
    p(
        "Przyjęte kryterium wpływa na wynik nawet przy pełnej dostępności komponentów. Minimalna suma opóźnień nie musi oznaczać najmniejszej kary, a lepsze wykorzystanie arkuszy może zwiększyć oba wskaźniki. Metoda z parametrem ε pozwala ograniczyć pogorszenie STO podczas zmniejszania odpadu. Wybór ε powinien wynikać z dopuszczalnego wzrostu opóźnienia, a nie z oczekiwania, że wszystkie kryteria poprawią się jednocześnie."
    )
    p(
        "Dalsze rozszerzenie modelu może obejmować wspólną optymalizację przydziału zapasu i kolejności, niepewne terminy dostaw oraz powiązanie rozkroju z rzeczywistym magazynem arkuszy. W przedstawionej wersji małe zestawy umożliwiają ręczne prześledzenie każdej rezerwacji i każdego zakończenia operacji. Pozwala to sprawdzić mechanizm dwóch kolejek przed przejściem do większych danych."
    )

    h("Bibliografia").paragraph_format.page_break_before = True
    for entry in [
        "[1] ESM. Materiał dydaktyczny, plik ESM (2).pdf, 3 s.",
        "[2] Jardzioch A., Dylewski R., Determining the minimum sum of production order delays in a two-machine system, Management and Production Engineering Review, 8(3), 2017, s. 31–39. DOI: 10.1515/mper-2017-0026.",
        "[3] Optymalne kolejności zleceń produkcyjnych z uwzględnieniem kosztów opóźnień. Materiał źródłowy, plik Art3 -v12pp.docx.",
        "[4] Dylewski R., Jardzioch A., Dworak O., Minimalizacja kosztów opóźnień obróbki zleceń produkcyjnych w systemie dwumaszynowym. Materiał źródłowy, plik Art-Dylewski_J_D.docx.",
        "[5] Dylewski R., Jardzioch A., Scheduling production orders, taking into account delays and waste, Management and Production Engineering Review, 5(3), 2014, s. 3–8. DOI: 10.2478/mper-2014-0021.",
    ]:
        paragraph = p(entry, indent=False, size=11)
        paragraph.paragraph_format.keep_together = True
        paragraph.paragraph_format.space_after = Pt(6)
    # Explicit colour and language survive Word's installed theme settings.
    for paragraph in DOC.paragraphs:
        for run in paragraph.runs:
            run.font.color.rgb = RGBColor(0, 0, 0)
            lang = OxmlElement("w:lang")
            lang.set(qn("w:val"), "pl-PL")
            run._element.get_or_add_rPr().append(lang)
    destination = OUT / "Opracowanie_dwie_kolejki_AOA.docx"
    DOC.save(destination)
    (OUT / "academic-structure.json").write_text(
        json.dumps(
            {
                "equations": EQUATIONS,
                "tables": TABLES,
                "figures": FIGURES,
                "body_words": sum(len(p.text.split()) for p in DOC.paragraphs),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(
        f"ACADEMIC_DOCX_OK equations={len(EQUATIONS)} tables={len(TABLES)} figures={len(FIGURES)} output={destination}"
    )


if __name__ == "__main__":
    create()
