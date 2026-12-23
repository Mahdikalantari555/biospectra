"""Unit tests for make_maps.py index spec handling (no network)."""
from pathlib import Path
import sys
import numpy as np

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import make_maps as mm


def _synth_bands():
    return {b: np.full((3, 3), 0.1 + 0.02 * i, dtype=np.float32) for i, b in enumerate(mm.BANDS)}


def test_compute_index_nd_ratio_gvmi():
    R = _synth_bands()
    nd = mm.compute_index(R, {"name": "ND_B6_B12", "type": "normalized_difference", "bands": ["B6", "B12"]})
    assert np.allclose(nd, (R["B6"] - R["B12"]) / (R["B6"] + R["B12"]))

    rat = mm.compute_index(R, {"name": "SR_B6_B12", "type": "ratio", "bands": ["B6", "B12"]})
    assert np.allclose(rat, R["B6"] / R["B12"])

    gv = mm.compute_index(R, mm.DEFAULT_GVMI)
    expected = ((R["B8A"] + 0.1) - (R["B11"] + 0.02)) / ((R["B8A"] + 0.1) + (R["B11"] + 0.02))
    assert np.allclose(gv, expected)


def test_compute_index_expression():
    R = _synth_bands()
    spec = {
        "name": "GP_test",
        "type": "expression",
        "bands": ["B6", "B12"],
        "python_expression": "pdiv((R['B6'] - R['B12']), (R['B6'] + R['B12']))",
    }
    out = mm.compute_index(R, spec)
    expected = (R["B6"] - R["B12"]) / (R["B6"] + R["B12"])
    assert np.allclose(out, expected)
