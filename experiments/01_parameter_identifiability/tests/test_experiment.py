import numpy as np
import pandas as pd
import pytest

from experiment import (
    convolve_spectra,
    finite_difference_sensitivity,
    identifiability_diagnostics,
    load_srf,
    normalized_rmse,
)


def test_load_srf_and_convolve(tmp_path):
    path = tmp_path / "srf.csv"
    pd.DataFrame(
        {
            "band": ["B2", "B2", "B2", "B3", "B3", "B3"],
            "wavelength_nm": [1.0, 2.0, 3.0, 1.0, 2.0, 3.0],
            "response": [0.0, 1.0, 0.0, 0.0, 1.0, 0.0],
        }
    ).to_csv(path, index=False)
    srf = load_srf(path, expected_bands=["B2", "B3"])
    spectra = np.array([[10.0, 20.0, 30.0], [30.0, 20.0, 10.0]])
    result = convolve_spectra(np.array([1.0, 2.0, 3.0]), spectra, srf)
    np.testing.assert_allclose(result, [[20.0, 20.0], [20.0, 20.0]])


def test_srf_rejects_missing_band(tmp_path):
    path = tmp_path / "srf.csv"
    pd.DataFrame(
        {"band": ["B2", "B2"], "wavelength_nm": [1.0, 2.0], "response": [1.0, 1.0]}
    ).to_csv(path, index=False)
    with pytest.raises(ValueError, match="missing"):
        load_srf(path, expected_bands=["B2", "B3"])


def test_finite_difference_sensitivity_linear_function():
    x = np.array([1.0, 2.0, 3.0])
    f = lambda z: np.array([2.0 * z[0] + 3.0 * z[1], z[0] - z[1]])
    jac = finite_difference_sensitivity(f, x, [0.1, 0.1, 0.1])
    np.testing.assert_allclose(jac, [[2.0, 3.0, 0.0], [1.0, -1.0, 0.0]], rtol=1e-5)
    with pytest.raises(ValueError, match="same-length"):
        finite_difference_sensitivity(f, x, [0.1, 0.1])


def test_identifiability_diagnostics_flags_collinear_columns():
    jac = np.array([[1.0, 2.0], [2.0, 4.0], [3.0, 6.0]])
    result = identifiability_diagnostics(jac)
    assert result["absolute_column_correlation"] == pytest.approx(1.0)
    assert result["rank"] == 1
    assert result["condition_number"] > 1e10


def test_normalized_rmse():
    assert normalized_rmse([1, 2], [1, 3], scale=2) == pytest.approx(
        np.sqrt(0.5) / 2
    )
