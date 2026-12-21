from datetime import date
import numpy as np
import pytest

from biospectra.temporal.meteorology import normalize_daily, DAILY
from biospectra.satellite.sentinel2 import BANDS, SCL_CLEAR


def _weather_payload():
    keys = list(DAILY)
    values = {
        "temperature_2m_mean": [20.0, 12.0],
        "temperature_2m_min": [10.0, 5.0],
        "temperature_2m_max": [25.0, 18.0],
        "precipitation_sum": [2.0, 0.0],
        "et0_fao_evapotranspiration": [4.0, 3.0],
        "shortwave_radiation_sum": [15.0, 12.0],
    }
    units = {
        "temperature_2m_mean": "°C", "temperature_2m_min": "°C",
        "temperature_2m_max": "°C", "precipitation_sum": "mm",
        "et0_fao_evapotranspiration": "mm", "shortwave_radiation_sum": "MJ/m²",
    }
    return {"daily": {"time": ["2025-01-01", "2025-01-02"], **values},
            "daily_units": units, "timezone": "UTC", "latitude": 30, "longitude": 50}


def test_openmeteo_daily_units_and_gdd():
    out = normalize_daily(_weather_payload(), date(2025,1,1), date(2025,1,2))
    np.testing.assert_allclose(out["gdd_c_day"], [10, 2])
    np.testing.assert_allclose(out["precipitation_mm_day"], [2, 0])
    np.testing.assert_allclose(out["et0_mm_day"], [4, 3])
    assert out["metadata"]["provider"] == "Open-Meteo"


def test_openmeteo_rejects_missing_days():
    payload = _weather_payload()
    payload["daily"]["time"].pop()
    with pytest.raises(ValueError, match="complete daily"):
        normalize_daily(payload, date(2025,1,1), date(2025,1,2))


def test_openmeteo_rejects_unit_mismatch():
    payload = _weather_payload()
    payload["daily_units"]["precipitation_sum"] = "inch"
    with pytest.raises(ValueError, match="Unexpected unit"):
        normalize_daily(payload, date(2025,1,1), date(2025,1,2))


def test_openmeteo_rejects_inconsistent_temperature():
    payload = _weather_payload()
    payload["daily"]["temperature_2m_mean"][0] = 40
    with pytest.raises(ValueError, match="Inconsistent"):
        normalize_daily(payload, date(2025,1,1), date(2025,1,2))


def test_sentinel2_contract_is_native_band_set_and_scl():
    assert len(BANDS) == 10
    assert SCL_CLEAR == (4, 5)
