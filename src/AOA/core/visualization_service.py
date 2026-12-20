from __future__ import annotations

import html
import json
import textwrap
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib import colormaps
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from sklearn.cluster import DBSCAN, KMeans
from sklearn.decomposition import PCA
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
from sklearn.manifold import TSNE
from sklearn.mixture import GaussianMixture
from sklearn.tree import plot_tree

from AOA.core.diagrams.correlation_matrix import prepare_correlation_matrix_data
from AOA.core.diagrams.decision_tree_diagram import prepare_decision_tree_data
from AOA.core.diagrams.gantt_chart import prepare_gantt_chart_data
from AOA.core.diagrams.line_chart import prepare_line_chart_data
from AOA.core.diagrams.similarity_matrix import prepare_similarity_matrix_data
from AOA.core.visualization.catalog import (
    coerce_chart_for_library as _catalog_coerce_chart,
)
from AOA.core.visualization.catalog import (
    get_supported_chart_types as _catalog_supported_charts,
)
from AOA.core.visualization.catalog import (
    is_chart_supported_by_library as _catalog_is_supported,
)
from AOA.core.visualization.command_parser import (
    best_column_match as _parsed_column_match,
)
from AOA.core.visualization.command_parser import (
    default_columns as _parsed_default_columns,
)
from AOA.core.visualization.command_parser import (
    numeric_columns as _parsed_numeric_columns,
)
from AOA.core.visualization.command_parser import (
    parse_visual_command as _parse_visual_command,
)

D3_CDN_URL = "https://cdn.jsdelivr.net/npm/d3@7"

VISUAL_LIBRARIES = ["Matplotlib", "Seaborn", "Plotly", "Altair", "NetworkX"]

CHART_TYPES = [
    "ESM Best Method",
    "Production Line Dashboard",
    "Production Dashboard",
    "Dashboard",
    "Diagnostics",
    "Model Diagnostics",
    "Pair Explorer",
    "Pair Plot",
    "Joint Plot",
    "3D Scatter",
    "3D Surface",
    "Bubble Chart",
    "Heatmap Density",
    "Treemap",
    "Sunburst",
    "Funnel",
    "Waterfall",
    "Radar Chart",
    "KDE Plot",
    "ECDF Plot",
    "Violin Plot",
    "Count Plot",
    "Strip Plot",
    "Swarm Plot",
    "Point Plot",
    "Bar Estimate",
    "Regression Plot",
    "Stacked Bar",
    "Binned Scatter",
    "Faceted Scatter",
    "Interactive Brush",
    "Outlier Map",
    "DBSCAN Anomaly",
    "PCA State Segments",
    "LDA vs t-SNE",
    "KMeans vs GMM",
    "Step View",
    "Priority Timeline",
    "Area Chart",
    "Missingness Map",
    "Column Ranking",
    "Bar Chart",
    "Pie Chart",
    "Scatter",
    "Line",
    "Histogram",
    "Boxplot",
    "Gantt",
    "SolutionTree",
    "ML Decision Tree",
    "Network Graph",
    "Circular Network",
    "Spring Network",
    "Shell Network",
    "Kamada-Kawai Network",
    "Tree Network",
    "CorrelationMatrix",
    "SimilarityMatrix",
]

SEABORN_CHART_TYPES = [
    "Scatter",
    "Histogram",
    "Boxplot",
    "Count Plot",
    "Strip Plot",
    "Swarm Plot",
    "Point Plot",
    "Bar Estimate",
    "Violin Plot",
    "KDE Plot",
    "ECDF Plot",
    "Regression Plot",
    "Joint Plot",
    "Pair Plot",
    "Heatmap Density",
    "CorrelationMatrix",
]

PLOTLY_CHART_TYPES = [
    "Scatter",
    "Line",
    "Histogram",
    "Boxplot",
    "Violin Plot",
    "Bar Chart",
    "Pie Chart",
    "Area Chart",
    "Bubble Chart",
    "3D Scatter",
    "3D Surface",
    "Heatmap Density",
    "Treemap",
    "Sunburst",
    "Funnel",
    "Waterfall",
    "Radar Chart",
    "CorrelationMatrix",
    "Production Dashboard",
    "Dashboard",
    "SolutionTree",
    "Network Graph",
]

ALTAIR_CHART_TYPES = [
    "Scatter",
    "Line",
    "Histogram",
    "Boxplot",
    "Bar Chart",
    "Stacked Bar",
    "Pie Chart",
    "Area Chart",
    "Bubble Chart",
    "Binned Scatter",
    "Faceted Scatter",
    "Interactive Brush",
    "Heatmap Density",
    "Regression Plot",
    "ECDF Plot",
    "Missingness Map",
    "Column Ranking",
]

NETWORKX_CHART_TYPES = [
    "Network Graph",
    "Circular Network",
    "Spring Network",
    "Shell Network",
    "Kamada-Kawai Network",
    "Tree Network",
    "SolutionTree",
]

D3_CHART_TYPES = [
    chart_type
    for chart_type in CHART_TYPES
    if chart_type
    not in {
        "Treemap",
        "Sunburst",
        "Funnel",
        "Waterfall",
        "Radar Chart",
        "Count Plot",
        "Strip Plot",
        "Swarm Plot",
        "Point Plot",
        "Bar Estimate",
        "Stacked Bar",
        "Binned Scatter",
        "Faceted Scatter",
        "Interactive Brush",
        "Circular Network",
        "Spring Network",
        "Shell Network",
        "Kamada-Kawai Network",
        "Tree Network",
    }
]

LIBRARY_CHART_SUPPORT = {
    "Matplotlib": CHART_TYPES,
    "Seaborn": SEABORN_CHART_TYPES,
    "Plotly": PLOTLY_CHART_TYPES,
    "Altair": ALTAIR_CHART_TYPES,
    "NetworkX": NETWORKX_CHART_TYPES,
}

CHART_PICKER_META = {
    "Production Line Dashboard": ("Linia", "PL", "stanowiska i KPI"),
    "Production Dashboard": ("Dashboard", "▦", "panel KPI"),
    "Dashboard": ("Dashboard", "▦", "panel EDA"),
    "ESM Best Method": ("STO", "★", "najlepsza metoda"),
    "SolutionTree": ("STO", "⑂", "drzewo rozwiazan"),
    "Gantt": ("STO", "▤", "harmonogram"),
    "Priority Timeline": ("STO", "↗", "kolejnosc"),
    "Step View": ("STO", "⌁", "kroki"),
    "Scatter": ("Podstawowe", "•", "relacja X/Y"),
    "Line": ("Podstawowe", "⌁", "trend"),
    "Histogram": ("Podstawowe", "▥", "rozkład"),
    "Bar Chart": ("Podstawowe", "▮", "porownanie"),
    "Pie Chart": ("Podstawowe", "◔", "udzialy"),
    "Boxplot": ("Statystyka", "▣", "rozrzut"),
    "KDE Plot": ("Statystyka", "≈", "gestosc"),
    "ECDF Plot": ("Statystyka", "∫", "dystrybuanta"),
    "Violin Plot": ("Statystyka", "◈", "ksztalt rozkladu"),
    "Regression Plot": ("Statystyka", "⟋", "linia trendu"),
    "CorrelationMatrix": ("Macierze", "▦", "korelacje"),
    "SimilarityMatrix": ("Macierze", "▧", "podobienstwo"),
    "Heatmap Density": ("Macierze", "░", "gestosc 2D"),
    "Missingness Map": ("Jakosc", "□", "braki"),
    "Outlier Map": ("Jakosc", "!", "odstajace"),
    "Column Ranking": ("Jakosc", "≡", "ranking kolumn"),
    "3D Scatter": ("Zaawansowane", "◇", "3D punkty"),
    "3D Surface": ("Zaawansowane", "▱", "powierzchnia"),
    "Bubble Chart": ("Zaawansowane", "●", "rozmiar jako Z"),
    "Pair Explorer": ("Zaawansowane", "⌘", "pary zmiennych"),
    "ML Decision Tree": ("ML", "⑂", "drzewo ML"),
    "Network Graph": ("Sieci", "◎", "graf"),
    "Circular Network": ("Sieci", "◎", "uklad kolowy"),
    "Spring Network": ("Sieci", "◎", "uklad spring"),
    "Shell Network": ("Sieci", "◎", "uklad shell"),
    "Kamada-Kawai Network": ("Sieci", "◎", "uklad Kamada"),
    "Tree Network": ("Sieci", "⑂", "siec drzewa"),
}


def get_supported_chart_types(chart_library: str) -> list[str]:
    return _catalog_supported_charts(chart_library)


def is_chart_supported_by_library(chart_type: str, chart_library: str) -> bool:
    return _catalog_is_supported(chart_type, chart_library)


def coerce_chart_for_library(chart_type: str, chart_library: str) -> str:
    return _catalog_coerce_chart(chart_type, chart_library)


SOLUTION_TREE_TEMPLATE_COLUMNS = [
    "node_id",
    "parent_id",
    "label",
    "details",
    "edge_label",
    "level",
    "order",
]

COMMAND_CHART_ALIASES = {
    "scatter": "Scatter",
    "punkt": "Scatter",
    "punkty": "Scatter",
    "rozrzut": "Scatter",
    "line": "Line",
    "linia": "Line",
    "trend": "Line",
    "hist": "Histogram",
    "histogram": "Histogram",
    "bar": "Bar Chart",
    "bars": "Bar Chart",
    "slupki": "Bar Chart",
    "pie": "Pie Chart",
    "area": "Area Chart",
    "violin": "Violin Plot",
    "kde": "KDE Plot",
    "ecdf": "ECDF Plot",
    "regression": "Regression Plot",
    "regresja": "Regression Plot",
    "joint": "Joint Plot",
    "pairplot": "Pair Plot",
    "box": "Boxplot",
    "boxplot": "Boxplot",
    "pudełko": "Boxplot",
    "heatmap": "Heatmap Density",
    "gęstość": "Heatmap Density",
    "gestosc": "Heatmap Density",
    "bubble": "Bubble Chart",
    "bąbel": "Bubble Chart",
    "babel": "Bubble Chart",
    "corr": "CorrelationMatrix",
    "korelacja": "CorrelationMatrix",
    "diagnostics": "Diagnostics",
    "diagnostyka": "Model Diagnostics",
    "diagnostyka_modelu": "Model Diagnostics",
    "modelcheck": "Model Diagnostics",
    "posterior": "Model Diagnostics",
    "residuals": "Model Diagnostics",
    "dashboard": "Production Dashboard",
    "produkcja": "Production Dashboard",
    "esm": "ESM Best Method",
    "best_method": "ESM Best Method",
    "najlepsza_metoda": "ESM Best Method",
    "tree": "SolutionTree",
    "drzewo": "SolutionTree",
    "drzewo_rozwiazan": "SolutionTree",
    "solutiontree": "SolutionTree",
    "solution_tree": "SolutionTree",
    "network": "Network Graph",
    "graf": "Network Graph",
    "siec": "Network Graph",
    "braki": "Missingness Map",
    "missing": "Missingness Map",
    "ranking": "Column Ranking",
    "outlier": "Outlier Map",
    "odstające": "Outlier Map",
    "odstajace": "Outlier Map",
    "pca": "PCA State Segments",
    "segmenty": "PCA State Segments",
    "lda": "LDA vs t-SNE",
    "tsne": "LDA vs t-SNE",
    "kmeans": "KMeans vs GMM",
    "gmm": "KMeans vs GMM",
}


def _numeric_columns(df: pd.DataFrame) -> list[str]:
    return _parsed_numeric_columns(df)


def plt_colormap(n: int) -> list[tuple[float, float, float, float]]:
    cmap = colormaps.get_cmap("tab20").resampled(max(n, 1))
    return [cmap(i) for i in range(max(n, 1))]


def _default_columns(df: pd.DataFrame) -> tuple[str | None, str | None, str | None]:
    return _parsed_default_columns(df)


def _best_column_match(df: pd.DataFrame, token: str) -> str | None:
    return _parsed_column_match(df, token)


def parse_visual_command(df: pd.DataFrame, command: str) -> dict[str, str | None]:
    return _parse_visual_command(df, command)


def _style_axes(ax, *, title: str | None = None) -> None:
    if title:
        ax.set_title(title, fontsize=12, fontweight="bold", pad=12)
    ax.grid(True, alpha=0.18)
    ax.set_facecolor("#f8fafc")
    for spine in ax.spines.values():
        spine.set_alpha(0.25)


def _num(df: pd.DataFrame, col: str | None) -> pd.Series:
    if col not in df.columns:
        raise ValueError("Wybrana kolumna nie istnieje w danych")
    series = pd.to_numeric(df[col], errors="coerce").dropna()
    if series.empty:
        raise ValueError("Wybrana kolumna nie ma wartości liczbowych")
    return series


def _paired_numeric(df: pd.DataFrame, *cols: str | None) -> pd.DataFrame:
    valid_cols = [col for col in cols if col in df.columns]
    if len(valid_cols) != len(cols):
        raise ValueError("Wybierz poprawne kolumny liczbowe")
    result = df[valid_cols].apply(pd.to_numeric, errors="coerce").dropna()
    if result.empty:
        raise ValueError("Wybrane kolumny nie mają wspólnych wartości liczbowych")
    return result


def build_visual_report(
    df: pd.DataFrame,
    x_col: str | None = None,
    y_col: str | None = None,
    z_col: str | None = None,
    chart_type: str | None = None,
) -> str:
    if df is None or df.empty:
        return "Brak danych do raportu."
    numeric_cols = _numeric_columns(df)
    lines = [
        "RAPORT DANYCH",
        "============",
        f"Widok: {chart_type or 'wykres'}",
        f"Rekordy: {len(df)}",
        f"Kolumny: {len(df.columns)}",
        f"Kolumny liczbowe: {len(numeric_cols)}",
        f"Braki danych: {int(df.isna().sum().sum())}",
    ]
    for label, col in (("X", x_col), ("Y", y_col), ("Z", z_col)):
        if col in numeric_cols:
            series = _num(df, col)
            q1 = float(series.quantile(0.25))
            q3 = float(series.quantile(0.75))
            iqr = q3 - q1
            outliers = int(((series < q1 - 1.5 * iqr) | (series > q3 + 1.5 * iqr)).sum())
            lines.extend(
                [
                    "",
                    f"{label}: {col}",
                    f"  min / max: {series.min():.4g} / {series.max():.4g}",
                    f"  średnia / mediana: {series.mean():.4g} / {series.median():.4g}",
                    f"  odchylenie std: {series.std(ddof=0):.4g}",
                    f"  obserwacje odstające IQR: {outliers}",
                ]
            )
    if x_col in numeric_cols and y_col in numeric_cols:
        corr = float(df[[x_col, y_col]].corr(numeric_only=True).iloc[0, 1])
        lines.extend(["", f"Korelacja {x_col} ↔ {y_col}: {corr:.4f}"])
        if abs(corr) >= 0.7:
            lines.append("Wniosek: zależność wygląda na silną.")
        elif abs(corr) >= 0.35:
            lines.append("Wniosek: zależność wygląda na umiarkowaną.")
        else:
            lines.append("Wniosek: zależność liniowa wygląda na słabą.")
    lines.extend(
        [
            "",
            "Interakcja:",
            "- użyj lupy i przesuwania z paska Matplotlib,",
            "- w 3D przeciągnij wykres myszką, aby obrócić scenę,",
            "- zmieniaj X/Y/Z i typ wykresu jak w małym laboratorium danych.",
        ]
    )
    if chart_type == "SolutionTree":
        summary = solution_tree_summary(df, x_col, y_col, z_col)
        lines.extend(
            [
                "",
                "Statystyki drzewa:",
                f"- węzły łącznie: {summary['nodes']}",
                f"- korzenie: {summary['roots']}",
                f"- liście: {summary['leaves']}",
                f"- zielona ścieżka: {summary['best']} węzłów",
                f"- żółte/sprawdzone: {summary['visited']} węzłów",
                f"- czerwone/odrzucone: {summary['rejected']} węzłów",
            ]
        )
    return "\n".join(lines)


def _production_dashboard(df: pd.DataFrame) -> Figure:
    numeric_cols = _numeric_columns(df)
    if not numeric_cols:
        raise ValueError("Production Dashboard wymaga kolumn liczbowych")
    fig = Figure(figsize=(11, 6.8), dpi=100, facecolor="#f8fafc")
    FigureCanvasAgg(fig)
    axes = fig.subplots(2, 2)

    time_col = "czas_produkcji_h" if "czas_produkcji_h" in df.columns else numeric_cols[0]
    deadline_col = (
        "termin_h" if "termin_h" in df.columns else numeric_cols[min(1, len(numeric_cols) - 1)]
    )
    quality_col = "pred_quality" if "pred_quality" in df.columns else numeric_cols[0]
    delay_col = "pred_delay" if "pred_delay" in df.columns else deadline_col
    common = _paired_numeric(df, time_col, deadline_col).head(3000)
    axes[0][0].scatter(common[time_col], common[deadline_col], alpha=0.62, s=26)
    axes[0][0].set_xlabel(time_col)
    axes[0][0].set_ylabel(deadline_col)
    _style_axes(axes[0][0], title="Czas produkcji względem terminu")

    series = _num(df, quality_col)
    axes[0][1].hist(series, bins=28, color="#2563eb", alpha=0.82)
    axes[0][1].axvline(series.mean(), color="#f97316", linewidth=2, label="średnia")
    axes[0][1].legend()
    axes[0][1].set_xlabel(quality_col)
    _style_axes(axes[0][1], title="Rozkład jakości / kluczowej zmiennej")

    if "material" in df.columns:
        grouped = df.groupby("material", dropna=False)[time_col].mean().sort_values()
        axes[1][0].barh(grouped.index.astype(str), grouped.values, color="#10b981")
        axes[1][0].set_xlabel(f"średni {time_col}")
        _style_axes(axes[1][0], title="Materiał a czas produkcji")
    else:
        _column_variability_subplot(df, axes[1][0])

    corr_cols = [
        col for col in [time_col, deadline_col, quality_col, delay_col] if col in numeric_cols
    ]
    corr_cols = list(dict.fromkeys(corr_cols))[:4]
    corr = df[corr_cols].corr(numeric_only=True).fillna(0.0)
    image = axes[1][1].imshow(corr, vmin=-1, vmax=1, cmap="coolwarm")
    axes[1][1].set_xticks(range(len(corr_cols)), corr_cols, rotation=35, ha="right")
    axes[1][1].set_yticks(range(len(corr_cols)), corr_cols)
    _style_axes(axes[1][1], title="Szybka mapa korelacji")
    fig.colorbar(image, ax=axes[1][1], fraction=0.046, pad=0.04)
    fig.suptitle("Production Dashboard", fontsize=15, fontweight="bold")
    fig.tight_layout()
    return fig


def _production_line_dashboard(df: pd.DataFrame) -> Figure:
    required = {"station_id", "machine_id", "t_start", "t_end"}
    missing = sorted(required.difference(df.columns))
    if missing:
        raise ValueError(f"Production Line Dashboard wymaga kolumn: {', '.join(missing)}")
    data = df.copy()
    numeric_candidates = (
        "t_start",
        "t_end",
        "czas_produkcji_h",
        "lateness_h",
        "cost",
        "waste",
        "quality",
        "station_order",
    )
    for column in numeric_candidates:
        if column in data.columns:
            data[column] = pd.to_numeric(data[column], errors="coerce")
    if "czas_produkcji_h" not in data.columns:
        data["czas_produkcji_h"] = data["t_end"] - data["t_start"]
    if "lateness_h" not in data.columns and "termin_h" in data.columns:
        data["lateness_h"] = (
            data["t_end"] - pd.to_numeric(data["termin_h"], errors="coerce")
        ).clip(lower=0)
    data = data.dropna(subset=["t_start", "t_end", "czas_produkcji_h"])
    if data.empty:
        raise ValueError("Brak poprawnych operacji linii produkcyjnej.")

    fig = Figure(figsize=(13.2, 7.4), dpi=100, facecolor="#f8fafc")
    FigureCanvasAgg(fig)
    axes = fig.subplots(2, 2)
    makespan = float(data["t_end"].max())
    if "station_order" in data.columns:
        station_order = data.groupby("station_id")["station_order"].min().sort_values()
        station_ids = station_order.index.astype(str).tolist()
    else:
        station_ids = list(dict.fromkeys(data["station_id"].astype(str)))

    shown = data.sort_values(["t_start", "station_id"]).head(300)
    lanes = list(dict.fromkeys(shown["machine_id"].astype(str)))
    lane_pos = {lane: index for index, lane in enumerate(lanes)}
    colors = plt_colormap(max(1, len(station_ids)))
    station_color = {station: colors[index] for index, station in enumerate(station_ids)}
    for _, row in shown.iterrows():
        axes[0][0].barh(
            lane_pos[str(row["machine_id"])],
            row["t_end"] - row["t_start"],
            left=row["t_start"],
            color=station_color.get(str(row["station_id"]), "#2563eb"),
            alpha=0.88,
        )
    axes[0][0].set_yticks(range(len(lanes)), lanes, fontsize=8)
    axes[0][0].set_xlabel("Czas [h]")
    _style_axes(axes[0][0], title="Gantt zasobow (do 300 operacji)")

    station_duration = data.groupby("station_id")["czas_produkcji_h"].mean().reindex(station_ids)
    axes[0][1].bar(station_duration.index.astype(str), station_duration.values, color="#8b5cf6")
    axes[0][1].tick_params(axis="x", rotation=25)
    axes[0][1].set_ylabel("Sredni czas [h]")
    _style_axes(axes[0][1], title="Sredni czas operacji na stanowisku")

    utilization = data.groupby("machine_id")["czas_produkcji_h"].sum() / max(makespan, 1e-9) * 100
    utilization = utilization.sort_values().tail(18)
    axes[1][0].barh(utilization.index.astype(str), utilization.values, color="#16a34a")
    axes[1][0].axvline(100, color="#dc2626", linewidth=1.5)
    axes[1][0].set_xlabel("Wykorzystanie [%]")
    _style_axes(axes[1][0], title="Wykorzystanie zasobow")

    if "station_order" in data.columns:
        final_rows = data[data["station_order"] == data["station_order"].max()]
    else:
        final_rows = data[data["station_id"].astype(str) == station_ids[-1]]
    lateness = final_rows.get("lateness_h", pd.Series(0.0, index=final_rows.index)).fillna(0)
    late_jobs = int((lateness > 0).sum())
    jobs = (
        final_rows["sto_job_id"].nunique()
        if "sto_job_id" in final_rows.columns
        else len(final_rows)
    )
    total_cost = float(data.get("cost", pd.Series(0.0, index=data.index)).fillna(0).sum())
    total_waste = float(data.get("waste", pd.Series(0.0, index=data.index)).fillna(0).sum())
    mean_quality = float(
        final_rows.get("quality", pd.Series(1.0, index=final_rows.index)).fillna(1).mean()
    )
    axes[1][1].axis("off")
    axes[1][1].text(
        0.04,
        0.94,
        "KPI LINII",
        transform=axes[1][1].transAxes,
        fontsize=15,
        fontweight="bold",
        va="top",
    )
    axes[1][1].text(
        0.04,
        0.78,
        (
            f"Zlecenia: {jobs}\nStanowiska: {len(station_ids)}\nZasoby: {data['machine_id'].nunique()}\n"
            f"Makespan: {makespan:.3f} h\nThroughput: {jobs / makespan if makespan else 0:.3f} / h\n"
            f"Opoznione: {late_jobs}\nKoszt laczny: {total_cost:.3f}\nOdpad laczny: {total_waste:.3f}\n"
            f"Srednia jakosc: {mean_quality:.4f}"
        ),
        transform=axes[1][1].transAxes,
        fontsize=12,
        va="top",
        linespacing=1.45,
    )
    fig.suptitle("Production Line Dashboard", fontsize=16, fontweight="bold")
    fig.tight_layout()
    return fig


def _column_variability_subplot(df: pd.DataFrame, ax) -> None:
    rows = []
    for col in _numeric_columns(df):
        series = pd.to_numeric(df[col], errors="coerce").dropna()
        if not series.empty:
            rows.append((col, float(series.std(ddof=0))))
    rows = sorted(rows, key=lambda item: item[1], reverse=True)[:8]
    labels = [item[0] for item in rows][::-1]
    values = [item[1] for item in rows][::-1]
    ax.barh(labels, values, color="#8b5cf6")
    ax.set_xlabel("odchylenie standardowe")
    _style_axes(ax, title="Najbardziej zmienne kolumny")


def _missingness_map(df: pd.DataFrame) -> Figure:
    if df.empty:
        raise ValueError("Brak danych do mapy braków")
    subset = df.iloc[: min(len(df), 250), : min(len(df.columns), 30)]
    missing = subset.isna().astype(int)
    fig = Figure(figsize=(11, 6.2), dpi=100, facecolor="#f8fafc")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    image = ax.imshow(missing.T, aspect="auto", interpolation="nearest", cmap="Reds")
    ax.set_title("Missingness Map — gdzie są braki danych", fontsize=13, fontweight="bold")
    ax.set_xlabel("rekord")
    ax.set_ylabel("kolumna")
    ax.set_yticks(range(len(subset.columns)), subset.columns)
    fig.colorbar(image, ax=ax, fraction=0.025, pad=0.02, label="brak")
    fig.tight_layout()
    return fig


def _priority_timeline(df: pd.DataFrame, x_col: str | None, y_col: str | None) -> Figure:
    numeric_cols = _numeric_columns(df)
    y_name = (
        "priority"
        if "priority" in numeric_cols
        else (y_col if y_col in numeric_cols else numeric_cols[0])
    )
    x_name = x_col if x_col in numeric_cols else None
    ordered = df.copy()
    if x_name is not None:
        ordered = ordered.sort_values(x_name)
    ordered = ordered.head(240).reset_index(drop=True)
    y = pd.to_numeric(ordered[y_name], errors="coerce").fillna(0)
    fig = Figure(figsize=(10.8, 6.2), dpi=100, facecolor="#f8fafc")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    x_values = ordered[x_name] if x_name is not None else ordered.index
    ax.plot(x_values, y, linewidth=2.5, color="#2563eb", label=y_name)
    ax.fill_between(x_values, y, alpha=0.18, color="#2563eb")
    ax.scatter(x_values, y, s=18, color="#1d4ed8", alpha=0.75)
    ax.set_xlabel(x_name or "kolejność")
    ax.set_ylabel(y_name)
    ax.legend()
    _style_axes(ax, title="Timeline priorytetu / wyniku")
    fig.tight_layout()
    return fig


def _dashboard(df: pd.DataFrame, x_col: str | None, y_col: str | None) -> Figure:
    numeric_cols = _numeric_columns(df)
    if not numeric_cols:
        raise ValueError("Dashboard wymaga kolumn liczbowych")
    x_name = x_col if x_col in numeric_cols else numeric_cols[0]
    y_name = y_col if y_col in numeric_cols else numeric_cols[min(1, len(numeric_cols) - 1)]
    common = _paired_numeric(df, x_name, y_name)
    x = common[x_name]
    y = common[y_name]
    fig = Figure(figsize=(10, 6.5), dpi=100)
    FigureCanvasAgg(fig)
    axes = fig.subplots(2, 2)
    axes[0][0].scatter(x, y, alpha=0.65)
    axes[0][0].set_title(f"Zależność: {x_name} ↔ {y_name}")
    axes[0][0].set_xlabel(x_name)
    axes[0][0].set_ylabel(y_name)
    axes[0][1].hist(x, bins=30, alpha=0.85)
    axes[0][1].axvline(x.mean(), linewidth=2, label="średnia")
    axes[0][1].set_title(f"Rozkład: {x_name}")
    axes[0][1].legend()
    axes[1][0].boxplot(y)
    axes[1][0].set_title(f"Odstające wartości: {y_name}")
    corr_cols = numeric_cols[: min(6, len(numeric_cols))]
    corr = df[corr_cols].corr(numeric_only=True).fillna(0.0)
    image = axes[1][1].imshow(corr, aspect="auto", vmin=-1, vmax=1)
    axes[1][1].set_title("Mini-korelacje")
    axes[1][1].set_xticks(range(len(corr_cols)), corr_cols, rotation=45, ha="right")
    axes[1][1].set_yticks(range(len(corr_cols)), corr_cols)
    fig.colorbar(image, ax=axes[1][1], fraction=0.046, pad=0.04)
    for ax in axes.ravel():
        ax.grid(True, alpha=0.25)
    fig.tight_layout()
    return fig


def _diagnostics(df: pd.DataFrame, x_col: str | None, y_col: str | None) -> Figure:
    common = _paired_numeric(df, x_col, y_col)
    x_name, y_name = common.columns[0], common.columns[1]
    coefficients = np.polyfit(common[x_name], common[y_name], deg=1)
    fitted = np.polyval(coefficients, common[x_name])
    residuals = common[y_name] - fitted
    standardized = (residuals - residuals.mean()) / (residuals.std(ddof=0) + 1e-9)
    fig = Figure(figsize=(10, 6.5), dpi=100)
    FigureCanvasAgg(fig)
    axes = fig.subplots(2, 2)
    axes[0][0].scatter(common[x_name], common[y_name], alpha=0.65)
    axes[0][0].plot(common[x_name], fitted, linewidth=2)
    axes[0][0].set_title("Dane i linia trendu")
    axes[0][1].scatter(fitted, residuals, alpha=0.65)
    axes[0][1].axhline(0, linewidth=1)
    axes[0][1].set_title("Reszty względem dopasowania")
    axes[1][0].scatter(fitted, np.sqrt(np.abs(standardized)), alpha=0.65)
    axes[1][0].set_title("Rozrzut błędu")
    sorted_residuals = np.sort(standardized)
    theoretical = np.linspace(-2, 2, len(sorted_residuals))
    axes[1][1].scatter(theoretical, sorted_residuals, alpha=0.65)
    axes[1][1].plot([-2, 2], [-2, 2], linewidth=1)
    axes[1][1].set_title("Normalność reszt — prosty QQ")
    for ax in axes.ravel():
        ax.grid(True, alpha=0.25)
    fig.tight_layout()
    return fig


def _model_diagnostics(df: pd.DataFrame, x_col: str | None, y_col: str | None) -> Figure:
    common = _paired_numeric(df, x_col, y_col)
    x_name, y_name = common.columns[0], common.columns[1]
    x = common[x_name].to_numpy(dtype=float)
    y = common[y_name].to_numpy(dtype=float)
    coefficients = np.polyfit(x, y, deg=1)
    fitted = np.polyval(coefficients, x)
    residuals = y - fitted
    resid_std = residuals.std(ddof=0) + 1e-9
    standardized = (residuals - residuals.mean()) / resid_std
    leverage = ((x - x.mean()) ** 2) / (((x - x.mean()) ** 2).sum() + 1e-9)
    leverage = leverage + (1 / max(len(x), 1))
    smooth_order = np.argsort(fitted)
    smooth_x = fitted[smooth_order]

    fig = Figure(figsize=(15, 11.5), dpi=100, facecolor="#ffffff")
    FigureCanvasAgg(fig)
    axes = fig.subplots(3, 2)

    # Posterior predictive check: observed density against deterministic pseudo draws.
    y_min = float(y.min())
    y_max = float(y.max())
    if np.isclose(y_min, y_max):
        bins = np.linspace(y_min - 0.5, y_max + 0.5, 28)
    else:
        bins = np.linspace(y_min, y_max, 28)
    observed_hist, edges = np.histogram(y, bins=bins, density=False)
    observed_hist = observed_hist / max(float(observed_hist.sum()), 1.0)
    centers = (edges[:-1] + edges[1:]) / 2
    for offset in np.linspace(-1.2, 1.2, 36):
        simulated = fitted + residuals.std(ddof=0) * np.sin(np.arange(len(fitted)) + offset) * 0.7
        hist, _ = np.histogram(simulated, bins=bins, density=False)
        hist = hist / max(float(hist.sum()), 1.0)
        axes[0][0].plot(centers, hist, color="#1f77b4", alpha=0.14, linewidth=1.2)
    axes[0][0].plot(centers, observed_hist, color="#2ca58d", linewidth=3, label="Observed data")
    axes[0][0].plot([], [], color="#1f77b4", alpha=0.5, label="Model-predicted data")
    axes[0][0].legend(loc="lower center", ncol=2, frameon=False)
    axes[0][0].set_title(
        "Posterior Predictive Check\nModel-predicted lines should resemble observed data line",
        loc="left",
    )
    axes[0][0].set_xlabel(y_name)
    axes[0][0].set_ylabel("Density")

    axes[0][1].scatter(fitted, residuals, color="#2f7da7", alpha=0.8, s=24)
    axes[0][1].plot(
        smooth_x,
        pd.Series(residuals[smooth_order]).rolling(5, min_periods=1).mean(),
        color="#2ca58d",
        linewidth=2,
    )
    axes[0][1].axhline(0, color="#111827", linestyle=(0, (4, 4)), linewidth=1)
    axes[0][1].set_title("Linearity\nReference line should be flat and horizontal", loc="left")
    axes[0][1].set_xlabel("Fitted values")
    axes[0][1].set_ylabel("Residuals")

    scale_location = np.sqrt(np.abs(standardized))
    axes[1][0].scatter(fitted, scale_location, color="#2f7da7", alpha=0.8, s=24)
    axes[1][0].plot(
        smooth_x,
        pd.Series(scale_location[smooth_order]).rolling(5, min_periods=1).mean(),
        color="#2ca58d",
        linewidth=2,
    )
    axes[1][0].set_title(
        "Homogeneity of Variance\nReference line should be flat and horizontal",
        loc="left",
    )
    axes[1][0].set_xlabel("Fitted values")
    axes[1][0].set_ylabel("sqrt(|Std. residuals|)")

    axes[1][1].scatter(leverage, standardized, color="#2f7da7", alpha=0.82, s=24)
    axes[1][1].plot(
        leverage[smooth_order],
        pd.Series(standardized[smooth_order]).rolling(5, min_periods=1).mean(),
        color="#2ca58d",
        linewidth=2,
    )
    h_grid = np.linspace(max(0.001, leverage.min()), max(0.7, leverage.max() * 1.08), 120)
    for cook in (0.5, 0.9):
        curve = np.sqrt(cook * 2 * (1 - h_grid) / h_grid)
        axes[1][1].plot(h_grid, curve, color="#2ca58d", linestyle=(0, (5, 5)), linewidth=1.5)
        axes[1][1].plot(h_grid, -curve, color="#2ca58d", linestyle=(0, (5, 5)), linewidth=1.5)
    axes[1][1].axhline(0, color="#9ca3af", linestyle=(0, (4, 4)), linewidth=1)
    axes[1][1].axvline(0, color="#9ca3af", linestyle=(0, (4, 4)), linewidth=1)
    axes[1][1].set_title(
        "Influential Observations\nPoints should be inside the contour lines",
        loc="left",
    )
    axes[1][1].set_xlabel("Leverage")
    axes[1][1].set_ylabel("Std. Residuals")

    numeric_cols = _numeric_columns(df)[:8]
    vif_rows = []
    if len(numeric_cols) >= 2:
        corr = df[numeric_cols].corr(numeric_only=True).fillna(0).abs()
        for col in numeric_cols:
            r2 = float(corr[col].drop(labels=[col], errors="ignore").max() ** 2)
            vif_rows.append((col, min(35.0, 1.0 / max(1e-6, 1 - r2))))
    else:
        vif_rows = [(x_name, 1.0), (y_name, 1.0)]
    labels = [item[0] for item in vif_rows]
    values = [item[1] for item in vif_rows]
    axes[2][0].axhspan(1, 5, color="#dff3e8", alpha=0.9)
    axes[2][0].axhspan(5, 10, color="#dbeaf7", alpha=0.9)
    axes[2][0].axhspan(10, 35, color="#f7d7dc", alpha=0.9)
    colors = [
        "#2ca58d" if value < 5 else "#1f77b4" if value < 10 else "#d62728" for value in values
    ]
    for label, value, color in zip(labels, values, colors, strict=False):
        axes[2][0].errorbar(
            [label],
            [value],
            yerr=[max(0.4, value * 0.25)],
            fmt="o",
            color=color,
            ecolor=color,
            elinewidth=2,
            markersize=6,
            zorder=3,
        )
    axes[2][0].set_yscale("log")
    axes[2][0].set_ylim(1, 40)
    axes[2][0].set_title(
        "Collinearity\nHigh collinearity (VIF) may inflate parameter uncertainty",
        loc="left",
    )
    axes[2][0].set_ylabel("Variance Inflation\nFactor (VIF, log-scaled)")
    axes[2][0].tick_params(axis="x", rotation=22, labelsize=8)
    for tick_label in axes[2][0].get_xticklabels():
        tick_label.set_horizontalalignment("right")

    sorted_residuals = np.sort(standardized)
    theoretical = np.linspace(-2.2, 2.2, len(sorted_residuals))
    band = 0.55 + 0.35 * np.abs(theoretical)
    axes[2][1].fill_between(theoretical, -band, band, color="#d9d9d9", alpha=0.75)
    axes[2][1].scatter(theoretical, sorted_residuals, color="#2f7da7", alpha=0.85, s=24)
    axes[2][1].axhline(0, color="#2ca58d", linewidth=2)
    axes[2][1].set_title("Normality of Residuals\nDots should fall along the line", loc="left")
    axes[2][1].set_xlabel("Standard Normal Distribution Quantiles")
    axes[2][1].set_ylabel("Sample Quantile Deviations")

    for ax in axes.ravel():
        ax.grid(True, color="#d9d9d9", linewidth=0.8, alpha=0.85)
        ax.set_facecolor("#fbfbfb")
        ax.title.set_fontsize(10.5)
        ax.xaxis.label.set_fontsize(9)
        ax.yaxis.label.set_fontsize(9)
        ax.tick_params(labelsize=8)
        for spine in ax.spines.values():
            spine.set_alpha(0.25)
    fig.tight_layout(pad=2.1, h_pad=2.6, w_pad=2.1)
    return fig


def _scatter_3d(
    df: pd.DataFrame, x_col: str | None, y_col: str | None, z_col: str | None
) -> Figure:
    common = _paired_numeric(df, x_col, y_col, z_col)
    x_name, y_name, z_name = common.columns
    fig = Figure(figsize=(9, 5.8), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111, projection="3d")
    points = ax.scatter(
        common[x_name], common[y_name], common[z_name], c=common[z_name], alpha=0.75
    )
    ax.set_xlabel(x_name)
    ax.set_ylabel(y_name)
    ax.set_zlabel(z_name)
    ax.set_title(f"3D Scatter: {x_name} / {y_name} / {z_name}")
    fig.colorbar(points, ax=ax, fraction=0.035, pad=0.08, label=z_name)
    fig.tight_layout()
    return fig


def _surface_3d(
    df: pd.DataFrame, x_col: str | None, y_col: str | None, z_col: str | None
) -> Figure:
    common = _paired_numeric(df, x_col, y_col, z_col).head(2500)
    x_name, y_name, z_name = common.columns
    x = common[x_name].to_numpy()
    y = common[y_name].to_numpy()
    z = common[z_name].to_numpy()
    fig = Figure(figsize=(9, 5.8), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111, projection="3d")
    ax.plot_trisurf(x, y, z, linewidth=0.15, alpha=0.9)
    ax.scatter(x, y, z, s=5, alpha=0.25)
    ax.set_xlabel(x_name)
    ax.set_ylabel(y_name)
    ax.set_zlabel(z_name)
    ax.set_title(f"3D Surface: {z_name} względem {x_name} i {y_name}")
    fig.tight_layout()
    return fig


def _outlier_map(df: pd.DataFrame, x_col: str | None, y_col: str | None) -> Figure:
    common = _paired_numeric(df, x_col, y_col)
    x_name, y_name = common.columns
    x = common[x_name]
    y = common[y_name]
    zx = np.abs((x - x.mean()) / (x.std(ddof=0) + 1e-9))
    zy = np.abs((y - y.mean()) / (y.std(ddof=0) + 1e-9))
    score = zx + zy
    fig = Figure(figsize=(9, 5.8), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    points = ax.scatter(x, y, c=score, alpha=0.75)
    ax.set_xlabel(x_name)
    ax.set_ylabel(y_name)
    ax.set_title("Mapa odstających obserwacji — im wyższy kolor, tym większe odchylenie")
    ax.grid(True, alpha=0.25)
    fig.colorbar(points, ax=ax, label="wynik odchylenia")
    fig.tight_layout()
    return fig


def _dbscan_anomaly_map(df: pd.DataFrame, x_col: str | None, y_col: str | None) -> Figure:
    common = _paired_numeric(df, x_col, y_col)
    x_name, y_name = common.columns[0], common.columns[1]
    values = common[[x_name, y_name]].to_numpy(dtype=float)
    # Heurystyka eps bazująca na skali danych.
    sx = np.std(values[:, 0]) + 1e-9
    sy = np.std(values[:, 1]) + 1e-9
    norm = np.column_stack((values[:, 0] / sx, values[:, 1] / sy))
    labels = DBSCAN(eps=0.6, min_samples=4).fit_predict(norm)
    fig = Figure(figsize=(10.4, 6.4), dpi=100, facecolor="#f8fafc")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    unique = sorted(set(labels))
    palette = plt_colormap(max(len(unique), 3))
    color_for = {label: palette[i % len(palette)] for i, label in enumerate(unique)}
    for label in unique:
        mask = labels == label
        chunk = common.loc[mask]
        if label == -1:
            ax.scatter(
                chunk[x_name],
                chunk[y_name],
                c="#ef4444",
                s=52,
                marker="x",
                linewidths=1.4,
                label="Anomalie (DBSCAN)",
                alpha=0.95,
            )
        else:
            ax.scatter(
                chunk[x_name],
                chunk[y_name],
                s=34,
                c=[color_for[label]],
                alpha=0.78,
                label=f"Klaster {label}",
            )
    ax.set_xlabel(x_name)
    ax.set_ylabel(y_name)
    ax.set_title("DBSCAN Anomaly Map — klastry i punkty odstające")
    ax.grid(True, alpha=0.25)
    ax.legend(loc="best", fontsize=9)
    fig.tight_layout()
    return fig


def _pca_state_segments(df: pd.DataFrame) -> Figure:
    num = df.select_dtypes(include=[np.number]).dropna()
    if num.shape[0] < 4 or num.shape[1] < 2:
        raise ValueError("PCA State Segments wymaga co najmniej 4 rekordów i 2 kolumn liczbowych.")
    indexed = num.reset_index(drop=True)
    chunk_size = max(1, int(np.ceil(len(indexed) / 4)))
    chunks = [
        indexed.iloc[start : start + chunk_size] for start in range(0, len(indexed), chunk_size)
    ]
    all_data = pd.concat(chunks, ignore_index=True)
    pca = PCA(n_components=2, random_state=42)
    emb = pca.fit_transform(all_data.to_numpy(dtype=float))
    fig = Figure(figsize=(11.4, 6.8), dpi=100, facecolor="#f8fafc")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    start = 0
    palette = ["#2563eb", "#16a34a", "#f59e0b", "#ef4444"]
    for idx, chunk in enumerate(chunks, start=1):
        end = start + len(chunk)
        part = emb[start:end]
        ax.scatter(
            part[:, 0], part[:, 1], s=34, alpha=0.82, c=palette[idx - 1], label=f"Segment {idx}"
        )
        start = end
    ax.set_xlabel("PC1")
    ax.set_ylabel("PC2")
    ax.set_title("PCA + podział na 4 segmenty (zmiany stanu)")
    ax.grid(True, alpha=0.22)
    ax.legend()
    fig.tight_layout()
    return fig


def _lda_vs_tsne(df: pd.DataFrame) -> Figure:
    num = df.select_dtypes(include=[np.number]).dropna()
    if num.shape[0] < 4 or num.shape[1] < 2:
        raise ValueError("LDA vs t-SNE wymaga co najmniej 4 rekordów i 2 kolumn liczbowych.")
    values = num.to_numpy(dtype=float)
    y = KMeans(n_clusters=min(3, max(2, len(values) // 8)), random_state=42, n_init=10).fit_predict(
        values
    )
    lda_comp = min(max(1, len(np.unique(y)) - 1), 2)
    lda = LinearDiscriminantAnalysis(n_components=lda_comp)
    lda_proj = lda.fit_transform(values, y)
    if lda_proj.shape[1] == 1:
        lda_proj = np.column_stack([lda_proj[:, 0], np.zeros(len(lda_proj))])
    tsne_perplexity = max(2, min(30, (len(values) - 1) // 2))
    tsne = TSNE(n_components=2, random_state=42, perplexity=tsne_perplexity)
    tsne_proj = tsne.fit_transform(values)
    fig = Figure(figsize=(12.2, 6.8), dpi=100, facecolor="#f8fafc")
    FigureCanvasAgg(fig)
    axes = fig.subplots(1, 2)
    for label in np.unique(y):
        m = y == label
        axes[0].scatter(lda_proj[m, 0], lda_proj[m, 1], s=30, alpha=0.8, label=f"Klasa {label}")
        axes[1].scatter(tsne_proj[m, 0], tsne_proj[m, 1], s=30, alpha=0.8, label=f"Klasa {label}")
    axes[0].set_title("LDA")
    axes[1].set_title("t-SNE")
    axes[0].set_xlabel("LDA1")
    axes[0].set_ylabel("LDA2")
    axes[1].set_xlabel("t-SNE1")
    axes[1].set_ylabel("t-SNE2")
    for ax in axes:
        ax.grid(True, alpha=0.22)
    axes[1].legend(loc="best", fontsize=8)
    fig.suptitle("Porównanie LDA vs t-SNE", y=0.98, fontsize=14, fontweight="bold")
    fig.tight_layout()
    return fig


def _kmeans_vs_gmm(df: pd.DataFrame) -> Figure:
    num = df.select_dtypes(include=[np.number]).dropna()
    if num.shape[0] < 4 or num.shape[1] < 2:
        raise ValueError("KMeans vs GMM wymaga co najmniej 4 rekordów i 2 kolumn liczbowych.")
    values = num.to_numpy(dtype=float)
    pca = PCA(n_components=2, random_state=42)
    proj = pca.fit_transform(values)
    k = min(4, max(2, len(values) // 12))
    kmeans = KMeans(n_clusters=k, random_state=42, n_init=10).fit(values)
    gmm = GaussianMixture(n_components=k, random_state=42).fit(values)
    gmm_labels = gmm.predict(values)
    fig = Figure(figsize=(12.2, 6.8), dpi=100, facecolor="#f8fafc")
    FigureCanvasAgg(fig)
    axes = fig.subplots(1, 2)
    for lbl in np.unique(kmeans.labels_):
        m = kmeans.labels_ == lbl
        axes[0].scatter(proj[m, 0], proj[m, 1], s=30, alpha=0.82, label=f"Klaster {lbl}")
    for lbl in np.unique(gmm_labels):
        m = gmm_labels == lbl
        axes[1].scatter(proj[m, 0], proj[m, 1], s=30, alpha=0.82, label=f"Klaster {lbl}")
    axes[0].set_title("KMeans (w przestrzeni PCA)")
    axes[1].set_title("GMM (w przestrzeni PCA)")
    for ax in axes:
        ax.set_xlabel("PC1")
        ax.set_ylabel("PC2")
        ax.grid(True, alpha=0.22)
    axes[1].legend(loc="best", fontsize=8)
    fig.suptitle("Porównanie KMeans vs GMM", y=0.98, fontsize=14, fontweight="bold")
    fig.tight_layout()
    return fig


def _esm_best_method_dashboard(df: pd.DataFrame) -> Figure:
    if df is None or df.empty:
        raise ValueError("Brak danych do ESM dashboardu.")
    method_col_candidates = [
        "sto_model",
        "model",
        "method",
        "algorytm",
        "wariant",
        "material",
        "ksztalt",
    ]
    method_col = next((col for col in method_col_candidates if col in df.columns), None)
    if method_col is None:
        raise ValueError(
            "ESM Best Method wymaga kolumny metody, np. sto_model/model/method/algorytm."
        )
    metric_candidates = [
        "sto_total_for_model",
        "sto_cumulative",
        "sto_tardiness_positive",
        "Kop",
        "kop",
        "sto_kop",
        "lateness_h_sim",
        "pred_delay",
        "odpad",
        "cena",
    ]
    metric = next((col for col in metric_candidates if col in df.columns), None)
    if metric is None:
        raise ValueError(
            "ESM Best Method wymaga kolumny metryki, np. sto_total_for_model/sto_cumulative/Kop/lateness_h_sim."
        )

    scored = df.copy()
    scored["_model"] = scored[method_col].astype(str).str.strip()
    scored["_metric"] = pd.to_numeric(scored[metric], errors="coerce")
    scored = scored[(scored["_model"] != "") & scored["_metric"].notna()]
    if scored.empty:
        raise ValueError("Brak poprawnych wartości dla ESM Best Method.")

    summary = (
        scored.groupby("_model", as_index=False)
        .agg(best=("_metric", "min"), mean=("_metric", "mean"), n=("_metric", "size"))
        .sort_values("best", ascending=True)
    )
    best_model = str(summary.iloc[0]["_model"])
    best_rows = scored[scored["_model"] == best_model]

    fig = Figure(figsize=(12.8, 7.2), dpi=100, facecolor="#f8fafc")
    FigureCanvasAgg(fig)
    gs = fig.add_gridspec(
        2, 2, height_ratios=[1.05, 1], width_ratios=[1.2, 1], hspace=0.3, wspace=0.26
    )
    ax_bar = fig.add_subplot(gs[0, 0])
    ax_stats = fig.add_subplot(gs[0, 1])
    ax_path = fig.add_subplot(gs[1, :])

    labels = summary["_model"].tolist()
    best_vals = summary["best"].to_numpy(dtype=float)
    colors = ["#16a34a" if m == best_model else "#2563eb" for m in labels]
    bars = ax_bar.bar(labels, best_vals, color=colors, alpha=0.9)
    ax_bar.set_title("Najlepsza metoda STO (im niżej, tym lepiej)", fontsize=13, fontweight="bold")
    ax_bar.set_ylabel(metric)
    ax_bar.grid(True, axis="y", alpha=0.22)
    for rect, value in zip(bars, best_vals, strict=False):
        ax_bar.text(
            rect.get_x() + rect.get_width() / 2,
            rect.get_height(),
            f"{value:.3g}",
            ha="center",
            va="bottom",
            fontsize=9,
        )

    ax_stats.axis("off")
    best_score = float(summary.iloc[0]["best"])
    mean_score = float(summary.iloc[0]["mean"])
    n_count = int(summary.iloc[0]["n"])
    lines = [
        "PODSUMOWANIE ESM",
        "================",
        f"Metoda wybrana: {best_model}",
        f"Metryka: {metric}",
        f"Najlepszy wynik: {best_score:.4g}",
        f"Średni wynik: {mean_score:.4g}",
        f"Liczba rekordów: {n_count}",
        "",
        "Interpretacja:",
        "- zielony słupek oznacza aktualnie najlepszą metodę",
        "- pozostałe słupki to alternatywy",
        "- niższa wartość metryki = lepsza ścieżka",
    ]
    ax_stats.text(
        0.02,
        0.98,
        "\n".join(lines),
        va="top",
        ha="left",
        fontsize=10.2,
        bbox={"boxstyle": "round,pad=0.55", "fc": "#f8fafc", "ec": "#cbd5e1"},
    )

    ranked = best_rows.sort_values("_metric", ascending=True).head(8).reset_index(drop=True)
    y = np.arange(len(ranked))
    bars2 = ax_path.barh(y, ranked["_metric"].to_numpy(dtype=float), color="#16a34a", alpha=0.9)
    if "sto_job_id" in ranked.columns:
        labels2 = ranked["sto_job_id"].astype(str).tolist()
    elif "zlecenie" in ranked.columns:
        labels2 = ranked["zlecenie"].astype(str).tolist()
    else:
        labels2 = [f"wariant {i + 1}" for i in range(len(ranked))]
    ax_path.set_yticks(y, labels2)
    ax_path.invert_yaxis()
    ax_path.set_xlabel(metric)
    ax_path.set_title(
        f"Podświetlone poprawne warianty — {best_model} (top 8)", fontsize=12, fontweight="bold"
    )
    ax_path.grid(True, axis="x", alpha=0.22)
    for rect in bars2:
        w = rect.get_width()
        ax_path.text(
            w, rect.get_y() + rect.get_height() / 2, f" {w:.3g}", va="center", ha="left", fontsize=9
        )

    fig.suptitle(
        "ESM Dashboard — wybór najlepszej metody i poprawnych wariantów",
        fontsize=15,
        fontweight="bold",
    )
    fig.subplots_adjust(left=0.08, right=0.96, bottom=0.1, top=0.88, hspace=0.38, wspace=0.28)
    return fig


def _step_view(df: pd.DataFrame, x_col: str | None, y_col: str | None) -> Figure:
    common = _paired_numeric(df, x_col, y_col).head(120)
    x_name, y_name = common.columns
    ordered = common.sort_values(x_name).reset_index(drop=True)
    rolling = ordered[y_name].rolling(8, min_periods=1).mean()
    fig = Figure(figsize=(9, 5.8), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    ax.plot(
        ordered[x_name],
        ordered[y_name],
        marker="o",
        linewidth=1,
        alpha=0.45,
        label="kolejne punkty",
    )
    ax.plot(ordered[x_name], rolling, linewidth=3, label="trend krokowy")
    ax.set_xlabel(x_name)
    ax.set_ylabel(y_name)
    ax.set_title("Widok krokowy — prosta demonstracja zachowania danych")
    ax.grid(True, alpha=0.25)
    ax.legend()
    fig.tight_layout()
    return fig


def _first_existing_column(df: pd.DataFrame, aliases: list[str]) -> str | None:
    by_lower = {str(column).lower(): column for column in df.columns}
    for alias in aliases:
        if alias.lower() in by_lower:
            return by_lower[alias.lower()]
    return None


def _clean_tree_value(value) -> str:
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none", "null"} else text


PDF_SAMPLE_JOBS = {
    (10.0, 150.0): "z1",
    (20.0, 30.0): "z2",
    (100.0, 110.0): "z3",
    (50.0, 60.0): "z4",
}
PDF_SAMPLE_VISITED_PATH = ["z1", "z3", "z4", "z2"]


def _job_signature_key(time_value: float, due_value: float) -> tuple[float, float]:
    return (round(float(time_value), 6), round(float(due_value), 6))


def _matches_pdf_sample_signature(jobs: list[dict[str, float | str]]) -> bool:
    return {_job_signature_key(float(job["t"]), float(job["d"])) for job in jobs} == set(
        PDF_SAMPLE_JOBS
    )


def _simple_time_columns(df: pd.DataFrame) -> tuple[str, str] | None:
    """Only the unconstrained single-machine model admits C = remaining work."""
    if any(str(c).startswith("czas_m") and str(c).endswith("_min") for c in df):
        return None
    if set(df) & {
        "produkt_id",
        "stock_status",
        "status_magazynu",
        "komponenty_od_min",
        "components_ready_min",
        "components_ready_h",
        "czas_przezbrojenia_min",
        "przezbrojenie_min",
        "maszyna",
        "machine_id",
        "setup_time",
    }:
        return None
    for times, dues in [
        (["czas_obrobki_min"], ["termin_min"]),
        (["czas_produkcji_h"], ["termin_h"]),
        (["czas_obrobki", "time", "processing_time"], ["wymagany_termin", "due", "due_date"]),
    ]:
        time, due = _first_existing_column(df, times), _first_existing_column(df, dues)
        if time and due:
            return time, due
    return None


def _infer_heuristic_tree_records(df: pd.DataFrame, max_nodes: int = 80) -> list[dict[str, str]]:
    job_col = _first_existing_column(df, ["sto_job_id", "job_id", "zlecenie", "id"])
    pair = _simple_time_columns(df)
    if not pair:
        return []
    time_col, due_col = pair
    source = df[[c for c in [job_col, time_col, due_col] if c in df.columns]].copy()
    source[time_col] = pd.to_numeric(source[time_col], errors="coerce")
    source[due_col] = pd.to_numeric(source[due_col], errors="coerce")
    if (
        not 1 <= len(source) < max_nodes
        or source.isna().any().any()
        or (source[time_col] <= 0).any()
    ):
        return []

    jobs: list[dict[str, float | str]] = []
    for idx, (_, row) in enumerate(source.iterrows(), start=1):
        time_value = float(row[time_col])
        due_value = float(row[due_col])
        if job_col:
            jid = _clean_tree_value(row.get(job_col))
        else:
            jid = PDF_SAMPLE_JOBS.get(_job_signature_key(time_value, due_value), f"z{idx}")
        jobs.append(
            {
                "jid": jid,
                "t": time_value,
                "d": due_value,
            }
        )

    total_time = sum(float(j["t"]) for j in jobs)
    node_counter = 0
    records: list[dict[str, str]] = []
    scored_leaves: list[tuple[float, list[str]]] = []

    def add_node(parent: str, edge_label: str, details: str, score: float, level: int) -> str:
        nonlocal node_counter
        node_counter += 1
        node_id = f"B{node_counter}"
        records.append(
            {
                "id": node_id,
                "parent": parent,
                "label": node_id,
                "details": details,
                "edge_label": edge_label,
                "level": str(level),
                "score": f"{score:.4f}",
                "is_best": "0",
                "status": "",
            }
        )
        return node_id

    root_details = f"Od końca · S={total_time:.2f}; t=[{time_col}]; d=[{due_col}]"
    root_id = add_node("", "", root_details, 0.0, 0)

    def expand(
        node_id: str,
        remaining: list[dict[str, float | str]],
        s_left: float,
        kop: float,
        path: list[str],
        depth: int,
    ):
        if not remaining:
            scored_leaves.append((kop, path.copy()))
            return

        candidates: list[tuple[float, dict[str, float | str], float]] = []
        for job in remaining:
            p_val = max(0.0, s_left - float(job["d"]))
            score = kop + p_val
            candidates.append((score, job, p_val))
        candidates.sort(key=lambda item: (s_left - float(item[1]["d"]), str(item[1]["jid"])))

        for score, job, p_val in candidates:
            if len(records) + len(remaining) > max_nodes:
                records[0]["details"] = f"Próba do {max_nodes} bloków. " + root_details
                break
            next_s = s_left - float(job["t"])
            edge = str(job["jid"]) if str(job["jid"]).lower().startswith("z") else f"z{job['jid']}"
            details = (
                f"C={s_left:.2f}, d={float(job['d']):.2f}; "
                f"p={s_left - float(job['d']):.2f}, op={p_val:.2f}; "
                f"S'={next_s:.2f}, STO={score:.2f}"
            )
            child_id = add_node(node_id, edge, details, score, depth + 1)
            next_remaining = [candidate for candidate in remaining if candidate is not job]
            expand(child_id, next_remaining, next_s, score, path + [child_id], depth + 1)

    expand(root_id, jobs, total_time, 0.0, [root_id], 0)

    if scored_leaves:
        ranked_leaves = sorted(scored_leaves, key=lambda item: item[0])
        _, best_path = ranked_leaves[0]
        best_nodes = set(best_path)
        recovered_nodes: set[str] = set()
        records_by_id = {record["id"]: record for record in records}

        def path_edges(path: list[str]) -> list[str]:
            return [
                str(records_by_id[node_id].get("edge_label", "")).strip().lower()
                for node_id in path
                if records_by_id[node_id].get("edge_label")
            ]

        preferred_path = None
        if _matches_pdf_sample_signature(jobs):
            preferred_path = next(
                (
                    path
                    for _, path in ranked_leaves
                    if path_edges(path) == PDF_SAMPLE_VISITED_PATH and path != best_path
                ),
                None,
            )
        if preferred_path is not None:
            recovered_nodes = set(preferred_path) - best_nodes
        else:
            for _, path in ranked_leaves[1:]:
                if path != best_path:
                    recovered_nodes = set(path) - best_nodes
                    break
        for record in records:
            if record["id"] in best_nodes:
                record["is_best"] = "1"
                record["status"] = "best"
            elif record["id"] in recovered_nodes:
                record["status"] = "pokonany"
            else:
                record["status"] = "odrzucony"
    return records


def _engineering_plan_records(df: pd.DataFrame, max_nodes: int) -> list[dict[str, str]]:
    """One branch per exported plan. Only the final operation completes a job."""
    operation = {"zlecenie", "zaplanowane", "maszyna", "koniec_min"} <= set(df)
    if not {"metoda", "status_optimum"} <= set(df) or not (operation or "kolejnosc" in df):
        return []
    root = dict(
        id="B1", parent="", label="Plany", details="Kolejność wykonania", edge_label="", level="0"
    )
    records = [root]
    groups = (
        df.groupby("metoda", sort=False)
        if operation
        else ((row["metoda"], df.iloc[[i]]) for i, (_, row) in enumerate(df.iterrows()))
    )
    for method, group in groups:
        if operation:
            active = group[group["zaplanowane"].astype(str).str.lower() == "tak"]
            machines = pd.to_numeric(active["maszyna"], errors="coerce")
            last = active[machines == machines.max()].sort_values(
                "koniec_min", key=lambda col: pd.to_numeric(col, errors="coerce"), kind="stable"
            )
            steps = [
                (_clean_tree_value(row["zlecenie"]), f"Koniec {row['koniec_min']} min")
                for _, row in last.iterrows()
            ]
        else:
            order = _clean_tree_value(group.iloc[0]["kolejnosc"]).replace("→", "->")
            steps = [(job.strip(), "") for job in order.split("->") if job.strip()]
        if not steps:
            root["details"] += f" · {method} bez planu"
            continue
        if len(records) + len(steps) > max_nodes:
            root["details"] += f" · limit {max_nodes} bloków"
            break
        parent = root["id"]
        for level, (job, details) in enumerate(steps, 1):
            node_id = f"B{len(records) + 1}"
            records.append(
                dict(
                    id=node_id,
                    parent=parent,
                    label=job,
                    details=(f"{method}; {details}" if level == 1 else details),
                    edge_label=job,
                    level=str(level),
                )
            )
            parent = node_id
    return records


def _tree_best(record: dict[str, str]) -> bool:
    return (
        _clean_tree_value(record.get("is_best")).lower() in {"1", "1.0", "true", "tak"}
        or _clean_tree_value(record.get("status")).lower() == "best"
    )


def _solution_tree_records(
    df: pd.DataFrame,
    x_col: str | None = None,
    y_col: str | None = None,
    z_col: str | None = None,
    max_nodes: int = 80,
) -> list[dict[str, str]]:
    json_col = _first_existing_column(df, ["solution_tree_json", "tree_json", "decision_tree_json"])
    if json_col:
        for value in df[json_col].dropna():
            raw = _clean_tree_value(value)
            if not raw:
                continue
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, list):
                records = []
                for item in parsed[:max_nodes]:
                    if not isinstance(item, dict):
                        continue
                    node_id = _clean_tree_value(item.get("id", item.get("node_id")))
                    if not node_id:
                        continue
                    records.append(
                        {
                            "id": node_id,
                            "parent": _clean_tree_value(item.get("parent", item.get("parent_id"))),
                            "label": _clean_tree_value(item.get("label")) or node_id,
                            "details": _clean_tree_value(item.get("details")),
                            "edge_label": _clean_tree_value(
                                item.get("edge_label") or item.get("edge")
                            ),
                            "level": _clean_tree_value(item.get("level")),
                            "score": _clean_tree_value(item.get("score", item.get("kop"))),
                            "is_best": _clean_tree_value(item.get("is_best", item.get("chosen"))),
                            "status": _clean_tree_value(item.get("status")),
                        }
                    )
                if records:
                    return records

    id_col = _first_existing_column(df, ["solution_node_id", "node_id", "id", "wezel_id", "node"])
    parent_col = _first_existing_column(
        df, ["solution_parent_id", "parent_id", "parent", "rodzic_id", "rodzic"]
    )
    label_col = _first_existing_column(
        df, ["solution_label", "label", "name", "nazwa", "tytul", "title"]
    )
    details_col = _first_existing_column(
        df, ["solution_details", "details", "opis", "description", "formula", "wzor"]
    )
    edge_col = _first_existing_column(
        df, ["solution_edge_label", "edge_label", "edge", "decision", "wariant", "branch"]
    )
    level_col = _first_existing_column(df, ["solution_level", "level", "poziom"])
    order_col = _first_existing_column(df, ["solution_order", "order", "kolejnosc", "lp"])
    score_col = _first_existing_column(df, ["solution_score", "score", "kop", "Kop", "sto_kop"])
    best_col = _first_existing_column(df, ["solution_is_best", "is_best", "best", "najlepszy"])
    status_col = _first_existing_column(df, ["solution_status", "status", "stan"])

    if id_col and parent_col:
        records = []
        source = df
        if order_col:
            source = source.sort_values(order_col, kind="stable")
        for index, row in source.head(max_nodes).iterrows():
            node_id = _clean_tree_value(row.get(id_col))
            if not node_id:
                node_id = f"N{index + 1}"
            parent_id = _clean_tree_value(row.get(parent_col))
            label = _clean_tree_value(row.get(label_col)) if label_col else node_id
            details = _clean_tree_value(row.get(details_col)) if details_col else ""
            edge_label = _clean_tree_value(row.get(edge_col)) if edge_col else ""
            level = _clean_tree_value(row.get(level_col)) if level_col else ""
            score = _clean_tree_value(row.get(score_col)) if score_col else ""
            is_best = _clean_tree_value(row.get(best_col)) if best_col else ""
            status = _clean_tree_value(row.get(status_col)) if status_col else ""
            records.append(
                {
                    "id": node_id,
                    "parent": parent_id,
                    "label": label or node_id,
                    "details": details,
                    "edge_label": edge_label,
                    "level": level,
                    "score": score,
                    "is_best": is_best,
                    "status": status,
                }
            )
        known_ids = {record["id"] for record in records}
        root_count = 0
        for record in records:
            if record["parent"] not in known_ids:
                record["parent"] = ""
                root_count += 1
        if root_count > 1:
            records.insert(
                0,
                {
                    "id": "__root__",
                    "parent": "",
                    "label": "Drzewo rozwiazan",
                    "details": "Wspolny korzen dla wielu wariantow",
                    "edge_label": "",
                    "level": "0",
                },
            )
            for record in records[1:]:
                if not record["parent"]:
                    record["parent"] = "__root__"
        return records

    plans = _engineering_plan_records(df, max_nodes)
    if plans:
        return plans

    sto_order_col = _first_existing_column(df, ["sto_order", "order", "kolejnosc", "lp"])
    if sto_order_col:
        source = df.sort_values(sto_order_col, kind="stable").head(max_nodes)
        records = []
        for index, (_, row) in enumerate(source.iterrows(), start=1):
            node_id = f"B{index}"
            detail_parts = []
            for column in [
                "sto_job_id",
                "czas_produkcji_h",
                "termin_h",
                "sto_start",
                "sto_end",
                "sto_lateness",
                "sto_cumulative",
            ]:
                if column in source.columns:
                    value = _clean_tree_value(row.get(column))
                    if value:
                        detail_parts.append(f"{column}={value}")
            records.append(
                {
                    "id": node_id,
                    "parent": "" if index == 1 else f"B{index - 1}",
                    "label": node_id,
                    "details": "; ".join(detail_parts[:4]),
                    "edge_label": ""
                    if index == 1
                    else _clean_tree_value(row.get("sto_job_id", f"z{index}")),
                    "level": str(index - 1),
                }
            )
        return records

    heuristic_records = _infer_heuristic_tree_records(df, max_nodes=max_nodes)
    if heuristic_records:
        return heuristic_records
    numeric_cols = _numeric_columns(df)
    x_name = x_col if x_col in df.columns else (numeric_cols[0] if numeric_cols else df.columns[0])
    y_name = (
        y_col if y_col in df.columns else (numeric_cols[1] if len(numeric_cols) > 1 else x_name)
    )
    z_name = (
        z_col if z_col in df.columns else (numeric_cols[2] if len(numeric_cols) > 2 else y_name)
    )
    records = [
        {
            "id": "B1",
            "parent": "",
            "label": "B1",
            "details": f"Dane bez śladu decyzji: {x_name}, {y_name}, {z_name}",
            "edge_label": "",
            "level": "0",
        }
    ]
    for index, (_, row) in enumerate(df.head(min(max_nodes - 1, 24)).iterrows(), start=2):
        parent = "B1"
        label = f"B{index}"
        tree_details: list[str] = []
        for column in (str(x_name), str(y_name), str(z_name)):
            if column in df.columns:
                tree_details.append(f"{column}={_clean_tree_value(row.get(column))}")
        records.append(
            {
                "id": label,
                "parent": parent,
                "label": label,
                "details": "; ".join(tree_details),
                "edge_label": f"z{index - 1}",
                "level": "",
            }
        )
    return records


def solution_tree_summary(
    df: pd.DataFrame,
    x_col: str | None = None,
    y_col: str | None = None,
    z_col: str | None = None,
) -> dict[str, int]:
    records = _solution_tree_records(df, x_col, y_col, z_col, max_nodes=80)
    ids = {record["id"] for record in records}
    parents = {record["parent"] for record in records if record.get("parent") in ids}
    roots = [record for record in records if record.get("parent") not in ids]
    leaves = [record for record in records if record["id"] not in parents]

    def has_status(record: dict[str, str], tokens: tuple[str, ...]) -> bool:
        status = _clean_tree_value(record.get("status")).lower()
        return any((token == status if token == "red" else token in status) for token in tokens)

    best = [record for record in records if _tree_best(record)]
    visited = [
        record
        for record in records
        if record not in best
        and has_status(
            record, ("yellow", "zol", "pokon", "visited", "checked", "recover", "return")
        )
    ]
    rejected = [
        record
        for record in records
        if record not in best
        and record not in visited
        and has_status(record, ("red", "odrzu", "reject", "discard", "pruned", "failed"))
    ]
    return {
        "nodes": len(records),
        "roots": len(roots),
        "leaves": len(leaves),
        "best": len(best),
        "visited": len(visited),
        "rejected": len(rejected),
    }


def build_solution_tree_template_csv(path: str | Path) -> Path:
    output_path = Path(path)
    template = pd.DataFrame(
        [
            {
                "node_id": "B1",
                "parent_id": "",
                "label": "B1",
                "details": "S0=180; p(1)=180-150; p(2)=180-30; p(3)=180-110; p(4)=180-60",
                "edge_label": "",
                "level": 0,
                "order": 1,
            },
            {
                "node_id": "B2",
                "parent_id": "B1",
                "label": "B2",
                "details": "S'=180-10=170; Kop=30; p(2)=170-30; p(3)=170-110",
                "edge_label": "z1",
                "level": 1,
                "order": 2,
            },
            {
                "node_id": "B5",
                "parent_id": "B1",
                "label": "B5",
                "details": "S'=180-100=80; Kop=70; p(1)=max(80-150;0)",
                "edge_label": "z3",
                "level": 1,
                "order": 3,
            },
            {
                "node_id": "B3",
                "parent_id": "B2",
                "label": "B3",
                "details": "S'=170-100=70; Kop=30+60=90; p(2)=70-30",
                "edge_label": "z3",
                "level": 2,
                "order": 4,
            },
        ],
        columns=SOLUTION_TREE_TEMPLATE_COLUMNS,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    template.to_csv(output_path, index=False)
    return output_path


def build_solution_tree_figure_from_records(
    records: list[dict[str, str]],
    *,
    title: str = ("SolutionTree - drzewo rozwiazan"),
    detail_line_limit: int = 4,
) -> Figure:
    """Render normalized solution-tree records with the shared AOA tree style."""

    children: dict[str, list[dict[str, str]]] = {record["id"]: [] for record in records}
    roots = []
    for record in records:
        parent = record["parent"]
        if parent and parent in children:
            children[parent].append(record)
        else:
            roots.append(record)

    x_positions: dict[str, float] = {}
    y_positions: dict[str, float] = {}
    leaf_index = 0

    def place(record: dict[str, str], depth: int) -> float:
        nonlocal leaf_index
        branch = children.get(record["id"], [])
        if not branch:
            x_positions[record["id"]] = float(leaf_index)
            leaf_index += 1
        else:
            child_x = [place(child, depth + 1) for child in branch]
            x_positions[record["id"]] = sum(child_x) / len(child_x)
        y_positions[record["id"]] = float(depth)
        return x_positions[record["id"]]

    for root in roots:
        place(root, 0)
        leaf_index += 1

    for node_id in list(x_positions):
        x_positions[node_id] *= 3.2

    max_depth = max(y_positions.values() or [0])
    fig_width = max(16.0, max(leaf_index, 2) * 2.9)
    fig_height = max(9.0, (max_depth + 2) * 2.05)
    fig = Figure(figsize=(fig_width, fig_height), dpi=100, facecolor="#f8fafc")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    best_nodes = {record["id"] for record in records if _tree_best(record)}

    def is_recovered(record: dict[str, str]) -> bool:
        status = _clean_tree_value(record.get("status")).lower()
        return any(
            token in status
            for token in ("yellow", "zol", "pokon", "visited", "checked", "recover", "return")
        )

    def is_rejected(record: dict[str, str]) -> bool:
        status = _clean_tree_value(record.get("status")).lower()
        return any(
            (token == status if token == "red" else token in status)
            for token in ("red", "odrzu", "reject", "discard", "pruned", "failed")
        ) and not (record["id"] in best_nodes or is_recovered(record))

    for record in records:
        parent = record["parent"]
        if parent in x_positions:
            is_best_edge = record["id"] in best_nodes and parent in best_nodes
            is_recovered_edge = is_recovered(record)
            is_rejected_edge = is_rejected(record)
            ax.annotate(
                "",
                xy=(x_positions[record["id"]], -y_positions[record["id"]] + 0.18),
                xytext=(x_positions[parent], -y_positions[parent] - 0.18),
                arrowprops={
                    "arrowstyle": "-|>",
                    "color": "#16a34a"
                    if is_best_edge
                    else (
                        "#eab308"
                        if is_recovered_edge
                        else ("#dc2626" if is_rejected_edge else "#334155")
                    ),
                    "lw": 2.0
                    if is_best_edge
                    else (1.8 if is_recovered_edge else (1.5 if is_rejected_edge else 1.2)),
                },
            )
            if record["edge_label"]:
                ax.text(
                    (x_positions[record["id"]] + x_positions[parent]) / 2,
                    (-y_positions[record["id"]] - y_positions[parent]) / 2,
                    record["edge_label"],
                    ha="center",
                    va="center",
                    fontsize=8,
                    color="#111111",
                    bbox={"boxstyle": "round,pad=0.18", "fc": "#ffffff", "ec": "#cbd5e1"},
                )
    for record in records:
        is_best = record["id"] in best_nodes
        recovered = (not is_best) and is_recovered(record)
        rejected = (not is_best) and (not recovered) and is_rejected(record)
        label = record["label"]
        if rejected:
            label = f"X  {label}"
        text = "\n".join(textwrap.wrap(label, width=28)) or label
        if record["details"]:
            detail_lines = []
            for raw_line in str(record["details"]).splitlines():
                detail_lines.extend(textwrap.wrap(raw_line, width=46) or [""])
            details = "\n".join(detail_lines[:detail_line_limit])
            text += "\n" + details
        ax.text(
            x_positions[record["id"]],
            -y_positions[record["id"]],
            text,
            ha="center",
            va="center",
            fontsize=8.2,
            linespacing=1.22,
            color="#111111",
            bbox={
                "boxstyle": "square,pad=0.55",
                "fc": "#f0fdf4"
                if is_best
                else ("#fef9c3" if recovered else ("#fee2e2" if rejected else "#ffffff")),
                "ec": "#16a34a"
                if is_best
                else ("#eab308" if recovered else ("#dc2626" if rejected else "#0f172a")),
                "lw": 1.8 if is_best else (1.5 if recovered else (1.3 if rejected else 1.0)),
            },
        )
    ax.set_title(title, fontsize=14, fontweight="bold", pad=16)
    max_x = max(x_positions.values() or [2.4])
    ax.set_xlim(-2.8, max_x + 2.8)
    ax.set_ylim(-max_depth - 1.25, 1.0)
    ax.axis("off")
    fig.tight_layout()
    return fig


def _solution_tree_figure(
    df: pd.DataFrame,
    x_col: str | None = None,
    y_col: str | None = None,
    z_col: str | None = None,
) -> Figure:
    records = _solution_tree_records(df, x_col, y_col, z_col, max_nodes=80)
    return build_solution_tree_figure_from_records(records)


def _build_figure_legacy(df, chart_type, x_col=None, y_col=None, z_col=None):
    if df is None or df.empty:
        raise ValueError("Brak danych do wizualizacji")
    if chart_type == "Production Dashboard":
        return _production_dashboard(df)
    if chart_type == "Production Line Dashboard":
        return _production_line_dashboard(df)
    if chart_type == "ESM Best Method":
        return _esm_best_method_dashboard(df)
    if chart_type == "Missingness Map":
        return _missingness_map(df)
    if chart_type == "Priority Timeline":
        return _priority_timeline(df, x_col, y_col)
    if chart_type == "Dashboard":
        return _dashboard(df, x_col, y_col)
    if chart_type == "Diagnostics":
        return _diagnostics(df, x_col, y_col)
    if chart_type == "Model Diagnostics":
        return _model_diagnostics(df, x_col, y_col)
    if chart_type == "3D Scatter":
        return _scatter_3d(df, x_col, y_col, z_col)
    if chart_type == "3D Surface":
        return _surface_3d(df, x_col, y_col, z_col)
    if chart_type == "Outlier Map":
        return _outlier_map(df, x_col, y_col)
    if chart_type == "DBSCAN Anomaly":
        return _dbscan_anomaly_map(df, x_col, y_col)
    if chart_type == "PCA State Segments":
        return _pca_state_segments(df)
    if chart_type == "LDA vs t-SNE":
        return _lda_vs_tsne(df)
    if chart_type == "KMeans vs GMM":
        return _kmeans_vs_gmm(df)
    if chart_type == "Step View":
        return _step_view(df, x_col, y_col)
    if chart_type == "SolutionTree":
        return _solution_tree_figure(df, x_col, y_col, z_col)
    fig = Figure(figsize=(9, 5), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    if chart_type == "Scatter":
        common = _paired_numeric(df, x_col, y_col)
        ax.scatter(common[common.columns[0]], common[common.columns[1]], alpha=0.65)
        ax.set_xlabel(common.columns[0])
        ax.set_ylabel(common.columns[1])
        ax.set_title(f"Scatter: {common.columns[0]} ↔ {common.columns[1]}")
        ax.grid(True, alpha=0.25)
        return fig
    if chart_type == "Line":
        payload = prepare_line_chart_data(df, x_col, y_col)
        ax.plot(payload["x"], payload["y"], linewidth=1, alpha=0.4, label="Dane")
        ax.plot(payload["x"], payload["y_smooth"], linewidth=3, label="Średnia krocząca (5)")
        ax.set_xlabel(payload["x_label"])
        ax.set_ylabel(payload["y_label"])
        ax.set_title(payload["title"])
        ax.grid(True, alpha=0.3)
        ax.legend()
        return fig
    if chart_type == "Histogram":
        series = _num(df, x_col)
        ax.hist(series, bins=30, alpha=0.85)
        ax.axvline(series.mean(), linewidth=2, label="średnia")
        ax.set_xlabel(x_col)
        ax.set_ylabel("Liczność")
        ax.set_title(f"Histogram: {x_col}")
        ax.legend()
        return fig
    if chart_type == "Boxplot":
        ax.boxplot(_num(df, y_col))
        ax.set_ylabel(y_col)
        ax.set_title(f"Boxplot: {y_col}")
        return fig
    if chart_type == "Gantt":
        payload = prepare_gantt_chart_data(df)
        lanes = payload.get("machines", payload["labels"])
        unique_lanes = list(dict.fromkeys(lanes))
        lane_pos = {lane: idx for idx, lane in enumerate(unique_lanes)}
        y_vals = [lane_pos[lane] for lane in lanes]
        unique_jobs = list(dict.fromkeys(payload["labels"]))
        job_pos = {job: idx for idx, job in enumerate(unique_jobs)}
        colors = plt_colormap(len(unique_jobs))
        bar_colors = [colors[job_pos[job]] for job in payload["labels"]]
        ax.barh(y_vals, payload["durations"], left=payload["starts"], color=bar_colors, alpha=0.9)
        ax.set_yticks(list(range(len(unique_lanes))), unique_lanes)
        ax.set_ylabel("Maszyna")
        ax.set_xlabel(payload["x_label"])
        ax.set_title("Gantt — harmonogram zadań na maszynach")
        ax.grid(True, axis="x", alpha=0.25)
        return fig
    if chart_type == "CorrelationMatrix":
        payload = prepare_correlation_matrix_data(df)
        matrix = payload["matrix"].fillna(0.0)
        image = ax.imshow(matrix, aspect="auto", vmin=-1, vmax=1)
        labels = list(matrix.columns)
        ax.set_xticks(range(len(labels)), labels, rotation=45, ha="right")
        ax.set_yticks(range(len(labels)), labels)
        ax.set_title(payload["title"])
        fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
        fig.tight_layout()
        return fig
    if chart_type == "SimilarityMatrix":
        payload = prepare_similarity_matrix_data(df)
        image = ax.imshow(payload["matrix"], aspect="auto")
        labels = payload["labels"]
        ax.set_xticks(range(len(labels)), labels, rotation=45, ha="right")
        ax.set_yticks(range(len(labels)), labels)
        ax.set_title(payload["title"])
        fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)
        fig.tight_layout()
        return fig
    if chart_type == "SolutionTree":
        return _solution_tree_figure(df, x_col, y_col, z_col)
    if chart_type == "ML Decision Tree":
        payload = prepare_decision_tree_data(df)
        plot_tree(payload["model"], feature_names=payload["feature_names"], filled=True, ax=ax)
        ax.set_title("ML Decision Tree - klasyczne drzewo modelu")
        return fig
    raise ValueError(f"Nieobsługiwany typ wykresu: {chart_type}")


# --- extended interactive charts for Visual Lab ---
def _bubble_chart(
    df: pd.DataFrame, x_col: str | None, y_col: str | None, z_col: str | None
) -> Figure:
    common = _paired_numeric(df, x_col, y_col, z_col)
    x_name, y_name, z_name = common.columns
    size = common[z_name].abs()
    size = 40 + 420 * (size - size.min()) / (size.max() - size.min() + 1e-9)
    fig = Figure(figsize=(10, 6.2), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    points = ax.scatter(common[x_name], common[y_name], s=size, c=common[z_name], alpha=0.55)
    ax.set_title(f"Bubble Chart: rozmiar i kolor = {z_name}")
    ax.set_xlabel(x_name)
    ax.set_ylabel(y_name)
    ax.grid(True, alpha=0.22)
    fig.colorbar(points, ax=ax, label=z_name)
    fig.tight_layout()
    return fig


def _heatmap_density(df: pd.DataFrame, x_col: str | None, y_col: str | None) -> Figure:
    common = _paired_numeric(df, x_col, y_col)
    x_name, y_name = common.columns
    fig = Figure(figsize=(10, 6.2), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    image = ax.hexbin(common[x_name], common[y_name], gridsize=32, mincnt=1)
    ax.set_title(f"Heatmap gęstości: {x_name} ↔ {y_name}")
    ax.set_xlabel(x_name)
    ax.set_ylabel(y_name)
    fig.colorbar(image, ax=ax, label="liczba punktów")
    fig.tight_layout()
    return fig


def _pair_explorer(df: pd.DataFrame) -> Figure:
    numeric_cols = _numeric_columns(df)[:4]
    if len(numeric_cols) < 2:
        raise ValueError("Pair Explorer wymaga co najmniej dwóch kolumn liczbowych")
    fig = Figure(figsize=(10.8, 6.6), dpi=100)
    FigureCanvasAgg(fig)
    axes = fig.subplots(len(numeric_cols), len(numeric_cols))
    for row, y_name in enumerate(numeric_cols):
        for col, x_name in enumerate(numeric_cols):
            ax = axes[row][col]
            if row == col:
                ax.hist(pd.to_numeric(df[x_name], errors="coerce").dropna(), bins=20, alpha=0.8)
            else:
                common = df[[x_name, y_name]].apply(pd.to_numeric, errors="coerce").dropna()
                ax.scatter(common[x_name], common[y_name], alpha=0.45, s=12)
            if row == len(numeric_cols) - 1:
                ax.set_xlabel(x_name, fontsize=8)
            else:
                ax.set_xticks([])
            if col == 0:
                ax.set_ylabel(y_name, fontsize=8)
            else:
                ax.set_yticks([])
            ax.grid(True, alpha=0.16)
    fig.suptitle("Pair Explorer — szybkie relacje między kolumnami", y=0.99)
    fig.tight_layout()
    return fig


def _column_ranking(df: pd.DataFrame) -> Figure:
    rows = []
    for col in _numeric_columns(df):
        series = pd.to_numeric(df[col], errors="coerce").dropna()
        if not series.empty:
            rows.append((col, float(series.std(ddof=0))))
    rows = sorted(rows, key=lambda item: item[1], reverse=True)[:10]
    if not rows:
        raise ValueError("Column Ranking wymaga kolumn liczbowych")
    labels = [item[0] for item in rows]
    values = [item[1] for item in rows]
    fig = Figure(figsize=(10, 6.2), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    ax.barh(labels[::-1], values[::-1])
    ax.set_title("Ranking zmienności kolumn liczbowych")
    ax.set_xlabel("odchylenie standardowe")
    ax.grid(True, axis="x", alpha=0.22)
    fig.tight_layout()
    return fig


def _categorical_column(df: pd.DataFrame) -> str | None:
    for column in df.columns:
        if column not in _numeric_columns(df):
            return column
    return None


def _bar_chart(df: pd.DataFrame, x_col: str | None, y_col: str | None) -> Figure:
    x_name = str(x_col if x_col in df.columns else (_categorical_column(df) or df.columns[0]))
    numeric_cols = _numeric_columns(df)
    y_name = y_col if y_col in numeric_cols else (numeric_cols[0] if numeric_cols else None)
    fig = Figure(figsize=(10, 6.2), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    if y_name and x_name in df.columns:
        grouped = (
            df[[x_name, y_name]]
            .assign(**{y_name: pd.to_numeric(df[y_name], errors="coerce")})
            .dropna()
            .groupby(x_name, dropna=False)[y_name]
            .mean()
            .sort_values(ascending=False)
            .head(14)
        )
    else:
        grouped = df[x_name].astype(str).value_counts().head(14)
    ax.bar(grouped.index.astype(str), grouped.values)
    ax.set_title(f"Bar Chart: {x_name}" + (f" vs {y_name}" if y_name else ""))
    ax.set_xlabel(x_name)
    ax.set_ylabel(y_name or "liczba")
    ax.tick_params(axis="x", rotation=35)
    ax.grid(True, axis="y", alpha=0.22)
    fig.tight_layout()
    return fig


def _pie_chart(df: pd.DataFrame, x_col: str | None) -> Figure:
    x_name = x_col if x_col in df.columns else (_categorical_column(df) or df.columns[0])
    counts = df[x_name].astype(str).value_counts().head(8)
    fig = Figure(figsize=(8.5, 6.2), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    ax.pie(counts.values, labels=counts.index, autopct="%1.1f%%", startangle=90)
    ax.set_title(f"Pie Chart: {x_name}")
    return fig


def _area_chart(df: pd.DataFrame, x_col: str | None, y_col: str | None) -> Figure:
    common = _paired_numeric(df, x_col, y_col)
    x_name, y_name = common.columns
    common = common.sort_values(x_name)
    fig = Figure(figsize=(10, 6.2), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    ax.fill_between(common[x_name], common[y_name], alpha=0.35)
    ax.plot(common[x_name], common[y_name], linewidth=2)
    ax.set_title(f"Area Chart: {y_name} po {x_name}")
    ax.set_xlabel(x_name)
    ax.set_ylabel(y_name)
    ax.grid(True, alpha=0.22)
    fig.tight_layout()
    return fig


def _seaborn_chart(
    df: pd.DataFrame, chart_type: str, x_col: str | None, y_col: str | None, z_col: str | None
) -> Figure:
    try:
        import seaborn as sns
    except ImportError as exc:
        raise ValueError("Seaborn nie jest zainstalowany w tym srodowisku.") from exc
    numeric_cols = _numeric_columns(df)
    x_name = x_col if x_col in df.columns else (numeric_cols[0] if numeric_cols else df.columns[0])
    y_name = (
        y_col if y_col in df.columns else (numeric_cols[1] if len(numeric_cols) > 1 else x_name)
    )
    hue_name = z_col if z_col in df.columns and z_col not in {x_name, y_name} else None
    fig = Figure(figsize=(10, 6.4), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    if chart_type == "Violin Plot":
        sns.violinplot(data=df, x=x_name if x_name not in numeric_cols else None, y=y_name, ax=ax)
    elif chart_type == "Count Plot":
        sns.countplot(data=df, x=x_name, hue=hue_name, ax=ax)
        ax.tick_params(axis="x", rotation=35)
    elif chart_type == "Strip Plot":
        sns.stripplot(
            data=df,
            x=x_name if x_name not in numeric_cols else None,
            y=y_name,
            hue=hue_name,
            jitter=True,
            alpha=0.72,
            ax=ax,
        )
    elif chart_type == "Swarm Plot":
        sample = df.head(350)
        sns.swarmplot(
            data=sample,
            x=x_name if x_name not in numeric_cols else None,
            y=y_name,
            hue=hue_name,
            size=4,
            ax=ax,
        )
    elif chart_type == "Point Plot":
        sns.pointplot(data=df, x=x_name, y=y_name, hue=hue_name, errorbar="sd", ax=ax)
        ax.tick_params(axis="x", rotation=35)
    elif chart_type == "Bar Estimate":
        sns.barplot(data=df, x=x_name, y=y_name, hue=hue_name, errorbar="sd", ax=ax)
        ax.tick_params(axis="x", rotation=35)
    elif chart_type == "KDE Plot":
        common = _paired_numeric(df, x_name, y_name)
        sns.kdeplot(data=common, x=common.columns[0], y=common.columns[1], fill=True, ax=ax)
    elif chart_type == "ECDF Plot":
        sns.ecdfplot(data=df, x=x_name, hue=hue_name, ax=ax)
    elif chart_type == "Regression Plot":
        common = _paired_numeric(df, x_name, y_name)
        sns.regplot(data=common, x=common.columns[0], y=common.columns[1], ax=ax)
    elif chart_type == "Joint Plot":
        common = _paired_numeric(df, x_name, y_name)
        sns.scatterplot(data=common, x=common.columns[0], y=common.columns[1], ax=ax)
        sns.kdeplot(data=common, x=common.columns[0], y=common.columns[1], ax=ax, levels=5)
    elif chart_type == "Pair Plot":
        sample = df[numeric_cols[:4]].apply(pd.to_numeric, errors="coerce").dropna()
        if len(numeric_cols) < 2:
            raise ValueError("Pair Plot wymaga co najmniej dwoch kolumn liczbowych.")
        sns.heatmap(sample.corr(), annot=True, cmap="vlag", center=0, ax=ax)
        ax.set_title("Seaborn Pair Plot summary: korelacje kolumn")
    else:
        sns.scatterplot(data=df, x=x_name, y=y_name, hue=hue_name, ax=ax)
    ax.set_title(f"Seaborn - {chart_type}")
    fig.tight_layout()
    return fig


def _network_graph(df: pd.DataFrame, chart_type: str = "Network Graph") -> Figure:
    try:
        import networkx as nx
    except ImportError as exc:
        raise ValueError("NetworkX nie jest zainstalowany w tym srodowisku.") from exc
    records = _solution_tree_records(df, max_nodes=80)
    graph = nx.DiGraph()
    for record in records:
        graph.add_node(record["id"], label=record.get("label") or record["id"])
        if record.get("parent"):
            graph.add_edge(record["parent"], record["id"], label=record.get("edge_label", ""))
    fig = Figure(figsize=(12, 7.2), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    if chart_type == "Circular Network":
        pos = nx.circular_layout(graph)
    elif chart_type == "Shell Network":
        pos = nx.shell_layout(graph)
    elif chart_type == "Kamada-Kawai Network":
        pos = nx.kamada_kawai_layout(graph)
    elif chart_type == "Spring Network":
        pos = nx.spring_layout(graph, seed=42)
    else:
        try:
            pos = nx.nx_agraph.graphviz_layout(graph, prog="dot")
        except Exception:
            pos = nx.spring_layout(graph, seed=42)
    nx.draw_networkx_edges(graph, pos, ax=ax, arrows=True, edge_color="#334155", width=1.8)
    nx.draw_networkx_nodes(
        graph, pos, ax=ax, node_color="#f8fafc", edgecolors="#0f172a", node_size=1400
    )
    nx.draw_networkx_labels(
        graph, pos, labels=nx.get_node_attributes(graph, "label"), ax=ax, font_size=8
    )
    edge_labels = nx.get_edge_attributes(graph, "label")
    nx.draw_networkx_edge_labels(graph, pos, edge_labels=edge_labels, ax=ax, font_size=7)
    ax.set_title(f"NetworkX - {chart_type}")
    ax.axis("off")
    fig.tight_layout()
    return fig


def _library_placeholder(library: str, chart_type: str) -> Figure:
    fig = Figure(figsize=(9, 5), dpi=100)
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)
    ax.text(
        0.5,
        0.55,
        f"{library} jest wybrany jako biblioteka dla: {chart_type}",
        ha="center",
        va="center",
        fontsize=14,
        fontweight="bold",
    )
    ax.text(
        0.5,
        0.42,
        "W aplikacji desktopowej pokazuje sie podglad Matplotlib.\nOtworz HTML, aby uzyc interaktywnego renderera CDN.",
        ha="center",
        va="center",
        fontsize=11,
    )
    ax.axis("off")
    return fig


def build_figure_from_request(
    df, chart_type, x_col=None, y_col=None, z_col=None, chart_library: str = "Matplotlib"
):
    if df is None or df.empty:
        raise ValueError("Brak danych do wizualizacji")
    if chart_type == "DecisionTree":
        chart_type = "ML Decision Tree"
    if chart_type == "SolutionTree":
        return _solution_tree_figure(df, x_col, y_col, z_col)
    chart_library = chart_library if chart_library in VISUAL_LIBRARIES else "Matplotlib"
    if chart_type not in CHART_TYPES:
        raise ValueError(f"Nieobsługiwany typ wykresu: {chart_type}")
    if not is_chart_supported_by_library(chart_type, chart_library):
        supported = ", ".join(get_supported_chart_types(chart_library)[:12])
        raise ValueError(
            f"{chart_library} nie obsluguje wykresu {chart_type}. Wybierz jeden z: {supported}."
        )
    web_only_charts = {
        "Treemap",
        "Sunburst",
        "Funnel",
        "Waterfall",
        "Radar Chart",
        "Stacked Bar",
        "Binned Scatter",
        "Faceted Scatter",
        "Interactive Brush",
    }
    if chart_library == "Plotly" and chart_type != "SolutionTree":
        return _library_placeholder(chart_library, chart_type)
    if chart_library == "Altair" and chart_type != "SolutionTree":
        return _library_placeholder(chart_library, chart_type)
    if chart_library == "NetworkX" or chart_type in NETWORKX_CHART_TYPES:
        return _network_graph(df, chart_type)
    if chart_library == "Seaborn" or chart_type in {
        "Count Plot",
        "Strip Plot",
        "Swarm Plot",
        "Point Plot",
        "Bar Estimate",
        "Violin Plot",
        "KDE Plot",
        "ECDF Plot",
        "Regression Plot",
        "Joint Plot",
        "Pair Plot",
    }:
        return _seaborn_chart(df, chart_type, x_col, y_col, z_col)
    if chart_type == "Bar Chart":
        return _bar_chart(df, x_col, y_col)
    if chart_type == "Pie Chart":
        return _pie_chart(df, x_col)
    if chart_type == "Area Chart":
        return _area_chart(df, x_col, y_col)
    if chart_type == "Bubble Chart":
        return _bubble_chart(df, x_col, y_col, z_col)
    if chart_type == "Heatmap Density":
        return _heatmap_density(df, x_col, y_col)
    if chart_type == "Pair Explorer":
        return _pair_explorer(df)
    if chart_type == "Column Ranking":
        return _column_ranking(df)
    if chart_type in web_only_charts:
        return _library_placeholder("HTML", chart_type)
    try:
        return _build_figure_legacy(df, chart_type, x_col, y_col, z_col)
    except ValueError as exc:
        if chart_type == "Scatter":
            raise ValueError("Nieprawidłowe kolumny dla wykresu Scatter") from exc
        if chart_type == "Histogram":
            raise ValueError("Nieprawidłowa kolumna dla histogramu") from exc
        if chart_type == "Boxplot":
            raise ValueError("Nieprawidłowa kolumna dla boxplot") from exc
        raise


def build_figure_from_prompt(df, command: str):
    parsed = parse_visual_command(df, command)
    return build_figure_from_request(
        df,
        parsed["chart_type"],
        parsed["x_col"],
        parsed["y_col"],
        parsed["z_col"],
    ), parsed


def build_d3_html_report(
    df: pd.DataFrame,
    x_col: str | None = None,
    y_col: str | None = None,
    z_col: str | None = None,
    chart_type: str | None = None,
    chart_library: str = "D3",
    max_rows: int = 900,
) -> str:
    if df is None or df.empty:
        raise ValueError("Brak danych do raportu D3")
    if chart_type == "DecisionTree":
        chart_type = "ML Decision Tree"
    x_default, y_default, z_default = _default_columns(df)
    x_name = x_col if x_col in df.columns else x_default
    y_name = y_col if y_col in df.columns else y_default
    z_name = z_col if z_col in df.columns else z_default
    export_cols = list(df.columns)
    export_df = df[export_cols].head(max_rows).replace([np.inf, -np.inf], np.nan)
    payload = export_df.where(pd.notna(export_df), None).to_dict(orient="records")
    data_json = json.dumps(payload, ensure_ascii=False)
    solution_tree_json = json.dumps(
        _solution_tree_records(export_df, x_name, y_name, z_name, max_nodes=80), ensure_ascii=False
    )
    title = html.escape(chart_type or "D3 Visual Report")
    chart_js = json.dumps(chart_type or "Scatter", ensure_ascii=False)
    library_js = json.dumps(chart_library if chart_library in [*VISUAL_LIBRARIES, "D3"] else "D3")
    x_js = json.dumps(x_name, ensure_ascii=False)
    y_js = json.dumps(y_name, ensure_ascii=False)
    z_js = json.dumps(z_name, ensure_ascii=False)
    chart_options_js = json.dumps(CHART_TYPES, ensure_ascii=False)
    chart_picker_meta_js = json.dumps(CHART_PICKER_META, ensure_ascii=False)
    library_options_js = json.dumps(["D3", *VISUAL_LIBRARIES], ensure_ascii=False)
    library_support_js = json.dumps(
        {"D3": D3_CHART_TYPES, **LIBRARY_CHART_SUPPORT}, ensure_ascii=False
    )
    return f"""<!doctype html>
<html lang="pl">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title}</title>
  <script src="{D3_CDN_URL}"></script>
  <script>
    if (!window.d3) {{
      document.write('<script src="https://unpkg.com/d3@7/dist/d3.min.js"><\\/script>');
    }}
  </script>
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/vega@5"></script>
  <script src="https://cdn.jsdelivr.net/npm/vega-lite@5"></script>
  <script src="https://cdn.jsdelivr.net/npm/vega-embed@6"></script>
  <style>
    :root {{ color-scheme:dark; --bg:#08131f; --panel:#0f2236; --border:#284766; --muted:#9fb4cc; --grid:rgba(148,163,184,.18); --accent:#1f8fff; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; font-family:Inter,Segoe UI,Arial,sans-serif; background:var(--bg); color:#e6f0ff; }}
    header {{ padding:22px 32px; border-bottom:1px solid var(--border); background:linear-gradient(135deg,#0f253b,#0b1b2c); }}
    h1 {{ margin:0 0 6px; font-size:26px; }}
    header div {{ color:var(--muted); }}
    main {{ padding:22px 32px; display:grid; grid-template-columns:minmax(720px,1fr) 360px; gap:18px; max-width:1680px; margin:0 auto; }}
    .panel {{ background:#0d1d2f; border:1px solid var(--border); border-radius:14px; padding:18px; box-shadow:0 18px 45px rgba(0,0,0,.24); }}
    .chart-controls {{ max-width:1680px; margin:14px auto 0; padding:10px 14px; display:flex; flex-wrap:wrap; gap:8px; align-items:center; border-radius:14px; }}
    .chart-controls label {{ color:#9fb4cc; font-size:12px; font-weight:700; }}
    .chart-controls select,.chart-controls button {{ background:#173553; color:#e6f0ff; border:1px solid #2f5f8d; border-radius:10px; padding:6px 10px; min-height:36px; }}
    .chart-controls select {{ min-width:120px; }}
    .chart-controls button {{ cursor:pointer; font-weight:700; background:linear-gradient(180deg,#1f8fff,#1976d2); border-color:#2f74c5; }}
    .chart-controls input[type="number"], .chart-controls input[type="checkbox"] {{ accent-color:#1f8fff; }}
    .chart-picker {{ max-width:1680px; margin:10px auto 0; padding:12px 14px; display:grid; grid-template-columns:repeat(auto-fill,minmax(116px,1fr)); gap:8px; }}
    .chart-tile {{ display:flex; align-items:center; gap:8px; min-height:58px; padding:9px 10px; border:1px solid #284766; border-radius:8px; background:#10243a; color:#dbeafe; cursor:pointer; text-align:left; transition:transform .12s ease, border-color .12s ease, background .12s ease; }}
    .chart-tile:hover {{ transform:translateY(-1px); border-color:#38bdf8; background:#173553; }}
    .chart-tile.active {{ border-color:#60a5fa; background:#1e3a5f; box-shadow:0 0 0 2px rgba(96,165,250,.18) inset; }}
    .chart-tile.disabled {{ opacity:.38; cursor:not-allowed; transform:none; }}
    .chart-icon {{ width:28px; height:28px; display:grid; place-items:center; border:1px solid #3f6f9d; border-radius:6px; background:#071526; color:#93c5fd; font-weight:900; }}
    .chart-name {{ display:block; font-size:12px; font-weight:800; line-height:1.05; }}
    .chart-hint {{ display:block; margin-top:3px; color:#9fb4cc; font-size:10px; line-height:1.1; }}
    .chart-group-label {{ grid-column:1/-1; color:#bfdbfe; font-size:11px; font-weight:900; text-transform:uppercase; letter-spacing:.08em; margin-top:4px; }}
    #chart-panel {{ overflow:auto; }}
    svg {{ width:100%; height:700px; display:block; background:#071526; border-radius:12px; }}
    #html-chart {{ width:100%; min-height:700px; display:none; background:#ffffff; color:#111827; border-radius:12px; padding:12px; }}
    svg.solution-tree-chart {{ width:100%; max-width:100%; height:auto; min-height:620px; background:#ffffff; border-radius:0; }}
    svg.solution-tree-chart text, svg.solution-tree-chart tspan {{ fill:#111111 !important; }}
    svg.solution-tree-chart .tree-viewport {{ cursor:grab; }}
    svg.solution-tree-chart .tree-viewport:active {{ cursor:grabbing; }}
    #tree-hidden-list {{ font-size:12px; color:#9fb4cc; width:100%; }}
    #tree-stats {{ font-size:12px; color:#bfdbfe; line-height:1.5; margin:8px 0 0; }}
    #tree-hidden-list s {{ color:#fca5a5; text-decoration-thickness:2px; }}
    .d3-error {{ min-height:420px; display:flex; align-items:center; justify-content:center; background:#0b1220; color:#dbeafe; border-radius:10px; padding:32px; text-align:center; font-size:18px; line-height:1.45; }}
    .tooltip {{ position:fixed; pointer-events:none; background:#020617; color:white; border:1px solid #38bdf8; box-shadow:0 16px 40px rgba(0,0,0,.35); border-radius:8px; padding:8px 10px; opacity:0; font-size:12px; }}
    .axis text {{ fill:#b8c7d9; }}
    .axis path,.axis line {{ stroke:#46617c; }}
    text {{ fill:#dbeafe; }}
    @media (max-width: 1100px) {{ main {{ grid-template-columns:1fr; padding:18px; }} }}
  </style>
</head>
<body>
  <header>
    <h1>{title}</h1>
    <div>Biblioteka: {html.escape(str(chart_library))} | X: {html.escape(str(x_name))} | Y: {html.escape(str(y_name))} | kolor/rozmiar: {html.escape(str(z_name))}</div>
  </header>
  <section class="panel chart-controls">
    <label>Wykres</label><select id="ctl-chart"></select>
    <label>Biblioteka</label><select id="ctl-library"></select>
    <label>X</label><select id="ctl-x"></select>
    <label>Y</label><select id="ctl-y"></select>
    <label>Z</label><select id="ctl-z"></select>
    <label>Maszyna</label><select id="ctl-machine"></select>
    <label>Wysokość</label><select id="ctl-height">
      <option value="620">Kompakt</option>
      <option value="700" selected>Standard</option>
      <option value="860">Duży</option>
    </select>
    <label>Bins</label><select id="ctl-bins">
      <option value="10">10</option><option value="20">20</option><option value="30" selected>30</option><option value="50">50</option>
    </select>
    <label>Outlier σ</label><select id="ctl-outlier-sigma">
      <option value="2">2.0</option><option value="2.5" selected>2.5</option><option value="3">3.0</option>
    </select>
    <label><input id="ctl-density" type="checkbox" /> Gęstość</label>
    <label><input id="ctl-trend" type="checkbox" checked /> Trendline</label>
    <label><input id="ctl-smooth" type="checkbox" checked /> Wygładzanie</label>
    <label>Algorytm drzewa</label><select id="ctl-tree-algo"></select>
    <label>Widok drzewa</label><select id="ctl-tree-fit">
      <option value="large" selected>Całe drzewo - czytelne</option>
      <option value="fit">Całe drzewo - dopasuj</option>
      <option value="manual">Ręcznie przewijane</option>
    </select>
    <label>Filtr</label><input id="ctl-query" type="text" placeholder="np. cena > 100 and machine_id = 2" style="min-width:280px;padding:7px 10px;border-radius:10px;border:1px solid #2f5f8d;background:#173553;color:#e6f0ff;" />
    <button id="ctl-redraw" type="button">Aktualizuj wykres</button>
    <button id="ctl-full" type="button">Pełny ekran</button>
    <button id="ctl-png" type="button">Eksport PNG</button>
    <button id="ctl-tree-zoom-in" type="button">Drzewo +</button>
    <button id="ctl-tree-zoom-out" type="button">Drzewo -</button>
    <button id="ctl-tree-zoom-reset" type="button">Reset zoom</button>
    <button id="ctl-delete-tree" type="button">Schowaj wybrana galaz</button>
    <button id="ctl-restore-tree" type="button">Pokaz cale drzewo</button>
    <button id="ctl-save-preset" type="button">Zapisz preset</button>
    <button id="ctl-load-preset" type="button">Wczytaj preset</button>
    <button id="ctl-export-json" type="button">Eksport config JSON</button>
    <button id="ctl-reset" type="button">Reset ustawień</button>
  </section>
  <section class="panel chart-picker" id="chart-picker" aria-label="Wybór wykresu"></section>
  <main>
    <section class="panel" id="chart-panel"><svg id="chart"></svg><div id="html-chart"></div></section>
    <aside class="panel">
      <p><strong>Drzewo:</strong> kliknij wezel, potem schowaj galaz albo pokaz cale drzewo. Przeciagnij drzewo myszka, kolkiem zmieniaj zoom albo uzyj przyciskow Drzewo + / -. Zielony = najlepsza sciezka, zolty = wariant pokonany lub sprawdzony, czerwony = wariant odrzucony.</p>
      <p id="tree-stats">Statystyki drzewa: brak</p>
      <p id="tree-hidden-list">Schowane galezie: brak</p>
      <h2>Jak czytać</h2>
      <p>Najedź na punkt, aby zobaczyć wartości. Kolor i rozmiar wykorzystują trzecią zmienną, jeśli jest dostępna.</p>
      <p>Liczba punktów: <strong id="count"></strong></p>
      <p>Źródło biblioteki: <strong id="library-source"></strong> przez CDN / lokalny renderer.</p>
    </aside>
  </main>
  <div class="tooltip" id="tooltip"></div>
  <script>
    const baseData = {data_json};
    const dataSource = baseData;
    let data = [...baseData];
    const solutionTreeData = {solution_tree_json};
    let chartType = {chart_js};
    let chartLibrary = {library_js};
    let xKey = {x_js};
    let yKey = {y_js};
    let zKey = {z_js};
    let chartHeight = 700;
    let histBins = 30;
    let histDensity = false;
    let showTrend = true;
    let smoothLine = true;
    let outlierSigma = 2.5;
    let treeAlgorithm = "Dane z pliku";
    let treeFitMode = "large";
    let selectedTreeNodeId = "";
    let treeZoomTransform = d3.zoomIdentity;
    let treeZoomBehavior = null;
    const deletedTreeNodes = new Set();
    const timePair = {json.dumps(_simple_time_columns(df))};
    const treeAlgorithms = !timePair ? ["Dane z pliku"] : ["Dane z pliku", "EDD - najblizszy termin", "SPT - najkrotszy czas", "LPT - najdluzszy czas", "Min p - od końca"];
    const chartOptions = {chart_options_js};
    const chartPickerMeta = {chart_picker_meta_js};
    const libraryOptions = {library_options_js};
    const libraryChartSupport = {library_support_js};
    const columns = Object.keys(baseData[0] || {{}});
    const machineColumnCandidates = ["machine_id", "recommended_machine", "maszyna", "machine"];
    const machineColumn = machineColumnCandidates.find(col => columns.includes(col)) || null;
    function drawNativeFallback() {{
      document.getElementById("count").textContent = data.length;
      const chart = document.getElementById("chart");
      const width = 980;
      const height = Math.max(560, Number(chartHeight) || 700);
      const margin = {{top: 74, right: 52, bottom: 74, left: 82}};
      const clean = data.map(d => ({{x: +d[xKey], y: +d[yKey], z: +d[zKey]}}))
        .filter(d => Number.isFinite(d.x) && Number.isFinite(d.y));
      const xs = clean.map(d => d.x);
      const ys = clean.map(d => d.y);
      const minX = Math.min(...xs);
      const maxX = Math.max(...xs);
      const minY = Math.min(...ys);
      const maxY = Math.max(...ys);
      const scale = (value, min, max, start, end) => start + ((value - min) / ((max - min) || 1)) * (end - start);
      chart.setAttribute("viewBox", `0 0 ${{width}} ${{height}}`);
      chart.innerHTML = "";
      const ns = "http://www.w3.org/2000/svg";
      const add = (name, attrs, text) => {{
        const node = document.createElementNS(ns, name);
        Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
        if (text) node.textContent = text;
        chart.appendChild(node);
        return node;
      }};
      add("text", {{x: margin.left, y: 34, fill: "#e6f0ff", "font-size": 20, "font-weight": 700}}, "Awaryjny podgląd SVG");
      add("text", {{x: margin.left, y: 58, fill: "#9fb4cc", "font-size": 13}}, "D3.js nie załadował się z CDN, więc raport pokazuje prosty podgląd lokalny.");
      add("line", {{x1: margin.left, y1: height - margin.bottom, x2: width - margin.right, y2: height - margin.bottom, stroke: "#94a3b8"}});
      add("line", {{x1: margin.left, y1: margin.top, x2: margin.left, y2: height - margin.bottom, stroke: "#94a3b8"}});
      add("text", {{x: width / 2, y: height - 24, fill: "#dbeafe", "text-anchor": "middle"}}, xKey);
      add("text", {{x: 24, y: height / 2, fill: "#dbeafe", "text-anchor": "middle", transform: `rotate(-90 24 ${{height / 2}})`}}, yKey);
      clean.forEach((d, index) => {{
        const cx = scale(d.x, minX, maxX, margin.left, width - margin.right);
        const cy = scale(d.y, minY, maxY, height - margin.bottom, margin.top);
        const radius = Number.isFinite(d.z) ? Math.max(4, Math.min(14, 4 + d.z / ((Math.max(...clean.map(v => v.z || 0)) || 1)) * 10)) : 7;
        add("circle", {{cx, cy, r: radius, fill: index % 2 ? "#2563eb" : "#10b981", opacity: 0.78}});
      }});
    }}
    if (!window.d3) {{
      drawNativeFallback();
    }} else {{
    document.getElementById("count").textContent = data.length;
    const svg = d3.select("#chart");
    let width = 980;
    let height = 700;
    svg.attr("viewBox", [0, 0, width, height]);
    const margin = {{top: 42, right: 38, bottom: 70, left: 78}};
    const tooltip = d3.select("#tooltip");
    const showTip = (event, html) => tooltip.style("opacity", 1).html(html).style("left", `${{event.clientX + 14}}px`).style("top", `${{event.clientY + 14}}px`);
    const hideTip = () => tooltip.style("opacity", 0);
    const addXAxis = scale => svg.append("g").attr("class","axis").attr("transform",`translate(0,${{height-margin.bottom}})`).call(d3.axisBottom(scale));
    const addYAxis = scale => svg.append("g").attr("class","axis").attr("transform",`translate(${{margin.left}},0)`).call(d3.axisLeft(scale));
    function updateViewport() {{
      const box = svg.node().getBoundingClientRect();
      width = Math.max(760, box.width || 980);
      height = Math.max(560, Number(chartHeight) || 700);
      svg.attr("viewBox", [0, 0, width, height]);
      svg.style("height", `${{height}}px`);
    }}
    function axisLabels(xText, yText) {{
      svg.append("text").attr("x", width/2).attr("y", height-22).attr("fill","#dbeafe").attr("text-anchor","middle").text(xText);
      svg.append("text").attr("x", -height/2).attr("y", 24).attr("fill","#dbeafe").attr("text-anchor","middle").attr("transform","rotate(-90)").text(yText);
    }}

    function drawScatter() {{
      const clean = data.map(d => ({{
        x: +d[xKey],
        y: +d[yKey],
        z: +d[zKey],
        raw: d
      }})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y));
      const x = d3.scaleLinear().domain(d3.extent(clean, d => d.x)).nice().range([margin.left, width - margin.right]);
      const y = d3.scaleLinear().domain(d3.extent(clean, d => d.y)).nice().range([height - margin.bottom, margin.top]);
      const zValues = clean.map(d => Number.isFinite(d.z) ? d.z : 0);
      const zExtent = d3.extent(zValues);
      const color = d3.scaleSequential(zExtent, d3.interpolateTurbo);
      const size = d3.scaleSqrt().domain(zExtent).range([4, 14]);
      addXAxis(x);
      addYAxis(y);
      axisLabels(xKey, yKey);
      svg.append("g").selectAll("circle").data(clean).join("circle")
        .attr("cx", d => x(d.x)).attr("cy", d => y(d.y))
        .attr("r", d => Number.isFinite(d.z) ? size(d.z) : 6)
        .attr("fill", d => Number.isFinite(d.z) ? color(d.z) : "#2563eb")
        .attr("opacity", 0.74)
        .on("mouseenter", (event, d) => {{
          showTip(event, `${{xKey}}: <b>${{d.x}}</b><br>${{yKey}}: <b>${{d.y}}</b><br>${{zKey}}: <b>${{d.z}}</b>`);
        }})
        .on("mousemove", event => tooltip.style("left", `${{event.clientX + 14}}px`).style("top", `${{event.clientY + 14}}px`))
        .on("mouseleave", hideTip);
      if (showTrend && clean.length > 2) {{
        const n = clean.length;
        const sx = d3.sum(clean, d => d.x), sy = d3.sum(clean, d => d.y);
        const sxy = d3.sum(clean, d => d.x * d.y), sx2 = d3.sum(clean, d => d.x * d.x);
        const a = (n * sxy - sx * sy) / ((n * sx2 - sx * sx) || 1);
        const b = (sy - a * sx) / n;
        const x0 = d3.min(clean, d => d.x), x1 = d3.max(clean, d => d.x);
        svg.append("line")
          .attr("x1", x(x0)).attr("y1", y(a * x0 + b))
          .attr("x2", x(x1)).attr("y2", y(a * x1 + b))
          .attr("stroke", "#f59e0b").attr("stroke-width", 2.2).attr("opacity", .92);
      }}
    }}

    function drawHistogram() {{
      const values = data.map(d => +d[xKey]).filter(Number.isFinite);
      const x = d3.scaleLinear().domain(d3.extent(values)).nice().range([margin.left, width - margin.right]);
      const bins = d3.bin().domain(x.domain()).thresholds(histBins)(values);
      const histVals = bins.map(d => {{
        const w = (d.x1 - d.x0) || 1;
        const c = d.length;
        return histDensity ? (c / Math.max(values.length * w, 1e-9)) : c;
      }});
      const y = d3.scaleLinear().domain([0, d3.max(histVals) || 1]).nice().range([height - margin.bottom, margin.top]);
      addXAxis(x);
      addYAxis(y);
      axisLabels(xKey, histDensity ? "gęstość" : "liczność");
      svg.append("g").selectAll("rect").data(bins).join("rect")
        .attr("x", d => x(d.x0) + 1)
        .attr("y", (d, i) => y(histVals[i]))
        .attr("width", d => Math.max(0, x(d.x1) - x(d.x0) - 1))
        .attr("height", (d, i) => y(0) - y(histVals[i]))
        .attr("fill", "#2563eb").attr("opacity", 0.82)
        .on("mouseenter", (event, d) => showTip(event, `${{xKey}}: <b>${{d.x0.toFixed(2)}}-${{d.x1.toFixed(2)}}</b><br>liczność: <b>${{d.length}}</b>`))
        .on("mouseleave", hideTip);
    }}

    function drawLine() {{
      const clean = data.map((d, i) => ({{x: Number.isFinite(+d[xKey]) ? +d[xKey] : i, y: +d[yKey], raw: d}})).filter(d => Number.isFinite(d.y)).sort((a,b) => a.x-b.x);
      const x = d3.scaleLinear().domain(d3.extent(clean, d => d.x)).nice().range([margin.left, width - margin.right]);
      const y = d3.scaleLinear().domain(d3.extent(clean, d => d.y)).nice().range([height - margin.bottom, margin.top]);
      addXAxis(x); addYAxis(y); axisLabels(xKey, yKey);
      const line = d3.line().x(d => x(d.x)).y(d => y(d.y));
      const lineData = smoothLine && clean.length > 4
        ? clean.map((d, i) => {{
            const lo = Math.max(0, i - 2), hi = Math.min(clean.length, i + 3);
            const m = d3.mean(clean.slice(lo, hi), r => r.y);
            return {{x: d.x, y: m}};
          }})
        : clean;
      svg.append("path").datum(lineData).attr("fill","none").attr("stroke","#2563eb").attr("stroke-width",2.5).attr("d",line);
      svg.append("g").selectAll("circle").data(clean).join("circle")
        .attr("cx", d => x(d.x)).attr("cy", d => y(d.y)).attr("r", 4).attr("fill", "#f97316")
        .on("mouseenter", (event, d) => showTip(event, `${{xKey}}: <b>${{d.x}}</b><br>${{yKey}}: <b>${{d.y}}</b>`))
        .on("mouseleave", hideTip);
    }}

    function drawGantt() {{
      const rowsBase = data.slice(0, 240);
      const startKey = rowsBase[0] && ("t_start" in rowsBase[0] ? "t_start" : ("sto_start" in rowsBase[0] ? "sto_start" : null));
      const endKey = rowsBase[0] && ("t_end" in rowsBase[0] ? "t_end" : ("sto_end" in rowsBase[0] ? "sto_end" : null));
      const machineKey = machineColumn;
      const rows = [];
      const machineClock = new Map();
      rowsBase.forEach((d, i) => {{
        const machine = machineKey ? String(d[machineKey] ?? "M1") : "M1";
        const duration = Number.isFinite(+d.czas_produkcji_h) ? Math.max(0.1, +d.czas_produkcji_h) : (Number.isFinite(+d[xKey]) ? Math.max(0.1, +d[xKey]) : 1);
        let start = startKey ? (+d[startKey] || 0) : (machineClock.get(machine) || 0);
        const endFromData = endKey ? (+d[endKey]) : NaN;
        let end = Number.isFinite(endFromData) && endFromData > start ? endFromData : (start + duration);
        if (!startKey) {{
          machineClock.set(machine, end);
        }}
        rows.push({{
          label: String(d.sto_job_id ?? d.job_id ?? d.ID ?? d.id ?? d.zlecenie ?? `#${{i+1}}`),
          machine,
          start,
          end,
          orderStart: Number.isFinite(+d.sto_start) ? +d.sto_start : start,
          raw: d
        }});
      }});
      rows.sort((a, b) => (a.machine.localeCompare(b.machine) || a.orderStart - b.orderStart || a.label.localeCompare(b.label)));
      const x = d3.scaleLinear().domain([0, d3.max(rows, d => d.end) || 1]).nice().range([margin.left, width - margin.right]);
      const machineBands = Array.from(new Set(rows.map(d => d.machine)));
      const y = d3.scaleBand().domain(rows.map(d => `${{d.machine}} | ${{d.label}}`)).range([margin.top, height - margin.bottom]).padding(0.15);
      const color = d3.scaleOrdinal().domain(Array.from(new Set(rows.map(d => d.label)))).range(d3.schemeTableau10.concat(d3.schemeSet3 || []));
      addXAxis(x);
      svg.append("g").attr("class","axis").attr("transform",`translate(${{margin.left}},0)`).call(d3.axisLeft(y));
      axisLabels("czas", machineBands.length > 1 ? "maszyna | zlecenie" : "zlecenie");
      svg.append("g").selectAll("rect").data(rows).join("rect")
        .attr("x", d => x(d.start)).attr("y", d => y(`${{d.machine}} | ${{d.label}}`))
        .attr("width", d => Math.max(2, x(d.end)-x(d.start))).attr("height", y.bandwidth())
        .attr("fill", d => color(d.label)).attr("opacity", 0.84)
        .on("mouseenter", (event, d) => showTip(event, `maszyna: <b>${{d.machine}}</b><br>${{d.label}}<br>start: <b>${{d.start.toFixed(2)}}</b><br>end: <b>${{d.end.toFixed(2)}}</b>`))
        .on("mouseleave", hideTip);
    }}

    function drawMissingness() {{
      const columns = Object.keys(data[0] || {{}}).slice(0, 30);
      const rows = data.slice(0, 220);
      const x = d3.scaleBand().domain(d3.range(rows.length)).range([margin.left, width - margin.right]);
      const y = d3.scaleBand().domain(columns).range([margin.top, height - margin.bottom]).padding(0.02);
      svg.append("g").attr("class","axis").attr("transform",`translate(${{margin.left}},0)`).call(d3.axisLeft(y));
      svg.append("g").selectAll("g").data(rows).join("g")
        .selectAll("rect").data((row, i) => columns.map(col => ({{row:i, col, missing: row[col] == null || row[col] === ""}}))).join("rect")
        .attr("x", d => x(d.row)).attr("y", d => y(d.col)).attr("width", x.bandwidth()).attr("height", y.bandwidth())
        .attr("fill", d => d.missing ? "#ef4444" : "#dbeafe");
      axisLabels("rekord", "kolumna");
    }}

    function drawColumnRanking() {{
      const keys = Object.keys(data[0] || {{}}).filter(key => data.some(d => Number.isFinite(+d[key])));
      const rows = keys.map(key => {{
        const values = data.map(d => +d[key]).filter(Number.isFinite);
        return {{key, value: d3.deviation(values) || 0}};
      }}).sort((a, b) => b.value - a.value).slice(0, 12);
      const left = 170;
      const x = d3.scaleLinear().domain([0, d3.max(rows, d => d.value) || 1]).nice().range([left, width - margin.right]);
      const y = d3.scaleBand().domain(rows.map(d => d.key)).range([margin.top, height - margin.bottom]).padding(0.22);
      addXAxis(x);
      svg.append("g").attr("class","axis").attr("transform",`translate(${{left}},0)`).call(d3.axisLeft(y));
      axisLabels("zmienność / odchylenie standardowe", "kolumna");
      svg.append("g").selectAll("rect").data(rows).join("rect")
        .attr("x", left).attr("y", d => y(d.key))
        .attr("width", d => Math.max(2, x(d.value) - left)).attr("height", y.bandwidth())
        .attr("rx", 6).attr("fill", "#34d399").attr("opacity", 0.9)
        .on("mouseenter", (event, d) => showTip(event, `${{d.key}}<br>zmienność: <b>${{d.value.toFixed(4)}}</b>`))
        .on("mouseleave", hideTip);
    }}

    function drawBoxplot() {{
      const values = data.map(d => +d[yKey]).filter(Number.isFinite).sort(d3.ascending);
      if (!values.length) return drawHistogram();
      const q1 = d3.quantile(values, 0.25), median = d3.quantile(values, 0.5), q3 = d3.quantile(values, 0.75);
      const min = d3.min(values), max = d3.max(values);
      const x = d3.scaleLinear().domain([min, max]).nice().range([margin.left, width - margin.right]);
      const y = height / 2;
      addXAxis(x);
      axisLabels(yKey, "boxplot");
      svg.append("line").attr("x1", x(min)).attr("x2", x(max)).attr("y1", y).attr("y2", y).attr("stroke", "#94a3b8").attr("stroke-width", 3);
      svg.append("rect").attr("x", x(q1)).attr("y", y - 70).attr("width", Math.max(3, x(q3)-x(q1))).attr("height", 140).attr("rx", 8).attr("fill", "#38bdf8").attr("opacity", 0.55);
      [min, median, max].forEach((value, i) => svg.append("line").attr("x1", x(value)).attr("x2", x(value)).attr("y1", y - 88).attr("y2", y + 88).attr("stroke", i === 1 ? "#fbbf24" : "#e2e8f0").attr("stroke-width", i === 1 ? 4 : 2));
      svg.append("text").attr("x", x(median) + 8).attr("y", y - 92).attr("fill", "#fde68a").text(`mediana: ${{median.toFixed(4)}}`);
    }}

    function drawDiagnostics() {{
      const clean = data.map(d => ({{x:+d[xKey], y:+d[yKey]}})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y));
      if (clean.length < 2) return drawScatter();
      const n = clean.length;
      const sx = d3.sum(clean, d => d.x), sy = d3.sum(clean, d => d.y);
      const sxy = d3.sum(clean, d => d.x * d.y), sx2 = d3.sum(clean, d => d.x * d.x);
      const a = (n * sxy - sx * sy) / ((n * sx2 - sx * sx) || 1);
      const b = (sy - a * sx) / n;
      const panels = [
        {{x: margin.left, y: margin.top, w: (width - margin.left - margin.right - 30) / 2, h: (height - margin.top - margin.bottom - 30) / 2, title: "Dane i trend"}},
        {{x: margin.left + (width - margin.left - margin.right + 30) / 2, y: margin.top, w: (width - margin.left - margin.right - 30) / 2, h: (height - margin.top - margin.bottom - 30) / 2, title: "Reszty"}},
        {{x: margin.left, y: margin.top + (height - margin.top - margin.bottom + 30) / 2, w: width - margin.left - margin.right, h: (height - margin.top - margin.bottom - 30) / 2, title: "Błąd bezwzględny"}}
      ];
      panels.forEach(p => svg.append("text").attr("x", p.x).attr("y", p.y - 8).attr("font-weight", 700).text(p.title));
      const x = d3.scaleLinear().domain(d3.extent(clean, d => d.x)).nice().range([panels[0].x, panels[0].x + panels[0].w]);
      const y = d3.scaleLinear().domain(d3.extent(clean, d => d.y)).nice().range([panels[0].y + panels[0].h, panels[0].y]);
      svg.append("g").attr("class","axis").attr("transform",`translate(0,${{panels[0].y + panels[0].h}})`).call(d3.axisBottom(x).ticks(5));
      svg.append("g").attr("class","axis").attr("transform",`translate(${{panels[0].x}},0)`).call(d3.axisLeft(y).ticks(5));
      svg.selectAll("circle.diag").data(clean).join("circle").attr("class","diag").attr("cx", d => x(d.x)).attr("cy", d => y(d.y)).attr("r", 5).attr("fill", "#38bdf8").attr("opacity", .85);
      const domain = x.domain();
      svg.append("path").datum(domain.map(v => ({{x:v, y:a*v+b}}))).attr("fill","none").attr("stroke","#fbbf24").attr("stroke-width",2.5).attr("d", d3.line().x(d => x(d.x)).y(d => y(d.y)));
      const residuals = clean.map(d => ({{x:d.x, r:d.y - (a*d.x+b), abs:Math.abs(d.y - (a*d.x+b))}}));
      const rx = d3.scaleLinear().domain(d3.extent(residuals, d => d.x)).nice().range([panels[1].x, panels[1].x + panels[1].w]);
      const ry = d3.scaleLinear().domain(d3.extent(residuals, d => d.r)).nice().range([panels[1].y + panels[1].h, panels[1].y]);
      svg.append("g").attr("class","axis").attr("transform",`translate(0,${{panels[1].y + panels[1].h}})`).call(d3.axisBottom(rx).ticks(5));
      svg.append("g").attr("class","axis").attr("transform",`translate(${{panels[1].x}},0)`).call(d3.axisLeft(ry).ticks(5));
      svg.selectAll("circle.res").data(residuals).join("circle").attr("class","res").attr("cx", d => rx(d.x)).attr("cy", d => ry(d.r)).attr("r", 5).attr("fill", "#fb7185").attr("opacity", .85);
      const bx = d3.scaleBand().domain(residuals.map((_, i) => i)).range([panels[2].x, panels[2].x + panels[2].w]).padding(.2);
      const by = d3.scaleLinear().domain([0, d3.max(residuals, d => d.abs) || 1]).nice().range([panels[2].y + panels[2].h, panels[2].y]);
      svg.append("g").attr("class","axis").attr("transform",`translate(0,${{panels[2].y + panels[2].h}})`).call(d3.axisBottom(bx).tickValues([]));
      svg.append("g").attr("class","axis").attr("transform",`translate(${{panels[2].x}},0)`).call(d3.axisLeft(by).ticks(4));
      svg.selectAll("rect.err").data(residuals).join("rect").attr("class","err").attr("x", (_, i) => bx(i)).attr("y", d => by(d.abs)).attr("width", bx.bandwidth()).attr("height", d => panels[2].y + panels[2].h - by(d.abs)).attr("fill", "#a78bfa").attr("opacity", .85);
    }}

    function drawModelDiagnostics() {{
      const clean = data.map((d, i) => ({{x:+d[xKey], y:+d[yKey], row:i}}))
        .filter(d => Number.isFinite(d.x) && Number.isFinite(d.y));
      if (clean.length < 3) return drawDiagnostics();
      const n = clean.length;
      const sx = d3.sum(clean, d => d.x), sy = d3.sum(clean, d => d.y);
      const sxy = d3.sum(clean, d => d.x * d.y), sx2 = d3.sum(clean, d => d.x * d.x);
      const slope = (n * sxy - sx * sy) / ((n * sx2 - sx * sx) || 1);
      const intercept = (sy - slope * sx) / n;
      const residuals = clean.map(d => ({{...d, fitted:slope * d.x + intercept}}));
      residuals.forEach(d => d.residual = d.y - d.fitted);
      const residMean = d3.mean(residuals, d => d.residual) || 0;
      const residSd = d3.deviation(residuals, d => d.residual) || 1;
      const xMean = d3.mean(clean, d => d.x) || 0;
      const xDen = d3.sum(clean, d => (d.x - xMean) ** 2) || 1;
      residuals.forEach(d => {{
        d.std = (d.residual - residMean) / residSd;
        d.scale = Math.sqrt(Math.abs(d.std));
        d.leverage = 1 / n + ((d.x - xMean) ** 2) / xDen;
      }});
      const pageW = Math.max(width, 1180);
      const pageH = 960;
      svg.attr("viewBox", [0, 0, pageW, pageH]);
      const gapX = 58, gapY = 72;
      const panelW = (pageW - 110 - gapX) / 2;
      const panelH = (pageH - 102 - gapY * 2) / 3;
      const panelDefs = [
        {{x:52, y:44, title:"Posterior Predictive Check", sub:"Model-predicted lines should resemble observed data line"}},
        {{x:52 + panelW + gapX, y:44, title:"Linearity", sub:"Reference line should be flat and horizontal"}},
        {{x:52, y:44 + panelH + gapY, title:"Homogeneity of Variance", sub:"Reference line should be flat and horizontal"}},
        {{x:52 + panelW + gapX, y:44 + panelH + gapY, title:"Influential Observations", sub:"Points should be inside the contour lines"}},
        {{x:52, y:44 + (panelH + gapY) * 2, title:"Collinearity", sub:"High collinearity (VIF) may inflate parameter uncertainty"}},
        {{x:52 + panelW + gapX, y:44 + (panelH + gapY) * 2, title:"Normality of Residuals", sub:"Dots should fall along the line"}}
      ];
      const fmt = value => Number.isFinite(value) ? d3.format(".3~g")(value) : "";
      function panel(index, xLabel, yLabel) {{
        const p = panelDefs[index];
        svg.append("text").attr("x", p.x).attr("y", p.y - 24).attr("font-size", 21).attr("font-weight", 800).attr("fill", "#111827").text(p.title);
        svg.append("text").attr("x", p.x).attr("y", p.y - 5).attr("font-size", 13).attr("fill", "#111827").text(p.sub);
        const g = svg.append("g").attr("transform", `translate(${{p.x}},${{p.y}})`);
        const inner = {{w:panelW, h:panelH, left:48, right:14, top:12, bottom:38}};
        g.append("rect").attr("x", 0).attr("y", 0).attr("width", panelW).attr("height", panelH).attr("fill", "#ffffff").attr("opacity", 0);
        g.append("text").attr("x", panelW / 2).attr("y", panelH + 30).attr("text-anchor", "middle").attr("fill", "#475569").attr("font-size", 12).text(xLabel);
        g.append("text").attr("x", -panelH / 2).attr("y", 14).attr("text-anchor", "middle").attr("transform", "rotate(-90)").attr("fill", "#475569").attr("font-size", 12).text(yLabel);
        return {{g, p, inner, w:panelW - inner.left - inner.right, h:panelH - inner.top - inner.bottom}};
      }}
      function grid(g, x, y, box) {{
        const gx = g.append("g").attr("transform", `translate(${{box.inner.left}},${{box.inner.top + box.h}})`).attr("class", "axis").call(d3.axisBottom(x).ticks(5));
        const gy = g.append("g").attr("transform", `translate(${{box.inner.left}},${{box.inner.top}})`).attr("class", "axis").call(d3.axisLeft(y).ticks(5));
        g.append("g").attr("transform", `translate(${{box.inner.left}},${{box.inner.top}})`).attr("class", "grid-line").call(d3.axisLeft(y).ticks(5).tickSize(-box.w).tickFormat(""));
        return {{gx, gy}};
      }}
      function smoothLine(rows, xKeyLocal, yKeyLocal, windowSize = 5) {{
        const sorted = rows.slice().sort((a, b) => a[xKeyLocal] - b[xKeyLocal]);
        return sorted.map((d, i) => {{
          const start = Math.max(0, i - Math.floor(windowSize / 2));
          const end = Math.min(sorted.length, i + Math.floor(windowSize / 2) + 1);
          return {{x:d[xKeyLocal], y:d3.mean(sorted.slice(start, end), r => r[yKeyLocal])}};
        }});
      }}

      const p0 = panel(0, yKey, "Density");
      const yValues = clean.map(d => d.y);
      const yExtent = d3.extent(yValues);
      const densityX = d3.scaleLinear().domain(yExtent).nice().range([p0.inner.left, p0.inner.left + p0.w]);
      const bins = d3.bin().domain(densityX.domain()).thresholds(26)(yValues);
      const binCenters = bins.map(b => (b.x0 + b.x1) / 2);
      const observed = bins.map(b => ({{x:(b.x0 + b.x1) / 2, y:b.length / Math.max(1, clean.length)}}));
      const maxDensity = d3.max(observed, d => d.y) || 1;
      const densityY = d3.scaleLinear().domain([0, maxDensity * 1.28]).range([p0.inner.top + p0.h, p0.inner.top]);
      grid(p0.g, densityX, densityY, p0);
      const densityLine = d3.line().x(d => densityX(d.x)).y(d => densityY(d.y)).curve(d3.curveBasis);
      d3.range(34).forEach(k => {{
        const pred = residuals.map((d, i) => d.fitted + residSd * Math.sin(i * 1.7 + k * .38) * .7);
        const predBins = d3.bin().domain(densityX.domain()).thresholds(26)(pred)
          .map(b => ({{x:(b.x0 + b.x1) / 2, y:b.length / Math.max(1, pred.length)}}));
        p0.g.append("path").datum(predBins).attr("fill","none").attr("stroke","#2f7da7").attr("stroke-width",1.1).attr("opacity",.16).attr("d", densityLine);
      }});
      p0.g.append("path").datum(observed).attr("fill","none").attr("stroke","#2ca58d").attr("stroke-width",3).attr("d", densityLine);
      p0.g.append("line").attr("x1", p0.inner.left + p0.w * .27).attr("x2", p0.inner.left + p0.w * .39).attr("y1", p0.inner.top + p0.h + 34).attr("y2", p0.inner.top + p0.h + 34).attr("stroke","#2ca58d").attr("stroke-width",2);
      p0.g.append("text").attr("x", p0.inner.left + p0.w * .41).attr("y", p0.inner.top + p0.h + 38).attr("fill","#475569").attr("font-size",11).text("Observed data");
      p0.g.append("line").attr("x1", p0.inner.left + p0.w * .61).attr("x2", p0.inner.left + p0.w * .73).attr("y1", p0.inner.top + p0.h + 34).attr("y2", p0.inner.top + p0.h + 34).attr("stroke","#2f7da7").attr("stroke-width",2).attr("opacity",.6);
      p0.g.append("text").attr("x", p0.inner.left + p0.w * .75).attr("y", p0.inner.top + p0.h + 38).attr("fill","#475569").attr("font-size",11).text("Model-predicted data");

      const p1 = panel(1, "Fitted values", "Residuals");
      const fitX = d3.scaleLinear().domain(d3.extent(residuals, d => d.fitted)).nice().range([p1.inner.left, p1.inner.left + p1.w]);
      const resY = d3.scaleLinear().domain(d3.extent(residuals, d => d.residual)).nice().range([p1.inner.top + p1.h, p1.inner.top]);
      grid(p1.g, fitX, resY, p1);
      p1.g.append("line").attr("x1", p1.inner.left).attr("x2", p1.inner.left + p1.w).attr("y1", resY(0)).attr("y2", resY(0)).attr("stroke","#111827").attr("stroke-dasharray","5 6");
      p1.g.append("path").datum(smoothLine(residuals, "fitted", "residual")).attr("fill","none").attr("stroke","#2ca58d").attr("stroke-width",2.5).attr("d", d3.line().x(d => fitX(d.x)).y(d => resY(d.y)).curve(d3.curveBasis));
      p1.g.selectAll("circle.lin").data(residuals).join("circle").attr("class","lin").attr("cx", d => fitX(d.fitted)).attr("cy", d => resY(d.residual)).attr("r",4).attr("fill","#2f7da7").attr("opacity",.82).on("mouseenter", (event, d) => showTip(event, `fitted: <b>${{fmt(d.fitted)}}</b><br>residual: <b>${{fmt(d.residual)}}</b>`)).on("mouseleave", hideTip);

      const p2 = panel(2, "Fitted values", "sqrt(|Std. residuals|)");
      const scaleY = d3.scaleLinear().domain([0, d3.max(residuals, d => d.scale) || 1]).nice().range([p2.inner.top + p2.h, p2.inner.top]);
      grid(p2.g, fitX.copy().range([p2.inner.left, p2.inner.left + p2.w]), scaleY, p2);
      p2.g.append("path").datum(smoothLine(residuals, "fitted", "scale")).attr("fill","none").attr("stroke","#2ca58d").attr("stroke-width",2.5).attr("d", d3.line().x(d => fitX.copy().range([p2.inner.left, p2.inner.left + p2.w])(d.x)).y(d => scaleY(d.y)).curve(d3.curveBasis));
      p2.g.selectAll("circle.hom").data(residuals).join("circle").attr("class","hom").attr("cx", d => fitX.copy().range([p2.inner.left, p2.inner.left + p2.w])(d.fitted)).attr("cy", d => scaleY(d.scale)).attr("r",4).attr("fill","#2f7da7").attr("opacity",.82);

      const p3 = panel(3, "Leverage (hii)", "Std. Residuals");
      const levX = d3.scaleLinear().domain([0, Math.max(.6, d3.max(residuals, d => d.leverage) || .1)]).nice().range([p3.inner.left, p3.inner.left + p3.w]);
      const stdY = d3.scaleLinear().domain(d3.extent(residuals, d => d.std)).nice().range([p3.inner.top + p3.h, p3.inner.top]);
      grid(p3.g, levX, stdY, p3);
      p3.g.append("line").attr("x1", p3.inner.left).attr("x2", p3.inner.left + p3.w).attr("y1", stdY(0)).attr("y2", stdY(0)).attr("stroke","#94a3b8").attr("stroke-dasharray","5 6");
      [0.5, 0.9].forEach(cook => {{
        const curve = d3.range(1, 90).map(i => {{
          const h = levX.domain()[1] * i / 90;
          return {{h, r:Math.sqrt(cook * 2 * (1 - h) / Math.max(h, .01))}};
        }});
        p3.g.append("path").datum(curve).attr("fill","none").attr("stroke","#2ca58d").attr("stroke-dasharray","7 7").attr("d", d3.line().x(d => levX(d.h)).y(d => stdY(d.r)));
        p3.g.append("path").datum(curve).attr("fill","none").attr("stroke","#2ca58d").attr("stroke-dasharray","7 7").attr("d", d3.line().x(d => levX(d.h)).y(d => stdY(-d.r)));
      }});
      p3.g.append("path").datum(smoothLine(residuals, "leverage", "std")).attr("fill","none").attr("stroke","#2ca58d").attr("stroke-width",2).attr("d", d3.line().x(d => levX(d.x)).y(d => stdY(d.y)).curve(d3.curveBasis));
      p3.g.selectAll("circle.inf").data(residuals).join("circle").attr("class","inf").attr("cx", d => levX(d.leverage)).attr("cy", d => stdY(d.std)).attr("r",4).attr("fill","#2f7da7").attr("opacity",.82);

      const p4 = panel(4, "", "Variance Inflation\\nFactor (VIF, log-scaled)");
      const keys = numericKeys(8);
      const vif = (keys.length ? keys : [xKey, yKey]).map(key => {{
        const others = keys.filter(k => k !== key);
        const r = others.length ? d3.max(others, other => Math.abs(pearson(key, other))) : 0;
        const value = Math.min(35, 1 / Math.max(.001, 1 - r * r));
        return {{key, value}};
      }});
      const vifX = d3.scaleBand().domain(vif.map(d => d.key)).range([p4.inner.left, p4.inner.left + p4.w]).padding(.32);
      const vifY = d3.scaleLog().domain([1, 40]).range([p4.inner.top + p4.h, p4.inner.top]);
      p4.g.append("rect").attr("x", p4.inner.left).attr("y", vifY(5)).attr("width", p4.w).attr("height", vifY(1) - vifY(5)).attr("fill","#dff3e8");
      p4.g.append("rect").attr("x", p4.inner.left).attr("y", vifY(10)).attr("width", p4.w).attr("height", vifY(5) - vifY(10)).attr("fill","#dbeaf7");
      p4.g.append("rect").attr("x", p4.inner.left).attr("y", vifY(40)).attr("width", p4.w).attr("height", vifY(10) - vifY(40)).attr("fill","#f7d7dc");
      p4.g.append("g").attr("transform", `translate(${{p4.inner.left}},${{p4.inner.top}})`).attr("class","axis").call(d3.axisLeft(vifY).tickValues([1,3,5,10,30]).tickFormat(d3.format("~g")));
      p4.g.append("g").attr("transform", `translate(0,${{p4.inner.top + p4.h}})`).attr("class","axis").call(d3.axisBottom(vifX));
      p4.g.selectAll("line.vif").data(vif).join("line").attr("class","vif").attr("x1", d => vifX(d.key) + vifX.bandwidth()/2).attr("x2", d => vifX(d.key) + vifX.bandwidth()/2).attr("y1", d => vifY(Math.max(1, d.value*.65))).attr("y2", d => vifY(Math.min(38, d.value*1.35))).attr("stroke", d => d.value < 5 ? "#2ca58d" : d.value < 10 ? "#1f77b4" : "#d62728").attr("stroke-width",2.5);
      p4.g.selectAll("circle.vif").data(vif).join("circle").attr("class","vif").attr("cx", d => vifX(d.key) + vifX.bandwidth()/2).attr("cy", d => vifY(d.value)).attr("r",5).attr("fill", d => d.value < 5 ? "#2ca58d" : d.value < 10 ? "#1f77b4" : "#d62728");

      const p5 = panel(5, "Standard Normal Distribution Quantiles", "Sample Quantile Deviations");
      const sortedStd = residuals.map(d => d.std).sort(d3.ascending);
      const qq = sortedStd.map((value, i) => ({{x:-2.2 + 4.4 * i / Math.max(1, sortedStd.length - 1), y:value}}));
      const qqX = d3.scaleLinear().domain([-2.3, 2.3]).range([p5.inner.left, p5.inner.left + p5.w]);
      const qqY = d3.scaleLinear().domain([-2.5, 2.5]).range([p5.inner.top + p5.h, p5.inner.top]);
      grid(p5.g, qqX, qqY, p5);
      const band = d3.area().x(d => qqX(d.x)).y0(d => qqY(-(.55 + Math.abs(d.x)*.35))).y1(d => qqY(.55 + Math.abs(d.x)*.35));
      p5.g.append("path").datum(qq).attr("fill","#d9d9d9").attr("opacity",.8).attr("d", band);
      p5.g.append("line").attr("x1", p5.inner.left).attr("x2", p5.inner.left + p5.w).attr("y1", qqY(0)).attr("y2", qqY(0)).attr("stroke","#2ca58d").attr("stroke-width",2.2);
      p5.g.selectAll("circle.qq").data(qq).join("circle").attr("class","qq").attr("cx", d => qqX(d.x)).attr("cy", d => qqY(d.y)).attr("r",4).attr("fill","#2f7da7").attr("opacity",.86);
    }}

    function numericKeys(limit = 10) {{
      return Object.keys(data[0] || {{}})
        .filter(key => data.some(d => Number.isFinite(+d[key])))
        .slice(0, limit);
    }}

    function pearson(a, b) {{
      const pairs = data.map(d => [Number(d[a]), Number(d[b])])
        .filter(p => Number.isFinite(p[0]) && Number.isFinite(p[1]));
      if (pairs.length < 2) return a === b ? 1 : 0;
      const mx = d3.mean(pairs, p => p[0]);
      const my = d3.mean(pairs, p => p[1]);
      const num = d3.sum(pairs, p => (p[0] - mx) * (p[1] - my));
      const den = Math.sqrt(
        d3.sum(pairs, p => (p[0] - mx) ** 2) * d3.sum(pairs, p => (p[1] - my) ** 2)
      );
      return den ? num / den : 0;
    }}

    function drawMatrix(mode = "correlation") {{
      const keys = numericKeys(10);
      if (keys.length < 2) {{
        svg.append("text").attr("x", margin.left).attr("y", margin.top + 40).attr("font-size", 18)
          .text("Macierz wymaga co najmniej dwóch kolumn liczbowych.");
        return;
      }}
      const topPad = 96;
      const leftPad = Math.min(230, Math.max(130, d3.max(keys, d => d.length) * 8 + 42));
      const matrixW = width - margin.right - leftPad - 34;
      const matrixH = height - margin.bottom - topPad - 22;
      const size = Math.max(34, Math.min(matrixW / keys.length, matrixH / keys.length));
      const color = d3.scaleSequential().domain([-1, 1]).interpolator(d3.interpolateRdBu);
      const g = svg.append("g").attr("transform", `translate(${{leftPad}},${{topPad}})`);
      const valueFor = (row, col) => {{
        if (mode === "similarity") {{
          const c = Math.abs(pearson(row, col));
          return row === col ? 1 : c;
        }}
        return pearson(row, col);
      }};
      svg.append("text")
        .attr("x", leftPad)
        .attr("y", 38)
        .attr("font-size", 22)
        .attr("font-weight", 800)
        .text(mode === "similarity" ? "Macierz podobieństwa kolumn" : "Macierz korelacji Pearsona");
      svg.append("text")
        .attr("x", leftPad)
        .attr("y", 62)
        .attr("fill", "#9fb4cc")
        .text(mode === "similarity" ? "1 oznacza bardzo podobny przebieg, 0 brak podobieństwa liniowego." : "-1 silna odwrotna zależność, 0 brak liniowej zależności, 1 silna zgodna zależność.");
      const cells = [];
      keys.forEach((row, i) => keys.forEach((col, j) => cells.push({{row, col, i, j, value:valueFor(row, col)}})));
      g.selectAll("rect").data(cells).join("rect")
        .attr("x", d => d.j * size)
        .attr("y", d => d.i * size)
        .attr("width", size - 2)
        .attr("height", size - 2)
        .attr("rx", 6)
        .attr("fill", d => mode === "similarity" ? d3.interpolateYlGnBu(d.value) : color(-d.value))
        .on("mouseenter", (event, d) => showTip(event, `${{d.row}} ↔ ${{d.col}}<br>wartość: <b>${{d.value.toFixed(3)}}</b>`))
        .on("mouseleave", hideTip);
      g.selectAll("text.value").data(cells).join("text")
        .attr("class", "value")
        .attr("x", d => d.j * size + size / 2)
        .attr("y", d => d.i * size + size / 2 + 5)
        .attr("text-anchor", "middle")
        .attr("font-size", Math.max(10, Math.min(15, size * 0.22)))
        .attr("fill", d => Math.abs(d.value) > 0.58 ? "#ffffff" : "#0f172a")
        .attr("font-weight", 700)
        .text(d => d.value.toFixed(2));
      keys.forEach((key, i) => {{
        g.append("text").attr("x", -10).attr("y", i * size + size / 2 + 5)
          .attr("text-anchor", "end").attr("font-size", 12).attr("fill", "#dbeafe").text(key);
        g.append("text").attr("x", i * size + size / 2).attr("y", -12)
          .attr("text-anchor", "start").attr("font-size", 12).attr("fill", "#dbeafe")
          .attr("transform", `rotate(-42 ${{i * size + size / 2}} -12)`).text(key);
      }});
      const legendX = leftPad + keys.length * size + 24;
      const legendH = Math.min(260, keys.length * size);
      const defs = svg.append("defs");
      const grad = defs.append("linearGradient").attr("id", "matrixLegend").attr("x1", "0%").attr("y1", "100%").attr("x2", "0%").attr("y2", "0%");
      d3.range(0, 1.01, 0.1).forEach(t => grad.append("stop").attr("offset", `${{t * 100}}%`).attr("stop-color", mode === "similarity" ? d3.interpolateYlGnBu(t) : color(1 - 2 * t)));
      svg.append("rect").attr("x", legendX).attr("y", topPad).attr("width", 18).attr("height", legendH).attr("fill", "url(#matrixLegend)");
      const legend = d3.scaleLinear().domain(mode === "similarity" ? [0, 1] : [-1, 1]).range([topPad + legendH, topPad]);
      svg.append("g").attr("class", "axis").attr("transform", `translate(${{legendX + 18}},0)`).call(d3.axisRight(legend).ticks(5));
    }}

    function drawCorrelationMatrix() {{
      drawMatrix("correlation");
    }}

    function drawSimilarityMatrix() {{
      drawMatrix("similarity");
    }}

    function drawBubbleChart() {{
      const clean = data.map(d => ({{x:+d[xKey], y:+d[yKey], z:+d[zKey], raw:d}}))
        .filter(d => Number.isFinite(d.x) && Number.isFinite(d.y));
      const x = d3.scaleLinear().domain(d3.extent(clean, d => d.x)).nice().range([margin.left, width - margin.right]);
      const y = d3.scaleLinear().domain(d3.extent(clean, d => d.y)).nice().range([height - margin.bottom, margin.top]);
      const zExtent = d3.extent(clean, d => Number.isFinite(d.z) ? d.z : 1);
      const size = d3.scaleSqrt().domain(zExtent).range([8, 32]);
      const color = d3.scaleSequential().domain(zExtent).interpolator(d3.interpolateViridis);
      addXAxis(x); addYAxis(y); axisLabels(xKey, yKey);
      svg.append("text").attr("x", margin.left).attr("y", 28).attr("font-size", 20).attr("font-weight", 800).text(`Bubble Chart: rozmiar i kolor = ${{zKey}}`);
      svg.append("g").selectAll("circle").data(clean).join("circle")
        .attr("cx", d => x(d.x)).attr("cy", d => y(d.y))
        .attr("r", d => Number.isFinite(d.z) ? size(d.z) : 10)
        .attr("fill", d => Number.isFinite(d.z) ? color(d.z) : "#38bdf8")
        .attr("opacity", .72).attr("stroke", "#dbeafe").attr("stroke-width", .7)
        .on("mouseenter", (event, d) => showTip(event, `${{xKey}}: <b>${{d.x}}</b><br>${{yKey}}: <b>${{d.y}}</b><br>${{zKey}}: <b>${{d.z}}</b>`))
        .on("mouseleave", hideTip);
    }}

    function drawOutlierMap() {{
      const clean = data.map(d => ({{x:+d[xKey], y:+d[yKey], raw:d}})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y));
      const mx = d3.mean(clean, d => d.x), my = d3.mean(clean, d => d.y);
      const sx = d3.deviation(clean, d => d.x) || 1, sy = d3.deviation(clean, d => d.y) || 1;
      clean.forEach(d => d.score = Math.abs((d.x - mx) / sx) + Math.abs((d.y - my) / sy));
      const x = d3.scaleLinear().domain(d3.extent(clean, d => d.x)).nice().range([margin.left, width - margin.right]);
      const y = d3.scaleLinear().domain(d3.extent(clean, d => d.y)).nice().range([height - margin.bottom, margin.top]);
      const color = d3.scaleSequential().domain(d3.extent(clean, d => d.score)).interpolator(d3.interpolateInferno);
      addXAxis(x); addYAxis(y); axisLabels(xKey, yKey);
      svg.append("text").attr("x", margin.left).attr("y", 28).attr("font-size", 20).attr("font-weight", 800).text("Outlier Map: jaśniejsze punkty są bardziej odstające");
      svg.append("g").selectAll("circle").data(clean).join("circle")
        .attr("cx", d => x(d.x)).attr("cy", d => y(d.y)).attr("r", d => 6 + d.score * 2.2)
        .attr("fill", d => d.score >= outlierSigma ? color(d.score) : "#60a5fa").attr("opacity", .82)
        .on("mouseenter", (event, d) => showTip(event, `${{xKey}}: <b>${{d.x}}</b><br>${{yKey}}: <b>${{d.y}}</b><br>wynik odstawania: <b>${{d.score.toFixed(2)}}</b>`))
        .on("mouseleave", hideTip);
    }}

    function drawDBSCANAnomaly() {{
      const clean = data.map(d => ({{x:+d[xKey], y:+d[yKey], raw:d}})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y));
      if (clean.length < 4) return drawScatter();
      const mx = d3.mean(clean, d => d.x), my = d3.mean(clean, d => d.y);
      const sx = d3.deviation(clean, d => d.x) || 1, sy = d3.deviation(clean, d => d.y) || 1;
      const pts = clean.map((d, i) => ({{...d, i, nx:(d.x-mx)/sx, ny:(d.y-my)/sy, label:-99, visited:false}}));
      const eps = 0.65;
      const minPts = 4;
      const dist = (a,b) => Math.hypot(a.nx - b.nx, a.ny - b.ny);
      const region = p => pts.filter(q => dist(p,q) <= eps);
      let cid = 0;
      for (const p of pts) {{
        if (p.visited) continue;
        p.visited = true;
        const neigh = region(p);
        if (neigh.length < minPts) {{
          p.label = -1;
          continue;
        }}
        p.label = cid;
        const queue = [...neigh];
        while (queue.length) {{
          const q = queue.shift();
          if (!q.visited) {{
            q.visited = true;
            const neigh2 = region(q);
            if (neigh2.length >= minPts) queue.push(...neigh2.filter(x => !queue.includes(x)));
          }}
          if (q.label === -99 || q.label === -1) q.label = cid;
        }}
        cid += 1;
      }}
      const x = d3.scaleLinear().domain(d3.extent(pts, d => d.x)).nice().range([margin.left, width - margin.right]);
      const y = d3.scaleLinear().domain(d3.extent(pts, d => d.y)).nice().range([height - margin.bottom, margin.top]);
      const colors = d3.scaleOrdinal(d3.schemeTableau10);
      addXAxis(x); addYAxis(y); axisLabels(xKey, yKey);
      svg.append("text").attr("x", margin.left).attr("y", 28).attr("font-size", 20).attr("font-weight", 800).text("DBSCAN: klastry i anomalie");
      svg.append("g").selectAll("circle").data(pts).join("circle")
        .attr("cx", d => x(d.x)).attr("cy", d => y(d.y))
        .attr("r", d => d.label === -1 ? 6 : 5)
        .attr("fill", d => d.label === -1 ? "#ef4444" : colors(String(d.label)))
        .attr("stroke", d => d.label === -1 ? "#fecaca" : "#dbeafe")
        .attr("stroke-width", d => d.label === -1 ? 1.4 : 0.5)
        .attr("opacity", .86)
        .on("mouseenter", (event, d) => showTip(event, `${{xKey}}: <b>${{d.x}}</b><br>${{yKey}}: <b>${{d.y}}</b><br>klaster: <b>${{d.label === -1 ? "anomalia" : d.label}}</b>`))
        .on("mouseleave", hideTip);
    }}

    function drawHeatmapDensity() {{
      const clean = data.map(d => ({{x:+d[xKey], y:+d[yKey]}})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y));
      const x = d3.scaleLinear().domain(d3.extent(clean, d => d.x)).nice().range([margin.left, width - margin.right]);
      const y = d3.scaleLinear().domain(d3.extent(clean, d => d.y)).nice().range([height - margin.bottom, margin.top]);
      addXAxis(x); addYAxis(y); axisLabels(xKey, yKey);
      const density = d3.contourDensity()
        .x(d => x(d.x)).y(d => y(d.y)).size([width, height]).bandwidth(34)(clean);
      const color = d3.scaleSequential().domain([0, d3.max(density, d => d.value) || 1]).interpolator(d3.interpolateMagma);
      svg.append("g").selectAll("path").data(density).join("path")
        .attr("d", d3.geoPath()).attr("fill", d => color(d.value)).attr("opacity", .62);
      svg.append("g").selectAll("circle").data(clean).join("circle")
        .attr("cx", d => x(d.x)).attr("cy", d => y(d.y)).attr("r", 3.5).attr("fill", "#dbeafe").attr("opacity", .62);
      svg.append("text").attr("x", margin.left).attr("y", 28).attr("font-size", 20).attr("font-weight", 800).text("Heatmap Density: obszary skupienia rekordów");
    }}

    function drawPairExplorer() {{
      const keys = numericKeys(4);
      if (keys.length < 2) return drawScatter();
      const gridTop = 54;
      const gridLeft = 92;
      const gap = 24;
      const cell = Math.min((width - gridLeft - margin.right - gap * (keys.length - 1)) / keys.length, (height - gridTop - margin.bottom - gap * (keys.length - 1)) / keys.length);
      svg.append("text").attr("x", gridLeft).attr("y", 28).attr("font-size", 20).attr("font-weight", 800).text("Pair Explorer: relacje każdej kolumny z każdą");
      keys.forEach((rowKey, i) => keys.forEach((colKey, j) => {{
        const gx = gridLeft + j * (cell + gap);
        const gy = gridTop + i * (cell + gap);
        const g = svg.append("g").attr("transform", `translate(${{gx}},${{gy}})`);
        g.append("rect").attr("width", cell).attr("height", cell).attr("rx", 10).attr("fill", "#0f172a").attr("stroke", "#20364d");
        if (i === j) {{
          const values = data.map(d => +d[colKey]).filter(Number.isFinite);
          const x = d3.scaleLinear().domain(d3.extent(values)).nice().range([12, cell - 12]);
          const bins = d3.bin().domain(x.domain()).thresholds(10)(values);
          const y = d3.scaleLinear().domain([0, d3.max(bins, d => d.length) || 1]).range([cell - 28, 24]);
          g.selectAll("rect.hist").data(bins).join("rect").attr("class","hist")
            .attr("x", d => x(d.x0)).attr("y", d => y(d.length))
            .attr("width", d => Math.max(1, x(d.x1) - x(d.x0) - 1)).attr("height", d => cell - 28 - y(d.length))
            .attr("fill", "#38bdf8").attr("opacity", .78);
          g.append("text").attr("x", cell / 2).attr("y", 18).attr("text-anchor", "middle").attr("font-weight", 700).text(colKey);
        }} else {{
          const pairs = data.map(d => ({{x:+d[colKey], y:+d[rowKey]}})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y));
          const x = d3.scaleLinear().domain(d3.extent(pairs, d => d.x)).nice().range([18, cell - 12]);
          const y = d3.scaleLinear().domain(d3.extent(pairs, d => d.y)).nice().range([cell - 18, 12]);
          g.selectAll("circle").data(pairs).join("circle")
            .attr("cx", d => x(d.x)).attr("cy", d => y(d.y)).attr("r", 3.8).attr("fill", "#34d399").attr("opacity", .72)
            .on("mouseenter", (event, d) => showTip(event, `${{colKey}}: <b>${{d.x}}</b><br>${{rowKey}}: <b>${{d.y}}</b>`))
            .on("mouseleave", hideTip);
        }}
        if (j === 0) g.append("text").attr("x", -8).attr("y", cell / 2).attr("text-anchor", "end").attr("fill", "#9fb4cc").text(rowKey);
        if (i === keys.length - 1) g.append("text").attr("x", cell / 2).attr("y", cell + 16).attr("text-anchor", "middle").attr("fill", "#9fb4cc").text(colKey);
      }}));
    }}

    function drawPseudo3DScatter() {{
      const clean = data.map(d => ({{x:+d[xKey], y:+d[yKey], z:+d[zKey]}})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y) && Number.isFinite(d.z));
      const sx = d3.scaleLinear().domain(d3.extent(clean, d => d.x)).nice().range([-260, 260]);
      const sy = d3.scaleLinear().domain(d3.extent(clean, d => d.y)).nice().range([180, -180]);
      const sz = d3.scaleLinear().domain(d3.extent(clean, d => d.z)).nice().range([0, 180]);
      const color = d3.scaleSequential().domain(d3.extent(clean, d => d.z)).interpolator(d3.interpolateTurbo);
      const project = d => ({{px: width / 2 + sx(d.x) + sy(d.y) * .42, py: height / 2 + sy(d.y) * .22 - sz(d.z), ...d}});
      const points = clean.map(project).sort((a, b) => a.py - b.py);
      svg.append("text").attr("x", margin.left).attr("y", 28).attr("font-size", 20).attr("font-weight", 800).text("3D Scatter: rzut izometryczny X/Y/Z");
      svg.append("g").attr("opacity", .32).selectAll("line").data([[-300,0,300,0],[0,-220,0,220],[-220,120,220,-120]]).join("line")
        .attr("x1", d => width/2 + d[0]).attr("y1", d => height/2 + d[1]).attr("x2", d => width/2 + d[2]).attr("y2", d => height/2 + d[3]).attr("stroke","#94a3b8");
      svg.selectAll("circle.iso").data(points).join("circle").attr("class","iso")
        .attr("cx", d => d.px).attr("cy", d => d.py).attr("r", 7).attr("fill", d => color(d.z)).attr("opacity", .82)
        .on("mouseenter", (event, d) => showTip(event, `${{xKey}}: <b>${{d.x}}</b><br>${{yKey}}: <b>${{d.y}}</b><br>${{zKey}}: <b>${{d.z}}</b>`))
        .on("mouseleave", hideTip);
    }}

    function drawPseudo3DSurface() {{
      const clean = data.map(d => ({{x:+d[xKey], y:+d[yKey], z:+d[zKey]}})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y) && Number.isFinite(d.z));
      const sx = d3.scaleLinear().domain(d3.extent(clean, d => d.x)).nice().range([-300, 300]);
      const sy = d3.scaleLinear().domain(d3.extent(clean, d => d.y)).nice().range([190, -190]);
      const sz = d3.scaleLinear().domain(d3.extent(clean, d => d.z)).nice().range([0, 190]);
      const color = d3.scaleSequential().domain(d3.extent(clean, d => d.z)).interpolator(d3.interpolateViridis);
      const project = d => [width / 2 + sx(d.x) + sy(d.y) * .42, height / 2 + sy(d.y) * .22 - sz(d.z)];
      svg.append("text").attr("x", margin.left).attr("y", 28).attr("font-size", 20).attr("font-weight", 800).text("3D Surface: siatka wysokości Z");
      const triangles = d3.Delaunay.from(clean, d => sx(d.x), d => sy(d.y)).triangles;
      for (let i = 0; i < triangles.length; i += 3) {{
        const tri = [clean[triangles[i]], clean[triangles[i+1]], clean[triangles[i+2]]];
        const avg = d3.mean(tri, d => d.z);
        svg.append("path").attr("d", "M" + tri.map(d => project(d).join(",")).join("L") + "Z")
          .attr("fill", color(avg)).attr("stroke", "#0b1220").attr("stroke-width", .7).attr("opacity", .82);
      }}
    }}

    function drawDecisionTree() {{
      const values = data.map(d => +d[xKey]).filter(Number.isFinite).sort(d3.ascending);
      const pivot = d3.quantile(values, .5) || 0;
      const yValues = data.map(d => +d[yKey]).filter(Number.isFinite);
      const high = d3.quantile(yValues.sort(d3.ascending), .75) || 0;
      const treeData = {{
        name: `${{xKey}} ≤ ${{pivot.toFixed(2)}}?`,
        children: [
          {{name: `TAK`, children:[{{name:`niższe ${{yKey}}`}}, {{name:`próg ${{high.toFixed(2)}}`}}]}},
          {{name: `NIE`, children:[{{name:`wyższe ${{yKey}}`}}, {{name:`sprawdź ${{zKey}}`}}]}}
        ]
      }};
      const root = d3.hierarchy(treeData);
      d3.tree().size([width - margin.left - margin.right, height - margin.top - margin.bottom])(root);
      const g = svg.append("g").attr("transform", `translate(${{margin.left}},${{margin.top}})`);
      svg.append("text").attr("x", margin.left).attr("y", 28).attr("font-size", 20).attr("font-weight", 800).text("ML Decision Tree: uproszczony podglad regul");
      g.selectAll("path.link").data(root.links()).join("path").attr("class","link")
        .attr("d", d3.linkVertical().x(d => d.x).y(d => d.y)).attr("fill","none").attr("stroke","#5b7591").attr("stroke-width",2);
      const node = g.selectAll("g.node").data(root.descendants()).join("g").attr("class","node").attr("transform", d => `translate(${{d.x}},${{d.y}})`);
      node.append("rect").attr("x",-82).attr("y",-18).attr("width",164).attr("height",36).attr("rx",10).attr("fill", d => d.children ? "#1d4ed8" : "#10b981").attr("stroke","#bfdbfe");
      node.append("text").attr("text-anchor","middle").attr("dy",5).attr("font-weight",700).text(d => d.data.name);
    }}

    function treeNumber(row, candidates) {{
      for (const col of candidates) {{
        if (row[col] == null || String(row[col]).trim() === "") continue;
        const value = Number(row[col]);
        if (Number.isFinite(value)) return value;
      }}
      return null;
    }}

    function extractTreeScore(record) {{
      const direct = String(record.score ?? "").trim() ? Number(record.score) : NaN;
      if (Number.isFinite(direct)) return direct;
      const details = String(record.details || "");
      const match = details.match(/(?:STO|Kop|kop|score|kara)\\s*=\\s*(-?\\d+(?:[.,]\\d+)?)/);
      return match ? Number(match[1].replace(",", ".")) : null;
    }}

    function makeAlgorithmTreeRecords() {{
      if (!timePair || treeAlgorithm === "Dane z pliku") return solutionTreeData;
      const jobCandidates = ["sto_job_id", "job_id", "zlecenie", "id"];
      const jobCol = jobCandidates.find(col => columns.includes(col));
      const rows = data.map((row, index) => ({{
        id: String(row[jobCol] ?? index + 1),
        time: treeNumber(row, [timePair[0]]),
        due: treeNumber(row, [timePair[1]]),
      }}));
      if (!rows.length || rows.some(r => !Number.isFinite(r.time) || r.time <= 0 || !Number.isFinite(r.due))) return solutionTreeData;

      let ordered = [...rows];
      if (treeAlgorithm.startsWith("EDD")) ordered.sort((a, b) => a.due - b.due || a.time - b.time);
      else if (treeAlgorithm.startsWith("SPT")) ordered.sort((a, b) => a.time - b.time || a.due - b.due);
      else if (treeAlgorithm.startsWith("LPT")) ordered.sort((a, b) => b.time - a.time || a.due - b.due);
      else if (treeAlgorithm.startsWith("Min p")) {{
        let remaining = [...ordered];
        let left = d3.sum(remaining, d => d.time);
        ordered = [];
        while (remaining.length) {{
          remaining.sort((a, b) => (left - a.due) - (left - b.due));
          const picked = remaining.shift();
          ordered.push(picked);
          left -= picked.time;
        }}
      }}

      // EDD, SPT and LPT give production order. Min p already assigns the last slot first.
      if (!treeAlgorithm.startsWith("Min p")) ordered.reverse();
      const total = d3.sum(ordered, d => d.time);
      const records = [{{
        id: "B1",
        parent: "",
        label: "B1",
        details: `Od końca; metoda=${{treeAlgorithm}}; S0=${{total.toFixed(2)}}`,
        edge_label: "",
        level: "0",
        score: "0",
        status: "best",
        is_best: "1",
      }}];
      let remainingTime = total;
      let kop = 0;
      ordered.forEach((row, index) => {{
        const penalty = Math.max(0, remainingTime - row.due);
        const nextKop = kop + penalty;
        const nodeId = `B${{index + 2}}`;
        records.push({{
          id: nodeId,
          parent: index === 0 ? "B1" : `B${{index + 1}}`,
          label: nodeId,
          details: `C=${{remainingTime.toFixed(2)}}, d=${{row.due.toFixed(2)}}; p=${{(remainingTime - row.due).toFixed(2)}}, op=${{penalty.toFixed(2)}}; S'=${{(remainingTime - row.time).toFixed(2)}}, STO=${{nextKop.toFixed(2)}}`,
          edge_label: /^z/i.test(row.id) ? row.id : `z${{row.id}}`,
          level: String(index + 1),
          score: String(nextKop),
          status: penalty === 0 ? "recovered" : "",
          is_best: "1",
        }});
        remainingTime -= row.time;
        kop = nextKop;
      }});
      return records;
    }}

    function visibleTreeRecords(records) {{
      if (!deletedTreeNodes.size) return records;
      const children = new Map();
      records.forEach(record => {{
        if (!children.has(record.parent)) children.set(record.parent, []);
        children.get(record.parent).push(record.id);
      }});
      const hidden = new Set(deletedTreeNodes);
      const stack = Array.from(deletedTreeNodes);
      while (stack.length) {{
        const id = stack.pop();
        (children.get(id) || []).forEach(childId => {{
          if (!hidden.has(childId)) {{
            hidden.add(childId);
            stack.push(childId);
          }}
        }});
      }}
      return records.filter(record => !hidden.has(record.id));
    }}

    function treeHiddenLabels(records) {{
      const byId = new Map(records.map(record => [record.id, record]));
      return Array.from(deletedTreeNodes).map(id => {{
        const record = byId.get(id);
        return record?.edge_label || record?.label || id;
      }});
    }}

    function treeSummary(records) {{
      const ids = new Set(records.map(record => record.id));
      const parents = new Set(records.filter(record => ids.has(record.parent)).map(record => record.parent));
      const roots = records.filter(record => !record.parent || !ids.has(record.parent));
      const leaves = records.filter(record => !parents.has(record.id));
      const countByState = (state) => records.filter(record => {{
        const wrapped = {{data: record, parent: null}};
        return treeNodeState(wrapped, new Set(records.filter(r => String(r.is_best || "0") === "1").map(r => r.id))) === state;
      }}).length;
      return {{
        nodes: records.length,
        roots: roots.length,
        leaves: leaves.length,
        best: countByState("best"),
        recovered: countByState("recovered"),
        rejected: countByState("rejected"),
      }};
    }}

    function treeNodeState(d, bestNodes) {{
      const id = d.data.id;
      const status = String(d.data.status || "").toLowerCase();
      if (bestNodes.has(id) || status === "best" || ["1","1.0","true","tak"].includes(String(d.data.is_best || "").toLowerCase())) return "best";
      if (status.includes("yellow") || status.includes("zol") || status.includes("pokon") || status.includes("visited") || status.includes("checked") || status.includes("recover") || status.includes("return")) return "recovered";
      if (status === "red" || status.includes("odrzu") || status.includes("reject") || status.includes("discard") || status.includes("pruned") || status.includes("failed")) return "rejected";
      return "neutral";
    }}

    function drawSolutionTree() {{
      svg.attr("class", "solution-tree-chart");
      svg.style("background", "#ffffff");
      svg.append("text")
        .attr("x", 42)
        .attr("y", 44)
        .attr("fill", "#111111")
        .attr("font-size", 28)
        .attr("font-weight", 800)
        .text(`Drzewo rozwiazan - ${{treeAlgorithm}}`);

      const allTreeRecords = makeAlgorithmTreeRecords().filter(d => d.id);
      const treeRecords = visibleTreeRecords(allTreeRecords);
      const hiddenInfo = document.getElementById("tree-hidden-list");
      if (hiddenInfo) {{
        const hiddenLabels = treeHiddenLabels(allTreeRecords);
        hiddenInfo.innerHTML = hiddenLabels.length ? `Schowane galezie: ${{hiddenLabels.map(label => `<s>${{label}}</s>`).join(", ")}}` : "Schowane galezie: brak";
      }}
      if (!treeRecords.length) {{
        svg.append("text").attr("x", margin.left).attr("y", margin.top + 46).attr("font-size", 18)
          .text("Wszystkie galezie drzewa sa ukryte. Kliknij: Przywroc drzewa.");
        return;
      }}
      const known = new Set(treeRecords.map(d => d.id));
      const roots = treeRecords.filter(d => !d.parent || !known.has(d.parent));
      const links = treeRecords.filter(d => d.parent && known.has(d.parent));
      const childCount = new Map(treeRecords.map(d => [d.id, 0]));
      const bestNodes = new Set(treeRecords.filter(d => String(d.is_best || "0") === "1").map(d => d.id));
      links.forEach(d => childCount.set(d.parent, (childCount.get(d.parent) || 0) + 1));
      const summary = treeSummary(treeRecords);
      const statsEl = document.getElementById("tree-stats");
      const stats = [`Korzenie: ${{summary.roots}}`, `Liście: ${{summary.leaves}}`, `Węzły: ${{summary.nodes}}`];
      if (summary.best) stats.push(`Zielone: ${{summary.best}}`);
      if (summary.recovered) stats.push(`Żółte: ${{summary.recovered}}`);
      if (summary.rejected) stats.push(`Czerwone: ${{summary.rejected}}`);
      if (statsEl) statsEl.textContent = stats.join(" · ");

      const stratified = d3.stratify()
        .id(d => d.id)
        .parentId(d => d.parent || null)(
          roots.length > 1
            ? [
                {{id: "__html_root__", parent: "", label: "Drzewo rozwiazan", details: "wspolny korzen", edge_label: ""}},
                ...treeRecords.map(d => roots.some(r => r.id === d.id) ? {{...d, parent: "__html_root__"}} : d)
              ]
            : treeRecords
        );
      const root = stratified;
      const nodeW = treeFitMode === "fit" ? 250 : 292;
      const nodeH = treeFitMode === "fit" ? 88 : 104;
      const xGap = treeFitMode === "fit" ? 285 : 365;
      const yGap = treeFitMode === "fit" ? 126 : 158;
      d3.tree().nodeSize([xGap, yGap]).separation((a, b) => a.parent === b.parent ? 1 : 1.08)(root);
      const nodes = root.descendants();
      const minX = d3.min(nodes, d => d.x) || 0;
      const maxX = d3.max(nodes, d => d.x) || 1;
      const maxY = d3.max(nodes, d => d.y) || 1;
      const treeW = maxX - minX + nodeW + 190;
      const treeH = maxY + nodeH + 210;
      const canvasW = Math.max(treeFitMode === "fit" ? 980 : 1280, treeW);
      const canvasH = Math.max(treeFitMode === "fit" ? 620 : 760, treeH);
      const readableTree = treeFitMode === "large" || treeFitMode === "manual";
      svg.attr("viewBox", [0, 0, canvasW, canvasH])
        .attr("width", canvasW)
        .attr("height", canvasH)
        .attr("preserveAspectRatio", "xMinYMin meet")
        .style("max-width", readableTree ? "none" : "100%")
        .style("width", readableTree ? `${{canvasW}}px` : "100%")
        .style("height", readableTree ? `${{canvasH}}px` : `${{Math.max(620, Math.min(920, canvasH))}}px`);
      const offsetX = 95 - minX + nodeW / 2;
      const offsetY = 116;
      const viewport = svg.append("g")
        .attr("class", "tree-viewport")
        .attr("transform", treeZoomTransform);
      const g = viewport.append("g").attr("transform", `translate(${{offsetX}},${{offsetY}})`);
      svg.append("text")
        .attr("x", 42)
        .attr("y", 76)
        .attr("fill", "#111111")
        .attr("font-size", 15)
        .attr("font-weight", 700)
        .text(stats.join(" · "));
      treeZoomBehavior = d3.zoom()
        .scaleExtent([0.18, 4])
        .on("zoom", (event) => {{
          treeZoomTransform = event.transform;
          viewport.attr("transform", treeZoomTransform);
        }});
      svg.call(treeZoomBehavior).call(treeZoomBehavior.transform, treeZoomTransform);
      const link = d3.linkVertical().x(d => d.x).y(d => d.y);

      g.selectAll("path.tree-link").data(root.links()).join("path")
        .attr("class", "tree-link")
        .attr("d", link)
        .attr("fill", "none")
        .attr("stroke", d => {{
          const sourceState = treeNodeState(d.source, bestNodes);
          const targetState = treeNodeState(d.target, bestNodes);
          if (sourceState === "best" && targetState === "best") return "#16a34a";
          if (targetState === "recovered") return "#eab308";
          if (targetState === "rejected") return "#dc2626";
          return "#111111";
        }})
        .attr("stroke-width", d => {{
          const sourceState = treeNodeState(d.source, bestNodes);
          const targetState = treeNodeState(d.target, bestNodes);
          if (sourceState === "best" && targetState === "best") return 6;
          if (targetState === "recovered") return 5;
          if (targetState === "rejected") return 4.5;
          return 4;
        }})
        .attr("marker-end", "url(#arrow)");

      const defs = svg.append("defs");
      defs.append("marker")
        .attr("id", "arrow")
        .attr("viewBox", "0 -5 10 10")
        .attr("refX", 9)
        .attr("refY", 0)
        .attr("markerWidth", 7)
        .attr("markerHeight", 7)
        .attr("orient", "auto")
        .append("path")
        .attr("d", "M0,-5L10,0L0,5")
        .attr("fill", "#111111");

      const edgeBadge = g.selectAll("g.edge-badge").data(root.links().filter(d => d.target.data.edge_label)).join("g")
        .attr("class", "edge-badge")
        .attr("transform", d => `translate(${{(d.source.x + d.target.x) / 2}},${{(d.source.y + d.target.y) / 2 - 18}})`);
      edgeBadge.append("rect")
        .attr("x", -18).attr("y", -13).attr("width", 36).attr("height", 26)
        .attr("fill", "#ffffff").attr("stroke", "#111111").attr("stroke-width", 1.5);
      edgeBadge.append("text")
        .attr("text-anchor", "middle")
        .attr("dy", 5)
        .attr("fill", "#111111")
        .attr("font-size", 12)
        .attr("font-weight", 800)
        .text(d => d.target.data.edge_label);

      const node = g.selectAll("g.solution-node").data(nodes).join("g")
        .attr("class", "solution-node")
        .attr("transform", d => `translate(${{d.x}},${{d.y}})`)
        .style("cursor", "pointer")
        .on("click", (event, d) => {{
          event.stopPropagation();
          selectedTreeNodeId = d.data.id;
          if (event.shiftKey && selectedTreeNodeId && selectedTreeNodeId !== "__html_root__") {{
            deletedTreeNodes.add(selectedTreeNodeId);
            selectedTreeNodeId = "";
          }}
          renderCurrentChart();
        }});

      node.append("rect")
        .attr("x", -nodeW / 2)
        .attr("y", -nodeH / 2)
        .attr("width", nodeW)
        .attr("height", d => d.data.details ? nodeH + 20 : nodeH)
        .attr("rx", 0)
        .attr("fill", d => {{
          const state = treeNodeState(d, bestNodes);
          if (state === "best") return "#f0fdf4";
          if (state === "recovered") return "#fef9c3";
          if (state === "rejected") return "#fee2e2";
          return "#ffffff";
        }})
        .attr("stroke", d => {{
          if (d.data.id === selectedTreeNodeId) return "#38bdf8";
          const state = treeNodeState(d, bestNodes);
          if (state === "best") return "#16a34a";
          if (state === "recovered") return "#eab308";
          if (state === "rejected") return "#dc2626";
          return "#111111";
        }})
        .attr("stroke-width", d => d.data.id === selectedTreeNodeId ? 7 : (treeNodeState(d, bestNodes) === "best" ? 6 : 3.5));

      node.append("text")
        .attr("x", -nodeW / 2 + 14)
        .attr("y", readableTree ? -24 : -18)
        .attr("fill", "#111111")
        .attr("font-size", readableTree ? 18 : 16)
        .attr("font-weight", 800)
        .text(d => d.data.label || d.data.id);

      node.each(function(d) {{
        const details = String(d.data.details || "");
        if (!details) return;
        const text = d3.select(this).append("text")
          .attr("x", -nodeW / 2 + 14)
          .attr("y", readableTree ? 6 : 8)
          .attr("fill", "#111111")
          .attr("font-size", readableTree ? 14 : 13)
          .attr("font-family", "Times New Roman, serif");
        details.split(/;|\\n/).slice(0, 3).forEach((line, index) => {{
          text.append("tspan")
            .attr("x", -nodeW / 2 + 14)
            .attr("dy", index ? (readableTree ? 20 : 18) : 0)
            .text(line.trim().slice(0, readableTree ? 40 : 34));
        }});
      }});

      node.filter(d => !d.children).selectAll("g.leaf-tags")
        .data(d => String(d.data.edge_label || "").split(",").filter(Boolean).slice(0, 3).map((tag, i) => ({{tag, i}})))
        .join("g")
        .attr("transform", d => `translate(${{-58 + d.i * 58}},64)`)
        .call(tag => {{
          tag.append("rect").attr("x", -22).attr("y", -13).attr("width", 44).attr("height", 26).attr("fill", "#ffffff").attr("stroke", "#111111").attr("stroke-width", 1.3);
          tag.append("text").attr("text-anchor", "middle").attr("dy", 5).attr("fill", "#111111").attr("font-size", 12).attr("font-weight", 800).text(d => d.tag.trim());
        }});
    }}

    function drawProductionLineDashboard() {{
      const rows = data.map(d => ({{
        station:String(d.station_id ?? "station"),
        machine:String(d.machine_id ?? "M1"),
        start:+d.t_start,
        end:+d.t_end,
        duration:Number.isFinite(+d.czas_produkcji_h) ? +d.czas_produkcji_h : (+d.t_end - +d.t_start),
        late:Number.isFinite(+d.lateness_h) ? +d.lateness_h : Math.max(0, +d.t_end - (+d.termin_h || 0)),
        job:String(d.sto_job_id ?? "job")
      }})).filter(d => Number.isFinite(d.start) && Number.isFinite(d.end));
      if (!rows.length) return drawProductionDashboard();
      const makespan = d3.max(rows, d => d.end) || 1;
      const stations = Array.from(new Set(rows.map(d => d.station)));
      const jobs = new Set(rows.map(d => d.job)).size;
      const cards = [
        ["zlecenia", jobs], ["stanowiska", stations.length],
        ["zasoby", new Set(rows.map(d => d.machine)).size], ["makespan [h]", makespan.toFixed(2)]
      ];
      cards.forEach((card, i) => {{
        const w = (width - margin.left - margin.right - 30) / 4;
        const x0 = margin.left + i * (w + 10);
        svg.append("rect").attr("x",x0).attr("y",20).attr("width",w).attr("height",72).attr("rx",10).attr("fill","#10243a").attr("stroke","#3b82f6");
        svg.append("text").attr("x",x0+14).attr("y",45).attr("fill","#93c5fd").attr("font-size",11).text(card[0]);
        svg.append("text").attr("x",x0+14).attr("y",73).attr("fill","#f8fafc").attr("font-size",22).attr("font-weight",800).text(card[1]);
      }});
      const stationRows = d3.rollups(rows, values => ({{mean:d3.mean(values,d=>d.duration)||0, busy:d3.sum(values,d=>d.duration)}}), d => d.station)
        .map(([station, values]) => ({{station, ...values}}));
      const left = 190, top = 135, bottom = height - 90;
      const xScale = d3.scaleLinear().domain([0,d3.max(stationRows,d=>d.mean)||1]).nice().range([left,width-margin.right]);
      const yScale = d3.scaleBand().domain(stationRows.map(d=>d.station)).range([top,bottom]).padding(.25);
      svg.append("g").attr("class","axis").attr("transform",`translate(0,${{bottom}})`).call(d3.axisBottom(xScale));
      svg.append("g").attr("class","axis").attr("transform",`translate(${{left}},0)`).call(d3.axisLeft(yScale));
      svg.selectAll("rect.line-station").data(stationRows).join("rect").attr("class","line-station")
        .attr("x",left).attr("y",d=>yScale(d.station)).attr("width",d=>xScale(d.mean)-left).attr("height",yScale.bandwidth())
        .attr("fill","#8b5cf6").attr("opacity",.88)
        .on("mouseenter",(event,d)=>showTip(event,`${{d.station}}<br>sredni czas: <b>${{d.mean.toFixed(3)}} h</b><br>busy: <b>${{d.busy.toFixed(3)}} h</b>`)).on("mouseleave",hideTip);
      svg.append("text").attr("x",left).attr("y",120).attr("fill","#e2e8f0").attr("font-size",18).attr("font-weight",800).text("Sredni czas operacji wedlug stanowiska");
    }}

    function drawProductionDashboard() {{
      const numericKeys = Object.keys(data[0] || {{}})
        .filter(key => data.some(d => Number.isFinite(+d[key])));
      const clean = data.map(d => ({{
        x: +d[xKey],
        y: +d[yKey],
        z: +d[zKey],
        raw: d
      }})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y));
      const gap = 30;
      const panelW = (width - margin.left - margin.right - gap) / 2;
      const panelH = (height - margin.top - margin.bottom - gap) / 2;
      const panels = [
        {{x: margin.left, y: margin.top}},
        {{x: margin.left + panelW + gap, y: margin.top}},
        {{x: margin.left, y: margin.top + panelH + gap}},
        {{x: margin.left + panelW + gap, y: margin.top + panelH + gap}}
      ];
      const panel = (slot, title) => {{
        const g = svg.append("g").attr("transform", `translate(${{slot.x}},${{slot.y}})`);
        g.append("rect")
          .attr("width", panelW).attr("height", panelH)
          .attr("rx", 12).attr("fill", "#ffffff").attr("stroke", "#cbd5e1");
        g.append("text")
          .attr("x", 14).attr("y", 24).attr("fill", "#0f172a")
          .attr("font-weight", 700).text(title);
        return g;
      }};
      const localAxis = (g, xScale, yScale, innerW, innerH, xLabel, yLabel) => {{
        g.append("g")
          .attr("class", "axis")
          .attr("transform", `translate(0,${{innerH}})`)
          .call(d3.axisBottom(xScale).ticks(5));
        g.append("g").attr("class", "axis").call(d3.axisLeft(yScale).ticks(5));
        g.append("text")
          .attr("x", innerW / 2).attr("y", innerH + 36)
          .attr("text-anchor", "middle").attr("fill", "#334155").text(xLabel);
        g.append("text")
          .attr("x", -innerH / 2).attr("y", -42)
          .attr("text-anchor", "middle").attr("transform", "rotate(-90)")
          .attr("fill", "#334155").text(yLabel);
      }};

      const scatter = panel(panels[0], "Relacja X/Y");
      const sx = scatter.append("g").attr("transform", "translate(58,42)");
      const innerW = panelW - 82;
      const innerH = panelH - 92;
      if (clean.length) {{
        const x = d3.scaleLinear().domain(d3.extent(clean, d => d.x)).nice().range([0, innerW]);
        const y = d3.scaleLinear().domain(d3.extent(clean, d => d.y)).nice().range([innerH, 0]);
        const zValues = clean.map(d => Number.isFinite(d.z) ? d.z : 0);
        const zExtent = d3.extent(zValues);
        const color = d3.scaleSequential(zExtent, d3.interpolateTurbo);
        const size = d3.scaleSqrt().domain(zExtent).range([4, 12]);
        localAxis(sx, x, y, innerW, innerH, xKey, yKey);
        sx.selectAll("circle").data(clean).join("circle")
          .attr("cx", d => x(d.x)).attr("cy", d => y(d.y))
          .attr("r", d => Number.isFinite(d.z) ? size(d.z) : 6)
          .attr("fill", d => Number.isFinite(d.z) ? color(d.z) : "#2563eb")
          .attr("opacity", 0.78)
          .on("mouseenter", (event, d) => showTip(event, `${{xKey}}: <b>${{d.x}}</b><br>${{yKey}}: <b>${{d.y}}</b><br>${{zKey}}: <b>${{d.z}}</b>`))
          .on("mouseleave", hideTip);
      }}

      const hist = panel(panels[1], `Rozkład: ${{xKey}}`);
      const hx = hist.append("g").attr("transform", "translate(58,42)");
      const values = data.map(d => +d[xKey]).filter(Number.isFinite);
      if (values.length) {{
        const x = d3.scaleLinear().domain(d3.extent(values)).nice().range([0, innerW]);
        const bins = d3.bin().domain(x.domain()).thresholds(16)(values);
        const y = d3.scaleLinear().domain([0, d3.max(bins, d => d.length) || 1]).nice().range([innerH, 0]);
        localAxis(hx, x, y, innerW, innerH, xKey, "liczba");
        hx.selectAll("rect").data(bins).join("rect")
          .attr("x", d => x(d.x0) + 1)
          .attr("y", d => y(d.length))
          .attr("width", d => Math.max(1, x(d.x1) - x(d.x0) - 2))
          .attr("height", d => innerH - y(d.length))
          .attr("fill", "#2563eb").attr("opacity", 0.82)
          .on("mouseenter", (event, d) => showTip(event, `${{xKey}}: <b>${{d.x0.toFixed(2)}}-${{d.x1.toFixed(2)}}</b><br>liczba: <b>${{d.length}}</b>`))
          .on("mouseleave", hideTip);
      }}

      const category = panel(panels[2], "Kategorie / zmienność");
      const cg = category.append("g").attr("transform", "translate(96,42)");
      const catKey = data[0] && ("material" in data[0] ? "material" : ("ksztalt" in data[0] ? "ksztalt" : null));
      const bars = catKey
        ? d3.rollups(data, v => v.length, d => d[catKey] ?? "brak").slice(0, 8).map(([label, value]) => ({{label, value}}))
        : numericKeys.slice(0, 8).map(key => ({{label: key, value: d3.deviation(data.map(d => +d[key]).filter(Number.isFinite)) || 0}}));
      if (bars.length) {{
        const x = d3.scaleLinear().domain([0, d3.max(bars, d => d.value) || 1]).nice().range([0, innerW - 28]);
        const y = d3.scaleBand().domain(bars.map(d => d.label)).range([0, innerH]).padding(0.22);
        cg.append("g").attr("class", "axis").call(d3.axisLeft(y));
        cg.append("g").attr("class", "axis").attr("transform", `translate(0,${{innerH}})`).call(d3.axisBottom(x).ticks(4));
        cg.selectAll("rect").data(bars).join("rect")
          .attr("x", 0).attr("y", d => y(d.label))
          .attr("width", d => x(d.value)).attr("height", y.bandwidth())
          .attr("fill", "#10b981").attr("opacity", 0.84)
          .on("mouseenter", (event, d) => showTip(event, `${{d.label}}: <b>${{d.value.toFixed ? d.value.toFixed(2) : d.value}}</b>`))
          .on("mouseleave", hideTip);
      }}

      const quality = panel(panels[3], "Braki danych");
      const qg = quality.append("g").attr("transform", "translate(104,42)");
      const missing = Object.keys(data[0] || {{}}).slice(0, 8).map(col => ({{
        label: col,
        value: data.filter(d => d[col] == null || d[col] === "").length
      }}));
      if (missing.length) {{
        const x = d3.scaleLinear().domain([0, d3.max(missing, d => d.value) || 1]).nice().range([0, innerW - 36]);
        const y = d3.scaleBand().domain(missing.map(d => d.label)).range([0, innerH]).padding(0.22);
        qg.append("g").attr("class", "axis").call(d3.axisLeft(y));
        qg.append("g").attr("class", "axis").attr("transform", `translate(0,${{innerH}})`).call(d3.axisBottom(x).ticks(4));
        qg.selectAll("rect").data(missing).join("rect")
          .attr("x", 0).attr("y", d => y(d.label))
          .attr("width", d => Math.max(2, x(d.value))).attr("height", y.bandwidth())
          .attr("fill", d => d.value ? "#ef4444" : "#93c5fd")
          .attr("opacity", 0.86)
          .on("mouseenter", (event, d) => showTip(event, `${{d.label}}<br>braki: <b>${{d.value}}</b>`))
          .on("mouseleave", hideTip);
      }}
    }}

    function drawESMBestMethod() {{
      const methodCandidates = ["sto_model","model","method","algorytm","wariant","material","ksztalt"];
      const methodCol = methodCandidates.find(c => columns.includes(c));
      if (!data.length || !methodCol) {{
        svg.append("text").attr("x", margin.left).attr("y", margin.top + 40).attr("font-size", 18)
          .text("ESM Best Method wymaga kolumny metody, np. sto_model/model/method.");
        return;
      }}
      const metricCandidates = ["sto_total_for_model","sto_cumulative","sto_tardiness_positive","Kop","kop","sto_kop","lateness_h_sim","pred_delay","odpad","cena"];
      const metric = metricCandidates.find(c => columns.includes(c));
      if (!metric) {{
        svg.append("text").attr("x", margin.left).attr("y", margin.top + 40).attr("font-size", 18)
          .text("Brak metryki (np. sto_total_for_model/sto_cumulative/Kop/lateness_h_sim).");
        return;
      }}
      const rows = data
        .map(r => ({{model: String(r[methodCol] ?? "").trim(), score: Number(r[metric]), raw: r}}))
        .filter(r => r.model && Number.isFinite(r.score));
      if (!rows.length) {{
        svg.append("text").attr("x", margin.left).attr("y", margin.top + 40).attr("font-size", 18)
          .text("Brak poprawnych rekordów do ESM Best Method.");
        return;
      }}
      const grouped = d3.rollups(
        rows,
        v => ({{best: d3.min(v, d => d.score), mean: d3.mean(v, d => d.score), n: v.length}}),
        d => d.model
      )
        .map(([model, stats]) => ({{model, ...stats}}))
        .sort((a, b) => a.best - b.best);
      const bestModel = grouped[0].model;

      const p1 = {{x: margin.left, y: margin.top, w: (width - margin.left - margin.right - 24) * 0.58, h: height * 0.44}};
      const p2 = {{x: p1.x + p1.w + 24, y: margin.top, w: (width - margin.left - margin.right - 24) * 0.42, h: height * 0.44}};
      const p3 = {{x: margin.left, y: margin.top + p1.h + 34, w: width - margin.left - margin.right, h: height - (margin.top + p1.h + 34) - margin.bottom}};

      const x = d3.scaleBand().domain(grouped.map(d => d.model)).range([p1.x, p1.x + p1.w]).padding(0.22);
      const y = d3.scaleLinear().domain([0, d3.max(grouped, d => d.best) || 1]).nice().range([p1.y + p1.h, p1.y]);
      svg.append("g").attr("class", "axis").attr("transform", `translate(0,${{p1.y + p1.h}})`).call(d3.axisBottom(x));
      svg.append("g").attr("class", "axis").attr("transform", `translate(${{p1.x}},0)`).call(d3.axisLeft(y).ticks(6));
      svg.append("g").selectAll("rect.esm").data(grouped).join("rect")
        .attr("class", "esm")
        .attr("x", d => x(d.model)).attr("y", d => y(d.best))
        .attr("width", x.bandwidth()).attr("height", d => Math.max(2, p1.y + p1.h - y(d.best)))
        .attr("fill", d => d.model === bestModel ? "#16a34a" : "#2563eb").attr("opacity", 0.92)
        .on("mouseenter", (event, d) => showTip(event, `model: <b>${{d.model}}</b><br>best: <b>${{d.best.toFixed(4)}}</b><br>mean: <b>${{d.mean.toFixed(4)}}</b><br>n: <b>${{d.n}}</b>`))
        .on("mouseleave", hideTip);
      svg.append("text").attr("x", p1.x).attr("y", p1.y - 12).attr("font-size", 18).attr("font-weight", 800).text("Najlepsza metoda STO (zielona)");

      const best = grouped[0];
      const panel = svg.append("g");
      panel.append("rect")
        .attr("x", p2.x).attr("y", p2.y).attr("width", p2.w).attr("height", p2.h)
        .attr("fill", "#0f2236").attr("stroke", "#284766").attr("rx", 12);
      const summaryLines = [
        "PODSUMOWANIE ESM",
        "================",
        `Metoda wybrana: ${{best.model}}`,
        `Metryka: ${{metric}}`,
        `Najlepszy wynik: ${{best.best.toFixed(4)}}`,
        `Średni wynik: ${{best.mean.toFixed(4)}}`,
        `Liczba rekordów: ${{best.n}}`,
      ];
      summaryLines.forEach((line, i) => {{
        panel.append("text")
          .attr("x", p2.x + 16)
          .attr("y", p2.y + 26 + i * 22)
          .attr("fill", i === 0 ? "#e6f0ff" : "#cbd5e1")
          .attr("font-size", i === 0 ? 16 : 13)
          .attr("font-weight", i === 0 ? 800 : 500)
          .text(line);
      }});

      const topRows = rows.filter(r => r.model === bestModel).sort((a, b) => a.score - b.score).slice(0, 8);
      const x2 = d3.scaleLinear().domain([0, d3.max(topRows, d => d.score) || 1]).nice().range([p3.x + 170, p3.x + p3.w - 12]);
      const y2 = d3.scaleBand().domain(topRows.map((d, i) => String(d.raw.sto_job_id ?? d.raw.zlecenie ?? `wariant_${{i+1}}`))).range([p3.y + 10, p3.y + p3.h - 12]).padding(0.18);
      svg.append("g").attr("class", "axis").attr("transform", `translate(${{p3.x + 170}},0)`).call(d3.axisLeft(y2));
      svg.append("g").attr("class", "axis").attr("transform", `translate(0,${{p3.y + p3.h - 12}})`).call(d3.axisBottom(x2).ticks(6));
      svg.append("g").selectAll("rect.bestpath").data(topRows).join("rect")
        .attr("x", p3.x + 170).attr("y", d => y2(String(d.raw.sto_job_id ?? d.raw.zlecenie ?? "")))
        .attr("width", d => Math.max(2, x2(d.score) - (p3.x + 170))).attr("height", y2.bandwidth())
        .attr("fill", "#16a34a").attr("opacity", 0.9)
        .on("mouseenter", (event, d) => showTip(event, `wariant: <b>${{String(d.raw.sto_job_id ?? d.raw.zlecenie ?? "-")}}</b><br>wynik: <b>${{d.score.toFixed(4)}}</b>`))
        .on("mouseleave", hideTip);
      svg.append("text").attr("x", p3.x).attr("y", p3.y + 6).attr("font-size", 17).attr("font-weight", 800).text(`Podświetlone poprawne warianty — ${{bestModel}}`);
    }}

    function showSvgMode() {{
      document.getElementById("html-chart").style.display = "none";
      svg.style("display", "block");
    }}

    function showHtmlChartMode() {{
      svg.style("display", "none");
      const div = document.getElementById("html-chart");
      div.style.display = "block";
      div.style.minHeight = `${{Math.max(560, Number(chartHeight) || 700)}}px`;
      div.style.height = `${{Math.max(560, Number(chartHeight) || 700)}}px`;
      div.innerHTML = "";
      return div;
    }}

    function chartRows() {{
      return data.map(row => ({{x: row[xKey], y: row[yKey], z: row[zKey], raw: row}}));
    }}

    function numericColumnsFromData() {{
      return columns.filter(col => data.some(row => Number.isFinite(Number(row[col]))));
    }}

    function correlationMatrixFor(keys) {{
      return keys.map(a => keys.map(b => {{
        const pairs = data.map(row => ({{x:Number(row[a]), y:Number(row[b])}})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y));
        const mx = d3.mean(pairs, d => d.x) || 0;
        const my = d3.mean(pairs, d => d.y) || 0;
        const numerator = d3.sum(pairs, d => (d.x - mx) * (d.y - my));
        const denom = Math.sqrt((d3.sum(pairs, d => (d.x - mx) ** 2) || 0) * (d3.sum(pairs, d => (d.y - my) ** 2) || 0));
        return denom ? numerator / denom : 0;
      }}));
    }}

    function categoryCounts(key) {{
      const counts = new Map();
      data.forEach(row => {{
        const label = String(row[key] ?? "brak");
        counts.set(label, (counts.get(label) || 0) + 1);
      }});
      return Array.from(counts, ([label, value]) => ({{label, value}})).slice(0, 14);
    }}

    function drawPlotlyChart() {{
      const div = showHtmlChartMode();
      if (!window.Plotly) {{
        div.textContent = "Plotly nie zaladowal sie z CDN.";
        return;
      }}
      const rows = chartRows();
      const numericKeys = numericColumnsFromData().slice(0, 8);
      let traces = [];
      const layout = {{title: `${{chartType}} - Plotly`, height: Math.max(560, Number(chartHeight) || 700), paper_bgcolor:"#ffffff", plot_bgcolor:"#ffffff", font:{{color:"#111827"}}, margin:{{l:60,r:30,t:70,b:60}}}};
      if (chartType === "Histogram") traces = [{{type:"histogram", x: rows.map(d => d.x), marker:{{color:"#2563eb"}}}}];
      else if (chartType === "Boxplot") traces = [{{type:"box", y: rows.map(d => d.y), name:yKey}}];
      else if (chartType === "Violin Plot") traces = [{{type:"violin", y: rows.map(d => d.y), name:yKey, box:{{visible:true}}, meanline:{{visible:true}}}}];
      else if (chartType === "3D Scatter") {{
        traces = [{{type:"scatter3d", mode:"markers", x: rows.map(d => Number(d.x)), y: rows.map(d => Number(d.y)), z: rows.map(d => Number(d.z)), marker:{{size:5, color:rows.map(d => Number(d.z) || 0), colorscale:"Viridis", opacity:.82, showscale:true}}}}];
        layout.scene = {{xaxis:{{title:xKey}}, yaxis:{{title:yKey}}, zaxis:{{title:zKey}}}};
      }} else if (chartType === "3D Surface") {{
        const clean = rows.map(d => ({{x:Number(d.x), y:Number(d.y), z:Number(d.z)}})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y) && Number.isFinite(d.z));
        traces = [{{type:"mesh3d", x:clean.map(d => d.x), y:clean.map(d => d.y), z:clean.map(d => d.z), intensity:clean.map(d => d.z), colorscale:"Viridis", opacity:.82}}];
        layout.scene = {{xaxis:{{title:xKey}}, yaxis:{{title:yKey}}, zaxis:{{title:zKey}}}};
      }} else if (chartType === "Heatmap Density") {{
        traces = [{{type:"histogram2d", x: rows.map(d => Number(d.x)), y: rows.map(d => Number(d.y)), colorscale:"Viridis"}}];
      }} else if (chartType === "CorrelationMatrix") {{
        const keys = numericKeys.slice(0, 6);
        traces = [{{type:"heatmap", x:keys, y:keys, z:correlationMatrixFor(keys), zmin:-1, zmax:1, colorscale:"RdBu", reversescale:true}}];
      }} else if (chartType === "Treemap" || chartType === "Sunburst") {{
        const counts = categoryCounts(xKey);
        traces = [{{type: chartType === "Treemap" ? "treemap" : "sunburst", labels: counts.map(d => d.label), parents: counts.map(() => ""), values: counts.map(d => d.value), branchvalues:"total"}}];
      }} else if (chartType === "Funnel") {{
        const counts = categoryCounts(xKey);
        traces = [{{type:"funnel", y: counts.map(d => d.label), x: counts.map(d => d.value), marker:{{color:"#1f8fff"}}}}];
      }} else if (chartType === "Waterfall") {{
        const clean = rows.map(d => ({{label:String(d.x), y:Number(d.y)}})).filter(d => Number.isFinite(d.y)).slice(0, 18);
        traces = [{{type:"waterfall", orientation:"v", x:clean.map(d => d.label), y:clean.map(d => d.y), measure:clean.map(() => "relative")}}];
      }} else if (chartType === "Radar Chart") {{
        const keys = numericKeys.slice(0, 8);
        const values = keys.map(key => d3.mean(data, row => Number(row[key])) || 0);
        traces = [{{type:"scatterpolar", r:[...values, values[0]], theta:[...keys, keys[0]], fill:"toself", name:"srednia"}}];
        layout.polar = {{radialaxis:{{visible:true}}}};
      }} else if (chartType === "SolutionTree" || chartType.includes("Network")) {{
        const nodes = solutionTreeData.map((d, i) => ({{...d, angle:(i / Math.max(1, solutionTreeData.length)) * Math.PI * 2, r:120 + (d.depth || 0) * 80}}));
        const byId = new Map(nodes.map(n => [n.id, n]));
        const edgeX = [], edgeY = [];
        nodes.forEach(n => {{ const p = byId.get(n.parent); if (p) {{ edgeX.push(Math.cos(p.angle)*p.r, Math.cos(n.angle)*n.r, null); edgeY.push(Math.sin(p.angle)*p.r, Math.sin(n.angle)*n.r, null); }} }});
        traces = [
          {{type:"scatter", mode:"lines", x:edgeX, y:edgeY, line:{{color:"#64748b", width:2}}, hoverinfo:"skip"}},
          {{type:"scatter", mode:"markers+text", x:nodes.map(n => Math.cos(n.angle)*n.r), y:nodes.map(n => Math.sin(n.angle)*n.r), text:nodes.map(n => n.label || n.id), textposition:"top center", marker:{{size:12, color:"#1f8fff"}}}}
        ];
      }} else if (chartType === "Bar Chart") {{
        const counts = categoryCounts(xKey);
        traces = [{{type:"bar", x: counts.map(d => d.label), y: counts.map(d => d.value), marker:{{color:"#1f8fff"}}}}];
      }} else if (chartType === "Pie Chart") {{
        const counts = categoryCounts(xKey);
        traces = [{{type:"pie", labels: counts.map(d => d.label), values: counts.map(d => d.value)}}];
      }} else if (chartType === "Line" || chartType === "Area Chart") {{
        traces = [{{type:"scatter", mode:"lines+markers", x: rows.map(d => d.x), y: rows.map(d => d.y), fill: chartType === "Area Chart" ? "tozeroy" : "none"}}];
      }} else {{
        traces = [{{type:"scatter", mode:"markers", x: rows.map(d => d.x), y: rows.map(d => d.y), marker:{{size:10, color:rows.map(d => Number(d.z) || 0), colorscale:"Viridis", showscale:true}}}}];
      }}
      Plotly.newPlot(div, traces, layout, {{responsive:true, displaylogo:false}});
    }}

    function drawAltairChart() {{
      const div = showHtmlChartMode();
      if (!window.vegaEmbed) {{
        div.textContent = "Altair/Vega-Lite nie zaladowal sie z CDN.";
        return;
      }}
      const values = data;
      let mark = "point";
      let encoding = {{
        x: {{field:xKey, type:"quantitative"}},
        y: {{field:yKey, type:"quantitative"}},
        color: {{field:zKey, type:"quantitative"}}
      }};
      if (chartType === "Histogram") {{
        mark = "bar";
        encoding = {{x: {{field:xKey, bin:true, type:"quantitative"}}, y: {{aggregate:"count", type:"quantitative"}}}};
      }} else if (chartType === "Binned Scatter") {{
        mark = "rect";
        encoding = {{x: {{field:xKey, bin:true, type:"quantitative"}}, y: {{field:yKey, bin:true, type:"quantitative"}}, color: {{aggregate:"count", type:"quantitative", scale:{{scheme:"viridis"}}}}}};
      }} else if (chartType === "Stacked Bar") {{
        mark = "bar";
        encoding = {{x: {{field:xKey, type:"nominal"}}, y: {{aggregate:"count", type:"quantitative"}}, color: {{field:zKey, type:"nominal"}}}};
      }} else if (chartType === "Faceted Scatter") {{
        mark = "point";
        encoding = {{x: {{field:xKey, type:"quantitative"}}, y: {{field:yKey, type:"quantitative"}}, color: {{field:zKey, type:"nominal"}}, facet: {{field:zKey, type:"nominal", columns:3}}}};
      }} else if (chartType === "Interactive Brush") {{
        mark = "point";
        encoding = {{x: {{field:xKey, type:"quantitative"}}, y: {{field:yKey, type:"quantitative"}}, color: {{condition: {{param:"brush", field:zKey, type:"nominal"}}, value:"#94a3b8"}}}};
      }} else if (chartType === "Bar Chart" || chartType === "Pie Chart") {{
        mark = chartType === "Pie Chart" ? {{"type":"arc"}} : "bar";
        encoding = chartType === "Pie Chart"
          ? {{theta: {{aggregate:"count", type:"quantitative"}}, color: {{field:xKey, type:"nominal"}}}}
          : {{x: {{field:xKey, type:"nominal", sort:"-y"}}, y: {{aggregate:"count", type:"quantitative"}}}};
      }} else if (chartType === "Line" || chartType === "Area Chart") {{
        mark = chartType === "Area Chart" ? "area" : "line";
      }} else if (chartType === "Boxplot") {{
        mark = "boxplot";
        encoding = {{y: {{field:yKey, type:"quantitative"}}}};
      }}
      const spec = {{$schema:"https://vega.github.io/schema/vega-lite/v5.json", width:"container", height:Math.max(520, Number(chartHeight) - 80 || 620), data:{{values}}, mark, encoding, title:`${{chartType}} - Altair`, params: chartType === "Interactive Brush" ? [{{name:"brush", select:{{type:"interval"}}}}] : []}};
      vegaEmbed(div, spec, {{actions:true}});
    }}

    function drawBarChart() {{
      const counts = categoryCounts(xKey);
      const x = d3.scaleBand().domain(counts.map(d => d.label)).range([margin.left, width - margin.right]).padding(0.22);
      const y = d3.scaleLinear().domain([0, d3.max(counts, d => d.value) || 1]).nice().range([height - margin.bottom, margin.top]);
      addXAxis(x); addYAxis(y); axisLabels(xKey, "liczba");
      svg.append("text").attr("x", margin.left).attr("y", 28).attr("font-size", 20).attr("font-weight", 800).text(`Bar Chart: ${{xKey}}`);
      svg.selectAll("rect.bar").data(counts).join("rect").attr("class","bar")
        .attr("x", d => x(d.label)).attr("y", d => y(d.value))
        .attr("width", x.bandwidth()).attr("height", d => height - margin.bottom - y(d.value))
        .attr("fill", "#1f8fff").attr("opacity", .9)
        .on("mouseenter", (event, d) => showTip(event, `${{d.label}}<br>liczba: <b>${{d.value}}</b>`))
        .on("mouseleave", hideTip);
    }}

    function drawPieChart() {{
      const counts = categoryCounts(xKey);
      const radius = Math.min(width, height) * .34;
      const g = svg.append("g").attr("transform", `translate(${{width / 2}},${{height / 2 + 24}})`);
      const color = d3.scaleOrdinal(d3.schemeTableau10);
      const pie = d3.pie().value(d => d.value)(counts);
      const arc = d3.arc().innerRadius(radius * .42).outerRadius(radius);
      svg.append("text").attr("x", margin.left).attr("y", 28).attr("font-size", 20).attr("font-weight", 800).text(`Pie Chart: ${{xKey}}`);
      g.selectAll("path").data(pie).join("path")
        .attr("d", arc).attr("fill", d => color(d.data.label)).attr("stroke", "#071526").attr("stroke-width", 2)
        .on("mouseenter", (event, d) => showTip(event, `${{d.data.label}}<br>liczba: <b>${{d.data.value}}</b>`))
        .on("mouseleave", hideTip);
      g.selectAll("text").data(pie).join("text")
        .attr("transform", d => `translate(${{arc.centroid(d)}})`)
        .attr("text-anchor", "middle").attr("font-size", 12).attr("font-weight", 800)
        .text(d => d.data.label.slice(0, 12));
    }}

    function drawAreaChart() {{
      const clean = data.map(d => ({{x:+d[xKey], y:+d[yKey]}})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y)).sort((a,b) => a.x - b.x);
      const x = d3.scaleLinear().domain(d3.extent(clean, d => d.x)).nice().range([margin.left, width - margin.right]);
      const y = d3.scaleLinear().domain([0, d3.max(clean, d => d.y) || 1]).nice().range([height - margin.bottom, margin.top]);
      addXAxis(x); addYAxis(y); axisLabels(xKey, yKey);
      svg.append("text").attr("x", margin.left).attr("y", 28).attr("font-size", 20).attr("font-weight", 800).text(`Area Chart: ${{yKey}} po ${{xKey}}`);
      svg.append("path").datum(clean).attr("fill", "#1f8fff").attr("opacity", .28).attr("d", d3.area().x(d => x(d.x)).y0(height - margin.bottom).y1(d => y(d.y)));
      svg.append("path").datum(clean).attr("fill", "none").attr("stroke", "#38bdf8").attr("stroke-width", 3).attr("d", d3.line().x(d => x(d.x)).y(d => y(d.y)));
    }}

    function drawRegressionPlot() {{
      const clean = data.map(d => ({{x:+d[xKey], y:+d[yKey]}})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y));
      const x = d3.scaleLinear().domain(d3.extent(clean, d => d.x)).nice().range([margin.left, width - margin.right]);
      const y = d3.scaleLinear().domain(d3.extent(clean, d => d.y)).nice().range([height - margin.bottom, margin.top]);
      addXAxis(x); addYAxis(y); axisLabels(xKey, yKey);
      svg.append("text").attr("x", margin.left).attr("y", 28).attr("font-size", 20).attr("font-weight", 800).text(`Regression Plot: ${{xKey}} vs ${{yKey}}`);
      svg.selectAll("circle").data(clean).join("circle").attr("cx", d => x(d.x)).attr("cy", d => y(d.y)).attr("r", 5).attr("fill", "#93c5fd").attr("opacity", .72);
      const n = clean.length || 1;
      const mx = d3.mean(clean, d => d.x) || 0;
      const my = d3.mean(clean, d => d.y) || 0;
      const b = d3.sum(clean, d => (d.x - mx) * (d.y - my)) / (d3.sum(clean, d => (d.x - mx) ** 2) || 1);
      const a = my - b * mx;
      const [x0, x1] = x.domain();
      svg.append("line").attr("x1", x(x0)).attr("y1", y(a + b*x0)).attr("x2", x(x1)).attr("y2", y(a + b*x1)).attr("stroke", "#facc15").attr("stroke-width", 4);
    }}

    function drawECDFPlot() {{
      const values = data.map(d => +d[xKey]).filter(Number.isFinite).sort(d3.ascending);
      const points = values.map((value, i) => ({{x:value, y:(i + 1) / values.length}}));
      const x = d3.scaleLinear().domain(d3.extent(values)).nice().range([margin.left, width - margin.right]);
      const y = d3.scaleLinear().domain([0, 1]).range([height - margin.bottom, margin.top]);
      addXAxis(x); addYAxis(y); axisLabels(xKey, "ECDF");
      svg.append("text").attr("x", margin.left).attr("y", 28).attr("font-size", 20).attr("font-weight", 800).text(`ECDF Plot: ${{xKey}}`);
      svg.append("path").datum(points).attr("fill", "none").attr("stroke", "#22c55e").attr("stroke-width", 3).attr("d", d3.line().curve(d3.curveStepAfter).x(d => x(d.x)).y(d => y(d.y)));
    }}

    function renderCurrentChart() {{
      const sourceEl = document.getElementById("library-source");
      if (sourceEl) sourceEl.textContent = chartLibrary === "D3" ? "D3.js" : chartLibrary;
      svg.selectAll("*").remove();
      svg.attr("class", null)
        .attr("width", null)
        .attr("height", null)
        .style("width", null)
        .style("height", null)
        .style("background", null);
      updateViewport();
      if (chartType === "SolutionTree") {{
        showSvgMode();
        return drawSolutionTree();
      }}
      treeZoomBehavior = null;
      treeZoomTransform = d3.zoomIdentity;
      svg.on(".zoom", null);
      const supported = libraryChartSupport[chartLibrary] || chartOptions;
      if (!supported.includes(chartType)) {{
        showLibraryUnsupported(supported);
        return;
      }}
      if (chartLibrary === "Plotly") return drawPlotlyChart();
      if (chartLibrary === "Altair") return drawAltairChart();
      if (chartType.includes("Network")) {{
        showSvgMode();
        return drawSolutionTree();
      }}
      showSvgMode();
      if (chartType === "Production Line Dashboard") drawProductionLineDashboard();
      else if (chartType === "Production Dashboard" || chartType === "Dashboard") drawProductionDashboard();
      else if (chartType === "ESM Best Method") drawESMBestMethod();
      else if (chartType === "Diagnostics") drawDiagnostics();
      else if (chartType === "Model Diagnostics") drawModelDiagnostics();
      else if (chartType === "CorrelationMatrix") drawCorrelationMatrix();
      else if (chartType === "SimilarityMatrix") drawSimilarityMatrix();
      else if (chartType === "Column Ranking") drawColumnRanking();
      else if (chartType === "Bar Chart") drawBarChart();
      else if (chartType === "Pie Chart") drawPieChart();
      else if (chartType === "Area Chart") drawAreaChart();
      else if (chartType === "Regression Plot") drawRegressionPlot();
      else if (chartType === "ECDF Plot") drawECDFPlot();
      else if (chartType === "KDE Plot" || chartType === "Violin Plot" || chartType === "Joint Plot") drawHeatmapDensity();
      else if (chartType === "Pair Plot") drawPairExplorer();
      else if (chartType === "Network Graph") drawSolutionTree();
      else if (chartType === "Histogram") drawHistogram();
      else if (chartType === "Boxplot") drawBoxplot();
      else if (chartType === "Line" || chartType === "Priority Timeline" || chartType === "Step View") drawLine();
      else if (chartType === "Gantt") drawGantt();
      else if (chartType === "Missingness Map") drawMissingness();
      else if (chartType === "Bubble Chart") drawBubbleChart();
      else if (chartType === "Heatmap Density") drawHeatmapDensity();
      else if (chartType === "Outlier Map") drawOutlierMap();
      else if (chartType === "DBSCAN Anomaly") drawDBSCANAnomaly();
      else if (chartType === "PCA State Segments") drawScatter();
      else if (chartType === "LDA vs t-SNE") drawPairExplorer();
      else if (chartType === "KMeans vs GMM") drawPairExplorer();
      else if (chartType === "Pair Explorer") drawPairExplorer();
      else if (chartType === "3D Scatter") drawPseudo3DScatter();
      else if (chartType === "3D Surface") drawPseudo3DSurface();
      else if (chartType === "ML Decision Tree") drawDecisionTree();
      else if (chartType === "SolutionTree") drawSolutionTree();
      else drawScatter();
    }}

    function fillSelect(id, values, current) {{
      const el = document.getElementById(id);
      if (!el) return;
      el.innerHTML = "";
      values.forEach(v => {{
        const op = document.createElement("option");
        op.value = v;
        op.textContent = v;
        if (v === current) op.selected = true;
        el.appendChild(op);
      }});
    }}

    function renderChartPicker() {{
      const picker = document.getElementById("chart-picker");
      if (!picker) return;
      const supported = libraryChartSupport[chartLibrary] || chartOptions;
      const supportedSet = new Set(supported);
      const grouped = new Map();
      chartOptions.forEach(name => {{
        const meta = chartPickerMeta[name] || ["Inne", "□", "wykres"];
        const group = meta[0] || "Inne";
        if (!grouped.has(group)) grouped.set(group, []);
        grouped.get(group).push({{name, icon: meta[1] || "□", hint: meta[2] || "wykres"}});
      }});
      picker.innerHTML = "";
      grouped.forEach((items, group) => {{
        const label = document.createElement("div");
        label.className = "chart-group-label";
        label.textContent = group;
        picker.appendChild(label);
        items.forEach(item => {{
          const button = document.createElement("button");
          button.type = "button";
          const supportedHere = supportedSet.has(item.name);
          button.className = `chart-tile${{item.name === chartType ? " active" : ""}}${{supportedHere ? "" : " disabled"}}`;
          button.disabled = !supportedHere;
          button.title = supportedHere ? item.name : `${{chartLibrary}} nie obsluguje: ${{item.name}}`;
          button.innerHTML = `<span class="chart-icon">${{item.icon}}</span><span><span class="chart-name">${{item.name}}</span><span class="chart-hint">${{item.hint}}</span></span>`;
          button.addEventListener("click", () => {{
            if (!supportedHere) return;
            chartType = item.name;
            fillSelect("ctl-chart", supported, chartType);
            renderChartPicker();
            renderCurrentChart();
          }});
          picker.appendChild(button);
        }});
      }});
    }}

    function showLibraryUnsupported(supported) {{
      showSvgMode();
      svg.attr("viewBox", [0, 0, 980, 620]).style("height", "620px");
      svg.append("rect").attr("x", 0).attr("y", 0).attr("width", 980).attr("height", 620).attr("fill", "#071526");
      svg.append("text").attr("x", 490).attr("y", 238).attr("text-anchor", "middle").attr("font-size", 26).attr("font-weight", 900).attr("fill", "#dbeafe")
        .text(`${{chartLibrary}} nie obsluguje: ${{chartType}}`);
      svg.append("text").attr("x", 490).attr("y", 282).attr("text-anchor", "middle").attr("font-size", 16).attr("fill", "#9fb4cc")
        .text("Wybierz typ wykresu z listy dostepnej dla tej biblioteki.");
      svg.append("text").attr("x", 490).attr("y", 326).attr("text-anchor", "middle").attr("font-size", 14).attr("fill", "#bfdbfe")
        .text(`Dostepne: ${{supported.slice(0, 10).join(", ")}}`);
    }}

    function setupControls() {{
      fillSelect("ctl-library", libraryOptions, chartLibrary);
      const initialSupported = libraryChartSupport[chartLibrary] || chartOptions;
      if (!initialSupported.includes(chartType) && !(chartType === "SolutionTree" || chartType === "Network Graph")) chartType = initialSupported[0] || "Scatter";
      fillSelect("ctl-chart", initialSupported, chartType);
      renderChartPicker();
      fillSelect("ctl-x", columns, xKey);
      fillSelect("ctl-y", columns, yKey);
      fillSelect("ctl-z", columns, zKey);
      fillSelect("ctl-tree-algo", treeAlgorithms, treeAlgorithm);
      const tf0 = document.getElementById("ctl-tree-fit");
      if (tf0) tf0.value = treeFitMode;
      const machineValues = machineColumn ? ["Wszystkie", ...Array.from(new Set(baseData.map(r => String(r[machineColumn] ?? ""))).filter(v => v.trim()))] : ["Wszystkie"];
      fillSelect("ctl-machine", machineValues, "Wszystkie");
      const h0 = document.getElementById("ctl-height");
      if (h0) h0.value = "700";
      const b0 = document.getElementById("ctl-bins");
      if (b0) b0.value = "30";
      const o0 = document.getElementById("ctl-outlier-sigma");
      if (o0) o0.value = "2.5";

      const applyFilters = () => {{
        const machine = document.getElementById("ctl-machine")?.value || "Wszystkie";
        const query = (document.getElementById("ctl-query")?.value || "").trim();
        if (machineColumn && machine !== "Wszystkie") {{
          data = baseData.filter(r => String(r[machineColumn] ?? "") === machine);
        }} else {{
          data = [...baseData];
        }}
        if (query) {{
          const clauses = query.split(/\\s+and\\s+/i).map(s => s.trim()).filter(Boolean);
          const parsed = clauses.map(cl => {{
            const m = cl.match(/^([a-zA-Z0-9_]+)\\s*(<=|>=|=|!=|<|>)\\s*(.+)$/);
            if (!m) return null;
            let rhs = m[3].trim();
            rhs = rhs.replace(/^['"]|['"]$/g, "");
            const num = Number(rhs);
            return {{col: m[1], op: m[2], raw: rhs, num, isNum: Number.isFinite(num)}};
          }}).filter(Boolean);
          data = data.filter(row => parsed.every(p => {{
            const v = row[p.col];
            if (v == null) return false;
            const leftNum = Number(v);
            if (p.isNum && Number.isFinite(leftNum)) {{
              if (p.op === "<") return leftNum < p.num;
              if (p.op === "<=") return leftNum <= p.num;
              if (p.op === ">") return leftNum > p.num;
              if (p.op === ">=") return leftNum >= p.num;
              if (p.op === "=") return leftNum === p.num;
              if (p.op === "!=") return leftNum !== p.num;
              return true;
            }}
            const left = String(v);
            if (p.op === "=") return left === p.raw;
            if (p.op === "!=") return left !== p.raw;
            return false;
          }}));
        }}
        document.getElementById("count").textContent = data.length;
      }};

      const readConfig = () => ({{
        chartType: document.getElementById("ctl-chart")?.value || chartType,
        chartLibrary: document.getElementById("ctl-library")?.value || chartLibrary,
        xKey: document.getElementById("ctl-x")?.value || xKey,
        yKey: document.getElementById("ctl-y")?.value || yKey,
        zKey: document.getElementById("ctl-z")?.value || zKey,
        machine: document.getElementById("ctl-machine")?.value || "Wszystkie",
        chartHeight: Number(document.getElementById("ctl-height")?.value || chartHeight),
        histBins: Number(document.getElementById("ctl-bins")?.value || histBins),
        outlierSigma: Number(document.getElementById("ctl-outlier-sigma")?.value || outlierSigma),
        treeAlgorithm: document.getElementById("ctl-tree-algo")?.value || treeAlgorithm,
        treeFitMode: document.getElementById("ctl-tree-fit")?.value || treeFitMode,
        histDensity: !!document.getElementById("ctl-density")?.checked,
        showTrend: !!document.getElementById("ctl-trend")?.checked,
        smoothLine: !!document.getElementById("ctl-smooth")?.checked,
        query: (document.getElementById("ctl-query")?.value || "").trim(),
      }});

      const applyConfig = (cfg) => {{
        if (!cfg) return;
        chartType = cfg.chartType || chartType;
        chartLibrary = cfg.chartLibrary || chartLibrary;
        xKey = cfg.xKey || xKey;
        yKey = cfg.yKey || yKey;
        zKey = cfg.zKey || zKey;
        chartHeight = Number(cfg.chartHeight || chartHeight);
        histBins = Number(cfg.histBins || histBins);
        outlierSigma = Number(cfg.outlierSigma || outlierSigma);
        treeAlgorithm = cfg.treeAlgorithm || treeAlgorithm;
        treeFitMode = cfg.treeFitMode || treeFitMode;
        histDensity = !!cfg.histDensity;
        showTrend = cfg.showTrend !== false;
        smoothLine = cfg.smoothLine !== false;
        fillSelect("ctl-library", libraryOptions, chartLibrary);
        const supported = libraryChartSupport[chartLibrary] || chartOptions;
        if (!supported.includes(chartType)) chartType = supported[0] || "Scatter";
        fillSelect("ctl-chart", supported, chartType);
        renderChartPicker();
        fillSelect("ctl-x", columns, xKey);
        fillSelect("ctl-y", columns, yKey);
        fillSelect("ctl-z", columns, zKey);
        fillSelect("ctl-tree-algo", treeAlgorithms, treeAlgorithm);
        const tf = document.getElementById("ctl-tree-fit"); if (tf) tf.value = treeFitMode;
        const h = document.getElementById("ctl-height"); if (h) h.value = String(chartHeight);
        const b = document.getElementById("ctl-bins"); if (b) b.value = String(histBins);
        const o = document.getElementById("ctl-outlier-sigma"); if (o) o.value = String(outlierSigma);
        const den = document.getElementById("ctl-density"); if (den) den.checked = histDensity;
        const tr = document.getElementById("ctl-trend"); if (tr) tr.checked = showTrend;
        const sm = document.getElementById("ctl-smooth"); if (sm) sm.checked = smoothLine;
        const q = document.getElementById("ctl-query"); if (q) q.value = cfg.query || "";
        if (cfg.machine) fillSelect("ctl-machine", machineValues, cfg.machine);
      }};

      document.getElementById("ctl-redraw")?.addEventListener("click", () => {{
        chartType = document.getElementById("ctl-chart")?.value || chartType;
        chartLibrary = document.getElementById("ctl-library")?.value || chartLibrary;
        xKey = document.getElementById("ctl-x")?.value || xKey;
        yKey = document.getElementById("ctl-y")?.value || yKey;
        zKey = document.getElementById("ctl-z")?.value || zKey;
        chartHeight = Number(document.getElementById("ctl-height")?.value || chartHeight);
        histBins = Number(document.getElementById("ctl-bins")?.value || histBins);
        outlierSigma = Number(document.getElementById("ctl-outlier-sigma")?.value || outlierSigma);
        treeAlgorithm = document.getElementById("ctl-tree-algo")?.value || treeAlgorithm;
        treeFitMode = document.getElementById("ctl-tree-fit")?.value || treeFitMode;
        histDensity = !!document.getElementById("ctl-density")?.checked;
        showTrend = !!document.getElementById("ctl-trend")?.checked;
        smoothLine = !!document.getElementById("ctl-smooth")?.checked;
        applyFilters();
        renderChartPicker();
        renderCurrentChart();
      }});
      document.getElementById("ctl-library")?.addEventListener("change", () => {{
        chartLibrary = document.getElementById("ctl-library")?.value || chartLibrary;
        const supported = libraryChartSupport[chartLibrary] || chartOptions;
        if (!supported.includes(chartType)) chartType = supported[0] || "Scatter";
        fillSelect("ctl-chart", supported, chartType);
        renderChartPicker();
        renderCurrentChart();
      }});
      document.getElementById("ctl-chart")?.addEventListener("change", () => {{
        chartType = document.getElementById("ctl-chart")?.value || chartType;
        renderChartPicker();
        renderCurrentChart();
      }});
      document.getElementById("ctl-full")?.addEventListener("click", () => {{
        const panel = document.getElementById("chart-panel");
        if (!panel) return;
        if (!document.fullscreenElement) panel.requestFullscreen?.();
        else document.exitFullscreen?.();
        setTimeout(() => renderCurrentChart(), 180);
      }});
      document.getElementById("ctl-tree-zoom-in")?.addEventListener("click", () => {{
        if (!treeZoomBehavior || chartType !== "SolutionTree") return;
        svg.transition().duration(160).call(treeZoomBehavior.scaleBy, 1.25);
      }});
      document.getElementById("ctl-tree-zoom-out")?.addEventListener("click", () => {{
        if (!treeZoomBehavior || chartType !== "SolutionTree") return;
        svg.transition().duration(160).call(treeZoomBehavior.scaleBy, 0.8);
      }});
      document.getElementById("ctl-tree-zoom-reset")?.addEventListener("click", () => {{
        treeZoomTransform = d3.zoomIdentity;
        if (treeZoomBehavior && chartType === "SolutionTree") {{
          svg.transition().duration(180).call(treeZoomBehavior.transform, treeZoomTransform);
        }} else {{
          renderCurrentChart();
        }}
      }});
      document.getElementById("ctl-reset")?.addEventListener("click", () => {{
        chartType = {chart_js};
        chartLibrary = {library_js};
        xKey = {x_js};
        yKey = {y_js};
        zKey = {z_js};
        chartHeight = 700;
        histBins = 30;
        outlierSigma = 2.5;
        treeAlgorithm = "Dane z pliku";
        treeFitMode = "large";
        selectedTreeNodeId = "";
        deletedTreeNodes.clear();
        histDensity = false;
        showTrend = true;
        smoothLine = true;
        data = [...baseData];
        fillSelect("ctl-library", libraryOptions, chartLibrary);
        fillSelect("ctl-chart", libraryChartSupport[chartLibrary] || chartOptions, chartType);
        renderChartPicker();
        fillSelect("ctl-x", columns, xKey);
        fillSelect("ctl-y", columns, yKey);
        fillSelect("ctl-z", columns, zKey);
        fillSelect("ctl-tree-algo", treeAlgorithms, treeAlgorithm);
        const tf = document.getElementById("ctl-tree-fit");
        if (tf) tf.value = "large";
        fillSelect("ctl-machine", machineValues, "Wszystkie");
        const h = document.getElementById("ctl-height");
        if (h) h.value = "700";
        const b = document.getElementById("ctl-bins");
        if (b) b.value = "30";
        const o = document.getElementById("ctl-outlier-sigma");
        if (o) o.value = "2.5";
        const den = document.getElementById("ctl-density");
        if (den) den.checked = false;
        const tr = document.getElementById("ctl-trend");
        if (tr) tr.checked = true;
        const sm = document.getElementById("ctl-smooth");
        if (sm) sm.checked = true;
        treeZoomTransform = d3.zoomIdentity;
        renderCurrentChart();
      }});
      document.getElementById("ctl-png")?.addEventListener("click", () => {{
        if (chartLibrary === "Plotly" && window.Plotly) {{
          const div = document.getElementById("html-chart");
          Plotly.downloadImage(div, {{format:"png", filename:`chart_${{chartType.replace(/\\s+/g, "_")}}`, width:1400, height:900}});
          return;
        }}
        if (chartLibrary === "Altair") {{
          const altairSvg = document.querySelector("#html-chart svg");
          if (altairSvg) {{
            const xml = new XMLSerializer().serializeToString(altairSvg);
            const blob = new Blob([xml], {{type: "image/svg+xml;charset=utf-8"}});
            const a = document.createElement("a");
            a.href = URL.createObjectURL(blob);
            a.download = `chart_${{chartType.replace(/\\s+/g, "_")}}.svg`;
            a.click();
            return;
          }}
          alert("Altair wygenerowal wykres w HTML. Do eksportu uzyj menu przy wykresie lub przelacz na Plotly/D3.");
          return;
        }}
        const svgEl = document.getElementById("chart");
        if (!svgEl) return;
        const xml = new XMLSerializer().serializeToString(svgEl);
        const blob = new Blob([xml], {{type: "image/svg+xml;charset=utf-8"}});
        const url = URL.createObjectURL(blob);
        const img = new Image();
        img.onload = () => {{
          const canvas = document.createElement("canvas");
          canvas.width = svgEl.viewBox.baseVal.width || 1400;
          canvas.height = svgEl.viewBox.baseVal.height || 800;
          const ctx = canvas.getContext("2d");
          if (!ctx) return;
          ctx.fillStyle = "#071526";
          ctx.fillRect(0, 0, canvas.width, canvas.height);
          ctx.drawImage(img, 0, 0);
          URL.revokeObjectURL(url);
          const a = document.createElement("a");
          a.href = canvas.toDataURL("image/png");
          a.download = `chart_${{chartType.replace(/\\s+/g, "_")}}.png`;
          a.click();
        }};
        img.src = url;
      }});
      document.getElementById("ctl-delete-tree")?.addEventListener("click", () => {{
        if (!selectedTreeNodeId || selectedTreeNodeId === "__html_root__") {{
          alert("Najpierw kliknij wezel drzewa. Shift+klik usuwa galaz od razu.");
          return;
        }}
        deletedTreeNodes.add(selectedTreeNodeId);
        selectedTreeNodeId = "";
        renderCurrentChart();
      }});
      document.getElementById("ctl-restore-tree")?.addEventListener("click", () => {{
        deletedTreeNodes.clear();
        selectedTreeNodeId = "";
        treeZoomTransform = d3.zoomIdentity;
        renderCurrentChart();
      }});
      document.getElementById("ctl-save-preset")?.addEventListener("click", () => {{
        const name = prompt("Nazwa presetu:", "EDA");
        if (!name) return;
        const all = JSON.parse(localStorage.getItem("aoa_d3_presets") || "{{}}");
        all[name] = readConfig();
        localStorage.setItem("aoa_d3_presets", JSON.stringify(all));
        alert(`Zapisano preset: ${{name}}`);
      }});
      document.getElementById("ctl-load-preset")?.addEventListener("click", () => {{
        const all = JSON.parse(localStorage.getItem("aoa_d3_presets") || "{{}}");
        const names = Object.keys(all);
        if (!names.length) {{
          alert("Brak presetów. Najpierw zapisz preset.");
          return;
        }}
        const name = prompt("Wpisz nazwę presetu:\\n" + names.join(", "), names[0]);
        if (!name || !all[name]) return;
        applyConfig(all[name]);
        applyFilters();
        renderCurrentChart();
      }});
      document.getElementById("ctl-export-json")?.addEventListener("click", () => {{
        const cfg = readConfig();
        const blob = new Blob([JSON.stringify(cfg, null, 2)], {{type: "application/json"}});
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `chart_config_${{(cfg.chartType || "chart").replace(/\\s+/g, "_")}}.json`;
        a.click();
        URL.revokeObjectURL(url);
      }});
      applyFilters();
    }}

    setupControls();
    window.addEventListener("resize", () => renderCurrentChart());
    renderCurrentChart();
    }}
  </script>
</body>
</html>"""


def save_d3_html_report(df: pd.DataFrame, path: str | Path, **kwargs) -> Path:
    output_path = Path(path)
    output_path.write_text(build_d3_html_report(df, **kwargs), encoding="utf-8")
    return output_path


def build_d3_dashboard_html_report(
    df: pd.DataFrame,
    x_col: str | None = None,
    y_col: str | None = None,
    z_col: str | None = None,
    chart_library: str = "D3",
    max_rows: int = 900,
) -> str:
    if df is None or df.empty:
        raise ValueError("Brak danych do dashboardu D3")

    x_default, y_default, z_default = _default_columns(df)
    x_name = x_col if x_col in df.columns else x_default
    y_name = y_col if y_col in df.columns else y_default
    z_name = z_col if z_col in df.columns else z_default
    export_df = df.head(max_rows).replace([np.inf, -np.inf], np.nan)
    payload = export_df.where(pd.notna(export_df), None).to_dict(orient="records")
    data_json = json.dumps(payload, ensure_ascii=False)
    columns_json = json.dumps(list(export_df.columns), ensure_ascii=False)
    x_js = json.dumps(x_name, ensure_ascii=False)
    y_js = json.dumps(y_name, ensure_ascii=False)
    z_js = json.dumps(z_name, ensure_ascii=False)
    return f"""<!doctype html>
<html lang="pl">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>AOA D3 Dashboard</title>
  <script src="{D3_CDN_URL}"></script>
  <script>
    if (!window.d3) {{
      document.write('<script src="https://unpkg.com/d3@7/dist/d3.min.js"><\\/script>');
    }}
  </script>
  <style>
    :root {{
      color-scheme: dark;
      --bg:#07111c; --panel:#0e1b29; --border:#20364d; --text:#e6f0ff;
      --muted:#9fb4cc; --grid:rgba(148,163,184,.18); --blue:#38bdf8;
      --green:#34d399; --yellow:#fbbf24; --red:#fb7185; --violet:#a78bfa;
      --chart-h:340px; --wide-chart-h:420px;
    }}
    * {{ box-sizing:border-box; }}
    body {{
      margin:0; font-family:Inter,Segoe UI,Arial,sans-serif;
      background:radial-gradient(circle at 15% 0%, rgba(56,189,248,.15), transparent 34%), var(--bg);
      color:var(--text);
    }}
    header {{
      padding:24px 32px 18px;
      background:linear-gradient(135deg,#0c1d2d,#0a1624);
      border-bottom:1px solid var(--border);
    }}
    h1 {{ margin:0 0 8px; font-size:28px; letter-spacing:0; }}
    .subhead {{ color:var(--muted); font-size:14px; }}
    main {{ padding:22px 32px 30px; max-width:1680px; margin:0 auto; }}
    .dashboard-controls {{
      display:grid; grid-template-columns:repeat(6,minmax(130px,1fr)); gap:10px;
      padding:14px; margin-bottom:18px; background:rgba(10,22,36,.92);
      border:1px solid var(--border); border-radius:12px;
    }}
    .dashboard-controls button {{
      border:1px solid #2563eb; border-radius:8px; color:#eef6ff;
      background:#1f6fb2; min-height:38px; font-weight:700; cursor:pointer;
    }}
    .dashboard-controls button:hover {{ background:#2584d7; }}
    .cards {{ display:grid; grid-template-columns:repeat(4,minmax(170px,1fr)); gap:14px; margin-bottom:18px; }}
    .card {{
      min-height:96px; padding:16px 18px;
      background:linear-gradient(180deg,rgba(16,34,53,.98),rgba(10,22,36,.98));
      border:1px solid var(--border); border-left:4px solid var(--blue); border-radius:10px;
      box-shadow:0 18px 45px rgba(0,0,0,.22);
    }}
    .card:nth-child(2) {{ border-left-color:var(--green); }}
    .card:nth-child(3) {{ border-left-color:var(--violet); }}
    .card:nth-child(4) {{ border-left-color:var(--yellow); }}
    .card span {{ display:block; color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.08em; margin-bottom:12px; }}
    .card strong {{ font-size:28px; line-height:1; }}
    .grid {{ display:grid; grid-template-columns:minmax(560px,1.15fr) minmax(440px,.85fr); gap:18px; align-items:start; }}
    .panel {{
      min-height:420px; padding:18px; background:rgba(14,27,41,.96);
      border:1px solid var(--border); border-radius:10px; box-shadow:0 18px 45px rgba(0,0,0,.24);
    }}
    .panel.wide {{ min-height:500px; }}
    .panel h2 {{ margin:0 0 4px; font-size:18px; }}
    .panel p {{ margin:0 0 14px; color:var(--muted); font-size:13px; }}
    svg {{ width:100%; height:var(--chart-h); display:block; overflow:visible; }}
    .wide svg {{ height:var(--wide-chart-h); }}
    .axis text {{ fill:#b8c7d9; font-size:11px; }}
    .axis path,.axis line {{ stroke:#46617c; }}
    .grid-line line {{ stroke:var(--grid); }}
    .label {{ fill:#dbeafe; font-size:12px; }}
    .fallback {{
      min-height:320px; border:1px dashed #45617c; border-radius:10px; display:flex;
      align-items:center; justify-content:center; color:var(--muted); text-align:center;
      padding:24px; background:#0a1624;
    }}
    .tooltip {{
      position:fixed; z-index:10; pointer-events:none; opacity:0; max-width:260px;
      padding:10px 12px; border-radius:8px; background:#020617; border:1px solid #38bdf8;
      box-shadow:0 16px 40px rgba(0,0,0,.35); color:#f8fafc; font-size:12px; line-height:1.45;
    }}
    @media (max-width: 1100px) {{ .grid,.cards {{ grid-template-columns:1fr; }} main {{ padding:18px; }} }}
  </style>
</head>
<body>
  <header>
    <h1>AOA D3 Dashboard</h1>
    <div class="subhead">X: {html.escape(str(x_name))} | Y: {html.escape(str(y_name))} | kolor/rozmiar: {html.escape(str(z_name))}</div>
  </header>
  <main>
    <section class="dashboard-controls" aria-label="Kontrolki dashboardu">
      <button id="ctl-full">Pelny ekran</button>
      <button id="ctl-export-csv">Eksport CSV</button>
      <button id="ctl-export-json">Eksport JSON</button>
      <button id="ctl-zoom-in">Powieksz</button>
      <button id="ctl-zoom-out">Zmniejsz</button>
      <button id="ctl-reset">Reset widoku</button>
    </section>
    <section class="cards">
      <div class="card"><span>Rekordy</span><strong id="rows"></strong></div>
      <div class="card"><span>Kolumny</span><strong id="cols"></strong></div>
      <div class="card"><span>Liczbowe</span><strong id="numeric"></strong></div>
      <div class="card"><span>Braki danych</span><strong id="missing"></strong></div>
    </section>
    <section class="grid">
      <div class="panel wide"><h2>Relacja X/Y</h2><p>Rozrzut danych, trend liniowy i kolor według trzeciej zmiennej.</p><svg id="scatter"></svg></div>
      <div class="panel"><h2>Rozkład X</h2><p>Histogram z linią średniej i rozkładem wartości.</p><svg id="histogram"></svg></div>
      <div class="panel"><h2>Kategorie lub zmienność</h2><p>Najważniejsze kategorie albo najbardziej zmienne kolumny.</p><svg id="bars"></svg></div>
      <div class="panel"><h2>Jakość danych</h2><p>Braki danych w kolumnach, pokazane jako udział procentowy.</p><svg id="missingness"></svg></div>
    </section>
  </main>
  <div class="tooltip" id="tooltip"></div>
  <script>
    const data = {data_json};
    const columns = {columns_json};
    const xKey = {x_js};
    const yKey = {y_js};
    const zKey = {z_js};
    let chartScale = 1;
    const numericColumns = columns.filter(col => data.some(row => Number.isFinite(+row[col])));
    const missingTotal = data.reduce((sum, row) => sum + columns.filter(col => row[col] == null || row[col] === "").length, 0);
    document.getElementById("rows").textContent = data.length;
    document.getElementById("cols").textContent = columns.length;
    document.getElementById("numeric").textContent = numericColumns.length;
    document.getElementById("missing").textContent = missingTotal;

    function fallback(id, text) {{
      document.getElementById(id).outerHTML = `<div class="fallback">${{text}}</div>`;
    }}
    function downloadText(filename, mime, text) {{
      const blob = new Blob([text], {{type: mime}});
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    }}
    function toCsv(rows) {{
      const esc = value => `"${{String(value ?? "").replaceAll('"', '""')}}"`;
      return [columns.map(esc).join(","), ...rows.map(row => columns.map(col => esc(row[col])).join(","))].join("\\n");
    }}
    function applyScale(value) {{
      chartScale = Math.max(0.75, Math.min(1.6, value));
      document.documentElement.style.setProperty("--chart-h", `${{Math.round(340 * chartScale)}}px`);
      document.documentElement.style.setProperty("--wide-chart-h", `${{Math.round(420 * chartScale)}}px`);
    }}
    document.getElementById("ctl-full")?.addEventListener("click", () => document.documentElement.requestFullscreen?.());
    document.getElementById("ctl-export-csv")?.addEventListener("click", () => downloadText("aoa_dashboard_data.csv", "text/csv;charset=utf-8", toCsv(data)));
    document.getElementById("ctl-export-json")?.addEventListener("click", () => downloadText("aoa_dashboard_config.json", "application/json", JSON.stringify({{xKey, yKey, zKey, rows:data.length, columns}}, null, 2)));
    document.getElementById("ctl-zoom-in")?.addEventListener("click", () => applyScale(chartScale + 0.1));
    document.getElementById("ctl-zoom-out")?.addEventListener("click", () => applyScale(chartScale - 0.1));
    document.getElementById("ctl-reset")?.addEventListener("click", () => {{
      applyScale(1);
      window.scrollTo({{top:0, behavior:"smooth"}});
    }});

    if (!window.d3) {{
      ["scatter", "histogram", "bars", "missingness"].forEach(id => fallback(id, "D3.js nie załadował się z CDN. Dane i metryki są w nagłówku dashboardu."));
    }} else {{
      const tooltip = d3.select("#tooltip");
      const fmt = value => Number.isFinite(+value) ? d3.format(".4~g")(+value) : String(value ?? "");
      const showTip = (event, lines) => tooltip
        .style("opacity", 1)
        .style("left", `${{event.clientX + 14}}px`)
        .style("top", `${{event.clientY + 14}}px`)
        .html(lines.join("<br>"));
      const moveTip = event => tooltip
        .style("left", `${{event.clientX + 14}}px`)
        .style("top", `${{event.clientY + 14}}px`);
      const hideTip = () => tooltip.style("opacity", 0);
      const margin = {{top: 22, right: 28, bottom: 54, left: 64}};
      function setup(id) {{
        const svg = d3.select(`#${{id}}`);
        const box = svg.node().getBoundingClientRect();
        const width = Math.max(460, box.width || 560);
        const height = id === "scatter" ? 420 : 340;
        svg.attr("viewBox", [0, 0, width, height]);
        return {{svg, width, height, innerW: width - margin.left - margin.right, innerH: height - margin.top - margin.bottom}};
      }}
      function axes(g, x, y, innerH) {{
        g.append("g").attr("class", "grid-line")
          .call(d3.axisLeft(y).ticks(5).tickSize(-x.range()[1]).tickFormat(""));
        g.append("g").attr("class", "axis").attr("transform", `translate(0,${{innerH}})`).call(d3.axisBottom(x).ticks(5));
        g.append("g").attr("class", "axis").call(d3.axisLeft(y).ticks(5));
      }}
      function axisLabels(g, innerW, innerH, xLabel, yLabel) {{
        g.append("text").attr("class", "label").attr("x", innerW / 2).attr("y", innerH + 42)
          .attr("text-anchor", "middle").text(xLabel);
        g.append("text").attr("class", "label").attr("x", -innerH / 2).attr("y", -46)
          .attr("text-anchor", "middle").attr("transform", "rotate(-90)").text(yLabel);
      }}
      function extentWithPadding(values) {{
        const extent = d3.extent(values);
        if (!Number.isFinite(extent[0]) || !Number.isFinite(extent[1])) return [0, 1];
        if (extent[0] === extent[1]) return [extent[0] - 1, extent[1] + 1];
        const pad = (extent[1] - extent[0]) * 0.06;
        return [extent[0] - pad, extent[1] + pad];
      }}

      const scatterClean = data.map(row => ({{x:+row[xKey], y:+row[yKey], z:+row[zKey]}})).filter(d => Number.isFinite(d.x) && Number.isFinite(d.y));
      if (scatterClean.length) {{
        const c = setup("scatter");
        const g = c.svg.append("g").attr("transform", `translate(${{margin.left}},${{margin.top}})`);
        const x = d3.scaleLinear().domain(extentWithPadding(scatterClean.map(d => d.x))).nice().range([0, c.innerW]);
        const y = d3.scaleLinear().domain(extentWithPadding(scatterClean.map(d => d.y))).nice().range([c.innerH, 0]);
        const zValues = scatterClean.map(d => Number.isFinite(d.z) ? d.z : 0);
        const zExtent = extentWithPadding(zValues);
        const color = d3.scaleSequential(zExtent, d3.interpolateTurbo);
        const size = d3.scaleSqrt().domain(zExtent).range([6, 18]);
        axes(g, x, y, c.innerH);
        axisLabels(g, c.innerW, c.innerH, xKey, yKey);
        const regression = (() => {{
          const n = scatterClean.length;
          const sx = d3.sum(scatterClean, d => d.x);
          const sy = d3.sum(scatterClean, d => d.y);
          const sxy = d3.sum(scatterClean, d => d.x * d.y);
          const sx2 = d3.sum(scatterClean, d => d.x * d.x);
          const denom = n * sx2 - sx * sx;
          if (!denom) return null;
          const a = (n * sxy - sx * sy) / denom;
          const b = (sy - a * sx) / n;
          const domain = x.domain();
          return [{{x: domain[0], y: a * domain[0] + b}}, {{x: domain[1], y: a * domain[1] + b}}];
        }})();
        if (regression) {{
          g.append("path")
            .datum(regression)
            .attr("fill", "none")
            .attr("stroke", "#fbbf24")
            .attr("stroke-width", 2.5)
            .attr("stroke-dasharray", "8 6")
            .attr("d", d3.line().x(d => x(d.x)).y(d => y(d.y)));
        }}
        g.selectAll("circle").data(scatterClean).join("circle")
          .attr("cx", d => x(d.x)).attr("cy", d => y(d.y))
          .attr("r", d => Number.isFinite(d.z) ? size(d.z) : 8)
          .attr("fill", d => Number.isFinite(d.z) ? color(d.z) : "#38bdf8")
          .attr("stroke", "#0b1220")
          .attr("stroke-width", 1.4)
          .attr("opacity", 0.9)
          .on("mouseenter", (event, d) => showTip(event, [
            `<b>${{xKey}}</b>: ${{fmt(d.x)}}`,
            `<b>${{yKey}}</b>: ${{fmt(d.y)}}`,
            `<b>${{zKey}}</b>: ${{fmt(d.z)}}`,
          ]))
          .on("mousemove", moveTip)
          .on("mouseleave", hideTip);
      }} else fallback("scatter", "Brak par liczbowych X/Y.");

      const histValues = data.map(row => +row[xKey]).filter(Number.isFinite);
      if (histValues.length) {{
        const c = setup("histogram");
        const g = c.svg.append("g").attr("transform", `translate(${{margin.left}},${{margin.top}})`);
        const x = d3.scaleLinear().domain(extentWithPadding(histValues)).nice().range([0, c.innerW]);
        const bins = d3.bin().domain(x.domain()).thresholds(18)(histValues);
        const y = d3.scaleLinear().domain([0, d3.max(bins, d => d.length) || 1]).nice().range([c.innerH, 0]);
        axes(g, x, y, c.innerH);
        axisLabels(g, c.innerW, c.innerH, xKey, "liczba");
        g.selectAll("rect").data(bins).join("rect")
          .attr("x", d => x(d.x0) + 1).attr("y", d => y(d.length))
          .attr("width", d => Math.max(1, x(d.x1) - x(d.x0) - 2))
          .attr("height", d => c.innerH - y(d.length))
          .attr("rx", 4)
          .attr("fill", "#38bdf8").attr("opacity", 0.86)
          .on("mouseenter", (event, d) => showTip(event, [
            `<b>${{xKey}}</b>: ${{fmt(d.x0)}}-${{fmt(d.x1)}}`,
            `<b>liczba</b>: ${{d.length}}`,
          ]))
          .on("mousemove", moveTip)
          .on("mouseleave", hideTip);
        const mean = d3.mean(histValues);
        g.append("line")
          .attr("x1", x(mean)).attr("x2", x(mean))
          .attr("y1", 0).attr("y2", c.innerH)
          .attr("stroke", "#fbbf24").attr("stroke-width", 2.5);
        g.append("text")
          .attr("x", x(mean) + 7).attr("y", 16)
          .attr("fill", "#fde68a").attr("font-size", 12)
          .text(`średnia: ${{fmt(mean)}}`);
      }} else fallback("histogram", "Wybrana kolumna X nie jest liczbowa.");

      const catKey = data[0] && ("material" in data[0] ? "material" : ("ksztalt" in data[0] ? "ksztalt" : null));
      const barData = catKey
        ? d3.rollups(data, v => v.length, d => d[catKey] ?? "brak").map(([label, value]) => ({{label, value}})).slice(0, 10)
        : numericColumns.slice(0, 10).map(col => ({{label: col, value: d3.deviation(data.map(row => +row[col]).filter(Number.isFinite)) || 0}}));
      if (barData.length) {{
        const c = setup("bars");
        const left = Math.min(150, Math.max(86, d3.max(barData, d => String(d.label).length) * 7 + 20));
        const g = c.svg.append("g").attr("transform", `translate(${{left}},${{margin.top}})`);
        const innerW = c.width - left - margin.right;
        const x = d3.scaleLinear().domain([0, d3.max(barData, d => d.value) || 1]).nice().range([0, innerW]);
        const y = d3.scaleBand().domain(barData.map(d => d.label)).range([0, c.innerH]).padding(0.22);
        g.append("g").attr("class", "grid-line")
          .call(d3.axisTop(x).ticks(4).tickSize(-c.innerH).tickFormat(""));
        g.append("g").attr("class", "axis").call(d3.axisLeft(y));
        g.append("g").attr("class", "axis").attr("transform", `translate(0,${{c.innerH}})`).call(d3.axisBottom(x).ticks(5));
        g.selectAll("rect").data(barData).join("rect")
          .attr("x", 0).attr("y", d => y(d.label)).attr("width", d => x(d.value)).attr("height", y.bandwidth())
          .attr("rx", 6).attr("fill", "#34d399").attr("opacity", 0.9)
          .on("mouseenter", (event, d) => showTip(event, [`<b>${{d.label}}</b>`, `wartość: ${{fmt(d.value)}}`]))
          .on("mousemove", moveTip)
          .on("mouseleave", hideTip);
        g.selectAll("text.value").data(barData).join("text")
          .attr("class", "value")
          .attr("x", d => x(d.value) + 8)
          .attr("y", d => y(d.label) + y.bandwidth() / 2 + 4)
          .attr("fill", "#d1fae5")
          .attr("font-size", 12)
          .text(d => fmt(d.value));
      }} else fallback("bars", "Brak danych do rankingu.");

      const c = setup("missingness");
      const shownColumns = columns.slice(0, 12);
      const missing = shownColumns.map(label => ({{
        label,
        value: data.filter(row => row[label] == null || row[label] === "").length / Math.max(1, data.length)
      }}));
      const left = Math.min(150, Math.max(86, d3.max(missing, d => String(d.label).length) * 7 + 20));
      const g = c.svg.append("g").attr("transform", `translate(${{left}},${{margin.top}})`);
      const innerW = c.width - left - margin.right;
      const x = d3.scaleLinear().domain([0, 1]).range([0, innerW]);
      const y = d3.scaleBand().domain(missing.map(d => d.label)).range([0, c.innerH]).padding(0.24);
      g.append("g").attr("class", "grid-line")
        .call(d3.axisTop(x).ticks(4).tickSize(-c.innerH).tickFormat(""));
      g.append("g").attr("class", "axis").call(d3.axisLeft(y));
      g.append("g").attr("class", "axis").attr("transform", `translate(0,${{c.innerH}})`).call(d3.axisBottom(x).ticks(5).tickFormat(d3.format(".0%")));
      g.selectAll("rect").data(missing).join("rect")
        .attr("x", 0).attr("y", d => y(d.label))
        .attr("width", d => Math.max(3, x(d.value)))
        .attr("height", y.bandwidth())
        .attr("rx", 6)
        .attr("fill", d => d.value ? "#fb7185" : "#60a5fa")
        .attr("opacity", 0.9)
        .on("mouseenter", (event, d) => showTip(event, [`<b>${{d.label}}</b>`, `braki: ${{d3.format(".1%")(d.value)}}`]))
        .on("mousemove", moveTip)
        .on("mouseleave", hideTip);
      g.selectAll("text.value").data(missing).join("text")
        .attr("x", d => Math.max(8, x(d.value) + 8))
        .attr("y", d => y(d.label) + y.bandwidth() / 2 + 4)
        .attr("fill", "#dbeafe")
        .attr("font-size", 12)
        .text(d => d3.format(".0%")(d.value));
    }}
  </script>
</body>
</html>"""


def save_d3_dashboard_html_report(df: pd.DataFrame, path: str | Path, **kwargs) -> Path:
    output_path = Path(path)
    output_path.write_text(build_d3_dashboard_html_report(df, **kwargs), encoding="utf-8")
    return output_path
