"""Focused tests for Exp43 construction invariants (no network, no training)."""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "exp43", REPO / "experiments/43_brazil_sugarcane_transfer/src/exp43.py")
exp43 = importlib.util.module_from_spec(spec)
sys.modules["exp43"] = exp43
spec.loader.exec_module(exp43)


def test_metrics_perfect_prediction():
    m = exp43.metrics([0.2, 0.5, 0.9], [0.2, 0.5, 0.9], [0.1, 0.1, 0.1])
    assert m["n"] == 3 and m["rmse"] == 0.0 and m["bias"] == 0.0
    assert m["spearman"] == 1.0 and m["coverage90"] == 1.0


def test_metrics_bias_sign_and_coverage():
    # pred below obs -> negative bias; interval 1.645*0.05 too narrow
    m = exp43.metrics([1.0, 1.0, 1.0], [0.5, 0.5, 0.5], [0.05, 0.05, 0.05])
    assert m["bias"] == pytest.approx(-0.5)
    assert m["coverage90"] == 0.0


def test_ground_construction_if_data_present():
    data = Path.home() / "workspace/RS/Thesis/data/brazil-sugarcane-4tu/extracted"
    if not data.exists():
        pytest.skip("Brazil raw data not on this machine")
    g = exp43.parse_ground()
    assert len(g) == 10
    # 2015-01-29 leaf mass NA -> exactly one non-constructible leaf CWC
    assert g.cwc_leaf_kg_m2.notna().sum() == 9
    # whole-plant water (with stalk) dwarfs leaf CWC; the one violation is
    # the documented 7.21 outlier (leaf water > whole-plant water = error)
    both = g.dropna(subset=["cwc_leaf_kg_m2", "cwc_plant_kg_m2"])
    assert both.cwc_plant_kg_m2.median() > 5 * both.cwc_leaf_kg_m2.median()
    assert (both.cwc_leaf_kg_m2 > both.cwc_plant_kg_m2).sum() == 1
    # documented outlier retained, not silently dropped
    assert g.cwc_leaf_kg_m2.max() > 7.0
    # EWT unit: kg/m2 / LAI * 0.1 = g/cm2
    row = g.dropna(subset=["ewt_g_cm2"]).iloc[0]
    assert row.ewt_g_cm2 == pytest.approx(0.1 * row.cwc_leaf_kg_m2 / row.lai)
