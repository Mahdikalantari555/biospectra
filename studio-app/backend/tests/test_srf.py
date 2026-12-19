import numpy as np
import pytest

from biospectra.core.errors import ValidationError
from biospectra.models.base import Spectrum
from biospectra.observation.srf import SRFSet, SpectralResponse


def test_flat_spectrum_convolution_returns_flat_band_values() -> None:
    curve = SpectralResponse("B04", np.array([600.0, 650.0, 700.0]), np.array([0.0, 1.0, 0.0]))
    srf = SRFSet([curve], source="test", version="synthetic-1")
    spectrum = Spectrum(np.arange(400.0, 801.0), np.full(401, 0.37))
    result = srf.convolve(spectrum)
    assert result[0].band == "B04"
    assert result[0].reflectance == pytest.approx(0.37)


def test_srf_rejects_negative_response() -> None:
    with pytest.raises(ValidationError):
        SpectralResponse("B04", np.array([1.0, 2.0]), np.array([1.0, -0.1]))


def test_convolution_rejects_incomplete_spectral_support() -> None:
    curve = SpectralResponse("B04", np.array([390.0, 410.0]), np.array([0.0, 1.0]))
    srf = SRFSet([curve], source="test", version="1")
    spectrum = Spectrum(np.arange(400.0, 801.0), np.full(401, 0.2))
    with pytest.raises(ValidationError, match="does not cover"):
        srf.convolve(spectrum)


def test_csv_loader_groups_and_sorts_band_samples(tmp_path) -> None:
    csv_path = tmp_path / "srf.csv"
    csv_path.write_text(
        "band,wavelength_nm,response\nB04,700,0\nB04,600,0\nB04,650,1\n",
        encoding="utf-8",
    )
    srf = SRFSet.from_csv(csv_path, source="synthetic", version="test-1")
    curve = srf.curves[0]
    assert curve.band == "B04"
    assert curve.wavelength_nm.tolist() == [600.0, 650.0, 700.0]
    assert srf.source == "synthetic"
