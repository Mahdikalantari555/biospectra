"""H3 real-data evaluation on the 20 multi-date SMAPVEX16 Manitoba fields.

Compares three estimators of green leaf canopy water content (CWC_green, g cm^-2)
against measured SMAPVEX16 Leaves PWC_AREA_g_cm2 using leave-one-date-out (LODO):
1. single_date: St-5 ensemble retrieval at the target date.
2. linear_interp_lodo: calendar-day linear interpolation of St-5 CWC_green leaving date t_i out.
3. smooth_lodo: EKF/RTS smoothed CWC_green (= LAI_smooth * Cw_smooth) leaving date t_i out
   (both LAI and Cw masked to NaN at day t_i).

Pre-registered decision rule (experiments/13_kalman_smoother/FINDING.md, 2026-12-23):
- Primary subset: all 20 multi-date Manitoba fields (with Canola), field-cluster bootstrap 95% CI.
- Equivalence margin: 0.01 g cm^-2 (0.10 kg m^-2), matching docs/proposal/PROPOSAL_CWC_v0.3.md.
- Every metric is reported WITH Canola and WITHOUT Canola side by side.
- H3 PASS: delta RMSE(linInterp - smooth_lodo) 95% CI lower bound > 0 (and equivalence check
  reported for mean bias inside [-0.01, +0.01] g cm^-2).
- H3 REJECTED: CI upper bound < 0.
- H3 INCONCLUSIVE: CI covers 0 (smoother not claimed as an improvement).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "studio-app" / "backend" / "src"))
sys.path.insert(0, str(ROOT / "experiments" / "13_kalman_smoother"))

from biospectra.temporal import ProcessParameters  # noqa: E402
from pipeline import assimilate_batch  # noqa: E402
from run_real_h2 import _fetch_open_meteo  # noqa: E402

EQUIV_MARGIN_G_CM2 = 0.01
DEFAULT_PRED_CSV = (
    ROOT
    / "experiments"
    / "11_retrieval_mlp"
    / "outputs"
    / "f1_st5_weiss_s2a_80460_20261222"
    / "eval"
    / "smapvex16_st5_predictions.csv"
)
DEFAULT_WEATHER_CACHE = (
    ROOT / "experiments" / "13_kalman_smoother" / "outputs" / "open_meteo_h3_smapvex16"
)
STATE_BOUNDS = np.array([[0.0, 8.0], [0.0005, 0.05], [0.0, 1.0]], dtype=np.float64)


def _derive_field_id(site_id: str) -> str:
    """Group sub-plot SITE_IDs (e.g. '102-1', '102_A') into Manitoba field IDs."""
    s = str(site_id).strip()
    if "-" in s:
        return s.split("-")[0]
    if "_" in s:
        return s.split("_")[0]
    return s


def _load_multidate_fields(pred_csv: Path) -> tuple[pd.DataFrame, list[str]]:
    df = pd.read_csv(pred_csv)
    df["ground_date"] = pd.to_datetime(df["ground_date"])
    df["field_id"] = df["SITE_ID"].map(_derive_field_id)
    # Require valid measured Leaves CWC and valid St-5 predictions
    req = ["PWC_AREA_g_cm2", "pred_cwc_g_cm2", "pred_lai", "pred_cw_cm", "latitude", "longitude"]
    df = df.dropna(subset=req).copy()
    # Aggregate replicate samples within the same (field_id, ground_date)
    agg = (
        df.groupby(["field_id", "ground_date"], as_index=False)
        .agg(
            CROP=("CROP", "first"),
            latitude=("latitude", "mean"),
            longitude=("longitude", "mean"),
            n_samples=("sample_id", "count"),
            measured_cwc_g_cm2=("PWC_AREA_g_cm2", "mean"),
            pred_cwc_g_cm2=("pred_cwc_g_cm2", "mean"),
            pred_lai=("pred_lai", "mean"),
            pred_cw_cm=("pred_cw_cm", "mean"),
        )
        .sort_values(["field_id", "ground_date"])
        .reset_index(drop=True)
    )
    n_dates = agg.groupby("field_id")["ground_date"].nunique()
    keep_fields = sorted(n_dates[n_dates >= 2].index.tolist())
    return agg[agg["field_id"].isin(keep_fields)].copy(), keep_fields


def _build_field_forcing(
    field_id: str,
    lat: float,
    lon: float,
    start_date: pd.Timestamp,
    end_date: pd.Timestamp,
    cache_dir: Path,
) -> tuple[np.ndarray, pd.DatetimeIndex]:
    """Fetch/cache daily Open-Meteo weather forcing [gdd, rain_mm, et0_mm, irr_mm]."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    s_str = start_date.strftime("%Y-%m-%d")
    e_str = end_date.strftime("%Y-%m-%d")
    wf = _fetch_open_meteo(f"smv16_{field_id}", float(lat), float(lon), s_str, e_str, cache_dir)
    dates = pd.date_range(start_date, end_date, freq="D")
    wf = wf.set_index(pd.to_datetime(wf["date"]))[["gdd", "rain", "et0"]].reindex(dates).interpolate().bfill().ffill()
    gdd = np.maximum(0.0, wf["gdd"].to_numpy(float))
    rain = np.maximum(0.0, wf["rain"].to_numpy(float))
    et0 = np.maximum(0.1, wf["et0"].to_numpy(float))
    irr = np.zeros_like(et0)
    forc = np.column_stack([gdd, rain, et0, irr]).astype(np.float64)
    return forc, dates


def _run_smoother(
    obs: np.ndarray,
    forc: np.ndarray,
    x0: np.ndarray,
    p0: np.ndarray,
    q_mat: np.ndarray,
    r_mat: np.ndarray,
    params: ProcessParameters,
):
    return assimilate_batch(
        obs,
        forc,
        x0[None, :].copy(),
        p0[None, :, :].copy(),
        q_mat[None, :, :].copy(),
        r_mat[None, :, :, :].copy(),
        params,
        state_bounds=STATE_BOUNDS,
    )


def _metrics_for_col(df: pd.DataFrame, col: str) -> dict:
    if len(df) < 2:
        return {"n_obs": int(len(df)), "n_fields": int(df["field_id"].nunique()) if len(df) else 0}
    t = df["measured_cwc_g_cm2"].to_numpy(float)
    p = df[col].to_numpy(float)
    err = p - t
    ss_tot = float(np.sum((t - t.mean()) ** 2))
    sp = float(spearmanr(t, p).statistic) if len(t) >= 3 and np.std(t) > 0 and np.std(p) > 0 else float("nan")
    return {
        "n_obs": int(len(df)),
        "n_fields": int(df["field_id"].nunique()),
        "rmse_g_cm2": float(np.sqrt(np.mean(err ** 2))),
        "mae_g_cm2": float(np.mean(np.abs(err))),
        "bias_g_cm2": float(np.mean(err)),
        "r2": float(1.0 - np.sum(err ** 2) / ss_tot) if ss_tot > 0 else float("nan"),
        "spearman": sp,
    }


def _field_bootstrap_delta_rmse(
    df: pd.DataFrame, col_base: str, col_cand: str, *, n_boot: int, seed: int
) -> dict:
    """delta = RMSE(base) - RMSE(cand); positive favors cand. Resamples whole fields."""
    if len(df) < 3 or df["field_id"].nunique() < 2:
        return {"n_obs": int(len(df)), "n_fields": int(df["field_id"].nunique()) if len(df) else 0}
    y = df["measured_cwc_g_cm2"].to_numpy(float)
    se_b = (df[col_base].to_numpy(float) - y) ** 2
    se_c = (df[col_cand].to_numpy(float) - y) ** 2
    fields = df["field_id"].to_numpy()
    uniq = np.unique(fields)
    groups = [np.flatnonzero(fields == f) for f in uniq]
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
        "n_fields": int(n_g),
        "rmse_base": float(np.sqrt(np.mean(se_b))),
        "rmse_cand": float(np.sqrt(np.mean(se_c))),
        "delta_rmse": obs_delta,
        "ci95_lower": float(np.percentile(deltas, 2.5)),
        "ci95_upper": float(np.percentile(deltas, 97.5)),
    }


def _field_bootstrap_equiv(df: pd.DataFrame, col: str, *, margin: float, n_boot: int, seed: int) -> dict:
    if len(df) < 3 or df["field_id"].nunique() < 2:
        return {"n_obs": int(len(df)), "n_fields": int(df["field_id"].nunique()) if len(df) else 0}
    err = df[col].to_numpy(float) - df["measured_cwc_g_cm2"].to_numpy(float)
    fields = df["field_id"].to_numpy()
    uniq = np.unique(fields)
    groups = [np.flatnonzero(fields == f) for f in uniq]
    rng = np.random.default_rng(seed)
    means = np.empty(n_boot, dtype=np.float64)
    n_g = len(groups)
    for r in range(n_boot):
        pick = rng.integers(0, n_g, size=n_g)
        idx = np.concatenate([groups[int(k)] for k in pick])
        means[r] = float(np.mean(err[idx]))
    lo90, hi90 = float(np.percentile(means, 5.0)), float(np.percentile(means, 95.0))
    lo95, hi95 = float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))
    return {
        "margin_g_cm2": float(margin),
        "mean_bias_g_cm2": float(np.mean(err)),
        "ci90": [lo90, hi90],
        "ci95": [lo95, hi95],
        "tost_equiv_90_pass": bool(lo90 >= -margin and hi90 <= margin),
        "ci95_within_margin": bool(lo95 >= -margin and hi95 <= margin),
    }


def _summarize(df: pd.DataFrame, *, n_boot: int, seed: int) -> dict:
    return {
        "n_obs": int(len(df)),
        "n_fields": int(df["field_id"].nunique()) if len(df) else 0,
        "crops": sorted(df["CROP"].dropna().astype(str).unique().tolist()) if len(df) else [],
        "metrics": {
            "single_date": _metrics_for_col(df, "single_cwc_g_cm2"),
            "linear_interp_lodo": _metrics_for_col(df, "lin_interp_lodo_cwc_g_cm2"),
            "smooth_lodo": _metrics_for_col(df, "smooth_lodo_cwc_g_cm2"),
            "smooth_all_visible": _metrics_for_col(df, "smooth_all_cwc_g_cm2"),
        },
        "delta_rmse_lin_minus_smooth_lodo": _field_bootstrap_delta_rmse(
            df, "lin_interp_lodo_cwc_g_cm2", "smooth_lodo_cwc_g_cm2", n_boot=n_boot, seed=seed
        ),
        "delta_rmse_single_minus_smooth_lodo": _field_bootstrap_delta_rmse(
            df, "single_cwc_g_cm2", "smooth_lodo_cwc_g_cm2", n_boot=n_boot, seed=seed + 1
        ),
        "equivalence_smooth_lodo": _field_bootstrap_equiv(
            df, "smooth_lodo_cwc_g_cm2", margin=EQUIV_MARGIN_G_CM2, n_boot=n_boot, seed=seed + 2
        ),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pred-csv", type=Path, default=DEFAULT_PRED_CSV)
    ap.add_argument("--weather-cache", type=Path, default=DEFAULT_WEATHER_CACHE)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--n-boot", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-fields", type=int, default=None, help="Limit number of fields (smoke test only).")
    ap.add_argument("--smoke", action="store_true", help="Run a 2-field smoke test only.")
    args = ap.parse_args()

    if args.out_dir.exists():
        raise FileExistsError(f"Refusing to overwrite {args.out_dir}")
    args.out_dir.mkdir(parents=True)

    t0 = time.perf_counter()
    agg, fields = _load_multidate_fields(args.pred_csv)
    if args.smoke:
        fields = fields[:2]
    elif args.max_fields is not None:
        fields = fields[: args.max_fields]
    agg = agg[agg["field_id"].isin(fields)].copy()
    print(f"Loaded {len(fields)} multi-date SMAPVEX16 fields, {len(agg)} field-date obs.", flush=True)

    # Same untuned physical prior as run_real_h2.py / run_real_h2_kfold.py
    params = ProcessParameters()
    x0 = np.array([0.8, 0.015, 0.6], dtype=np.float64)
    p0 = np.diag([1.0, 0.005 ** 2, 0.2 ** 2]).astype(np.float64)
    q_mat = np.diag([0.04 ** 2, 0.001 ** 2, 0.03 ** 2]).astype(np.float64)
    r_base = np.diag([0.45 ** 2, 0.005 ** 2]).astype(np.float64)

    rows: list[dict] = []
    for fid in fields:
        sub = agg[agg["field_id"] == fid].sort_values("ground_date").reset_index(drop=True)
        d0 = sub["ground_date"].min() - pd.Timedelta(days=14)
        d1 = sub["ground_date"].max() + pd.Timedelta(days=7)
        forc, dates = _build_field_forcing(
            fid, float(sub["latitude"].mean()), float(sub["longitude"].mean()), d0, d1, args.weather_cache
        )
        t_len = len(dates)
        obs = np.full((1, t_len, 2), np.nan, dtype=np.float64)
        day_idx = np.array([(d - d0).days for d in sub["ground_date"]], dtype=int)
        for k, ti in enumerate(day_idx):
            obs[0, ti, 0] = float(sub.loc[k, "pred_lai"])
            obs[0, ti, 1] = float(sub.loc[k, "pred_cw_cm"])
        r_mat = np.broadcast_to(r_base, (t_len, 2, 2)).copy()

        # Panel A: all dates visible
        run_all = _run_smoother(obs, forc, x0, p0, q_mat, r_mat, params)
        cwc_vals = sub["pred_cwc_g_cm2"].to_numpy(float)

        for k, ti in enumerate(day_idx):
            keep = np.delete(np.arange(len(day_idx)), k)
            lin_lodo = float(np.interp(float(ti), day_idx[keep].astype(float), cwc_vals[keep]))

            obs_masked = obs.copy()
            obs_masked[0, ti, :] = np.nan
            run_lodo = _run_smoother(obs_masked, forc, x0, p0, q_mat, r_mat, params)
            lai_sm_lodo = float(run_lodo.smoothed_state[0, ti + 1, 0])
            cw_sm_lodo = float(run_lodo.smoothed_state[0, ti + 1, 1])
            lai_sm_all = float(run_all.smoothed_state[0, ti + 1, 0])
            cw_sm_all = float(run_all.smoothed_state[0, ti + 1, 1])

            rows.append({
                "field_id": fid,
                "CROP": str(sub.loc[k, "CROP"]),
                "ground_date": sub.loc[k, "ground_date"].strftime("%Y-%m-%d"),
                "day_idx": int(ti),
                "is_interior": bool(0 < k < len(day_idx) - 1),
                "n_dates_field": int(len(day_idx)),
                "measured_cwc_g_cm2": float(sub.loc[k, "measured_cwc_g_cm2"]),
                "single_cwc_g_cm2": float(cwc_vals[k]),
                "lin_interp_lodo_cwc_g_cm2": lin_lodo,
                "smooth_lodo_cwc_g_cm2": lai_sm_lodo * cw_sm_lodo,
                "smooth_all_cwc_g_cm2": lai_sm_all * cw_sm_all,
            })

    res_df = pd.DataFrame(rows)
    res_df.to_csv(args.out_dir / "h3_lodo_predictions.csv", index=False)

    non_canola = res_df[res_df["CROP"].str.lower() != "canola"].copy()
    all_sum = _summarize(res_df, n_boot=args.n_boot, seed=args.seed)
    nc_sum = _summarize(non_canola, n_boot=args.n_boot, seed=args.seed + 10)

    d_info = all_sum["delta_rmse_lin_minus_smooth_lodo"]
    if "ci95_lower" in d_info:
        if d_info["ci95_lower"] > 0:
            verdict = "H3_PASS_PENDING_EQUIVALENCE"
        elif d_info["ci95_upper"] < 0:
            verdict = "H3_REJECTED"
        else:
            verdict = "H3_INCONCLUSIVE"
    else:
        verdict = "SMOKE_ONLY"

    out = {
        "pred_csv": str(args.pred_csv),
        "smoke": bool(args.smoke),
        "n_fields": int(len(fields)),
        "equivalence_margin_g_cm2": EQUIV_MARGIN_G_CM2,
        "verdict_primary_all_fields": verdict,
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "with_canola_all_fields": all_sum,
        "without_canola": nc_sum,
    }
    (args.out_dir / "summary.json").write_text(json.dumps(out, indent=2, allow_nan=False) + "\n")
    print(f"Verdict: {verdict} | Wrote {args.out_dir / 'summary.json'} in {out['elapsed_s']}s", flush=True)


if __name__ == "__main__":
    main()
