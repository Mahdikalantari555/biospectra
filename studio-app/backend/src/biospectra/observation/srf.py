"""Spectral-response-function loading, validation, convolution and provenance.

Two authority levels exist:

* ``authoritative`` — traceable tabulated sensor response curves (e.g. official
  Sentinel-2 SRFs). Production retrieval may only use these.
* ``exploratory`` — explicitly labelled approximations (e.g. Gaussian curves)
  that exist for demos and software tests. They are never silently substituted
  for authoritative data; every result that uses them records the fact.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Literal

import numpy as np
from numpy.typing import NDArray

from biospectra.core.errors import NotFoundError, SRFError, ValidationError
from biospectra.core.provenance import stable_hash, utc_now_iso
from biospectra.models.base import Spectrum

Authority = Literal["authoritative", "exploratory"]


def _integrate(values: NDArray[np.float64], wavelengths: NDArray[np.float64]) -> float:
    # np.trapz was removed in NumPy 2.x; np.trapezoid does not exist in 1.26.
    if hasattr(np, "trapezoid"):
        return float(np.trapezoid(values, wavelengths))
    return float(np.trapz(values, wavelengths))  # type: ignore[attr-defined]


@dataclass(frozen=True, slots=True)
class SpectralResponse:
    band: str
    wavelength_nm: NDArray[np.float64]
    response: NDArray[np.float64]

    def __post_init__(self) -> None:
        if not self.band.strip():
            raise ValidationError("SRF band name cannot be empty")
        if self.wavelength_nm.ndim != 1 or self.response.ndim != 1:
            raise ValidationError(f"{self.band}: SRF arrays must be one-dimensional")
        if self.wavelength_nm.size < 2 or self.wavelength_nm.shape != self.response.shape:
            raise ValidationError(f"{self.band}: SRF needs at least two wavelength/response pairs")
        if not np.all(np.isfinite(self.wavelength_nm)) or not np.all(np.isfinite(self.response)):
            raise ValidationError(f"{self.band}: SRF values must be finite")
        if np.any(np.diff(self.wavelength_nm) <= 0):
            raise ValidationError(f"{self.band}: SRF wavelengths must be strictly increasing")
        if np.any(self.response < 0) or not np.any(self.response > 0):
            raise ValidationError(f"{self.band}: response must be non-negative and non-zero")

    @property
    def integral(self) -> float:
        return _integrate(self.response, self.wavelength_nm)


@dataclass(frozen=True, slots=True)
class BandReflectance:
    band: str
    reflectance: float


@dataclass(frozen=True, slots=True)
class SRFSet:
    """A validated, versioned set of spectral response curves."""

    curves: tuple[SpectralResponse, ...]
    source: str
    version: str
    authority: Authority = "authoritative"
    provenance: dict = field(default_factory=dict)

    def __init__(
        self,
        curves: Iterable[SpectralResponse],
        *,
        source: str,
        version: str,
        authority: Authority = "authoritative",
        provenance: dict | None = None,
    ) -> None:
        curves = tuple(curves)
        if not curves:
            raise SRFError("At least one SRF curve is required")
        names = [curve.band for curve in curves]
        if len(set(names)) != len(names):
            raise SRFError("Duplicate SRF band identifiers")
        if authority not in ("authoritative", "exploratory"):
            raise SRFError(f"Unknown SRF authority: {authority}")
        object.__setattr__(self, "curves", curves)
        object.__setattr__(self, "source", source)
        object.__setattr__(self, "version", version)
        object.__setattr__(self, "authority", authority)
        object.__setattr__(self, "provenance", dict(provenance or {}))

    @property
    def bands(self) -> tuple[str, ...]:
        return tuple(curve.band for curve in self.curves)

    @property
    def is_authoritative(self) -> bool:
        return self.authority == "authoritative"

    @classmethod
    def from_csv(
        cls,
        path: str | Path,
        *,
        source: str,
        version: str,
        authority: Authority = "authoritative",
        provenance: dict | None = None,
    ) -> "SRFSet":
        grouped: dict[str, list[tuple[float, float]]] = {}
        with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            required = {"band", "wavelength_nm", "response"}
            if not reader.fieldnames or not required.issubset(reader.fieldnames):
                raise SRFError("SRF CSV requires band,wavelength_nm,response columns")
            for row_number, row in enumerate(reader, start=2):
                try:
                    band = row["band"].strip()
                    wavelength = float(row["wavelength_nm"])
                    response = float(row["response"])
                except (AttributeError, TypeError, ValueError) as exc:
                    raise SRFError(f"Invalid SRF CSV row {row_number}") from exc
                grouped.setdefault(band, []).append((wavelength, response))
        if not grouped:
            raise SRFError("SRF CSV contains no data rows")
        curves = []
        for band, samples in grouped.items():
            samples.sort(key=lambda pair: pair[0])
            wavelengths = np.asarray([sample[0] for sample in samples], dtype=np.float64)
            responses = np.asarray([sample[1] for sample in samples], dtype=np.float64)
            curves.append(SpectralResponse(band, wavelengths, responses))
        meta = dict(provenance or {})
        meta.setdefault("file", str(path))
        meta.setdefault("imported_at", utc_now_iso())
        meta.setdefault("content_hash", stable_hash(
            {b: list(zip(c.wavelength_nm.tolist(), c.response.tolist())) for b, c in
             ((curve.band, curve) for curve in curves)}
        ))
        return cls(curves, source=source, version=version, authority=authority, provenance=meta)

    def convolve(self, spectrum: Spectrum) -> list[BandReflectance]:
        results: list[BandReflectance] = []
        for curve in self.curves:
            if (
                curve.wavelength_nm[0] < spectrum.wavelength_nm[0]
                or curve.wavelength_nm[-1] > spectrum.wavelength_nm[-1]
            ):
                raise SRFError(
                    f"Spectrum does not cover the full SRF support for band {curve.band}"
                )
            sampled = np.interp(curve.wavelength_nm, spectrum.wavelength_nm, spectrum.reflectance)
            denominator = curve.integral
            if denominator <= 0 or not np.isfinite(denominator):
                raise SRFError(f"SRF integral invalid for band {curve.band}")
            value = _integrate(sampled * curve.response, curve.wavelength_nm) / denominator
            if not np.isfinite(value) or not 0.0 <= value <= 1.0:
                raise SRFError(f"Convolved reflectance invalid for band {curve.band}")
            results.append(BandReflectance(curve.band, value))
        return results

    def to_dict(self) -> dict:
        return {
            "bands": list(self.bands),
            "source": self.source,
            "version": self.version,
            "authority": self.authority,
            "n_bands": len(self.curves),
            "provenance": self.provenance,
            "curve_hashes": {
                curve.band: stable_hash(
                    {"w": curve.wavelength_nm.tolist(), "r": curve.response.tolist()}
                )
                for curve in self.curves
            },
        }


# --- Exploratory Sentinel-2 approximation -----------------------------------
# Gaussian curves from public band centre/width figures. FOR DEMOS AND SOFTWARE
# TESTS ONLY. Production retrieval must import official tabulated SRFs.
_S2_GAUSSIAN_APPROX = (
    # band, centre nm, fwhm nm
    ("B01", 443.0, 21.0),
    ("B02", 497.0, 98.0),
    ("B03", 560.0, 45.0),
    ("B04", 665.0, 38.0),
    ("B05", 704.0, 19.0),
    ("B06", 740.0, 22.0),
    ("B07", 783.0, 26.0),
    ("B08", 833.0, 142.0),
    ("B8A", 865.0, 33.0),
    ("B09", 945.0, 26.0),
    ("B11", 1614.0, 143.0),
    ("B12", 2202.0, 175.0),
)


def build_exploratory_sentinel2() -> SRFSet:
    wavelengths = np.arange(400.0, 2501.0, 1.0)
    curves = []
    for band, centre, fwhm in _S2_GAUSSIAN_APPROX:
        sigma = fwhm / (2.0 * np.sqrt(2.0 * np.log(2.0)))
        response = np.exp(-0.5 * ((wavelengths - centre) / sigma) ** 2)
        curves.append(SpectralResponse(band, wavelengths, response))
    return SRFSet(
        curves,
        source="Gaussian approximation of Sentinel-2 band centres/widths",
        version="s2-gaussian-exploratory-1.0",
        authority="exploratory",
        provenance={
            "note": "Approximation for demo/tests only; not an official sensor response.",
            "official_url": "https://sentinels.copernicus.eu/web/sentinel/user-guides/sentinel-2-msi/resolutions/spectral-bands",
        },
    )


class SRFCatalog:
    """Registry of SRF sets available to the application."""

    def __init__(self) -> None:
        self._sets: dict[str, SRFSet] = {}

    def register(self, srf_id: str, srf_set: SRFSet) -> None:
        if not srf_id or "/" in srf_id or "\\" in srf_id:
            raise SRFError(f"Invalid SRF id: {srf_id!r}")
        self._sets[srf_id] = srf_set

    def get(self, srf_id: str) -> SRFSet:
        try:
            return self._sets[srf_id]
        except KeyError as exc:
            raise NotFoundError(
                f"SRF set not found: {srf_id}", details={"available": sorted(self._sets)}
            ) from exc

    def list(self) -> list[dict]:
        return [{"id": key, **value.to_dict()} for key, value in sorted(self._sets.items())]

    def import_csv(
        self,
        srf_id: str,
        path: str | Path,
        *,
        source: str,
        version: str,
        authority: Authority = "authoritative",
    ) -> SRFSet:
        srf_set = SRFSet.from_csv(path, source=source, version=version, authority=authority)
        self.register(srf_id, srf_set)
        return srf_set


def require_authoritative(srf_set: SRFSet, *, allow_exploratory: bool) -> list[str]:
    """Gate scientific retrieval on SRF authority.

    Returns warnings when exploratory data are explicitly allowed; raises
    otherwise.
    """
    if srf_set.is_authoritative:
        return []
    if not allow_exploratory:
        raise SRFError(
            "SRF اکتشافی برای اجرای علمی مجاز نیست؛ SRF رسمی وارد کنید یا "
            "allow_exploratory را به‌صورت صریح فعال کنید.",
            details={"srf": srf_set.to_dict()},
        )
    return [
        f"SRF '{srf_set.version}' اکتشافی (تقریبی) است و نتایج برای استفاده علمی معتبر نیستند."
    ]


def build_default_catalog() -> SRFCatalog:
    catalog = SRFCatalog()
    catalog.register("sentinel2-gaussian-exploratory", build_exploratory_sentinel2())
    return catalog
