from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "studio-app/backend/src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from biospectra.temporal import (
    CanopyWaterProcess,
    ProcessParameters,
    ekf_rts_smoother,
    finite_difference_jacobian,
    observe_canopy_state,
)
from pipeline import (
    HarvestResetRule,
    assimilate_batch,
    benchmark_chunk_sizes,
    fit_process_parameters,
    _batched_transition_jacobian,
    _innovation_nll,
)


def _case():
    model = CanopyWaterProcess()
    forcings = np.array([[9.0, 0.5, 3.5], [8.0, 1.0, 3.0], [7.0, 0.2, 3.2]])
    truth = model.simulate([0.6, 0.018, 0.82], forcings)
    observations = truth[1:, :2][None, :, :].copy()
    observations[0, 1, 1] = np.nan  # exercise partial-channel update
    return model, forcings, truth, observations


def _run(*, reset_rule=None):
    _, forcings, truth, observations = _case()
    result = assimilate_batch(
        observations,
        forcings,
        truth[0],
        np.diag([0.1, 1e-5, 0.08]),
        np.diag([0.001, 1e-7, 0.001]),
        np.diag([0.08**2, 0.002**2]),
        ProcessParameters(),
        state_bounds=np.array([[0.0, 6.0], [0.0, 0.03], [0.0, 1.0]]),
        reset_rule=reset_rule,
    )
    return result


def test_batch_rts_runs_with_state_bounds_and_partial_observations():
    result = _run()
    assert result.smoothed_state.shape == (1, 4, 3)
    assert np.isfinite(result.smoothed_state).all()
    assert result.observed[0, 1, 0] and not result.observed[0, 1, 1]
    assert np.all(result.smoothed_state[..., 0] >= 0.0)
    assert np.all(result.smoothed_state[..., 1] <= 0.03)
    assert np.all((result.smoothed_state[..., 2] >= 0.0) & (result.smoothed_state[..., 2] <= 1.0))


def test_harvest_reset_two_pass_path_accepts_state_bounds():
    rule = HarvestResetRule(manager_cut=np.array([False, True, False]))
    result = _run(reset_rule=rule)
    assert result.reset_mask.shape == (1, 3)
    assert result.reset_mask[0, 1]
    assert np.isfinite(result.smoothed_state).all()


def test_batched_result_matches_single_pixel_ekf_rts():
    model, forcings, truth, observations = _case()
    initial_covariance = np.diag([0.1, 1e-5, 0.08])
    process_covariance = np.diag([0.001, 1e-7, 0.001])
    observation_covariance = np.diag([0.08**2, 0.002**2])
    single = ekf_rts_smoother(
        observations[0],
        forcings,
        truth[0],
        initial_covariance,
        process_covariance,
        observation_covariance,
        lambda state, forcing: model.step(state, forcing),
        observe_canopy_state,
    )
    batch = assimilate_batch(
        observations,
        forcings,
        truth[0],
        initial_covariance,
        process_covariance,
        observation_covariance,
        ProcessParameters(),
    )
    np.testing.assert_array_equal(batch.observed[0], single.observed)
    np.testing.assert_allclose(batch.predicted_covariance[0], single.predicted_covariance, rtol=2e-5, atol=2e-7)
    np.testing.assert_allclose(batch.filtered_covariance[0], single.filtered_covariance, rtol=2e-5, atol=2e-7)
    np.testing.assert_allclose(batch.innovations[0], single.innovations, rtol=2e-5, atol=2e-7, equal_nan=True)
    np.testing.assert_allclose(batch.innovation_covariance[0], single.innovation_covariance, rtol=2e-5, atol=2e-7, equal_nan=True)
    np.testing.assert_allclose(batch.filtered_state[0], single.filtered_state, rtol=2e-5, atol=2e-7)
    np.testing.assert_allclose(batch.smoothed_state[0], single.smoothed_state, rtol=2e-5, atol=2e-7)


def test_chunked_and_full_batch_outputs_are_equivalent():
    model, forcings, truth, observations = _case()
    observations = np.repeat(observations, 2, axis=0)
    observations[1, 0, 0] += 0.01
    initial_states = np.repeat(truth[0][None, :], 2, axis=0)
    initial_covariance = np.diag([0.1, 1e-5, 0.08])
    process_covariance = np.diag([0.001, 1e-7, 0.001])
    observation_covariance = np.diag([0.08**2, 0.002**2])

    full = assimilate_batch(
        observations, forcings, initial_states, initial_covariance,
        process_covariance, observation_covariance, ProcessParameters(),
    )
    chunked = assimilate_batch(
        observations, forcings, initial_states, initial_covariance,
        process_covariance, observation_covariance, ProcessParameters(),
        chunk_pixels=1,
    )
    np.testing.assert_allclose(chunked.filtered_state, full.filtered_state, rtol=1e-10, atol=1e-12)
    np.testing.assert_allclose(chunked.smoothed_state, full.smoothed_state, rtol=1e-10, atol=1e-12)
    np.testing.assert_allclose(chunked.innovations, full.innovations, rtol=1e-10, atol=1e-12, equal_nan=True)
    np.testing.assert_allclose(chunked.innovation_covariance, full.innovation_covariance, rtol=1e-10, atol=1e-12, equal_nan=True)


def test_parameter_fit_rejects_locked_test_samples_in_fit_window():
    _, forcings, truth, observations = _case()
    with pytest.raises(ValueError, match="non-train/validation"):
        fit_process_parameters(
            observations,
            forcings,
            np.diag([0.08**2, 0.002**2]),
            initial_state=truth[0],
            initial_covariance=np.diag([0.1, 1e-5, 0.08]),
            process_covariance=np.diag([0.001, 1e-7, 0.001]),
            base_parameters=ProcessParameters(),
            parameter_names=["lai_growth_per_gdd"],
            bounds={"lai_growth_per_gdd": (0.005, 0.02)},
            fit_slice=slice(0, 3),
            splits=np.array(["train", "test", "validation"]),
            maxiter=1,
        )


def test_chunk_benchmark_emits_matching_checksums():
    model, forcings, truth, observations = _case()
    rows = benchmark_chunk_sizes(
        observations,
        forcings,
        truth[0],
        np.diag([0.1, 1e-5, 0.08]),
        np.diag([0.001, 1e-7, 0.001]),
        np.diag([0.08**2, 0.002**2]),
        ProcessParameters(),
        [None, 1],
        repeats=1,
        isolated=False,
    )
    assert len(rows) == 2
    assert rows[0]["smoothed_sha256"] == rows[1]["smoothed_sha256"]


def test_batched_transition_jacobian_matches_reference_central_difference():
    model = CanopyWaterProcess()
    state = np.array([0.6, 0.018, 0.82])
    forcing = np.array([9.0, 0.5, 3.5])
    expected = finite_difference_jacobian(lambda value: model.step(value, forcing), state)
    actual = _batched_transition_jacobian(
        ProcessParameters(), state[None, :], forcing, 1.0, 1e-5
    )[0]
    np.testing.assert_allclose(actual, expected, rtol=2e-6, atol=2e-8)


def test_innovation_nll_uses_observed_channel_count_for_partial_pixels():
    _, forcing, truth, obs = _case()
    obs=np.repeat(obs,2,axis=0); obs[1,0,0]=np.nan
    x0=np.repeat(truth[0][None,:],2,axis=0); p0=np.diag([.1,1e-5,.08])
    q=np.diag([.001,1e-7,.001]); r=np.diag([.08**2,.002**2])
    result=assimilate_batch(obs,forcing,x0,p0,q,r,ProcessParameters())
    actual,n_updates,n_jittered=_innovation_nll(obs,forcing,x0,p0,q,r,ProcessParameters(),
        dt_days=1.,chunk_pixels=None,finite_difference_step=1e-5)
    expected=0.; count=0
    for p in range(obs.shape[0]):
      for ti in range(obs.shape[1]):
        channels=result.observed[p,ti]
        if not channels.any(): continue
        d=result.innovations[p,ti,channels]; cov=result.innovation_covariance[p,ti][channels][:,channels]
        jitter=1e-12*max(float(np.max(np.abs(np.diag(cov)))),1.0)
        cov=cov+jitter*np.eye(int(channels.sum()))
        sign,logdet=np.linalg.slogdet(cov); assert sign>0
        expected+=.5*(d@np.linalg.solve(cov,d)+logdet+int(channels.sum())*np.log(2*np.pi)); count+=1
    assert n_updates==count and n_jittered==0
    assert actual==pytest.approx(expected,rel=1e-10,abs=1e-10)


@pytest.mark.parametrize("kwargs,message",[
 ({"finite_difference_step":0.0},"finite_difference_step"),
 ({"dt_days":-1.0},"dt_days"),({"chunk_pixels":0},"chunk_pixels"),
 ({"state_bounds":np.array([[0.,np.inf],[0.,.03],[0.,1.]])},"state_bounds")])
def test_assimilate_batch_rejects_invalid_numeric_configuration(kwargs,message):
    _,forcing,truth,obs=_case()
    with pytest.raises(ValueError,match=message):
      assimilate_batch(obs,forcing,truth[0],np.diag([.1,1e-5,.08]),np.diag([.001,1e-7,.001]),
        np.diag([.08**2,.002**2]),ProcessParameters(),**kwargs)


def test_fit_process_parameters_runs_on_subset_without_test_leakage():
    from pipeline import fit_process_parameters
    rng = np.random.default_rng(7)
    model = CanopyWaterProcess()
    forc = np.column_stack((np.full(24, 9.0), np.where(np.arange(24) % 8 == 0, 10.0, 0.2), np.full(24, 3.5)))
    truth = model.simulate([0.6, 0.018, 0.80], forc)
    obs = np.stack([
        truth[1:, :2] + rng.normal(0.0, [0.05, 0.001], size=(24, 2))
        for _ in range(3)
    ], axis=0)
    res = fit_process_parameters(
        obs, forc, np.diag([0.05**2, 0.001**2]),
        initial_state=[0.6, 0.018, 0.80],
        initial_covariance=np.diag([0.05, 1e-5, 0.05]),
        process_covariance=np.diag([0.001, 1e-7, 0.001]),
        base_parameters=ProcessParameters(),
        parameter_names=("lai_growth_per_gdd",),
        bounds={"lai_growth_per_gdd": (0.001, 0.05)},
        fit_slice=slice(0, 16),
        locked_test_slice=slice(16, 24),
        pixel_indices=[0, 2],
        maxiter=5,
    )
    assert res.n_fit_pixels == 2
    assert res.n_fit_time_steps == 16
    assert res.locked_test_steps_excluded == 8
    assert np.isfinite(res.nll)


def test_h2_evaluation_and_block_bootstrap_sign_convention():
    from pipeline import h2_evaluation, two_way_block_bootstrap_delta_rmse
    rng = np.random.default_rng(11)
    truth = np.ones((4, 20, 2)) * np.array([2.0, 0.015])
    obs_noisy = truth + rng.normal(0.0, [0.25, 0.002], size=truth.shape)
    smooth_good = truth + rng.normal(0.0, [0.02, 0.0002], size=truth.shape)
    smooth_bad = truth + rng.normal(0.0, [0.60, 0.005], size=truth.shape)
    good = h2_evaluation(obs_noisy, truth, smooth_good, smooth_good, n_boot=200, block_length=4, seed=42)
    bad = h2_evaluation(obs_noisy, truth, smooth_bad, smooth_bad, n_boot=200, block_length=4, seed=42)
    assert good["delta_rmse_single_minus_smoothed"] > 0
    assert good["status"] == "supported_synthetic_twin"
    assert bad["delta_rmse_single_minus_smoothed"] < 0
    assert bad["status"] == "rejected_synthetic_twin"
    boot = two_way_block_bootstrap_delta_rmse(
        np.full(12, 0.25), np.full(12, 0.01),
        valid=np.ones(12, dtype=bool),
        site_ids=np.repeat([0, 1, 2], 4),
        n_boot=50, block_length=2, seed=3,
    )
    assert boot["ci95_lower"] == pytest.approx(0.4)
    assert boot["ci95_upper"] == pytest.approx(0.4)
