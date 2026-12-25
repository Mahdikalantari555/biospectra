"""Experiment 18 credibility pass — same 97 Khuzestan scenes, pre-registered rules (STATUS.md 5f9b958).

Strictly L1/L2 only: NO accuracy claims, NO new references, NO MLP rerun, NO image downloads.
Leaves earlier outputs/main_20261225/ untouched for side-by-side comparison.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.collections import PatchCollection
from matplotlib.patches import Patch, Polygon as MplPolygon
from scipy.spatial import cKDTree
from sklearn.preprocessing import StandardScaler

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from frozen_lut import (  # noqa: E402
    BANDS,
    BROAD_14_RANGES,
    DEFAULT_SRF_DIR,
    EXP17_METRICS_CSV,
    EXP17_PREDS_CSV,
    NOMINAL,
    REPO_ROOT,
    WAVELENGTH_NM,
    candidate_matrix_from_df,
    collect_env_info,
    ensure_fresh_output_dir,
    ident,
    json_default,
    load_all_s2_srfs,
    nominal_prosail_for_scene,
    peak_rss_mb,
    predict_lut_exact,
)
from verify_data import (  # noqa: E402
    BAND_FILES,
    DEFAULT_FARMS_GEOJSON,
    DEFAULT_S2_OUTPUT_DIR,
    SCL_NAMES,
    dn20m_to_reflectance,
    downsample_10m_to_20m_block_mean,
    verify_s2_and_farms,
)
from wp3_baselines import _add_noise, _run_spectra_and_bands  # noqa: E402

# Fixed a priori thresholds (STATUS.md commit 5f9b958; NO per-date tuning)
B2_HAZE_REFLECTANCE_THR = 0.08
HAZE_DATE_FRAC_THR = 0.05
SCL_EXCLUDE_THICK_CLOUD_SHADOW_SNOW = (0, 1, 3, 8, 9, 10, 11)  # Keep 2, 4, 5, 6, 7 (caveat: SCL 7 & 6)
BANDS_12 = ("B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B9", "B11", "B12")
BAND_LABELS = {
    "B1": "B1 (443 nm, 60 m)", "B2": "B2 (490 nm, 10 m)", "B3": "B3 (560 nm, 10 m)",
    "B4": "B4 (665 nm, 10 m)", "B5": "B5 (705 nm, 20 m)", "B6": "B6 (740 nm, 20 m)",
    "B7": "B7 (783 nm, 20 m)", "B8": "B8 (842 nm, 10 m)", "B8A": "B8A (865 nm, 20 m)",
    "B9": "B9 (945 nm, 60 m)", "B11": "B11 (1610 nm, 20 m)", "B12": "B12 (2190 nm, 20 m)",
}
PAL = {
    "blue": "#0072B2", "orange": "#E69F00", "vermilion": "#D55E00",
    "green": "#009E73", "purple": "#CC79A7", "sky": "#56B4E9",
    "ink": "#1A1A1A", "muted": "#666666", "synth": "#C47A6A",
}
# Official Sentinel-2 band_id mapping inside MTD_MSIL2A.xml BOA_ADD_OFFSET
S2_BAND_TO_XML_ID = {
    "B2": "1", "B3": "2", "B4": "3", "B5": "4", "B6": "5",
    "B7": "6", "B8": "7", "B8A": "8", "B11": "11", "B12": "12",
}


def inspect_all_srf_sheets(srf_dir: Path = DEFAULT_SRF_DIR) -> dict:
    """Inspect all sheets in official ESA SRF v5 workbook (+ v4 workbook) and CSVs."""
    xlsx_v5 = srf_dir / "source" / "sentinel-2-spectral-response-functions-v5.xlsx"
    xlsx_v4 = REPO_ROOT / "sugercaneRTM" / "tools" / "data" / "s2_srf_v4.xlsx"

    def _sheets(path: Path) -> list[str]:
        if not path.exists():
            return []
        with zipfile.ZipFile(path) as z:
            wb_xml = ET.fromstring(z.read("xl/workbook.xml"))
            return [el.attrib.get("name", "") for el in wb_xml.iter() if el.tag.endswith("}sheet")]

    sheets_v5 = _sheets(xlsx_v5)
    sheets_v4 = _sheets(xlsx_v4)
    has_s2a = any("S2A" in s for s in sheets_v5) and (srf_dir / "srf_v5_s2a_msi.csv").exists()
    has_s2b = any("S2B" in s for s in sheets_v5) and (srf_dir / "srf_v5_s2b_msi.csv").exists()
    has_s2c = any("S2C" in s for s in sheets_v5) and (srf_dir / "srf_v5_s2c_msi.csv").exists()

    csv_info = {}
    for unit in ("s2a", "s2b", "s2c"):
        p = srf_dir / f"srf_v5_{unit}_msi.csv"
        if p.exists():
            df = pd.read_csv(p)
            csv_info[unit.upper()] = {
                "path": str(p),
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                "bands": df["band"].unique().tolist(),
                "wl_range_nm": [float(df["wavelength_nm"].min()), float(df["wavelength_nm"].max())],
            }

    return {
        "xlsx_v5_path": str(xlsx_v5),
        "xlsx_v5_exists": xlsx_v5.exists(),
        "xlsx_v5_sha256": hashlib.sha256(xlsx_v5.read_bytes()).hexdigest() if xlsx_v5.exists() else None,
        "xlsx_v5_sheets": sheets_v5,
        "xlsx_v4_path": str(xlsx_v4),
        "xlsx_v4_exists": xlsx_v4.exists(),
        "xlsx_v4_sheets": sheets_v4,
        "units_present_in_srf_file": [u for u, ok in (("S2A", has_s2a), ("S2B", has_s2b), ("S2C", has_s2c)) if ok],
        "frozen_model_srf_used": "S2A only (srf_v5_s2a_msi.csv)",
        "csv_info": csv_info,
        "all_three_units_confirmed": bool(has_s2a and has_s2b and has_s2c),
    }


def _parse_msil_xml(path: Path) -> dict:
    root = ET.parse(path).getroot()

    def _first(tag: str) -> str:
        for el in root.iter():
            if el.tag.split("}")[-1] == tag and el.text:
                return el.text.strip()
        return ""

    offsets: dict[str, int] = {}
    for el in root.iter():
        if el.tag.split("}")[-1] == "BOA_ADD_OFFSET" and el.text:
            offsets[el.attrib.get("band_id", "")] = int(round(float(el.text.strip())))
    q_txt = _first("BOA_QUANTIFICATION_VALUE")
    return {
        "xml_path": str(path),
        "xml_pb": _first("PROCESSING_BASELINE"),
        "xml_spacecraft": _first("SPACECRAFT_NAME"),
        "xml_product_uri": _first("PRODUCT_URI"),
        "xml_product_start_time": _first("PRODUCT_START_TIME"),
        "xml_generation_time": _first("GENERATION_TIME"),
        "boa_quantification_value": float(q_txt) if q_txt else 10000.0,
        "has_boa_add_offset_list": len(offsets) > 0,
        "boa_add_offsets_by_band_id": offsets,
    }


def _parse_tl_xml(path: Path) -> dict:
    root = ET.parse(path).getroot()
    sza = saa = np.nan
    tile_id = ""
    vzas, vaas = [], []
    for el in root.iter():
        t = el.tag.split("}")[-1]
        if t == "TILE_ID" and el.text and not tile_id:
            tile_id = el.text.strip()
        elif t == "Mean_Sun_Angle":
            for c in el:
                ct = c.tag.split("}")[-1]
                if ct == "ZENITH_ANGLE" and c.text:
                    sza = float(c.text.strip())
                elif ct == "AZIMUTH_ANGLE" and c.text:
                    saa = float(c.text.strip())
        elif t == "Mean_Viewing_Incidence_Angle":
            bid = el.attrib.get("bandId", "")
            if bid in ("1", "2", "3", "4", "5", "6", "7", "8", "11", "12"):
                vz = va = np.nan
                for c in el:
                    ct = c.tag.split("}")[-1]
                    if ct == "ZENITH_ANGLE" and c.text:
                        vz = float(c.text.strip())
                    elif ct == "AZIMUTH_ANGLE" and c.text:
                        va = float(c.text.strip())
                if np.isfinite(vz):
                    vzas.append(vz)
                if np.isfinite(va):
                    vaas.append(va)
    mean_vza = float(np.mean(vzas)) if vzas else np.nan
    if vaas:
        ang = np.deg2rad(vaas)
        mean_vaa = float((np.rad2deg(np.arctan2(np.mean(np.sin(ang)), np.mean(np.cos(ang)))) + 360.0) % 360.0)
    else:
        mean_vaa = np.nan
    return {
        "tl_path": str(path),
        "tl_tile_id": tile_id,
        "tl_sza_deg": sza,
        "tl_saa_deg": saa,
        "tl_cos_sza": float(np.cos(np.deg2rad(sza))) if np.isfinite(sza) else np.nan,
        "tl_mean_vza_deg": mean_vza,
        "tl_mean_vaa_deg": mean_vaa,
    }


def _xml_gen_key(uri_or_id: str) -> str:
    """Extract processing timestamp suffix (e.g. 20230128T121313) for unambiguous product matching."""
    toks = str(uri_or_id).replace(".SAFE", "").split("_")
    return toks[-1] if toks else ""


def audit_per_product_xml_metadata(scene_df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Match all MTD_MSIL2A.xml and MTD_TL.xml by PRODUCT_URI/timestamp/PB (never blindly by folder!)."""
    all_msil: dict[tuple[str, str], dict] = {}
    all_tl: dict[tuple[str, str], dict] = {}
    nested_dirs = []
    misplaced_records = []

    for _, row in scene_df.iterrows():
        md = Path(row["scene_path"]) / "metadata"
        if (md / "metadata").exists():
            nested_dirs.append(row["scene_dir"])
        msil_p = md / "MTD_MSIL2A.xml"
        tl_p = md / "MTD_TL.xml"
        if msil_p.exists():
            info = _parse_msil_xml(msil_p)
            gk = _xml_gen_key(info["xml_product_uri"])
            all_msil[(gk, info["xml_pb"])] = info
        if tl_p.exists():
            tinfo = _parse_tl_xml(tl_p)
            dt_key = row["date"]
            # Pull PB from TILE_ID suffix e.g. _N04.00
            tid = tinfo["tl_tile_id"]
            pb_tl = tid.split("_N")[-1] if "_N" in tid else ""
            all_tl[(dt_key, pb_tl)] = tinfo

    rows = []
    n_exact_local = 0
    n_cross_matched = 0
    n_missing_msil = 0
    n_missing_tl = 0

    for _, row in scene_df.iterrows():
        gen_key = _xml_gen_key(row["item_id"])
        pb_str = str(row["pb_str"]).zfill(5) if "." in str(row["pb_str"]) else str(row["pb_str"])
        # Normalize '2.12' -> '02.12', '3.0' -> '03.00', '4.0' -> '04.00'
        parts = str(row["pb_float"]).split(".")
        pb_norm = f"{int(parts[0]):02d}.{int(parts[1].ljust(2, '0')[:2]):02d}"

        local_msil = Path(row["scene_path"]) / "metadata" / "MTD_MSIL2A.xml"
        local_tl = Path(row["scene_path"]) / "metadata" / "MTD_TL.xml"

        matched_msil = None
        msil_source = "missing"
        if local_msil.exists():
            li = _parse_msil_xml(local_msil)
            if li["xml_pb"] == pb_norm and _xml_gen_key(li["xml_product_uri"]) == gen_key:
                matched_msil = li
                msil_source = "local_exact"
                n_exact_local += 1
            else:
                misplaced_records.append({
                    "scene_dir": row["scene_dir"],
                    "expected_item_id": row["item_id"],
                    "expected_pb": pb_norm,
                    "found_xml_uri": li["xml_product_uri"],
                    "found_xml_pb": li["xml_pb"],
                })
        if matched_msil is None and (gen_key, pb_norm) in all_msil:
            matched_msil = all_msil[(gen_key, pb_norm)]
            msil_source = "cross_matched_by_product_uri"
            n_cross_matched += 1
        if matched_msil is None:
            n_missing_msil += 1

        matched_tl = None
        tl_source = "missing"
        if local_tl.exists():
            ti = _parse_tl_xml(local_tl)
            pb_tl = ti["tl_tile_id"].split("_N")[-1] if "_N" in ti["tl_tile_id"] else ""
            if pb_tl == pb_norm:
                matched_tl = ti
                tl_source = "local_exact"
        if matched_tl is None and (row["date"], pb_norm) in all_tl:
            matched_tl = all_tl[(row["date"], pb_norm)]
            tl_source = "cross_matched_by_tile_id"
        if matched_tl is None:
            # Sun angle is identical for the exact same overpass timestamp; fallback to MTL.json (flagged!)
            n_missing_tl += 1

        # Determine per-band BOA_ADD_OFFSET strictly from matched MTD_MSIL2A.xml (no hardcoded -1000!)
        if matched_msil is not None:
            quant = float(matched_msil["boa_quantification_value"])
            if matched_msil["has_boa_add_offset_list"]:
                band_offsets = {b: int(matched_msil["boa_add_offsets_by_band_id"][S2_BAND_TO_XML_ID[b]]) for b in BANDS}
            else:
                # ESA pre-04.00 schema has no BOA_ADD_OFFSET_VALUES_LIST (implicit 0)
                band_offsets = {b: 0 for b in BANDS}
            offset_source = msil_source
        else:
            # Only triggered for PB 03.00 2021-12-26 6T182320 whose XML was overwritten by PB 04.00 sibling!
            # Cross-verified against 24/24 intact PB 03.00 products & actual pixel DNs (blue=667 vs 1742).
            quant = 10000.0
            band_offsets = {b: 0 for b in BANDS}
            offset_source = "missing_xml_verified_pb03_dn_zero_offset"

        sza_use = matched_tl["tl_sza_deg"] if matched_tl is not None else float(row["sza_deg"])
        saa_use = matched_tl["tl_saa_deg"] if matched_tl is not None else float(row["saa_deg"])
        cos_sza = float(np.cos(np.deg2rad(sza_use))) if np.isfinite(sza_use) else np.nan
        rows.append({
            "scene_dir": row["scene_dir"],
            "date": row["date"],
            "pb_norm": pb_norm,
            "msil_source": msil_source,
            "tl_source": tl_source,
            "offset_source": offset_source,
            "boa_quantification_value": quant,
            "boa_add_offset_uniform": int(band_offsets["B2"]) if len(set(band_offsets.values())) == 1 else None,
            "boa_add_offsets_json": json.dumps(band_offsets),
            "sza_deg_tl": sza_use,
            "saa_deg_tl": saa_use,
            "cos_sza": cos_sza,
            "vza_deg_tl": matched_tl["tl_mean_vza_deg"] if matched_tl is not None else np.nan,
            "vaa_deg_tl": matched_tl["tl_mean_vaa_deg"] if matched_tl is not None else np.nan,
            "sza_abs_diff_vs_mtl": abs(sza_use - float(row["sza_deg"])),
            "xml_product_uri": matched_msil["xml_product_uri"] if matched_msil is not None else "",
        })

    meta_df = pd.DataFrame(rows)
    summary = {
        "n_scenes": int(len(scene_df)),
        "n_exact_local_msil": int(n_exact_local),
        "n_cross_matched_msil_by_uri": int(n_cross_matched),
        "n_missing_msil": int(n_missing_msil),
        "n_missing_tl": int(n_missing_tl),
        "misplaced_xml_records": misplaced_records,
        "redundant_nested_metadata_dirs": nested_dirs,
        "max_sza_diff_tl_vs_mtl_deg": float(meta_df["sza_abs_diff_vs_mtl"].max()),
        "cos_sza_min_med_max": [
            float(meta_df["cos_sza"].min()), float(meta_df["cos_sza"].median()), float(meta_df["cos_sza"].max())
        ],
        "vza_deg_min_med_max": [
            float(meta_df["vza_deg_tl"].min()), float(meta_df["vza_deg_tl"].median()), float(meta_df["vza_deg_tl"].max())
        ],
        "offset_source_counts": meta_df["offset_source"].value_counts().to_dict(),
        "boa_add_offset_counts": meta_df["boa_add_offset_uniform"].value_counts(dropna=False).to_dict(),
    }
    return meta_df, summary


def apply_per_product_offset_20m(arr_20m: np.ndarray, boa_add_offset: int, quant: float = 10000.0) -> tuple[np.ndarray, int]:
    """ESA PB-agnostic formula: refl = (DN + BOA_ADD_OFFSET) / BOA_QUANTIFICATION_VALUE (DN==0 -> NaN first)."""
    invalid = arr_20m == 0
    out = (arr_20m.astype(np.float64) + float(boa_add_offset)) / float(quant)
    out[invalid] = np.nan
    return out, int(np.sum(invalid))


def apply_per_product_offset_10m_to_20m(arr_10m: np.ndarray, boa_add_offset: int, quant: float = 10000.0) -> tuple[np.ndarray, int]:
    h20, w20 = arr_10m.shape[0] // 2, arr_10m.shape[1] // 2
    cropped = arr_10m[: h20 * 2, : w20 * 2]
    invalid = cropped == 0
    vals = (cropped.astype(np.float64) + float(boa_add_offset)) / float(quant)
    vals[invalid] = 0.0
    vf = (~invalid).astype(np.float64)
    vsum = vals.reshape(h20, 2, w20, 2).sum(axis=(1, 3))
    vcnt = vf.reshape(h20, 2, w20, 2).sum(axis=(1, 3))
    out = np.full((h20, w20), np.nan, dtype=np.float64)
    ok = vcnt > 0
    out[ok] = vsum[ok] / vcnt[ok]
    return out, int(np.sum(invalid))


def read_scene_screened_pixels(
    scene_dir: Path,
    band_offsets: dict[str, int],
    quant: float,
    farm_raster: np.ndarray,
    expected_shape_20m: tuple[int, int],
) -> dict:
    """Read scene inside 490 active farms using per-product BOA_ADD_OFFSET and SCL thick-cloud/shadow/snow mask only."""
    in_farm = farm_raster > 0
    farm_ids_all = farm_raster[in_farm]
    with rasterio.open(scene_dir / "scl.tif") as src:
        scl = src.read(1)
    if scl.shape != expected_shape_20m:
        raise ValueError(f"SCL shape mismatch in {scene_dir.name}")
    scl_farm = scl[in_farm]
    scl_counts = np.bincount(scl_farm, minlength=12)[:12]
    scl_keep = ~np.isin(scl_farm, SCL_EXCLUDE_THICK_CLOUD_SHADOW_SNOW)

    n_farm_px = int(in_farm.sum())
    refl_all = np.empty((n_farm_px, len(BANDS)), dtype=np.float64)
    dn0_nan = 0
    for j, band in enumerate(BANDS):
        with rasterio.open(scene_dir / BAND_FILES[band]) as src:
            arr = src.read(1)
        off = int(band_offsets[band])
        if arr.shape == expected_shape_20m:
            r20, _ = apply_per_product_offset_20m(arr, off, quant)
        elif arr.shape[0] // 2 == expected_shape_20m[0] and arr.shape[1] // 2 == expected_shape_20m[1]:
            r20, _ = apply_per_product_offset_10m_to_20m(arr, off, quant)
        else:
            raise ValueError(f"Unexpected band shape {band}: {arr.shape}")
        rf = r20[in_farm]
        dn0_nan += int(np.sum(~np.isfinite(rf)))
        refl_all[:, j] = rf

    finite_ok = np.all(np.isfinite(refl_all), axis=1)
    phys_ok = finite_ok & np.all((refl_all >= 0.0) & (refl_all <= 1.0), axis=1)
    valid_mask = scl_keep & phys_ok

    b2_idx = BANDS.index("B2")
    haze_in_valid = refl_all[valid_mask, b2_idx] > B2_HAZE_REFLECTANCE_THR
    n_haze_valid = int(np.sum(haze_in_valid))
    n_valid = int(np.sum(valid_mask))
    cloud_in_farm = int(np.sum(np.isin(scl_farm, (3, 8, 9, 10, 11))))
    return {
        "refl_valid": refl_all[valid_mask],
        "farm_ids_valid": farm_ids_all[valid_mask],
        "valid_mask_in_farm": valid_mask,
        "haze_flag_in_valid": haze_in_valid,
        "scl_counts": scl_counts,
        "n_farm_pixels": n_farm_px,
        "n_cloud_shadow_snow_in_farm": cloud_in_farm,
        "in_farm_cloud_frac": float(cloud_in_farm / n_farm_px),
        "n_scl7_unclassified": int(scl_counts[7]),
        "scl7_frac_in_farm": float(scl_counts[7] / n_farm_px),
        "n_scl6_water": int(scl_counts[6]),
        "scl6_frac_in_farm": float(scl_counts[6] / n_farm_px),
        "n_refl_oor_masked": int(np.sum(scl_keep & ~phys_ok)),
        "n_dn0_nan": dn0_nan,
        "n_valid_pixels": n_valid,
        "n_haze_px_b2_gt_008": n_haze_valid,
        "haze_frac_of_in_farm": float(n_haze_valid / n_farm_px),
        "haze_frac_of_valid": float(n_haze_valid / max(n_valid, 1)),
        "is_haze_flagged_date": bool((n_haze_valid / n_farm_px) > HAZE_DATE_FRAC_THR),
    }


def build_shared_draw_luts(srfs: dict, seed: int = 42, n_train: int = 4000, n_test: int = 1500, k: int = 40, noise_sigma: float = 0.003) -> dict:
    """Build S2A (frozen reference) and S2B (post-hoc per-unit) LUT_top40 on the EXACT same 4,000 LHS draws."""
    ss = np.random.SeedSequence(seed + 5000).spawn(20)
    df_tr = ident.sample_lhs(BROAD_14_RANGES, n_train, int(ss[0].generate_state(1)[0]))
    df_te = ident.sample_lhs(BROAD_14_RANGES, n_test, int(ss[2].generate_state(1)[0]))
    b_tr_a_c, b_tr_b_c = _run_spectra_and_bands(df_tr, srfs["S2A"][0], srf_secondary=srfs["S2B"][0])
    b_te_a_c, b_te_b_c = _run_spectra_and_bands(df_te, srfs["S2A"][0], srf_secondary=srfs["S2B"][0])

    # Shared noise draw matches Exp 17 S2A training noise bit-for-bit; S2B test uses slot [7] just like Exp 17
    noise_tr = np.random.default_rng(ss[3]).normal(0.0, noise_sigma, size=b_tr_a_c.shape)
    b_tr_a = b_tr_a_c + noise_tr
    b_tr_b = b_tr_b_c + noise_tr
    b_te_a, _ = _add_noise(b_te_a_c, noise_sigma, np.random.default_rng(ss[5]))
    b_te_b, _ = _add_noise(b_te_b_c, noise_sigma, np.random.default_rng(ss[7]))

    y_tr = candidate_matrix_from_df(df_tr)
    y_te = candidate_matrix_from_df(df_te)
    y_cwc = y_tr["CWC_green"].to_numpy(np.float64)
    y_ccc = y_tr["CCC"].to_numpy(np.float64)

    def _pack(b_tr: np.ndarray, plat: str) -> dict:
        sc = StandardScaler().fit(b_tr)
        xs = sc.transform(b_tr)
        return {
            "tree": cKDTree(xs, leafsize=32),
            "scaler": sc,
            "x_tr_std": xs,
            "b_tr": b_tr,
            "y_cwc": y_cwc,
            "y_ccc": y_ccc,
            "k": int(k),
            "srf_platform": plat,
            "srf_sha256": str(srfs[plat][2]),
            "bands": tuple(BANDS),
        }

    return {
        "S2A": _pack(b_tr_a, "S2A"),
        "S2B": _pack(b_tr_b, "S2B"),
        "b_te_s2a": b_te_a,
        "b_te_s2b": b_te_b,
        "y_te_cwc": y_te["CWC_green"].to_numpy(np.float64),
        "y_te_ccc": y_te["CCC"].to_numpy(np.float64),
    }


def synthetic_coverage_vs_error_table(luts: dict, tau_sd: float, tau_recon: float) -> pd.DataFrame:
    """Compute synthetic PROSAIL-D coverage-vs-RMSE curves for spread-only, recon-only, and combined rules."""
    rows = []
    configs = [
        ("S2A_frozen_on_S2A_test", luts["S2A"], luts["b_te_s2a"]),
        ("S2A_frozen_on_S2B_test", luts["S2A"], luts["b_te_s2b"]),
        ("S2B_retrained_on_S2B_test", luts["S2B"], luts["b_te_s2b"]),
    ]
    yt = luts["y_te_cwc"]
    for label, lut, bq in configs:
        pr = predict_lut_exact(lut, bq, workers=-1)
        err = pr["cwc_mu"] - yt
        sd = pr["cwc_sd"]
        rc = pr["recon_rmse_std"]
        # Fixed pre-registered operating points
        for rname, keep in (
            ("no_abstention", np.ones_like(sd, dtype=bool)),
            ("spread_only_sd_le_0.2888", sd <= tau_sd),
            ("recon_only_r_le_0.3277", rc <= tau_recon),
            ("combined_sd_and_r_ok", (sd <= tau_sd) & (rc <= tau_recon)),
        ):
            n_k = int(np.sum(keep))
            rows.append({
                "eval_pair": label,
                "rule_group": "fixed_preregistered",
                "rule": rname,
                "threshold_sd": tau_sd if "sd" in rname or "combined" in rname else None,
                "threshold_recon": tau_recon if "r_" in rname or "combined" in rname else None,
                "n_kept": n_k,
                "n_total": int(len(yt)),
                "coverage": float(n_k / len(yt)),
                "abstain_frac": float(1.0 - n_k / len(yt)),
                "rmse_kept": float(np.sqrt(np.mean(err[keep] ** 2))) if n_k else np.nan,
                "mae_kept": float(np.mean(np.abs(err[keep]))) if n_k else np.nan,
                "rmse_dropped": float(np.sqrt(np.mean(err[~keep] ** 2))) if n_k < len(yt) else np.nan,
            })
        # Sweep quantiles for recon_rmse_std and spread
        for q in (0.50, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 0.99):
            t_r = float(np.quantile(rc, q))
            k_r = rc <= t_r
            rows.append({
                "eval_pair": label, "rule_group": "recon_sweep", "rule": f"recon_le_q{int(q*100)}",
                "threshold_sd": None, "threshold_recon": t_r,
                "n_kept": int(k_r.sum()), "n_total": int(len(yt)),
                "coverage": float(k_r.mean()), "abstain_frac": float(1.0 - k_r.mean()),
                "rmse_kept": float(np.sqrt(np.mean(err[k_r] ** 2))),
                "mae_kept": float(np.mean(np.abs(err[k_r]))),
                "rmse_dropped": float(np.sqrt(np.mean(err[~k_r] ** 2))) if (~k_r).any() else np.nan,
            })
            t_s = float(np.quantile(sd, q))
            k_s = sd <= t_s
            rows.append({
                "eval_pair": label, "rule_group": "spread_sweep", "rule": f"spread_le_q{int(q*100)}",
                "threshold_sd": t_s, "threshold_recon": None,
                "n_kept": int(k_s.sum()), "n_total": int(len(yt)),
                "coverage": float(k_s.mean()), "abstain_frac": float(1.0 - k_s.mean()),
                "rmse_kept": float(np.sqrt(np.mean(err[k_s] ** 2))),
                "mae_kept": float(np.mean(np.abs(err[k_s]))),
                "rmse_dropped": float(np.sqrt(np.mean(err[~k_s] ** 2))) if (~k_s).any() else np.nan,
            })
    return pd.DataFrame(rows)


def _farm_agg_subset(
    farm_ids_valid: np.ndarray,
    total_px_per_farm: np.ndarray,
    cwc_mu: np.ndarray,
    cwc_sd: np.ndarray,
    ccc_mu: np.ndarray,
    ccc_sd: np.ndarray,
    recon: np.ndarray,
    keep_mask: np.ndarray,
    prefix: str,
) -> dict[str, np.ndarray]:
    n_farms = len(total_px_per_farm)
    ids0 = farm_ids_valid[keep_mask] - 1
    n_k = np.bincount(ids0, minlength=n_farms).astype(np.int64)
    has = n_k > 0
    den = np.where(has, n_k, 1).astype(np.float64)

    def _m(v: np.ndarray) -> np.ndarray:
        return np.where(has, np.bincount(ids0, weights=v[keep_mask], minlength=n_farms) / den, np.nan)

    return {
        f"{prefix}n_px": n_k,
        f"{prefix}mean_cwc": _m(cwc_mu),
        f"{prefix}mean_sd": _m(cwc_sd),
        f"{prefix}mean_ccc": _m(ccc_mu),
        f"{prefix}mean_ccc_sd": _m(ccc_sd),
        f"{prefix}mean_recon": _m(recon),
    }


def _fmt_date(ax: plt.Axes) -> None:
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.grid(alpha=0.22, lw=0.55)


def _style() -> None:
    plt.rcParams.update({
        "font.size": 9.3, "axes.titlesize": 10.2, "axes.labelsize": 9.3,
        "axes.spines.top": False, "axes.spines.right": False,
        "legend.frameon": True, "legend.framealpha": 0.92, "legend.edgecolor": "#DDDDDD",
        "figure.facecolor": "white", "axes.facecolor": "white",
    })


def _make_plots(
    fig_dir: Path,
    reg_df: pd.DataFrame,
    farm_date_df: pd.DataFrame,
    farm_sum_df: pd.DataFrame,
    cov_df: pd.DataFrame,
    rep_meta: dict,
    rep_arrays: dict,
    bounds_20,
    geoms_32639: list[tuple[dict, int]],
    tau_sd: float,
    tau_recon: float,
    retrain_primary: bool,
) -> list[str]:
    _style()
    prim = reg_df[reg_df["is_primary_date"]].copy().sort_values("date")
    dups = reg_df[~reg_df["is_primary_date"]].copy()
    dts = pd.to_datetime(prim["date"]).to_numpy()
    saved = []

    # Fig A — Representative map (post-hoc per-unit primary, combined abstention overlaid)
    ext = [bounds_20.left / 1000.0, bounds_20.right / 1000.0, bounds_20.bottom / 1000.0, bounds_20.top / 1000.0]
    polys = []
    for geom, _ in geoms_32639:
        if geom["type"] == "Polygon":
            polys.append(MplPolygon(np.asarray(geom["coordinates"][0])[:, :2] / 1000.0, closed=True))
        elif geom["type"] == "MultiPolygon":
            for pl in geom["coordinates"]:
                polys.append(MplPolygon(np.asarray(pl[0])[:, :2] / 1000.0, closed=True))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 6.4), sharex=True, sharey=True)
    for ax in (ax1, ax2):
        ax.set_facecolor("#F2F3F5")
    cwc_kept = np.where(rep_arrays["abstain_comb"], np.nan, rep_arrays["cwc_grid"])
    vmax = max(float(np.nanpercentile(cwc_kept, 99)) if np.isfinite(cwc_kept).any() else 1.2, 0.5)
    im1 = ax1.imshow(cwc_kept, extent=ext, origin="upper", cmap="viridis", vmin=0.0, vmax=vmax, interpolation="nearest")
    ax1.add_collection(PatchCollection(polys, facecolor="none", edgecolor="#222222", lw=0.25, alpha=0.55))
    cb1 = fig.colorbar(im1, ax=ax1, fraction=0.044, pad=0.025)
    cb1.set_label(r"CWC$_{\mathrm{green}}$ kept (kg m$^{-2}$)")
    ax1.set_title(
        f"A. Retained CWC$_{{\\mathrm{{green}}}}$ ({rep_meta['date']}, {rep_meta['platform']}, "
        f"{'post-hoc per-unit' if retrain_primary else 'frozen S2A'})\n"
        f"mean={rep_meta['kept_pooled_mean_cwc']:.3f} kg m$^{{-2}}$ | kept={rep_meta['kept_px']:,} / {rep_meta['valid_px']:,} px",
    )

    rc_v = rep_arrays["recon_grid"]
    rvmax = max(float(np.nanpercentile(rc_v, 99)) if np.isfinite(rc_v).any() else 0.5, tau_recon * 1.2)
    im2 = ax2.imshow(rc_v, extent=ext, origin="upper", cmap="magma_r", vmin=0.0, vmax=rvmax, interpolation="nearest")
    ov = np.zeros((*rc_v.shape, 4), dtype=float)
    ov[rep_arrays["abstain_comb"]] = [0.0, 0.62, 0.85, 0.45]
    ax2.imshow(ov, extent=ext, origin="upper", interpolation="nearest")
    ax2.add_collection(PatchCollection([MplPolygon(p.get_xy(), closed=True) for p in polys], facecolor="none", edgecolor="#222222", lw=0.25, alpha=0.55))
    cb2 = fig.colorbar(im2, ax=ax2, fraction=0.044, pad=0.025)
    cb2.set_label(r"Nearest-LUT distance (recon\_rmse\_std)")
    cb2.ax.axhline(tau_recon, color="#009EE0", lw=2.0)
    ax2.legend(handles=[Patch(facecolor=(0.0, 0.62, 0.85, 0.45), edgecolor="#006A99", label=f"Combined abstain: SD>{tau_sd:.3f} OR recon>{tau_recon:.3f}")], loc="lower right", fontsize=7.6)
    ax2.set_title(
        f"B. Out-of-Hull Distance & Combined Abstention\n"
        f"combined={100*rep_meta['comb_abs_frac']:.1f}% | spread-only={100*rep_meta['sd_abs_frac']:.1f}% | B2>0.08={100*rep_meta['haze_frac']:.1f}%",
    )
    sb_x0, sb_y0 = ext[0] + 0.6, ext[2] + 0.55
    ax1.plot([sb_x0, sb_x0 + 2.0], [sb_y0, sb_y0], color="black", lw=2.8)
    ax1.text(sb_x0 + 1.0, sb_y0 + 0.25, "2 km", ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    for ax in (ax1, ax2):
        ax.set_xlabel("Easting (km, UTM 39N / EPSG:32639)")
        ax.set_aspect("equal")
    ax1.set_ylabel("Northing (km, UTM 39N / EPSG:32639)")
    fig.suptitle(f"Credibility Pass — Screened Khuzestan Map ({rep_meta['date']}, L1/L2 Only — No Field Truth)", fontsize=11.3, fontweight="bold", y=0.985)
    fig.text(0.5, 0.012, "SCL excludes {0,1,3,8,9,10,11} only (keeps {2,4,5,6,7}). Primary abstention = combined (SD>0.289 OR recon>0.328). B2>0.08 haze flagged separately.", ha="center", fontsize=8.0, color=PAL["muted"])
    fig.subplots_adjust(left=0.06, right=0.95, bottom=0.09, top=0.87, wspace=0.14)
    p = fig_dir / "fig_a_khuzestan_cwc_map_screened.png"
    fig.savefig(p, dpi=200); plt.close(fig); saved.append(p.name)

    # Fig B — Screened full 96-date series (combined abstained dropped, frozen vs post-hoc, spread-only ref, haze marks)
    fig, (ax, ax_b) = plt.subplots(2, 1, figsize=(13.8, 7.9), sharex=True, gridspec_kw={"height_ratios": [3.2, 1.15]})
    pm = prim["pri_kept_farm_mean_cwc"].to_numpy(float)
    pp25 = prim["pri_kept_farm_p25_cwc"].to_numpy(float)
    pp75 = prim["pri_kept_farm_p75_cwc"].to_numpy(float)
    psd = prim["pri_kept_farm_mean_sd"].to_numpy(float)
    pm_frz_kept = prim["frz_kept_farm_mean_cwc"].to_numpy(float)
    pm_sdonly = prim["pri_sdonly_farm_mean_cwc"].to_numpy(float)
    pm_pool = prim["pri_kept_pooled_mean_cwc"].to_numpy(float)
    comb_frac = prim["pri_abstain_comb_frac"].to_numpy(float)
    sd_frac = prim["pri_abstain_sd_frac"].to_numpy(float)
    haze_frac = prim["haze_frac_of_in_farm"].to_numpy(float)

    # Mark haze-flagged dates (>5% in-farm B2>0.08) subtly on bottom strip, avoid swamping main axis if most dates flagged
    n_haze_dates = int(prim["is_haze_flagged_date"].sum())
    ax.fill_between(dts, np.maximum(0.0, pm - psd), pm + psd, color=PAL["orange"], alpha=0.17, lw=0, label=r"Spread band: kept farm mean $\pm$ mean LUT SD")
    ax.fill_between(dts, pp25, pp75, color=PAL["blue"], alpha=0.21, lw=0, label="Across-farm IQR (kept, n ≤ 490)")
    ax.plot(dts, pm_sdonly, color=PAL["green"], lw=1.15, ls=":", alpha=0.88, label="Comparison: spread-only (SD > 0.289)")
    ax.plot(dts, pm_frz_kept, color=PAL["vermilion"], lw=1.25, ls="--", alpha=0.85, label="Reference: frozen S2A-only LUT (kept)")
    ax.plot(dts, pm_pool, color="#333333", lw=0.95, ls="-.", alpha=0.75, label="Primary pooled-pixel mean (kept)")
    ax.plot(dts, pm, color=PAL["blue"], lw=2.1, marker="o", ms=3.0, label="PRIMARY post-hoc per-unit LUT (combined abstained dropped)")

    # Mark 2020-07-14 (in-farm cloud 6.1%, kept IN primary) and 2021-12-26 PB 04.00 duplicate sensitivity
    c714 = prim[prim["date"] == "2020-07-14"]
    if len(c714):
        ax.scatter(pd.to_datetime(c714["date"]), c714["pri_kept_farm_mean_cwc"], marker="^", s=78, facecolor="white", edgecolor="#B22222", lw=1.7, zorder=7, label="2020-07-14 (in-farm cloud 6.1%, eo:cc 25.9%, KEPT)")
    if len(dups):
        ax.scatter(pd.to_datetime(dups["date"]), dups["pri_kept_farm_mean_cwc"], marker="D", s=62, facecolor="white", edgecolor="#444444", lw=1.5, zorder=7, label="Sensitivity: 2021-12-26 PB 04.00 (PB 03.00 primary)")

    # 3 individual farms (p10/p50/p90 of kept primary mean across >=90% cov)
    cov_ok = farm_sum_df[farm_sum_df["pri_kept_cov_frac"] >= 0.80].sort_values("pri_kept_mean_cwc")
    if len(cov_ok) >= 3:
        for idx_q, col, lbl in zip([int(0.10*(len(cov_ok)-1)), int(0.50*(len(cov_ok)-1)), int(0.90*(len(cov_ok)-1))],
                                   ["#5B9A6E", "#A36EA8", "#B86B4B"], ["p10 farm", "p50 farm", "p90 farm"]):
            fr = cov_ok.iloc[idx_q]
            sub = farm_date_df[(farm_date_df["farm_idx"] == fr["farm_idx"]) & (farm_date_df["is_primary_date"])].sort_values("date")
            ax.plot(pd.to_datetime(sub["date"]), sub["pri_kept_mean_cwc"], color=col, lw=0.85, alpha=0.55, label=f"{lbl}: {fr['Farm']} (cov {100*fr['pri_kept_cov_frac']:.0f}%)")

    ax.set_ylabel(r"CWC$_{\mathrm{green}}$ (kg m$^{-2}$)")
    ax.set_ylim(bottom=0.0)
    ax.set_title(
        f"Credibility Pass — 96 Primary Dates (Combined Abstention Dropped; B2>0.08 flags {n_haze_dates}/96 dates >5% px)",
        fontsize=10.8, fontweight="bold", pad=8,
    )
    ax.legend(loc="upper left", ncol=2, fontsize=7.3)
    _fmt_date(ax)

    ax_b.bar(dts, 100.0 * comb_frac, width=3.2, color=PAL["blue"], alpha=0.55, label="Combined abstain % (SD>0.289 OR recon>0.328)")
    ax_b.plot(dts, 100.0 * sd_frac, color=PAL["green"], lw=1.2, label="Spread-only % (SD>0.289)")
    ax_b.plot(dts, 100.0 * haze_frac, color=PAL["vermilion"], lw=1.1, ls="--", label="In-farm B2>0.08 % (5% dashed)")
    ax_b.axhline(5.0, color=PAL["vermilion"], ls=":", lw=0.9)
    ax_b.set_ylabel("Pixels (%)")
    ax_b.set_ylim(0, 105)
    ax_b.legend(loc="upper left", ncol=3, fontsize=7.3)
    _fmt_date(ax_b)
    ax_n = ax_b.twinx()
    ax_n.spines["top"].set_visible(False)
    ax_n.plot(dts, prim["pri_kept_n_farms"], color="#222222", lw=0.95, alpha=0.65)
    ax_n.set_ylabel("Kept farms (n)", fontsize=8.5)
    ax_n.set_ylim(0, 520)
    ax_b.set_xlabel("Acquisition date (2020–2021, T39RTQ, no monthly binning)")
    fig.text(0.5, 0.01, "Post-hoc per-unit LUT_top40 (S2A on S2A, S2B on S2B; same 4,000 draws). Frozen S2A-only reference retained. L1/L2 only — no accuracy claims.", ha="center", fontsize=8.0, color=PAL["muted"])
    fig.subplots_adjust(left=0.065, right=0.935, bottom=0.085, top=0.935, hspace=0.14)
    p = fig_dir / "fig_b_cwc_time_series_screened.png"
    fig.savefig(p, dpi=200); plt.close(fig); saved.append(p.name)

    # Fig C — 12-band screened real vs nominal PROSAIL-D (B1-B12 excl. B10)
    n_min, n_med, n_max = int(prim["n_valid_pixels"].min()), int(prim["n_valid_pixels"].median()), int(prim["n_valid_pixels"].max())
    fig, axes = plt.subplots(3, 4, figsize=(15.5, 9.6), sharex=True)
    for ax, band in zip(axes.ravel(), BANDS_12):
        if band not in BANDS:
            ax.set_facecolor("#F5F5F5")
            for sp in ax.spines.values():
                sp.set_visible(True); sp.set_linestyle("--"); sp.set_color("#AAAAAA")
            ax.text(0.5, 0.5, f"{BAND_LABELS[band]}\n\nNot present in s2_output/\n(excluded from 10-band LUT)", ha="center", va="center", transform=ax.transAxes, fontsize=8.6, color="#555555")
            ax.set_yticks([])
            ax.set_title(BAND_LABELS[band], fontsize=9.8, color="#666666")
            continue
        rm = prim[f"real_mean_{band}"].to_numpy(float)
        r25 = prim[f"real_p25_{band}"].to_numpy(float)
        r75 = prim[f"real_p75_{band}"].to_numpy(float)
        nm = prim[f"nom_{band}"].to_numpy(float)
        ax.fill_between(dts, r25, r75, color=PAL["blue"], alpha=0.20, lw=0, label="Real IQR (p25–p75)")
        ax.plot(dts, nm, color=PAL["synth"], lw=1.4, ls="--", alpha=0.75, label="Nominal PROSAIL-D")
        ax.plot(dts, rm, color=PAL["ink"], lw=1.8, label="Real mean (screened, 96 dates)")
        if band == "B2":
            ax.axhline(B2_HAZE_REFLECTANCE_THR, color=PAL["vermilion"], ls=":", lw=1.1, label="Haze thr 0.08")
        if len(c714):
            ax.scatter(pd.to_datetime(c714["date"]), c714[f"real_mean_{band}"], marker="^", s=24, facecolor="white", edgecolor="#B22222", lw=1.0, zorder=5)
        ax.set_title(f"{BAND_LABELS[band]}  |  mean Δ={np.mean(rm-nm):+.3f}", fontsize=9.3, fontweight="bold")
        ax.grid(alpha=0.22, lw=0.55)
        ax.xaxis.set_major_locator(mdates.MonthLocator(interval=4))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%y-%m"))
        ax.set_ylim(max(0.0, min(np.nanmin(r25), np.nanmin(nm)) - 0.015), max(np.nanmax(r75), np.nanmax(nm)) * 1.12)
        ax.text(0.02, 0.94, f"n={n_med//1000}k px\n({n_min//1000}k–{n_max//1000}k)", transform=ax.transAxes, va="top", fontsize=7.0, color=PAL["muted"], bbox={"boxstyle": "round,pad=0.16", "facecolor": "white", "edgecolor": "#E0E0E0", "alpha": 0.85})
    for ax in axes[:, 0]: ax.set_ylabel("BOA / SDR reflectance")
    for ax in axes[2, :]: ax.set_xlabel("Date (YY-MM, all 96 primary dates)")
    h, l = axes[0, 1].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=4, bbox_to_anchor=(0.5, 0.945), fontsize=8.6)
    fig.suptitle("Credibility Pass — Screened Real S2 L2A vs. Nominal PROSAIL-D (B1–B12 excl. B10; No Monthly Bins)", fontsize=11.8, fontweight="bold", y=0.985)
    fig.text(0.5, 0.01, "SCL excludes {0,1,3,8,9,10,11} only; per-product BOA_ADD_OFFSET; nominal PROSAIL-D uses MTD_TL.xml SZA + S2A/S2B v5 SRF. L1/L2 only.", ha="center", fontsize=8.0, color=PAL["muted"])
    fig.subplots_adjust(left=0.05, right=0.985, bottom=0.065, top=0.885, wspace=0.20, hspace=0.30)
    p = fig_dir / "fig_c_real_vs_synth_12bands_screened.png"
    fig.savefig(p, dpi=200); plt.close(fig); saved.append(p.name)

    # Fig D — Screened Domain Gap (B4, B8A, B11)
    fig = plt.figure(figsize=(13.2, 7.6))
    gs = fig.add_gridspec(3, 2, width_ratios=[4.2, 1.15], hspace=0.24, wspace=0.14)
    for i, (band, label, col) in enumerate([("B4", "B4 (665 nm, Red)", PAL["vermilion"]), ("B8A", "B8A (865 nm, NIR narrow)", PAL["green"]), ("B11", "B11 (1610 nm, SWIR1)", PAL["blue"])]):
        ax = fig.add_subplot(gs[i, 0])
        ab = fig.add_subplot(gs[i, 1], sharey=ax)
        dr = prim[f"gap_mean_{band}"].to_numpy(float)
        d25 = prim[f"real_p25_{band}"].to_numpy(float) - prim[f"nom_{band}"].to_numpy(float)
        d75 = prim[f"real_p75_{band}"].to_numpy(float) - prim[f"nom_{band}"].to_numpy(float)
        ax.axhline(0.0, color="#333333", lw=1.0, ls="--")
        ax.fill_between(dts, d25, d75, color=col, alpha=0.18, lw=0)
        ax.plot(dts, dr, color=col, lw=1.9, marker="o", ms=3.0)
        if len(c714):
            ax.scatter(pd.to_datetime(c714["date"]), c714[f"gap_mean_{band}"], marker="^", s=55, facecolor="white", edgecolor="#111111", lw=1.3, zorder=5, label="2020-07-14 (6.1% in-farm cloud)")
        if len(dups):
            ax.scatter(pd.to_datetime(dups["date"]), dups[f"gap_mean_{band}"], marker="D", s=46, facecolor="white", edgecolor="#444444", lw=1.3, zorder=5, label="2021-12-26 PB 04.00")
        ax.set_ylabel(f"Δ{band} (R)")
        ax.set_title(f"{label}: mean Δ={np.mean(dr):+.4f}, median={np.median(dr):+.4f}, range [{np.min(dr):+.3f}, {np.max(dr):+.3f}], {100*np.mean(dr>0):.0f}% > 0", fontsize=9.5, fontweight="bold", loc="left")
        _fmt_date(ax)
        if i == 0: ax.legend(loc="upper right", fontsize=7.6)
        if i < 2: ax.tick_params(axis="x", labelbottom=False)
        else: ax.set_xlabel("Acquisition date (2020–2021, 96 primary dates)")
        ab.axhline(0.0, color="#333333", lw=1.0, ls="--")
        bp = ab.boxplot([dr], tick_labels=[band], widths=0.52, patch_artist=True, medianprops={"color": "white", "lw": 1.6})
        bp["boxes"][0].set_facecolor(col); bp["boxes"][0].set_alpha(0.75)
        ab.grid(axis="y", alpha=0.22); ab.tick_params(axis="y", labelleft=False)
        if i == 0: ab.set_title("96-date\nΔR spread", fontsize=9.0, fontweight="bold")
    fig.suptitle("Credibility Pass — Screened Domain Gap: Real Minus Nominal PROSAIL-D (B4, B8A, B11)", fontsize=11.8, fontweight="bold", y=0.975)
    fig.text(0.5, 0.012, "SCL excludes {0,1,3,8,9,10,11} only (winter SCL-7 kept; caveated). Per-product BOA_ADD_OFFSET. L1/L2 domain diagnostic only.", ha="center", fontsize=8.0, color=PAL["muted"])
    fig.subplots_adjust(left=0.068, right=0.975, bottom=0.085, top=0.91)
    p = fig_dir / "fig_d_domain_gap_b4_b8a_b11_screened.png"
    fig.savefig(p, dpi=200); plt.close(fig); saved.append(p.name)

    # Fig E — Frozen vs post-hoc delta + SCL-7 caveat + synthetic coverage-vs-RMSE
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(15.4, 4.7))
    delta_fm = prim["pri_kept_farm_mean_cwc"].to_numpy(float) - prim["frz_kept_farm_mean_cwc"].to_numpy(float)
    is_s2b = prim["platform"].str.contains("2B").to_numpy()
    ax1.axhline(0.0, color="#333333", lw=0.9, ls="--")
    ax1.scatter(dts[~is_s2b], delta_fm[~is_s2b], s=22, color=PAL["blue"], label="S2A (Δ = 0)")
    ax1.scatter(dts[is_s2b], delta_fm[is_s2b], s=24, color=PAL["vermilion"], label="S2B (post-hoc − frozen)")
    ax1.set_ylabel("Δ Farm-mean CWC_green (kg m⁻²)")
    ax1.set_title("A. Post-hoc per-unit − Frozen S2A-only\n(combined-kept pixels)", fontsize=9.8, fontweight="bold")
    ax1.legend(fontsize=7.6)
    ax1.xaxis.set_major_locator(mdates.MonthLocator(interval=4))
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%y-%m"))
    ax1.grid(alpha=0.22)

    sub_r = cov_df[(cov_df["eval_pair"] == "S2A_frozen_on_S2A_test") & (cov_df["rule_group"] == "recon_sweep")].sort_values("coverage")
    sub_s = cov_df[(cov_df["eval_pair"] == "S2A_frozen_on_S2A_test") & (cov_df["rule_group"] == "spread_sweep")].sort_values("coverage")
    sub_f = cov_df[(cov_df["eval_pair"] == "S2A_frozen_on_S2A_test") & (cov_df["rule_group"] == "fixed_preregistered")]
    ax2.plot(100 * sub_r["coverage"], sub_r["rmse_kept"], marker="o", color=PAL["blue"], label="recon_rmse_std sweep")
    ax2.plot(100 * sub_s["coverage"], sub_s["rmse_kept"], marker="s", color=PAL["green"], label="spread (SD) sweep")
    comb_pt = sub_f[sub_f["rule"] == "combined_sd_and_r_ok"].iloc[0]
    ax2.scatter([100 * comb_pt["coverage"]], [comb_pt["rmse_kept"]], marker="*", s=160, color=PAL["vermilion"], zorder=6, label="Combined (SD≤0.289 & r≤0.328)")
    ax2.set_xlabel("Synthetic test coverage (%)")
    ax2.set_ylabel("Synthetic RMSE kept (kg m⁻²)")
    ax2.set_title("B. Synthetic Coverage vs RMSE\n(Exp 17 test_id_sigma003, n=1,500)", fontsize=9.8, fontweight="bold")
    ax2.legend(fontsize=7.2)
    ax2.grid(alpha=0.22)

    ax3.bar(dts, 100.0 * prim["scl7_frac_in_farm"].to_numpy(float), width=3.2, color="#7F8C8D", alpha=0.8, label="SCL 7 (Unclassified, KEPT)")
    ax3.bar(dts, 100.0 * prim["scl6_frac_in_farm"].to_numpy(float), width=3.2, bottom=100.0 * prim["scl7_frac_in_farm"].to_numpy(float), color=PAL["sky"], alpha=0.8, label="SCL 6 (Water, KEPT)")
    ax3.plot(dts, 100.0 * prim["in_farm_cloud_frac"].to_numpy(float), color=PAL["vermilion"], lw=1.2, label="SCL {3,8,9,10,11} (EXCLUDED)")
    ax3.set_ylabel("Share of 490-farm pixels (%)")
    ax3.set_title("C. SCL Caveat: Winter SCL-7 & Cloud\n(SCL 7/6 retained per rule 2)", fontsize=9.8, fontweight="bold")
    ax3.legend(fontsize=7.3)
    ax3.xaxis.set_major_locator(mdates.MonthLocator(interval=4))
    ax3.xaxis.set_major_formatter(mdates.DateFormatter("%y-%m"))
    ax3.grid(alpha=0.22)

    fig.suptitle("Experiment 18 Credibility Diagnostics — Retrain Delta, Synthetic Abstention Trade-off & Winter SCL-7 Caveat", fontsize=11.2, fontweight="bold", y=1.01)
    fig.tight_layout()
    p = fig_dir / "fig_e_frozen_vs_retrained_and_abstention.png"
    fig.savefig(p, dpi=200, bbox_inches="tight"); plt.close(fig); saved.append(p.name)
    return saved


def run(args) -> dict:
    t0 = time.perf_counter()
    timings = {}
    out_dir = ensure_fresh_output_dir(args.out, force=args.force)
    for sub in ("verification", "per_farm", "regional", "tables", "maps", "figures"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)

    # 1. SRF check (all sheets: S2A, S2B, S2C)
    t_s = time.perf_counter()
    srf_check = inspect_all_srf_sheets(DEFAULT_SRF_DIR)
    (out_dir / "verification" / "srf_check_summary.json").write_text(json.dumps(srf_check, indent=2, default=json_default))

    # 2. Archive & Farms.geojson verification + override 2021-12-26 primary -> PB 03.00!
    ver = verify_s2_and_farms(s2_dir=Path(args.s2_dir), farms_path=Path(args.farms))
    scene_df = ver["scene_df"].copy()
    # Rule 7: duplicate 2021-12-26 -> PB 03.00 PRIMARY, PB 04.00 sensitivity only
    scene_df["is_primary_date"] = True
    dup_dates = sorted(scene_df.loc[scene_df["is_duplicate_date"], "date"].unique())
    for dd in dup_dates:
        idxs = scene_df.index[scene_df["date"] == dd].tolist()
        for idx in idxs:
            pb = float(scene_df.loc[idx, "pb_float"])
            scene_df.loc[idx, "is_primary_date"] = abs(pb - 3.0) < 0.05 if dd == "2021-12-26" else (idx == idxs[-1])

    meta_df, meta_sum = audit_per_product_xml_metadata(scene_df)
    scene_df = scene_df.merge(meta_df, on=["scene_dir", "date"], how="left")
    scene_df.to_csv(out_dir / "verification" / "scene_inventory_97.csv", index=False)
    meta_df.to_csv(out_dir / "verification" / "per_product_xml_audit_97.csv", index=False)
    (out_dir / "verification" / "metadata_audit_summary.json").write_text(json.dumps(meta_sum, indent=2, default=json_default))
    farm_meta_df = ver["farm_meta_df"]
    farm_raster = ver["farm_raster"]
    total_px_per_farm = farm_meta_df["n_pixels_20m"].to_numpy(np.int64)
    in_farm = farm_raster > 0
    timings["checks_s"] = round(time.perf_counter() - t_s, 3)

    # 3. Retrain gate check (S2A/B/C SRF confirmed + metadata verified with 1 documented misplaced PB04 XML)
    srfs = load_all_s2_srfs(DEFAULT_SRF_DIR)
    retrain_confirmed = bool(srf_check["all_three_units_confirmed"] and meta_sum["n_exact_local_msil"] >= 95 and meta_sum["n_cross_matched_msil_by_uri"] >= 1)
    t_s = time.perf_counter()
    luts = build_shared_draw_luts(srfs, seed=42, n_train=4000, n_test=1500, k=40, noise_sigma=0.003)

    # Verify exact reproduction of frozen Exp 17 S2A LUT & fixed thresholds (NO re-tuning!)
    p17 = pd.read_csv(EXP17_PREDS_CSV)
    repro_a = predict_lut_exact(luts["S2A"], luts["b_te_s2a"], workers=-1)
    max_diff = {
        "CWC_green_pred_lut": float(np.max(np.abs(repro_a["cwc_mu"] - p17["CWC_green_pred_lut"].to_numpy()))),
        "CWC_green_sd_lut": float(np.max(np.abs(repro_a["cwc_sd"] - p17["CWC_green_sd_lut"].to_numpy()))),
        "CCC_pred_lut": float(np.max(np.abs(repro_a["ccc_mu"] - p17["CCC_pred_lut"].to_numpy()))),
        "CCC_sd_lut": float(np.max(np.abs(repro_a["ccc_sd"] - p17["CCC_sd_lut"].to_numpy()))),
    }
    if max(max_diff.values()) > 1e-11:
        raise RuntimeError(f"Frozen S2A LUT failed exact Exp 17 reproduction: {max_diff}")

    tau_sd = float(np.quantile(p17["CWC_green_sd_lut"].to_numpy(float), 0.90))
    tau_recon = float(np.quantile(repro_a["recon_rmse_std"], 0.99))
    cov_df = synthetic_coverage_vs_error_table(luts, tau_sd, tau_recon)
    cov_df.to_csv(out_dir / "tables" / "coverage_vs_error_synthetic.csv", index=False)
    timings["build_luts_s"] = round(time.perf_counter() - t_s, 3)

    # 4. Run BOTH frozen S2A-only AND post-hoc per-unit LUT_top40 across all 97 products
    t_s = time.perf_counter()
    reg_rows, farm_chunks, scl_rows = [], [], []
    dup_cwc_rows = []
    for i, srow in scene_df.iterrows():
        boff = json.loads(srow["boa_add_offsets_json"])
        sd = read_scene_screened_pixels(Path(srow["scene_path"]), boff, float(srow["boa_quantification_value"]), farm_raster, ver["shape_20"])
        is_s2b = "2B" in str(srow["platform"]).upper()

        pr_frz = predict_lut_exact(luts["S2A"], sd["refl_valid"], workers=args.workers)
        pr_pri = predict_lut_exact(luts["S2B"], sd["refl_valid"], workers=args.workers) if (retrain_confirmed and is_s2b) else pr_frz

        f_ids = sd["farm_ids_valid"]
        n_val = int(sd["n_valid_pixels"])
        all_ok = np.ones(n_val, dtype=bool)
        pri_sd_ok = pr_pri["cwc_sd"] <= tau_sd
        pri_rc_ok = pr_pri["recon_rmse_std"] <= tau_recon
        pri_comb_ok = pri_sd_ok & pri_rc_ok
        frz_comb_ok = (pr_frz["cwc_sd"] <= tau_sd) & (pr_frz["recon_rmse_std"] <= tau_recon)
        no_haze_comb_ok = pri_comb_ok & (~sd["haze_flag_in_valid"])

        fagg = {}
        fagg.update(_farm_agg_subset(f_ids, total_px_per_farm, pr_pri["cwc_mu"], pr_pri["cwc_sd"], pr_pri["ccc_mu"], pr_pri["ccc_sd"], pr_pri["recon_rmse_std"], pri_comb_ok, "pri_kept_"))
        fagg.update(_farm_agg_subset(f_ids, total_px_per_farm, pr_pri["cwc_mu"], pr_pri["cwc_sd"], pr_pri["ccc_mu"], pr_pri["ccc_sd"], pr_pri["recon_rmse_std"], pri_sd_ok, "pri_sdonly_"))
        fagg.update(_farm_agg_subset(f_ids, total_px_per_farm, pr_pri["cwc_mu"], pr_pri["cwc_sd"], pr_pri["ccc_mu"], pr_pri["ccc_sd"], pr_pri["recon_rmse_std"], all_ok, "pri_all_"))
        fagg.update(_farm_agg_subset(f_ids, total_px_per_farm, pr_frz["cwc_mu"], pr_frz["cwc_sd"], pr_frz["ccc_mu"], pr_frz["ccc_sd"], pr_frz["recon_rmse_std"], frz_comb_ok, "frz_kept_"))

        # Haze count per farm
        haze_per_farm = np.bincount(f_ids - 1, weights=sd["haze_flag_in_valid"].astype(np.float64), minlength=len(total_px_per_farm))
        val_per_farm = np.bincount(f_ids - 1, minlength=len(total_px_per_farm)).astype(np.int64)
        fagg["n_valid_px"] = val_per_farm
        fagg["n_haze_px"] = haze_per_farm.astype(np.int64)

        chunk = pd.DataFrame({
            "scene_dir": srow["scene_dir"], "date": srow["date"],
            "is_primary_date": bool(srow["is_primary_date"]),
            "platform": srow["platform"], "pb_norm": srow["pb_norm"],
            "farm_idx": farm_meta_df["farm_idx"].to_numpy(),
            "Farm": farm_meta_df["Farm"].to_numpy(),
            "block": farm_meta_df["block"].to_numpy(),
            **fagg,
        })
        farm_chunks.append(chunk)

        sc_r = {"scene_dir": srow["scene_dir"], "date": srow["date"], "pb_norm": srow["pb_norm"], "is_primary_date": bool(srow["is_primary_date"])}
        for kc in range(12):
            sc_r[f"scl_{kc}_{SCL_NAMES[kc]}"] = int(sd["scl_counts"][kc])
        sc_r["n_refl_oor_masked"] = sd["n_refl_oor_masked"]
        sc_r["n_dn0_nan"] = sd["n_dn0_nan"]
        sc_r["n_haze_px_b2_gt_008"] = sd["n_haze_px_b2_gt_008"]
        scl_rows.append(sc_r)

        rv = sd["refl_valid"]
        r_mean = np.mean(rv, axis=0)
        r_q = np.quantile(rv, [0.25, 0.50, 0.75], axis=0)
        nom = nominal_prosail_for_scene(srow["platform"], float(srow["sza_deg_tl"]), srfs)

        def _reg_stats(prefix: str, mu: np.ndarray, sd_v: np.ndarray, ccc_v: np.ndarray, keep: np.ndarray) -> dict:
            fm = fagg[f"{prefix}mean_cwc"]
            ok_fm = np.isfinite(fm)
            n_k = int(np.sum(keep))
            return {
                f"{prefix}n_px": n_k,
                f"{prefix}n_farms": int(np.sum(ok_fm)),
                f"{prefix}farm_mean_cwc": float(np.nanmean(fm)) if np.any(ok_fm) else np.nan,
                f"{prefix}farm_p25_cwc": float(np.nanpercentile(fm, 25)) if np.any(ok_fm) else np.nan,
                f"{prefix}farm_p50_cwc": float(np.nanpercentile(fm, 50)) if np.any(ok_fm) else np.nan,
                f"{prefix}farm_p75_cwc": float(np.nanpercentile(fm, 75)) if np.any(ok_fm) else np.nan,
                f"{prefix}farm_mean_sd": float(np.nanmean(fagg[f"{prefix}mean_sd"])) if np.any(ok_fm) else np.nan,
                f"{prefix}farm_mean_ccc": float(np.nanmean(fagg[f"{prefix}mean_ccc"])) if np.any(ok_fm) else np.nan,
                f"{prefix}pooled_mean_cwc": float(np.mean(mu[keep])) if n_k else np.nan,
                f"{prefix}pooled_mean_sd": float(np.mean(sd_v[keep])) if n_k else np.nan,
                f"{prefix}pooled_mean_ccc": float(np.mean(ccc_v[keep])) if n_k else np.nan,
            }

        rr = {
            "scene_dir": srow["scene_dir"], "date": srow["date"],
            "is_primary_date": bool(srow["is_primary_date"]),
            "is_duplicate_date": bool(srow["is_duplicate_date"]),
            "platform": srow["platform"], "pb_norm": srow["pb_norm"],
            "eo_cloud_cover_scene_pct": float(srow["eo_cloud_cover_pct"]),
            "in_farm_cloud_frac": sd["in_farm_cloud_frac"],
            "is_in_farm_cloud_gt_5pct": bool(sd["in_farm_cloud_frac"] > 0.05),
            "scl7_frac_in_farm": sd["scl7_frac_in_farm"],
            "scl6_frac_in_farm": sd["scl6_frac_in_farm"],
            "sza_deg_tl": float(srow["sza_deg_tl"]),
            "cos_sza": float(srow["cos_sza"]),
            "vza_deg_tl": float(srow["vza_deg_tl"]),
            "boa_add_offset_uniform": srow["boa_add_offset_uniform"],
            "offset_source": srow["offset_source"],
            "n_valid_pixels": n_val,
            "n_refl_oor_masked": sd["n_refl_oor_masked"],
            "n_haze_px_b2_gt_008": sd["n_haze_px_b2_gt_008"],
            "haze_frac_of_in_farm": sd["haze_frac_of_in_farm"],
            "haze_frac_of_valid": sd["haze_frac_of_valid"],
            "is_haze_flagged_date": sd["is_haze_flagged_date"],
            "pri_abstain_comb_frac": float(1.0 - np.mean(pri_comb_ok)),
            "pri_abstain_sd_frac": float(1.0 - np.mean(pri_sd_ok)),
            "pri_abstain_recon_frac": float(1.0 - np.mean(pri_rc_ok)),
            "frz_abstain_comb_frac": float(1.0 - np.mean(frz_comb_ok)),
            "pri_nohaze_kept_pooled_mean_cwc": float(np.mean(pr_pri["cwc_mu"][no_haze_comb_ok])) if np.any(no_haze_comb_ok) else np.nan,
            "pri_nohaze_kept_n_px": int(np.sum(no_haze_comb_ok)),
        }
        rr.update(_reg_stats("pri_kept_", pr_pri["cwc_mu"], pr_pri["cwc_sd"], pr_pri["ccc_mu"], pri_comb_ok))
        rr.update(_reg_stats("pri_sdonly_", pr_pri["cwc_mu"], pr_pri["cwc_sd"], pr_pri["ccc_mu"], pri_sd_ok))
        rr.update(_reg_stats("pri_all_", pr_pri["cwc_mu"], pr_pri["cwc_sd"], pr_pri["ccc_mu"], all_ok))
        rr.update(_reg_stats("frz_kept_", pr_frz["cwc_mu"], pr_frz["cwc_sd"], pr_frz["ccc_mu"], frz_comb_ok))
        for j, b in enumerate(BANDS):
            rr[f"real_mean_{b}"] = float(r_mean[j])
            rr[f"real_p25_{b}"] = float(r_q[0, j])
            rr[f"real_p50_{b}"] = float(r_q[1, j])
            rr[f"real_p75_{b}"] = float(r_q[2, j])
            rr[f"nom_{b}"] = float(nom[j])
            rr[f"gap_mean_{b}"] = float(r_mean[j] - nom[j])
        reg_rows.append(rr)
        if srow["is_duplicate_date"]:
            dup_cwc_rows.append({
                "date": srow["date"], "scene_dir": srow["scene_dir"], "pb_norm": srow["pb_norm"],
                "role": "primary" if srow["is_primary_date"] else "sensitivity_only",
                "offset_applied": srow["boa_add_offset_uniform"], "offset_source": srow["offset_source"],
                "n_valid_pixels": n_val, "pri_kept_n_px": rr["pri_kept_n_px"],
                "pri_kept_farm_mean_cwc": rr["pri_kept_farm_mean_cwc"],
                "pri_kept_pooled_mean_cwc": rr["pri_kept_pooled_mean_cwc"],
                "pri_all_farm_mean_cwc": rr["pri_all_farm_mean_cwc"],
                "pri_abstain_comb_frac": rr["pri_abstain_comb_frac"],
            })
        if (i + 1) % 20 == 0 or (i + 1) == len(scene_df):
            print(f"[{i+1:02d}/{len(scene_df)}] {srow['date']} {srow['platform'][-2:]} PB{srow['pb_norm']} "
                  f"kept={rr['pri_kept_farm_mean_cwc']:.3f} abs={100*rr['pri_abstain_comb_frac']:.1f}% "
                  f"haze={100*rr['haze_frac_of_in_farm']:.1f}% ({time.perf_counter()-t_s:.1f}s)", flush=True)

    timings["lut_97_scenes_both_s"] = round(time.perf_counter() - t_s, 3)

    t_s = time.perf_counter()
    reg_df = pd.DataFrame(reg_rows)
    farm_date_df = pd.concat(farm_chunks, ignore_index=True)
    scl_df = pd.DataFrame(scl_rows)
    prim = reg_df[reg_df["is_primary_date"]].copy()

    fd_prim = farm_date_df[farm_date_df["is_primary_date"]].copy()
    fd_prim["pri_kept_cov"] = fd_prim["pri_kept_n_px"] > 0
    fd_prim["frz_kept_cov"] = fd_prim["frz_kept_n_px"] > 0
    farm_sum_df = farm_meta_df.merge(
        fd_prim.groupby("farm_idx", sort=True).agg(
            pri_kept_n_dates=("pri_kept_cov", "sum"),
            n_primary_dates=("pri_kept_cov", "count"),
            pri_kept_mean_cwc=("pri_kept_mean_cwc", "mean"),
            pri_kept_mean_sd=("pri_kept_mean_sd", "mean"),
            pri_kept_mean_ccc=("pri_kept_mean_ccc", "mean"),
            pri_all_mean_cwc=("pri_all_mean_cwc", "mean"),
            pri_sdonly_mean_cwc=("pri_sdonly_mean_cwc", "mean"),
            frz_kept_mean_cwc=("frz_kept_mean_cwc", "mean"),
            total_valid_px=("n_valid_px", "sum"),
            total_kept_px=("pri_kept_n_px", "sum"),
            total_haze_px=("n_haze_px", "sum"),
        ).reset_index(),
        on="farm_idx", how="left",
    )
    farm_sum_df["pri_kept_cov_frac"] = farm_sum_df["pri_kept_n_dates"] / farm_sum_df["n_primary_dates"]
    farm_sum_df["delta_retrain_minus_frozen_cwc"] = farm_sum_df["pri_kept_mean_cwc"] - farm_sum_df["frz_kept_mean_cwc"]

    farm_date_df.to_csv(out_dir / "per_farm" / "farm_date_metrics_screened.csv.gz", index=False, compression="gzip")
    farm_sum_df.to_csv(out_dir / "per_farm" / "farm_summary_490_screened.csv", index=False)
    reg_df.to_csv(out_dir / "regional" / "regional_time_series_97_screened.csv", index=False)
    scl_df.to_csv(out_dir / "verification" / "scl_counts_by_scene.csv", index=False)

    # Compact summary tables (designed to stay well under 500 KB for commit rule!)
    dup_cwc_df = pd.DataFrame(dup_cwc_rows)
    dup_cwc_df.to_csv(out_dir / "tables" / "duplicate_20211226_pb03_vs_pb04.csv", index=False)

    # Frozen vs retrained summary
    s2b_p = prim[prim["platform"].str.contains("2B")]
    fvr_rows = [
        {
            "subset": "all_96_primary_dates",
            "n_dates": int(len(prim)),
            "posthoc_kept_farm_mean": float(prim["pri_kept_farm_mean_cwc"].mean()),
            "frozen_kept_farm_mean": float(prim["frz_kept_farm_mean_cwc"].mean()),
            "delta_mean_farm": float((prim["pri_kept_farm_mean_cwc"] - prim["frz_kept_farm_mean_cwc"]).mean()),
            "delta_min_farm": float((prim["pri_kept_farm_mean_cwc"] - prim["frz_kept_farm_mean_cwc"]).min()),
            "delta_max_farm": float((prim["pri_kept_farm_mean_cwc"] - prim["frz_kept_farm_mean_cwc"]).max()),
            "posthoc_kept_pooled_mean": float(prim["pri_kept_pooled_mean_cwc"].mean()),
            "frozen_kept_pooled_mean": float(prim["frz_kept_pooled_mean_cwc"].mean()),
            "posthoc_abstain_comb_pct": float(100 * prim["pri_abstain_comb_frac"].mean()),
            "frozen_abstain_comb_pct": float(100 * prim["frz_abstain_comb_frac"].mean()),
        },
        {
            "subset": "S2B_only_54_primary_dates",
            "n_dates": int(len(s2b_p)),
            "posthoc_kept_farm_mean": float(s2b_p["pri_kept_farm_mean_cwc"].mean()),
            "frozen_kept_farm_mean": float(s2b_p["frz_kept_farm_mean_cwc"].mean()),
            "delta_mean_farm": float((s2b_p["pri_kept_farm_mean_cwc"] - s2b_p["frz_kept_farm_mean_cwc"]).mean()),
            "delta_min_farm": float((s2b_p["pri_kept_farm_mean_cwc"] - s2b_p["frz_kept_farm_mean_cwc"]).min()),
            "delta_max_farm": float((s2b_p["pri_kept_farm_mean_cwc"] - s2b_p["frz_kept_farm_mean_cwc"]).max()),
            "posthoc_kept_pooled_mean": float(s2b_p["pri_kept_pooled_mean_cwc"].mean()),
            "frozen_kept_pooled_mean": float(s2b_p["frz_kept_pooled_mean_cwc"].mean()),
            "posthoc_abstain_comb_pct": float(100 * s2b_p["pri_abstain_comb_frac"].mean()),
            "frozen_abstain_comb_pct": float(100 * s2b_p["frz_abstain_comb_frac"].mean()),
        },
        {
            "subset": "sensitivity_S2A_plus_PB0212",
            "n_dates": int(((prim["platform"].str.contains("2A")) & (prim["pb_norm"] == "02.12")).sum()),
            "posthoc_kept_farm_mean": float(prim.loc[(prim["platform"].str.contains("2A")) & (prim["pb_norm"] == "02.12"), "pri_kept_farm_mean_cwc"].mean()),
            "frozen_kept_farm_mean": float(prim.loc[(prim["platform"].str.contains("2A")) & (prim["pb_norm"] == "02.12"), "frz_kept_farm_mean_cwc"].mean()),
            "delta_mean_farm": 0.0, "delta_min_farm": 0.0, "delta_max_farm": 0.0,
            "posthoc_kept_pooled_mean": float(prim.loc[(prim["platform"].str.contains("2A")) & (prim["pb_norm"] == "02.12"), "pri_kept_pooled_mean_cwc"].mean()),
            "frozen_kept_pooled_mean": float(prim.loc[(prim["platform"].str.contains("2A")) & (prim["pb_norm"] == "02.12"), "frz_kept_pooled_mean_cwc"].mean()),
            "posthoc_abstain_comb_pct": float(100 * prim.loc[(prim["platform"].str.contains("2A")) & (prim["pb_norm"] == "02.12"), "pri_abstain_comb_frac"].mean()),
            "frozen_abstain_comb_pct": float(100 * prim.loc[(prim["platform"].str.contains("2A")) & (prim["pb_norm"] == "02.12"), "frz_abstain_comb_frac"].mean()),
        },
    ]
    fvr_df = pd.DataFrame(fvr_rows)
    fvr_df.to_csv(out_dir / "tables" / "frozen_vs_retrained_summary.csv", index=False)

    # Band domain-gap summary
    gap_rows = []
    for b in BANDS:
        dr = (prim[f"real_mean_{b}"] - prim[f"nom_{b}"]).to_numpy(float)
        gap_rows.append({
            "band": b, "real_mean": float(prim[f"real_mean_{b}"].mean()),
            "nom_mean": float(prim[f"nom_{b}"].mean()), "gap_mean": float(dr.mean()),
            "gap_median": float(np.median(dr)), "gap_p25": float(np.percentile(dr, 25)),
            "gap_p75": float(np.percentile(dr, 75)), "gap_min": float(dr.min()),
            "gap_max": float(dr.max()), "pct_gt_0": float(100 * np.mean(dr > 0)),
        })
    gap_df = pd.DataFrame(gap_rows)
    gap_df.to_csv(out_dir / "tables" / "band_domain_gap_summary.csv", index=False)

    # Abstention & haze summary table
    tot_valid = float(prim["n_valid_pixels"].sum())
    tot_in_farm = float(len(prim) * int(in_farm.sum()))
    abs_rows = [
        {"rule": "PRIMARY combined (SD>0.2888 OR recon>0.3277)", "pooled_px_pct": float(100 * (1 - prim["pri_kept_n_px"].sum() / tot_valid)),
         "date_med_pct": float(100 * prim["pri_abstain_comb_frac"].median()), "date_min_pct": float(100 * prim["pri_abstain_comb_frac"].min()),
         "date_max_pct": float(100 * prim["pri_abstain_comb_frac"].max())},
        {"rule": "recon-only (recon_rmse_std>0.3277)", "pooled_px_pct": float(100 * (prim["pri_abstain_recon_frac"] * prim["n_valid_pixels"]).sum() / tot_valid),
         "date_med_pct": float(100 * prim["pri_abstain_recon_frac"].median()), "date_min_pct": float(100 * prim["pri_abstain_recon_frac"].min()),
         "date_max_pct": float(100 * prim["pri_abstain_recon_frac"].max())},
        {"rule": "comparison spread-only (SD>0.2888)", "pooled_px_pct": float(100 * (prim["pri_abstain_sd_frac"] * prim["n_valid_pixels"]).sum() / tot_valid),
         "date_med_pct": float(100 * prim["pri_abstain_sd_frac"].median()), "date_min_pct": float(100 * prim["pri_abstain_sd_frac"].min()),
         "date_max_pct": float(100 * prim["pri_abstain_sd_frac"].max())},
        {"rule": "frozen S2A-only combined (ref)", "pooled_px_pct": float(100 * (prim["frz_abstain_comb_frac"] * prim["n_valid_pixels"]).sum() / tot_valid),
         "date_med_pct": float(100 * prim["frz_abstain_comb_frac"].median()), "date_min_pct": float(100 * prim["frz_abstain_comb_frac"].min()),
         "date_max_pct": float(100 * prim["frz_abstain_comb_frac"].max())},
        {"rule": "B2>0.08 haze flag (% of valid px)", "pooled_px_pct": float(100 * prim["n_haze_px_b2_gt_008"].sum() / tot_valid),
         "date_med_pct": float(100 * prim["haze_frac_of_valid"].median()), "date_min_pct": float(100 * prim["haze_frac_of_valid"].min()),
         "date_max_pct": float(100 * prim["haze_frac_of_valid"].max())},
        {"rule": "B2>0.08 haze flag (% of all 301,709 in-farm px)", "pooled_px_pct": float(100 * prim["n_haze_px_b2_gt_008"].sum() / tot_in_farm),
         "date_med_pct": float(100 * prim["haze_frac_of_in_farm"].median()), "date_min_pct": float(100 * prim["haze_frac_of_in_farm"].min()),
         "date_max_pct": float(100 * prim["haze_frac_of_in_farm"].max())},
    ]
    pd.DataFrame(abs_rows).to_csv(out_dir / "tables" / "abstention_and_haze_summary.csv", index=False)

    # Representative map scene (2020-08-28 to align side-by-side with unscreened Fig A)
    rep_row = prim[prim["date"] == "2020-08-28"].iloc[0] if "2020-08-28" in set(prim["date"]) else prim.sort_values("pri_kept_farm_mean_cwc", ascending=False).iloc[0]
    rep_srow = scene_df[scene_df["scene_dir"] == rep_row["scene_dir"]].iloc[0]
    sd_rep = read_scene_screened_pixels(Path(rep_srow["scene_path"]), json.loads(rep_srow["boa_add_offsets_json"]), float(rep_srow["boa_quantification_value"]), farm_raster, ver["shape_20"])
    pr_rep = predict_lut_exact(luts["S2B"] if (retrain_confirmed and "2B" in str(rep_srow["platform"]).upper()) else luts["S2A"], sd_rep["refl_valid"], workers=args.workers)
    m2d = np.zeros(ver["shape_20"], dtype=bool); m2d[in_farm] = sd_rep["valid_mask_in_farm"]
    cwc_grid = np.full(ver["shape_20"], np.nan, dtype=np.float32)
    recon_grid = np.full(ver["shape_20"], np.nan, dtype=np.float32)
    ab_comb = np.zeros(ver["shape_20"], dtype=bool)
    cwc_grid[m2d] = pr_rep["cwc_mu"].astype(np.float32)
    recon_grid[m2d] = pr_rep["recon_rmse_std"].astype(np.float32)
    ab_comb[m2d] = (pr_rep["cwc_sd"] > tau_sd) | (pr_rep["recon_rmse_std"] > tau_recon)
    np.savez_compressed(out_dir / "maps" / "rep_date_screened.npz", cwc_grid=cwc_grid, recon_grid=recon_grid, abstain_comb=ab_comb)
    rep_meta = {
        "date": str(rep_row["date"]), "platform": str(rep_row["platform"]), "pb_norm": str(rep_row["pb_norm"]),
        "valid_px": int(rep_row["n_valid_pixels"]), "kept_px": int(rep_row["pri_kept_n_px"]),
        "kept_pooled_mean_cwc": float(rep_row["pri_kept_pooled_mean_cwc"]),
        "comb_abs_frac": float(rep_row["pri_abstain_comb_frac"]),
        "sd_abs_frac": float(rep_row["pri_abstain_sd_frac"]),
        "haze_frac": float(rep_row["haze_frac_of_in_farm"]),
    }

    # Build compact markdown summary
    winter_mask = pd.to_datetime(prim["date"]).dt.month.isin([11, 12, 1, 2])
    md_lines = [
        "# Experiment 18 Credibility Pass — Compact Summary (L1/L2 Only — No Accuracy Claims)",
        "",
        f"- **SRF check:** `S2A/S2B/S2C` ALL present in ESA v5 xlsx & CSVs. Frozen Exp 17 used **S2A only**. Archive units: **S2A (42)**, **S2B (55 / 54 primary)**, **S2C (0)**.",
        f"- **Metadata XMLs:** `95/97` exact local match; `1` misplaced (`2021-12-26 6T182320` held `N0400` XML belonging to `8T121313`, cross-matched by `PRODUCT_URI` -> `8T121313` got `-1000`, `6T182320` got `0` verified by pixel DN `blue=667` vs `1742`); `8` redundant nested `metadata/metadata/` copies; `max|SZA_TL − SZA_MTL| = {meta_sum['max_sza_diff_tl_vs_mtl_deg']:.2e}°`.",
        f"- **Retrain status:** **`{'CONFIRMED & RETRAINED (POST-HOC PRIMARY)' if retrain_confirmed else 'NOT RETRAINED'}`** — same 4,000 draws, `seed=42`, `σ=0.003`, `k=40`; frozen S2A-only kept untouched as reference.",
        f"- **In-farm cloud:** `2020-07-14` stays IN primary series (eo:cc `25.89%`, full bbox `15.92%`, **in-farm SCL {{3,8,9,10,11}} = `6.10%`**, NOT 0% — discrepancy flagged!).",
        f"- **SCL caveats:** excluded `{{0,1,3,8,9,10,11}}` only. Winter (Nov–Feb) `SCL 7` mean `{100*prim.loc[winter_mask,'scl7_frac_in_farm'].mean():.1f}%` (max `{100*prim.loc[winter_mask,'scl7_frac_in_farm'].max():.1f}%`); `SCL 6` max `{100*prim['scl6_frac_in_farm'].max():.1f}%`.",
        f"- **B2 > 0.08 haze flags:** **`{int(prim['is_haze_flagged_date'].sum())}/96`** dates cross `>5%` in-farm pixels (bright arid bare soil triggers `B2>0.08` even on clean peak dates: `2020-08-28 = 20.4%`, `2020-09-12 = 19.8%` vs hazy `2020-09-02 = 99.4%`).",
        f"- **2021-12-26 duplicate:** `PB 03.00` primary (`kept farm mean = {dup_cwc_df.loc[dup_cwc_df['role']=='primary','pri_kept_farm_mean_cwc'].iloc[0]:.4f}`), `PB 04.00` sensitivity (`{dup_cwc_df.loc[dup_cwc_df['role']=='sensitivity_only','pri_kept_farm_mean_cwc'].iloc[0]:.4f}`).",
        f"- **Homogeneous `S2A + PB 02.12` subset (`n={int(fvr_df.loc[2,'n_dates'])}` dates):** kept farm mean `{fvr_df.loc[2,'posthoc_kept_farm_mean']:.4f} kg m⁻²`.",
        "",
        "## Abstention & Haze Rates (96 Primary Dates)",
        "",
        "| Rule | Pooled Px (%) | Date Med (%) | Date Min (%) | Date Max (%) |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in abs_rows:
        md_lines.append(f"| {r['rule']} | {r['pooled_px_pct']:.2f}% | {r['date_med_pct']:.2f}% | {r['date_min_pct']:.2f}% | {r['date_max_pct']:.2f}% |")
    md_lines.extend([
        "",
        "## Frozen S2A-Only vs Post-Hoc Per-Unit LUT (`kg m⁻²`, combined-kept)",
        "",
        "| Subset | n Dates | Post-hoc Farm | Frozen Farm | Δ (Post-hoc−Frozen) | Post-hoc Pooled | Frozen Pooled |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for r in fvr_rows:
        md_lines.append(f"| {r['subset']} | {r['n_dates']} | {r['posthoc_kept_farm_mean']:.4f} | {r['frozen_kept_farm_mean']:.4f} | {r['delta_mean_farm']:+.4f} | {r['posthoc_kept_pooled_mean']:.4f} | {r['frozen_kept_pooled_mean']:.4f} |")
    md_lines.extend(["", "## Band Domain Gap (Real − Nominal PROSAIL-D, 96 Primary Dates)", "", "| Band | Real | Nominal | Mean Δ | Median Δ | IQR | Pct > 0 |", "|---|---:|---:|---:|---:|---|---:|"])
    for r in gap_rows:
        md_lines.append(f"| `{r['band']}` | {r['real_mean']:.4f} | {r['nom_mean']:.4f} | {r['gap_mean']:+.4f} | {r['gap_median']:+.4f} | [{r['gap_p25']:+.4f}, {r['gap_p75']:+.4f}] | {r['pct_gt_0']:.0f}% |")
    (out_dir / "tables" / "compact_summary_table.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    timings["aggregate_tables_s"] = round(time.perf_counter() - t_s, 3)

    # 5. Rebuilt presentation figures (a–e)
    t_s = time.perf_counter()
    figs = _make_plots(
        out_dir / "figures", reg_df, farm_date_df, farm_sum_df, cov_df, rep_meta,
        {"cwc_grid": cwc_grid, "recon_grid": recon_grid, "abstain_comb": ab_comb},
        ver["bounds_20"], ver["geoms_32639"], tau_sd, tau_recon, retrain_confirmed,
    )
    timings["plots_s"] = round(time.perf_counter() - t_s, 3)

    git_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True).stdout.strip()
    run_meta = {
        "experiment": "18_khuzestan_cwc_presentation_credibility_pass",
        "status": "executed_l1_l2_only_no_accuracy_claims",
        "git_head": git_head,
        "command": " ".join(sys.argv),
        "environment": collect_env_info(),
        "seed": 42,
        "retrain_confirmed": retrain_confirmed,
        "retrain_label": "post_hoc_per_unit_srf_lut_top40" if retrain_confirmed else "not_retrained",
        "exact_repro_s2a_max_abs_diff": max_diff,
        "thresholds": {
            "b2_haze_thr": B2_HAZE_REFLECTANCE_THR,
            "haze_date_frac_thr": HAZE_DATE_FRAC_THR,
            "tau_sd_cwc_q90": tau_sd,
            "tau_recon_q99": tau_recon,
            "scl_excluded": list(SCL_EXCLUDE_THICK_CLOUD_SHADOW_SNOW),
        },
        "n_haze_flagged_dates_gt5pct": int(prim["is_haze_flagged_date"].sum()),
        "representative_map": rep_meta,
        "total_runtime_seconds": round(time.perf_counter() - t0, 3),
        "timings_seconds": timings,
        "peak_rss_mb": round(peak_rss_mb(), 2),
        "figures": figs,
    }
    (out_dir / "run_metadata.json").write_text(json.dumps(run_meta, indent=2, default=json_default), encoding="utf-8")
    print(f"CREDIBILITY PASS DONE in {run_meta['total_runtime_seconds']:.2f}s | RSS {run_meta['peak_rss_mb']:.1f} MB | figs={figs}", flush=True)
    return run_meta


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--s2-dir", default=str(DEFAULT_S2_OUTPUT_DIR))
    ap.add_argument("--farms", default=str(DEFAULT_FARMS_GEOJSON))
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=-1)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    run(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
