from pathlib import Path
import sys
import pytest

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2] / "shared"))
from retrieval_core import cwc_kg_m2

sys.path.insert(0, str(HERE.parents[1] / "src"))
from experiment import OUTPUT_BANDS


def test_leaf_cwc_formula():
    assert cwc_kg_m2(0.02, 2.5) == pytest.approx(0.5)


def test_experiment04_output_contract():
    assert OUTPUT_BANDS == (
        "CWC_kg_m2_leaf", "CWC_ensemble_SD_kg_m2", "NDII", "MSI", "NDVI"
    )
