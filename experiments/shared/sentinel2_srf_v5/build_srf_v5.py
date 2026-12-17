#!/usr/bin/env python3
"""Build experiment-ready Sentinel-2 SRF files from the official ESA releases.

Sources (stored verbatim in ./source/):
  * sentinel-2-spectral-response-functions-v5.xlsx
      ESA S2-SRF v5.0 (COPE-GSEG-EOPG-TN-15-0007), average SRF per band for
      S2A/S2B/S2C on a 300-2600 nm grid (1 nm).
  * sentinel-2-spectral-response-functions-per-detector-v1.zip
      OPT-MPC per-detector ISRF V001 (12 detectors + AV per band), 400-2400 nm.

Outputs (this directory):
  * srf_v5_s2{a,b,c}_msi.csv          long format band,wavelength_nm,response
                                      (10 experiment bands, 400-2400 nm grid)
  * isrf_per_detector_s2{a,b,c}_v1.npz  per-detector curves float32
  * metadata.json                       provenance, hashes, validation summary

Standard library only so the conversion is reproducible in any Python 3.10+.
"""
from __future__ import annotations

import hashlib
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "source"
XLSX = SOURCE / "sentinel-2-spectral-response-functions-v5.xlsx"
ZIP = SOURCE / "sentinel-2-spectral-response-functions-per-detector-v1.zip"

SATELLITES = ("S2A", "S2B", "S2C")
# Experiment band set (same 10 bands used by Experiments 01-03).
BANDS = ("B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12")
WL_MIN, WL_MAX = 400.0, 2400.0  # inside PROSAIL's 400-2500 nm range

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _col_letters(ref: str) -> str:
    return "".join(ch for ch in ref if ch.isalpha())


def _read_xlsx_sheets(xlsx: Path) -> dict[str, list[dict[str, str]]]:
    """Return {sheet_name: [row dicts col->value]} using the stdlib only."""
    with zipfile.ZipFile(xlsx) as zf:
        # Shared strings
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            shared = ["".join(si.itertext()) for si in root.findall("m:si", NS)]

        # Workbook sheet name -> target path
        wb = ET.fromstring(zf.read("xl/workbook.xml"))
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        ref_to_target = {
            rel.get("Id"): rel.get("Target")
            for rel in rels.findall("rel:Relationship", NS)
        }
        sheet_paths: dict[str, str] = {}
        for sheet in wb.findall("m:sheets/m:sheet", NS):
            target = ref_to_target[sheet.get("{%s}id" % NS["r"])]
            if not target.startswith("xl/"):
                target = "xl/" + target.lstrip("/")
            sheet_paths[sheet.get("name")] = target

        sheets: dict[str, list[dict[str, str]]] = {}
        for name, target in sheet_paths.items():
            root = ET.fromstring(zf.read(target))
            rows: list[dict[str, str]] = []
            header: dict[str, str] | None = None
            for row in root.findall(".//m:sheetData/m:row", NS):
                vals: dict[str, str] = {}
                for cell in row.findall("m:c", NS):
                    v = cell.find("m:v", NS)
                    val = v.text if v is not None else None
                    if cell.get("t") == "s" and val is not None:
                        val = shared[int(val)]
                    vals[_col_letters(cell.get("r"))] = val
                if header is None:
                    header = vals
                    continue
                if vals.get("A") in (None, ""):
                    continue
                rows.append(vals)
            if header is not None:
                sheets[name] = [header] + rows
    return sheets


def parse_official_v5(xlsx: Path) -> dict[str, dict[str, tuple[np.ndarray, np.ndarray]]]:
    """Parse ESA S2-SRF v5.0 workbook into {sat: {band: (wl, response)}}."""
    sheets = _read_xlsx_sheets(xlsx)
    out: dict[str, dict[str, tuple[np.ndarray, np.ndarray]]] = {}
    for sat in SATELLITES:
        sheet_name = f"Spectral Responses ({sat})"
        rows = sheets[sheet_name]
        header = rows[0]
        data = rows[1:]
        wl = np.array([float(r["A"]) for r in data], dtype=float)
        bands: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        for col, hname in header.items():
            if not hname or "_SR_AV_B" not in hname:
                continue
            suffix = hname.split("_SR_AV_")[-1]
            band = "B" + suffix[1:] if suffix.upper().startswith("B") else "B" + suffix
            resp = np.array([float(r[col]) for r in data], dtype=float)
            bands[band] = (wl, resp)
        out[sat] = bands
    return out


def parse_per_detector(zip_path: Path) -> dict[str, dict]:
    """Parse OPT-MPC per-detector ISRF XML files into nested dicts."""
    out: dict[str, dict] = {}
    with zipfile.ZipFile(zip_path) as zf:
        for sat in SATELLITES:
            member = f"Sentinel-2_spectral_response_functions_per_detector_{sat}_V1.xml"
            root = ET.fromstring(zf.read(member))
            data = root.find("Data")
            wl = np.array([float(x) for x in data.find("SR_WL").text.split()], dtype=float)
            bands: dict[str, dict[str, np.ndarray]] = {}
            for band_el in data.findall("Band"):
                name = band_el.get("name")
                curves = {
                    child.tag: np.array([float(x) for x in child.text.split()], dtype=float)
                    for child in list(band_el)
                }
                bands[name] = curves
            header = {child.tag: (child.text or "").strip() for child in root.find("header")}
            out[sat] = {"wavelength_nm": wl, "bands": bands, "header": header}
    return out


def main() -> None:
    if not XLSX.is_file() or not ZIP.is_file():
        raise SystemExit("Missing official source files in ./source/")

    v5 = parse_official_v5(XLSX)
    perdet = parse_per_detector(ZIP)

    metadata: dict = {
        "description": "Official ESA Sentinel-2 MSI spectral response functions for the 10 experiment bands",
        "source": {
            "average_srf": {
                "file": XLSX.name,
                "sha256": sha256(XLSX),
                "document": "COPE-GSEG-EOPG-TN-15-0007 [S2-SRF]",
                "version": "5.0",
                "date_in_workbook": 46238,
            },
            "per_detector_isrf": {
                "file": ZIP.name,
                "sha256": sha256(ZIP),
                "creator": "OPT-MPC",
                "file_version": "001",
            },
        },
        "processing": {
            "grid": [WL_MIN, WL_MAX],
            "band_order": list(BANDS),
            "response_units": "dimensionless, peak-normalized in official file",
            "wavelength_units": "nm",
        },
        "files": {},
        "validation": {},
    }

    for sat in SATELLITES:
        bands = v5[sat]
        wl_full = bands[BANDS[0]][0]
        mask = (wl_full >= WL_MIN) & (wl_full <= WL_MAX)
        wl = wl_full[mask]
        csv_name = f"srf_v5_{sat.lower()}_msi.csv"
        lines = ["band,wavelength_nm,response"]
        for band in BANDS:
            resp = bands[band][1][mask]
            lines.extend(f"{band},{w:.0f},{r:.10g}" for w, r in zip(wl, resp))
        csv_path = HERE / csv_name
        csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        metadata["files"][csv_name] = {"sha256": sha256(csv_path), "bytes": csv_path.stat().st_size}

        # Per-detector arrays -> compact NPZ
        pd = perdet[sat]
        pd_wl = pd["wavelength_nm"]
        pd_mask = (pd_wl >= WL_MIN) & (pd_wl <= WL_MAX)
        arrays: dict[str, np.ndarray] = {"wavelength_nm": pd_wl[pd_mask].astype(np.float32)}
        for band in BANDS:
            curves = pd["bands"][band]
            det_keys = sorted(k for k in curves if not k.endswith("_AV"))
            stacked = np.vstack([curves[k][pd_mask] for k in det_keys]).astype(np.float32)
            arrays[f"{band}_detectors"] = stacked
            av_key = [k for k in curves if k.endswith("_AV")][0]
            arrays[f"{band}_avg"] = curves[av_key][pd_mask].astype(np.float32)
        npz_path = HERE / f"isrf_per_detector_{sat.lower()}_v1.npz"
        np.savez_compressed(npz_path, **arrays)
        metadata["files"][npz_path.name] = {"sha256": sha256(npz_path), "bytes": npz_path.stat().st_size}

        # Validation: xlsx AV vs XML AV
        diffs = []
        for band in BANDS:
            av_key = [k for k in pd["bands"][band] if k.endswith("_AV")][0]
            av_xml = pd["bands"][band][av_key][pd_mask]
            av_xlsx = bands[band][1][mask]
            diffs.append(float(np.max(np.abs(av_xml - av_xlsx))))
        metadata["validation"][sat] = {
            "max_abs_diff_xlsx_vs_xml_AV": max(diffs),
            "per_detector_curves": {
                band: int(arrays[f"{band}_detectors"].shape[0]) for band in BANDS
            },
        }

    (HERE / "metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("wrote:", ", ".join(metadata["files"]))
    print("validation:", json.dumps(metadata["validation"], indent=2)[:1200])


if __name__ == "__main__":
    main()
