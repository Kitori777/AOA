from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

import pandas as pd


def test_legacy_cli_module_was_removed_after_package_split():
    assert not Path("src/AOA/cli.py").exists()


def test_esm_data_is_the_only_tracked_data_source():
    esm_path = Path("data/esm/esm_jobs.csv")
    assert esm_path.exists()
    existing = sorted(path.as_posix() for path in Path("data").rglob("*") if path.is_file())
    expected = [
        "data/esm/esm_jobs.csv",
        "data/esm/README.md",
        "data/esm/article/README.md",
        "data/esm/article/mper-2017-0026.pdf",
    ]
    expected += [f"data/esm/article/esm_paper_0{i}.csv" for i in range(1, 5)]
    expected += ["data/esm/article/mper_2017_rys_11.csv"]
    expected += [f"data/esm/article/dylewski/Dylewski_1M_Przyklad_{i}.csv" for i in range(1, 5)]
    expected += ["data/esm/article/mper_2014_sheet_waste.csv"]
    expected += ["data/esm/article/costs/README.md", "data/esm/article/costs/manifest.json"]
    sources = Path("data/esm/article/sources")
    expected += [
        (sources / name).as_posix()
        for name in (
            "README.md",
            "ESM (2).pdf",
            "mper-2017-0026.pdf",
            "Art3 -v12pp.docx",
            "Art-Dylewski_J_D.docx",
            "Dylewski_Jardzioch-MPER-2014.pdf",
        )
    ]
    costs = Path("data/esm/article/costs")
    cases = json.loads((costs / "manifest.json").read_text(encoding="utf-8"))
    assert len(cases) == 16
    assert not list(costs.glob("*.csv"))
    assert {p.name for p in costs.iterdir() if p.is_dir()} == {
        "ART3_1_maszyna",
        "DYLEWSKI_2_maszyny",
    }
    expected += [(costs / case["file"]).as_posix() for case in cases]
    root = Path("data/esm/two_stage")
    examples = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    expected += [(root / "manifest.json").as_posix(), (root / "README.md").as_posix()]
    for example in examples:
        folder = root / Path(example["file"]).parent
        expected += [
            (root / example["file"]).as_posix(),
            *[(folder / name).as_posix() for name in ("bom.csv", "inventory.csv", "README.md")],
        ]
    what_if = Path("data/esm/what_if")
    what_if_cases = json.loads((what_if / "manifest.json").read_text(encoding="utf-8"))
    expected += [(what_if / "README.md").as_posix(), (what_if / "manifest.json").as_posix()]
    for case in what_if_cases:
        folder = what_if / Path(case["file"]).parent
        expected += [
            (what_if / case["file"]).as_posix(),
            *[(folder / name).as_posix() for name in ("bom.csv", "inventory.csv", "README.md")],
        ]
    expected += [
        f"data/esm/study/{name}.csv"
        for name in ("study_supply", "bom", "inventory", "suppliers", "setup_matrix")
    ]
    expected += [
        f"data/esm/experiments/{name}.csv"
        for name in (
            "most_3m", "two_thresholds", "grace", "eco_tie",
            "lots/shared_risk", "lots/bom", "lots/inventory", "lots/suppliers",
            "06_remis", "07_najkrotsze", "08_trzeci_etap",
            "09_czekanie/09_czekanie", "09_czekanie/bom", "09_czekanie/inventory",
            "10_dostawcy/10_dostawcy", "10_dostawcy/bom", "10_dostawcy/inventory",
            "10_dostawcy/suppliers", "11_zapas_czasu", "12_minuta_awarii",
            "13_arkusze_kary", "14_robust",
            "15_przezbrojenia/15_przezbrojenia", "15_przezbrojenia/setup_matrix",
        )
    ]
    assert existing == sorted(expected)


def test_collected_sources_preserve_the_original_documents():
    sources = Path("data/esm/article/sources")
    expected = {
        "Dylewski_Jardzioch-MPER-2014.pdf": "97d86f7b974f07429b0665d65dc98ec651bdd912730db1674255dbd715d61abc",
        "ESM (2).pdf": "2dbe3d002a60224045e901bbd8f7f7cd26ca685a0167eb8fea34ce68f8c2b5f4",
        "mper-2017-0026.pdf": "560185d311cc503abbc19a637c4024bdc65caf391cb282ac511ac9eec15e0dff",
        "Art3 -v12pp.docx": "c160a6d497b60b79caf6f9153547b4d70444117e62e5773597891d43a437225e",
        "Art-Dylewski_J_D.docx": "6f8ade683b4e245b51cb01b4031327cd20411dc9844f591533aaea6ee3a33a88",
    }
    for name, digest in expected.items():
        assert sha256((sources / name).read_bytes()).hexdigest() == digest
    assert (sources / "mper-2017-0026.pdf").read_bytes() == Path(
        "data/esm/article/mper-2017-0026.pdf"
    ).read_bytes()


def test_synthetic_regression_data_is_outside_the_selectable_data_directory():
    assert not Path("data/esm/examples").exists()
    assert len(list(Path("tests/fixtures/esm").glob("*.csv"))) == 17


def test_esm_sample_matches_the_four_job_pdf_example() -> None:
    project_root = Path(__file__).resolve().parents[2]
    esm = pd.read_csv(project_root / "data" / "esm" / "esm_jobs.csv")

    assert list(esm.columns) == ["zlecenie", "czas_obrobki_min", "termin_min"]
    assert esm.to_dict("records") == [
        {"zlecenie": "Z1", "czas_obrobki_min": 10, "termin_min": 150},
        {"zlecenie": "Z2", "czas_obrobki_min": 20, "termin_min": 30},
        {"zlecenie": "Z3", "czas_obrobki_min": 100, "termin_min": 110},
        {"zlecenie": "Z4", "czas_obrobki_min": 50, "termin_min": 60},
    ]


def test_gitignore_keeps_only_esm_data_and_local_backups():
    text = Path(".gitignore").read_text(encoding="utf-8")
    assert "/data/*" in text
    assert "!/data/esm/" in text
    assert "!/data/esm/esm_jobs.csv" in text
    assert "!/data/esm/examples/" not in text
    assert "!/data/esm/article/" in text
    assert ".aoa-backups/" in text
    assert ".pytest-run/" in text
    assert ".uv-cache-codex/" in text
