from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np

MODULE = Path(__file__).resolve().parents[1] / "src" / "experiment.py"
SPEC = importlib.util.spec_from_file_location("experiment02", MODULE)
MOD = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MOD)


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
