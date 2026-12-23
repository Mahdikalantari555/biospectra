"""Evolutionary symbolic regression & semi-empirical index search for SMAPVEX16 leaf PWC.

Uses gplearn (never pysr/Julia) with protected operators, 5-fold GroupKFold by SITE_ID,
train-only OLS calibration, semi-empirical bounded forms (generalized GVMI, 3-band
continuum depth), paired field-cluster bootstrap, leave-one-crop/date-out holdouts,
structure stability tracking, and a field-level permutation null test.

Evidence is explicitly selection-exposed exploratory (same SMAPVEX16 records as Exp 11/16).
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from gplearn.functions import make_function
from gplearn.genetic import SymbolicRegressor
from scipy.optimize import minimize
from scipy.stats import spearmanr
from sklearn.model_selection import GroupKFold

BANDS = ("B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12")
BAD_SITES = {"105r-4", "202r-3", "202r-4"}
EPS = 1e-6


# ---------------------------------------------------------------------------
# Protected gplearn operators
# ---------------------------------------------------------------------------
def _pdiv(x1, x2):
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(np.abs(x2) > EPS, x1 / x2, 1.0)


def _psqrt(x1):
    return np.sqrt(np.abs(x1) + EPS)


def _plog(x1):
    return np.log(np.abs(x1) + EPS)


def _sq(x1):
    return np.clip(x1, -1e3, 1e3) ** 2


def _pabs(x1):
    return np.abs(x1)


FN_DIV = make_function(function=_pdiv, name="pdiv", arity=2)
FN_SQRT = make_function(function=_psqrt, name="psqrt", arity=1)
FN_LOG = make_function(function=_plog, name="plog", arity=1)
FN_SQ = make_function(function=_sq, name="sq", arity=1)
FN_ABS = make_function(function=_pabs, name="pabs", arity=1)

FUNCTION_SET = ("add", "sub", "mul", FN_DIV, FN_SQRT, FN_LOG, FN_SQ, FN_ABS)


# ---------------------------------------------------------------------------
# Data loading & metrics
# ---------------------------------------------------------------------------
def load_clean_data(csv_path: Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    for col in ("latitude", "longitude", "PWC_AREA_kg_m2", "delta_days", "scl_class"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["ground_date"] = pd.to_datetime(df["ground_date"], errors="coerce").dt.date.astype("string")
    if "PLANT_TYPE" in df.columns:
        df = df[df["PLANT_TYPE"].astype(str).str.strip().str.lower().isin(["leaves", "leaf"])]
    df = df[~df["SITE_ID"].astype(str).str.strip().isin(BAD_SITES)]
    stage = pd.to_numeric(df["GROWTH_STAGE"], errors="coerce")
    canola = df["CROP"].astype(str).str.contains("canola", case=False, na=False)
    df = df[~(canola & stage.between(60, 69))]
    df = df[np.isfinite(df["PWC_AREA_kg_m2"]) & (df["PWC_AREA_kg_m2"] > 0)]
    df = df[df["delta_days"].abs().le(2)]
    df = df[df["scl_class"].isin([4, 5])]
    vals = df[list(BANDS)].apply(pd.to_numeric, errors="coerce").to_numpy(float)
    ok = np.isfinite(vals).all(axis=1) & ((vals >= -0.05) & (vals <= 1.2)).all(axis=1)
    df = df[ok].dropna(subset=["sample_id", "ground_date", "SITE_ID", "CROP"]).copy()
    df = df.drop_duplicates(["sample_id", "ground_date"]).reset_index(drop=True)
    return df


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    ok = np.isfinite(y_true) & np.isfinite(y_pred)
    n = int(ok.sum())
    if n < 3:
        return {"n": n, "rmse": float("nan"), "mae": float("nan"),
                "bias": float("nan"), "r2": float("nan"), "spearman": float("nan")}
    yt, yp = y_true[ok], y_pred[ok]
    err = yp - yt
    rmse = float(np.sqrt(np.mean(err ** 2)))
    mae = float(np.mean(np.abs(err)))
    bias = float(np.mean(err))
    ss_tot = float(np.sum((yt - yt.mean()) ** 2))
    r2 = float(1.0 - np.sum(err ** 2) / ss_tot) if ss_tot > 0 else float("nan")
    sp = float(spearmanr(yt, yp).statistic) if (np.std(yt) > 0 and np.std(yp) > 0) else float("nan")
    return {"n": n, "rmse": rmse, "mae": mae, "bias": bias, "r2": r2, "spearman": sp}


def fit_ols(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < 2 or np.std(x[ok]) < 1e-12:
        return float(np.nanmean(y)), 0.0
    xm, ym = x[ok].mean(), y[ok].mean()
    slope = float(np.sum((x[ok] - xm) * (y[ok] - ym)) / np.sum((x[ok] - xm) ** 2))
    intercept = float(ym - slope * xm)
    return intercept, slope


def paired_cluster_bootstrap(y_true, pred_a, pred_b, groups, n_boot=2000, seed=42) -> dict:
    """Paired bootstrap resampling SITE_ID clusters. Negative delta = A better than B."""
    rng = np.random.default_rng(seed)
    yt = np.asarray(y_true, float)
    pa = np.asarray(pred_a, float)
    pb = np.asarray(pred_b, float)
    g = np.asarray(groups)
    uniq = np.unique(g)
    idx_by_g = {u: np.where(g == u)[0] for u in uniq}
    deltas = []
    for _ in range(n_boot):
        draw = rng.choice(uniq, size=len(uniq), replace=True)
        idx = np.concatenate([idx_by_g[u] for u in draw])
        ra = np.sqrt(np.mean((pa[idx] - yt[idx]) ** 2))
        rb = np.sqrt(np.mean((pb[idx] - yt[idx]) ** 2))
        deltas.append(ra - rb)
    deltas = np.asarray(deltas, float)
    return {
        "n_boot": int(n_boot),
        "n_clusters": int(len(uniq)),
        "rmse_diff_mean": float(np.mean(deltas)),
        "ci95_low": float(np.quantile(deltas, 0.025)),
        "ci95_high": float(np.quantile(deltas, 0.975)),
        "p_better": float(np.mean(deltas < 0.0)),
    }


# ---------------------------------------------------------------------------
# Baseline & semi-empirical index functions
# ---------------------------------------------------------------------------
def gvmi_index(b_nir, b_swir, c1=0.1, c2=0.02):
    a = np.asarray(b_nir, float) + c1
    b = np.asarray(b_swir, float) + c2
    den = a + b
    return np.where(np.abs(den) > EPS, (a - b) / den, np.nan)


def nd_index(b1, b2):
    a = np.asarray(b1, float)
    b = np.asarray(b2, float)
    den = a + b
    return np.where(np.abs(den) > EPS, (a - b) / den, np.nan)


def continuum_depth_b11(b8a, b11, b12):
    # Linear continuum between B8A (865 nm) and B12 (2190 nm) evaluated at B11 (1610 nm)
    w = (1610.0 - 865.0) / (2190.0 - 865.0)
    cont = (1.0 - w) * np.asarray(b8a, float) + w * np.asarray(b12, float)
    return np.where(np.abs(cont) > EPS, 1.0 - np.asarray(b11, float) / cont, np.nan)


def fit_general_gvmi(b_nir, b_swir, y):
    def obj(params):
        c1, c2 = params
        z = gvmi_index(b_nir, b_swir, c1, c2)
        if not np.isfinite(z).all():
            return 1e9
        ic, sl = fit_ols(z, y)
        return float(np.mean((ic + sl * z - y) ** 2))
    res = minimize(obj, x0=[0.1, 0.02], bounds=[(0.0, 0.5), (0.0, 0.5)], method="L-BFGS-B")
    return float(res.x[0]), float(res.x[1])


# ---------------------------------------------------------------------------
# gplearn program -> safe Python expression using R['Bx']
# ---------------------------------------------------------------------------
def program_to_python_expr(program_str: str, feature_names: tuple[str, ...] = BANDS) -> str:
    """Convert gplearn's prefix string e.g. 'pdiv(sub(X4, X9), add(X4, X9))' to infix Python."""
    s = str(program_str).strip()

    def _parse(tokens: list[str]) -> str:
        tok = tokens.pop(0)
        if tok in ("add", "sub", "mul", "pdiv"):
            a = _parse(tokens)
            b = _parse(tokens)
            if tok == "add":
                return f"({a} + {b})"
            if tok == "sub":
                return f"({a} - {b})"
            if tok == "mul":
                return f"({a} * {b})"
            return f"pdiv({a}, {b})"
        if tok in ("psqrt", "plog", "sq", "pabs"):
            a = _parse(tokens)
            return f"{tok}({a})"
        m = re.fullmatch(r"X(\d+)", tok)
        if m:
            idx = int(m.group(1))
            return f"R['{feature_names[idx]}']"
        return tok

    raw_tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", s)
    return _parse(raw_tokens)


def eval_expr_on_bands(expr: str, R: dict[str, np.ndarray]) -> np.ndarray:
    """Safely evaluate a converted symbolic expression on band arrays."""
    ns = {"R": R, "pdiv": _pdiv, "psqrt": _psqrt, "plog": _plog, "sq": _sq, "pabs": _pabs,
          "np": np, "__builtins__": {}}
    out = eval(expr, ns, {})  # noqa: S307
    out = np.asarray(out, dtype=float)
    out[~np.isfinite(out)] = np.nan
    return out


# ---------------------------------------------------------------------------
# Evaluation helpers
# ---------------------------------------------------------------------------
def eval_fixed_index_cv(idx_vals: np.ndarray, y: np.ndarray, splits: list[tuple]) -> np.ndarray:
    oof = np.full(len(y), np.nan, dtype=float)
    for tr, te in splits:
        ic, sl = fit_ols(idx_vals[tr], y[tr])
        oof[te] = ic + sl * idx_vals[te]
    return oof


def run_gp_cv(X: np.ndarray, y: np.ndarray, splits: list[tuple],
              parsimony: float, seed: int, pop_size: int, generations: int) -> tuple[np.ndarray, list[str]]:
    oof = np.full(len(y), np.nan, dtype=float)
    exprs = []
    for fi, (tr, te) in enumerate(splits):
        reg = SymbolicRegressor(
            population_size=pop_size,
            generations=generations,
            tournament_size=15,
            stopping_criteria=0.0,
            function_set=FUNCTION_SET,
            metric="rmse",
            parsimony_coefficient=parsimony,
            init_depth=(1, 3),
            init_method="half and half",
            p_crossover=0.7,
            p_subtree_mutation=0.1,
            p_hoist_mutation=0.05,
            p_point_mutation=0.1,
            max_samples=0.9,
            feature_names=list(BANDS),
            random_state=seed + fi * 101,
            n_jobs=1,
            verbose=0,
        )
        reg.fit(X[tr], y[tr])
        exprs.append(str(reg._program))
        z_tr = reg.predict(X[tr])
        z_te = reg.predict(X[te])
        ic, sl = fit_ols(z_tr, y[tr])
        oof[te] = ic + sl * z_te
    return oof, exprs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parents[3]
    ap.add_argument("--input", type=Path,
                    default=root / "experiments/10_data_feasibility/data/f0_20261222/smapvex16_pc_pb0212_leaves_spectra.csv")
    ap.add_argument("--out", type=Path,
                    default=root / "experiments/16_smapvex16_leaf_water_index/outputs/symbolic_search_20261223")
    ap.add_argument("--n-splits", type=int, default=5)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--pop-size", type=int, default=400)
    ap.add_argument("--generations", type=int, default=20)
    ap.add_argument("--n-boot", type=int, default=2000)
    ap.add_argument("--n-perm", type=int, default=50)
    args = ap.parse_args(argv)

    t0 = time.time()
    args.out.mkdir(parents=True, exist_ok=True)
    df = load_clean_data(args.input)
    X = df[list(BANDS)].to_numpy(float)
    y = df["PWC_AREA_kg_m2"].to_numpy(float)
    groups = df["SITE_ID"].astype(str).to_numpy()
    R = {b: X[:, i] for i, b in enumerate(BANDS)}
    gkf = GroupKFold(n_splits=args.n_splits)
    splits = list(gkf.split(X, y, groups))
    print(f"Loaded n={len(df)} clean leaf rows, {df['SITE_ID'].nunique()} fields, "
          f"{df['ground_date'].nunique()} dates, {df['CROP'].nunique()} crops", flush=True)

    # 1. Baselines & semi-empirical forms
    oof_preds = {}
    rows = []

    def record(name, family, oof, formula="", extra=None):
        m = compute_metrics(y, oof)
        oof_preds[name] = oof
        row = {"name": name, "family": family, "formula": formula, **m}
        if extra:
            row.update(extra)
        rows.append(row)
        print(f"  {name:30s} RMSE={m['rmse']:.4f} R2={m['r2']:.4f} Spearman={m['spearman']:.4f}", flush=True)

    print("Evaluating baselines and semi-empirical forms...", flush=True)
    gvmi_vals = gvmi_index(R["B8A"], R["B11"])
    record("GVMI_B8A_B11", "baseline", eval_fixed_index_cv(gvmi_vals, y, splits),
           "((B8A+0.1)-(B11+0.02))/((B8A+0.1)+(B11+0.02))")

    nd612_vals = nd_index(R["B6"], R["B12"])
    record("ND_B6_B12", "fixed_grammar_best", eval_fixed_index_cv(nd612_vals, y, splits),
           "(B6 - B12) / (B6 + B12)")

    # General GVMI (B8A, B11)
    oof_ggvmi = np.full(len(y), np.nan)
    c_params = []
    for tr, te in splits:
        c1, c2 = fit_general_gvmi(R["B8A"][tr], R["B11"][tr], y[tr])
        c_params.append((c1, c2))
        z_tr = gvmi_index(R["B8A"][tr], R["B11"][tr], c1, c2)
        z_te = gvmi_index(R["B8A"][te], R["B11"][te], c1, c2)
        ic, sl = fit_ols(z_tr, y[tr])
        oof_ggvmi[te] = ic + sl * z_te
    c1_m, c2_m = np.mean([p[0] for p in c_params]), np.mean([p[1] for p in c_params])
    record("GeneralGVMI_B8A_B11", "semi_empirical", oof_ggvmi,
           f"((B8A+{c1_m:.4f})-(B11+{c2_m:.4f}))/((B8A+{c1_m:.4f})+(B11+{c2_m:.4f}))")

    # General GVMI (B6, B12)
    oof_ggvmi612 = np.full(len(y), np.nan)
    c612 = []
    for tr, te in splits:
        c1, c2 = fit_general_gvmi(R["B6"][tr], R["B12"][tr], y[tr])
        c612.append((c1, c2))
        z_tr = gvmi_index(R["B6"][tr], R["B12"][tr], c1, c2)
        z_te = gvmi_index(R["B6"][te], R["B12"][te], c1, c2)
        ic, sl = fit_ols(z_tr, y[tr])
        oof_ggvmi612[te] = ic + sl * z_te
    c1_6, c2_6 = np.mean([p[0] for p in c612]), np.mean([p[1] for p in c612])
    record("GeneralGVMI_B6_B12", "semi_empirical", oof_ggvmi612,
           f"((B6+{c1_6:.4f})-(B12+{c2_6:.4f}))/((B6+{c1_6:.4f})+(B12+{c2_6:.4f}))")

    # 3-band continuum depth at B11 between B8A and B12
    cd_vals = continuum_depth_b11(R["B8A"], R["B11"], R["B12"])
    record("ContinuumDepth_B8A_B11_B12", "semi_empirical", eval_fixed_index_cv(cd_vals, y, splits),
           "1 - B11 / ((1-w)*B8A + w*B12)")

    # 2. Evolutionary symbolic regression (gplearn)
    print("Running gplearn symbolic regression...", flush=True)
    gp_runs = []
    fold_exprs_all = {}
    for parsimony in (0.005, 0.02):
        for s_off in (0, 1000, 2000):
            s = args.seed + s_off
            name = f"GP_p{parsimony}_s{s}"
            oof_gp, exprs = run_gp_cv(X, y, splits, parsimony, s, args.pop_size, args.generations)
            fold_exprs_all[name] = exprs
            record(name, "symbolic_gp", oof_gp, exprs[0],
                   {"parsimony": parsimony, "seed": s, "n_unique_fold_exprs": len(set(exprs))})
            gp_runs.append((name, parsimony, s, compute_metrics(y, oof_gp)["rmse"]))

    # Pick best GP configuration by OOF RMSE
    gp_runs.sort(key=lambda t: t[3])
    best_gp_name, best_p, best_s, best_gp_rmse = gp_runs[0]
    best_gp_oof = oof_preds[best_gp_name]

    # Refit best GP config on full data for deployable expression
    reg_full = SymbolicRegressor(
        population_size=args.pop_size, generations=args.generations, tournament_size=15,
        stopping_criteria=0.0, function_set=FUNCTION_SET, metric="rmse",
        parsimony_coefficient=best_p, init_depth=(1, 3), init_method="half and half",
        p_crossover=0.7, p_subtree_mutation=0.1, p_hoist_mutation=0.05, p_point_mutation=0.1,
        max_samples=0.9, feature_names=list(BANDS), random_state=best_s, n_jobs=1, verbose=0,
    )
    reg_full.fit(X, y)
    full_raw_prog = str(reg_full._program)
    full_py_expr = program_to_python_expr(full_raw_prog, BANDS)
    z_full = reg_full.predict(X)
    cal_ic, cal_sl = fit_ols(z_full, y)
    used_bands = sorted({b for b in BANDS if f"R['{b}']" in full_py_expr})

    # 3. Paired field-cluster bootstrap
    boot = {
        "best_gp": best_gp_name,
        "vs_GVMI_B8A_B11": paired_cluster_bootstrap(y, best_gp_oof, oof_preds["GVMI_B8A_B11"], groups, args.n_boot, args.seed),
        "vs_ND_B6_B12": paired_cluster_bootstrap(y, best_gp_oof, oof_preds["ND_B6_B12"], groups, args.n_boot, args.seed + 1),
        "GeneralGVMI_B6_B12_vs_GVMI": paired_cluster_bootstrap(
            y, oof_preds["GeneralGVMI_B6_B12"], oof_preds["GVMI_B8A_B11"], groups, args.n_boot, args.seed + 2),
    }

    # 4. Leave-one-crop-out and leave-one-date-out holdouts for key candidates
    holdout_rows = []
    key_indices = {
        "GVMI_B8A_B11": gvmi_vals,
        "ND_B6_B12": nd612_vals,
        "GeneralGVMI_B6_B12": gvmi_index(R["B6"], R["B12"], c1_6, c2_6),
        "ContinuumDepth_B8A_B11_B12": cd_vals,
        best_gp_name: z_full,
    }
    for kind, col in (("leave_one_crop_out", "CROP"), ("leave_one_date_out", "ground_date")):
        for val in sorted(df[col].astype(str).unique()):
            te = (df[col].astype(str) == val).to_numpy()
            tr = ~te
            if te.sum() < 2 or tr.sum() < 5:
                continue
            for kname, z in key_indices.items():
                ic, sl = fit_ols(z[tr], y[tr])
                m = compute_metrics(y[te], ic + sl * z[te])
                holdout_rows.append({"kind": kind, "held_out": val, "model": kname, **m})

    # 5. Permutation null test (field-level target shuffle, fast GP settings)
    print(f"Running permutation null test ({args.n_perm} permutations)...", flush=True)
    rng = np.random.default_rng(args.seed + 999)
    uniq_g = np.unique(groups)
    g_mean_y = np.array([y[groups == u].mean() for u in uniq_g])
    perm_rmses = []
    for pi in range(args.n_perm):
        perm_vals = rng.permutation(g_mean_y)
        map_y = dict(zip(uniq_g, perm_vals))
        yp = np.array([map_y[u] for u in groups])
        oof_p, _ = run_gp_cv(X, yp, splits, best_p, args.seed + 5000 + pi, pop_size=200, generations=10)
        perm_rmses.append(compute_metrics(yp, oof_p)["rmse"])
    perm_rmses = np.asarray(perm_rmses, float)
    perm_p = float(np.mean(perm_rmses <= best_gp_rmse))
    perm_out = {
        "n_perm": int(args.n_perm),
        "best_gp_name": best_gp_name,
        "observed_oof_rmse": float(best_gp_rmse),
        "perm_rmse_mean": float(np.nanmean(perm_rmses)),
        "perm_rmse_std": float(np.nanstd(perm_rmses)),
        "perm_rmse_min": float(np.nanmin(perm_rmses)),
        "p_value_le_observed": perm_p,
    }

    # Save outputs
    metrics_df = pd.DataFrame(rows).sort_values("rmse").reset_index(drop=True)
    metrics_df.to_csv(args.out / "symbolic_metrics.csv", index=False)
    metrics_df.head(10).to_csv(args.out / "top_candidates.csv", index=False)
    pd.DataFrame(holdout_rows).to_csv(args.out / "holdouts.csv", index=False)
    (args.out / "bootstrap_vs_baselines.json").write_text(json.dumps(boot, indent=2))
    (args.out / "permutation_null.json").write_text(json.dumps(perm_out, indent=2))

    symbolic_spec = {
        "name": best_gp_name,
        "type": "expression",
        "bands": used_bands,
        "requires_bands": used_bands,
        "formula": full_raw_prog,
        "python_expression": full_py_expr,
        "calibration": {
            "type": "ordinary_least_squares_single_feature",
            "intercept": cal_ic,
            "slope": cal_sl,
            "target": "SMAPVEX16 leaf PLANT_WATER_CONTENT_AREA (kg m-2)",
            "fitted_on": f"all clean rows (n={len(df)}) for deployment only",
        },
        "calibration_intercept": cal_ic,
        "calibration_slope": cal_sl,
        "grouped_oof_metrics": compute_metrics(y, best_gp_oof),
        "evidence": "selection-exposed exploratory (gplearn symbolic regression); not independent validation",
    }
    (args.out / "symbolic_candidate.json").write_text(json.dumps(symbolic_spec, indent=2))

    # Observed vs Predicted plot
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.8), constrained_layout=True)
    for ax, (title, oof) in zip(axes, [
        ("GVMI_B8A_B11 (baseline)", oof_preds["GVMI_B8A_B11"]),
        ("ND_B6_B12 (fixed-grammar)", oof_preds["ND_B6_B12"]),
        (f"{best_gp_name} (symbolic GP)", best_gp_oof),
    ]):
        m = compute_metrics(y, oof)
        ax.scatter(y, oof, s=36, alpha=0.8, edgecolors="k", linewidths=0.4)
        lims = [0, max(float(np.nanmax(y)), float(np.nanmax(oof))) * 1.05]
        ax.plot(lims, lims, "r--", lw=1)
        ax.set_xlim(lims); ax.set_ylim(lims)
        ax.set_xlabel("Observed PWC_AREA (kg m$^{-2}$)")
        ax.set_ylabel("OOF Predicted PWC_AREA (kg m$^{-2}$)")
        ax.set_title(f"{title}\nRMSE={m['rmse']:.4f}, R$^2$={m['r2']:.3f}, ρ={m['spearman']:.3f}", fontsize=10)
    fig.suptitle("SMAPVEX16 leaf PWC — 5-fold GroupKFold OOF (selection-exposed exploratory)", fontsize=11)
    fig.savefig(args.out / "obs_vs_pred_symbolic.png", dpi=140)
    plt.close(fig)

    runtime_s = round(time.time() - t0, 2)
    summary = {
        "n_rows": int(len(df)),
        "n_fields": int(df["SITE_ID"].nunique()),
        "n_dates": int(df["ground_date"].nunique()),
        "best_gp": best_gp_name,
        "best_gp_metrics": compute_metrics(y, best_gp_oof),
        "gvmi_metrics": compute_metrics(y, oof_preds["GVMI_B8A_B11"]),
        "nd_b6_b12_metrics": compute_metrics(y, oof_preds["ND_B6_B12"]),
        "bootstrap": boot,
        "permutation_null": perm_out,
        "fold_expr_stability": {k: len(set(v)) for k, v in fold_exprs_all.items()},
        "runtime_s": runtime_s,
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2))

    # FINDING_SYMBOLIC.md
    gvmi_m = summary["gvmi_metrics"]
    nd_m = summary["nd_b6_b12_metrics"]
    gp_m = summary["best_gp_metrics"]
    b_gvmi = boot["vs_GVMI_B8A_B11"]
    b_nd = boot["vs_ND_B6_B12"]
    verdict = ("SIGNIFICANT improvement over GVMI_B8A_B11"
               if b_gvmi["ci95_high"] < 0
               else "NO significant improvement over GVMI_B8A_B11; retain GVMI_B8A_B11")
    md = f"""# Experiment 16 — Symbolic Regression & Semi-Empirical Index Search

**Status:** Executed (selection-exposed exploratory; NOT independent validation).
**Runtime:** {runtime_s:.2f} s | **Seed:** {args.seed} | **n:** {len(df)} clean leaf rows ({df['SITE_ID'].nunique()} fields, {df['ground_date'].nunique()} dates)

## Key Results (5-fold GroupKFold by SITE_ID, train-only OLS calibration)

| Model | RMSE (kg m⁻²) | R² | Spearman |
|---|---:|---:|---:|
| GVMI_B8A_B11 (baseline) | {gvmi_m['rmse']:.4f} | {gvmi_m['r2']:.4f} | {gvmi_m['spearman']:.4f} |
| ND_B6_B12 (fixed-grammar) | {nd_m['rmse']:.4f} | {nd_m['r2']:.4f} | {nd_m['spearman']:.4f} |
| {best_gp_name} (symbolic GP) | {gp_m['rmse']:.4f} | {gp_m['r2']:.4f} | {gp_m['spearman']:.4f} |

## Best Full-Data Symbolic Expression
- Raw `gplearn` program: `{full_raw_prog}`
- Python expression: `{full_py_expr}`
- Bands used: `{used_bands}`
- Full-data OLS calibration: `intercept={cal_ic:.6f}, slope={cal_sl:.6f}`

## Paired Field-Cluster Bootstrap (n={args.n_boot})
- `{best_gp_name}` vs `GVMI_B8A_B11`: mean ΔRMSE={b_gvmi['rmse_diff_mean']:.4f}, 95% CI [{b_gvmi['ci95_low']:.4f}, {b_gvmi['ci95_high']:.4f}], P(better)={b_gvmi['p_better']:.3f}
- `{best_gp_name}` vs `ND_B6_B12`: mean ΔRMSE={b_nd['rmse_diff_mean']:.4f}, 95% CI [{b_nd['ci95_low']:.4f}, {b_nd['ci95_high']:.4f}], P(better)={b_nd['p_better']:.3f}

## Permutation Null Test (n={args.n_perm}, field-level target shuffle)
- Observed OOF RMSE: {perm_out['observed_oof_rmse']:.4f}
- Permuted mean ± sd: {perm_out['perm_rmse_mean']:.4f} ± {perm_out['perm_rmse_std']:.4f} (min {perm_out['perm_rmse_min']:.4f})
- p(perm ≤ observed): {perm_out['p_value_le_observed']:.4f}

## Verdict
**{verdict}.**
"""
    (args.out / "FINDING_SYMBOLIC.md").write_text(md)
    print(f"Done in {runtime_s:.2f}s. Best GP: {best_gp_name} RMSE={gp_m['rmse']:.4f}. Verdict: {verdict}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
