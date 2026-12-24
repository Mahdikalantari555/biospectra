from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

EXP_SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(EXP_SRC))

import common  # noqa: E402
import wp1_sensitivity as wp1  # noqa: E402
import wp2_identifiability as wp2  # noqa: E402
import wp3_baselines as wp3  # noqa: E402


def test_pb04_dn_to_reflectance_and_nodata_guard():
    dn = np.array([0, 1000, 2500, 4000], dtype=np.uint16)
    r_pb02 = common.apply_s2_dn_to_reflectance(dn, "02.12", nodata=0)
    assert np.isnan(r_pb02[0])
    np.testing.assert_allclose(r_pb02[1:], [0.10, 0.25, 0.40], rtol=1e-12)

    r_pb04 = common.apply_s2_dn_to_reflectance(dn, "04.00", nodata=0)
    assert np.isnan(r_pb04[0])
    np.testing.assert_allclose(r_pb04[1:], [0.00, 0.15, 0.30], rtol=1e-12)


def test_candidate_gradients_match_finite_differences_crop_and_total():
    base = dict(common.NOMINAL)
    wf = 0.25
    names = ("Cw", "LAI", "Cab", "Cm", "weed_fraction")
    rmap = common.STRESS_15_RANGES
    eps = 1e-6

    for target_mode in ("crop_share", "total_pixel"):
        for cand in common.CANDIDATES:
            ana = common.candidate_gradient_scaled(base, cand, names, rmap, wf, target_mode)
            fd = np.zeros(len(names))
            for i, p in enumerate(names):
                span = rmap[p][1] - rmap[p][0]
                d_plus = dict(base); d_minus = dict(base)
                wf_p, wf_m = wf, wf
                if p == "weed_fraction":
                    wf_p += eps; wf_m -= eps
                else:
                    d_plus[p] += eps; d_minus[p] -= eps
                d_plus["weed_fraction"] = wf_p; d_minus["weed_fraction"] = wf_m
                vp = common.candidate_matrix_from_df(pd.DataFrame([d_plus]), target_mode)[cand].iloc[0]
                vm = common.candidate_matrix_from_df(pd.DataFrame([d_minus]), target_mode)[cand].iloc[0]
                fd[i] = ((vp - vm) / (2 * eps)) * span
            np.testing.assert_allclose(ana, fd, rtol=1e-5, atol=1e-7)


def test_total_pixel_handles_zero_total_lai():
    df = pd.DataFrame([{"LAI": 0.0, "Cab": 40.0, "Cw": 0.015, "Cm": 0.008, "weed_fraction": 0.0}])
    out = common.candidate_matrix_from_df(df, weed_target="total_pixel")
    assert out["Cab"].iloc[0] == pytest.approx(40.0)
    assert out["Cw"].iloc[0] == pytest.approx(0.015)
    assert out["Cm"].iloc[0] == pytest.approx(0.008)


def test_sobol_estimator_recovers_additive_linear_variance_shares():
    # Y = 3*X1 + 1*X2 + 0*X3 on U(0,1): S1 = ST = [9/10, 1/10, 0]
    from scipy.stats import qmc

    n = 1024
    raw = qmc.Sobol(d=6, scramble=True, seed=123).random_base2(m=10)
    a, b = raw[:, :3], raw[:, 3:]
    f = lambda x: (3.0 * x[:, 0] + 1.0 * x[:, 1])[:, None]
    ya, yb = f(a), f(b)
    yab = np.empty((3, n, 1))
    for i in range(3):
        ab = a.copy(); ab[:, i] = b[:, i]
        yab[i] = f(ab)
    s1, _, _, st, _, _ = wp1.compute_sobol_indices(ya, yb, yab, n_boot=0)
    np.testing.assert_allclose(s1[:, 0], [0.9, 0.1, 0.0], atol=0.05)
    np.testing.assert_allclose(st[:, 0], [0.9, 0.1, 0.0], atol=0.05)


def test_vectorized_lut_matches_brute_force_top_k():
    rng = np.random.default_rng(7)
    x_tr = rng.normal(size=(80, 10))
    y_tr = x_tr[:, 0] * 2.0 + x_tr[:, 3]
    x_q = rng.normal(size=(15, 10))
    mu, sd, p05, p95, recon = wp3.vectorized_lut_predict(x_tr, y_tr, x_q, k=10, chunk_size=4)
    # Brute-force parity on query 0
    xm, xs = x_tr.mean(axis=0), x_tr.std(axis=0)
    xt_s = (x_tr - xm) / xs
    xq_s = (x_q[0] - xm) / xs
    d = np.linalg.norm(xt_s - xq_s[None, :], axis=1)
    idx = np.argsort(d)[:10]
    w = 1.0 / (d[idx] + 1e-6); w /= w.sum()
    assert mu[0] == pytest.approx(np.sum(w * y_tr[idx]), rel=1e-10)
    assert recon[0] == pytest.approx(d[idx[0]] / np.sqrt(10), rel=1e-10)
    assert np.all(p05 <= p95)
    assert np.all(sd >= 0.0)


def test_index_formulas_and_corr_shifted_design():
    r = np.full((3, 10), 0.2)
    r[:, 6] = 0.4  # B8
    r[:, 7] = 0.4  # B8A
    r[:, 2] = 0.1  # B4
    df = common.compute_indices_df(r)
    assert list(df.columns) == list(common.INDEX_NAMES)
    assert df["NDVI_B8_B4"].iloc[0] == pytest.approx((0.4 - 0.1) / (0.4 + 0.1))
    assert df["NDII_B8A_B11"].iloc[0] == pytest.approx((0.4 - 0.2) / (0.4 + 0.2))
    assert df["MSI_B11_B8A"].iloc[0] == pytest.approx(0.5)

    d_pos = wp3.sample_corr_shifted_design(common.BROAD_14_RANGES, 400, rho=0.7, seed=42)
    rho_obs = d_pos["Cw"].corr(d_pos["LAI"], method="spearman")
    assert 0.55 < rho_obs < 0.85


def test_ensure_fresh_output_dir_refuses_non_empty(tmp_path: Path):
    occupied = tmp_path / "run1"
    occupied.mkdir()
    (occupied / "existing.txt").write_text("hi")
    with pytest.raises(FileExistsError):
        common.ensure_fresh_output_dir(occupied, force=False)
    # force=True permits reuse
    assert common.ensure_fresh_output_dir(occupied, force=True) == occupied.resolve()


def test_equifinality_pair_finder_detects_identical_spectra():
    bands = np.array([[0.1] * 10, [0.1] * 10, [0.5] * 10])
    df = pd.DataFrame([
        {"LAI": 1.0, "Cab": 20.0, "Cw": 0.01, "Cm": 0.005},
        {"LAI": 4.0, "Cab": 60.0, "Cw": 0.02, "Cm": 0.015},
        {"LAI": 2.0, "Cab": 40.0, "Cw": 0.015, "Cm": 0.008},
    ])
    eq, meta = wp2.find_equifinality_pairs(bands, df, sigma=1e-6, seed=0)
    assert meta["n_pairs_found"] == 1
    assert not eq.empty
    assert eq[eq["candidate"] == "LAI"]["median_abs_delta"].iloc[0] == pytest.approx(3.0)
