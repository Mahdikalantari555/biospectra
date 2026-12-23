"""H2 site-grouped k-fold CV on GROUNDED EO (CRO/GRA) with converged L-BFGS-B and linear-interp baseline.

Upgrades over run_real_h2.py (which stays untouched for r4 reproducibility):
1. Site-grouped k-fold CV (default k=5, stratified so the 3 CRO sites land in distinct folds).
2. Unit-scaled [0, 1]^3 parameterization inside L-BFGS-B so growth/senescence (~1e-3) and
   cw_relaxation_days (~6.0) share identical scale; logs full optimizer convergence status
   (success, status, message, nit, nfev, max |proj_grad|, boundary hits, NLL delta).
3. Two explicit evaluation panels with ALL, GRA, and CRO reported separately:
   - Panel A (denoising, all obs visible to smoother): single-date vs filtered vs smoothed.
   - Panel B (strict leave-one-observation-out gap-filling, apples-to-apples): masks obs t_i
     from BOTH calendar-day linear interpolation (no filter) AND EKF/RTS smoother. Reports
     interior dates separately (no endpoint clamping) plus all dates.
4. Site-cluster bootstrap 95% CIs (resampling whole sites with replacement) for delta RMSE
   against both single-date and calendar-day linear interpolation.

Caveats:
- GROUNDED EO lacks an S2A/S2B platform column (S2A St-5 SRF applied to all rows).
- Only 3 CRO sites (7 plot-years, 43 obs = 5.9%) vs 11 GRA sites (97 plot-years, 688 obs = 94.1%).
- Calendar-year grouping is used as a proxy for crop-season boundaries.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "studio-app" / "backend" / "src"))
sys.path.insert(0, str(ROOT / "experiments" / "13_kalman_smoother"))

from biospectra.temporal import ProcessParameters  # noqa: E402
from pipeline import _innovation_nll, _parameter_vector, assimilate_batch  # noqa: E402
from run_real_h2 import _build_site_year_batches, _fetch_open_meteo  # noqa: E402

PARAM_NAMES = ("lai_growth_per_gdd", "lai_senescence_per_day", "cw_relaxation_days")
PARAM_BOUNDS = np.array([[0.0005, 0.03], [0.0005, 0.03], [1.5, 25.0]], dtype=np.float64)
STATE_BOUNDS = np.array([[0.0, 8.0], [0.0005, 0.05], [0.0, 1.0]], dtype=np.float64)


def _u_to_phys(u: np.ndarray) -> np.ndarray:
    return PARAM_BOUNDS[:, 0] + u * (PARAM_BOUNDS[:, 1] - PARAM_BOUNDS[:, 0])


def _phys_to_u(v: np.ndarray) -> np.ndarray:
    return np.clip((v - PARAM_BOUNDS[:, 0]) / (PARAM_BOUNDS[:, 1] - PARAM_BOUNDS[:, 0]), 0.0, 1.0)


def _make_stratified_site_folds(cg: pd.DataFrame, n_folds: int, seed: int) -> list[list[str]]:
    """Assign entire sites to folds, spreading CRO sites across distinct folds."""
    site_cat = cg.groupby("site")["category"].agg(lambda s: "CRO" if "CRO" in set(s) else "GRA")
    rng = np.random.default_rng(seed)
    cro_sites = sorted(site_cat[site_cat == "CRO"].index.tolist())
    gra_sites = sorted(site_cat[site_cat == "GRA"].index.tolist())
    rng.shuffle(cro_sites)
    rng.shuffle(gra_sites)
    folds: list[list[str]] = [[] for _ in range(n_folds)]
    for i, s in enumerate(cro_sites):
        folds[i % n_folds].append(s)
    # Continue round-robin so fold sizes stay balanced
    offset = len(cro_sites)
    for j, s in enumerate(gra_sites):
        folds[(offset + j) % n_folds].append(s)
    return [sorted(f) for f in folds]


def _run_batch(obs: np.ndarray, forc: np.ndarray, x0, p0, q_mat, r_mat, params: ProcessParameters):
    n_p, t_len, _ = obs.shape
    return assimilate_batch(
        obs, forc,
        np.broadcast_to(x0, (n_p, 3)).copy(),
        np.broadcast_to(p0, (n_p, 3, 3)).copy(),
        np.broadcast_to(q_mat, (n_p, 3, 3)).copy(),
        np.broadcast_to(r_mat, (n_p, t_len, 2, 2)).copy(),
        params,
        state_bounds=STATE_BOUNDS,
    )


def _eval_batches_denoising_and_looo(
    batches, meta, fold_idx: int, label: str, x0, p0, q_mat, r_mat, params: ProcessParameters
) -> list[dict]:
    """Collect per-observation Panel A (denoising) and Panel B (strict LOOO gap-filling) rows."""
    # Map (site, year, plot) -> category
    cat_map = {(m["site"], m["year"], m["plot"]): m["category"] for m in meta}
    rows: list[dict] = []
    for site, yr, obs, truth, forc in batches:
        # Rebuild plot ordering identical to _build_site_year_batches
        plots = sorted(k[2] for k in cat_map if k[0] == site and k[1] == yr)
        # Panel A: all observations visible
        run_a = _run_batch(obs, forc, x0, p0, q_mat, r_mat, params)
        filt_a = run_a.filtered_state[:, 1:, 0]
        smooth_a = run_a.smoothed_state[:, 1:, 0]

        n_p, _t_len, _ = obs.shape
        for i in range(n_p):
            obs_idx = np.flatnonzero(np.isfinite(obs[i, :, 0]) & np.isfinite(truth[i, :, 0]))
            m_cnt = len(obs_idx)
            plot = plots[i]
            cat = cat_map[(site, yr, plot)]
            for pos, ti in enumerate(obs_idx):
                is_interior = (0 < pos < m_cnt - 1)
                # Calendar-day linear interpolation leaving observation pos out
                keep = np.delete(obs_idx, pos)
                lin_looo = float(np.interp(float(ti), keep.astype(np.float64), obs[i, keep, 0]))
                # EKF/RTS leaving BOTH LAI and Cw at day ti out
                obs_masked = obs[i : i + 1].copy()
                obs_masked[0, ti, :] = np.nan
                run_looo = _run_batch(obs_masked, forc, x0, p0, q_mat, r_mat, params)
                smooth_looo = float(run_looo.smoothed_state[0, ti + 1, 0])
                filt_looo = float(run_looo.filtered_state[0, ti + 1, 0])

                rows.append({
                    "config": label,
                    "fold": int(fold_idx),
                    "site": site,
                    "year": int(yr),
                    "plot": plot,
                    "category": cat,
                    "day_idx": int(ti),
                    "is_interior": bool(is_interior),
                    "truth_lai": float(truth[i, ti, 0]),
                    "single_lai": float(obs[i, ti, 0]),
                    "filtered_lai": float(filt_a[i, ti]),
                    "smoothed_lai": float(smooth_a[i, ti]),
                    "linear_interp_looo_lai": lin_looo,
                    "filtered_looo_lai": filt_looo,
                    "smoothed_looo_lai": smooth_looo,
                })
    return rows


def _site_bootstrap_delta_rmse(
    df: pd.DataFrame, col_base: str, col_cand: str, *, n_boot: int = 2000, seed: int = 42
) -> dict:
    """delta = RMSE(base) - RMSE(cand); positive favors cand. Resamples whole sites."""
    if len(df) < 3:
        return {"n_obs": int(len(df)), "n_sites": int(df["site"].nunique()) if len(df) else 0}
    y = df["truth_lai"].to_numpy(float)
    se_b = (df[col_base].to_numpy(float) - y) ** 2
    se_c = (df[col_cand].to_numpy(float) - y) ** 2
    sites = df["site"].to_numpy()
    uniq = np.unique(sites)
    groups = [np.flatnonzero(sites == s) for s in uniq]
    obs_delta = float(np.sqrt(np.mean(se_b)) - np.sqrt(np.mean(se_c)))
    rng = np.random.default_rng(seed)
    deltas = np.empty(n_boot, dtype=np.float64)
    n_g = len(groups)
    for r in range(n_boot):
        pick = rng.integers(0, n_g, size=n_g)
        idx = np.concatenate([groups[int(k)] for k in pick])
        deltas[r] = np.sqrt(np.mean(se_b[idx])) - np.sqrt(np.mean(se_c[idx]))
    return {
        "n_obs": int(len(df)),
        "n_sites": int(n_g),
        "rmse_base": float(np.sqrt(np.mean(se_b))),
        "rmse_cand": float(np.sqrt(np.mean(se_c))),
        "delta_rmse": obs_delta,
        "ci95_lower": float(np.percentile(deltas, 2.5)),
        "ci95_upper": float(np.percentile(deltas, 97.5)),
        "frac_delta_le_zero": float(np.mean(deltas <= 0.0)),
    }


def _col_metrics(df: pd.DataFrame, col: str) -> dict:
    if len(df) < 2:
        return {"n": int(len(df))}
    t = df["truth_lai"].to_numpy(float)
    p = df[col].to_numpy(float)
    err = p - t
    ss_tot = float(np.sum((t - t.mean()) ** 2))
    sp = float(spearmanr(t, p).statistic) if len(t) >= 3 and np.std(t) > 0 and np.std(p) > 0 else float("nan")
    return {
        "n": int(len(df)),
        "n_sites": int(df["site"].nunique()),
        "rmse": float(np.sqrt(np.mean(err ** 2))),
        "mae": float(np.mean(np.abs(err))),
        "bias": float(np.mean(err)),
        "r2": float(1.0 - np.sum(err ** 2) / ss_tot) if ss_tot > 0 else float("nan"),
        "spearman": sp,
    }


def _summarize_subset(df: pd.DataFrame, *, n_boot: int, seed: int) -> dict:
    interior = df[df["is_interior"]]
    return {
        "n_obs_all": int(len(df)),
        "n_obs_interior": int(len(interior)),
        "n_sites": int(df["site"].nunique()) if len(df) else 0,
        "n_plot_years": int(df.groupby(["plot", "year"]).ngroups) if len(df) else 0,
        "panel_a_denoising_all_obs": {
            "single_date": _col_metrics(df, "single_lai"),
            "filtered": _col_metrics(df, "filtered_lai"),
            "smoothed": _col_metrics(df, "smoothed_lai"),
            "delta_rmse_single_minus_smoothed": _site_bootstrap_delta_rmse(df, "single_lai", "smoothed_lai", n_boot=n_boot, seed=seed),
        },
        "panel_b_looo_interior_apples_to_apples": {
            "single_date": _col_metrics(interior, "single_lai"),
            "linear_interp_no_filter": _col_metrics(interior, "linear_interp_looo_lai"),
            "filtered_looo": _col_metrics(interior, "filtered_looo_lai"),
            "smoothed_looo": _col_metrics(interior, "smoothed_looo_lai"),
            "delta_rmse_linear_minus_smoothed_looo": _site_bootstrap_delta_rmse(
                interior, "linear_interp_looo_lai", "smoothed_looo_lai", n_boot=n_boot, seed=seed + 1
            ),
            "delta_rmse_single_minus_smoothed_looo": _site_bootstrap_delta_rmse(
                interior, "single_lai", "smoothed_looo_lai", n_boot=n_boot, seed=seed + 2
            ),
            "delta_rmse_single_minus_linear": _site_bootstrap_delta_rmse(
                interior, "single_lai", "linear_interp_looo_lai", n_boot=n_boot, seed=seed + 3
            ),
        },
        "panel_b_looo_all_dates_with_clamp": {
            "linear_interp_no_filter": _col_metrics(df, "linear_interp_looo_lai"),
            "smoothed_looo": _col_metrics(df, "smoothed_looo_lai"),
            "delta_rmse_linear_minus_smoothed_looo": _site_bootstrap_delta_rmse(
                df, "linear_interp_looo_lai", "smoothed_looo_lai", n_boot=n_boot, seed=seed + 4
            ),
        },
    }


def _fit_and_eval_one_fold(payload: dict) -> dict:
    fold_idx = payload["fold_idx"]
    tr_batches = payload["tr_batches"]
    te_batches = payload["te_batches"]
    meta_te = payload["meta_te"]
    test_sites = payload["test_sites"]
    train_sites = payload["train_sites"]
    maxiter = payload["maxiter"]
    ftol = payload["ftol"]
    gtol = payload["gtol"]
    skip_fit = payload["skip_fit"]

    t0 = time.perf_counter()
    x0 = np.array([0.25, 0.015, 0.50], dtype=np.float64)
    p0 = np.diag([0.50, 2e-5, 0.15])
    q_mat = np.diag([0.008, 1e-6, 0.005])
    r_mat = np.diag([0.60**2, 0.007**2])
    base_params = ProcessParameters(
        lai_max=4.5, lai_growth_per_gdd=0.004, lai_senescence_per_day=0.004,
        water_stress_threshold=0.35, cw_max_cm=0.025, cw_relaxation_days=6.0,
        soil_capacity_mm=160.0, kc_min=0.25, kc_max=1.05,
    )

    out_rows = _eval_batches_denoising_and_looo(te_batches, meta_te, fold_idx, "untuned_prior", x0, p0, q_mat, r_mat, base_params)
    fit_info = None

    if not skip_fit:
        u0 = _phys_to_u(np.array([getattr(base_params, k) for k in PARAM_NAMES], dtype=np.float64))

        def total_nll_u(u: np.ndarray) -> float:
            params = _parameter_vector(base_params, PARAM_NAMES, _u_to_phys(u))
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

        nll0 = total_nll_u(u0)
        opt = minimize(
            total_nll_u, u0, method="L-BFGS-B", bounds=[(0.0, 1.0)] * len(PARAM_NAMES),
            options={"maxiter": int(maxiter), "ftol": float(ftol), "gtol": float(gtol), "eps": 1e-4},
        )
        phys_x = _u_to_phys(opt.x)
        fitted_params = _parameter_vector(base_params, PARAM_NAMES, phys_x)
        fit_info = {
            "fold": int(fold_idx),
            "train_sites": train_sites,
            "test_sites": test_sites,
            "n_test_plot_years": len(meta_te),
            "test_categories": pd.Series([m["category"] for m in meta_te]).value_counts().to_dict(),
            "converged": bool(opt.success),
            "status": int(opt.status),
            "message": str(opt.message),
            "n_iter": int(opt.nit),
            "n_fev": int(opt.nfev),
            "max_abs_grad_scaled": float(np.max(np.abs(opt.jac))) if opt.jac is not None else None,
            "nll_initial": float(nll0),
            "nll_fitted": float(opt.fun),
            "fitted_parameters": {k: float(v) for k, v in zip(PARAM_NAMES, phys_x)},
            "at_lower_bound": {k: bool(opt.x[j] <= 1e-6) for j, k in enumerate(PARAM_NAMES)},
            "at_upper_bound": {k: bool(opt.x[j] >= 1.0 - 1e-6) for j, k in enumerate(PARAM_NAMES)},
            "elapsed_s": round(time.perf_counter() - t0, 2),
        }
        out_rows.extend(_eval_batches_denoising_and_looo(te_batches, meta_te, fold_idx, "train_site_fitted", x0, p0, q_mat, r_mat, fitted_params))
    else:
        fit_info = {
            "fold": int(fold_idx),
            "train_sites": train_sites,
            "test_sites": test_sites,
            "n_test_plot_years": len(meta_te),
            "test_categories": pd.Series([m["category"] for m in meta_te]).value_counts().to_dict(),
            "skipped_fit": True,
            "elapsed_s": round(time.perf_counter() - t0, 2),
        }

    return {"fold_info": fit_info, "rows": out_rows}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--grounded-preds", type=Path, default=ROOT / "experiments/11_retrieval_mlp/outputs/f1_st5_weiss_s2a_80460_20261222/eval/grounded_eo_st5_predictions.csv")
    ap.add_argument("--qa-csv", type=Path, default=ROOT / "experiments/10_data_feasibility/data/f0_20261222/grounded_matchup_qa.csv")
    ap.add_argument("--weather-cache", type=Path, default=ROOT / "experiments/10_data_feasibility/data/f0_20261222/open_meteo_f3_h2")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--min-obs", type=int, default=5)
    ap.add_argument("--n-folds", type=int, default=5)
    ap.add_argument("--maxiter", type=int, default=200)
    ap.add_argument("--ftol", type=float, default=1e-9)
    ap.add_argument("--gtol", type=float, default=1e-6)
    ap.add_argument("--n-boot", type=int, default=2000)
    ap.add_argument("--jobs", type=int, default=1, help="Parallel fold workers (set e.g. 5 on multi-core CPU)")
    ap.add_argument("--skip-fit", action="store_true", help="Fast mode: evaluate untuned_prior + linear_interp LOOO only (no L-BFGS-B)")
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

    folds = _make_stratified_site_folds(cg, args.n_folds, args.seed)
    payloads = []
    for f_idx, test_sites in enumerate(folds):
        test_set = set(test_sites)
        train_sites = [s for s in sites if s not in test_set]
        tr_batches, _meta_tr = _build_site_year_batches(cg[cg["site"].isin(train_sites)].copy(), weather_by_site)
        te_batches, meta_te = _build_site_year_batches(cg[cg["site"].isin(test_set)].copy(), weather_by_site)
        payloads.append({
            "fold_idx": f_idx,
            "train_sites": train_sites,
            "test_sites": test_sites,
            "tr_batches": tr_batches,
            "te_batches": te_batches,
            "meta_te": meta_te,
            "maxiter": args.maxiter,
            "ftol": args.ftol,
            "gtol": args.gtol,
            "skip_fit": args.skip_fit,
        })

    if args.jobs > 1 and len(payloads) > 1:
        with ProcessPoolExecutor(max_workers=min(args.jobs, len(payloads))) as ex:
            results = list(ex.map(_fit_and_eval_one_fold, payloads))
    else:
        results = [_fit_and_eval_one_fold(p) for p in payloads]

    fold_infos = [r["fold_info"] for r in results]
    all_rows = [row for r in results for row in r["rows"]]
    pred_df = pd.DataFrame(all_rows)
    pred_df.to_csv(args.out_dir / "oof_predictions.csv", index=False)

    by_config = {}
    for cfg in pred_df["config"].unique():
        sub_cfg = pred_df[pred_df["config"] == cfg]
        by_config[cfg] = {
            "ALL": _summarize_subset(sub_cfg, n_boot=args.n_boot, seed=args.seed),
            "GRA": _summarize_subset(sub_cfg[sub_cfg["category"] == "GRA"], n_boot=args.n_boot, seed=args.seed + 10),
            "CRO": _summarize_subset(sub_cfg[sub_cfg["category"] == "CRO"], n_boot=args.n_boot, seed=args.seed + 20),
        }

    cat_py = cg.groupby(["Plot", "year"])["category"].first().value_counts().to_dict()
    cat_obs = cg["category"].value_counts().to_dict()
    out = {
        "evidence_scope": (
            "REAL_DATA_GROUNDED_EO_LAI_ONLY — site-grouped k-fold CV. "
            f"NOTE: H2 is tested MOSTLY ON GRA ({cat_obs.get('GRA', 0)}/{len(cg)} obs = "
            f"{100.0 * cat_obs.get('GRA', 0) / len(cg):.1f}%, {cat_py.get('GRA', 0)} plot-years); "
            f"CRO has only {cat_obs.get('CRO', 0)}/{len(cg)} obs "
            f"({100.0 * cat_obs.get('CRO', 0) / len(cg):.1f}%, {cat_py.get('CRO', 0)} plot-years, 3 sites). "
            "Lacks S2A/S2B platform column; calendar-year season proxy."
        ),
        "config": {
            "min_obs": args.min_obs,
            "n_folds": args.n_folds,
            "maxiter": args.maxiter,
            "ftol": args.ftol,
            "gtol": args.gtol,
            "skip_fit": args.skip_fit,
            "parameter_scaling": "unit_normalized_[0,1]^3",
            "n_boot": args.n_boot,
            "seed": args.seed,
            "jobs": args.jobs,
        },
        "dataset_composition": {"n_sites": len(sites), "plot_years_by_cat": cat_py, "obs_by_cat": cat_obs},
        "folds": fold_infos,
        "all_folds_converged": None if args.skip_fit else all(bool(f["converged"]) for f in fold_infos),
        "oof_metrics": by_config,
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }
    (args.out_dir / "summary.json").write_text(json.dumps(out, indent=2, allow_nan=True) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2, allow_nan=True), flush=True)


if __name__ == "__main__":
    main()
