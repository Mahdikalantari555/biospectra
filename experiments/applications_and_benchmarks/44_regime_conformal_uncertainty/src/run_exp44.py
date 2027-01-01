#!/usr/bin/env python3
"""Exp44 (2027-01-01): regime-conditional (Mondrian) conformal
uncertainty layer beside frozen PGML D+nob11.

User direction (literature chat): improve the uncertainty layer via
(1) Mondrian/regime-conditional conformal calibration instead of one
global width factor -- regimes: flag level, cover/soil-share proxy,
wet-soil proxy (SWIR darkening), band-dropout state, phenology proxy;
target 90% coverage per regime (current pooled 90.1% but wet soil
81.9%, B11 dropout 81.5%);
(2) prior-shift scenarios in the calibration stress set (flag is blind
to prior shift, Exp42: uncertain 21.3% -> 20.8% under LAI-Cab break);
(3) aleatoric vs epistemic subscores beside the combined score.

Frozen point estimate untouched (zero-diff verified); only interval
half-width and expected error rhat are recalibrated; flag thresholds
0.12/0.18 kg/m2 unchanged; no masking; no ground-accuracy claim.
Acceptance predeclared in FINDING.md. Local commit only, no push.
"""
import importlib.util
import json
import os
import resource
import sys
import time
from multiprocessing import Pool
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "2")

import numpy as np
import pandas as pd
from scipy import stats

HOME = Path.home()
REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/applications_and_benchmarks" \
             "/44_regime_conformal_uncertainty"
SEED = 20270101
BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
HAZE = np.array([1, .85, .7, .55, .45, .38, .3, .28, .15, .1])
CLOUD = np.array([.55, .56, .56, .55, .55, .54, .53, .53, .45, .35])
WET = np.array([.97, .97, .97, .98, .98, .98, .96, .96, .55, .45])
PAR_ALL = ["N", "Cab", "Car", "Cbrown", "Cw", "Cm", "LAI", "lidfa"]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


inf = load("frozen_inference", REPO / "experiments/robustness"
           "/35_frozen_bundle_d_nob11/src/inference.py")
v31 = load("synthetic_v31", REPO / "experiments/25_pgml/src"
           "/synthetic_v31.py")
v3 = v31.v3
from common20 import load_real  # noqa: E402


# ---------------- scenario construction ----------------
def scenarios(x, y_cwc, par, seed):
    """11 spectral-stress transforms mirroring Exp27/32/34."""
    n = len(x)
    r = np.random.default_rng(seed)
    u = lambda a, b: r.uniform(a, b, n)  # noqa: E731
    S = {"clean": x}
    S["extreme_dust"] = x + u(.10, .20)[:, None] * HAZE
    f = u(.10, .35)
    S["thin_cloud"] = (1 - f[:, None]) * x + f[:, None] * CLOUD
    S["cloud_shadow"] = x * u(.55, .80)[:, None] + u(0, .015)[:, None] * HAZE
    s = u(.5, 1.0)
    S["wet_soil_physical"] = x * (1 - (s * par.f_soil.to_numpy())[:, None]
                                  * (1 - WET))
    brown = np.array([1.05, 1.08, 1.22, 1.10, 1.02, .98, .88, .88,
                      1.08, 1.12])
    S["senescence_brown"] = x * (1 + u(.5, 1.0)[:, None] * (brown - 1))
    geo = np.array([.92, .94, .96, .98, 1.0, 1.02, 1.10, 1.10, 1.03, 1.02])
    S["geometry_extreme"] = x * (1 + u(.6, 1.2)[:, None] * (geo - 1))
    S["srf_shift"] = x * np.array([1.012, 1.008, 1.005, .998, .995, .997,
                                   1.004, 1.006, .992, .990])
    xd = x.copy(); xd[:, 8] = .5 * (x[:, 7] + x[:, 9])
    S["band_dropout_b11"] = xd
    xd = x.copy(); xd[:, 3] = .5 * (x[:, 2] + x[:, 4])
    S["band_dropout_b5"] = xd
    xs = x.copy()
    rows = r.random(n) < .25
    cols = r.integers(0, 10, n)
    xs[rows, cols[rows]] += (r.choice([-1, 1], rows.sum())
                             * r.uniform(.05, .15, rows.sum()))
    S["noise_spikes"] = np.clip(xs, 1e-4, None)
    return {k: (v, y_cwc, par.stage.to_numpy(), par.f_soil.to_numpy())
            for k, v in S.items()}


def prior_arms(n, seed, scenes, soil_pool, trash_pool, with_baseline):
    """Fresh v3.1 simulation; arms break/shift the prior before PROSAIL."""
    df0 = v31.apply_levers(v3.sample_v3(n, np.random.default_rng(seed),
                                        scenes), v31.CHOSEN)

    def permute(df, cols, s):
        df = df.copy()
        rng = np.random.default_rng(s)
        for c in cols:
            df[c] = df[c].to_numpy()[rng.permutation(len(df))]
        return df

    arms = {}
    if with_baseline:
        arms["prior_baseline"] = df0
    arms["prior_permute_lai_cab"] = permute(df0, ["LAI", "Cab"], seed + 1)
    arms["prior_permute_all"] = permute(df0, PAR_ALL, seed + 2)
    df_soil = permute(df0, ["stage"], seed + 3)
    df_soil["psoil"] = np.clip(df_soil.psoil * 0.55, 0.05, 1.0)
    df_soil["rsoil"] = np.clip(df_soil.rsoil * 0.55, 0.05, 1.0)
    arms["prior_soil_stage_shift"] = df_soil
    out = {}
    with Pool(4, initializer=v3._init) as pool:
        for name, df in arms.items():
            x_pure = v3.simulate(df, pool)
            x, y, frac = v31.observe31(
                x_pure, df, np.random.default_rng(seed + 10),
                soil_pool, trash_pool, v31.CHOSEN)
            out[name] = (x, y[:, 2], df.stage.to_numpy(), frac["f_soil"])
            print("simulated", name, n, flush=True)
    return out


# ---------------- frozen prediction + features ----------------
def frame(model, scen):
    rows = []
    for name, (X, truth, stage, f_soil) in scen.items():
        o = model.predict(X)
        ens_sd = np.zeros(len(X)); lut_pred = np.zeros(len(X))
        for s0 in range(0, len(X), 8192):
            Xc = X[s0:s0 + 8192]
            xg = model._guard(Xc)
            P = np.stack([model._member_predict(i, xg)
                          for i in range(model.n_members)])
            lp, _, _ = model._lut_query(xg)
            ens_sd[s0:s0 + 8192] = P.std(0)[:, 0]
            lut_pred[s0:s0 + 8192] = lp[:, 2]
        ndvi = (X[:, 6] - X[:, 2]) / (X[:, 6] + X[:, 2])
        d = pd.DataFrame(dict(
            scenario=name, truth=truth, pred=o["cwc"], ccc=o["ccc"],
            half=o["cwc_half90"], rhat=o["rhat_cwc"], flag=o["flag"],
            dist=o["dist"], lut_sd=o["lut_sd_cwc"],
            drop_max=o["drop_max"], drop_b11=o["drop_b11"],
            guard=o["guard_amount"], ens_sd=ens_sd, lut_pred=lut_pred,
            mlp_lut_diff=np.abs(o["cwc"] - lut_pred),
            ndvi=ndvi, swir_ratio=X[:, 8] / np.maximum(X[:, 7], .02),
            stage=stage, f_soil=f_soil))
        d["err"] = np.abs(d.truth - d.pred)
        d["score"] = d.err / d.half
        rows.append(d)
    return pd.concat(rows, ignore_index=True)


# ---------------- Mondrian calibration ----------------
def conformal_q(scores, alpha=0.90):
    s = np.sort(np.asarray(scores, float))
    k = int(np.ceil((len(s) + 1) * alpha))
    return float(s[min(k, len(s)) - 1])


def add_regimes(df, exp_swir):
    df = df.copy()
    df["ndvi_bin"] = pd.cut(df.ndvi, [-1, .2, .4, .6, 1.01],
                            labels=False)
    df["swir_resid"] = df.swir_ratio - df.ndvi_bin.map(exp_swir)
    # SWIR regime: 0 wet-proxy (dark SWIR), 1 normal, 2 dry/senescent
    # proxy (bright SWIR for its NDVI bin)
    df["wet_proxy"] = np.where(df.swir_resid < -0.10, 0,
                               np.where(df.swir_resid > 0.15, 2, 1))
    df["drop_suspected"] = (df.drop_b11 > 1.5).astype(int)
    df["cell"] = (df.flag.astype(str) + "_" + df.ndvi_bin.astype(str)
                  + "_" + df.wet_proxy.astype(str)
                  + "_" + df.drop_suspected.astype(str))
    df["parent"] = df.flag.astype(str) + "_" + df.ndvi_bin.astype(str)
    return df


def fit_mondrian(cal, shrink=300.0):
    """Hierarchical shrinkage: cell -> flag x NDVI parent -> global."""
    q_global = conformal_q(cal.score)
    m_global = float(np.sqrt((cal.err ** 2).mean()
                             / (cal.rhat ** 2).mean()))

    def level(keys, parent_q, parent_m):
        g = cal.groupby(keys)
        q = g.score.apply(conformal_q)
        m = g.apply(lambda d: np.sqrt((d.err ** 2).mean()
                                      / (d.rhat ** 2).mean()),
                    include_groups=False)
        n = g.size()
        w = n / (n + shrink)
        pq = parent_q.reindex(q.index).fillna(q_global) \
            if isinstance(parent_q, pd.Series) else q_global
        pm = parent_m.reindex(m.index).fillna(m_global) \
            if isinstance(parent_m, pd.Series) else m_global
        q_shrunk = w * q + (1 - w) * pq
        m_shrunk = np.exp(w * np.log(m) + (1 - w) * np.log(pm))
        return q_shrunk, m_shrunk, n

    q_par, m_par, _ = level("parent", q_global, m_global)
    # parent lookup for cells: map by parent key of each cell
    cell_parent = cal.groupby("cell").parent.first()
    q_cell_raw_parent = cell_parent.map(q_par)
    m_cell_raw_parent = cell_parent.map(m_par)
    g = cal.groupby("cell")
    q = g.score.apply(conformal_q)
    m = g.apply(lambda d: np.sqrt((d.err ** 2).mean()
                                  / (d.rhat ** 2).mean()),
                include_groups=False)
    n = g.size()
    w = n / (n + shrink)
    q_cell = w * q + (1 - w) * q_cell_raw_parent
    m_cell = np.exp(w * np.log(m) + (1 - w) * np.log(m_cell_raw_parent))
    return dict(q_global=q_global, m_global=m_global,
                q_cell=q_cell, m_cell=m_cell, n_cell=n,
                q_parent=q_par, m_parent=m_par)


def apply_mondrian(df, fit):
    df = df.copy()
    df["mult_half"] = df.cell.map(fit["q_cell"]).fillna(fit["q_global"])
    df["mult_rhat"] = df.cell.map(fit["m_cell"]).fillna(fit["m_global"])
    df["half_new"] = df.half * df.mult_half
    df["rhat_new"] = df.rhat * df.mult_rhat
    df["flag_new"] = np.where(df.rhat_new <= .12, 0,
                              np.where(df.rhat_new <= .18, 1, 2))
    return df


def summarize(df, label):
    rows = []
    for name, d in df.groupby("scenario"):
        rows.append(dict(
            group=name, n=len(d),
            rmse=float(np.sqrt((d.err ** 2).mean())),
            cov_old=float((d.err <= d.half).mean()),
            cov_new=float((d.err <= d.half_new).mean()),
            cov_global=float((d.err <= d.half * d.mult_global).mean()),
            width_ratio_med=float(d.mult_half.median()),
            half_med_old=float(d.half.median()),
            half_med_new=float(d.half_new.median()),
            rhat_med_old=float(d.rhat.median()),
            rhat_med_new=float(d.rhat_new.median()),
            uncertain_old=float((d.flag == 2).mean()),
            uncertain_new=float((d.flag_new == 2).mean())))
    out = pd.DataFrame(rows)
    out["pool"] = label
    return out


def main():
    t0 = time.time()
    (EXP / "outputs").mkdir(parents=True, exist_ok=True)
    (EXP / "figures").mkdir(parents=True, exist_ok=True)
    model = inf.load_bundle(REPO / "experiments/robustness"
                            "/35_frozen_bundle_d_nob11/outputs/bundle")

    z = np.load(REPO / "experiments/25_pgml/outputs/lut_v31.npz")
    x_all, y_all = z["x"].astype(float), z["y"].astype(float)
    par = pd.read_csv(REPO / "experiments/25_pgml/outputs"
                      "/lut_v31_parameters.csv")
    rng = np.random.default_rng(20261227)
    idx = rng.permutation(len(x_all))
    te, cal = idx[51000:56000], idx[56000:]
    assert len(te) == 5000 and len(cal) == 4000

    cal_scen = scenarios(x_all[cal], y_all[cal, 2], par.iloc[cal],
                         SEED + 11)
    test_scen = scenarios(x_all[te], y_all[te, 2], par.iloc[te],
                          SEED + 12)

    real = load_real()
    soil_pool, trash_pool = v31.pools(real[BANDS].to_numpy(float), real)
    scenes = v3.load_scenes()
    cal_prior = prior_arms(4000, SEED + 100, scenes, soil_pool,
                           trash_pool, with_baseline=False)
    test_prior = prior_arms(5000, SEED + 200, scenes, soil_pool,
                            trash_pool, with_baseline=True)

    cal_df = frame(model, {**cal_scen, **cal_prior})
    test_df = frame(model, {**test_scen, **test_prior})
    print("frames", cal_df.shape, test_df.shape,
          round(time.time() - t0, 1), "s", flush=True)

    # zero-diff: frozen point estimate identical on re-predict
    sample = x_all[te[:512]]
    d1, d2 = model.predict(sample), model.predict(sample)
    zero_diff = max(float(np.abs(d1[k] - d2[k]).max())
                    for k in ("cwc", "ccc", "rhat_cwc", "flag"))
    # and frame pred equals bundle pred on the clean test rows
    clean_pred = model.predict(test_scen["clean"][0])["cwc"]
    frame_clean = test_df[test_df.scenario == "clean"].pred.to_numpy()
    zero_diff = max(zero_diff,
                    float(np.abs(clean_pred - frame_clean).max()))
    print("frozen zero-diff", zero_diff, flush=True)

    # regime proxies: expected SWIR ratio by NDVI bin from cal clean
    cal_tmp = cal_df.copy()
    cal_tmp["ndvi_bin"] = pd.cut(cal_tmp.ndvi, [-1, .2, .4, .6, 1.01],
                                 labels=False)
    exp_swir = (cal_tmp[cal_tmp.scenario == "clean"]
                .groupby("ndvi_bin").swir_ratio.median())
    cal_df = add_regimes(cal_df, exp_swir)
    test_df = add_regimes(test_df, exp_swir)

    # ---- subscores (robust-normalized on cal clean) ----
    clean_cal = cal_df[cal_df.scenario == "clean"]
    alea_feats = ["dist", "drop_max", "guard"]
    epis_feats = ["lut_sd", "ens_sd", "mlp_lut_diff"]
    norm = {}
    for c in alea_feats + epis_feats:
        med = clean_cal[c].median()
        iqr = clean_cal[c].quantile(.75) - clean_cal[c].quantile(.25)
        norm[c] = (float(med), float(iqr) if iqr > 0 else 1.0)

    def subscore(df, feats):
        Z = np.column_stack([
            np.clip((df[c] - norm[c][0]) / norm[c][1], 0, 8)
            for c in feats])
        return np.sqrt((Z ** 2).mean(1))

    for df in (cal_df, test_df):
        df["aleatoric"] = subscore(df, alea_feats)
        df["epistemic"] = subscore(df, epis_feats)

    # ---- fits: full Mondrian, no-prior ablation, global ----
    fit_full = fit_mondrian(cal_df)
    fit_noprior = fit_mondrian(
        cal_df[~cal_df.scenario.str.startswith("prior_")])
    test_new = apply_mondrian(test_df, fit_full)
    test_new["mult_global"] = fit_full["q_global"]
    test_noprior = apply_mondrian(test_df, fit_noprior)

    summ = summarize(test_new, "test")
    summ.to_csv(EXP / "outputs/coverage_by_group.csv", index=False)
    print(summ.round(3).to_string(index=False), flush=True)

    # pooled / worst-cell / flag ordering
    pooled_old = float((test_new.err <= test_new.half).mean())
    pooled_new = float((test_new.err <= test_new.half_new).mean())
    pooled_global = float((test_new.err
                           <= test_new.half * test_new.mult_global).mean())
    cell_cov = (test_new.groupby("cell")
                .apply(lambda d: pd.Series(dict(
                    n=len(d), cov_old=(d.err <= d.half).mean(),
                    cov_new=(d.err <= d.half_new).mean(),
                    mult_half=d.mult_half.iloc[0],
                    mult_rhat=d.mult_rhat.iloc[0])),
                    include_groups=False))
    cell_cov.to_csv(EXP / "outputs/coverage_by_cell.csv")
    big_cells = cell_cov[cell_cov.n >= 300]
    scen_cov_new = summ.set_index("group").cov_new
    flag_rmse_old = (test_new.groupby("flag")
                     .err.apply(lambda s: float(np.sqrt((s ** 2).mean()))))
    flag_rmse_new = (test_new.groupby("flag_new")
                     .err.apply(lambda s: float(np.sqrt((s ** 2).mean()))))
    width_med_ratio = float(test_new.mult_half.median())
    width_mean_ratio = float(test_new.mult_half.mean())

    # prior-shift response, with vs without prior arms in calibration
    prior_rows = []
    for name in ["prior_baseline", "prior_permute_lai_cab",
                 "prior_permute_all", "prior_soil_stage_shift"]:
        d = test_new[test_new.scenario == name]
        dn = test_noprior[test_noprior.scenario == name]
        prior_rows.append(dict(
            arm=name, n=len(d),
            rmse=float(np.sqrt((d.err ** 2).mean())),
            cov_old=float((d.err <= d.half).mean()),
            cov_new=float((d.err <= d.half_new).mean()),
            cov_new_noprior_cal=float((dn.err <= dn.half_new).mean()),
            uncertain_old=float((d.flag == 2).mean()),
            uncertain_new=float((d.flag_new == 2).mean()),
            uncertain_new_noprior_cal=float((dn.flag_new == 2).mean()),
            rhat_med_old=float(d.rhat.median()),
            rhat_med_new=float(d.rhat_new.median()),
            aleatoric_med=float(d.aleatoric.median()),
            epistemic_med=float(d.epistemic.median())))
    prior_df = pd.DataFrame(prior_rows)
    prior_df.to_csv(EXP / "outputs/prior_shift_response.csv", index=False)
    print(prior_df.round(3).to_string(index=False), flush=True)

    # subscore response per group + Spearman with |error|
    sub_rows = []
    for name, d in test_new.groupby("scenario"):
        sub_rows.append(dict(
            group=name, aleatoric_med=float(d.aleatoric.median()),
            epistemic_med=float(d.epistemic.median()),
            spearman_aleatoric=float(
                stats.spearmanr(d.aleatoric, d.err).statistic),
            spearman_epistemic=float(
                stats.spearmanr(d.epistemic, d.err).statistic),
            spearman_rhat=float(
                stats.spearmanr(d.rhat, d.err).statistic)))
    sub_df = pd.DataFrame(sub_rows)
    sub_df.to_csv(EXP / "outputs/subscores.csv", index=False)
    print(sub_df.round(3).to_string(index=False), flush=True)

    acceptance = dict(
        worst_cell_cov_new=float(big_cells.cov_new.min()),
        worst_cell_cov_old=float(big_cells.cov_old.min()),
        worst_scenario_cov_new=float(scen_cov_new.min()),
        worst_scenario=str(scen_cov_new.idxmin()),
        wet_cov_old=float(summ.set_index("group")
                          .loc["wet_soil_physical", "cov_old"]),
        wet_cov_new=float(scen_cov_new["wet_soil_physical"]),
        b11_cov_old=float(summ.set_index("group")
                          .loc["band_dropout_b11", "cov_old"]),
        b11_cov_new=float(scen_cov_new["band_dropout_b11"]),
        pooled_cov_old=pooled_old, pooled_cov_new=pooled_new,
        pooled_cov_global=pooled_global,
        width_median_ratio=width_med_ratio,
        width_mean_ratio=width_mean_ratio,
        flag_rmse_old={int(k): float(v) for k, v in flag_rmse_old.items()},
        flag_rmse_new={int(k): float(v) for k, v in flag_rmse_new.items()},
        flag_ordering_preserved=bool(
            flag_rmse_new.iloc[0] < flag_rmse_new.iloc[1]
            < flag_rmse_new.iloc[2]),
    )
    acceptance["pass_worst_cell_87"] = bool(
        acceptance["worst_cell_cov_new"] >= 0.87)
    acceptance["pass_worst_scenario_87"] = bool(
        acceptance["worst_scenario_cov_new"] >= 0.87)
    acceptance["pass_pooled_90pm1"] = bool(
        0.89 <= pooled_new <= 0.91)
    acceptance["pass_width_15pct"] = bool(width_med_ratio <= 1.15)
    prior_shift = prior_df[prior_df.arm != "prior_baseline"]
    acceptance["prior_uncertain_old_mean"] = float(
        prior_shift.uncertain_old.mean())
    acceptance["prior_uncertain_new_mean"] = float(
        prior_shift.uncertain_new.mean())
    acceptance["pass_prior_response"] = bool(
        acceptance["prior_uncertain_new_mean"]
        - acceptance["prior_uncertain_old_mean"] >= 0.03)
    print(json.dumps(acceptance, indent=1), flush=True)

    summary = dict(
        experiment=44, date="2027-01-01", seed=SEED,
        env=dict(python=sys.version.split()[0], numpy=np.__version__,
                 pandas=pd.__version__, interpreter=sys.executable),
        frozen_zero_diff=zero_diff,
        n_cal_rows=len(cal_df), n_test_rows=len(test_df),
        n_cells=int(len(fit_full["q_cell"])),
        q_global=fit_full["q_global"], m_global=fit_full["m_global"],
        exp_swir_by_ndvi_bin={int(k): float(v)
                              for k, v in exp_swir.items()},
        acceptance=acceptance,
        coverage_by_group=summ.to_dict("records"),
        prior_shift=prior_rows,
        subscores=sub_rows,
        runtime_s=time.time() - t0,
        peak_rss_mb=resource.getrusage(
            resource.RUSAGE_SELF).ru_maxrss / 1024,
        note=("Mondrian conformal recalibration of half-width and rhat "
              "only; frozen point estimate unchanged; synthetic only; "
              "no masking; no ground claim."))
    json.dump(summary, open(EXP / "outputs/summary.json", "w"),
              indent=1, default=float)
    # calibration table for reuse
    cal_table = pd.DataFrame(dict(
        cell=fit_full["q_cell"].index,
        n_cal=fit_full["n_cell"].reindex(fit_full["q_cell"].index),
        mult_half=fit_full["q_cell"].values,
        mult_rhat=fit_full["m_cell"].values))
    cal_table.to_csv(EXP / "outputs/mondrian_calibration.csv",
                     index=False)
    test_new.to_pickle(EXP / "outputs/test_rows.pkl")
    cal_df.to_pickle(EXP / "outputs/cal_rows.pkl")
    print("total", round(summary["runtime_s"], 1), "s", flush=True)


if __name__ == "__main__":
    main()
