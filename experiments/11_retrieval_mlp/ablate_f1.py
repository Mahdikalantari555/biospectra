"""Controlled, literature-grounded F1 retrieval ablation (Ma et al. RSE 2025; Weiss & Baret 2016/2020).

Saves all artifacts to a fresh gitignored output directory.
Does NOT modify or overwrite frozen_s2a_80460_20261222/ or tune on real evaluation data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import resource
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import prosail
import scipy
import sklearn
from scipy.stats import qmc, spearmanr, truncnorm
from sklearn.compose import TransformedTargetRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments" / "shared"))
sys.path.insert(0, str(ROOT / "studio-app" / "backend" / "src"))
from retrieval_core import BANDS, _forward_operator, load_srf  # noqa: E402
from biospectra.retrieval import MLPEnsemble, build_features  # noqa: E402

BAND_IDX = {b: i for i, b in enumerate(BANDS)}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_nd(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (a - b) / np.maximum(np.abs(a + b), 1e-6)


def extract_feature_set(refl: np.ndarray, geom_deg: np.ndarray, mode: str) -> np.ndarray:
    """Build feature matrix from (n, 10) S2 reflectance (BANDS order) and (n, 3) angles [sza, vza, raa]."""
    cos_ang = np.cos(np.deg2rad(geom_deg))
    b3 = refl[:, BAND_IDX["B3"]]
    b4 = refl[:, BAND_IDX["B4"]]
    b5 = refl[:, BAND_IDX["B5"]]
    b6 = refl[:, BAND_IDX["B6"]]
    b7 = refl[:, BAND_IDX["B7"]]
    b8a = refl[:, BAND_IDX["B8A"]]
    b11 = refl[:, BAND_IDX["B11"]]
    b12 = refl[:, BAND_IDX["B12"]]
    ndii = _safe_nd(b8a, b11)
    ndwi2130 = _safe_nd(b8a, b12)
    if mode == "st5":
        return np.column_stack([b4, b8a, b11, ndii, cos_ang]).astype(np.float32)
    if mode == "st7":
        return np.column_stack([b4, b8a, b11, b12, ndii, ndwi2130, cos_ang]).astype(np.float32)
    if mode == "snap8_ndii":
        return np.column_stack([b3, b4, b5, b6, b7, b8a, b11, b12, ndii, cos_ang]).astype(np.float32)
    if mode == "snap8":
        return np.column_stack([b3, b4, b5, b6, b7, b8a, b11, b12, cos_ang]).astype(np.float32)
    if mode == "all10":
        return np.column_stack([refl, cos_ang]).astype(np.float32)
    raise ValueError(f"Unknown feature mode: {mode}")


def _truncnorm(rng: np.random.Generator, mean: float, sd: float, lo: float, hi: float, n: int) -> np.ndarray:
    a, b = (lo - mean) / sd, (hi - mean) / sd
    return truncnorm.rvs(a, b, loc=mean, scale=sd, size=n, random_state=rng)


def sample_uniform_params(n: int, seed: int) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Original Experiment 11 uniform independent PROSAIL-D priors (cbrown=0)."""
    bounds = {
        "cw": (0.0001, 0.05), "cab": (0.0, 100.0), "car": (0.0, 30.0),
        "cm": (0.001, 0.03), "n": (1.0, 3.0), "lai": (0.05, 8.0),
        "lidfa": (0.0, 90.0), "hspot": (0.0, 1.0), "rsoil": (0.0, 2.0),
        "psoil": (0.0, 1.0),
    }
    names = tuple(bounds.keys())
    u = qmc.LatinHypercube(d=len(names), seed=seed).random(n)
    params = {k: bounds[k][0] + u[:, j] * (bounds[k][1] - bounds[k][0]) for j, k in enumerate(names)}
    params["cbrown"] = np.zeros(n)
    params["ant"] = np.zeros(n)
    rng = np.random.default_rng(seed + 101)
    geom = np.column_stack([
        rng.uniform(5.0, 60.0, n),
        rng.uniform(0.0, 15.0, n),
        rng.uniform(0.0, 180.0, n),
    ])
    return params, geom


def sample_weiss_params(n: int, seed: int) -> tuple[dict[str, np.ndarray], np.ndarray]:
    """Literature-grounded SL2P / Ma-2025-inspired PROSAIL-D priors.

    Key physical differences vs uniform baseline:
    - Right-skewed LAI concentrated over 0.05..3.0 (matching sparse early-season crops/grasslands)
      while retaining full coverage up to 8.0.
    - Non-zero senescent pigment cbrown (truncated normal mode 0.0, sd 0.35, [0, 2.0]).
    - Coupled leaf water content LWC = Cw / (Cw + Cm) so dry/wet leaf extremes are realistic.
    - Realistic leaf angle (ALA/lidfa mode 55, [20, 80]), structure N (mode 1.5, [1.2, 2.5]),
      and wider soil brightness/wetness (rsoil [0.1, 2.5], psoil [0, 1]).
    - Realistic geometry (SZA [15, 65], VZA [0, 15], RAA [0, 180]).
    """
    rng = np.random.default_rng(seed)
    # Mix of bare/early-season (LAI 0.05..2.0) and full-canopy truncated normal (mode 2.0, sd 2.2)
    is_sparse = rng.random(n) < 0.30
    lai_full = _truncnorm(rng, 2.0, 2.2, 0.05, 8.0, n)
    lai_sparse = rng.uniform(0.05, 1.5, n)
    lai = np.where(is_sparse, lai_sparse, lai_full)

    cab = _truncnorm(rng, 45.0, 25.0, 5.0, 95.0, n)
    car = np.clip(0.22 * cab + rng.normal(0.0, 3.0, n), 1.0, 25.0)
    cbrown = _truncnorm(rng, 0.0, 0.35, 0.0, 2.0, n)
    ant = _truncnorm(rng, 0.0, 3.0, 0.0, 15.0, n)
    cm = _truncnorm(rng, 0.006, 0.004, 0.0015, 0.025, n)
    # Couple Cw to Cm via leaf water content LWC (fraction of fresh leaf mass that is water)
    lwc = _truncnorm(rng, 0.72, 0.12, 0.35, 0.90, n)
    cw = np.clip(cm * lwc / np.maximum(1.0 - lwc, 0.05), 0.0005, 0.05)
    n_struct = _truncnorm(rng, 1.5, 0.35, 1.2, 2.5, n)
    lidfa = _truncnorm(rng, 55.0, 18.0, 20.0, 80.0, n)
    hspot = _truncnorm(rng, 0.15, 0.15, 0.02, 0.6, n)
    rsoil = _truncnorm(rng, 1.0, 0.55, 0.15, 2.5, n)
    psoil = rng.uniform(0.0, 1.0, n)
    params = {
        "cw": cw, "cab": cab, "car": car, "cbrown": cbrown, "ant": ant,
        "cm": cm, "n": n_struct, "lai": lai, "lidfa": lidfa, "hspot": hspot,
        "rsoil": rsoil, "psoil": psoil,
    }
    geom = np.column_stack([
        rng.uniform(15.0, 65.0, n),
        rng.uniform(0.0, 15.0, n),
        rng.uniform(0.0, 180.0, n),
    ])
    return params, geom


def simulate_database(params: dict[str, np.ndarray], geom: np.ndarray, srf: dict, label: str) -> np.ndarray:
    t0 = time.perf_counter()
    n = geom.shape[0]
    op = _forward_operator(srf)
    refl = np.empty((n, len(BANDS)), dtype=np.float32)
    for i in range(n):
        spec = np.asarray(prosail.run_prosail(
            n=float(params["n"][i]), cab=float(params["cab"][i]), car=float(params["car"][i]),
            cbrown=float(params["cbrown"][i]), cw=float(params["cw"][i]), cm=float(params["cm"][i]),
            lai=float(params["lai"][i]), lidfa=float(params["lidfa"][i]), hspot=float(params["hspot"][i]),
            tts=float(geom[i, 0]), tto=float(geom[i, 1]), psi=float(geom[i, 2]),
            ant=float(params["ant"][i]), alpha=40.0, prospect_version="D",
            typelidf=2, lidfb=0.0, rsoil=float(params["rsoil"][i]), psoil=float(params["psoil"][i]),
            factor="SDR",
        ), dtype=np.float64).reshape(-1)
        spec = np.clip(spec, 0.0, 1.0)
        refl[i] = (op @ spec).astype(np.float32)
        if (i + 1) % 10000 == 0 or i + 1 == n:
            print(f"[{label}] PROSAIL {i + 1}/{n} ({time.perf_counter() - t0:.1f}s)", flush=True)
    return refl


def add_s2_noise(refl: np.ndarray, seed: int, add_sigma: float = 0.005, mult_sigma: float = 0.025) -> np.ndarray:
    """SL2P/Weiss-style additive + multiplicative Gaussian TOC reflectance noise."""
    rng = np.random.default_rng(seed)
    sigma = np.sqrt(add_sigma ** 2 + (mult_sigma * np.maximum(refl, 0.0)) ** 2)
    noisy = refl + rng.normal(0.0, 1.0, size=refl.shape) * sigma
    return np.clip(noisy, -0.02, 1.15).astype(np.float32)


def fit_single_target_ensemble(
    x: np.ndarray, y: np.ndarray, *, n_models: int = 12, hidden: tuple[int, ...] = (5,),
    max_iter: int = 500, seed: int = 42,
) -> tuple[list, list[int]]:
    estimators = []
    iters = []
    for k in range(n_models):
        reg = make_pipeline(
            StandardScaler(),
            MLPRegressor(
                hidden_layer_sizes=hidden, activation="tanh", solver="adam",
                alpha=1e-4, batch_size=min(256, max(16, x.shape[0] // 10)),
                learning_rate_init=0.003, max_iter=max_iter, early_stopping=True,
                validation_fraction=0.1, n_iter_no_change=25, random_state=seed + k,
            ),
        )
        est = TransformedTargetRegressor(regressor=reg, transformer=StandardScaler())
        est.fit(x, y.reshape(-1, 1))
        iters.append(int(getattr(est.regressor_.steps[-1][1], "n_iter_", -1)))
        estimators.append(est)
    return estimators, iters


def predict_ensemble_median(estimators: list, x: np.ndarray) -> np.ndarray:
    preds = np.stack([np.asarray(e.predict(x), dtype=np.float64).ravel() for e in estimators])
    return np.median(preds, axis=0)


def metrics_dict(truth: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    truth = np.asarray(truth, dtype=np.float64)
    pred = np.asarray(pred, dtype=np.float64)
    mask = np.isfinite(truth) & np.isfinite(pred)
    t, p = truth[mask], pred[mask]
    bias = float(np.mean(p - t))
    rmse = float(np.sqrt(mean_squared_error(t, p)))
    ubrmse = float(np.sqrt(max(rmse ** 2 - bias ** 2, 0.0)))
    sp = float(spearmanr(t, p).statistic) if len(t) >= 3 and np.std(p) > 0 and np.std(t) > 0 else float("nan")
    return {
        "n": int(len(t)),
        "rmse": rmse,
        "ubrmse": ubrmse,
        "mae": float(mean_absolute_error(t, p)),
        "bias": bias,
        "r2": float(r2_score(t, p)) if len(t) >= 2 else float("nan"),
        "spearman": sp,
        "phys_valid_frac": float(np.mean(p > 0)),
        "pred_min": float(np.min(p)),
        "pred_max": float(np.max(p)),
    }


def _norm_site_id(s: str) -> str:
    import re
    return re.sub(r"-0+(\d+)$", r"-\1", str(s).strip())


def load_real_eval_datasets() -> tuple[pd.DataFrame | None, pd.DataFrame | None, pd.DataFrame | None]:
    """Load GROUNDED EO single-date LAI (s2_l2a_matchups.csv) and SMAPVEX16 Leaves spectra (+ same-day PAI_TRUE)."""
    g_raw_path = ROOT / "experiments/10_data_feasibility/data/f0_20261222/downloads/grounded_eo/s2_l2a_matchups.csv"
    g_qa_path = ROOT / "experiments/10_data_feasibility/data/f0_20261222/grounded_matchup_qa.csv"
    g_df = None
    if g_raw_path.exists():
        raw = pd.read_csv(g_raw_path)
        if g_qa_path.exists():
            qa = pd.read_csv(g_qa_path)
            if len(qa) == len(raw) and "qa_valid" in qa.columns:
                raw["qa_valid"] = qa["qa_valid"].to_numpy()
                raw["category"] = qa["category"].to_numpy()
                raw = raw[raw["qa_valid"] == True].copy()
        else:
            raw = raw[raw["SCL"].isin([4, 5])].copy()
        # Compute RAA in [0, 180] from SAA/VAA (or arccos of cos(RAA))
        if "SAA" in raw.columns and "VAA" in raw.columns:
            raw["raa_deg"] = np.abs((raw["SAA"].to_numpy(float) - raw["VAA"].to_numpy(float) + 180.0) % 360.0 - 180.0)
        elif "cos(RAA)" in raw.columns:
            raw["raa_deg"] = np.rad2deg(np.arccos(np.clip(raw["cos(RAA)"].to_numpy(float), -1.0, 1.0)))
        if "category" not in raw.columns and "NLCD" in raw.columns:
            nlcd = raw["NLCD"].astype(str).str.lower()
            raw["category"] = np.where(nlcd.isin(["cultivatedcrops", "cropland", "croplands"]), "CRO",
                              np.where(nlcd.isin(["grasslandherbaceous", "pasturehay", "emergentherbaceouswetlands"]), "GRA", "other"))
        g_df = raw.reset_index(drop=True)

    s_path = ROOT / "experiments/10_data_feasibility/data/f0_20261222/smapvex16_pc_pb0212_leaves_spectra.csv"
    s_df = None
    if s_path.exists():
        s_raw = pd.read_csv(s_path)
        s_raw["abs_dd"] = s_raw["delta_days"].abs()
        s_raw = s_raw.sort_values(["sample_id", "abs_dd", "pc_scene_id"]).drop_duplicates("sample_id", keep="first")
        geom_ok = s_raw[["sza_deg", "vza_deg", "raa_deg"]].notna().all(axis=1) & (s_raw["band_nodata"] == False)
        s_df = s_raw[geom_ok].copy().reset_index(drop=True)

        lai_path = ROOT / "experiments/10_data_feasibility/data/f0_20261222/downloads/nsidc/smapvex16_manitoba_lai/SV16M_LAI_CropLAI_Vers3.csv"
        if lai_path.exists():
            lai_df = pd.read_csv(lai_path)
            lai_df["site_norm"] = lai_df["SITE_ID"].map(_norm_site_id)
            lai_df["gdate_norm"] = pd.to_datetime(lai_df["DATE"], errors="coerce").dt.strftime("%Y-%m-%d")
            lai_sub = lai_df[["site_norm", "gdate_norm", "PAI_TRUE"]].dropna(subset=["PAI_TRUE"]).drop_duplicates(["site_norm", "gdate_norm"])
            s_df["site_norm"] = s_df["SITE_ID"].map(_norm_site_id)
            s_df = s_df.merge(lai_sub, left_on=["site_norm", "ground_date"], right_on=["site_norm", "gdate_norm"], how="left")
    return g_df, s_df, None


def eval_grounded(g_df: pd.DataFrame, predict_lai_fn) -> dict:
    # Map GROUNDED columns to BANDS order
    col_candidates = {
        "B2": ("B2", "B02", "b2"), "B3": ("B3", "B03", "b3"), "B4": ("B4", "B04", "b4"),
        "B5": ("B5", "B05", "b5"), "B6": ("B6", "B06", "b6"), "B7": ("B7", "B07", "b7"),
        "B8": ("B8", "B08", "b8"), "B8A": ("B8A", "B8a", "b8a"), "B11": ("B11", "b11"), "B12": ("B12", "b12"),
    }
    cols = []
    for b in BANDS:
        found = next((c for c in col_candidates[b] if c in g_df.columns), None)
        if found is None:
            return {"error": f"missing column for {b}", "available": g_df.columns.tolist()[:25]}
        cols.append(found)
    refl = g_df[cols].to_numpy(dtype=np.float64)
    # Check scale (DN vs reflectance)
    if np.nanmedian(refl[:, BAND_IDX["B8"]]) > 2.0:
        refl = refl / 10000.0
    sza_col = next((c for c in ("sza_deg", "SZA", "sza", "solar_zenith", "sun_zenith") if c in g_df.columns), None)
    vza_col = next((c for c in ("vza_deg", "VZA", "vza", "view_zenith") if c in g_df.columns), None)
    raa_col = next((c for c in ("raa_deg", "RAA", "raa", "relative_azimuth") if c in g_df.columns), None)
    lai_col = next((c for c in ("LAI", "lai", "lai_true", "LAI_true") if c in g_df.columns), None)
    if not (sza_col and vza_col and raa_col and lai_col):
        return {"error": "missing geom or LAI cols", "available": g_df.columns.tolist()[:35]}
    geom = np.column_stack([
        g_df[sza_col].to_numpy(dtype=np.float64),
        g_df[vza_col].to_numpy(dtype=np.float64),
        g_df[raa_col].to_numpy(dtype=np.float64),
    ])
    lai_true = g_df[lai_col].to_numpy(dtype=np.float64)
    ok = np.all(np.isfinite(refl), axis=1) & np.all(np.isfinite(geom), axis=1) & np.isfinite(lai_true)
    ok &= np.all((refl >= -0.1) & (refl <= 1.2), axis=1)
    ok &= (geom[:, 0] >= 0) & (geom[:, 0] <= 90) & (geom[:, 1] >= 0) & (geom[:, 1] <= 90) & (geom[:, 2] >= 0) & (geom[:, 2] <= 180)
    pred_lai = np.full(len(g_df), np.nan)
    pred_lai[ok] = predict_lai_fn(refl[ok], geom[ok])
    out = {"ALL_valid": metrics_dict(lai_true[ok], pred_lai[ok])}
    cat_col = next((c for c in ("category", "land_cover_cat", "class_category", "nlcd_category") if c in g_df.columns), None)
    if cat_col:
        for cat in ("CRO", "GRA", "other"):
            m = ok & (g_df[cat_col].astype(str).to_numpy() == cat)
            if np.any(m):
                out[cat] = metrics_dict(lai_true[m], pred_lai[m])
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--srf", type=Path, default=ROOT / "experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--n-samples", type=int, default=40000)
    ap.add_argument("--n-models", type=int, default=12)
    ap.add_argument("--max-iter", type=int, default=500)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--sim-cache", type=Path, default=None)
    args = ap.parse_args()

    if args.out_dir.exists():
        raise FileExistsError(f"Refusing to overwrite {args.out_dir}")
    args.out_dir.mkdir(parents=True)
    t_start = time.perf_counter()

    srf = load_srf(args.srf)
    srf_sha = _sha256(args.srf)

    # 1. Simulate (or load cached) TWO shared databases: uniform (cbrown=0) and Weiss-inspired (cbrown>0, coupled LWC, skewed LAI)
    if args.sim_cache is not None and args.sim_cache.exists():
        print(f"Loading cached PROSAIL-D databases from {args.sim_cache}", flush=True)
        z = np.load(args.sim_cache)
        r_unif, g_unif = z["r_unif"], z["g_unif"]
        p_unif = {"lai": z["u_lai"], "cw": z["u_cw"]}
        r_weiss_clean, r_weiss_noisy, g_weiss = z["r_weiss_clean"], z["r_weiss_noisy"], z["g_weiss"]
        p_weiss = {"lai": z["w_lai"], "cw": z["w_cw"]}
    else:
        p_unif, g_unif = sample_uniform_params(args.n_samples, args.seed)
        r_unif = simulate_database(p_unif, g_unif, srf, "uniform")
        p_weiss, g_weiss = sample_weiss_params(args.n_samples, args.seed + 1000)
        r_weiss_clean = simulate_database(p_weiss, g_weiss, srf, "weiss")
        r_weiss_noisy = add_s2_noise(r_weiss_clean, args.seed + 2000, add_sigma=0.005, mult_sigma=0.025)
        if args.sim_cache is not None:
            args.sim_cache.parent.mkdir(parents=True, exist_ok=True)
            np.savez_compressed(
                args.sim_cache,
                r_unif=r_unif, g_unif=g_unif, u_lai=p_unif["lai"], u_cw=p_unif["cw"],
                r_weiss_clean=r_weiss_clean, r_weiss_noisy=r_weiss_noisy, g_weiss=g_weiss,
                w_lai=p_weiss["lai"], w_cw=p_weiss["cw"],
            )
    cwc_unif_g = 10.0 * p_unif["cw"] * p_unif["lai"] / 10.0  # g cm-2 == cw * lai
    cwc_weiss_g = p_weiss["cw"] * p_weiss["lai"]  # g cm-2

    rng_split = np.random.default_rng(args.seed + 3000)
    ord_u = rng_split.permutation(args.n_samples)
    tr_u, te_u = ord_u[: int(0.75 * args.n_samples)], ord_u[int(0.85 * args.n_samples):]
    ord_w = rng_split.permutation(args.n_samples)
    tr_w, te_w = ord_w[: int(0.75 * args.n_samples)], ord_w[int(0.85 * args.n_samples):]

    # 2. Load real evaluation datasets
    g_df, s_df, _ = load_real_eval_datasets()
    print(f"Loaded real eval: GROUNDED={0 if g_df is None else len(g_df)}, SMAPVEX16={0 if s_df is None else len(s_df)}", flush=True)

    # Spectral index baselines on SMAPVEX16
    s_refl = s_df[list(BANDS)].to_numpy(dtype=np.float64) if s_df is not None else None
    s_geom = s_df[["sza_deg", "vza_deg", "raa_deg"]].to_numpy(dtype=np.float64) if s_df is not None else None
    s_cwc_true = s_df["PWC_AREA_g_cm2"].to_numpy(dtype=np.float64) if s_df is not None else None
    s_lai_true = s_df["PAI_TRUE"].to_numpy(dtype=np.float64) if (s_df is not None and "PAI_TRUE" in s_df.columns) else None

    results: dict[str, object] = {
        "env": {
            "python": platform.python_version(), "executable": sys.executable,
            "numpy": np.__version__, "scipy": scipy.__version__, "sklearn": sklearn.__version__,
            "prosail": getattr(prosail, "__version__", "unknown"), "srf": str(args.srf), "srf_sha256": srf_sha,
            "n_samples": args.n_samples, "n_models": args.n_models, "max_iter": args.max_iter, "seed": args.seed,
        },
        "smapvex16_index_baselines": {},
        "variants": {},
    }

    if s_df is not None:
        ndmi = _safe_nd(s_refl[:, BAND_IDX["B8"]], s_refl[:, BAND_IDX["B11"]])
        ndii = _safe_nd(s_refl[:, BAND_IDX["B8A"]], s_refl[:, BAND_IDX["B11"]])
        ndwi = _safe_nd(s_refl[:, BAND_IDX["B8A"]], s_refl[:, BAND_IDX["B12"]])
        ndvi = _safe_nd(s_refl[:, BAND_IDX["B8"]], s_refl[:, BAND_IDX["B4"]])
        for name, idx_vals in (("NDMI_B8_B11", ndmi), ("NDII_B8A_B11", ndii), ("NDWI_B8A_B12", ndwi), ("NDVI_B8_B4", ndvi)):
            results["smapvex16_index_baselines"][name] = {
                "n": int(len(s_cwc_true)),
                "spearman_vs_cwc": float(spearmanr(s_cwc_true, idx_vals).statistic),
                "spearman_vs_pai": float(spearmanr(s_lai_true[np.isfinite(s_lai_true)], idx_vals[np.isfinite(s_lai_true)]).statistic)
                if s_lai_true is not None and np.sum(np.isfinite(s_lai_true)) >= 3 else None,
            }

    # Evaluate existing frozen baseline first
    frozen_path = ROOT / "experiments/11_retrieval_mlp/outputs/frozen_s2a_80460_20261222/model.joblib"
    if frozen_path.exists():
        frozen = MLPEnsemble.from_artifact(joblib.load(frozen_path))
        entry: dict[str, object] = {"description": "Existing frozen 80,460 uniform cbrown=0 noiseless 10b shared 5-neuron mean"}
        if s_df is not None:
            feat_s = build_features(s_refl, s_geom)
            out_s = frozen.predict(feat_s)
            pred_cwc_g = out_s["cwc_green_mean_kg_m2"] / 10.0
            entry["smapvex16_cwc_g_cm2"] = metrics_dict(s_cwc_true, pred_cwc_g)
            if s_lai_true is not None:
                entry["smapvex16_lai"] = metrics_dict(s_lai_true, out_s["mean"][:, 0])
        if g_df is not None:
            entry["grounded_eo_lai"] = eval_grounded(g_df, lambda r, g: frozen.predict(build_features(r, g))["mean"][:, 0])
        results["variants"]["v0_frozen_80460_shared"] = entry

    # Candidate ablation specs
    specs = [
        ("v1_unif_st5_direct_cwc", "uniform", "st5", (5,), False),
        ("v2_weiss_st5_direct", "weiss", "st5", (5,), True),
        ("v3_weiss_st7_direct", "weiss", "st7", (5,), True),
        ("v4_weiss_snap8_ndii_5n", "weiss", "snap8_ndii", (5,), True),
        ("v5_weiss_snap8_ndii_16n", "weiss", "snap8_ndii", (16,), True),
        ("v6_weiss_st5_16n", "weiss", "st5", (16,), True),
    ]

    for name, db_name, feat_mode, hidden, noise_on in specs:
        t_v = time.perf_counter()
        if db_name == "uniform":
            r_all, g_all, tr, te = r_unif, g_unif, tr_u, te_u
            y_cwc_all, y_lai_all, y_cw_all = cwc_unif_g, p_unif["lai"], p_unif["cw"]
            r_test_clean = r_unif[te]
        else:
            r_all = r_weiss_noisy if noise_on else r_weiss_clean
            g_all, tr, te = g_weiss, tr_w, te_w
            y_cwc_all, y_lai_all, y_cw_all = cwc_weiss_g, p_weiss["lai"], p_weiss["cw"]
            r_test_clean = r_weiss_noisy[te] if noise_on else r_weiss_clean[te]

        x_tr = extract_feature_set(r_all[tr], g_all[tr], feat_mode)
        x_te = extract_feature_set(r_test_clean, g_all[te], feat_mode)

        cwc_est, cwc_iters = fit_single_target_ensemble(x_tr, y_cwc_all[tr], n_models=args.n_models, hidden=hidden, max_iter=args.max_iter, seed=args.seed)
        lai_est, lai_iters = fit_single_target_ensemble(x_tr, y_lai_all[tr], n_models=args.n_models, hidden=hidden, max_iter=args.max_iter, seed=args.seed + 100)

        pred_cwc_te = predict_ensemble_median(cwc_est, x_te)
        pred_lai_te = predict_ensemble_median(lai_est, x_te)

        entry = {
            "db": db_name, "feature_mode": feat_mode, "hidden": list(hidden), "noise": noise_on,
            "cwc_n_iter": cwc_iters, "lai_n_iter": lai_iters,
            "cwc_hit_max_iter": sum(1 for i in cwc_iters if i >= args.max_iter),
            "lai_hit_max_iter": sum(1 for i in lai_iters if i >= args.max_iter),
            "synthetic_test_cwc_g_cm2": metrics_dict(y_cwc_all[te], pred_cwc_te),
            "synthetic_test_lai": metrics_dict(y_lai_all[te], pred_lai_te),
            "elapsed_s": round(time.perf_counter() - t_v, 2),
        }

        if s_df is not None:
            x_s = extract_feature_set(s_refl, s_geom, feat_mode)
            pred_cwc_s = predict_ensemble_median(cwc_est, x_s)
            pred_lai_s = predict_ensemble_median(lai_est, x_s)
            entry["smapvex16_cwc_g_cm2"] = metrics_dict(s_cwc_true, pred_cwc_s)
            # Breakdown: delta_days == 0 vs != 0
            d0 = (s_df["delta_days"].to_numpy() == 0)
            if np.any(d0):
                entry["smapvex16_cwc_d0"] = metrics_dict(s_cwc_true[d0], pred_cwc_s[d0])
            if np.any(~d0):
                entry["smapvex16_cwc_d2"] = metrics_dict(s_cwc_true[~d0], pred_cwc_s[~d0])
            # By crop
            entry["smapvex16_cwc_by_crop"] = {
                crop: metrics_dict(s_cwc_true[s_df["CROP"].to_numpy() == crop], pred_cwc_s[s_df["CROP"].to_numpy() == crop])
                for crop in sorted(s_df["CROP"].unique())
            }
            if s_lai_true is not None:
                entry["smapvex16_lai"] = metrics_dict(s_lai_true, pred_lai_s)

        if g_df is not None:
            entry["grounded_eo_lai"] = eval_grounded(
                g_df, lambda r, g, fm=feat_mode, le=lai_est: predict_ensemble_median(le, extract_feature_set(r, g, fm))
            )

        # Save lightweight model bundle for winning candidate reuse
        joblib.dump({
            "name": name, "db": db_name, "feature_mode": feat_mode, "hidden": hidden, "noise": noise_on,
            "srf_sha256": srf_sha, "cwc_estimators": cwc_est, "lai_estimators": lai_est,
        }, args.out_dir / f"{name}.joblib", compress=3)

        results["variants"][name] = entry
        sc = entry.get("smapvex16_cwc_g_cm2", {})
        sl = entry.get("smapvex16_lai", {})
        print(
            f"[{name}] {entry['elapsed_s']}s | synCWC R2={entry['synthetic_test_cwc_g_cm2']['r2']:.3f} | "
            f"SMAP CWC RMSE={sc.get('rmse', float('nan')):.4f} R2={sc.get('r2', float('nan')):.3f} sp={sc.get('spearman', float('nan')):.3f} valid={sc.get('phys_valid_frac', float('nan')):.3f} | "
            f"PAI R2={sl.get('r2', float('nan')):.3f} sp={sl.get('spearman', float('nan')):.3f}",
            flush=True,
        )

    results["env"]["peak_rss_kb"] = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    results["env"]["total_elapsed_s"] = round(time.perf_counter() - t_start, 2)
    summary_path = args.out_dir / "ablation_summary.json"
    summary_path.write_text(json.dumps(results, indent=2, allow_nan=True) + "\n", encoding="utf-8")
    print(f"Wrote {summary_path} in {results['env']['total_elapsed_s']}s", flush=True)


if __name__ == "__main__":
    main()
