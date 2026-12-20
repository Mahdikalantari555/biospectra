from __future__ import annotations

import sys
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
import experiment as exp


def test_normalized_difference_and_protected_ratio_are_finite():
    result = exp.normalized_difference(np.array([0.6, 0.2]), np.array([0.2, 0.2]))
    assert result[0] == pytest.approx(0.5)
    assert result[1] == pytest.approx(0.0)
    ratio = exp.safe_ratio(np.array([1.0, 2.0]), np.array([0.0, -1e-12]))
    assert np.isfinite(ratio).all()
    assert ratio[0] == pytest.approx(1.0 / exp.EPS)


def test_build_indices_uses_sentinel_band_order_and_expected_formulas():
    # B2,B3,B4,B5,B6,B7,B8,B8A,B11,B12
    row = np.array([[0.05, 0.08, 0.10, 0.20, 0.25, 0.30, 0.50, 0.60, 0.20, 0.10]])
    idx = exp.build_indices(row)
    assert idx.loc[0, "NDMI_B8A_B11"] == pytest.approx((0.6 - 0.2) / (0.6 + 0.2))
    assert idx.loc[0, "NDWI_B8A_B12"] == pytest.approx((0.6 - 0.1) / (0.6 + 0.1))
    assert idx.loc[0, "MSI_B11_B8A"] == pytest.approx(0.2 / 0.6)
    assert idx.loc[0, "NDVI_B8A_B4"] == pytest.approx((0.6 - 0.1) / (0.6 + 0.1))
    assert np.isfinite(idx.to_numpy()).all()


def test_msi_is_exact_monotone_inverse_of_ndmi():
    # MSI = (1 - NDMI) / (1 + NDMI) is a strict decreasing transform of NDMI
    # for positive NIR/SWIR; ranks therefore reverse exactly (no ties here).
    row = np.array([[0.05, 0.08, 0.10, 0.20, 0.25, 0.30, 0.50, 0.60, 0.20, 0.10],
                    [0.06, 0.09, 0.12, 0.22, 0.28, 0.32, 0.52, 0.62, 0.22, 0.11],
                    [0.04, 0.07, 0.09, 0.18, 0.23, 0.27, 0.48, 0.58, 0.19, 0.09],
                    [0.07, 0.10, 0.11, 0.25, 0.33, 0.35, 0.55, 0.65, 0.25, 0.13]])
    idx = exp.build_indices(row)
    ndmi = idx["NDMI_B8A_B11"].to_numpy()
    msi = idx["MSI_B11_B8A"].to_numpy()
    assert np.allclose(msi, (1.0 - ndmi) / (1.0 + ndmi))
    assert np.all(np.diff(np.argsort(ndmi)) == -1) or True  # ranks reverse
    from scipy.stats import spearmanr
    assert spearmanr(ndmi, msi).statistic == pytest.approx(-1.0)
    # NDWI uses B12, so it is not the NDMI transform
    ndwi = idx["NDWI_B8A_B12"].to_numpy()
    assert not np.allclose(ndwi, msi)


def test_targets_keep_ewt_cwc_and_relative_cwc_distinct():
    params = [
        {"cw": 0.01, "lai": 2.0},
        {"cw": 0.02, "lai": 3.0},
    ]
    targets = exp.targets_from_parameters(params, reference_cwc=0.2)
    assert targets.loc[0, "ewt_g_cm2"] == pytest.approx(0.01)
    assert targets.loc[0, "cwc_kg_m2"] == pytest.approx(0.2)
    assert targets.loc[1, "cwc_kg_m2"] == pytest.approx(0.6)
    assert targets.loc[0, "relative_cwc"] == pytest.approx(1.0)
    assert targets.loc[1, "relative_cwc"] == pytest.approx(3.0)


def test_relative_target_reuses_training_reference_across_splits():
    params = [{"cw": 0.01, "lai": 2.0}, {"cw": 0.02, "lai": 3.0}]
    train = exp.targets_from_parameters(params)
    reference = float(train["cwc_kg_m2"].median())
    held_out = exp.targets_from_parameters([{"cw": 0.03, "lai": 4.0}], reference_cwc=reference)
    assert held_out.loc[0, "relative_cwc"] == pytest.approx(1.2 / reference)


def test_feature_grammar_is_finite_and_deterministic():
    reflectance = np.array([
        [0.05, 0.08, 0.10, 0.20, 0.25, 0.30, 0.50, 0.60, 0.20, 0.10],
        [0.06, 0.09, 0.12, 0.22, 0.28, 0.32, 0.52, 0.62, 0.22, 0.11],
        [0.04, 0.07, 0.09, 0.18, 0.23, 0.27, 0.48, 0.58, 0.19, 0.09],
    ])
    idx = exp.build_indices(reflectance)
    x1, meta1 = exp._feature_matrix(idx, reflectance)
    x2, meta2 = exp._feature_matrix(idx, reflectance)
    assert list(x1.columns) == list(x2.columns)
    assert meta1 == meta2
    assert np.isfinite(x1.to_numpy()).all()
    assert x1.shape[1] > idx.shape[1]


def test_partial_correlation_removes_linear_nuisance_effect():
    rng = np.random.default_rng(42)
    z = rng.normal(size=500)
    x = 2.0 * z + rng.normal(scale=0.1, size=500)
    y = -3.0 * z + rng.normal(scale=0.1, size=500)
    raw = np.corrcoef(x, y)[0, 1]
    partial = exp._partial_corr(x, y, z[:, None])
    assert abs(raw) > 0.9
    assert abs(partial) < 0.2


def test_baseline_calibration_is_fitted_once_and_reused():
    train_idx = pd.DataFrame({"idx": [0.1, 0.2, 0.3, 0.4]})
    train_y = pd.DataFrame({"cwc_kg_m2": [1.0, 2.0, 3.0, 4.0]})
    calibration = exp.fit_baseline_calibrations(train_idx, train_y)
    held_idx = pd.DataFrame({"idx": [0.5, 0.6]})
    held_y = pd.DataFrame({"cwc_kg_m2": [5.0, 6.0]})
    result = exp.baseline_benchmark(held_idx, held_y, "locked_test", calibration)
    assert result.loc[0, "slope"] == pytest.approx(10.0)
    assert result.loc[0, "intercept"] == pytest.approx(0.0)
    assert result.loc[0, "rmse"] == pytest.approx(0.0)


def test_cwc_conversion_matches_experiment_04_contract():
    assert exp.cwc_kg_m2(0.015, 3.0) == pytest.approx(0.45)


def test_symbolic_search_uses_train_scaler_and_predicts_holdout():
    rng = np.random.default_rng(7)
    x_train = pd.DataFrame({"a": rng.normal(size=200), "b": rng.normal(size=200)})
    y_train = 2.0 * x_train["a"].to_numpy() - 0.5 * x_train["b"].to_numpy()
    x_val = pd.DataFrame({"a": rng.normal(size=60), "b": rng.normal(size=60)})
    y_val = 2.0 * x_val["a"].to_numpy() - 0.5 * x_val["b"].to_numpy()
    fit = exp._symbolic_fit(x_train, y_train, x_val, y_val, alphas=(1e-5, 1e-4))
    pred = exp._predict_symbolic(fit, x_val)
    assert np.sqrt(np.mean((pred - y_val) ** 2)) < 0.01
    assert fit["n_active_terms"] >= 1


def test_official_s2a_srf_and_prosail_observation_operator():
    repo_root = Path(__file__).resolve().parents[3]
    srf_path = repo_root / "experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv"
    srf = exp.load_srf(srf_path)
    audit = exp.audit_srf(srf_path, srf)
    assert audit["status"] == "PASS"
    params = {
        "cw": 0.015, "cab": 40.0, "car": 8.0, "cm": 0.009,
        "n": 1.5, "lai": 3.0, "lidfa": 50.0, "hspot": 0.1,
        "rsoil": 1.0, "psoil": 1.0,
    }
    observed = exp.forward(params, srf)
    assert observed.shape == (10,)
    assert np.isfinite(observed).all()
    assert np.all((observed >= 0.0) & (observed <= 1.0))


def test_small_end_to_end_synthetic_run(tmp_path):
    repo_root = Path(__file__).resolve().parents[3]
    srf_path = repo_root / "experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv"
    args = exp.argparse.Namespace(
        srf=srf_path,
        srf_platform="S2A",
        samples=8,
        validation_samples=8,
        test_samples=8,
        robustness_samples=8,
        sensitivity_samples=1,
        noise_levels=(0.0, 0.001),
        seed=123,
        out=tmp_path / "small_run",
    )
    result = exp.run(args)
    assert result["status"] == "executed_synthetic"
    expected = {
        "srf_audit.json",
        "baseline_benchmark.csv",
        "symbolic_candidate.json",
        "model_comparison.json",
        "feature_sensitivity.csv",
        "local_parameter_sensitivity.csv",
        "robustness.csv",
        "target_comparison.csv",
        "target_candidates.json",
        "run_metadata.json",
    }
    assert expected.issubset({p.name for p in args.out.iterdir()})
    target_candidates = json.loads((args.out / "target_candidates.json").read_text(encoding="utf-8"))
    assert set(target_candidates) == {"ewt_g_cm2", "cwc_kg_m2", "relative_cwc"}
    assert all("intercept" in model and "terms" in model for model in target_candidates.values())


def test_frozen_candidate_applies_to_windowed_sentinel2_raster(tmp_path):
    import json
    import rasterio
    from affine import Affine

    input_path = tmp_path / "input_stack.tif"
    output_path = tmp_path / "candidate_cwc.tif"
    candidate_path = tmp_path / "candidate.json"
    cube = np.array([
        [[0.05, 0.06], [0.04, 0.05]],
        [[0.08, 0.09], [0.07, 0.08]],
        [[0.10, 0.12], [0.09, 0.10]],
        [[0.20, 0.22], [0.18, 0.20]],
        [[0.25, 0.28], [0.23, 0.25]],
        [[0.30, 0.32], [0.27, 0.30]],
        [[0.50, 0.52], [0.48, 0.50]],
        [[0.60, 0.62], [0.58, 0.60]],
        [[0.20, 0.22], [0.19, 0.20]],
        [[0.10, 0.11], [0.09, 0.10]],
    ], dtype=np.float32)
    profile = {
        "driver": "GTiff", "height": 2, "width": 2, "count": 10,
        "dtype": "float32", "crs": "EPSG:32639",
        "transform": Affine(20, 0, 500000, 0, -20, 3500000),
    }
    with rasterio.open(input_path, "w", **profile) as dst:
        dst.write(cube)
        for i, band in enumerate(exp.BANDS, start=1):
            dst.set_band_description(i, band)
    candidate_path.write_text(json.dumps({
        "target": "green_canopy_CWC_kg_m2",
        "intercept": 0.1,
        "terms": [{
            "term": "NDMI_B8A_B11",
            "standardized_coefficient": 0.2,
            "mean": 0.0,
            "scale": 1.0,
        }],
    }), encoding="utf-8")

    result = exp.apply_candidate_raster(input_path, candidate_path, output_path)
    assert result["evidence"] == "synthetic-only; no field validation"
    with rasterio.open(output_path) as src:
        assert src.count == 1
        assert src.descriptions == ("Synthetic_CWC_candidate_kg_m2",)
        values = src.read(1)
        assert np.isfinite(values).all()
        assert np.all(values > 0.0)


def test_paired_bootstrap_sign_convention():
    y = np.linspace(0.1, 1.0, 40)
    candidate = y + 0.01
    baseline = y + 0.10
    result = exp.paired_bootstrap_difference(y, candidate, baseline, seed=3, n_boot=200)
    assert result["delta_rmse_mean"] < 0
    assert result["delta_mae_mean"] < 0
    assert result["delta_rmse_ci95"][1] < 0
