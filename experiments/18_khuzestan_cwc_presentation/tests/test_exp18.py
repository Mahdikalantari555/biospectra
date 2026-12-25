"""Focused unit & exact-reproduction tests for Experiment 18."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

EXP18_SRC = Path(__file__).resolve().parents[1] / "src"
if str(EXP18_SRC) not in sys.path:
    sys.path.insert(0, str(EXP18_SRC))

from frozen_lut import (  # noqa: E402
    DEFAULT_SRF_DIR,
    EXP17_PREDS_CSV,
    build_frozen_lut,
    derive_and_verify_thresholds,
    load_all_s2_srfs,
    predict_lut_exact,
)
from run_experiment import aggregate_per_farm  # noqa: E402
from verify_data import (  # noqa: E402
    dn20m_to_reflectance,
    downsample_10m_to_20m_block_mean,
    verify_s2_and_farms,
)
from wp3_baselines import vectorized_lut_predict  # noqa: E402


def test_frozen_lut_reproduces_exp17_exact():
    srfs = load_all_s2_srfs(DEFAULT_SRF_DIR)
    lut = build_frozen_lut(srfs, seed=42, n_train=4000, k=40, noise_sigma=0.003)
    assert EXP17_PREDS_CSV.exists(), "Exp 17 main_20261224 predictions missing"
    thr = derive_and_verify_thresholds(lut)
    assert thr["anchor_unit"] == "kg m-2"
    assert thr["exact_repro_max_abs_diff"]["CWC_green_pred_lut"] < 1e-12
    assert thr["exact_repro_max_abs_diff"]["CWC_green_sd_lut"] < 1e-12
    assert thr["exact_repro_max_abs_diff"]["CCC_pred_lut"] < 1e-12
    assert thr["exact_repro_max_abs_diff"]["CCC_sd_lut"] < 1e-12
    assert thr["tau_sd_cwc_q90"] == pytest.approx(0.2888281479, abs=1e-6)
    assert thr["tau_sd_ccc_q90"] == pytest.approx(0.7788148760, abs=1e-6)

    # Cross-check cKDTree against brute-force vectorized_lut_predict on first 50 draws
    q50 = lut["b_te_exp17"][:50]
    fast = predict_lut_exact(lut, q50, workers=1)
    ref_mu, ref_sd, ref_p05, ref_p95, ref_recon = vectorized_lut_predict(lut["b_tr"], lut["y_cwc"], q50, k=40)
    np.testing.assert_allclose(fast["cwc_mu"], ref_mu, atol=1e-12)
    np.testing.assert_allclose(fast["cwc_sd"], ref_sd, atol=1e-12)
    np.testing.assert_allclose(fast["cwc_p05"], ref_p05, atol=1e-12)
    np.testing.assert_allclose(fast["cwc_p95"], ref_p95, atol=1e-12)
    np.testing.assert_allclose(fast["recon_rmse_std"], ref_recon, atol=1e-12)


def test_dn_offset_and_10m_block_mean_mask_nodata_first():
    arr10 = np.array([
        [0, 3000, 2000, 2000],
        [3000, 3000, 2000, 2000],
        [9999, 9999, 9999, 9999],  # odd extra row dropped
    ], dtype=np.uint16)
    out_pb04, n0 = downsample_10m_to_20m_block_mean(arr10, processing_baseline=4.0)
    assert out_pb04.shape == (1, 2)
    assert n0 == 1
    np.testing.assert_allclose(out_pb04, [[0.2, 0.1]], atol=1e-12)

    all_zero = np.zeros((2, 2), dtype=np.uint16)
    oz, n0z = downsample_10m_to_20m_block_mean(all_zero, processing_baseline=4.0)
    assert n0z == 4 and np.isnan(oz[0, 0])

    arr20 = np.array([[0, 2500]], dtype=np.uint16)
    r3, _ = dn20m_to_reflectance(arr20, processing_baseline=3.0)
    r4, _ = dn20m_to_reflectance(arr20, processing_baseline=4.0)
    assert np.isnan(r3[0, 0]) and np.isnan(r4[0, 0])
    assert r3[0, 1] == pytest.approx(0.25)
    assert r4[0, 1] == pytest.approx(0.15)


def test_aggregate_per_farm_matches_groupby_and_distinguishes_pooled():
    farm_ids = np.array([1, 1, 1, 2], dtype=np.int32)
    tot_px = np.array([4, 2, 3], dtype=np.int64)  # farm 3 has 0 valid pixels
    preds = {
        "cwc_mu": np.array([0.2, 0.2, 0.2, 1.0]),
        "cwc_sd": np.array([0.1, 0.1, 0.4, 0.1]),
        "ccc_mu": np.array([1.0, 1.0, 1.0, 3.0]),
        "ccc_sd": np.array([0.5, 0.5, 0.9, 0.2]),
        "recon_rmse_std": np.array([0.1, 0.1, 0.5, 0.1]),
    }
    agg = aggregate_per_farm(farm_ids, tot_px, preds, 0.2888, 0.2510, 0.7788, 0.3277)
    assert agg["n_valid_pixels"].tolist() == [3, 1, 0]
    assert agg["date_covered"].tolist() == [True, True, False]
    assert agg["mean_cwc_green"][0] == pytest.approx(0.2)
    assert agg["mean_cwc_green"][1] == pytest.approx(1.0)
    assert np.isnan(agg["mean_cwc_green"][2])
    assert agg["abstained_frac_cwc_q90"][0] == pytest.approx(1.0 / 3.0)
    assert agg["abstained_frac_cwc_q90"][1] == pytest.approx(0.0)
    # Farm-mean (0.6) differs from pooled-pixel mean (0.4)
    assert np.nanmean(agg["mean_cwc_green"]) == pytest.approx(0.6)
    assert np.mean(preds["cwc_mu"]) == pytest.approx(0.4)


def test_verify_data_ignores_status_and_flags_anomalies():
    ver = verify_s2_and_farms()
    assert "status" not in ver["farm_meta_df"].columns
    assert ver["summary"]["n_farms"] == 490
    assert ver["summary"]["n_downloaded_dirs"] == 97
    assert ver["summary"]["n_unique_dates"] == 96
    assert ver["summary"]["n_cloud_gt_0_05"] == 1
    assert ver["summary"]["farms_invalid_geometries"] == 0
    assert ver["summary"]["farms_overlapping_20m_pixels"] == 0
    assert ver["summary"]["farms_zero_pixel_count"] == 0
    assert len(ver["duplicate_comparison"]) == 10
