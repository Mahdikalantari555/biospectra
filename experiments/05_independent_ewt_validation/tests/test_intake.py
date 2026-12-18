import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_zenodo_selection_is_small_by_default():
    module = load_module("acquire_datasets", "src/acquire_datasets.py")
    files = [{"key": "SAIHANBA_canopy_ref_EWT.csv"},
             {"key": "PROSAIL_Simulated_Data_5w-LHS+PPF.csv"}]
    assert [f["key"] for f in module.select_zenodo_files(files, False)] == ["SAIHANBA_canopy_ref_EWT.csv"]


def test_simulated_files_are_opt_in():
    module = load_module("acquire_datasets", "src/acquire_datasets.py")
    files = [{"key": "SAIHANBA_canopy_ref_EWT.csv"},
             {"key": "PROSAIL_Simulated_Data_5w-LHS+PPF.csv"}]
    assert len(module.select_zenodo_files(files, True)) == 2


def test_csv_inspection_finds_ewt_and_sample_id(tmp_path):
    module = load_module("inspect_datasets", "src/inspect_datasets.py")
    p = tmp_path / "sample.csv"
    p.write_text("sample_id,EWT_g_cm2,species\nA01,0.012,grass\n", encoding="utf-8")
    with p.open(encoding="utf-8", newline="") as stream:
        info = module.csv_info(stream)
    assert "EWT_g_cm2" in info["target_name_candidates"]
    assert info["sample_rows"][0] == ["A01", "0.012", "grass"]
