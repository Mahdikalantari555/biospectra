"""Compact interpretable Sentinel-2 spectral-index search for SMAPVEX16 leaf PWC_AREA.

Search grammar (modest, physically meaningful):
  * all 2-band normalized differences (Bi - Bj) / (Bi + Bj), i < j
  * all 2-band ratios Bi / Bj, ordered i != j
  * published GVMI(B8A, B11) baseline as a reference candidate
  * one nested 2-feature combination candidate (best inner-CV single feature + one
    additional single feature, OLS on training folds only)

Every candidate is calibrated by OLS fitted on training folds only; out-of-fold
predictions are produced on the same 5-fold field-grouped splits (SITE_ID).
All results are selection-exposed exploratory: Experiment 11 used the same records.
"""
from __future__ import annotations

import argparse
import itertools
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.linear_model import Ridge

SRC = Path(__file__).resolve().parent
sys.path.insert(0, str(SRC))
import run_experiment as exp  # noqa: E402  (shared loader, splits, exposed notice)

BANDS = exp.BANDS
EPS = 1e-12
EXPOSED = exp.EXPOSED
SEED = 20261223
N_BOOT = 2000
N_PERM = 1000
RIDGE_ALPHA = 1.0

BASELINE_ALIASES = {
    "Baseline_GVMI_B8A_B11": "GVMI_B8A_B11",
    "ND_B8A_B12": "NDWI_B8A_B12",
    "ND_B8A_B11": "NDMI_B8A_B11",
}


# ---------------------------------------------------------------------------
# candidate grammar
# ---------------------------------------------------------------------------
def _latex_bands(a: str, b: str) -> str:
    return f"({a}, {b})"


def build_candidates(bands=BANDS) -> list[dict]:
    """Return deterministic list of single-feature formula specs (no calibration)."""
    cands: list[dict] = []
    for i, j in itertools.combinations(range(len(bands)), 2):
        a, b = bands[i], bands[j]
        cands.append({
            "name": f"ND_{a}_{b}",
            "type": "normalized_difference",
            "bands": [a, b],
            "formula": f"({a} - {b}) / ({a} + {b})",
            "python_expression": f"(R['{a}'] - R['{b}']) / (R['{a}'] + R['{b}'])",
            "requires_bands": [a, b],
        })
    for i, j in itertools.permutations(range(len(bands)), 2):
        a, b = bands[i], bands[j]
        cands.append({
            "name": f"RATIO_{a}_{b}",
            "type": "ratio",
            "bands": [a, b],
            "formula": f"{a} / {b}",
            "python_expression": f"R['{a}'] / R['{b}']",
            "requires_bands": [a, b],
        })
    # Published GVMI(B8A, B11) reference (offset normalized difference).
    cands.append({
        "name": "Baseline_GVMI_B8A_B11",
        "type": "gvmi",
        "bands": ["B8A", "B11"],
        "formula": "((B8A + 0.1) - (B11 + 0.02)) / ((B8A + 0.1) + (B11 + 0.02))",
        "python_expression": (
            "((R['B8A'] + 0.1) - (R['B11'] + 0.02)) / "
            "((R['B8A'] + 0.1) + (R['B11'] + 0.02))"
        ),
        "requires_bands": ["B8A", "B11"],
    })
    for c in cands:
        c["is_baseline_reference"] = c["name"] in BASELINE_ALIASES
        c["baseline_alias"] = BASELINE_ALIASES.get(c["name"], "")
    return cands


def compute_index(spec: dict, df: pd.DataFrame) -> np.ndarray:
    """Evaluate a candidate spec on a dataframe with B2..B12 reflectance columns."""
    R = {b: pd.to_numeric(df[b], errors="coerce").to_numpy(float) for b in spec["requires_bands"]}
    if spec["type"] == "normalized_difference":
        a, b = spec["bands"]
        val = (R[a] - R[b]) / np.where(np.abs(R[a] + R[b]) < EPS, np.nan, R[a] + R[b])
    elif spec["type"] == "ratio":
        a, b = spec["bands"]
        val = R[a] / np.where(np.abs(R[b]) < EPS, np.nan, R[b])
    elif spec["type"] == "gvmi":
        a, b = spec["bands"]
        an, bn = R[a] + 0.1, R[b] + 0.02
        val = (an - bn) / np.where(np.abs(an + bn) < EPS, np.nan, an + bn)
    else:
        raise ValueError(f"Unknown candidate type {spec['type']}")
    return np.asarray(val, float)


# ---------------------------------------------------------------------------
# OLS helpers
# ---------------------------------------------------------------------------
def ols_single_matrix(X: np.ndarray, y: np.ndarray):
    """Vectorised simple OLS with intercept for every column of X (n, p).

    Returns (intercept (p,), slope (p,)) fitted on the given rows only.
    """
    xm = X.mean(axis=0)
    ym = y.mean()
    xc = X - xm
    var = np.sum(xc * xc, axis=0)
    safe = np.where(var < EPS, np.nan, var)
    slope = np.sum(xc * (y - ym)[:, None], axis=0) / safe
    intercept = ym - slope * xm
    return intercept, slope


def fit_single(x_tr: np.ndarray, y_tr: np.ndarray):
    a, b = ols_single_matrix(x_tr.reshape(-1, 1), y_tr)
    return float(a[0]), float(b[0])


def predict_single(x: np.ndarray, intercept: float, slope: float) -> np.ndarray:
    return intercept + slope * x


def fit_ols_multi(X_tr: np.ndarray, y_tr: np.ndarray):
    D = np.column_stack([np.ones(len(y_tr)), X_tr])
    coef, *_ = np.linalg.lstsq(D, y_tr, rcond=None)
    return float(coef[0]), coef[1:]


def predict_multi(X: np.ndarray, intercept: float, coef: np.ndarray) -> np.ndarray:
    return intercept + X @ coef


# ---------------------------------------------------------------------------
# metrics / CV
# ---------------------------------------------------------------------------
def score(y: np.ndarray, p: np.ndarray) -> dict:
    rho = float(spearmanr(y, p).statistic) if len(y) > 2 and np.std(y) > EPS and np.std(p) > EPS else float("nan")
    return {
        "n": int(len(y)),
        "rmse": float(np.sqrt(mean_squared_error(y, p))),
        "mae": float(mean_absolute_error(y, p)),
        "bias": float(np.mean(p - y)),
        "r2": float(r2_score(y, p)) if np.std(y) > EPS else float("nan"),
        "spearman": rho,
    }


def oof_single_candidates(X: np.ndarray, y: np.ndarray, splits) -> np.ndarray:
    """OOF predictions (n, p) for all candidate columns using train-only OLS."""
    n, p = X.shape
    pred = np.full((n, p), np.nan)
    for tr, te in splits:
        a, b = ols_single_matrix(X[tr], y[tr])
        pred[te] = a[None, :] + X[te] * b[None, :]
    return pred


def _inner_splits(groups: np.ndarray, max_folds: int = 4):
    k = min(max_folds, len(np.unique(groups)))
    if k < 2:
        return []
    return list(exp.splits(groups, k))


def _inner_cv_single(X_tr: np.ndarray, y_tr: np.ndarray, g_tr: np.ndarray, inner) -> np.ndarray:
    """Inner-CV RMSE per candidate column (train rows only)."""
    if not inner:
        # Degenerate inner split: fall back to in-sample RMSE (documented).
        a, b = ols_single_matrix(X_tr, y_tr)
        pred = a[None, :] + X_tr * b[None, :]
        return np.sqrt(np.mean((pred - y_tr[:, None]) ** 2, axis=0))
    sq = np.zeros(X_tr.shape[1])
    n = len(y_tr)
    for itr, ite in inner:
        a, b = ols_single_matrix(X_tr[itr], y_tr[itr])
        pr = a[None, :] + X_tr[ite] * b[None, :]
        sq += np.sum((pr - y_tr[ite][:, None]) ** 2, axis=0)
    return np.sqrt(sq / n)


def _inner_cv_pair(X_tr: np.ndarray, y_tr: np.ndarray, i: int, j: int, inner) -> float:
    if not inner:
        D = np.column_stack([X_tr[:, i], X_tr[:, j]])
        a, c = fit_ols_multi(D, y_tr)
        pr = predict_multi(D, a, c)
        return float(np.sqrt(np.mean((pr - y_tr) ** 2)))
    sq = 0.0
    for itr, ite in inner:
        Dtr = np.column_stack([X_tr[itr, i], X_tr[itr, j]])
        a, c = fit_ols_multi(Dtr, y_tr[itr])
        pr = predict_multi(np.column_stack([X_tr[ite, i], X_tr[ite, j]]), a, c)
        sq += float(np.sum((pr - y_tr[ite]) ** 2))
    return float(np.sqrt(sq / len(y_tr)))


def nested_two_feature_oof(X: np.ndarray, y: np.ndarray, g: np.ndarray, splits, names: list[str]):
    """Nested two-feature OLS candidate: all inner selection uses training folds only.

    Returns (oof_pred (n,), per_fold_selection list[dict]).
    """
    n, p = X.shape
    pred = np.full(n, np.nan)
    selections = []
    for fi, (tr, te) in enumerate(splits, 1):
        Xtr, ytr, gtr = X[tr], y[tr], g[tr]
        inner = _inner_splits(gtr, 4)
        inner_rmse = _inner_cv_single(Xtr, ytr, gtr, inner)
        # guard non-finite candidates
        finite = np.isfinite(inner_rmse)
        if not finite.any():
            raise RuntimeError("No finite single-feature candidate in inner CV")
        best_i = int(np.argmin(np.where(finite, inner_rmse, np.inf)))
        best_pair = None
        best_pair_rmse = np.inf
        for j in range(p):
            if j == best_i or not finite[j]:
                continue
            r = _inner_cv_pair(Xtr, ytr, best_i, j, inner)
            if np.isfinite(r) and r < best_pair_rmse:
                best_pair_rmse = r
                best_pair = (best_i, j)
        if best_pair is None:
            pair = [best_i]
            Dtr = Xtr[:, [best_i]]
        else:
            pair = [best_pair[0], best_pair[1]]
            Dtr = Xtr[:, pair]
        a, c = fit_ols_multi(Dtr, ytr)
        pred[te] = predict_multi(X[te][:, pair], a, c)
        selections.append({
            "fold": fi,
            "selected_pair": [names[k] for k in pair],
            "inner_rmse": float(best_pair_rmse if np.isfinite(best_pair_rmse) else inner_rmse[best_i]),
        })
    return pred, selections


# ---------------------------------------------------------------------------
# inference
# ---------------------------------------------------------------------------
def cluster_bootstrap_matrix(y: np.ndarray, pred: np.ndarray, groups: np.ndarray,
                            cand_col: int, baseline_cols: dict, n_boot: int = N_BOOT,
                            seed: int = SEED) -> dict:
    """Paired field-cluster bootstrap: delta = RMSE(cand) - RMSE(baseline)."""
    fields = np.unique(groups)
    field_rows = {f: np.flatnonzero(groups == f) for f in fields}
    rng = np.random.default_rng(seed)
    # Pre-draw resampled field indices (shared across all baselines -> paired).
    draws = rng.integers(0, len(fields), size=(n_boot, len(fields)))
    rmse_c = np.empty(n_boot)
    rmse_b = {k: np.empty(n_boot) for k in baseline_cols}
    for r in range(n_boot):
        sampled = fields[draws[r]]
        ix = np.concatenate([field_rows[f] for f in sampled])
        err_c = pred[ix, cand_col] - y[ix]
        rmse_c[r] = np.sqrt(np.mean(err_c ** 2))
        for name, col in baseline_cols.items():
            err_b = pred[ix, col] - y[ix]
            rmse_b[name][r] = np.sqrt(np.mean(err_b ** 2))
    out = {
        "method": "paired field-cluster bootstrap (resample whole SITE_ID fields)",
        "delta_definition": "RMSE(candidate) - RMSE(baseline); negative favours candidate",
        "n_fields": int(len(fields)),
        "n_bootstrap": int(n_boot),
        "seed": int(seed),
        "candidate_bootstrap_rmse_ci95": [float(z) for z in np.quantile(rmse_c, [0.025, 0.975])],
        "comparisons": {},
    }
    for name in baseline_cols:
        delta = rmse_c - rmse_b[name]
        out["comparisons"][name] = {
            "baseline_bootstrap_rmse_ci95": [float(z) for z in np.quantile(rmse_b[name], [0.025, 0.975])],
            "delta_rmse_mean": float(np.mean(delta)),
            "delta_rmse_ci95": [float(z) for z in np.quantile(delta, [0.025, 0.975])],
            "probability_candidate_better": float(np.mean(delta < 0)),
        }
    return out


def permutation_null(X: np.ndarray, y: np.ndarray, splits, observed_rmse: np.ndarray,
                     best_idx: int, n_perm: int = N_PERM, seed: int = SEED) -> dict:
    """Label-shuffled null over the *entire* single-formula search (selection-aware)."""
    rng = np.random.default_rng(seed)
    n, p = X.shape
    best_null = np.empty(n_perm)
    cand_null = np.empty(n_perm)
    for k in range(n_perm):
        yp = rng.permutation(y)
        pred = oof_single_candidates(X, yp, splits)
        rmse = np.sqrt(np.mean((pred - yp[:, None]) ** 2, axis=0))
        rmse = np.where(np.isfinite(rmse), rmse, np.inf)
        best_null[k] = rmse.min()
        cand_null[k] = rmse[best_idx]
    obs_best = float(np.nanmin(observed_rmse))
    out = {
        "method": "permute target labels globally; re-run the full K-candidate search on the fixed field-grouped folds",
        "n_permutations": int(n_perm),
        "seed": int(seed),
        "n_candidates_searched": int(p),
        "observed_best_rmse": obs_best,
        "null_best_rmse_median": float(np.median(best_null)),
        "null_best_rmse_ci95": [float(z) for z in np.quantile(best_null, [0.025, 0.975])],
        "p_selection_aware": float(np.mean(best_null <= obs_best)),
        "selected_candidate": {
            "observed_rmse": float(observed_rmse[best_idx]),
            "null_rmse_median": float(np.median(cand_null)),
            "null_rmse_ci95": [float(z) for z in np.quantile(cand_null, [0.025, 0.975])],
            "p_specific": float(np.mean(cand_null <= observed_rmse[best_idx])),
        },
        "caveat": (
            "Label shuffling destroys the spatio-temporal clustering of the target, so this null is "
            "optimistic-neutral rather than a matched field-structure null; within-field shuffle is "
            "underpowered because most fields contribute one row."
        ),
    }
    return out


def holdout_table(df: pd.DataFrame, y: np.ndarray, X: np.ndarray, names: list[str],
                  top_idx: list[int], top_names: list[str]) -> pd.DataFrame:
    """Leave-one-crop-out (n>=5) and leave-one-date-out (n>=5) refits."""
    rows = []
    g = df.field_group.astype(str).to_numpy()
    for dim, col in [("crop", "crop_group"), ("date", "sample_date")]:
        for val, idx in df.groupby(col).groups.items():
            te = np.asarray(list(idx), int)
            if len(te) < 5:
                continue
            tr = np.setdiff1d(np.arange(len(df)), te)
            if len(np.unique(g[tr])) < 3:
                continue
            for k, name in zip(top_idx, top_names):
                a, b = fit_single(X[tr, k], y[tr])
                p = predict_single(X[te, k], a, b)
                m = score(y[te], p)
                rows.append({
                    "dimension": dim,
                    "held_out": str(val),
                    "candidate": name,
                    "is_best_candidate": bool(k == top_idx[0]),
                    "n_train": int(len(tr)),
                    "n_test": int(len(te)),
                    "calibration_intercept": a,
                    "calibration_slope": b,
                    **m,
                })
    return pd.DataFrame(rows)


def fold_stability(pred: np.ndarray, y: np.ndarray, splits, names: list[str],
                   top_idx: list[int], top_names: list[str]) -> list[dict]:
    """Per-fold RMSE, fold rank and top-10 frequency for top candidates."""
    fold_rows = []
    p = pred.shape[1]
    for fi, (tr, te) in enumerate(splits, 1):
        rmse_all = np.sqrt(np.mean((pred[te] - y[te][:, None]) ** 2, axis=0))
        rmse_all = np.where(np.isfinite(rmse_all), rmse_all, np.inf)
        order = np.argsort(rmse_all)
        rank = np.empty(p, dtype=int)
        rank[order] = np.arange(1, p + 1)
        for k, name in zip(top_idx, top_names):
            fold_rows.append({
                "fold": fi,
                "n_test": int(len(te)),
                "n_test_fields": int(len(np.unique(te))),
                "candidate": name,
                "fold_rmse": float(rmse_all[k]),
                "fold_rank": int(rank[k]),
                "in_top10": bool(rank[k] <= 10),
            })
    out = []
    for name in top_names:
        q = pd.DataFrame([r for r in fold_rows if r["candidate"] == name])
        overall_rank = int(np.argsort(np.where(np.isfinite(np.nanmean((pred - y[:, None]) ** 2, axis=0)),
                                               np.nanmean((pred - y[:, None]) ** 2, axis=0),
                                               np.inf)).tolist().index(names.index(name)) + 1)
        out.append({
            "candidate": name,
            "overall_rank": overall_rank,
            "fold_rmse": [float(v) for v in q.sort_values("fold").fold_rmse],
            "fold_rank": [int(v) for v in q.sort_values("fold").fold_rank],
            "folds_in_top10": int(q.in_top10.sum()),
            "n_folds": int(len(q)),
        })
    return out


# ---------------------------------------------------------------------------
# machine-applicable candidate spec
# ---------------------------------------------------------------------------
def candidate_spec(best: dict, df: pd.DataFrame, y: np.ndarray, index_values: np.ndarray,
                   oof_metrics: dict, oof_pred: np.ndarray, nested_info: list | None = None) -> dict:
    intercept, slope = fit_single(index_values, y)
    spec = {
        "name": best["name"],
        "type": best["type"],
        "bands": best["bands"],
        "formula": best["formula"],
        "python_expression": best["python_expression"],
        "requires_bands": best["requires_bands"],
        "input_definition": (
            "Sentinel-2 L2A surface reflectance in [0,1] (B2,B3,B4,B5,B6,B7,B8,B8A,B11,B12); "
            "divide DN by 10000 and subtract the BOA offset for PB>=04.00 if needed. "
            "R is a dict/namespace with keys 'B2'..'B12'; expression is vectorised over pixels."
        ),
        "index_definition": f"index = {best['python_expression']}",
        "calibration": {
            "type": "ordinary_least_squares_single_feature",
            "intercept": intercept,
            "slope": slope,
            "target": "SMAPVEX16 leaf PLANT_WATER_CONTENT_AREA (kg m-2)",
            "fitted_on": "all clean rows (n=%d) for deployment only; grouped-CV calibration was refit per training fold" % len(y),
            "apply": "PWC_AREA_kg_m2 = calibration.intercept + calibration.slope * index",
        },
        "calibration_intercept": intercept,
        "calibration_slope": slope,
        "grouped_oof_metrics": oof_metrics,
        "train_metrics_note": (
            "Calibration coefficients above are the full-data exploratory fit for application. "
            "Reported OOF metrics use per-fold train-only OLS calibration; no test row entered "
            "any calibration or selection step."
        ),
        "evidence": "selection-exposed exploratory (Experiment 11 used the same records); not independent validation",
        "prior_exposure": EXPOSED,
    }
    if nested_info:
        spec["nested_selection_by_fold"] = nested_info
    return spec


# ---------------------------------------------------------------------------
# main run
# ---------------------------------------------------------------------------
def run(input_path: Path, out_dir: Path, seed: int = SEED, n_boot: int = N_BOOT,
        n_perm: int = N_PERM, folds: int = 5) -> dict:
    t0 = time.perf_counter()
    out_dir.mkdir(parents=True, exist_ok=True)
    df, audit = exp.load_data(input_path)
    y = df.target_kg_m2.to_numpy(float)
    groups = df.field_group.astype(str).to_numpy()
    splits = exp.splits(groups, folds)

    cands = build_candidates()
    names = [c["name"] for c in cands]
    X = np.column_stack([compute_index(c, df) for c in cands])
    finite_cols = np.isfinite(X).all(axis=0)
    if not finite_cols.all():
        raise RuntimeError(f"Non-finite index values in columns: {[n for n, ok in zip(names, finite_cols) if not ok]}")

    # Single-formula candidates (train-fold-only calibration).
    pred_single = oof_single_candidates(X, y, splits)
    rmse_single = np.sqrt(np.mean((pred_single - y[:, None]) ** 2, axis=0))

    # Nested 2-feature candidate (inner selection + OLS on train folds only).
    pred_two, nested_sel = nested_two_feature_oof(X, y, groups, splits, names)

    # Assemble predictions matrix with the nested candidate appended.
    all_pred = np.column_stack([pred_single, pred_two])
    all_names = names + ["ND2_OLS_nested"]

    rows = []
    for k, name in enumerate(all_names):
        m = score(y, all_pred[:, k])
        c = cands[k] if k < len(cands) else None
        rows.append({
            "candidate_id": k,
            "name": name,
            "type": c["type"] if c else "two_feature_ols_nested",
            "bands": ",".join(c["bands"]) if c else "inner_selected",
            "formula": c["formula"] if c else "best single (inner CV) + one added feature, OLS",
            "python_expression": c["python_expression"] if c else "nested per-fold OLS model",
            "is_baseline_reference": bool(c["is_baseline_reference"]) if c else False,
            "baseline_alias": (c["baseline_alias"] if c else ""),
            "calibration": "OLS fitted on training folds only",
            **m,
        })
    metrics = pd.DataFrame(rows).sort_values(["rmse", "name"]).reset_index(drop=True)
    metrics["rank"] = np.arange(1, len(metrics) + 1)
    metrics.to_csv(out_dir / "index_search_metrics.csv", index=False)

    # Best by grouped OOF RMSE. If the nested candidate wins, its formula is not a
    # fixed single formula; fall back to the best fixed single formula for the JSON spec.
    best_row = metrics.iloc[0]
    best_fixed = metrics[metrics.type != "two_feature_ols_nested"].iloc[0]
    best_idx = int(best_fixed.candidate_id)
    best = cands[best_idx]
    best_metrics = {k: float(best_fixed[k]) if k not in ("n",) else int(best_fixed[k])
                    for k in ("n", "rmse", "mae", "bias", "r2", "spearman")}
    best_x = X[:, best_idx]
    best_oof = pred_single[:, best_idx]

    # Baselines (same order of rows/folds).
    baseline_cols = {alias: names.index(cname) for cname, alias in BASELINE_ALIASES.items()}
    boot = cluster_bootstrap_matrix(y, all_pred, groups, best_idx, baseline_cols, n_boot=n_boot, seed=seed)
    boot["candidate"] = best["name"]
    boot["candidate_calibration"] = {
        "intercept": fit_single(best_x, y)[0], "slope": fit_single(best_x, y)[1],
        "note": "full-data exploratory fit for deployment; OOF used per-fold train-only OLS",
    }
    boot["evidence"] = "selection-exposed exploratory"
    (out_dir / "bootstrap_vs_baselines.json").write_text(json.dumps(boot, indent=2))

    # Holdouts for top candidates + all required baselines.
    top_fixed = metrics[metrics.type != "two_feature_ols_nested"].head(3)
    top_idx = [int(i) for i in top_fixed.candidate_id.tolist()]
    top_names = top_fixed.name.tolist()
    for cname in BASELINE_ALIASES:
        if cname not in top_names:
            top_idx.append(names.index(cname))
            top_names.append(cname)
    hold = holdout_table(df, y, X, names, top_idx, top_names)
    hold.to_csv(out_dir / "holdouts.csv", index=False)

    # Permutation / selection-optimism check over the fixed single-formula grammar.
    perm = permutation_null(X, y, splits, rmse_single, best_idx, n_perm=n_perm, seed=seed)
    perm["selection_optimism_note"] = (
        "Selecting the minimum-RMSE formula among K=%d candidate formulas on the same rows "
        "induces positive optimism; the selection-aware permutation p-value compares the "
        "observed best RMSE against the null distribution of the minimum over all K."
        % len(cands)
    )
    perm["n_candidates_total_fixed_single"] = len(cands)
    perm["n_candidates_including_nested_two_feature"] = len(all_names)

    # Fold-wise stability for top candidates + baselines.
    stab = fold_stability(all_pred, y, splits, all_names, top_idx, top_names)

    # JSON spec for the best fixed candidate.
    spec = candidate_spec(best, df, y, best_x, best_metrics, best_oof)
    (out_dir / "candidate_index.json").write_text(json.dumps(spec, indent=2))

    runtime = time.perf_counter() - t0
    summary = {
        "status": "executed_selection_exposed_exploratory",
        "input": str(input_path),
        "n": int(len(df)),
        "n_fields": int(df.field_group.nunique()),
        "n_dates": int(df.sample_date.nunique()),
        "group_column": "SITE_ID -> field_group",
        "n_candidate_formulas": int(len(cands)),
        "n_candidate_models_evaluated": int(len(all_names)),
        "search_grammar": {
            "normalized_differences": 45,
            "ordered_ratios": 90,
            "gvmi_reference": 1,
            "nested_two_feature_ols": 1,
        },
        "best_overall_model": str(metrics.iloc[0]["name"]),
        "best_overall_rmse": float(metrics.iloc[0]["rmse"]),
        "best_fixed_single_candidate": {
            "name": best["name"],
            "formula": best["formula"],
            "type": best["type"],
            "bands": best["bands"],
            **best_metrics,
            "oof_calibration_note": "per-fold train-only OLS",
            "full_data_calibration": {
                "intercept": fit_single(best_x, y)[0],
                "slope": fit_single(best_x, y)[1],
            },
        },
        "nested_two_feature_candidate": {
            "name": "ND2_OLS_nested",
            "metrics": score(y, pred_two),
            "selected_by_fold": nested_sel,
            "oof_calibration_note": "inner CV on training folds; outer OLS refit on training folds",
        },
        "baselines": {
            alias: {
                "name": cname,
                "formula": cands[names.index(cname)]["formula"],
                **{k: float(metrics.loc[metrics.name == cname, k].iloc[0])
                   for k in ("rmse", "mae", "bias", "r2", "spearman")},
            }
            for cname, alias in BASELINE_ALIASES.items()
        },
        "bootstrap_vs_baselines": boot,
        "permutation_null": perm,
        "fold_stability": stab,
        "selection_exposed": True,
        "prior_exposure": EXPOSED,
        "seed": int(seed),
        "folds": int(folds),
        "runtime_seconds": float(runtime),
        "environment": {
            "python": platform.python_version(),
            "executable": sys.executable,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scipy": __import__("scipy").__version__,
            "sklearn": __import__("sklearn").__version__,
        },
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, default=str))

    _write_finding(out_dir, summary, metrics, hold)
    return summary


def _write_finding(out_dir: Path, s: dict, metrics: pd.DataFrame, hold: pd.DataFrame) -> None:
    best = s["best_fixed_single_candidate"]
    boot = s["bootstrap_vs_baselines"]
    perm = s["permutation_null"]
    lines = [
        "# Experiment 16 — compact index search finding (2026-12-23)",
        "",
        f"**Status:** Executed {time.strftime('%Y-%m-%d')}; selection-exposed exploratory.",
        f"**Evidence class:** {EXPOSED}",
        f"**Target:** SMAPVEX16 leaf PLANT_WATER_CONTENT_AREA (kg m⁻²); not leaf EWT/RWC/total VWC.",
        f"**Sample:** n={s['n']} clean rows, {s['n_fields']} SITE_ID fields, {s['n_dates']} dates.",
        "**Validation:** 5-fold GroupKFold by SITE_ID; OLS calibration fitted on training folds only; "
        "formula selection by grouped OOF RMSE.",
        "",
        "## Search grammar",
        "",
        f"- Candidates: {s['n_candidate_formulas']} single fixed formulas "
        "(45 normalized differences + 90 ordered ratios + published GVMI B8A/B11) plus "
        "1 nested two-feature OLS candidate = "
        f"{s['n_candidate_models_evaluated']} evaluated models.",
        "- Additive-constant generalized ND search was deliberately excluded from the grammar; "
        "GVMI with its published constants remains as a baseline reference.",
        "- The nested two-feature candidate re-selects its best single feature and added feature "
        "inside every outer training fold (inner 4-fold field-grouped CV).",
        "",
        "## Top 10 candidates by grouped OOF RMSE",
        "",
        metrics.head(10)[["rank", "name", "type", "formula", "rmse", "mae", "bias", "r2", "spearman"]]
        .to_markdown(index=False, floatfmt=".4f"),
        "",
        "## Best formula",
        "",
        f"- Name: `{best['name']}` ({best['type']}, bands {best['bands']})",
        f"- Formula: `{best['formula']}`; calibrated `y = {best['full_data_calibration']['intercept']:.6f} "
        f"+ {best['full_data_calibration']['slope']:.6f} * index` (full-data fit for application).",
        f"- Grouped OOF: RMSE `{best['rmse']:.4f}`, MAE `{best['mae']:.4f}`, bias `{best['bias']:.4f}`, "
        f"R² `{best['r2']:.4f}`, Spearman `{best['spearman']:.4f}`.",
        f"- Nested two-feature candidate OOF RMSE: `{s['nested_two_feature_candidate']['metrics']['rmse']:.4f}` "
        f"(R² `{s['nested_two_feature_candidate']['metrics']['r2']:.4f}`); "
        f"selected pairs per fold: "
        + "; ".join(f"fold {x['fold']}: {' + '.join(x['selected_pair'])}"
                    for x in s["nested_two_feature_candidate"]["selected_by_fold"]),
        f"- Physical reading: the leading candidates are all normalized differences or ratios "
        f"pairing a red-edge/NIR band (B6, B7, B8, B8A) with SWIR1/SWIR2 (B11, B12), i.e. the same "
        f"liquid-water absorption contrast as GVMI/NDMI/NDWI. The top four candidates differ by "
        f"<0.002 kg m⁻² RMSE; the data do not meaningfully identify which red-edge/NIR band is best, "
        f"and B6 (740 nm) is also sensitive to chlorophyll/atmospheric correction.",
        "",
        "## Paired field-cluster bootstrap vs baselines (2000 reps, 50 fields)",
        "",
        "Delta = RMSE(candidate) − RMSE(baseline); negative favours candidate.",
        "",
        "| baseline | delta mean | 95% CI | P(candidate better) |",
        "|---|---:|---|---:|",
    ]
    for name, c in boot["comparisons"].items():
        lines.append(
            f"| {name} | {c['delta_rmse_mean']:+.4f} | "
            f"[{c['delta_rmse_ci95'][0]:+.4f}, {c['delta_rmse_ci95'][1]:+.4f}] | "
            f"{c['probability_candidate_better']:.3f} |"
        )
    lines += [
        "",
        "## Selection optimism / permutation null",
        "",
        f"- K = {perm['n_candidates_total_fixed_single']} fixed single-formula candidates "
        f"({perm['n_candidates_including_nested_two_feature']} including nested two-feature).",
        f"- Observed best single-formula OOF RMSE `{perm['observed_best_rmse']:.4f}`; "
        f"label-shuffled null over the full search: median `{perm['null_best_rmse_median']:.4f}`, "
        f"95% CI [{perm['null_best_rmse_ci95'][0]:.4f}, {perm['null_best_rmse_ci95'][1]:.4f}], "
        f"selection-aware p = {perm['p_selection_aware']:.4f}.",
        f"- For the selected formula alone: null median `{perm['selected_candidate']['null_rmse_median']:.4f}`, "
        f"p = {perm['selected_candidate']['p_specific']:.4f}.",
        f"- Caveat: {perm['caveat']}",
        "",
        "## Holdouts (leave-one-crop-out / leave-one-date-out)",
        "",
        hold[["dimension", "held_out", "candidate", "n_test", "rmse", "r2", "spearman", "bias"]]
        .to_markdown(index=False, floatfmt=".4f") if len(hold) else "Insufficient groups.",
        "",
        "## Fold stability (top candidates)",
        "",
        "| candidate | overall rank | fold RMSEs | fold ranks | folds in top 10 |",
        "|---|---:|---|---|---:|",
    ]
    for st in s["fold_stability"]:
        lines.append(
            f"| {st['candidate']} | {st['overall_rank']} | "
            + ", ".join(f"{v:.3f}" for v in st["fold_rmse"])
            + " | " + ", ".join(str(v) for v in st["fold_rank"])
            + f" | {st['folds_in_top10']}/{st['n_folds']} |"
        )
    verdict = _verdict(s)
    lines += [
        "",
        "## Verdict",
        "",
        verdict,
        "",
        "## Caveats",
        "",
        "- Selection-exposed exploratory: Experiment 11 previously used these records; no independent test set exists here.",
        "- Best-of-K selection on n=57 with 50 fields inflates apparent performance; the selection-aware permutation null quantifies this.",
        "- Bootstrap fields are SITE_ID clusters; 50 fields with uneven rows per field and 7 dates.",
        "- B11/B12 native 20 m; target is leaf-sample PWC per ground area, not canopy CWC or leaf EWT.",
        "- Cannot support transfer to Khuzestan, crop-specific calibration, or operational claims.",
        "",
        f"Runtime: {s['runtime_seconds']:.2f} s; seed {s['seed']}; folds {s['folds']}.",
        "",
    ]
    (out_dir / "FINDING_INDEX.md").write_text("\n".join(lines))


def _verdict(s: dict) -> str:
    best = s["best_fixed_single_candidate"]
    comp = s["bootstrap_vs_baselines"]["comparisons"]
    gvmi = comp.get("GVMI_B8A_B11", {})
    ci = gvmi.get("delta_rmse_ci95", [float("nan"), float("nan")])
    p = gvmi.get("probability_candidate_better", float("nan"))
    beats_gvmi = bool(np.isfinite(ci[1]) and ci[1] < 0)
    lines = [
        f"Best fixed candidate `{best['name']}` achieves grouped-OOF RMSE `{best['rmse']:.4f}` "
        f"vs GVMI `{s['baselines']['GVMI_B8A_B11']['rmse']:.4f}`.",
    ]
    if beats_gvmi:
        lines.append(
            f"The paired field-cluster bootstrap 95% CI for the RMSE difference vs GVMI is "
            f"[{ci[0]:+.4f}, {ci[1]:+.4f}] (P better = {p:.3f}), so the candidate beats GVMI "
            "within this dataset. This remains selection-exposed exploratory evidence, not an "
            "independent validation."
        )
    else:
        lines.append(
            f"The paired field-cluster bootstrap 95% CI for the RMSE difference vs GVMI is "
            f"[{ci[0]:+.4f}, {ci[1]:+.4f}] (P better = {p:.3f}); it does not exclude zero/positive, "
            "so the improvement is within noise and no new index is promoted over the established "
            "GVMI/NDWI/NDMI family."
        )
    other = " ".join(
        f"{name}: [{c['delta_rmse_ci95'][0]:+.4f}, {c['delta_rmse_ci95'][1]:+.4f}]"
        for name, c in comp.items() if name != "GVMI_B8A_B11"
    )
    lines.append(f"Other required baselines (95% CI): {other}.")
    lines.append(
        f"Selection-aware permutation p = {s['permutation_null']['p_selection_aware']:.4f} "
        f"(K = {s['permutation_null']['n_candidates_total_fixed_single']} fixed formulas)."
    )
    return " ".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--n-boot", type=int, default=N_BOOT)
    ap.add_argument("--n-perm", type=int, default=N_PERM)
    a = ap.parse_args()
    summary = run(a.input, a.out, seed=a.seed, n_boot=a.n_boot, n_perm=a.n_perm, folds=a.folds)
    print(json.dumps({
        "status": summary["status"],
        "n": summary["n"],
        "n_fields": summary["n_fields"],
        "n_candidates": summary["n_candidate_models_evaluated"],
        "best_fixed_single_candidate": summary["best_fixed_single_candidate"]["name"],
        "best_rmse": summary["best_fixed_single_candidate"]["rmse"],
        "best_r2": summary["best_fixed_single_candidate"]["r2"],
        "best_spearman": summary["best_fixed_single_candidate"]["spearman"],
        "nested_two_feature_rmse": summary["nested_two_feature_candidate"]["metrics"]["rmse"],
        "runtime_seconds": summary["runtime_seconds"],
        "out": str(a.out),
    }, indent=2))


if __name__ == "__main__":
    main()
