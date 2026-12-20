"""A4 report and single-trial Gantt with the same data used by the GUI."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from textwrap import wrap

import matplotlib as mpl
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.patches import Patch

from AOA.core.engineering_study import draw, realization
from AOA.core.esm_costs import job_penalty

NAMES = {
    "MOPT_EPS": "MOpt-ε",
    "COMPONENT_READY_EDD": "Component Ready",
    "ROBUST_MC": "Robust MC",
    "ECO_WASTE": "ECO Waste",
    "MOPT": "MOpt",
    "MOST": "MOST",
}
PALETTE = [
    "#22577a",
    "#a45119",
    "#177968",
    "#745298",
    "#9e374b",
    "#516477",
    "#40773a",
    "#71412b",
    "#2e6198",
    "#705d14",
]


def label(method):
    return NAMES.get(method, method)


def num(x):
    return "—" if x is None else f"{x:.2f}".replace(".", ",")


def parameter(x):
    return f"{x:g}".replace(".", ",")


def export_table(path, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(
            [
                "Dostawca",
                "Metoda",
                "Reakcja",
                "p [%]",
                "Zlecenia poza planem",
                "Kolejność bazowa",
                "Śr. STO [min]",
                "P90 STO [min]",
                "Półszerokość PU 95% STO [min]",
                "Śr. koszt [j.p.]",
                "Zakup [j.p.]",
                "Śr. kary [j.p.]",
                "Śr. odpad [kg]",
                "Śr. strata awaryjna [kg]",
                "Śr. odpad [% ark.]",
                "Śr. koniec [min]",
                "Śr. liczba zmian",
                "Pareto",
                "Ocena",
                "Wybór",
                "Śr. zmiana STO względem stałego planu [min]",
                "Półszerokość PU 95% różnicy [min]",
                "Próby z mniejszym STO",
                "Próby z większym STO",
            ]
        )
        for r in rows:
            vals = [
                r["supplier"],
                label(r["method"]),
                "zmiana" if r["adaptive"] else "stała",
                100 * r["probability"],
                ", ".join(r["blocked"]),
                " → ".join(r["order"]),
                *(
                    r[k]
                    for k in (
                        "sto",
                        "p90",
                        "ci95",
                        "cost",
                        "purchase",
                        "penalty",
                        "waste",
                        "loss",
                        "sheet_pct",
                        "end",
                        "changes",
                    )
                ),
                "tak" if r["pareto"] else "nie",
                r["score"],
                "tak" if r["selected"] else "nie",
                *(r.get(k) for k in ("paired_sto", "paired_ci", "better", "worse")),
            ]
            writer.writerow(
                [
                    format(v, ".10g").replace(".", ",")
                    if isinstance(v, float)
                    else "'" + v
                    if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t"))
                    else v
                    for v in vals
                ]
            )


def draw_gantt(ax, plan, m):
    colors = dict(zip(sorted(plan["order"]), PALETTE, strict=False))
    end = plan["end"]
    for start, kind, key, stop in plan["events"]:
        if start >= end:
            continue
        if kind == "M":
            ax.barh(
                key,
                min(stop, end) - start,
                left=start,
                height=0.79,
                color="#efd1cf",
                hatch="///",
                edgecolor="#b4564f",
                lw=0.4,
            )
        else:
            ax.axvline(start, color="#a45319", ls=":", lw=1.1)
            if stop <= end:
                ax.axvline(stop, color="#a45319", ls="--", lw=1.1)
    for s in plan["steps"]:
        for piece in ("setup", "work"):
            for start, stop in s[piece]:
                ax.barh(
                    s["machine"],
                    stop - start,
                    left=start,
                    height=0.59,
                    color="#9ca5ae" if piece == "setup" else colors[s["job"]],
                )
                if piece == "work" and (stop - start) / end > 0.022 * len(s["job"]):
                    ax.text(
                        (start + stop) / 2,
                        s["machine"],
                        s["job"],
                        va="center",
                        ha="center",
                        color="white",
                        fontsize=8,
                        parse_math=False,
                    )
    ax.set_yticks(range(1, m + 1), [f"M{i + 1}" for i in range(m)])
    ax.set_ylim(m + 0.6, 0.4)
    ax.set_xlim(0, end * 1.025)
    ax.set_xlabel("Czas [min]")
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#dddddd", linewidth=0.45)
    ax.spines[["top", "right"]].set_visible(False)
    handles = [Patch(color=c, label=n) for n, c in colors.items()]
    if any(s["setup"] for s in plan["steps"]):
        handles.append(Patch(color="#9ca5ae", label="Przezbrojenie"))
    if any(e[1] == "M" and e[0] < end for e in plan["events"]):
        handles.append(Patch(facecolor="#efd1cf", hatch="///", edgecolor="#b4564f", label="Postój"))
    ax.legend(
        handles=handles,
        ncols=min(6, len(handles)),
        loc="upper center",
        bbox_to_anchor=(0.5, -0.21),
        frameon=False,
        fontsize=8,
    )


def trial_figure(plan, m):
    fig = Figure(figsize=(10.5, 4.2), dpi=95)
    draw_gantt(fig.add_axes([0.065, 0.29, 0.91, 0.60]), plan, m)
    fig.suptitle(
        f"Próba {plan['trial']}    ·    {label(plan['method'])}    ·    {plan['supplier']}    ·    STO {num(plan['sto'])} min",
        fontsize=12,
        parse_math=False,
    )
    return fig


def notes(plan):
    lines = []
    for a, kind, key, b in plan["events"]:
        if kind == "D":
            lines.append(f"Partia {key} dotarła w chwili {num(b)} zamiast {num(a)} min.")
        else:
            lines.append(
                f"Postój M{key} w przedziale {num(a)}–{num(b)} min"
                + (" po zakończeniu produkcji." if a >= plan["end"] else ".")
            )
    for change in plan["changes"]:
        lines.append(
            f"W chwili {num(change['time'])} min zmieniono kolejność z "
            + ", ".join(change["before"])
            + " na "
            + ", ".join(change["after"])
            + "."
        )
    return lines or ["W tej próbie nie wystąpiło zakłócenie."]


class Paper:
    def __init__(self, pdf):
        self.pdf = pdf
        self.n = 0
        self.fig = None
        self.page()

    def text(self, x, y, s, size=11, weight="normal", align="left", style="normal"):
        self.fig.text(
            x / 595,
            1 - y / 842,
            str(s),
            fontsize=size,
            fontweight=weight,
            fontstyle=style,
            ha=align,
            va="top",
            parse_math=False,
        )

    def page(self):
        if self.fig is not None:
            self.pdf.savefig(self.fig)
        self.n += 1
        self.fig = Figure(figsize=(595 / 72, 842 / 72))
        self.text(66, 29, "Badanie odporności harmonogramów produkcji", 9.5, style="italic")
        self.fig.add_artist(
            mpl.lines.Line2D([66 / 595, 529 / 595], [1 - 43 / 842] * 2, lw=0.5, c="black")
        )
        self.text(297.5, 804, self.n, 10, align="center")
        self.y = 64

    def space(self, h):
        if self.y + h > 780:
            self.page()

    def paragraph(self, s, size=11.4, bold=False, center=False):
        lines = wrap(s, width=int(86 * 11 / size * (0.92 if bold else 1))) or [""]
        self.space(len(lines) * (size + 4) + 6)
        for line in lines:
            self.text(
                297.5 if center else 70,
                self.y,
                line,
                size,
                "bold" if bold else "normal",
                "center" if center else "left",
            )
            self.y += size + 4
        self.y += 6

    def equation(self, expression, number):
        self.space(26)
        self.fig.text(
            0.5, 1 - self.y / 842, expression, fontsize=11.7, ha="center", va="top", parse_math=True
        )
        self.text(524, self.y + 1, f"({number})", 10.6, align="right")
        self.y += 26

    def heading(self, s):
        self.space(72)
        self.y += 5
        self.paragraph(s, 13, True)

    def table(self, caption, cols, rows, weights):
        widths = [455 * w / sum(weights) for w in weights]

        def line(vals, head):
            items = [
                wrap(str(v), max(2, int((w - 6) / 5.5))) or [""]
                for w, v in zip(widths, vals, strict=True)
            ]
            height = 12 * max(map(len, items)) + 6
            if self.y + height > 775 and not head:
                self.page()
                self.paragraph(caption + " (cd.)", 10.5)
                line(cols, True)
            x = 70
            for width, parts in zip(widths, items, strict=True):
                self.fig.add_artist(
                    mpl.patches.Rectangle(
                        (x / 595, 1 - (self.y + height) / 842),
                        width / 595,
                        height / 842,
                        facecolor="#ededed" if head else "white",
                        edgecolor="#888888",
                        lw=0.36,
                    )
                )
                for k, part in enumerate(parts):
                    self.text(
                        x + width / 2,
                        self.y + 3 + k * 12,
                        part,
                        9.3,
                        "bold" if head else "normal",
                        "center",
                    )
                x += width
            self.y += height

        self.space(103)
        self.paragraph(caption, 10.5)
        line(cols, True)
        for vals in rows:
            line(vals, False)
        self.y += 12


def report(path, study, rows, focus, trial):
    cfg = study.config
    v = study.variants[focus["variant"]]
    p = focus["probability"]
    plan = realization(study, focus["variant"], focus["method"], focus["adaptive"], trial, p)
    winners = [r for r in rows if r["selected"]]
    methods = sorted(v.plans)
    groups = defaultdict(list)
    for r in rows:
        groups[(r["variant"], r["probability"])].append(r)
    with (
        mpl.rc_context(
            {
                "font.family": "serif",
                "font.serif": ["Times New Roman", "DejaVu Serif"],
                "pdf.fonttype": 42,
                "mathtext.fontset": "stix",
                "font.size": 9,
                "text.parse_math": False,
            }
        ),
        PdfPages(Path(path), metadata={"Title": study.title}) as pdf,
    ):
        paper = Paper(pdf)
        h = paper.heading
        para = paper.paragraph
        table = paper.table
        paper.y = 94
        para("Odporność harmonogramu na awarie maszyn i opóźnienia dostaw", 16.5, True, True)
        para(study.title, 11, False, True)
        para("Streszczenie", 10.7, True)
        para(
            f"Porównano harmonogramy produkcji. Liczba stanowisk wynosiła {study.machines}. Dla każdego poziomu ryzyka powtórzono doświadczenie {cfg.trials} razy na wspólnych kalendarzach. Zbadano sumę opóźnień, koszt oraz odpad. Warianty z niepełnym pokryciem materiałowym oceniono na zbiorze dopuszczonych zleceń. "
            f"Dla metody {label(focus['method'])} i wariantu „{v.name}” przy p = {parameter(p * 100)}% "
            + ("z dopuszczoną korektą " if focus["adaptive"] else "przy stałej kolejności ")
            + f"uzyskano średnie STO równe {num(focus['sto'])} min i średni koszt {num(focus['cost'])} j.p."
        )
        para(
            "Słowa kluczowe — szeregowanie zleceń, symulacja Monte Carlo, dostępność komponentów.",
            10.2,
        )
        h("1 Dane i założenia doświadczenia")
        para(
            f"Wariant przedstawiony w tabeli 1 to „{v.name}”. Podano kolejno czasy obróbki na maszynach. Terminy, tolerancje i gotowość materiałową wyrażono w minutach, a stawki kar w j.p. za minutę."
        )
        table(
            "Tabela 1. Dane dopuszczonych zleceń",
            ["Zlec.", "Czasy operacji", "Termin", "Stawka", "Tolerancja", "Gotowość", "Odpad kg"],
            [
                [
                    j.job_id,
                    " / ".join(map(parameter, j.machine_times)),
                    num(j.deadline),
                    num(job_penalty(j).rate_per_min),
                    num(job_penalty(j).grace_min),
                    num(j.components_ready_h),
                    num(j.waste_kg),
                ]
                for j in v.jobs
            ],
            [42, 102, 51, 50, 68, 61, 55],
        )
        machine = f"M{cfg.machine}" if cfg.machine else "każdej maszyny"
        para(
            f"Dla {machine} rozpatrzono co najwyżej jeden postój w próbie. Początek losowano jednostajnie w przedziale od 0 do {parameter(cfg.horizon_min)} min. Naprawa trwała {parameter(cfg.repair_min)} min. Ziarno kalendarzy wynosiło {cfg.seed}. Wspólne liczby losowe wykorzystano dla wszystkich metod i poziomów ryzyka."
        )
        para(
            "Celem planowania początkowego była minimalizacja "
            + ("kosztu kar." if cfg.objective == "cost" else "sumy opóźnień.")
            + " Plan Robust wybrano w oddzielnej symulacji awarii zależnych od czasu pracy. W badaniu porównawczym zastosowano zakłócenia na wspólnej osi czasu."
        )
        if cfg.adaptive:
            para(
                "Po ujawnieniu zakłócenia zachowano zlecenia rozpoczęte. Dla pozostałych zbadano przeniesienie jednego zlecenia na inną pozycję. Późniejsze zdarzenia pozostawały nieznane."
            )
        if "MOPT_EPS" in methods:
            para(
                f"Dla MOpt-ε przyjęto wzrost STO do {parameter(cfg.epsilon_min)} min ponad minimum. Ograniczenie dotyczy jedynie planu przed zakłóceniem."
            )
        paper.page()
        h("2 Kryteria oceny")
        para(
            "Niech C oznacza chwilę zakończenia ostatniej operacji, d termin zlecenia, g tolerancję, a w stawkę kary. Każde zlecenie uwzględnia się tylko raz."
        )
        paper.equation(r"$T_i=\max(0,C_i-d_i),\qquad \mathrm{STO}=\sum_i T_i$", 1)
        paper.equation(r"$K=\sum_i w_i\max(0,T_i-g_i)+K_{\mathrm{zakupu}}+cL$", 2)
        para(
            f"Przerwanie trwającej obróbki powoduje stratę {parameter(cfg.loss_kg)} kg. Łączną stratę L wyceniono po {parameter(cfg.price_kg)} j.p. za kg. Przerwa w przygotowaniu maszyny nie powoduje straty. Po naprawie wznawia się pozostałą część operacji."
        )
        para(
            "Odpad W jest sumą odpadu nominalnego oraz L. "
            + (
                f"Dla zgodnych arkuszy przyjęto masę {parameter(cfg.sheet_mass_kg)} kg na arkusz zamiast nominalnej miary masowej."
                if cfg.sheet_mass_kg
                else "Powierzchni arkuszy nie przeliczano na masę."
            )
        )
        para(
            "Dla każdego poziomu ryzyka najpierw wybrano warianty realizujące największą liczbę zamówień. W każdej grupie o identycznym zbiorze zleceń znormalizowano średnie STO, K oraz W względem zakresu wszystkich ocenianych planów tej grupy."
        )
        paper.equation(r"$z=(x-\min x)/(\max x-\min x),\qquad S=\sum_i a_i z_i /\sum_i a_i$", 3)
        para(
            f"Dla cechy stałej przyjęto z = 0. Wagi STO, kosztu i odpadu wynosiły odpowiednio {', '.join(map(parameter, cfg.weights))}. Wybrano najmniejszą ocenę S wśród badanych rozwiązań niezdominowanych. Nie stanowi to dowodu globalnego optimum."
        )
        table(
            "Tabela 2. Wybrane kompromisy przy różnych prawdopodobieństwach awarii",
            ["p [%]", "Dostawca", "Metoda", "Zmiana", "STO [min]", "K [j.p.]", "W [kg]", "S"],
            [
                [
                    parameter(100 * r["probability"]),
                    r["supplier"],
                    label(r["method"]),
                    "tak" if r["adaptive"] else "nie",
                    num(r["sto"]),
                    num(r["cost"]),
                    num(r["waste"]),
                    num(r["score"]),
                ]
                for r in sorted(winners, key=lambda r: r["probability"])
            ],
            [39, 75, 78, 50, 58, 50, 50, 45],
        )
        para(
            "Kolumna „Zmiana” wskazuje możliwość przeplanowania po zakłóceniu. Wartości p dotyczą wystąpienia postoju w przedziale badania, również podczas bezczynności.",
            10.4,
        )
        for note in study.warnings:
            para(note, 10)
        paper.page()
        h("3 Wyniki porównania metod")
        para(
            f"Przyjęto p = {parameter(100 * p)}%. Przedstawiono średnie dla wariantu „{v.name}”. P90 jest empirycznym kwantylem rzędu 0,90 sumy opóźnień. Zmiana oznacza dopuszczenie korekty kolejności. Znak + oznacza przynależność do zbioru Pareto."
        )
        table(
            "Tabela 3. Wyniki na wspólnych kalendarzach",
            [
                "Metoda",
                "Zmiana",
                "STO [min]",
                "P90 [min]",
                "K [j.p.]",
                "W [kg]",
                "L [kg]",
                "Pareto",
            ],
            [
                [
                    label(r["method"]),
                    "tak" if r["adaptive"] else "nie",
                    num(r["sto"]),
                    num(r["p90"]),
                    num(r["cost"]),
                    num(r["waste"]),
                    num(r["loss"]),
                    "+" if r["pareto"] else "–",
                ]
                for r in groups[(focus["variant"], p)]
            ],
            [90, 50, 57, 57, 52, 49, 49, 43],
        )
        h("3.1 Wrażliwość średniej sumy opóźnień")
        series = sorted(
            [r for r in rows if all(r[x] == focus[x] for x in ("variant", "method", "adaptive"))],
            key=lambda r: r["probability"],
        )
        if len(series) > 1:
            para(
                f"Dla metody {label(focus['method'])} zmiana p z {parameter(series[0]['probability'] * 100)}% do {parameter(series[-1]['probability'] * 100)}% daje różnicę średniej STO równą {num(series[-1]['sto'] - series[0]['sto'])} min. Każdy punkt odpowiada tej samej kolejności początkowej."
            )
        else:
            para(
                "Zbadano jeden poziom ryzyka. Do oceny wrażliwości potrzeba przynajmniej dwóch poziomów."
            )
        table(
            "Tabela 4. Wrażliwość wybranego planu",
            ["p [%]", "STO [min]", "P90 [min]", "K [j.p.]", "W [kg]", "Koniec [min]"],
            [
                [
                    parameter(r["probability"] * 100),
                    *(num(r[k]) for k in ("sto", "p90", "cost", "waste", "end")),
                ]
                for r in series
            ],
            [45, 65, 65, 65, 65, 80],
        )
        if focus["ci95"] is not None:
            para(
                f"Dla p = {parameter(p * 100)}% średnia STO wynosi {num(focus['sto'])} min. Przybliżony błąd oszacowania średniej przy poziomie ufności 95% wynosi ±{num(focus['ci95'])} min (1,96 s / √n).",
                10.6,
            )
        if cfg.adaptive:
            adaptive = next(
                r
                for r in groups[(focus["variant"], p)]
                if r["method"] == focus["method"] and r["adaptive"]
            )
            better, worse = adaptive["better"], adaptive["worse"]
            margin = adaptive["paired_ci"]
            delta = adaptive["paired_sto"]
            para(
                f"Przeplanowanie obniżyło STO w {better} próbach i zwiększyło je w {worse}. W pozostałych {cfg.trials - better - worse} próbach STO było takie samo. Średnia różnica względem stałej kolejności wyniosła {num(delta)} min."
                + (
                    f" Przybliżony przedział ufności 95% dla średniej różnicy w parach wynosi od {num(delta - margin)} do {num(delta + margin)} min."
                    if margin is not None
                    else ""
                ),
                10.6,
            )
        paper.page()
        h("4 Przebieg pojedynczej realizacji")
        para(
            f"Próba {trial}, metoda {label(focus['method'])}, wariant „{v.name}”, p = {parameter(p * 100)}%. "
            + (
                "Dopuszczono przeplanowanie."
                if focus["adaptive"]
                else "Zachowano kolejność bazową."
            )
        )
        para("Kolejność początkowa — " + ", ".join(focus["order"]) + ".")
        para("Kolejność wykonania — " + ", ".join(plan["order"]) + ".")
        paper.space(275)
        ax = paper.fig.add_axes([0.16, 1 - (paper.y + 170) / 842, 0.71, 162 / 842])
        draw_gantt(ax, plan, study.machines)
        paper.y += 255
        para("Rys. 1. Przebieg operacji z uwzględnieniem przestojów.", 10.3, center=True)
        if any(e[1] == "D" for e in plan["events"]):
            para(
                "Linia kropkowana wskazuje planowany termin przyjęcia, przerywana oznacza faktyczną dostawę.",
                10.2,
            )
        for line in notes(plan):
            para(line, 10.4)
        if cfg.adaptive:
            runs = [
                realization(study, focus["variant"], focus["method"], a, trial, p)
                for a in (False, True)
            ]
            para("Porównanie na tym samym kalendarzu", 11, True)
            for kind, r in zip(("Stała kolejność", "Przeplanowanie"), runs, strict=True):
                para(
                    f"{kind} — STO {num(r['sto'])} min, koszt {num(r['cost'])} j.p., odpad {num(r['waste'])} kg.",
                    10.6,
                )
        para(
            f"STO wynosi {num(plan['sto'])} min. Koszt obejmuje kary {num(plan['penalty'])} j.p., zakup {num(v.price)} j.p. i stratę materiału o wartości {num(plan['loss'] * cfg.price_kg)} j.p. Razem otrzymano {num(plan['cost'])} j.p. Odpad wynosi {num(plan['waste'])} kg, w tym {num(plan['loss'])} kg z powodu przerwania obróbki."
        )
        paper.page()
        h("5 Dane do odtworzenia badania")
        para(
            "Dostawy rozpatrzono po rezerwacji dostępnego zapasu. Koszt dodatkowych dostaw dotyczy wykorzystanej ilości. Każdej partii przypisano jeden wspólny termin w danej próbie."
        )
        table(
            "Tabela 5. Warianty zaopatrzenia i zakres realizacji",
            ["Wariant", "Zakup [j.p.]", "Poza planem", "Gotowość zleceń [min]"],
            [
                [
                    opt.name,
                    num(opt.price),
                    ", ".join(opt.blocked) or "—",
                    ", ".join(f"{j.job_id} ({parameter(j.components_ready_h)})" for j in opt.jobs),
                ]
                for opt in study.variants
            ],
            [90, 69, 85, 200],
        )
        lots = []
        for opt in study.variants:
            for j in opt.jobs:
                for item in json.loads(j.component_record_json or "{}").get("reservations", []):
                    if item["available_at_min"] > 0:
                        lots.append(
                            [
                                opt.name,
                                j.job_id,
                                item["lot_id"],
                                parameter(item["quantity"]),
                                num(item["available_at_min"]),
                                num(100 * item.get("delay_probability", 0)),
                                num(item.get("delay_min", 0)),
                            ]
                        )
        if lots:
            table(
                "Tabela 6. Rezerwacje przyszłych dostaw",
                ["Wariant", "Zlec.", "Partia", "Ilość", "Czas [min]", "Ryzyko [%]", "Zwłoka [min]"],
                lots,
                [88, 45, 77, 47, 63, 63, 67],
            )
        transitions = sorted(
            {(source, j.product_code, m, d) for j in v.jobs for source, m, d in j.setup_transitions}
        )
        if transitions:
            para("Czasy przezbrojeń w minutach dla wskazanych par produktów", 11, True)
            para(
                ", ".join(f"{a} → {b} (M{k}) = {parameter(t)}" for a, b, k, t in transitions) + "."
            )
        para("Kolejności początkowe w wybranym wariancie", 11, True)
        for m in methods:
            para(f"{label(m)} — " + ", ".join(v.plans[m]) + ".", 10.5)
        para(
            "Pliki wejściowe — "
            + ", ".join(name for name, val in study.inputs.items() if val)
            + ".",
            10.4,
        )
        figure = _tree_pages(paper, study, rows, focus)
        figure = _delivery_pages(paper, study, rows, focus, figure)
        _case_pages(paper, study, rows, focus, trial, figure)
        _conclusions(paper, study, rows, focus)
        pdf.savefig(paper.fig)


def case_numbers(study, rows, focus, trial):
    """Select observed cases only. Extremes use all paired trials, event types a bounded sample."""
    i, m, p = focus["variant"], focus["method"], focus["probability"]
    cases = {trial: "Próba wskazana w oknie badania"}
    if study.config.adaptive:
        paired = next(
            r
            for r in rows
            if r["variant"] == i and r["method"] == m and r["probability"] == p and r["adaptive"]
        )
        for key, title in (
            ("improvement_trial", "Największy spadek STO po przeplanowaniu"),
            ("deterioration_trial", "Największy wzrost STO po przeplanowaniu"),
        ):
            if paired.get(key):
                cases.setdefault(paired[key], title)
    candidates = {}
    for n in range(1, min(100, study.config.trials) + 1):
        events = draw(study, study.variants[i], n, p)
        kinds = {e[1] for e in events}
        category = (
            "Bez zakłóceń"
            if not kinds
            else "Opóźnienie dostawy bez awarii"
            if kinds == {"D"}
            else "Postój maszyny bez opóźnienia dostawy"
            if kinds == {"M"}
            else "Opóźnienie dostawy i awaria w jednej próbie"
        )
        candidates.setdefault(category, n)
    for title, n in candidates.items():
        cases.setdefault(n, title)
    cases.setdefault(focus["peak_trial"], "Największa suma opóźnień w wybranej serii")
    return cases


def _tree_pages(paper, study, rows, focus):
    from AOA.gui.study_trees import draw_blocks, draw_methods, search_views

    v = study.variants[focus["variant"]]
    p = focus["probability"]
    paper.page()
    paper.heading("6 Porównanie kolejności początkowych")
    paper.paragraph(
        f"Wariant „{v.name}”. Metody o takim samym planie początkowym prowadzą do jednego liścia. Wspólna część gałęzi oznacza ten sam początek kolejki. Oznaczenia P odnoszą się do wierszy tabeli pod rysunkiem."
    )
    groups = defaultdict(list)
    for method, order in sorted(v.plans.items()):
        groups[tuple(order)].append(method)
    codes = {order: f"P{k}" for k, order in enumerate(sorted(groups), 1)}
    height = max(85, 33 * len(codes))
    ax = paper.fig.add_axes([0.12, 1 - (paper.y + height) / 842, 0.76, height / 842])
    draw_methods(ax, codes)
    paper.y += height + 6
    paper.paragraph("Rys. 2. Drzewo planów przed wystąpieniem zakłóceń.", 10.3, center=True)
    by_method = {
        r["method"]: r
        for r in rows
        if r["variant"] == focus["variant"] and r["probability"] == p and not r["adaptive"]
    }
    paper.table(
        "Zestawienie planów przy stałej kolejności i p = " + parameter(100 * p) + "%",
        ["Plan", "Metody", "Śr. STO [min]", "Śr. K [j.p.]", "Śr. W [kg]"],
        [
            [
                code,
                ", ".join(map(label, groups[order])),
                *(num(by_method[groups[order][0]][k]) for k in ("sto", "cost", "waste")),
            ]
            for order, code in codes.items()
        ],
        [38, 176, 74, 73, 71],
    )
    paper.paragraph(
        "Różne metody mogą wskazać tę samą kolejność. Przy tych samych rezerwacjach, kalendarzu i regule reakcji ich wyniki są wtedy identyczne. Powtórzenie planu nie zwiększa liczby niezależnych prób.",
        10.8,
    )
    if len(study.variants) > 1:
        same = [r for r in rows if r["method"] == focus["method"] and r["probability"] == p]
        paper.table(
            "Porównanie zaopatrzenia dla metody " + label(focus["method"]),
            ["Wariant", "Zlecenia", "Korekta", "Śr. STO [min]", "Śr. K [j.p.]", "Śr. W [kg]"],
            [
                [
                    r["supplier"],
                    str(r["coverage"]),
                    "tak" if r["adaptive"] else "nie",
                    *(num(r[k]) for k in ("sto", "cost", "waste")),
                ]
                for r in same
            ],
            [103, 54, 49, 73, 68, 70],
        )
        if any(r["blocked"] for r in same):
            paper.paragraph(
                "Warianty częściowe pokazano informacyjnie. Porównanie dotyczy tylko tych samych zbiorów zamówień.",
                10.4,
            )

    figure = 2
    for index, view in enumerate(search_views(study, focus), 1):
        paper.page()
        nodes = view.nodes
        method = label(view.method)
        result = view.result
        figure += 1
        paper.heading(f"6.{index} Drzewo {method} dla wariantu „{view.variant}”")
        direction = "od końca" if nodes[0].article_lines else "od początku"
        metric = "koszt kar w j.p." if study.config.objective == "cost" else "STO w minutach"
        paper.paragraph(
            f"Kolejność buduje się {direction}. W bloku podano numer i wybrane zlecenie. Kryterium F oznacza {metric}. LB oznacza dolną granicę, S wartość częściową. Wyróżniona ścieżka prowadzi do planu przyjętego przed symulacją.",
            10.8,
        )
        if any(n.status == "odrzucony" for n in nodes):
            paper.paragraph(
                "Znak × oznacza odcięcie gałęzi w wyniku ograniczenia lub dominacji.", 10.3
            )
        ax = paper.fig.add_axes([0.11, 1 - (paper.y + 390) / 842, 0.78, 390 / 842])
        draw_blocks(ax, nodes)
        paper.y += 396
        paper.paragraph(
            f"Rys. {figure}. Drzewo rozwiązań {method}. Liczba pokazanych bloków wynosi {len(nodes)}.",
            10.3,
            center=True,
        )
        if view.limited:
            paper.paragraph(
                "Dla czytelności wybrano część bloków, zachowując ścieżkę rozwiązania.", 10.4
            )
        if view.method == "MOST":
            initial = " → ".join(result["initial_order"])
            unit = "j.p." if study.config.objective == "cost" else "min"
            paper.paragraph(
                f"Pierwszy pełny plan {initial} dał F = {num(result['initial_objective'])} {unit}.",
                10.7,
            )
        paper.paragraph(
            "Plan przyjęty do symulacji — " + " → ".join(result["scheduled_order"]) + ".",
            10.9,
            True,
        )
        paper.paragraph(
            f"STO wynosi {num(result['sto'])} min, a suma kar {num(result['total_tardiness_cost'])} j.p. Koszt zakupu i straty awaryjne rozliczono oddzielnie. Drzewo odtworzono dla zapisanych danych i sprawdzono zgodność kolejności z badaniem.",
            10.7,
        )
        cuts = [n.node_id + " (" + ", ".join(n.cut_orders) + ")" for n in nodes if n.cut_orders]
        if cuts:
            paper.paragraph(
                "Zlecenia odcięte w poszczególnych blokach — " + ", ".join(cuts) + ".", 10.4
            )
    return figure


def _case_pages(paper, study, rows, focus, trial, figure):
    cases = case_numbers(study, rows, focus, trial)
    v = study.variants[focus["variant"]]
    p = focus["probability"]
    m = focus["method"]
    jobs = {j.job_id: j for j in v.jobs}
    paper.page()
    paper.heading("7 Skutki zakłóceń dla poszczególnych zleceń")
    paper.paragraph(
        f"Metoda {label(m)}, wariant „{v.name}”, p = {parameter(p * 100)}%. Dla każdego zlecenia odczytano zakończenie na M{study.machines}. W tabelach C oznacza chwilę zakończenia, d termin, T opóźnienie, a L stratę materiału przy awarii."
    )
    paper.paragraph(
        "Oprócz wybranej próby uwzględniono skrajne wyniki serii oraz pierwsze wystąpienia różnych rodzajów zdarzeń wśród maksymalnie 100 początkowych prób. Powtarzające się numery pominięto. Dobór służy wyjaśnieniu przebiegu produkcji. Średnie i kwantyle obliczono z całej serii.",
        10.6,
    )
    for index, (n, title) in enumerate(cases.items(), 1):
        if index > 1:
            paper.page()
        paper.heading(f"7.{index} {title} (próba {n})")
        runs = [
            realization(study, focus["variant"], m, a, n, p)
            for a in ([False, True] if study.config.adaptive else [False])
        ]
        plan = runs[int(focus["adaptive"])]
        if index > 1:
            figure += 1
            ax = paper.fig.add_axes([0.16, 1 - (paper.y + 155) / 842, 0.71, 144 / 842])
            draw_gantt(ax, plan, study.machines)
            paper.y += 232
            paper.paragraph(
                f"Rys. {figure}. Przebieg próby {n} "
                + ("z dopuszczoną korektą." if plan["adaptive"] else "przy stałej kolejności."),
                10.3,
                center=True,
            )
            for s in notes(plan):
                paper.paragraph(s, 10.4)
        order = plan["order"]
        paper.paragraph(
            ("Z dopuszczoną korektą" if plan["adaptive"] else "Stała kolejność")
            + " — "
            + " → ".join(order)
            + ".",
            10.8,
            True,
        )
        body = []
        for name in order:
            j = jobs[name]
            steps = [s for s in plan["steps"] if s["job"] == name]
            c = steps[-1]["end"]
            body.append(
                [
                    name,
                    *(
                        num(x)
                        for x in (
                            plan["first"][name],
                            c,
                            j.deadline,
                            max(0, c - j.deadline),
                            job_penalty(j).charge(c, j.deadline),
                            sum(s["loss"] for s in steps),
                        )
                    ),
                ]
            )
        paper.table(
            f"Rozliczenie próby {n}. Czasy w minutach",
            ["Zlec.", "Start M1", "C", "d", "T", "Kara [j.p.]", "L [kg]"],
            body,
            [50, 65, 58, 58, 57, 79, 62],
        )
        paper.paragraph(
            f"Suma kar wynosi {num(plan['penalty'])} j.p. Po doliczeniu zakupu ({num(v.price)} j.p.) i kosztu straty ({num(plan['loss'] * study.config.price_kg)} j.p.) otrzymano {num(plan['cost'])} j.p. Łączny odpad wynosi {num(plan['waste'])} kg.",
            10.7,
        )
        if len(runs) == 2:
            a, b = runs
            paper.paragraph(
                f"Przy stałej kolejności STO wyniosło {num(a['sto'])} min, a przy dopuszczeniu korekty {num(b['sto'])} min. Różnica kosztu po dopuszczeniu korekty wynosi {num(b['cost'] - a['cost'])} j.p.",
                10.7,
            )
            if not b["changes"]:
                paper.paragraph("Reguła przeplanowania zachowała pierwotną kolejność.", 10.5)
            elif b["sto"] > a["sto"] + 1e-9:
                paper.paragraph(
                    "Suma opóźnień wzrosła. Decyzję podejmowano na podstawie znanych w danej chwili zdarzeń i przyjętego kryterium planowania.",
                    10.5,
                )
        if index == 1:
            paper.paragraph(
                "Przebieg tej próby przedstawia rys. 1. Start M1 obejmuje rozpoczęcie przygotowania stanowiska, jeżeli było wymagane.",
                10.5,
            )
            if len(runs) == 2 and runs[1]["changes"]:
                terminal = [
                    {s["job"]: s["end"] for s in r["steps"] if s["machine"] == study.machines}
                    for r in runs
                ]
                changes = []
                for name in order:
                    c1, c2 = (d[name] for d in terminal)
                    j = jobs[name]
                    dt = max(0, c2 - j.deadline) - max(0, c1 - j.deadline)
                    dk = job_penalty(j).charge(c2, j.deadline) - job_penalty(j).charge(
                        c1, j.deadline
                    )
                    changes.append([name, num(c1), num(c2), num(dt), num(dk)])
                paper.table(
                    "Skutek korekty względem stałego planu w tej samej próbie",
                    [
                        "Zlecenie",
                        "C bez korekty",
                        "C po korekcie",
                        "Zmiana T [min]",
                        "Zmiana kary [j.p.]",
                    ],
                    changes,
                    [58, 87, 87, 95, 107],
                )
                paper.paragraph(
                    "Wartości ujemne oznaczają wcześniejsze wykonanie w części objętej opóźnieniem lub obniżenie kary. Zmiana kary nie obejmuje kosztu materiału.",
                    10.5,
                )


def _delivery_pages(paper, study, rows, focus, figure):
    from AOA.gui.study_trees import delivery_branches, draw_deliveries

    method = focus["method"]
    group = [(i, v) for i, v in enumerate(study.variants) if sorted(v.blocked) == focus["blocked"]]
    sections = []
    for i, v in sorted(group, key=lambda iv: iv[0] != focus["variant"]):
        cases = delivery_branches(v, study.config, method)
        if cases:
            sections.append((i, v, cases))
        if len(sections) == 3:
            break
    if not sections:
        return figure
    paper.page()
    paper.heading("6." + str(figure - 1) + " Ryzyko dostaw bez awarii maszyn")
    paper.paragraph(
        f"Metoda {label(method)}. W każdym węźle podano partię i rzeczywistą chwilę dostawy. Wspólna partia dociera jednocześnie do wszystkich odbiorców. Opóźnienia różnych partii są niezależne. P oznacza prawdopodobieństwo całej ścieżki. Wyniki w liściach przedstawiają STO w minutach."
    )
    paper.equation(
        r"$\mathrm{E}(\mathrm{STO})=\sum_{s} P(s)\,\mathrm{STO}(s),\qquad \sum_s P(s)=1$", 4
    )
    paper.paragraph(
        "Wartość oczekiwaną obliczono ze wszystkich możliwych terminów dostaw. Wyniki MC oznaczają średnie z symulacji przy p = 0%."
        if 0 in study.config.probabilities
        else "Wartość oczekiwaną obliczono ze wszystkich możliwych terminów dostaw. Ten dodatkowy rachunek pomija awarie.",
        10.6,
    )
    expectations = []
    for idx, v, cases in sections:
        height = 30 * len(cases) + 24
        figure += 1
        paper.space(height + 105)
        paper.paragraph("Wariant „" + v.name + "”", 11.4, True)
        draw_deliveries(
            paper.fig.add_axes([0.12, 1 - (paper.y + height) / 842, 0.77, height / 842]), cases
        )
        paper.y += height + 4
        paper.paragraph(
            f"Rys. {figure}. Terminy dostaw i sumy opóźnień dla wariantu „{v.name}”.",
            10.3,
            center=True,
        )
        for a in range(len(cases[0][2])):
            expected = sum(prob * values[a] for _, prob, values in cases)
            if a == 0:
                expectations.append([v.name, expected])
            else:
                expectations[-1].append(expected)
            observed = next(
                (
                    r
                    for r in rows
                    if r["variant"] == idx
                    and r["method"] == method
                    and r["probability"] == 0
                    and r["adaptive"] == bool(a)
                ),
                None,
            )
            name = "Po dopuszczeniu korekty" if a else "Przy stałej kolejności"
            paper.paragraph(
                f"{name} E(STO) = {num(expected)} min"
                + (f", a średnia MC wynosi {num(observed['sto'])} min." if observed else "."),
                10.7,
            )
    if study.config.adaptive and len(expectations) > 1:
        before = min(expectations, key=lambda item: item[1])
        after = min(expectations, key=lambda item: item[2])
        if before[1] < after[1] and after[2] < before[2]:
            paper.paragraph(
                f"Zmiana reguły odwraca kolejność wariantów. Przy stałym planie wariant „{before[0]}” skraca oczekiwaną sumę opóźnień o {num(after[1] - before[1])} min względem wariantu „{after[0]}”. Po dopuszczeniu korekty przewagę {num(before[2] - after[2])} min uzyskuje wariant „{after[0]}”."
            )
    return figure


def _conclusions(paper, study, rows, focus):
    paper.page()
    paper.heading("8 Wnioski z porównania")
    p = focus["probability"]
    eligible = [r for r in rows if r["probability"] == p and r["selected"]]
    paper.paragraph(
        f"Przy p = {parameter(p * 100)}% zastosowano wagi "
        + ", ".join(map(parameter, study.config.weights))
        + " dla średnich STO, kosztu i odpadu. W kolejnych wierszach porównano wybrany kompromis z najlepszymi wartościami pojedynczych kryteriów w tej samej grupie zamówień."
    )
    for winner in eligible:
        group = [r for r in rows if r["probability"] == p and r["blocked"] == winner["blocked"]]
        minima = [min(group, key=lambda r: (r[k], r["score"])) for k in ("sto", "cost", "waste")]
        if winner["blocked"]:
            paper.paragraph("Poza planem pozostają " + ", ".join(winner["blocked"]) + ".", 10.7)
        paper.table(
            "Porównanie średnich wyników przy identycznym zbiorze zleceń",
            ["Kryterium", "Wariant", "Metoda", "Korekta", "STO [min]", "K [j.p.]", "W [kg]"],
            [
                [
                    key,
                    r["supplier"],
                    label(r["method"]),
                    "tak" if r["adaptive"] else "nie",
                    *(num(r[k]) for k in ("sto", "cost", "waste")),
                ]
                for key, r in zip(
                    ("Kompromis", "Min. STO", "Min. koszt", "Min. odpad"),
                    (winner, *minima),
                    strict=True,
                )
            ],
            [68, 83, 80, 48, 54, 51, 50],
        )
        paper.paragraph(
            f"W porównaniu z osobnymi minimami wybrany plan zwiększa średnie STO o {num(winner['sto'] - minima[0]['sto'])} min, koszt o {num(winner['cost'] - minima[1]['cost'])} j.p. i odpad o {num(winner['waste'] - minima[2]['waste'])} kg. W przypadku remisu w tabeli podano jednego reprezentanta.",
            10.9,
        )
    if study.config.adaptive:
        paper.heading("8.1 Ocena przeplanowania")
        pairs = sorted(
            [
                r
                for r in rows
                if r["variant"] == focus["variant"]
                and r["method"] == focus["method"]
                and r["adaptive"]
            ],
            key=lambda r: r["probability"],
        )
        paper.paragraph(
            f"Metoda {label(focus['method'])}, wariant „{focus['supplier']}”. Od STO przy dopuszczeniu korekty odjęto STO dla stałej kolejności w tej samej próbie. Wartość ujemna oznacza poprawę."
        )
        paper.table(
            "Zmiana STO na tych samych kalendarzach",
            ["p [%]", "Spadek", "Bez zmian", "Wzrost", "Śr. różnica [min]", "Przedział 95% [min]"],
            [
                [
                    parameter(r["probability"] * 100),
                    r["better"],
                    study.config.trials - r["better"] - r["worse"],
                    r["worse"],
                    num(r["paired_sto"]),
                    "—"
                    if r["paired_ci"] is None
                    else f"{num(r['paired_sto'] - r['paired_ci'])} do {num(r['paired_sto'] + r['paired_ci'])}",
                ]
                for r in pairs
            ],
            [45, 52, 68, 56, 86, 109],
        )
        row = next(r for r in pairs if r["probability"] == p)
        if row["paired_ci"] is None:
            paper.paragraph("Jedna próba nie wystarcza do wyznaczenia przedziału ufności.")
        elif row["paired_ci"] == 0:
            paper.paragraph(
                "Przy wybranym p różnice w próbie są stałe. Zerowy rozrzut w tej serii nie wyklucza innych przebiegów przy innym ziarnie."
            )
        elif abs(row["paired_sto"]) <= row["paired_ci"]:
            paper.paragraph(
                "Dla wybranego p przybliżony przedział obejmuje zero. Na podstawie tej serii nie można wskazać jednoznacznego kierunku zmiany średniej sumy opóźnień."
            )
        else:
            change = "spadek" if row["paired_sto"] < 0 else "wzrost"
            paper.paragraph(
                f"Dla wybranego p przedział leży po jednej stronie zera i wskazuje na {change} średniej sumy opóźnień w badanym modelu."
            )
    paper.paragraph(
        "Wyniki odnoszą się do zadanych rozkładów zakłóceń, parametrów materiałowych i badanego zbioru planów. Przeniesienie wniosków na rzeczywistą linię wymaga kalibracji tych parametrów na danych produkcyjnych.",
        10.6,
    )
