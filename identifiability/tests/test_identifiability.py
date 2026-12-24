from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "identifiability" / "src"))
import identifiability as exp


def test_cwc_units_and_vectorization():
    assert exp.cwc_kg_m2(0.015, 3.0) == pytest.approx(0.45)
    np.testing.assert_allclose(exp.cwc_kg_m2(np.array([0.01, 0.02]), 2.0), [0.2, 0.4])


def test_cwc_rejects_negative_inputs():
    with pytest.raises(ValueError):
        exp.cwc_kg_m2(-0.01, 2.0)


def test_finite_difference_jacobian_recovers_linear_map():
    matrix = np.array([[2.0, -1.0], [0.5, 3.0]])
    forward = lambda x: matrix @ x
    jac = exp.finite_difference_jacobian(forward, np.array([1.0, 2.0]), np.array([1e-4, 1e-4]))
    np.testing.assert_allclose(jac, matrix, rtol=1e-8, atol=1e-8)


def test_jacobian_diagnostics_reports_rank_and_uncertainty():
    jac = np.array([[1.0, 0.0], [0.0, 2.0], [1.0, 1.0]])
    result = exp.jacobian_diagnostics(jac, sigma_reflectance=0.01, cwc_gradient=np.array([1.0, 0.5]))
    assert result["rank"] == 2
    assert result["full_column_rank"] is True
    assert result["condition_number"] >= 1.0
    assert result["local_delta_method_cwc_se_kg_m2"] >= 0.0


def test_rank_deficiency_is_visible_and_does_not_report_false_finite_se():
    jac = np.array([[1.0, 2.0], [2.0, 4.0], [3.0, 6.0]])
    result = exp.jacobian_diagnostics(jac, cwc_gradient=np.array([1.0, 0.5]))
    assert result["rank"] == 1
    assert result["full_column_rank"] is False
    assert result["condition_number"] is None
    assert result["local_delta_method_cwc_se_kg_m2"] is None


def test_srf_convolution_preserves_constant_spectrum():
    wavelengths = np.arange(400.0, 2501.0, 1.0)
    wave = np.arange(500.0, 601.0)
    response = np.exp(-0.5 * ((wave - 550.0) / 10.0) ** 2)
    srf = {"B3": (wave, response)}
    result = exp.convolve_spectra(wavelengths, np.full(wavelengths.size, 0.37), srf)
    assert result.shape == (1, 1)
    assert result[0, 0] == pytest.approx(0.37, abs=1e-10)


def test_mixture_fraction_contract():
    cane = np.array([0.2, 0.4])
    weed = np.array([0.6, 0.8])
    mixed = (1.0 - 0.25) * cane + 0.25 * weed
    np.testing.assert_allclose(mixed, [0.3, 0.5])
    assert np.all((mixed >= np.minimum(cane, weed)) & (mixed <= np.maximum(cane, weed)))


def test_sampling_is_reproducible_and_within_bounds():
    a = exp._sample_params(np.random.default_rng(42), "combined_stress")
    b = exp._sample_params(np.random.default_rng(42), "combined_stress")
    assert a == b
    for name, (low, high) in exp.RANGES.items():
        assert low <= a[name] <= high
