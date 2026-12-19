from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from retrieval_core import cwc_kg_m2

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from experiment import _format_duration, _make_batches, OUTPUT_BANDS


def test_leaf_cwc_formula():
    assert abs(cwc_kg_m2(0.02, 2.5) - 0.5) < 1e-12


def test_eta_duration_formatting():
    assert _format_duration(0) == "00:00"
    assert _format_duration(65) == "01:05"
    assert _format_duration(3661) == "01:01:01"


def test_batch_builder_preserves_flat_pixel_indices():
    cube = np.arange(2 * 3 * 4, dtype=np.float32).reshape(2, 3, 4)
    coords = np.array([[0, 1], [1, 2], [2, 3]])
    batches = list(_make_batches(coords, cube, width=4, batch_size=2))
    assert [index for batch in batches for index, _ in batch] == [1, 6, 11]
    assert [len(batch) for batch in batches] == [2, 1]


def test_output_band_contract():
    assert OUTPUT_BANDS == (
        "Cw_cm", "LAI", "CWC_kg_m2_leaf", "Cw_local_SE_cm", "Spectral_RMSE"
    )


def test_cached_srf_convolution_matches_trapezoidal_reference():
    from retrieval_core import BANDS, WAVELENGTHS, convolve, load_srf
    root = Path(__file__).resolve().parents[3]
    srf = load_srf(root / "experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv")
    spectrum = np.linspace(0.05, 0.65, WAVELENGTHS.size) ** 1.3
    expected = []
    for band in BANDS:
        wave, response = srf[band]
        weights = np.interp(WAVELENGTHS, wave, response, left=0.0, right=0.0)
        expected.append(np.trapezoid(spectrum * weights, WAVELENGTHS) /
                        np.trapezoid(weights, WAVELENGTHS))
    actual = convolve(spectrum, srf)
    np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=1e-12)
    # A repeated call exercises the cached observation operator.
    np.testing.assert_array_equal(convolve(spectrum, srf), actual)
