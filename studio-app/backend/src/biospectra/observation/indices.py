"""Spectral indices and observed-spectrum CSV parsing helpers.

Band lookup normalizes Sentinel-2 zero-padded and unpadded aliases (e.g.
``B04`` <-> ``B4``, ``B08`` <-> ``B8``). Every index includes its explicit
formula, bands used, and scientific scope note so vegetation indices are never
mistaken for direct physical leaf EWT or canopy water content measurements.
"""

from __future__ import annotations

import csv
import io
import math
import re
from typing import Any, Mapping

import numpy as np

from biospectra.core.errors import ValidationError

# Nominal Sentinel-2 central wavelengths (nm) for point-sampling fallback when
# a continuous spectrum is passed without an SRF id.
NOMINAL_S2_CENTERS_NM: dict[str, float] = {
    "B2": 490.0,
    "B3": 560.0,
    "B4": 665.0,
    "B5": 705.0,
    "B6": 740.0,
    "B7": 783.0,
    "B8": 842.0,
    "B8A": 865.0,
    "B11": 1610.0,
    "B12": 2190.0,
}

_BAND_NUM_RE = re.compile(r"^B0?([1-9][0-9]*)(A?)$", re.IGNORECASE)


def normalize_band_key(name: str) -> str:
    """Normalize Sentinel-2 band aliases: ``B04`` -> ``B4``, ``B08`` -> ``B8``."""
    cleaned = name.strip().upper()
    match = _BAND_NUM_RE.match(cleaned)
    if not match:
        return cleaned
    return f"B{int(match.group(1))}{match.group(2)}"


def _normalized_band_map(bands: Mapping[str, float]) -> tuple[dict[str, float], dict[str, str]]:
    values: dict[str, float] = {}
    originals: dict[str, str] = {}
    for raw_key, raw_val in bands.items():
        if raw_val is None:
            continue
        val = float(raw_val)
        if not math.isfinite(val):
            continue
        norm = normalize_band_key(raw_key)
        values[norm] = val
        originals[norm] = raw_key
    return values, originals


def _safe_ratio(num: float, den: float) -> float | None:
    if abs(den) < 1e-12:
        return None
    val = num / den
    return float(val) if math.isfinite(val) else None


def _normalized_diff(a: float, b: float) -> float | None:
    return _safe_ratio(a - b, a + b)


def compute_spectral_indices(bands: Mapping[str, float]) -> tuple[list[dict[str, Any]], list[str]]:
    """Compute NDVI, NDWI, NDII, MSI, NDRE and GVMI from band reflectances."""
    vals, orig = _normalized_band_map(bands)
    warnings: list[str] = []
    results: list[dict[str, Any]] = []

    def get_band(norm_key: str) -> tuple[float | None, str | None]:
        if norm_key in vals:
            return vals[norm_key], orig[norm_key]
        return None, None

    # NDVI
    b8, b8_k = get_band("B8")
    b4, b4_k = get_band("B4")
    if b8 is not None and b4 is not None:
        val = _normalized_diff(b8, b4)
        results.append(
            {
                "id": "ndvi",
                "label": "NDVI",
                "value": val,
                "formula": "(B8 - B4) / (B8 + B4)",
                "bands_used": [b8_k, b4_k],
                "note": "شاخص سبزینگی/ساختار تاج؛ اندازه‌گیری مستقیم EWT یا CWC نیست.",
            }
        )
    else:
        results.append(
            {
                "id": "ndvi",
                "label": "NDVI",
                "value": None,
                "formula": "(B8 - B4) / (B8 + B4)",
                "bands_used": [],
                "note": "باندهای B8/B4 در دسترس نیستند.",
            }
        )
        warnings.append("NDVI محاسبه نشد: باندهای B8 یا B4 موجود نیستند.")

    # NDWI (Gao 1996) — prefers B8A, falls back to B8
    b8a, b8a_k = get_band("B8A")
    nir_w, nir_w_k = (b8a, b8a_k) if b8a is not None else (b8, b8_k)
    b11, b11_k = get_band("B11")
    if nir_w is not None and b11 is not None:
        used_nir = "B8A" if b8a is not None else "B8"
        val = _normalized_diff(nir_w, b11)
        note = "شاخص حساس به آب تاج (Gao 1996)؛ جایگزین اندازه‌گیری مستقیم EWT/CWC نیست."
        if used_nir == "B8":
            note += " (از B8 به‌جای B8A استفاده شد.)"
        results.append(
            {
                "id": "ndwi",
                "label": "NDWI (Gao)",
                "value": val,
                "formula": f"({used_nir} - B11) / ({used_nir} + B11)",
                "bands_used": [nir_w_k, b11_k],
                "note": note,
            }
        )
    else:
        results.append(
            {
                "id": "ndwi",
                "label": "NDWI (Gao)",
                "value": None,
                "formula": "(B8A - B11) / (B8A + B11)",
                "bands_used": [],
                "note": "باندهای B8A/B8 یا B11 در دسترس نیستند.",
            }
        )
        warnings.append("NDWI محاسبه نشد: باندهای B8A/B8 یا B11 موجود نیستند.")

    # NDII (Hardisky 1983, also called NDMI)
    if b8 is not None and b11 is not None:
        val = _normalized_diff(b8, b11)
        results.append(
            {
                "id": "ndii",
                "label": "NDII / NDMI",
                "value": val,
                "formula": "(B8 - B11) / (B8 + B11)",
                "bands_used": [b8_k, b11_k],
                "note": "شاخص فروسرخ آب تاج؛ به ترکیب LAI و Cw حساس است و هم‌معنی با EWT برگ نیست.",
            }
        )
    else:
        results.append(
            {
                "id": "ndii",
                "label": "NDII / NDMI",
                "value": None,
                "formula": "(B8 - B11) / (B8 + B11)",
                "bands_used": [],
                "note": "باندهای B8 یا B11 در دسترس نیستند.",
            }
        )
        warnings.append("NDII محاسبه نشد: باندهای B8 یا B11 موجود نیستند.")

    # MSI (Moisture Stress Index)
    if b11 is not None and b8 is not None:
        val = _safe_ratio(b11, b8)
        results.append(
            {
                "id": "msi",
                "label": "MSI",
                "value": val,
                "formula": "B11 / B8",
                "bands_used": [b11_k, b8_k],
                "note": "نسبت SWIR/NIR؛ مقادیر بالاتر معمولاً به کاهش آب تاج/تنش مربوط است.",
            }
        )
    else:
        results.append(
            {
                "id": "msi",
                "label": "MSI",
                "value": None,
                "formula": "B11 / B8",
                "bands_used": [],
                "note": "باندهای B11 یا B8 در دسترس نیستند.",
            }
        )
        warnings.append("MSI محاسبه نشد: باندهای B11 یا B8 موجود نیستند.")

    # NDRE (Red Edge)
    b5, b5_k = get_band("B5")
    if b8 is not None and b5 is not None:
        val = _normalized_diff(b8, b5)
        results.append(
            {
                "id": "ndre",
                "label": "NDRE",
                "value": val,
                "formula": "(B8 - B5) / (B8 + B5)",
                "bands_used": [b8_k, b5_k],
                "note": "شاخص لبه قرمز (حساس به کلروفیل و LAI).",
            }
        )
    else:
        results.append(
            {
                "id": "ndre",
                "label": "NDRE",
                "value": None,
                "formula": "(B8 - B5) / (B8 + B5)",
                "bands_used": [],
                "note": "باندهای B8 یا B5 در دسترس نیستند.",
            }
        )
        warnings.append("NDRE محاسبه نشد: باندهای B8 یا B5 موجود نیستند.")

    # GVMI (Ceccato et al. 2002)
    b12, b12_k = get_band("B12")
    if nir_w is not None and b12 is not None:
        used_nir = "B8A" if b8a is not None else "B8"
        val = _safe_ratio((nir_w + 0.1) - (b12 + 0.02), (nir_w + 0.1) + (b12 + 0.02))
        note = "شاخص جهانی رطوبت پوشش گیاهی (Ceccato 2002)؛ تقریب طیفی است نه EWT مستقیم."
        if used_nir == "B8":
            note += " (از B8 به‌جای B8A استفاده شد.)"
        results.append(
            {
                "id": "gvmi",
                "label": "GVMI",
                "value": val,
                "formula": f"(({used_nir} + 0.1) - (B12 + 0.02)) / (({used_nir} + 0.1) + (B12 + 0.02))",
                "bands_used": [nir_w_k, b12_k],
                "note": note,
            }
        )
    else:
        results.append(
            {
                "id": "gvmi",
                "label": "GVMI",
                "value": None,
                "formula": "((B8A + 0.1) - (B12 + 0.02)) / ((B8A + 0.1) + (B12 + 0.02))",
                "bands_used": [],
                "note": "باندهای B8A/B8 یا B12 در دسترس نیستند.",
            }
        )
        warnings.append("GVMI محاسبه نشد: باندهای B8A/B8 یا B12 موجود نیستند.")

    return results, warnings


def sample_bands_from_spectrum(
    wavelengths_nm: list[float] | np.ndarray,
    reflectance: list[float] | np.ndarray,
) -> tuple[dict[str, float], list[str]]:
    """Interpolate a continuous spectrum at nominal Sentinel-2 band centers."""
    wl = np.asarray(wavelengths_nm, dtype=np.float64)
    refl = np.asarray(reflectance, dtype=np.float64)
    if wl.ndim != 1 or refl.ndim != 1 or wl.size != refl.size or wl.size < 2:
        raise ValidationError("wavelengths_nm و reflectance باید آرایه‌های یک‌بعدی هم‌طول باشند")
    if not np.all(np.isfinite(wl)) or not np.all(np.isfinite(refl)):
        raise ValidationError("مقادیر طیف باید متناهی باشند")
    if np.any(np.diff(wl) <= 0):
        raise ValidationError("طول‌موج‌ها باید اکیداً صعودی باشند")
    wl_min, wl_max = float(wl[0]), float(wl[-1])
    bands: dict[str, float] = {}
    for band, center in NOMINAL_S2_CENTERS_NM.items():
        if wl_min <= center <= wl_max:
            bands[band] = float(np.interp(center, wl, refl))
    warnings = [
        "SRF مشخص نشد؛ مقادیر باند از نمونه‌برداری نقطه‌ای در مراکز نامی Sentinel-2 محاسبه شدند (نه هم‌گسست SRF)."
    ]
    return bands, warnings


_WL_ALIASES = {"wavelength_nm", "wavelength", "wl_nm", "wl", "nm", "lambda"}
_REFL_ALIASES = {"reflectance", "refl", "r", "value", "rho"}


def parse_observed_spectrum_csv(
    csv_text: str, *, label: str = "uploaded-spectrum"
) -> tuple[dict[str, Any], int, list[str]]:
    """Parse and validate an observed wavelength/reflectance CSV into ObservationInput."""
    text = csv_text.lstrip("\ufeff").strip()
    if not text:
        raise ValidationError("محتوای CSV خالی است")
    sample_lines = text.splitlines()
    if len(sample_lines) < 2:
        raise ValidationError("CSV باید حداقل دو ردیف داده داشته باشد")

    reader = csv.reader(io.StringIO(text))
    rows = [row for row in reader if row and any(cell.strip() for cell in row)]
    if len(rows) < 2:
        raise ValidationError("CSV باید حداقل دو ردیف داده داشته باشد")

    warnings: list[str] = []
    first = [cell.strip() for cell in rows[0]]
    wl_idx: int | None = None
    refl_idx: int | None = None
    data_start = 0

    # Try header detection first.
    lowered = [cell.lower() for cell in first]
    for idx, col in enumerate(lowered):
        if wl_idx is None and col in _WL_ALIASES:
            wl_idx = idx
        elif refl_idx is None and col in _REFL_ALIASES:
            refl_idx = idx
    if wl_idx is not None and refl_idx is not None:
        data_start = 1
    else:
        # Headerless 2-column numeric check; if first row isn't numeric, reject.
        try:
            float(first[0])
            float(first[1])
            wl_idx, refl_idx = 0, 1
            data_start = 0
            warnings.append("سرستون شناسایی نشد؛ ستون ۱ به‌عنوان طول‌موج (nm) و ستون ۲ به‌عنوان بازتابندگی خوانده شد.")
        except (IndexError, ValueError) as exc:
            raise ValidationError(
                "سرستون‌های معتبر یافت نشد؛ از ستون‌های wavelength_nm,reflectance استفاده کنید."
            ) from exc

    wavelengths: list[float] = []
    reflectances: list[float] = []
    for line_no, row in enumerate(rows[data_start:], start=data_start + 1):
        if len(row) <= max(wl_idx, refl_idx):
            raise ValidationError(f"ردیف {line_no} تعداد ستون کافی ندارد")
        try:
            wl = float(row[wl_idx].strip())
            refl = float(row[refl_idx].strip())
        except ValueError as exc:
            raise ValidationError(f"ردیف {line_no} مقدار عددی نامعتبر دارد") from exc
        if not math.isfinite(wl) or not math.isfinite(refl):
            raise ValidationError(f"ردیف {line_no} مقدار غیرمتناهی دارد")
        wavelengths.append(wl)
        reflectances.append(refl)

    if len(wavelengths) < 2:
        raise ValidationError("طیف مشاهده‌شده باید حداقل ۲ نقطه داشته باشد")

    wl_arr = np.asarray(wavelengths, dtype=np.float64)
    refl_arr = np.asarray(reflectances, dtype=np.float64)
    if np.any(np.diff(wl_arr) <= 0):
        raise ValidationError("طول‌موج‌ها باید اکیداً صعودی (یکنواخت افزایشی) باشند")
    if np.any((refl_arr < 0.0) | (refl_arr > 1.0)):
        raise ValidationError("بازتابندگی باید در بازه فیزیکی [0, 1] باشد")

    if wl_arr[0] > 450.0 or wl_arr[-1] < 2350.0:
        warnings.append(
            f"بازه طول‌موج ({wl_arr[0]:.0f}–{wl_arr[-1]:.0f} nm) کوتاه‌تر از پوشش کامل PROSAIL (400–2500 nm) است."
        )

    observation = {
        "kind": "spectrum",
        "wavelength_nm": [float(v) for v in wl_arr.tolist()],
        "reflectance": [float(v) for v in refl_arr.tolist()],
        "label": label or "uploaded-spectrum",
        "source": {"synthetic": False, "format": "csv"},
    }
    return observation, len(wavelengths), warnings
