from pathlib import Path
import importlib.util
p=Path(__file__).resolve().parents[1]/"src"/"experiment.py"
spec=importlib.util.spec_from_file_location("biospectra_experiment09",p)
s=importlib.util.module_from_spec(spec); spec.loader.exec_module(s)
def test_band_order_is_locked():
    assert s.BANDS==("B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12")
def test_inventory_is_non_destructive(tmp_path):
    (tmp_path/"scene.SAFE").mkdir()
    assert s.inventory(tmp_path)==[]
