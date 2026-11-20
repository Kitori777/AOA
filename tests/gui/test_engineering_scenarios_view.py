from __future__ import annotations

import csv
from types import SimpleNamespace
from typing import cast

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg

from AOA.core.engineering_scenarios import (
    EngineeringScenario,
    ScenarioEvent,
    compare_engineering_scenario,
)
from AOA.core.flowshop import FlowShopJob
from AOA.gui.engineering_scenarios import (
    EngineeringScenariosWindow,
    build_method_leader_figure,
    build_scenario_figure,
    build_scenario_suite_figure,
)


def comparison(value=10):
    jobs = [
        FlowShopJob("a", 1, 10, machine_times=(1,), sheet_area_pct=50),
        FlowShopJob("b", 2, 10, machine_times=(2,), sheet_area_pct=40),
    ]
    return compare_engineering_scenario(
        jobs,
        EngineeringScenario("Błąd maszyny", (ScenarioEvent("sheet_loss", "*", value),)),
        method="MOPT",
        objective="waste",
    )


def test_gantts_use_common_scale_colors_and_keep_three_distinct_stages():
    result = comparison()
    figure = build_scenario_figure(result)
    FigureCanvasAgg(figure).draw()
    axes = figure.axes[:3]
    assert len({axis.get_xlim() for axis in axes}) == 1
    assert [patch.get_facecolor() for patch in axes[0].patches] == [
        patch.get_facecolor() for patch in axes[1].patches
    ]
    assert "Plan bazowy" in axes[0].get_title()
    assert "stara kolejność" in axes[1].get_title()
    assert "nowy plan" in axes[2].get_title()
    build_scenario_figure(result, figure=figure)
    assert len(figure.axes) == 4 and len(figure.legends) == 1


def test_sensitivity_joins_only_controlled_parameter_values():
    rows = [dict(status="OK", comparison=comparison(value)) for value in (0, 5, 10)]
    figure = build_scenario_suite_figure(rows)
    FigureCanvasAgg(figure).draw()
    assert figure.axes[0].lines[0].get_linestyle() == "-"
    assert np.asarray(figure.axes[0].lines[0].get_xdata()).tolist() == [0, 5, 10]
    rows[1]["comparison"] = compare_engineering_scenario(
        rows[1]["comparison"].input_jobs,
        EngineeringScenario("Termin", (ScenarioEvent("deadline_shift", "a", 10),)),
    )
    figure = build_scenario_suite_figure(rows)
    assert figure.axes[0].lines[0].get_linestyle() == "None"


def test_csv_is_polish_excel_friendly_and_does_not_execute_text_as_formula(tmp_path):
    path = tmp_path / "wyniki.csv"
    EngineeringScenariosWindow._csv(
        path, [{"liczba": -2.5, "przyczyna": "=1+1", "zlecenie": " @SUM(A1)"}]
    )
    with path.open(encoding="utf-8-sig", newline="") as handle:
        row = next(csv.DictReader(handle, delimiter=";"))
    assert row == {"liczba": "-2,5", "przyczyna": "'=1+1", "zlecenie": "' @SUM(A1)"}


def test_failed_export_leaves_no_partial_bundle(tmp_path, monkeypatch):
    import AOA.gui.engineering_scenarios as module

    state: list[str] = []
    harness = SimpleNamespace(
        future=None,
        comparison=comparison(),
        suite_rows=[],
        figure=object(),
        result_text=SimpleNamespace(get=lambda *args: "Opis"),
        status_var=SimpleNamespace(set=state.append),
        _csv=EngineeringScenariosWindow._csv,
    )
    monkeypatch.setattr(module.filedialog, "askdirectory", lambda **kwargs: str(tmp_path))
    monkeypatch.setattr(
        module.Figure,
        "savefig",
        lambda *args, **kwargs: (_ for _ in ()).throw(OSError("Brak miejsca")),
    )
    EngineeringScenariosWindow.export_bundle(cast(EngineeringScenariosWindow, harness))
    assert not list(tmp_path.iterdir())
    assert "Brak miejsca" in state[-1]


def test_no_results_export_is_a_noop():
    harness = SimpleNamespace(future=None, comparison=None, suite_rows=[])
    EngineeringScenariosWindow.export_bundle(cast(EngineeringScenariosWindow, harness))


def test_leader_chart_has_distinct_method_curves_and_a_reference():
    from AOA.core.engineering_scenarios import (
        compare_methods_over_values,
        load_scenario_component_case,
    )
    from AOA.core.esm_project import load_esm_jobs

    path = "data/esm/what_if/04_leaders/whatif_leaders.csv"
    jobs = load_esm_jobs(path)
    result = compare_methods_over_values(
        jobs,
        ScenarioEvent("rate_factor", "Z1", 1),
        (0.25, 1, 4),
        methods=("MT", "MO"),
        component_case=load_scenario_component_case(path, jobs),
        objective="cost",
    )
    figure = build_method_leader_figure(result)
    FigureCanvasAgg(figure).draw()
    curves = figure.axes[0].lines
    assert len(curves) == 3
    assert [np.asarray(line.get_ydata()).tolist() for line in curves[:2]] == [
        [11, 14, 26],
        [7.25, 14, 41],
    ]
    assert curves[2].get_linestyle() == "--"
    build_method_leader_figure(result, figure=figure)
    assert len(figure.axes) == 4 and len(figure.legends) == 1
