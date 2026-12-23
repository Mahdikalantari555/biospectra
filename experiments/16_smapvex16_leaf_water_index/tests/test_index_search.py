from __future__ import annotations
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
import index_search as ix  # noqa: E402
import run_experiment as exp  # noqa: E402


def synthetic_frame(n=30, seed=11):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({
        "sample_id": [f"s{i}" for i in range(n)],
        "SITE_ID": [f"field{i//3}" for i in range(n)],
        "CROP": np.asarray(["Soybean", "Canola", "Corn"])[np.arange(n) % 3],
        "ground_date": [f"2016-06-{13 + i % 6:02d}" for i in range(n)],
        "GROWTH_STAGE": 50,
        "PLANT_WATER_CONTENT_AREA": rng.uniform(0.02, 0.8, n),
        "SCL_CLASS": 4,
        "delta_days": 0,
    })
    for b in exp.BANDS:
        d[b] = rng.uniform(0.03, 0.6, n)
    return d


def test_grammar_counts_and_unique_names():
    cands = ix.build_candidates()
    names = [c["name"] for c in cands]
    assert len(names) == len(set(names)) == 136
    types = pd.Series([c["type"] for c in cands]).value_counts()
    assert types["normalized_difference"] == 45
    assert types["ratio"] == 90
    assert types["gvmi"] == 1
    assert all(c["requires_bands"] and all(b in exp.BANDS for b in c["requires_bands"]) for c in cands)


def test_compute_index_matches_formula_expression_roundtrip():
    df = synthetic_frame()
    cands = ix.build_candidates()
    for c in [cands[0], cands[45], cands[-1]]:
        R = {b: df[b].to_numpy(float) for b in exp.BANDS}
        expected = eval(c["python_expression"], {"np": np, "R": R})  # noqa: S307
        got = ix.compute_index(c, df)
        assert np.allclose(got, expected)
    nd = next(c for c in cands if c["name"] == "ND_B8A_B11")
    assert np.allclose(
        ix.compute_index(nd, df),
        (df.B8A - df.B11) / (df.B8A + df.B11),
    )


def test_oof_single_candidates_uses_train_only_calibration():
    df = synthetic_frame()
    y = df.PLANT_WATER_CONTENT_AREA.to_numpy(float)
    groups = df.SITE_ID.to_numpy()
    splits = exp.splits(groups, 5)
    cands = ix.build_candidates()[:5]
    X = np.column_stack([ix.compute_index(c, df) for c in cands])
    pred = ix.oof_single_candidates(X, y, splits)
    for tr, te in splits:
        for k in range(len(cands)):
            slope, intercept = np.polyfit(X[tr, k], y[tr], 1)
            assert np.allclose(pred[te, k], intercept + slope * X[te, k])
            # test targets do not enter the fold calibration
            y2 = y.copy()
            y2[te] = 0.0
            a, b = ix.ols_single_matrix(X[tr][:, [k]], y2[tr])
            assert b[0] == pytest.approx(slope)
            assert a[0] == pytest.approx(intercept)


def test_nested_two_feature_selection_ignores_heldout_targets():
    df = synthetic_frame(n=36, seed=3)
    y = df.PLANT_WATER_CONTENT_AREA.to_numpy(float)
    g = df.SITE_ID.to_numpy()
    splits = exp.splits(g, 5)
    cands = ix.build_candidates()[:12]
    names = [c["name"] for c in cands]
    X = np.column_stack([ix.compute_index(c, df) for c in cands])
    _, sel1 = ix.nested_two_feature_oof(X, y, g, splits, names)
    y_corrupt = y.copy()
    te0 = splits[0][1]
    y_corrupt[te0] = 999.0  # corrupt only fold-1 test targets
    pred2, sel2 = ix.nested_two_feature_oof(X, y_corrupt, g, splits, names)
    assert sel1[0]["selected_pair"] == sel2[0]["selected_pair"]
    # fold-1 predictions depend on train rows only, so they are unchanged too
    assert np.allclose(
        ix.nested_two_feature_oof(X, y, g, splits, names)[0][te0],
        pred2[te0],
    )


def test_cluster_bootstrap_is_paired_and_zero_for_identical_predictions():
    rng = np.random.default_rng(0)
    n = 40
    y = rng.uniform(0.05, 0.9, n)
    g = np.asarray([f"f{i//2}" for i in range(n)])
    pred = np.column_stack([y + rng.normal(0, 0.1, n), y + rng.normal(0, 0.1, n)])
    pred[:, 1] = pred[:, 0]  # identical candidate and baseline
    res = ix.cluster_bootstrap_matrix(y, pred, g, 0, {"b": 1}, n_boot=100, seed=1)
    c = res["comparisons"]["b"]
    assert c["delta_rmse_ci95"] == pytest.approx([0.0, 0.0], abs=1e-12)
    assert c["probability_candidate_better"] == 0.0
    assert res["n_fields"] == 20


def test_end_to_end_outputs_and_machine_applicable_spec(tmp_path):
    df = synthetic_frame(n=36, seed=5)
    src = tmp_path / "input.csv"
    df.to_csv(src, index=False)
    out = tmp_path / "out"
    summary = ix.run(src, out, seed=1, n_boot=30, n_perm=15, folds=4)
    for f in ("index_search_metrics.csv", "candidate_index.json", "bootstrap_vs_baselines.json",
              "holdouts.csv", "summary.json", "FINDING_INDEX.md"):
        assert (out / f).exists(), f
    metrics = pd.read_csv(out / "index_search_metrics.csv")
    assert len(metrics) == 137
    assert {"rmse", "mae", "bias", "r2", "spearman", "rank"}.issubset(metrics.columns)
    assert metrics.rmse.notna().all()
    spec = json.loads((out / "candidate_index.json").read_text())
    R = {b: df[b].to_numpy(float) for b in exp.BANDS}
    idx = eval(spec["python_expression"], {"np": np, "R": R})  # noqa: S307
    rebuilt = spec["calibration_intercept"] + spec["calibration_slope"] * idx
    fitted = (spec["calibration_intercept"] +
              spec["calibration_slope"] * ix.compute_index(spec, df))
    assert np.allclose(rebuilt, fitted)
    assert np.isfinite(rebuilt).all()
    boot = json.loads((out / "bootstrap_vs_baselines.json").read_text())
    for alias in ("GVMI_B8A_B11", "NDWI_B8A_B12", "NDMI_B8A_B11"):
        c = boot["comparisons"][alias]
        assert c["delta_rmse_ci95"][0] <= c["delta_rmse_ci95"][1]
        assert 0.0 <= c["probability_candidate_better"] <= 1.0
    assert summary["selection_exposed"] is True
    assert "Experiment 11" in spec["prior_exposure"]
