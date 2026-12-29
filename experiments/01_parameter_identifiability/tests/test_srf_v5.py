"""Round-trip the supplied SRFs into the experiment's actual operator."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip('openpyxl')
from experiment import BANDS, convolve_spectra, load_srf  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    'convert_srf_v5', ROOT / 'experiments/01_parameter_identifiability/tools/convert_srf_v5.py'
)
converter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(converter)


@pytest.mark.skipif(not converter.WORKBOOK.is_file(), reason="v5 workbook is supplied separately")
def test_workbook_conversion_and_band_integration(tmp_path):
    from openpyxl import load_workbook

    paths = converter.convert(converter.WORKBOOK, tmp_path / 'converted')
    workbook = load_workbook(converter.WORKBOOK, read_only=True, data_only=True)
    try:
        for platform, path in zip(converter.PLATFORMS, paths):
            source = converter.read_platform(workbook, platform)
            curves = load_srf(path)
            wave = np.arange(400., 2501.)
            flat = np.full(wave.size, 0.37)
            ramp = 0.1 + 0.8 * (wave - 400) / 2100
            got = convolve_spectra(wave, np.array([flat, ramp]), curves)
            for output_index, (band, (w, response)) in enumerate(curves.items()):
                i = BANDS.index(band)
                np.testing.assert_array_equal(w, wave)
                expected_response = np.array([source[int(x)][i] for x in wave])
                np.testing.assert_array_equal(response, expected_response)
                # Grid endpoints are zero for these bands; independent weighted sum.
                assert response[0] == response[-1] == 0
                expected = np.dot(ramp, expected_response) / expected_response.sum()
                assert got[0, output_index] == pytest.approx(0.37, abs=1e-12)
                assert got[1, output_index] == pytest.approx(expected, abs=1e-12)
    finally:
        workbook.close()
    with pytest.raises(FileExistsError):
        converter.convert(converter.WORKBOOK, tmp_path / 'converted')


def test_converter_refuses_version_mislabel(tmp_path):
    v4 = ROOT / 'sugercaneRTM' / 'tools' / 'data' / 's2_srf_v4.xlsx'
    if not v4.is_file():
        pytest.skip('v4 workbook not present')
    with pytest.raises(ValueError, match='mislabel'):
        converter.convert(v4, tmp_path / 'bad', version='v5')
