from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest
from scipy.optimize import least_squares

MODULE = Path(__file__).resolve().parents[1] / "src" / "experiment.py"
SPEC = importlib.util.spec_from_file_location("experiment02", MODULE)
MOD = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MOD)


# ---------------------------------------------------------------------------
# origin/main design tests
# ---------------------------------------------------------------------------

def test_lhs_design_is_reproducible_and_within_bounds():
    a = MOD.sample_design(16, 123)
    b = MOD.sample_design(16, 123)
    assert a.equals(b)
    assert list(a.columns) == MOD.PARAMS
    assert np.all(a.to_numpy() >= MOD.LOW)
    assert np.all(a.to_numpy() <= MOD.HIGH)


def test_metrics_are_correct_for_exact_recovery():
    y = np.array([0.1, 0.2, 0.3])
    result = MOD.metrics(y, y.copy())
    assert result["MAE"] == 0.0
    assert result["RMSE"] == 0.0
    assert result["bias"] == 0.0
    assert result["R2"] == 1.0


def test_jacobian_diagnostics_report_parameter_dimension():
    jac = np.array([[1.0, 0.0], [0.0, 2.0], [1.0, 1.0]])
    result = MOD.jacobian_diagnostics(jac, noise_std=0.01)
    assert result["n_parameters"] == 2
    assert result["scaled_jacobian_rank"] == 2
    assert result["condition_number"] is not None
    assert len(result["fisher_eigenvalues"]) == 2


def test_prior_fractions_cover_all_nuisance_parameters():
    assert set(MOD.DEFAULT_PRIOR_FRACTIONS) == set(MOD.NUISANCE)
    assert all(0 < value < 1 for value in MOD.DEFAULT_PRIOR_FRACTIONS.values())


# ---------------------------------------------------------------------------
# Local design tests (import via sys.path entry added by conftest.py)
# ---------------------------------------------------------------------------

from experiment import (  # noqa: E402  (conftest.py puts src/ on sys.path)
    DEFAULT_FIXED,
    PARAMETER_RANGES,
    build_residual,
    forward_bands,
    gaussian_demo_srf,
    invert_case,
    metrics_for_case,
    multi_start_consistency,
    prior_strength_sweep,
    profile_likelihood_cw,
    run_single_date_case,
    simulate_observations,
    simulate_sample_frame,
    temporal_case,
)

NOMINAL = DEFAULT_FIXED.copy()
NOISE_STD = 1.0  # large observation noise keeps residuals numerically tame in mocks


def truth_record(cw=0.020, cab=30.0, lai=3.0):
    rec = dict(NOMINAL)
    rec["Cw"] = cw
    rec["Cab"] = cab
    rec["LAI"] = lai
    return rec


def mock_forward_linear(params, srf):
    """Linear 3-band forward model.

    Band responses scale a common k_b, so 0.4*Cw + 0.03*LAI is only
    identifiable up to the k_b-weighted sum: Cw and LAI are perfectly
    confounded without a LAI prior. Cab has different per-band coefficients
    and is separately identifiable.
    """
    cw = float(params["Cw"])
    cab = float(params["Cab"])
    lai = float(params["LAI"])
    k = np.array([1.0, 1.2, 0.9])
    cab_coef = np.array([0.02, 0.01, 0.03])
    return 0.1 + k * (0.4 * cw + 0.03 * lai) + cab_coef * cab


def test_clean_converts_numpy_and_inf():
    from experiment import _clean
    assert _clean(np.float64(1.5)) == 1.5
    assert _clean(np.int32(7)) == 7
    assert _clean(np.array([np.float64(1.0), np.inf, np.nan])) == [1.0, None, None]
    assert _clean({"a": np.float64(2.0), "b": [np.int32(3)]}) == {"a": 2.0, "b": [3]}


def test_build_residual_includes_prior_rows(monkeypatch):
    monkeypatch.setattr("experiment.forward_bands", mock_forward_linear)
    observed = np.array([0.5, 0.5, 0.5])
    residual = build_residual(
        observed, {}, ["Cw", "Cab"], {"LAI": 3.0},
        {"Cw": (0.015, 0.001)}, NOISE_STD,
    )
    out = residual(np.array([0.016, 41.0]))
    assert out.shape == (4,)
    # prior term: (0.016 - 0.015) / 0.001 = 1.0
    assert np.isclose(out[-1], 1.0)
    expected = mock_forward_linear({"Cw": 0.016, "Cab": 41.0, "LAI": 3.0}, None) - observed
    assert np.allclose(out[:3], expected / NOISE_STD)


def test_invert_case_recovers_known_parameters(monkeypatch):
    monkeypatch.setattr("experiment.forward_bands", mock_forward_linear)
    truth = truth_record()
    observed = mock_forward_linear(truth, None)
    result = invert_case(observed, {}, truth, "A", noise_std=NOISE_STD)
    assert result["success"]
    assert abs(result["estimates"]["Cw"] - truth["Cw"]) < 1e-4
    assert abs(result["estimates"]["Cab"] - truth["Cab"]) < 1e-3
    assert result["covered"]["Cw"] is True
    assert result["covered"]["Cab"] is True


def test_case_e_unconstrained_is_poor_when_confounded(monkeypatch):
    monkeypatch.setattr("experiment.forward_bands", mock_forward_linear)
    truth = truth_record()  # LAI == nominal, so the LAI prior is centered at truth
    observed = mock_forward_linear(truth, None)
    res_e = invert_case(observed, {}, truth, "E", noise_std=NOISE_STD)
    res_c = invert_case(observed, {}, truth, "C", noise_std=NOISE_STD,
                        prior_strength=0.05)
    # Case C pins LAI via its prior (mean == truth), so Cw is recovered;
    # case E leaves Cw/LAI confounding unresolved -> much larger Cw error.
    assert abs(res_c["errors"]["Cw"]) < 1e-4
    assert abs(res_e["errors"]["Cw"]) > abs(res_c["errors"]["Cw"]) + 1e-3


def test_fisher_coverage_near_nominal(monkeypatch):
    monkeypatch.setattr("experiment.forward_bands", mock_forward_linear)
    rng = np.random.default_rng(7)
    covered = 0
    n = 120
    for _ in range(n):
        truth = truth_record(
            cw=float(rng.uniform(0.008, 0.025)),
            cab=float(rng.uniform(20.0, 60.0)),
        )
        noise = rng.normal(0.0, NOISE_STD, size=3)
        observed = mock_forward_linear(truth, None) + noise
        result = invert_case(observed, {}, truth, "A", noise_std=NOISE_STD)
        covered += result["covered"]["Cw"] and result["covered"]["Cab"]
    cov = covered / n
    assert 0.88 < cov < 1.0, f"coverage {cov:.3f} not near nominal 0.95"


def test_profile_likelihood_flat_when_lai_free(monkeypatch):
    """With LAI free and perfectly confounded with Cw, the profile is flat.

    The machinery must still run and the 95% interval must cover the truth
    (a flat profile covers everything). This is the machinery smoke test,
    not an identifiability claim.
    """
    monkeypatch.setattr("experiment.forward_bands", mock_forward_linear)
    truth = truth_record()
    observed = mock_forward_linear(truth, None)
    prof = profile_likelihood_cw(observed, {}, truth, noise_std=NOISE_STD,
                                 prior_strength=0.05)
    assert prof["truth_covered"] is True
    assert prof["ci95_width"] is not None and prof["ci95_width"] > 0
    assert PARAMETER_RANGES["Cw"][0] <= prof["best_cw"] <= PARAMETER_RANGES["Cw"][1]


def test_profile_likelihood_curved_when_lai_pinned(monkeypatch):
    """Pinning LAI (case A configuration) makes the Cw profile identifiable."""
    monkeypatch.setattr("experiment.forward_bands", mock_forward_linear)
    truth = truth_record()
    observed = mock_forward_linear(truth, None)

    nominal = DEFAULT_FIXED.copy()
    cw_grid = np.linspace(0.005, 0.030, 15)
    from experiment import DELTA_CHI2_95
    ssr = []
    for cw in cw_grid:
        fixed = dict(nominal)
        fixed["Cw"] = float(cw)
        fixed["LAI"] = float(truth["LAI"])  # oracle LAI
        residual = build_residual(observed, {}, ["Cab"], fixed, {}, NOISE_STD)
        x0 = np.array([nominal["Cab"]], dtype=float)
        lower = np.array([PARAMETER_RANGES["Cab"][0]])
        upper = np.array([PARAMETER_RANGES["Cab"][1]])
        fit = least_squares(residual, x0=x0, bounds=(lower, upper))
        ssr.append(2.0 * float(fit.cost))
    ssr = np.asarray(ssr)
    dchi2 = ssr - ssr.min()
    inside = dchi2 <= DELTA_CHI2_95
    assert truth["Cw"] >= cw_grid[inside].min() and truth["Cw"] <= cw_grid[inside].max()


def test_multi_start_agrees_on_confounded_case(monkeypatch):
    monkeypatch.setattr("experiment.forward_bands", mock_forward_linear)
    truth = truth_record()
    observed = mock_forward_linear(truth, None)
    ms = multi_start_consistency(observed, {}, truth, n_starts=4, seed=11,
                                 noise_std=NOISE_STD, prior_strength=0.05)
    assert ms["n_converged"] == ms["n_starts"]
    assert ms["fraction_within_tolerance"] >= 0.75
    assert ms["cw_std"] < 0.005


def test_prior_strength_sweep_runs(monkeypatch):
    monkeypatch.setattr("experiment.forward_bands", mock_forward_linear)
    samples = 25
    frame = simulate_sample_frame(samples, 3, scenario="A")
    observations, _ = simulate_observations(frame, {}, NOISE_STD, 4)
    sweep = prior_strength_sweep(frame, observations, {}, seed=5,
                                 noise_std=NOISE_STD, max_samples=samples)
    assert [s["prior_strength"] for s in sweep] == [0.05, 0.20, 0.50, 1.00]
    assert all(s["n_converged"] == s["n"] for s in sweep)


def test_temporal_case_recovers_trajectory(monkeypatch):
    monkeypatch.setattr("experiment.forward_bands", mock_forward_linear)
    truths = [
        {"Cw": 0.012, "Cab": 40.0, "LAI": 2.0},
        {"Cw": 0.018, "Cab": 40.0, "LAI": 3.0},
        {"Cw": 0.014, "Cab": 40.0, "LAI": 4.0},
    ]
    result = temporal_case(truths, {}, 0.001, lam=0.3, seed=9)
    assert result["success"] is True
    assert result["rmse_temporal"] < 0.005
    assert result["rmse_independent"] < 0.005
    assert 0.6 < result["amplitude_ratio_temporal"] < 1.6


def test_temporal_smoke_uses_simulate_temporal_field():
    from experiment import simulate_temporal_field
    truths = simulate_temporal_field(6, 42)
    assert len(truths) == 6
    assert all(PARAMETER_RANGES["Cw"][0] <= t["Cw"] <= PARAMETER_RANGES["Cw"][1]
               for t in truths)


@pytest.mark.prosail
def test_prosail_forward_shape():
    spec = forward_bands(dict(NOMINAL), gaussian_demo_srf())
    assert len(spec) == 10
    assert np.isfinite(spec).all()
    assert (spec > 0).all()


def test_run_single_date_case_end_to_end(monkeypatch):
    monkeypatch.setattr("experiment.forward_bands", mock_forward_linear)
    frame = simulate_sample_frame(10, 1, scenario="A")
    observations, noise = simulate_observations(frame, {}, NOISE_STD, 2)
    assert observations.shape == (10, 3)
    assert noise.shape == (10, 3)
    results = run_single_date_case(frame, observations, {}, "C", 1, NOISE_STD,
                                   prior_strength=0.2)
    assert len(results) == 10
    assert all(r["case"] == "C" for r in results)
    m = metrics_for_case(results)
    assert m["Cw"]["n"] == 10


@pytest.mark.prosail
def test_full_inversion_with_prosail():
    truth = truth_record()
    observed = forward_bands(truth, gaussian_demo_srf()) + 1e-4
    result = invert_case(observed, gaussian_demo_srf(), truth, "A", noise_std=0.001)
    assert result["success"]
    assert abs(result["estimates"]["Cw"] - truth["Cw"]) < 0.002
