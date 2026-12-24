from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "proposal" / "identifiability" / "src"))
import identifiability as exp


def test_cwc_and_ccc_units_and_vectorization():
    assert exp.cwc_kg_m2(0.015, 3.0) == pytest.approx(0.45)
    np.testing.assert_allclose(exp.cwc_kg_m2(np.array([0.01, 0.02]), 2.0), [0.2, 0.4])
    assert exp.ccc_g_m2(40.0, 3.0) == pytest.approx(1.2)


def test_cwc_rejects_negative_inputs():
    with pytest.raises(ValueError):
        exp.cwc_kg_m2(-0.01, 2.0)


def test_sample_lhs_reproducible_bounded_and_stratified():
    bounds = {"Cw": (0.005, 0.030), "LAI": (0.2, 6.0), "psoil": (0.5, 0.5)}
    a = exp.sample_lhs(bounds, n=20, seed=42)
    b = exp.sample_lhs(bounds, n=20, seed=42)
    pd.testing.assert_frame_equal(a, b)
    assert np.all((a["Cw"] >= 0.005) & (a["Cw"] <= 0.030))
    assert np.all((a["LAI"] >= 0.2) & (a["LAI"] <= 6.0))
    assert np.all(a["psoil"] == 0.5)
    # Each of the 20 equal strata in Cw must contain exactly one draw
    bins = np.floor((a["Cw"].to_numpy() - 0.005) / (0.025 / 20)).astype(int)
    bins = np.clip(bins, 0, 19)
    assert len(set(bins)) == 20


def test_weed_target_values_crop_share_and_total_pixel():
    cane = {"Cw": 0.02, "LAI": 4.0, "Cab": 50.0, "Cm": 0.01}
    weed = {"Cw": 0.01, "LAI": 2.0, "Cab": 30.0, "Cm": 0.008}
    out = exp.weed_target_values(cane, weed, weed_fraction=0.25)
    assert out["crop_share"]["LAI"] == pytest.approx(3.0)
    assert out["crop_share"]["CWC_green"] == pytest.approx(0.6)
    assert out["crop_share"]["Cw"] == pytest.approx(0.02)
    assert out["total_pixel"]["LAI"] == pytest.approx(3.5)
    assert out["total_pixel"]["CWC_green"] == pytest.approx(0.75 * 0.8 + 0.25 * 0.2)
    expected_cw_tot = (0.75 * 4.0 * 0.02 + 0.25 * 2.0 * 0.01) / 3.5
    assert out["total_pixel"]["Cw"] == pytest.approx(expected_cw_tot)


def test_cwc_gradient_matches_weed_target_scale():
    base = {"Cw": 0.015, "LAI": 3.0}
    names = ["Cw", "LAI", "Cab", "psoil", "rsoil"]
    g_crop = exp.cwc_gradient_scaled(base, names, exp.RANGES, weed_fraction=0.25, weed_target="crop_share")
    g_clean = exp.cwc_gradient_scaled(base, names, exp.RANGES, weed_fraction=0.0, weed_target="crop_share")
    np.testing.assert_allclose(g_crop, 0.75 * g_clean, rtol=1e-12)
    names_wf = names + ["weed_fraction"]
    rmap = {**exp.RANGES, "weed_fraction": (0.0, 0.5)}
    g_wf = exp.cwc_gradient_scaled(base, names_wf, rmap, weed_fraction=0.25, weed_target="crop_share")
    assert g_wf[-1] == pytest.approx(-0.45 * 0.5)


def test_finite_difference_jacobian_recovers_linear_map():
    matrix = np.array([[2.0, -1.0], [0.5, 3.0]])
    forward = lambda x: matrix @ x
    jac = exp.finite_difference_jacobian(forward, np.array([1.0, 2.0]), np.array([1e-4, 1e-4]))
    np.testing.assert_allclose(jac, matrix, rtol=1e-8, atol=1e-8)


def test_jacobian_diagnostics_reports_rank_and_map_fim():
    jac = np.array([[1.0, 0.0], [0.0, 2.0], [1.0, 1.0]])
    result = exp.jacobian_diagnostics(
        jac, sigma_reflectance=0.01, cwc_gradient=np.array([1.0, 0.5]),
        prior_std_scaled=0.5, return_svd_vectors=True,
    )
    assert result["rank"] == 2
    assert result["full_column_rank"] is True
    assert result["condition_number"] >= 1.0
    assert result["local_delta_method_cwc_se_kg_m2"] >= 0.0
    assert result["prior_augmented_cwc_se_kg_m2"] <= result["local_delta_method_cwc_se_kg_m2"]
    assert len(result["right_singular_vectors"]) == 2


def test_rank_deficiency_is_visible_and_does_not_report_false_finite_se():
    jac = np.array([[1.0, 2.0], [2.0, 4.0], [3.0, 6.0]])
    result = exp.jacobian_diagnostics(jac, cwc_gradient=np.array([1.0, 0.5]), prior_std_scaled=0.5)
    assert result["rank"] == 1
    assert result["full_column_rank"] is False
    assert result["condition_number"] is None
    assert result["local_delta_method_cwc_se_kg_m2"] is None
    assert result["prior_augmented_cwc_se_kg_m2"] is not None


def test_srf_convolution_preserves_constant_spectrum():
    wavelengths = np.arange(400.0, 2501.0, 1.0)
    wave = np.arange(500.0, 601.0)
    response = np.exp(-0.5 * ((wave - 550.0) / 10.0) ** 2)
    srf = {"B3": (wave, response)}
    result = exp.convolve_spectra(wavelengths, np.full(wavelengths.size, 0.37), srf)
    assert result.shape == (1, 1)
    assert result[0, 0] == pytest.approx(0.37, abs=1e-10)


def test_benchmark_retrieval_returns_pooled_and_clean_to_stress():
    rng = np.random.default_rng(7)
    rows = []
    for sc in exp.SCENARIOS:
        for i in range(16):
            bands = rng.uniform(0.05, 0.45, size=len(exp.BANDS))
            rows.append({
                "scenario": sc,
                "CWC_kg_m2": float(bands[7] * 1.2 + 0.1 * (sc != "clean_reference")),
                **{f"R_{b}": float(v) for b, v in zip(exp.BANDS, bands)},
            })
    df = pd.DataFrame(rows)
    res, _ = exp.benchmark_retrieval(df, seed=42)
    assert set(res["in_distribution_pooled"]["by_scenario"]) == set(exp.SCENARIOS)
    assert set(res["clean_to_stress"]) == {
        "clean_reference_holdout", "soil_variation", "weed_mixture", "combined_stress"
    }


def test_non_overwrite_guard(tmp_path: Path):
    out = tmp_path / "occupied"
    out.mkdir()
    (out / "keep.txt").write_text("do not delete")
    args = exp.build_parser().parse_args([
        "run", "--srf", "dummy.csv", "--out", str(out),
    ])
    with pytest.raises(FileExistsError):
        exp.run(args)
