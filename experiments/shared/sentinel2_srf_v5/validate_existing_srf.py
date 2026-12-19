#!/usr/bin/env python3
"""Validate the existing (pre-V5, pyspectral-mirrored) SRF CSVs against official ESA V5.

Run from anywhere:
  /home/mahdi/micromamba/envs/geo/bin/python -X utf8 validate_existing_srf.py

Writes validation_vs_existing.json beside this script.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
EXISTING_DIR = HERE.parents[1] / "01_parameter_identifiability" / "data"
BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
SATS = ["s2a", "s2b", "s2c"]
GRID = np.arange(400.0, 2401.0, 1.0)


def _load_long(path: Path) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    df = pd.read_csv(path)
    return {
        b: (g["wavelength_nm"].to_numpy(float), g["response"].to_numpy(float))
        for b, g in df.groupby("band")
    }


def _normalized_metrics(a, b, grid=GRID) -> dict:
    """Compare two (wl, response) curves after area-normalising on a 1 nm grid."""
    ra = np.interp(grid, a[0], a[1], left=0.0, right=0.0)
    rb = np.interp(grid, b[0], b[1], left=0.0, right=0.0)
    ra /= np.trapezoid(ra, grid)
    rb /= np.trapezoid(rb, grid)
    ca = np.trapezoid(grid * ra, grid) / np.trapezoid(ra, grid)
    cb = np.trapezoid(grid * rb, grid) / np.trapezoid(rb, grid)
    return {
        "max_abs_diff_normalized": float(np.max(np.abs(ra - rb))),
        "mean_abs_diff_normalized": float(np.mean(np.abs(ra - rb))),
        "centroid_existing_nm": float(ca),
        "centroid_official_nm": float(cb),
        "centroid_diff_nm": float(abs(ca - cb)),
    }


def main() -> None:
    report: dict = {"comparison": {}, "structural_checks": {}}

    for sat in SATS:
        old_path = EXISTING_DIR / f"srf_{sat}_msi.csv"
        new_path = HERE / f"srf_v5_{sat}_msi.csv"
        old = _load_long(old_path)
        new = _load_long(new_path)

        # Structural checks on the pre-existing CSV.
        df = pd.read_csv(old_path)
        issues: list[str] = []
        if set(df["band"].unique()) != set(BANDS):
            issues.append("band set mismatch")
        for band, g in df.groupby("band"):
            wl = g["wavelength_nm"].to_numpy(float)
            r = g["response"].to_numpy(float)
            if not np.all(np.diff(wl) > 0):
                issues.append(f"{band}: wavelength not strictly increasing")
            if not np.isfinite(r).all() or (r < 0).any() or r.max() > 1.0 + 1e-9:
                issues.append(f"{band}: response out of [0,1] or non-finite")
            if np.trapezoid(r, wl) <= 0:
                issues.append(f"{band}: zero integral")
        meta_path = EXISTING_DIR / f"srf_{sat}_msi.meta.json"
        meta = json.loads(meta_path.read_text())
        sha_ok = hashlib.sha256(old_path.read_bytes()).hexdigest() == meta.get("output_csv_sha256")

        per_band = {}
        for band in BANDS:
            per_band[band] = {
                **_normalized_metrics(old[band], new[band]),
                "support_existing_nm": [
                    float(old[band][0][old[band][1] > 1e-9].min()),
                    float(old[band][0][old[band][1] > 1e-9].max()),
                ],
                "support_official_nm": [
                    float(new[band][0][new[band][1] > 1e-9].min()),
                    float(new[band][0][new[band][1] > 1e-9].max()),
                ],
            }
        report["comparison"][sat.upper()] = per_band
        report["structural_checks"][sat.upper()] = {
            "rows": int(len(df)),
            "wavelength_range_nm": [float(df["wavelength_nm"].min()), float(df["wavelength_nm"].max())],
            "sha256_matches_meta": bool(sha_ok),
            "issues": issues,
        }

    out = HERE / "validation_vs_existing.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    for sat in ["S2A", "S2B", "S2C"]:
        bands = report["comparison"][sat]
        worst = max(bands.items(), key=lambda kv: kv[1]["max_abs_diff_normalized"])
        print(
            sat,
            "structural issues:", report["structural_checks"][sat]["issues"],
            "sha_ok:", report["structural_checks"][sat]["sha256_matches_meta"],
            "worst normalized diff:", worst[0], round(worst[1]["max_abs_diff_normalized"], 5),
            "max centroid diff nm:", round(max(b["centroid_diff_nm"] for b in bands.values()), 3),
        )


if __name__ == "__main__":
    main()
