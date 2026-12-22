"""Scenario-isolation, unit-contract, covariance, AR(1), Wilson CI, and instrumentation tests for Experiment 03 audit."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

EXP_SRC = Path(__file__).resolve().parents[1] / "src"
SHARED_DIR = Path(__file__).resolve().parents[2] / "shared"
for p in (EXP_SRC, SHARED_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import audit  # noqa: E402
import retrieval_core as rc  # noqa: E402


def _sample_truth(rsoil: float = 1.2, psoil: float = 0.7) -> dict[str, float]:
    return {
        "cw": 0.02,
        "cab": 45.0,
        "car": 10.0,
        "cm": 0.012,
        "n": 1.6,
        "lai": 3.5,
        "lidfa": 50.0,
        "hspot": 0.2,
        "rsoil": rsoil,
        "psoil": psoil,
    }


def test_scenario_isolation_contracts():
    truth = _sample_truth(rsoil=1.2, psoil=0.7)

    m_act, m_ver, m_geom = audit.build_scenario_config(truth, "matched")
    assert m_ver == "D"
    assert (m_act["tts"], m_act["tto"], m_act["psi"]) == (30.0, 0.0, 0.0)
    assert m_geom == {"tts": 30.0, "tto": 0.0, "psi": 0.0}
    assert m_act["rsoil"] == pytest.approx(1.2)
    assert m_act["psoil"] == pytest.approx(0.7)

    g_act, g_ver, g_geom = audit.build_scenario_config(truth, "geometry_mismatch")
    assert g_ver == "D"
    assert (g_act["tts"], g_act["tto"], g_act["psi"]) == (42.0, 8.0, 25.0)
    assert g_geom == {"tts": 30.0, "tto": 0.0, "psi": 0.0}
    assert g_act["rsoil"] == m_act["rsoil"] and g_act["psoil"] == m_act["psoil"]

    s_act, s_ver, s_geom = audit.build_scenario_config(truth, "soil_mismatch")
    assert s_ver == "D"
    assert (s_act["tts"], s_act["tto"], s_act["psi"]) == (30.0, 0.0, 0.0)
    assert s_geom == {"tts": 30.0, "tto": 0.0, "psi": 0.0}
    assert s_act["rsoil"] == pytest.approx(1.5)
    assert s_act["psoil"] == pytest.approx(0.85)

    # Clipping / capping contract
    edge_truth = _sample_truth(rsoil=1.8, psoil=0.92)
    se_act, _, _ = audit.build_scenario_config(edge_truth, "soil_mismatch")
    assert se_act["rsoil"] == pytest.approx(2.0)
    assert se_act["psoil"] == pytest.approx(1.0)

    x_act, x_ver, x_geom = audit.build_scenario_config(truth, "cross_model")
    assert x_ver == "5"
    assert (x_act["tts"], x_act["tto"], x_act["psi"]) == (30.0, 0.0, 0.0)
    assert x_act["rsoil"] == m_act["rsoil"] and x_act["psoil"] == m_act["psoil"]
    assert x_geom == {"tts": 30.0, "tto": 0.0, "psi": 0.0}

    c_act, c_ver, c_geom = audit.build_scenario_config(edge_truth, "combined_mismatch")
    assert c_ver == "5"
    assert (c_act["tts"], c_act["tto"], c_act["psi"]) == (42.0, 8.0, 25.0)
    assert c_act["rsoil"] == pytest.approx(2.0)
    assert c_act["psoil"] == pytest.approx(1.0)
    assert c_geom == {"tts": 30.0, "tto": 0.0, "psi": 0.0}

    with pytest.raises(ValueError):
        audit.build_scenario_config(truth, "unknown_arm")


def test_cw_and_cwc_dimensional_contract():
    # 1 cm of liquid water (rho=1 g cm^-3 = 1000 kg m^-3) is 0.01 m * 1000 kg m^-3 = 10 kg m^-2
    cw_cm = 0.025
    lai = 4.0
    assert rc.cwc_kg_m2(cw_cm, lai) == pytest.approx(cw_cm * 0.01 * 1000.0 * lai, rel=1e-12)
    assert rc.cwc_kg_m2(cw_cm, lai) == pytest.approx(1.0, rel=1e-12)
    # Linear in both leaf EWT (Cw) and one-sided LAI
    assert rc.cwc_kg_m2(2.0 * cw_cm, lai) == pytest.approx(2.0 * rc.cwc_kg_m2(cw_cm, lai), rel=1e-12)
    assert rc.cwc_kg_m2(cw_cm, 0.0) == pytest.approx(0.0, abs=1e-15)


def test_ar1_covariance_and_wilson_ci():
    cov = audit.ar1_covariance(10, sigma=0.002, rho=0.6)
    assert cov.shape == (10, 10)
    assert np.allclose(cov, cov.T)
    assert np.allclose(np.diag(cov), 0.002 ** 2)
    assert cov[0, 1] == pytest.approx((0.002 ** 2) * 0.6)
    assert cov[0, 3] == pytest.approx((0.002 ** 2) * (0.6 ** 3))
    assert np.all(np.linalg.eigvalsh(cov) > 0.0)

    draws = np.array([audit.sample_noise(np.random.default_rng(i), 10, 0.001, "ar1", 0.6) for i in range(4000)])
    emp_cov = np.cov(draws, rowvar=False)
    assert emp_cov[0, 1] / np.sqrt(emp_cov[0, 0] * emp_cov[1, 1]) == pytest.approx(0.6, abs=0.05)

    lo, hi = audit.wilson_ci(19, 24)
    assert lo == pytest.approx(0.595, abs=0.01)
    assert hi == pytest.approx(0.908, abs=0.01)
    assert audit.wilson_ci(0, 0) == (None, None)


def test_local_covariance_scaling_and_range_invariance():
    rng = np.random.default_rng(7)
    # Well-conditioned synthetic Jacobian with realistic parameter-scale spread (cw~1e-2, cab~100)
    ranges = np.array([rc.BOUNDS[k][1] - rc.BOUNDS[k][0] for k in audit.FREE_NAMES], float)
    jac_unit = rng.normal(0.0, 1.0, size=(19, 10))
    jac = jac_unit / ranges[None, :]
    cost = 4.5  # dof = 9 -> s^2 = 2 * 4.5 / 9 = 1.0
    cd = audit.compute_local_covariances(jac, cost)
    assert cd["dof"] == 9
    assert cd["s2_reduced_chi2_raw"] == pytest.approx(1.0)
    assert cd["se_cw_unscaled_pinv"] == pytest.approx(cd["se_cw_reduced_chi2_pinv"], rel=1e-12)
    assert cd["se_cw_range_scaled_unscaled"] == pytest.approx(cd["se_cw_range_scaled_reduced_chi2"], rel=1e-12)

    # When 2*cost/dof = 4.0, reduced-chi2 SE must be exactly 2x unscaled Laplace SE
    cd4 = audit.compute_local_covariances(jac, cost=18.0)
    assert cd4["s2_reduced_chi2_raw"] == pytest.approx(4.0)
    assert cd4["se_cw_range_scaled_reduced_chi2"] == pytest.approx(2.0 * cd4["se_cw_range_scaled_unscaled"], rel=1e-12)


def test_boundary_hits_detection():
    est = dict(rc.DEFAULTS)
    est["cw"] = rc.BOUNDS["cw"][0]
    est["psoil"] = rc.BOUNDS["psoil"][1]
    bi = audit.detect_boundary_hits(est)
    assert bi["cw_lower_bound_hit"] is True
    assert bi["cw_upper_bound_hit"] is False
    assert bi["cw_boundary_hit"] is True
    assert bi["n_any_param_boundary_hits"] == 2
    assert "cw:lower" in bi["boundary_params"] and "psoil:upper" in bi["boundary_params"]


def test_prosail_forward_unit_and_instrumented_parity():
    root = Path(__file__).resolve().parents[3]
    srf = rc.load_srf(root / "experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv")
    truth = _sample_truth(rsoil=1.0, psoil=0.5)

    # Physical unit direction check: higher Cw lowers SWIR (B11=idx 8, B12=idx 9) strongly while leaving red (B4=idx 2) nearly unchanged
    low_w = rc.forward({**truth, "cw": 0.002}, srf, "D")
    high_w = rc.forward({**truth, "cw": 0.040}, srf, "D")
    assert high_w[8] < low_w[8] - 0.05
    assert high_w[9] < low_w[9] - 0.05
    assert abs(high_w[2] - low_w[2]) < 0.01

    # PROSPECT-5 vs PROSPECT-D spectra differ strictly on the same parameters
    spec_d = rc.forward(truth, srf, "D")
    spec_5 = rc.forward(truth, srf, "5")
    assert not np.allclose(spec_d, spec_5)

    # Instrumented wrapper matches retrieval_core.invert_hierarchical numerically
    obs = spec_d + np.random.default_rng(123).normal(0.0, 0.001, 10)
    ref = rc.invert_hierarchical(obs, srf, geometry={"tts": 30, "tto": 0, "psi": 0}, noise_sigma=0.001, n_starts=1, seed=42, prior_scale=0.35, forward_version="D")
    inst = audit.run_instrumented_hierarchical(obs, srf, geometry={"tts": 30, "tto": 0, "psi": 0}, noise_sigma=0.001, n_starts=1, seed=42, prior_scale=0.35, forward_version="D")
    assert inst["success"] == ref["success"]
    assert inst["nfev"] == ref["nfev"]
    assert inst["spectral_rmse"] == pytest.approx(ref["spectral_rmse"], rel=1e-12, abs=1e-12)
    for k in audit.FREE_NAMES:
        assert inst["estimates"][k] == pytest.approx(ref["estimates"][k], rel=1e-12, abs=1e-12)
    assert inst["cov_diag"]["se_cw_reduced_chi2_pinv"] == pytest.approx(ref["uncertainty_local_se"]["cw"], rel=1e-12, abs=1e-12)
