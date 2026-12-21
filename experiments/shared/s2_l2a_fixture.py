"""Loader for the committed real Sentinel-2 L2A smoke fixture.

The fixture is a 10x10 (200 m x 200 m) window from one S2B L2A scene. It keeps
native 10 m/20 m grids and raw DN; this module only provides convenience readers
and a 20 m harmonization path that mirrors the Experiment 09 contract
(bilinear reflectance once, nearest SCL, DN=0 as NO_DATA, SCL 4/5 clear).

It is a smoke/regression fixture, not a dataset or ground truth.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

DEFAULT_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "s2_l2a_20200106_39RTQ_10x10"
BAND_ORDER = ("B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12")
CLEAR_SCL = (4, 5)
RESOLUTION_BY_BAND = {
    "B2": 10.0, "B3": 10.0, "B4": 10.0, "B8": 10.0,
    "B5": 20.0, "B6": 20.0, "B7": 20.0, "B8A": 20.0,
    "B11": 20.0, "B12": 20.0, "SCL": 20.0,
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_manifest(fixture: Path, manifest: dict) -> None:
    errors = []
    for rel, entry in manifest["files"].items():
        path = fixture / rel
        if not path.is_file():
            errors.append(f"missing {rel}")
        elif _sha256(path) != entry["sha256"]:
            errors.append(f"sha256 mismatch {rel}")
        elif path.stat().st_size != entry["bytes"]:
            errors.append(f"size mismatch {rel}")
    if sum(e["bytes"] for e in manifest["files"].values()) != manifest["size_bytes"]:
        errors.append("size_bytes mismatch")
    if errors:
        raise ValueError("fixture manifest verification failed: " + "; ".join(errors))


@dataclass(frozen=True)
class S2L2AFixture:
    root: Path
    manifest: dict
    metadata: dict
    bands: dict[str, Path]
    scl_path: Path

    def band_path(self, name: str) -> Path:
        try:
            return self.bands[name]
        except KeyError as exc:
            raise KeyError(f"unknown band {name!r}; expected {list(BAND_ORDER)}") from exc

    def read_dn(self, name: str) -> np.ndarray:
        import rasterio

        with rasterio.open(self.band_path(name)) as ds:
            return ds.read(1)

    def read_scl(self) -> np.ndarray:
        import rasterio

        with rasterio.open(self.scl_path) as ds:
            return ds.read(1)

    def reflectance_native(self, name: str) -> np.ndarray:
        """BOA reflectance on the band's native grid: (DN + offset) / quantification."""
        dn = self.read_dn(name).astype(np.float32)
        offset = float(self.metadata["offsets"][name])
        quantification = float(self.metadata["quantification_value"])
        reflectance = (dn + offset) / quantification
        reflectance[dn == 0] = np.nan  # Sentinel-2 L2A DN=0 is NO_DATA.
        return reflectance

    def harmonize_20m(self, *, apply_conversion_factor: bool = False) -> tuple[np.ndarray, np.ndarray]:
        """Return (reflectance (H,W,10) float32, SCL (H,W) uint8) on the 20 m grid.

        10 m bands are resampled once with bilinear interpolation; 20 m bands are
        read directly; SCL is nearest-neighbour. Pixels whose SCL is not 4/5 are
        NaN in reflectance. The optional conversion factor multiplies the DN
        scale once, matching the studio backend's optional L2A factor path.
        """
        import rasterio
        from rasterio.enums import Resampling
        from rasterio.warp import reproject

        quantification = float(self.metadata["quantification_value"])
        offsets = self.metadata["offsets"]
        scale = 1.0 / quantification
        if apply_conversion_factor:
            factor = self.manifest["source"].get("reflectance_conversion_factor")
            if factor is None:
                raise ValueError("manifest has no s2:reflectance_conversion_factor")
            scale *= float(factor)

        with rasterio.open(self.scl_path) as src:
            reference_transform = src.transform
            reference_crs = src.crs
            height, width = src.height, src.width

        reflectance = np.full((height, width, len(BAND_ORDER)), np.nan, dtype=np.float32)
        for index, name in enumerate(BAND_ORDER):
            with rasterio.open(self.band_path(name)) as src:
                dn = src.read(1).astype(np.float32)
                if src.res[0] > 10.001:
                    destination = dn.copy()
                    destination[dn == 0] = np.nan
                else:
                    destination = np.full((height, width), np.nan, dtype=np.float32)
                    reproject(
                        source=dn, destination=destination,
                        src_transform=src.transform, src_crs=src.crs, src_nodata=0,
                        dst_transform=reference_transform, dst_crs=reference_crs,
                        dst_nodata=np.nan, resampling=Resampling.bilinear,
                    )
                reflectance[:, :, index] = (destination + float(offsets[name])) / quantification

        with rasterio.open(self.scl_path) as src:
            scl = src.read(1)
        qa = np.isin(scl, CLEAR_SCL)
        reflectance[~qa] = np.nan
        return reflectance, scl


def load_s2_l2a_fixture(fixture_dir: str | Path | None = None, *, verify: bool = True) -> S2L2AFixture:
    root = Path(fixture_dir).resolve() if fixture_dir else DEFAULT_FIXTURE
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if verify:
        _verify_manifest(root, manifest)
    metadata = json.loads((root / "product_metadata.json").read_text(encoding="utf-8"))
    bands_json = json.loads((root / "bands.json").read_text(encoding="utf-8"))
    if set(bands_json) != set(BAND_ORDER):
        raise ValueError(f"bands.json keys must be {BAND_ORDER}, got {sorted(bands_json)}")
    bands = {name: (root / rel).resolve() for name, rel in bands_json.items()}
    scl_rel = manifest["scl"]["file"]
    return S2L2AFixture(
        root=root,
        manifest=manifest,
        metadata=metadata,
        bands=bands,
        scl_path=(root / scl_rel).resolve(),
    )