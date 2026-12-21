import numpy as np
import pytest
from biospectra.temporal import (
    CanopyWaterProcess, ProcessParameters, apply_abstention, calibrate_abstention,
    cwc_green_kg_m2, coverage_risk_curve, ekf_rts_smoother,
    finite_difference_jacobian, identifiability_report, observe_canopy_state, simulate_irrigation_pulse,
)

def test_cwc_conversion_and_validation():
    assert cwc_green_kg_m2(.015, 3.0) == pytest.approx(.45)
    np.testing.assert_allclose(cwc_green_kg_m2([.01, .02], [2, 3]), [.2, .6])
    with pytest.raises(ValueError): cwc_green_kg_m2(-.01, 2)

def test_process_bounds_and_input_contract():
    model = CanopyWaterProcess()
    states = model.simulate([.8, .018, .7], np.tile([12., 1., 4.], (100, 1)))
    assert states.shape == (101, 3)
    assert np.all(states[:, 0] >= 0) and np.all(states[:, 1] >= 0)
    assert np.all((states[:, 2] >= 0) & (states[:, 2] <= 1))
    np.testing.assert_allclose(observe_canopy_state(states[5]), states[5, :2])
    with pytest.raises(ValueError): model.step([1, .02, .5], [1, -1, 3])
    with pytest.raises(ValueError): ProcessParameters(soil_capacity_mm=0)
    with pytest.raises(ValueError): ProcessParameters(lai_senescence_per_day=float("nan"))

def test_irrigation_pulse_forcing_is_backward_compatible():
    model = CanopyWaterProcess()
    forcing = np.column_stack((np.full(5, 10.), np.zeros(5), np.full(5, 4.)))
    initial = [1., .018, .2]
    base = model.simulate(initial, forcing)
    pulse = simulate_irrigation_pulse(model, initial, forcing, 80., 2.25)
    zero_pulse = simulate_irrigation_pulse(model, initial, forcing, 0., 2.25)
    np.testing.assert_allclose(zero_pulse, base)
    assert pulse[3, 2] > base[3, 2]
    assert pulse[4, 2] > base[4, 2]
    with pytest.raises(ValueError):
        simulate_irrigation_pulse(model, initial, forcing, -1., 2.)
    with pytest.raises(ValueError):
        simulate_irrigation_pulse(model, initial, forcing, 10., 4.5)

def test_finite_difference_jacobian():
    jac = finite_difference_jacobian(lambda x: np.array([2*x[0] + 3*x[1], x[0] - x[1]]), [2, 4])
    np.testing.assert_allclose(jac, [[2, 3], [1, -1]], atol=1e-8)

def test_identifiability_rank_and_negative_control():
    report = identifiability_report([[1, 2], [2, 4], [3, 6]])
    assert report["rank"] == 1 and not report["full_column_rank"]
    assert report["condition_number"] is None
    model = CanopyWaterProcess()
    def lai_only(initial): return model.simulate(initial, np.zeros((8, 3)))[1:, 0]
    assert identifiability_report(finite_difference_jacobian(lai_only, [1.2, .02, .8]))["rank"] < 3
    assert identifiability_report([[1, 0], [0, 1]])["full_column_rank"]

def test_ekf_rts_reconstructs_gapped_linear_twin():
    rng = np.random.default_rng(42); n = 40
    forcing = np.zeros((n, 1)); truth = np.arange(n + 1, dtype=float)[:, None] * .1
    obs = truth[1:] + rng.normal(0, .03, (n, 1)); obs[8:13] = np.nan
    result = ekf_rts_smoother(obs, forcing, [0.], [[.02]], [[1e-4]], [[.03**2]],
        lambda x, u: x + .1, lambda x: x.copy())
    assert np.sqrt(np.mean((result.smoothed_state[:, 0] - truth[:, 0])**2)) < .04
    assert not result.observed[8:13].any()
    assert np.all(np.linalg.eigvalsh(result.smoothed_covariance) >= -1e-10)

def test_ekf_rts_handles_partial_channels_and_canopy_model():
    obs = np.array([[1., np.nan], [1.1, .2], [np.nan, .3]])
    result = ekf_rts_smoother(obs, np.zeros((3, 1)), [.8, .1], np.eye(2)*.1,
        np.eye(2)*.001, np.eye(2)*.01, lambda x, u: x + np.array([.1, .05]), lambda x: x)
    assert result.observed.tolist() == [[True, False], [True, True], [False, True]]
    model = CanopyWaterProcess(); forcing = np.tile([8., 1.5, 3.], (12, 1))
    truth = model.simulate([1., .02, .8], forcing); observations = truth[1:, :2].copy()
    observations[3:7] = np.nan
    smooth = ekf_rts_smoother(observations, forcing, [.95, .019, .78],
        np.diag([.1, 1e-4, .1]), np.diag([.002, 1e-6, .002]),
        np.diag([.02**2, .002**2]), lambda x, u: model.step(x, u), observe_canopy_state)
    assert smooth.smoothed_state.shape == (13, 3)
    assert np.all(np.isfinite(smooth.smoothed_covariance))

def test_ekf_handles_singular_psd_covariance_and_rejects_infinite_observations():
    result = ekf_rts_smoother([[0.]], [[0.]], [0.], [[0.]], [[0.]], [[0.]],
        lambda x, u: x, lambda x: x)
    np.testing.assert_allclose(result.smoothed_state, [[0.], [0.]])
    with pytest.raises(ValueError, match="infinity"):
        ekf_rts_smoother([[np.inf]], [[0.]], [0.], [[1.]], [[0.]], [[1.]],
            lambda x, u: x, lambda x: x)

def test_ekf_rejects_non_psd_covariance():
    with pytest.raises(ValueError, match="positive semidefinite"):
        ekf_rts_smoother([[1.]], [[0.]], [0.], [[1.]], [[-1.]], [[1.]],
            lambda x, u: x, lambda x: x)

def test_coverage_risk_and_validation_only_threshold():
    curve = coverage_risk_curve([.1, .3, .2], [.01, .5, .1])
    assert curve["coverage"] == pytest.approx([1/3, 2/3, 1])
    scores = np.linspace(0, 1, 100); errors = np.where(scores < .5, .02, .5)
    calibrated = calibrate_abstention(scores, errors, maximum_empirical_risk=.05, minimum_accepted=10)
    accepted = apply_abstention(scores, calibrated["threshold"])
    assert calibrated["status"] == "calibrated_on_validation_only"
    assert accepted.sum() == calibrated["accepted_count"]
    assert errors[accepted].mean() <= .05 and accepted.sum() < len(scores)
    impossible = calibrate_abstention([.1, .2], [1., 1.], maximum_empirical_risk=.1, minimum_accepted=1)
    assert impossible["status"] == "no_threshold_meets_empirical_risk"
    assert impossible["threshold"] is None
    assert not apply_abstention([.1, .2], impossible["threshold"]).any()

def test_duplicate_scores_are_accepted_as_a_group():
    scores = [.1, .1, .2]; errors = [0., 0., 1.]
    curve = coverage_risk_curve(scores, errors)
    assert curve["threshold"] == pytest.approx([.1, .2])
    assert curve["accepted_count"] == [2, 3]
    calibrated = calibrate_abstention(scores, errors, maximum_empirical_risk=.1, minimum_accepted=1)
    accepted = apply_abstention(scores, calibrated["threshold"])
    assert accepted.sum() == calibrated["accepted_count"] == 2
    assert np.mean(np.asarray(errors)[accepted]) <= .1
