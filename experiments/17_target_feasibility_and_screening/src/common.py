"""Shared constants, candidate math, index formulas, SRF helpers, and I/O guards."""
from __future__ import annotations

import hashlib
import json
import platform
import resource
import sys
from pathlib import Path

import numpy as np
import pandas as pd

EXP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = EXP_ROOT.parents[1]
PROPOSAL_IDENT_SRC = REPO_ROOT / "proposal" / "identifiability" / "src"
if str(PROPOSAL_IDENT_SRC) not in sys.path:
    sys.path.insert(0, str(PROPOSAL_IDENT_SRC))

import identifiability as ident  # noqa: E402

BANDS = ident.BANDS
WAVELENGTH_NM = ident.WAVELENGTH_NM
WEED = ident.WEED
NOMINAL = ident.NOMINAL
DEFAULT_GEOMETRY = ident.DEFAULT_GEOMETRY
PROSAIL_11_RANGES = dict(ident.RANGES)
GEOMETRY_RANGES = dict(ident.GEOMETRY_RANGES)
BROAD_14_RANGES = {**PROSAIL_11_RANGES, **GEOMETRY_RANGES}
STRESS_15_RANGES = {**BROAD_14_RANGES, "weed_fraction": (0.0, 0.5)}

CORE_6 = ("Cw", "LAI", "Cab", "Cm", "psoil", "rsoil")
CANOPY_9 = ("Cw", "LAI", "Cab", "Cm", "N", "Car", "lidfa", "psoil", "rsoil")
FULL_11 = tuple(PROSAIL_11_RANGES.keys())
FULL_14 = tuple(BROAD_14_RANGES.keys())
FULL_15 = tuple(STRESS_15_RANGES.keys())

CANDIDATES = ("LAI", "Cab", "Cw", "CWC_green", "Cm", "CCC")

CANDIDATE_META = {
    "LAI": {
        "formula": "LAI",
        "unit": "m2 m-2",
        "scale": "canopy",
        "type": "extensive",
        "stem_sheath_water": "n/a",
        "min": PROSAIL_11_RANGES["LAI"][0],
        "max": PROSAIL_11_RANGES["LAI"][1],
    },
    "Cab": {
        "formula": "Cab",
        "unit": "ug cm-2",
        "scale": "leaf",
        "type": "intensive",
        "stem_sheath_water": "n/a",
        "min": PROSAIL_11_RANGES["Cab"][0],
        "max": PROSAIL_11_RANGES["Cab"][1],
    },
    "Cw": {
        "formula": "Cw (EWT)",
        "unit": "cm (= g cm-2)",
        "scale": "leaf",
        "type": "intensive",
        "stem_sheath_water": "excluded",
        "min": PROSAIL_11_RANGES["Cw"][0],
        "max": PROSAIL_11_RANGES["Cw"][1],
    },
    "CWC_green": {
        "formula": "10 * Cw * LAI",
        "unit": "kg m-2",
        "scale": "green_leaf_canopy",
        "type": "extensive",
        "stem_sheath_water": "excluded",
        "min": 10.0 * PROSAIL_11_RANGES["Cw"][0] * PROSAIL_11_RANGES["LAI"][0],
        "max": 10.0 * PROSAIL_11_RANGES["Cw"][1] * PROSAIL_11_RANGES["LAI"][1],
    },
    "Cm": {
        "formula": "Cm (LMA)",
        "unit": "g cm-2",
        "scale": "leaf",
        "type": "intensive",
        "stem_sheath_water": "n/a",
        "min": PROSAIL_11_RANGES["Cm"][0],
        "max": PROSAIL_11_RANGES["Cm"][1],
    },
    "CCC": {
        "formula": "0.01 * Cab * LAI",
        "unit": "g m-2",
        "scale": "canopy",
        "type": "extensive",
        "stem_sheath_water": "n/a",
        "min": 0.01 * PROSAIL_11_RANGES["Cab"][0] * PROSAIL_11_RANGES["LAI"][0],
        "max": 0.01 * PROSAIL_11_RANGES["Cab"][1] * PROSAIL_11_RANGES["LAI"][1],
    },
}

INDEX_NAMES = (
    "NDVI_B8_B4",
    "EVI2_B8_B4",
    "NDRE_B8A_B5",
    "NDRE_B8A_B7",
    "CIrededge_B7_B5",
    "NDII_B8A_B11",
    "NDMI_B8_B11",
    "NDWI_B8A_B12",
    "GVMI_B8A_B11",
    "MSI_B11_B8A",
)

BAND_CENTERS_NM = {
    "B2": 490.0, "B3": 560.0, "B4": 665.0, "B5": 705.0, "B6": 740.0,
    "B7": 783.0, "B8": 842.0, "B8A": 865.0, "B11": 1610.0, "B12": 2190.0,
}

DEFAULT_SRF_DIR = REPO_ROOT / "experiments" / "shared" / "sentinel2_srf_v5"
DEFAULT_S2_L2A_DIR = Path("/home/mahdi/RS/Thesis/Data/s2_l2a")
DEFAULT_ROI_DIR = Path("/home/mahdi/RS/Thesis/Data/RoI")
DEFAULT_THESIS_DATA_DIR = Path("/home/mahdi/RS/Thesis/Data")
DEFAULT_REPO_DATA_DIR = REPO_ROOT / "data"
DEFAULT_F0_DIR = REPO_ROOT / "experiments" / "10_data_feasibility" / "data" / "f0_20261222"
DEFAULT_PAPERS_DIR = Path("/home/mahdi/Desktop/papers")

S2_BAND_FILE_MAP = {
    "B2": "blue.tif",
    "B3": "green.tif",
    "B4": "red.tif",
    "B5": "rededge05.tif",
    "B6": "rededge06.tif",
    "B7": "rededge07.tif",
    "B8": "nir08.tif",
    "B8A": "nir08a.tif",
    "B11": "swir16.tif",
    "B12": "swir22.tif",
}


def compute_indices_array(reflectance: np.ndarray) -> np.ndarray:
    """Compute the 10 predeclared spectral indices for shape (n, 10) matching BANDS."""
    r = np.asarray(reflectance, dtype=float)
    if r.ndim == 1:
        r = r[None, :]
    if r.shape[1] != len(BANDS):
        raise ValueError(f"Expected {len(BANDS)} bands, got {r.shape[1]}.")
    eps = 1e-9
    b4 = r[:, 2]
    b5 = r[:, 3]
    b7 = r[:, 5]
    b8 = r[:, 6]
    b8a = r[:, 7]
    b11 = r[:, 8]
    b12 = r[:, 9]

    def _nd(a, b):
        return (a - b) / np.where(np.abs(a + b) > eps, a + b, np.nan)

    ndvi = _nd(b8, b4)
    evi2_denom = b8 + 2.4 * b4 + 1.0
    evi2 = 2.5 * (b8 - b4) / np.where(np.abs(evi2_denom) > eps, evi2_denom, np.nan)
    ndre5 = _nd(b8a, b5)
    ndre7 = _nd(b8a, b7)
    cire = (b7 / np.where(np.abs(b5) > eps, b5, np.nan)) - 1.0
    ndii = _nd(b8a, b11)
    ndmi = _nd(b8, b11)
    ndwi = _nd(b8a, b12)
    gvmi_num = (b8a + 0.1) - (b11 + 0.02)
    gvmi_den = (b8a + 0.1) + (b11 + 0.02)
    gvmi = gvmi_num / np.where(np.abs(gvmi_den) > eps, gvmi_den, np.nan)
    msi = b11 / np.where(np.abs(b8a) > eps, b8a, np.nan)
    return np.column_stack([ndvi, evi2, ndre5, ndre7, cire, ndii, ndmi, ndwi, gvmi, msi])


def compute_indices_df(reflectance: np.ndarray) -> pd.DataFrame:
    return pd.DataFrame(compute_indices_array(reflectance), columns=list(INDEX_NAMES))


def candidate_matrix_from_df(df: pd.DataFrame, weed_target: str = "crop_share") -> pd.DataFrame:
    """Compute all 6 candidate columns vectorized from parameter DataFrame."""
    if weed_target not in ("crop_share", "total_pixel"):
        raise ValueError("weed_target must be 'crop_share' or 'total_pixel'.")
    f = df["weed_fraction"].to_numpy(float) if "weed_fraction" in df.columns else np.zeros(len(df), dtype=float)
    lai_c = df["LAI"].to_numpy(float)
    cab_c = df["Cab"].to_numpy(float)
    cw_c = df["Cw"].to_numpy(float)
    cm_c = df["Cm"].to_numpy(float)
    cwc_c = ident.cwc_kg_m2(cw_c, lai_c)
    ccc_c = ident.ccc_g_m2(cab_c, lai_c)
    if weed_target == "crop_share":
        return pd.DataFrame({
            "LAI": (1.0 - f) * lai_c,
            "Cab": cab_c,
            "Cw": cw_c,
            "CWC_green": (1.0 - f) * cwc_c,
            "Cm": cm_c,
            "CCC": (1.0 - f) * ccc_c,
        })
    lai_w = float(WEED["LAI"])
    cab_w = float(WEED["Cab"])
    cw_w = float(WEED["Cw"])
    cm_w = float(WEED["Cm"])
    cwc_w = float(ident.cwc_kg_m2(cw_w, lai_w))
    ccc_w = float(ident.ccc_g_m2(cab_w, lai_w))
    lai_tot = (1.0 - f) * lai_c + f * lai_w
    safe_tot = np.where(lai_tot > 0.0, lai_tot, 1.0)
    return pd.DataFrame({
        "LAI": lai_tot,
        "Cab": np.where(lai_tot > 0.0, ((1.0 - f) * lai_c * cab_c + f * lai_w * cab_w) / safe_tot, cab_c),
        "Cw": np.where(lai_tot > 0.0, ((1.0 - f) * lai_c * cw_c + f * lai_w * cw_w) / safe_tot, cw_c),
        "CWC_green": (1.0 - f) * cwc_c + f * cwc_w,
        "Cm": np.where(lai_tot > 0.0, ((1.0 - f) * lai_c * cm_c + f * lai_w * cm_w) / safe_tot, cm_c),
        "CCC": (1.0 - f) * ccc_c + f * ccc_w,
    })


def candidate_gradient_scaled(
    base: dict[str, float],
    candidate: str,
    param_names: list[str] | tuple[str, ...],
    ranges_map: dict[str, tuple[float, float]],
    weed_fraction: float = 0.0,
    weed_target: str = "crop_share",
) -> np.ndarray:
    """Exact range-scaled analytical gradient for any of the 6 candidates."""
    if candidate not in CANDIDATES:
        raise ValueError(f"Unknown candidate: {candidate}")
    if weed_target not in ("crop_share", "total_pixel"):
        raise ValueError("weed_target must be 'crop_share' or 'total_pixel'.")
    f = float(weed_fraction)
    scale = 1.0 - f
    lai_c = float(base["LAI"])
    cw_c = float(base["Cw"])
    cab_c = float(base["Cab"])
    cm_c = float(base["Cm"])
    lai_w = float(WEED["LAI"])
    cw_w = float(WEED["Cw"])
    cab_w = float(WEED["Cab"])
    cm_w = float(WEED["Cm"])
    cwc_c = float(ident.cwc_kg_m2(cw_c, lai_c))
    cwc_w = float(ident.cwc_kg_m2(cw_w, lai_w))
    ccc_c = float(ident.ccc_g_m2(cab_c, lai_c))
    ccc_w = float(ident.ccc_g_m2(cab_w, lai_w))
    lai_tot = scale * lai_c + f * lai_w

    grad = np.zeros(len(param_names), dtype=float)
    for i, name in enumerate(param_names):
        span = float(ranges_map[name][1] - ranges_map[name][0])
        if weed_target == "crop_share":
            if candidate == "LAI":
                d = scale if name == "LAI" else (-lai_c if name == "weed_fraction" else 0.0)
            elif candidate == "Cab":
                d = 1.0 if name == "Cab" else 0.0
            elif candidate == "Cw":
                d = 1.0 if name == "Cw" else 0.0
            elif candidate == "Cm":
                d = 1.0 if name == "Cm" else 0.0
            elif candidate == "CWC_green":
                d = (10.0 * lai_c * scale if name == "Cw"
                     else 10.0 * cw_c * scale if name == "LAI"
                     else -cwc_c if name == "weed_fraction" else 0.0)
            else:  # CCC
                d = (0.01 * lai_c * scale if name == "Cab"
                     else 0.01 * cab_c * scale if name == "LAI"
                     else -ccc_c if name == "weed_fraction" else 0.0)
        else:
            if candidate == "LAI":
                d = scale if name == "LAI" else (lai_w - lai_c if name == "weed_fraction" else 0.0)
            elif candidate == "CWC_green":
                d = (10.0 * lai_c * scale if name == "Cw"
                     else 10.0 * cw_c * scale if name == "LAI"
                     else cwc_w - cwc_c if name == "weed_fraction" else 0.0)
            elif candidate == "CCC":
                d = (0.01 * lai_c * scale if name == "Cab"
                     else 0.01 * cab_c * scale if name == "LAI"
                     else ccc_w - ccc_c if name == "weed_fraction" else 0.0)
            else:
                xc = float(base[candidate])
                xw = float(WEED[candidate])
                num = scale * lai_c * xc + f * lai_w * xw
                if lai_tot <= 0.0:
                    d = 1.0 if name == candidate else 0.0
                elif name == candidate:
                    d = (scale * lai_c) / lai_tot
                elif name == "LAI":
                    d = (scale * xc * lai_tot - num * scale) / (lai_tot ** 2)
                elif name == "weed_fraction":
                    dnum = -lai_c * xc + lai_w * xw
                    dden = -lai_c + lai_w
                    d = (dnum * lai_tot - num * dden) / (lai_tot ** 2)
                else:
                    d = 0.0
        grad[i] = d * span
    return grad


def apply_s2_dn_to_reflectance(
    dn_array: np.ndarray,
    processing_baseline: str | float,
    nodata: int | float = 0,
) -> np.ndarray:
    """Convert Sentinel-2 L2A DN to BOA reflectance safely.

    Masks DN == nodata to NaN BEFORE offset subtraction so uint16 underflow or
    fake -0.10 nodata pixels cannot occur. Subtracts 1000 only for PB >= 04.00.
    """
    pb = float(str(processing_baseline).strip())
    arr = np.asarray(dn_array, dtype=np.float64)
    invalid = ~np.isfinite(arr) | (arr == float(nodata))
    out = arr.copy()
    if pb >= 4.0:
        out = out - 1000.0
    out = out / 10000.0
    out[invalid] = np.nan
    return out


def load_all_s2_srfs(srf_dir: Path = DEFAULT_SRF_DIR) -> dict[str, tuple[dict, Path, str]]:
    """Load official ESA v5 S2A/S2B/S2C SRFs with paths and SHA-256 checksums."""
    mapping = {
        "S2A": srf_dir / "srf_v5_s2a_msi.csv",
        "S2B": srf_dir / "srf_v5_s2b_msi.csv",
        "S2C": srf_dir / "srf_v5_s2c_msi.csv",
    }
    loaded = {}
    for plat, path in mapping.items():
        if not path.exists():
            raise FileNotFoundError(f"Missing official SRF file: {path}")
        loaded[plat] = (ident.load_srf(path), path, sha256_file(path))
    return loaded


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_fresh_output_dir(path: str | Path, force: bool = False) -> Path:
    out = Path(path).expanduser().resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())) and not force:
        raise FileExistsError(f"Output directory is not empty: {out}; pick a new path or pass --force.")
    out.mkdir(parents=True, exist_ok=True)
    return out


def peak_rss_mb() -> float:
    return float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) / 1024.0


def collect_env_info() -> dict:
    info = {
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
    }
    for pkg in ("scipy", "sklearn", "matplotlib", "prosail", "rasterio"):
        try:
            mod = __import__(pkg)
            info[pkg] = getattr(mod, "__version__", "version_not_exposed")
        except ImportError:
            info[pkg] = "not_importable"
    return info


def json_default(value):
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value) if np.isfinite(value) else None
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Not JSON serializable: {type(value).__name__}")
