"""Real-data F3 H2 evaluation on GROUNDED EO repeated-date CRO/GRA plot-years.

Uses:
  - Frozen F1 S2A St-5 LAI/Cw predictions (experiments/11_retrieval_mlp/outputs/f1_st5_weiss_s2a_80460_20261222/eval/)
  - Real per-site daily Open-Meteo Archive weather forcing (GDD base 10 C, precipitation, FAO-56 ET0)
  - Fixed experiments/13_kalman_smoother/pipeline.py (_innovation_nll, assimilate_batch, h2_evaluation)

Strict site-grouped split (zero plot or year leakage across train/test!):
  - Train sites (fit process parameters via summed innovation NLL across train site-years): deterministic 50% of unique CRO+GRA sites
  - Test sites (evaluate H2 delta RMSE = RMSE(single) - RMSE(smoothed) with site/date block bootstrap): held-out 50%

Also reports an untuned prior baseline and explicit caveats (GROUNDED EO lacks S2A/S2B platform column;
sparse observation cadence 5-11 dates/plot-year; LAI-only truth — no measured Cw/CWC).
"""
from __future__ import annotations

import argparse
from datetime import date
import json
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "studio-app" / "backend" / "src"))
sys.path.insert(0, str(ROOT / "experiments" / "13_kalman_smoother"))

from biospectra.temporal import ProcessParameters  # noqa: E402
from biospectra.temporal.meteorology import normalize_daily  # noqa: E402
from pipeline import _innovation_nll, _parameter_vector, assimilate_batch, h2_evaluation  # noqa: E402


def _fetch_open_meteo(site: str, lat: float, lon: float, start: str, end: str, cache_dir: Path) -> pd.DataFrame:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cp = cache_dir / f"{site}_{start}_{end}.json"
    if cp.exists():
        payload = json.loads(cp.read_text(encoding="utf-8"))
    else:
        url = (
            f"https://archive-api.open-meteo.com/v1/archive?"
            f"latitude={lat:.6f}&longitude={lon:.6f}"
            f"&start_date={start}&end_date={end}"
            f"&daily=temperature_2m_mean,temperature_2m_min,temperature_2m_max,"
            f"precipitation_sum,et0_fao_evapotranspiration,shortwave_radiation_sum"
            f"&timezone=UTC"
        )
        last_err = None
        payload = None
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "BioSpectra/1.0"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                time.sleep(1.5 * (attempt + 1))
        if payload is None:
            raise RuntimeError(f"Open-Meteo failed for {site}: {last_err}")
        cp.write_text(json.dumps(payload), encoding="utf-8")
        time.sleep(0.4)
    norm = normalize_daily(payload, date.fromisoformat(start), date.fromisoformat(end), gdd_base_c=10.0)
    return pd.DataFrame({
        "date": norm["dates"].astype(str),
        "gdd": norm["gdd_c_day"],
        "rain": norm["precipitation_mm_day"],
        "et0": norm["et0_mm_day"],
    })


def _build_site_year_batches(sub: pd.DataFrame, weather_by_site: dict[str, pd.DataFrame]):
    """Group plots sharing identical (site, year) so each batch has exact (T, 3) real daily forcing."""
    batches = []
    meta = []
    for (site, yr), df_sy in sub.groupby(["site", "year"], sort=True):
        wdf = weather_by_site[site]
        wy = wdf[wdf["date"].str.startswith(f"{yr}-")].sort_values("date").reset_index(drop=True)
        t_len = len(wy)
        forc = wy[["gdd", "rain", "et0"]].to_numpy(dtype=np.float64)
        dmap = {d: idx for idx, d in enumerate(wy["date"].tolist())}
        plots = sorted(df_sy["Plot"].unique())
        n_p = len(plots)
        obs = np.full((n_p, t_len, 2), np.nan, dtype=np.float64)
        truth = np.full((n_p, t_len, 2), np.nan, dtype=np.float64)
        for i, plot in enumerate(plots):
            dfp = df_sy[df_sy["Plot"] == plot]
            n_placed = 0
            for _, row in dfp.iterrows():
                d = str(row["date_iso"])
                if d not in dmap:
                    continue
                ti = dmap[d]
                obs[i, ti, 0] = float(row["pred_lai"])
                obs[i, ti, 1] = float(row["pred_cw_cm"])
                truth[i, ti, 0] = float(row["LAI"])
                n_placed += 1
            meta.append({"plot": plot, "site": site, "year": int(yr), "category": str(dfp["category"].iloc[0]), "n_obs": n_placed})
        batches.append((site, int(yr), obs, truth, forc))
    return batches, meta


def _pad_and_eval_h2(batches, x0, p0, q_mat, r_mat, params: ProcessParameters, seed: int):
    max_t = max(b[2].shape[1] for b in batches)
    total_p = sum(b[2].shape[0] for b in batches)
    obs_all = np.full((total_p, max_t, 2), np.nan, dtype=np.float64)
    truth_all = np.full((total_p, max_t, 2), np.nan, dtype=np.float64)
    filt_all = np.full((total_p, max_t, 2), np.nan, dtype=np.float64)
    smooth_all = np.full((total_p, max_t, 2), np.nan, dtype=np.float64)
    sites_all = np.empty((total_p, max_t), dtype=object)

    row = 0
    for site, _yr, obs, truth, forc in batches:
        n_p, t_len, _ = obs.shape
        x0_b = np.broadcast_to(x0, (n_p, 3)).copy()
        p0_b = np.broadcast_to(p0, (n_p, 3, 3)).copy()
        q_b = np.broadcast_to(q_mat, (n_p, 3, 3)).copy()
        r_b = np.broadcast_to(r_mat, (n_p, t_len, 2, 2)).copy()
        run = assimilate_batch(
            obs, forc, x0_b, p0_b, q_b, r_b, params,
            state_bounds=np.array([[0.0, 8.0], [0.0005, 0.05], [0.0, 1.0]]),
        )
        obs_all[row : row + n_p, :t_len, :] = obs
        truth_all[row : row + n_p, :t_len, :] = truth
        filt_all[row : row + n_p, :t_len, :] = run.filtered_state[:, 1:, :2]
        smooth_all[row : row + n_p, :t_len, :] = run.smoothed_state[:, 1:, :2]
        sites_all[row : row + n_p, :] = site
        row += n_p

    h2 = h2_evaluation(obs_all, truth_all, filt_all, smooth_all, site_ids=sites_all, n_boot=1000, block_length=7, seed=seed)
    bs = {k: v for k, v in h2["bootstrap"].items() if k != "replicate_deltas"}
    h2_compact = {k: v for k, v in h2.items() if k != "bootstrap"}
    h2_compact["bootstrap"] = bs

    m = np.isfinite(obs_all[:, :, 0]) & np.isfinite(truth_all[:, :, 0])
    t_v = truth_all[:, :, 0][m]
    s_v = obs_all[:, :, 0][m]
    f_v = filt_all[:, :, 0][m]
    sm_v = smooth_all[:, :, 0][m]
    ss_tot = float(np.sum((t_v - t_v.mean()) ** 2))
    h2_compact["extra_metrics"] = {
        "n_valid_test_obs": int(np.sum(m)),
        "single_bias": float(np.mean(s_v - t_v)),
        "filtered_bias": float(np.mean(f_v - t_v)),
        "smoothed_bias": float(np.mean(sm_v - t_v)),
        "single_r2": float(1.0 - np.sum((s_v - t_v) ** 2) / ss_tot),
        "filtered_r2": float(1.0 - np.sum((f_v - t_v) ** 2) / ss_tot),
        "smoothed_r2": float(1.0 - np.sum((sm_v - t_v) ** 2) / ss_tot),
        "single_spearman": float(pd.Series(t_v).corr(pd.Series(s_v), method="spearman")),
        "smoothed_spearman": float(pd.Series(t_v).corr(pd.Series(sm_v), method="spearman")),
    }
    return h2_compact


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--grounded-preds", type=Path, default=ROOT / "experiments/11_retrieval_mlp/outputs/f1_st5_weiss_s2a_80460_20261222/eval/grounded_eo_st5_predictions.csv")
    ap.add_argument("--qa-csv", type=Path, default=ROOT / "experiments/10_data_feasibility/data/f0_20261222/grounded_matchup_qa.csv")
    ap.add_argument("--weather-cache", type=Path, default=ROOT / "experiments/10_data_feasibility/data/f0_20261222/open_meteo_f3_h2")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--min-obs", type=int, default=5)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(f"Refusing to overwrite {args.out_dir}")
    args.out_dir.mkdir(parents=True)

    t0 = time.perf_counter()
    g = pd.read_csv(args.grounded_preds)
    qa = pd.read_csv(args.qa_csv)[["plot", "latitude", "longitude"]].drop_duplicates("plot")
    g = g.merge(qa.rename(columns={"plot": "Plot"}), on="Plot", how="left")
    g["site"] = g["Plot"].astype(str).str.split("_").str[0]
    g["year"] = pd.to_datetime(g["date_iso"]).dt.year
    cg = g[g["category"].isin(["CRO", "GRA"])].copy()
    cg = cg.sort_values(["Plot", "date_iso"]).drop_duplicates(subset=["Plot", "date_iso"])
    counts = cg.groupby(["Plot", "year"]).size()
    cg = cg.set_index(["Plot", "year"]).loc[counts[counts >= args.min_obs].index].reset_index()

    sites = sorted(cg["site"].unique())
    weather_by_site = {}
    for site in sites:
        sdf = cg[cg["site"] == site]
        lat, lon = float(sdf["latitude"].median()), float(sdf["longitude"].median())
        y0, y1 = int(sdf["year"].min()), int(sdf["year"].max())
        weather_by_site[site] = _fetch_open_meteo(site, lat, lon, f"{y0}-01-01", f"{y1}-12-31", args.weather_cache)

    rng = np.random.default_rng(args.seed)
    perm = rng.permutation(np.array(sites))
    train_sites = set(perm[: len(sites) // 2].tolist())
    test_sites = set(perm[len(sites) // 2 :].tolist())

    tr_batches, meta_tr = _build_site_year_batches(cg[cg["site"].isin(train_sites)].copy(), weather_by_site)
    te_batches, meta_te = _build_site_year_batches(cg[cg["site"].isin(test_sites)].copy(), weather_by_site)

    x0 = np.array([0.25, 0.015, 0.50], dtype=np.float64)
    p0 = np.diag([0.50, 2e-5, 0.15])
    q_mat = np.diag([0.008, 1e-6, 0.005])
    r_mat = np.diag([0.60**2, 0.007**2])
    base_params = ProcessParameters(
        lai_max=4.5, lai_growth_per_gdd=0.004, lai_senescence_per_day=0.004,
        water_stress_threshold=0.35, cw_max_cm=0.025, cw_relaxation_days=6.0,
        soil_capacity_mm=160.0, kc_min=0.25, kc_max=1.05,
    )

    # Fit 3 key process parameters strictly on TRAIN site-years via summed innovation NLL
    names = ("lai_growth_per_gdd", "lai_senescence_per_day", "cw_relaxation_days")
    bounds = [(0.0005, 0.03), (0.0005, 0.03), (1.5, 25.0)]
    init_vec = np.array([getattr(base_params, k) for k in names], dtype=np.float64)

    def total_nll(vec: np.ndarray) -> float:
        params = _parameter_vector(base_params, names, vec)
        tot = 0.0
        for _s, _y, obs, _tr, forc in tr_batches:
            n_p, t_len, _ = obs.shape
            val, _, _ = _innovation_nll(
                obs, forc,
                np.broadcast_to(x0, (n_p, 3)).copy(),
                np.broadcast_to(p0, (n_p, 3, 3)).copy(),
                np.broadcast_to(q_mat, (n_p, 3, 3)).copy(),
                np.broadcast_to(r_mat, (n_p, t_len, 2, 2)).copy(),
                params, dt_days=1.0, chunk_pixels=None, finite_difference_step=1e-5, jitter=1e-9,
            )
            if not np.isfinite(val):
                return 1e300
            tot += val
        return tot

    nll0 = total_nll(init_vec)
    opt = minimize(total_nll, init_vec, method="L-BFGS-B", bounds=bounds, options={"maxiter": 20, "ftol": 1e-8})
    fitted_params = _parameter_vector(base_params, names, opt.x)

    results = {
        "untuned_prior": _pad_and_eval_h2(te_batches, x0, p0, q_mat, r_mat, base_params, args.seed),
        "train_site_fitted": _pad_and_eval_h2(te_batches, x0, p0, q_mat, r_mat, fitted_params, args.seed),
    }

    out = {
        "evidence_scope": "REAL_DATA_GROUNDED_EO_LAI_ONLY (sparse 5-11 obs/plot-year; lacks S2A/S2B platform column; no measured Cw/CWC)",
        "min_obs_per_plot_year": args.min_obs,
        "seed": args.seed,
        "split": {
            "method": "site_grouped_50_50",
            "train_sites": sorted(train_sites),
            "test_sites": sorted(test_sites),
            "n_train_plot_years": len(meta_tr),
            "n_test_plot_years": len(meta_te),
            "test_categories": pd.Series([m["category"] for m in meta_te]).value_counts().to_dict(),
        },
        "parameter_fit_train_only": {
            "success": bool(opt.success),
            "message": str(opt.message),
            "n_iter": int(opt.nit),
            "nll_initial": float(nll0),
            "nll_fitted": float(opt.fun),
            "fitted_parameters": {k: float(v) for k, v in zip(names, opt.x)},
            "bounds": {k: list(b) for k, b in zip(names, bounds)},
        },
        "h2_test_unseen_sites": results,
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    (args.out_dir / "summary.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2), flush=True)


if __name__ == "__main__":
    main()
