"""SRF authority gating, catalog registration and provenance."""

import numpy as np
import pytest

from biospectra.core.errors import NotFoundError, SRFError, ValidationError
from biospectra.models.base import Spectrum
from biospectra.observation.srf import (
    SRFCatalog,
    SRFSet,
    SpectralResponse,
    build_default_catalog,
    build_exploratory_sentinel2,
    require_authoritative,
)


def test_exploratory_sentinel2_is_labelled_and_complete() -> None:
    srf = build_exploratory_sentinel2()
    assert srf.authority == "exploratory"
    assert not srf.is_authoritative
    assert {"B04", "B08", "B11"} <= set(srf.bands)
    payload = srf.to_dict()
    assert payload["authority"] == "exploratory"
    assert payload["curve_hashes"]


def test_default_catalog_contains_exploratory_set() -> None:
    catalog = build_default_catalog()
    listing = catalog.list()
    assert any(item["id"] == "sentinel2-gaussian-exploratory" for item in listing)
    with pytest.raises(NotFoundError):
        catalog.get("does-not-exist")


def test_authoritative_gate_blocks_exploratory_by_default() -> None:
    srf = build_exploratory_sentinel2()
    with pytest.raises(SRFError, match="اکتشافی"):
        require_authoritative(srf, allow_exploratory=False)
    warnings = require_authoritative(srf, allow_exploratory=True)
    assert warnings and "اکتشافی" in warnings[0]
    assert require_authoritative(
        SRFSet(
            [SpectralResponse("B01", np.array([400.0, 500.0]), np.array([0.0, 1.0]))],
            source="official",
            version="v1",
            authority="authoritative",
        ),
        allow_exploratory=False,
    ) == []


def test_exploratory_convolution_of_flat_spectrum() -> None:
    srf = build_exploratory_sentinel2()
    spectrum = Spectrum(np.arange(400.0, 2501.0), np.full(2101, 0.3))
    results = srf.convolve(spectrum)
    assert len(results) == len(srf.bands)
    assert all(item.reflectance == pytest.approx(0.3) for item in results)


def test_catalog_import_persists_provenance(tmp_path) -> None:
    csv_path = tmp_path / "official.csv"
    csv_path.write_text(
        "band,wavelength_nm,response\nB04,600,0\nB04,650,1\nB04,700,0\n",
        encoding="utf-8",
    )
    catalog = SRFCatalog()
    srf = catalog.import_csv(
        "s2-official", csv_path, source="ESA", version="2021-01", authority="authoritative"
    )
    assert srf.is_authoritative
    assert catalog.get("s2-official").version == "2021-01"
    assert srf.provenance["file"]
    assert srf.provenance["content_hash"]


def test_invalid_csv_rejected(tmp_path) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text("wrong,columns\n1,2\n", encoding="utf-8")
    with pytest.raises(SRFError, match="band,wavelength_nm,response"):
        SRFSet.from_csv(bad, source="x", version="1")


def test_convolution_rejects_uncovered_support() -> None:
    curve = SpectralResponse("B04", np.array([390.0, 410.0]), np.array([0.0, 1.0]))
    srf = SRFSet([curve], source="t", version="1")
    spectrum = Spectrum(np.arange(400.0, 801.0), np.full(401, 0.2))
    with pytest.raises(ValidationError, match="does not cover"):
        srf.convolve(spectrum)
