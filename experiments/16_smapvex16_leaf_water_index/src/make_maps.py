"""Render SMAPVEX16 regional Sentinel-2 index maps (Experiment 16).

Reads the acquired stacks + manifest from data/map_windows, computes a selected
spectral index (default GVMI_B8A_B11 or the candidate spec from index search),
masks non-SCL 4/5 pixels, saves georeferenced index GeoTIFFs and PNG maps with
the clean leaf sample points overlaid.  Regional map values away from the
sample points are exploratory extrapolation and are labelled as such.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import TwoSlopeNorm
from rasterio.transform import Affine
from rasterio.warp import transform as warp_transform

BANDS = ("B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12")
DEFAULT_GVMI = {
    "name": "GVMI_B8A_B11",
    "type": "gvmi",
    "bands": ["B8A", "B11"],
    "formula": "((B8A + 0.1) - (B11 + 0.02)) / ((B8A + 0.1) + (B11 + 0.02))",
    "description": "GVMI (Ceccato et al. 2002) with published additive constants",
}
DISCLAIMER = "Exploratory regional extrapolation: index values outside SMAPVEX16 sample points are unvalidated"


# ----------------------------------------------------------------------------
# Index spec handling
# ----------------------------------------------------------------------------
def load_index_spec(spec_arg: str | None, root: Path) -> tuple[dict, str]:
    candidate = root / "experiments/16_smapvex16_leaf_water_index/outputs/index_search_20261223/candidate_index.json"
    if spec_arg is not None:
        p = Path(spec_arg)
        if not p.exists():
            raise FileNotFoundError(f"--index-spec path does not exist: {p}")
        return json.loads(p.read_text()), str(p)
    if candidate.exists():
        return json.loads(candidate.read_text()), str(candidate)
    return dict(DEFAULT_GVMI), "builtin_default_GVMI_B8A_B11"


def spec_bands(spec: dict) -> list[str]:
    b = spec.get("bands") or spec.get("requires_bands")
    typ = str(spec.get("type", "")).strip().lower()
    if typ == "expression":
        if not isinstance(b, list) or len(b) < 1:
            raise ValueError(f"Unsupported expression spec: cannot determine bands from {b!r}")
        bands = [str(x) for x in b]
    else:
        if not isinstance(b, list) or len(b) < 2:
            raise ValueError(f"Unsupported index spec: cannot determine two bands from {spec.get('bands')!r}")
        bands = [str(x) for x in b[:2]]
    for x in bands:
        if x not in BANDS:
            raise ValueError(f"Unsupported band {x!r} in index spec; allowed: {BANDS}")
    return bands


def compute_index(R: dict, spec: dict):
    """Generic spec interpreter for normalized_difference, ratio, gvmi, and expression."""
    typ = str(spec.get("type", "")).strip().lower()
    if typ == "expression":
        expr = spec.get("python_expression") or spec.get("expression")
        if not isinstance(expr, str) or not expr.strip():
            raise ValueError("Expression spec missing 'python_expression'")
        eps = 1e-6
        def _pdiv(x1, x2):
            with np.errstate(divide="ignore", invalid="ignore"):
                return np.where(np.abs(x2) > eps, x1 / x2, np.nan)
        ns = {
            "R": {k: np.asarray(v, dtype=np.float64) for k, v in R.items() if k in BANDS},
            "pdiv": _pdiv,
            "psqrt": lambda x: np.sqrt(np.abs(x) + eps),
            "plog": lambda x: np.log(np.abs(x) + eps),
            "sq": lambda x: np.clip(x, -1e3, 1e3) ** 2,
            "pabs": np.abs,
            "np": np,
            "__builtins__": {},
        }
        out = eval(expr, ns, {})  # noqa: S307
        out = np.asarray(out, dtype=np.float32)
        out[~np.isfinite(out)] = np.nan
        return out
    bands = spec_bands(spec)
    a = np.asarray(R[bands[0]], dtype=np.float64)
    b = np.asarray(R[bands[1]], dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        if typ in ("normalized_difference", "nd", "ndi", "ndmi", "ndii", "ndwi"):
            den = a + b
            out = np.where(np.abs(den) > 1e-6, (a - b) / den, np.nan)
        elif typ in ("ratio", "simple_ratio", "msi"):
            out = np.where(np.abs(b) > 1e-6, a / b, np.nan)
        elif typ == "gvmi":
            # published GVMI bands must be B8A / B11
            if bands != ["B8A", "B11"]:
                raise ValueError(f"GVMI requires bands ['B8A','B11']; spec gave {bands}")
            aa = a + 0.1
            bb = b + 0.02
            den = aa + bb
            out = np.where(np.abs(den) > 1e-6, (aa - bb) / den, np.nan)
        else:
            raise ValueError(
                f"Unsupported index spec type={typ!r}. Supported: normalized_difference, ratio, gvmi, expression. "
                f"Spec keys={sorted(spec.keys())}"
            )
    out = np.asarray(out, dtype=np.float32)
    out[~np.isfinite(out)] = np.nan
    return out


def index_name(spec: dict) -> str:
    if spec.get("name"):
        return str(spec["name"])
    return f"{spec.get('type')}_{'_'.join(spec_bands(spec))}"


def safe_name(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(s))


def calibration_from_spec(spec: dict):
    cal = spec.get("calibration")
    if isinstance(cal, dict):
        if "intercept" in cal and "slope" in cal:
            return float(cal["intercept"]), float(cal["slope"])
    if "calibration_intercept" in spec and "calibration_slope" in spec:
        return float(spec["calibration_intercept"]), float(spec["calibration_slope"])
    return None


# ----------------------------------------------------------------------------
# Data loading helpers
# ----------------------------------------------------------------------------
def scene_date_token(scene_id: str) -> str:
    # S2A_MSIL2A_YYYYMMDDTHHMMSS_...
    return str(scene_id).split("_")[2][:8]


def load_stack(path: Path, band_order: list[str] | None = None) -> tuple[dict, np.ndarray, dict]:
    with rasterio.open(path) as ds:
        desc = [d for d in ds.descriptions]
        n = ds.count
        arr = ds.read()
        arr = arr.astype(np.float32, copy=False)
        nodata = ds.nodata if ds.nodata is not None else -9999.0
        meta = {
            "crs": str(ds.crs), "transform": list(ds.transform)[:6],
            "width": ds.width, "height": ds.height, "nodata": nodata,
            "descriptions": desc, "tags": ds.tags(),
        }
    # map band names
    names = []
    if all(isinstance(d, str) and d for d in desc) and len(desc) == n:
        names = desc
    elif band_order and len(band_order) == n:
        names = list(band_order)
    else:
        names = list(BANDS) + ["SCL"]
    R = {}
    for i, nm in enumerate(names):
        band = arr[i]
        band[band == nodata] = np.nan
        band[~np.isfinite(band)] = np.nan
        R[nm] = band
    return R, arr, meta


def load_samples(windows_dir: Path, manifest: dict, root: Path) -> pd.DataFrame:
    p = windows_dir / "clean_samples.csv"
    if p.exists():
        df = pd.read_csv(p)
    else:
        csv_path = Path(manifest.get("input_csv", ""))
        if not csv_path.exists():
            raise FileNotFoundError("clean_samples.csv missing and input CSV not found")
        raw = pd.read_csv(csv_path)
        # crude fallback: if acquire module importable, reuse its cleaner
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import acquire_map_windows as acq
        df, _ = acq.load_clean_samples(csv_path)
    df["date_token"] = df["pc_scene_id"].astype(str).map(scene_date_token)
    df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")
    df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["PWC_AREA_kg_m2"] = pd.to_numeric(df["PWC_AREA_kg_m2"], errors="coerce")
    df["x_utm"], df["y_utm"] = warp_transform(
        "EPSG:4326", "EPSG:32614", df["longitude"].tolist(), df["latitude"].tolist())
    return df


def attach_sample_band_index(samples: pd.DataFrame, spec: dict, manifest: dict) -> pd.DataFrame:
    """Compute sample index/predicted value from F0 spectral columns if available."""
    out = samples.copy()
    out["sample_index"] = np.nan
    try:
        csv_path = Path(manifest.get("input_csv", ""))
        if not csv_path.exists():
            return out
        raw = pd.read_csv(csv_path)
        keep = [c for c in ["sample_id", "ground_date", *BANDS] if c in raw.columns]
        if not all(b in raw.columns for b in BANDS):
            return out
        raw = raw[keep].copy()
        raw["ground_date"] = pd.to_datetime(raw["ground_date"], errors="coerce").dt.date.astype("string")
        raw = raw.drop_duplicates(["sample_id", "ground_date"])
        out["ground_date"] = pd.to_datetime(out["ground_date"], errors="coerce").dt.date.astype("string")
        m = out.merge(raw, on=["sample_id", "ground_date"], how="left", suffixes=("", "_csv"))
        if len(m) != len(out):
            raise ValueError(f"sample merge changed row count {len(out)} -> {len(m)}")
        R = {b: pd.to_numeric(m[b + "_csv"] if b + "_csv" in m else m[b], errors="coerce").to_numpy(float) for b in BANDS}
        m["sample_index"] = compute_index(R, spec)
        out["sample_index"] = m["sample_index"].to_numpy(float)
    except Exception as exc:
        print(f"warning: could not compute sample-level index: {exc}", flush=True)
    cal = calibration_from_spec(spec)
    if cal is not None:
        intercept, slope = cal
        out["predicted_pwc_kg_m2"] = intercept + slope * out["sample_index"]
    else:
        out["predicted_pwc_kg_m2"] = np.nan
    return out


# ----------------------------------------------------------------------------
# Plotting helpers
# ----------------------------------------------------------------------------
def utm_axes(ax, meta: dict, xlim=None, ylim=None):
    t = meta["transform"]
    left, top = float(t[2]), float(t[5])
    w, h = meta["width"], meta["height"]
    res = float(t[0])
    right = left + w * res
    bottom = top - h * res
    ext = (left / 1000.0, right / 1000.0, bottom / 1000.0, top / 1000.0)
    ax.set_xlabel("UTM 14N easting (km)")
    ax.set_ylabel("UTM 14N northing (km)")
    ax.set_xlim(ext[0], ext[1])
    ax.set_ylim(ext[2], ext[3])
    ax.set_aspect("equal")
    return ext


def stack_extent(meta: dict):
    t = meta["transform"]
    left, top = float(t[2]), float(t[5])
    res = float(t[0])
    right = left + meta["width"] * res
    bottom = top - meta["height"] * res
    return (left / 1000.0, right / 1000.0, bottom / 1000.0, top / 1000.0)


def index_norm(vals: np.ndarray, typ: str, vmin=None, vmax=None):
    fin = vals[np.isfinite(vals)]
    if vmin is None:
        vmin = float(np.quantile(fin, 0.02)) if fin.size else -1.0
    if vmax is None:
        vmax = float(np.quantile(fin, 0.98)) if fin.size else 1.0
    if not np.isfinite(vmin) or not np.isfinite(vmax) or vmax <= vmin:
        vmin, vmax = -1.0, 1.0
    if typ in ("normalized_difference", "nd", "ndi", "ndmi", "ndii", "ndwi", "gvmi"):
        if vmin < 0 < vmax:
            return TwoSlopeNorm(vmin=vmin, vcenter=0.0, vmax=vmax), vmin, vmax
    return None, vmin, vmax


def save_index_raster(path: Path, index: np.ndarray, meta: dict, spec: dict,
                      cal: tuple[float, float] | None, date_token: str,
                      scene_ids: list[str]):
    arr = np.where(np.isfinite(index), index, -9999.0).astype(np.float32)
    profile = {
        "driver": "GTiff", "height": meta["height"], "width": meta["width"], "count": 1,
        "dtype": "float32", "crs": meta["crs"], "transform": Affine(*meta["transform"]),
        "nodata": -9999.0, "compress": "deflate", "predictor": 2,
        "tiled": True, "blockxsize": 256, "blockysize": 256, "BIGTIFF": "IF_SAFER",
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr, 1)
        dst.set_band_description(1, index_name(spec))
        dst.update_tags(
            index=index_name(spec), index_type=str(spec.get("type")),
            formula=str(spec.get("formula")), bands=",".join(spec_bands(spec)),
            acquisition_date=date_token, scenes=";".join(scene_ids),
            mask="SCL in {4,5}; finite index only", nodata_value="-9999",
            calibration=json.dumps({"intercept": cal[0], "slope": cal[1]}) if cal else "none",
            caveat=DISCLAIMER,
        )


def plot_date_map(path: Path, date_label: str, index: np.ndarray, meta: dict,
                  samples: pd.DataFrame, spec: dict, cal, date_meta: dict,
                  norm_info=None, dpi=140):
    typ = str(spec.get("type", "")).lower()
    iname = index_name(spec)
    ext = stack_extent(meta)
    fin = index[np.isfinite(index)]
    norm, vmin, vmax = index_norm(index, typ) if norm_info is None else norm_info
    cmap = plt.get_cmap("RdYlBu_r").copy()
    cmap.set_bad("#d9d9d9")
    n_samp = len(samples)
    have_cal = cal is not None and "predicted_pwc_kg_m2" in samples.columns

    if have_cal:
        pred_map = cal[0] + cal[1] * index
        pred_map[~np.isfinite(index)] = np.nan
        fig, axes = plt.subplots(1, 2, figsize=(15.5, 10.2), constrained_layout=True)
    else:
        fig, axes = plt.subplots(1, 1, figsize=(8.2, 11.0), constrained_layout=True)
        axes = [axes]

    # Panel 1: index map + observed PWC points
    ax = axes[0]
    im = ax.imshow(index, extent=ext, origin="upper",
                   cmap=cmap, norm=norm, vmin=None if norm else vmin,
                   vmax=None if norm else vmax, interpolation="nearest")
    utm_axes(ax, meta)
    cb = fig.colorbar(im, ax=ax, shrink=0.82, pad=0.02, fraction=0.046)
    cb.set_label(f"{iname} (dimensionless)")
    if n_samp:
        pts_ok = samples.dropna(subset=["x_utm", "y_utm", "PWC_AREA_kg_m2"])
        sc = ax.scatter(pts_ok["x_utm"] / 1000.0, pts_ok["y_utm"] / 1000.0,
                        c=pts_ok["PWC_AREA_kg_m2"], cmap="plasma",
                        vmin=0.0, vmax=float(max(0.05, np.nanpercentile(pts_ok["PWC_AREA_kg_m2"], 98))),
                        s=55, edgecolors="black", linewidths=0.7, zorder=5)
        cb2 = fig.colorbar(sc, ax=ax, shrink=0.55, pad=0.11, fraction=0.04, anchor=(0.0, 0.25))
        cb2.set_label("observed PWC_AREA (kg m$^{-2}$)")
    ax.set_title(f"{iname} — {date_label}\n"
                 f"Points (n={n_samp}) coloured by observed PWC_AREA; SCL 4/5 mask",
                 fontsize=11)
    ax.text(0.01, 0.01, DISCLAIMER, transform=ax.transAxes, fontsize=7.5,
            ha="left", va="bottom", color="black",
            bbox=dict(facecolor="white", alpha=0.72, edgecolor="none", pad=2))

    if have_cal:
        ax2 = axes[1]
        pf = pred_map[np.isfinite(pred_map)]
        pvmin, pvmax = (float(np.quantile(pf, 0.02)), float(np.quantile(pf, 0.98))) if pf.size else (0.0, 2.0)
        if pvmax <= pvmin:
            pvmin, pvmax = 0.0, max(1.0, pvmax)
        cmap2 = plt.get_cmap("YlGnBu").copy()
        cmap2.set_bad("#d9d9d9")
        im2 = ax2.imshow(pred_map, extent=ext, origin="upper", cmap=cmap2,
                         vmin=pvmin, vmax=pvmax, interpolation="nearest")
        utm_axes(ax2, meta)
        cb3 = fig.colorbar(im2, ax=ax2, shrink=0.82, pad=0.02, fraction=0.046)
        cb3.set_label("calibrated PWC_AREA (kg m$^{-2}$)")
        if n_samp:
            pts_ok = samples.dropna(subset=["x_utm", "y_utm", "predicted_pwc_kg_m2"])
            if len(pts_ok):
                sc2 = ax2.scatter(pts_ok["x_utm"] / 1000.0, pts_ok["y_utm"] / 1000.0,
                                  c=pts_ok["predicted_pwc_kg_m2"], cmap="plasma",
                                  vmin=0.0, vmax=float(max(0.05, np.nanpercentile(pts_ok["predicted_pwc_kg_m2"], 98))),
                                  s=55, edgecolors="black", linewidths=0.7, zorder=5)
                cb4 = fig.colorbar(sc2, ax=ax2, shrink=0.55, pad=0.11, fraction=0.04, anchor=(0.0, 0.25))
                cb4.set_label("predicted PWC_AREA at sample (kg m$^{-2}$)")
            else:
                ax2.scatter([], [])
        ax2.set_title(f"Linear calibration: PWC = {cal[0]:.4f} + {cal[1]:.4f} × {iname}\n"
                      f"Points (n={n_samp}) coloured by predicted value (spec calibration)",
                      fontsize=11)
        ax2.text(0.01, 0.01, DISCLAIMER, transform=ax2.transAxes, fontsize=7.5,
                 ha="left", va="bottom", color="black",
                 bbox=dict(facecolor="white", alpha=0.72, edgecolor="none", pad=2))

    # Footer with provenance / cloud info
    scenes = date_meta.get("items", [])
    scene_txt = "; ".join(f"{it['scene_id']} (PB {it.get('processing_baseline')}, cloud {it.get('cloud_cover')}%)"
                          for it in scenes)
    clear_of_cov = date_meta.get("scl_clear_fraction_of_covered")
    cov = date_meta.get("coverage_fraction")
    foot = (f"Scene: {scene_txt}\n"
            f"Grid: 20 m EPSG:32614, {meta['height']}x{meta['width']} px; "
            f"coverage {cov:.2f} of window; SCL clear/covered {clear_of_cov:.2f}; "
            f"index range shown [{vmin:.3f}, {vmax:.3f}]"
            if cov is not None and clear_of_cov is not None else f"Scene: {scene_txt}")
    fig.suptitle(f"SMAPVEX16 regional {date_label} — {iname}\n{foot}",
                 fontsize=10.5)
    fig.savefig(path, dpi=dpi)
    plt.close(fig)


def percentile_rgb(R: dict, clear: np.ndarray, lo=2.0, hi=98.0):
    rgb = np.stack([R["B4"], R["B3"], R["B2"]], axis=-1).astype(np.float32)
    rgb[~clear] = np.nan
    out = np.zeros_like(rgb)
    for i in range(3):
        ch = rgb[..., i]
        fin = ch[np.isfinite(ch)]
        if fin.size:
            p0, p1 = np.quantile(fin, [lo / 100.0, hi / 100.0])
            if p1 <= p0:
                p1 = p0 + 1e-6
            out[..., i] = np.clip((ch - p0) / (p1 - p0), 0.0, 1.0)
        out[..., i] = np.where(np.isfinite(ch), out[..., i], np.nan)
    out[~np.isfinite(out)] = 0.0
    return out


def make_overviews(out_dir: Path, per_date: list[dict], spec: dict, cal, grid, dpi=150):
    iname = index_name(spec)
    fig_paths = []
    # --- overview index maps (2x2) ---
    n = len(per_date)
    if n:
        ncols = 2 if n > 1 else 1
        nrows = int(math.ceil(n / ncols))
        fig, axes = plt.subplots(nrows, ncols, figsize=(6.9 * ncols + 1.2, 8.4 * nrows),
                                 constrained_layout=True, squeeze=False)
        axes = axes.ravel()
        typ = str(spec.get("type", "")).lower()
        all_vals = np.concatenate([d["index"][np.isfinite(d["index"])] for d in per_date]) if per_date else np.array([])
        norm, vmin, vmax = index_norm(all_vals, typ)
        cmap = plt.get_cmap("RdYlBu_r").copy()
        cmap.set_bad("#d9d9d9")
        all_pwc = pd.concat([d["samples"]["PWC_AREA_kg_m2"] for d in per_date if len(d["samples"])]) if any(len(d["samples"]) for d in per_date) else pd.Series([], dtype=float)
        pmax = float(max(0.05, np.nanpercentile(all_pwc, 98))) if len(all_pwc) else 1.0
        im = None
        sc = None
        for i in range(nrows * ncols):
            ax = axes[i]
            if i >= n:
                ax.axis("off")
                continue
            d = per_date[i]
            ext = stack_extent(d["meta"])
            im = ax.imshow(d["index"], extent=ext, origin="upper", cmap=cmap,
                           norm=norm, vmin=None if norm else vmin,
                           vmax=None if norm else vmax, interpolation="nearest")
            utm_axes(ax, d["meta"])
            pts = d["samples"].dropna(subset=["x_utm", "y_utm", "PWC_AREA_kg_m2"])
            if len(pts):
                sc = ax.scatter(pts["x_utm"] / 1000.0, pts["y_utm"] / 1000.0,
                                c=pts["PWC_AREA_kg_m2"], cmap="plasma", vmin=0.0, vmax=pmax,
                                s=36, edgecolors="black", linewidths=0.6, zorder=5)
            clear_cov = d["date_meta"].get("scl_clear_fraction_of_covered")
            ax.set_title(f"{d['date_label']}  (n={len(d['samples'])}, SCL clear {clear_cov:.2f})"
                         if clear_cov is not None else f"{d['date_label']}  (n={len(d['samples'])})",
                         fontsize=10)
            ax.text(0.01, 0.01, "Exploratory extrapolation\noutside sample points", transform=ax.transAxes,
                    fontsize=6.8, ha="left", va="bottom",
                    bbox=dict(facecolor="white", alpha=0.70, edgecolor="none", pad=1.5))
        if im is not None:
            cb = fig.colorbar(im, ax=axes.tolist(), shrink=0.7, pad=0.02, fraction=0.035)
            cb.set_label(f"{iname} (dimensionless)")
        if sc is not None:
            cb2 = fig.colorbar(sc, ax=axes.tolist(), shrink=0.45, pad=0.10, fraction=0.025,
                               anchor=(0.0, 0.0))
            cb2.set_label("observed PWC_AREA (kg m$^{-2}$)")
        fig.suptitle(f"SMAPVEX16 regional index overview — {iname}; 20 m EPSG:32614\n"
                     f"{DISCLAIMER}", fontsize=12)
        p = out_dir / "overview_index_maps.png"
        fig.savefig(p, dpi=dpi)
        plt.close(fig)
        fig_paths.append(str(p))

    # --- overview true-colour RGB (2x2) ---
    if n:
        fig, axes = plt.subplots(nrows, ncols, figsize=(6.9 * ncols, 7.7 * nrows),
                                 constrained_layout=True, squeeze=False)
        axes = axes.ravel()
        for i in range(nrows * ncols):
            ax = axes[i]
            if i >= n:
                ax.axis("off")
                continue
            d = per_date[i]
            ext = stack_extent(d["meta"])
            rgb = percentile_rgb(d["R"], d["clear"])
            ax.imshow(rgb, extent=ext, origin="upper", interpolation="nearest")
            utm_axes(ax, d["meta"])
            pts = d["samples"].dropna(subset=["x_utm", "y_utm"])
            if len(pts):
                ax.scatter(pts["x_utm"] / 1000.0, pts["y_utm"] / 1000.0,
                           s=22, facecolors="none", edgecolors="white", linewidths=0.8, zorder=5)
                ax.scatter(pts["x_utm"] / 1000.0, pts["y_utm"] / 1000.0,
                           s=10, facecolors="none", edgecolors="black", linewidths=0.5, zorder=6)
            ax.set_title(f"True colour B4/B3/B2 — {d['date_label']} (n={len(d['samples'])})", fontsize=10)
            ax.text(0.01, 0.01, "Exploratory context; non-SCL 4/5 masked; 2–98% stretch",
                    transform=ax.transAxes, fontsize=6.8, ha="left", va="bottom",
                    bbox=dict(facecolor="white", alpha=0.70, edgecolor="none", pad=1.5))
        fig.suptitle("SMAPVEX16 regional Sentinel-2 L2A true-colour overview (20 m EPSG:32614)\n"
                     "Sample locations shown as circles; map context only", fontsize=12)
        p = out_dir / "overview_true_color_rgb.png"
        fig.savefig(p, dpi=dpi)
        plt.close(fig)
        fig_paths.append(str(p))
    return fig_paths


def make_patch_zoom(out_dir: Path, chips_dir: Path, samples: pd.DataFrame, spec: dict,
                    cal, dpi=150) -> tuple[list[str], dict]:
    """Render one buffered-chip zoom figure if another agent produced chips."""
    info = {"chips_dir": str(chips_dir), "status": "skipped_absent"}
    if not chips_dir.exists():
        return [], info
    tifs = sorted(chips_dir.glob("**/*.tif")) + sorted(chips_dir.glob("**/*.tiff"))
    if not tifs:
        info["status"] = "skipped_no_tifs"
        return [], info
    info["n_chip_tifs"] = len(tifs)
    # Prefer a chip with a matching sample id and clear center pixel
    chosen = None
    details = None
    for p in tifs[:400]:
        try:
            with rasterio.open(p) as ds:
                desc = [str(d or "") for d in ds.descriptions]
                count = ds.count
                if count < len(BANDS):
                    continue
                arr = ds.read().astype(np.float32)
                names = desc if all(desc) and len(desc) == count else (list(BANDS) + ["SCL"])[:count]
                R = {}
                for i, nm in enumerate(names):
                    b = arr[i]
                    if ds.nodata is not None:
                        b[b == ds.nodata] = np.nan
                    b[~np.isfinite(b)] = np.nan
                    R[nm] = b
                if not all(b in R for b in BANDS):
                    continue
                try:
                    idx = compute_index(R, spec)
                except Exception:
                    continue
                # mask SCL if present
                if "SCL" in R:
                    clear = np.isin(R["SCL"], [4.0, 5.0]) & np.isfinite(R["SCL"])
                    idx = np.where(clear, idx, np.nan)
                if not np.isfinite(idx).any():
                    continue
                # centre should be clear/finite if possible
                hh, ww = idx.shape
                centre_ok = bool(np.isfinite(idx[hh // 2, ww // 2]))
                details = {"chip_path": str(p), "shape": [hh, ww],
                           "descriptions": desc, "crs": str(ds.crs),
                           "transform": list(ds.transform)[:6], "R": R,
                           "index": idx, "centre_ok": centre_ok,
                           "meta": {"crs": str(ds.crs), "transform": list(ds.transform)[:6],
                                    "width": ww, "height": hh}}
                if centre_ok:
                    chosen = details
                    break
                if chosen is None:
                    chosen = details
        except Exception:
            continue
    if chosen is None:
        info["status"] = "skipped_unreadable_chips"
        return [], info
    idx = chosen["index"]
    meta = chosen["meta"]
    chip_path = Path(chosen["chip_path"])
    fig, ax = plt.subplots(1, 1, figsize=(7.8, 7.4), constrained_layout=True)
    cmap = plt.get_cmap("RdYlBu_r").copy()
    cmap.set_bad("#d9d9d9")
    typ = str(spec.get("type", "")).lower()
    norm, vmin, vmax = index_norm(idx, typ)
    # chip coordinates: use pixel indices with georeferenced transform if available
    if meta["transform"] and meta["crs"] and meta["crs"] != "None":
        ext = stack_extent(meta)
        im = ax.imshow(idx, extent=ext, origin="upper", cmap=cmap,
                       norm=norm, vmin=None if norm else vmin,
                       vmax=None if norm else vmax, interpolation="nearest")
        utm_axes(ax, meta)
    else:
        im = ax.imshow(idx, origin="upper", cmap=cmap, norm=norm,
                       vmin=None if norm else vmin, vmax=None if norm else vmax)
        ax.set_xlabel("chip column (20 m pixel)")
        ax.set_ylabel("chip row (20 m pixel)")
    cb = fig.colorbar(im, ax=ax, shrink=0.82, pad=0.02)
    cb.set_label(f"{index_name(spec)} (dimensionless)")
    hh, ww = idx.shape
    ax.plot(ww / 2.0, hh / 2.0, marker="+", color="black", markersize=12, markeredgewidth=1.5)
    ax.set_title(f"Buffered chip zoom — {chip_path.name}\n"
                 f"{index_name(spec)}; chip {ww}x{hh} px; SCL 4/5 mask applied\n"
                 f"Exploratory chip context; centre marked (+)",
                 fontsize=9.5)
    p = out_dir / "zoom_buffered_chip.png"
    fig.savefig(p, dpi=dpi)
    plt.close(fig)
    info.update({"status": "ok", "figure": str(p), "chip_path": str(chip_path),
                 "shape": chosen["shape"], "descriptions": chosen["descriptions"],
                 "centre_clear": chosen["centre_ok"]})
    return [str(p)], info


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parents[3]
    exp = root / "experiments/16_smapvex16_leaf_water_index"
    ap.add_argument("--windows-dir", type=Path, default=exp / "data/map_windows")
    ap.add_argument("--out", type=Path, default=exp / "outputs/maps_20261223")
    ap.add_argument("--index-spec", default=None,
                    help="JSON index spec path; if omitted use index_search candidate_index.json if present, else GVMI_B8A_B11")
    ap.add_argument("--chips-dir", type=Path, default=None,
                    help="buffered chip directory (defaults to experiment data dir if present)")
    ap.add_argument("--dpi", type=int, default=140)
    args = ap.parse_args()
    out_dir = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.chips_dir is None:
        candidates = [
            exp / "data/smapvex16_pc_chips_buf32/chips",
            root / "data/smapvex16_pc_chips_buf32/chips",
        ]
        args.chips_dir = next((p for p in candidates if p.exists()), candidates[0])
    rasters_dir = out_dir / "rasters"
    rasters_dir.mkdir(exist_ok=True)
    manifest_path = args.windows_dir / "manifest.json"
    if not manifest_path.exists():
        print(f"ERROR: manifest not found: {manifest_path}", file=sys.stderr)
        return 2
    manifest = json.loads(manifest_path.read_text())
    try:
        spec, spec_source = load_index_spec(args.index_spec, root)
        bands = spec_bands(spec)
        # validate spec early
        _ = compute_index({b: np.ones((2, 2), dtype=np.float32) for b in BANDS}, spec)
    except Exception as exc:
        print(f"ERROR: unsupported/invalid index spec: {exc}", file=sys.stderr)
        return 2
    cal = calibration_from_spec(spec)
    iname = index_name(spec)
    samples = load_samples(args.windows_dir, manifest, root)
    samples = attach_sample_band_index(samples, spec, manifest)
    print(f"index spec: {iname} ({spec.get('type')}), bands={bands}, source={spec_source}, "
          f"calibration={cal}, samples={len(samples)}", flush=True)

    meta_out = {
        "index_spec": spec, "index_spec_source": spec_source,
        "index_name": iname, "calibration": {"intercept": cal[0], "slope": cal[1]} if cal else None,
        "mask": "SCL in {4,5} and finite index", "grid_crs": manifest.get("grid", {}).get("crs"),
        "disclaimer": DISCLAIMER, "dates": [], "figures": [], "errors": [],
    }
    per_date = []
    for dm in manifest.get("dates", []):
        if dm.get("status") != "ok":
            meta_out["dates"].append({"date": dm.get("date"), "status": dm.get("status"),
                                      "errors": dm.get("errors")})
            continue
        ymd = dm.get("date_token") or dm.get("date", "").replace("-", "")
        date_label = dm.get("date", ymd)
        stack_path = Path(dm.get("stack_path", ""))
        if not stack_path.exists():
            base = args.windows_dir / f"smapvex16_s2_stack_{ymd}.tif"
            stack_path = base
        if not stack_path.exists():
            meta_out["errors"].append(f"stack missing for {ymd}: {stack_path}")
            continue
        R, arr, meta = load_stack(stack_path, dm.get("band_order") or manifest.get("bands", list(BANDS)) + ["SCL"])
        missing = [b for b in BANDS if b not in R]
        if missing:
            meta_out["errors"].append(f"stack {stack_path} missing bands {missing}")
            continue
        clear = np.isfinite(R.get("SCL", np.zeros_like(R[BANDS[0]]))) & np.isin(R.get("SCL", np.zeros_like(R[BANDS[0]])), [4.0, 5.0])
        try:
            index = compute_index(R, spec)
        except Exception as exc:
            print(f"ERROR computing index for {ymd}: {exc}", file=sys.stderr)
            return 2
        # mask non-clear and non-finite pixels
        idx_masked = np.where(clear & np.isfinite(index), index, np.nan).astype(np.float32)
        if not np.isfinite(idx_masked).any():
            meta_out["errors"].append(f"no valid clear pixels for {ymd}")
            print(f"warning: no valid clear pixels for {ymd}", flush=True)
        rs_path = rasters_dir / f"{safe_name(iname)}_{ymd}.tif"
        save_index_raster(rs_path, idx_masked, meta, spec, cal, ymd,
                          [it.get("scene_id") for it in dm.get("items", [])])
        dsamp = samples[samples["date_token"] == ymd].copy()
        if len(dsamp) == 0:
            # fallback: samples whose ground date is within date +-2 days
            gd = pd.to_datetime(samples["ground_date"], errors="coerce")
            dt = pd.to_datetime(date_label, errors="coerce")
            dsamp = samples[(gd - dt).abs().dt.days <= 2].copy()
        fin = idx_masked[np.isfinite(idx_masked)]
        stats = {
            "valid_pixels": int(fin.size),
            "total_pixels": int(idx_masked.size),
            "valid_fraction": float(fin.size / idx_masked.size) if idx_masked.size else 0.0,
            "min": float(fin.min()) if fin.size else None,
            "max": float(fin.max()) if fin.size else None,
            "mean": float(fin.mean()) if fin.size else None,
            "n_samples_overlaid": int(len(dsamp)),
        }
        png_path = out_dir / f"map_{safe_name(iname)}_{ymd}.png"
        plot_date_map(png_path, date_label, idx_masked, meta, dsamp, spec, cal, dm,
                      norm_info=None, dpi=args.dpi)
        # compute shared norm info for overview consistency
        typ = str(spec.get("type", "")).lower()
        norm, vmin, vmax = index_norm(idx_masked, typ)
        per_date.append({
            "date_token": ymd, "date_label": date_label, "index": idx_masked,
            "meta": meta, "R": R, "clear": clear, "samples": dsamp,
            "date_meta": dm, "norm_info": (norm, vmin, vmax),
        })
        meta_out["dates"].append({
            "date": date_label, "date_token": ymd, "status": "ok",
            "stack_path": str(stack_path), "index_raster": str(rs_path),
            "index_png": str(png_path), "statistics": stats,
            "scenes": dm.get("items", []),
            "scl_clear_fraction_of_covered": dm.get("scl_clear_fraction_of_covered"),
            "coverage_fraction": dm.get("coverage_fraction"),
        })
        meta_out["figures"].extend([str(png_path), str(rs_path)])
        print(f"date {date_label}: valid={stats['valid_pixels']} ({stats['valid_fraction']:.2%}), "
              f"index mean={stats['mean']}, samples={stats['n_samples_overlaid']} -> {png_path}", flush=True)

    # Overviews with shared norm
    if per_date:
        # compute common norm across dates and reuse via plot? Overview computes its own; fine.
        figs = make_overviews(out_dir, per_date, spec, cal, manifest.get("grid", {}), dpi=args.dpi + 10)
        meta_out["figures"].extend(figs)

    # Buffered chip zoom (optional)
    try:
        zoo_figs, chip_info = make_patch_zoom(out_dir, args.chips_dir, samples, spec, cal, dpi=args.dpi)
        meta_out["figures"].extend(zoo_figs)
        meta_out["buffered_chip_zoom"] = chip_info
        print(f"buffered chip zoom: {chip_info.get('status')}", flush=True)
    except Exception as exc:
        meta_out["buffered_chip_zoom"] = {"status": "error", "error": str(exc)}
        meta_out["errors"].append(f"buffered chip zoom: {exc}")

    (out_dir / "maps_metadata.json").write_text(json.dumps(meta_out, indent=2, default=str))
    print(json.dumps({
        "out_dir": str(out_dir), "n_dates_rendered": len(per_date),
        "n_figures": len(meta_out["figures"]), "errors": meta_out["errors"],
    }, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
