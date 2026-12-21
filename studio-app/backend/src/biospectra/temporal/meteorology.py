"""Open-Meteo daily meteorological forcing with explicit units/provenance."""
from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
DAILY = ("temperature_2m_mean", "temperature_2m_min", "temperature_2m_max",
         "precipitation_sum", "et0_fao_evapotranspiration", "shortwave_radiation_sum")


def normalize_daily(payload: dict[str, Any], start: date, end: date,
                    gdd_base_c: float = 10.0) -> dict[str, Any]:
    """Validate an Open-Meteo Archive response and convert it to model units."""
    if end < start:
        raise ValueError("end date precedes start date")
    daily = payload.get("daily")
    if not isinstance(daily, dict) or "time" not in daily:
        raise ValueError("Open-Meteo response has no daily time axis")
    missing = set(DAILY) - set(daily)
    if missing:
        raise ValueError(f"Missing Open-Meteo variables: {sorted(missing)}")
    expected = (end - start).days + 1
    dates = daily["time"]
    if len(dates) != expected or any(len(daily[k]) != expected for k in DAILY):
        raise ValueError(f"Expected {expected} complete daily records")
    if dates != [(start.fromordinal(start.toordinal()+i)).isoformat() for i in range(expected)]:
        raise ValueError("Open-Meteo dates must be contiguous, ordered and inclusive")
    matrix = np.asarray([[daily[k][i] for k in DAILY] for i in range(expected)], dtype=float)
    if not np.isfinite(matrix).all():
        raise ValueError("Open-Meteo response contains missing/non-finite values")
    tmean, tmin, tmax, precipitation, et0, radiation = matrix.T
    if np.any(tmin > tmax) or np.any((tmean < tmin) | (tmean > tmax)):
        raise ValueError("Inconsistent daily minimum/mean/maximum temperatures")
    if np.any(precipitation < 0) or np.any(et0 < 0) or np.any(radiation < 0):
        raise ValueError("Precipitation, ET0 and radiation must be non-negative")
    units = payload.get("daily_units", {})
    expected_units = {
        "temperature_2m_mean": "°C", "temperature_2m_min": "°C",
        "temperature_2m_max": "°C", "precipitation_sum": "mm",
        "et0_fao_evapotranspiration": "mm", "shortwave_radiation_sum": "MJ/m²",
    }
    for key, unit in expected_units.items():
        if units.get(key) != unit:
            raise ValueError(f"Unexpected unit for {key}: {units.get(key)!r}; expected {unit!r}")
    return {
        "dates": np.asarray(dates),
        "gdd_c_day": np.maximum(tmean - float(gdd_base_c), 0).astype(np.float32),
        "precipitation_mm_day": precipitation.astype(np.float32),
        "et0_mm_day": et0.astype(np.float32),
        "temperature_mean_c": tmean.astype(np.float32),
        "temperature_min_c": tmin.astype(np.float32),
        "temperature_max_c": tmax.astype(np.float32),
        "shortwave_radiation_mj_m2_day": radiation.astype(np.float32),
        "metadata": {
            "provider": "Open-Meteo", "endpoint": ARCHIVE_URL,
            "timezone": payload.get("timezone"),
            "latitude": payload.get("latitude"), "longitude": payload.get("longitude"),
            "elevation_m": payload.get("elevation"),
            "units": units, "gdd_base_c": float(gdd_base_c),
            "gdd_definition": "max(daily mean 2 m temperature - base temperature, 0)",
            "et0_definition": "FAO-56 reference evapotranspiration; mm/day",
        },
    }


def fetch_daily(latitude: float, longitude: float, start: date, end: date,
                *, gdd_base_c: float = 10.0, timeout: float = 60.0) -> dict[str, Any]:
    """Fetch and normalize daily historical forcing. Network call is explicit."""
    import requests
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Invalid latitude/longitude")
    response = requests.get(ARCHIVE_URL, params={
        "latitude": latitude, "longitude": longitude,
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "daily": ",".join(DAILY), "timezone": "UTC",
    }, timeout=timeout)
    response.raise_for_status()
    return normalize_daily(response.json(), start, end, gdd_base_c)
