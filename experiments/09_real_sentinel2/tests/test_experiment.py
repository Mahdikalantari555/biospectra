from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import experiment as s
def test_band_order_is_locked():
    assert s.BANDS==("B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12")
def test_inventory_is_non_destructive(tmp_path):
    (tmp_path/"scene.SAFE").mkdir()
    assert s.inventory(tmp_path)==[]
