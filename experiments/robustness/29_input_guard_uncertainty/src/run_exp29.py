#!/usr/bin/env python3
"""Exp29 wave2: input guard + edge-aware uncertainty recalibration.

A) PGML v3.2-lite replicated (Exp27 protocol: 51k train incl. 35% targeted
   edge-augmentation copies, 5k test, 4-seed ensembles, seeds 700-703).
B) Same + deterministic input guard (src/guard.py) at training-feature
   level (guarded build_features inside PGML.fit, incl. augmented batches)
   and at inference (guarded spectra + guarded indices).
C) Edge-aware uncertainty recalibration for B on the remaining 4,000
   spectra (disjoint from train and test): clean + Exp27 corruption/mixing
   scenarios, equal scenario weight; NNLS expected-RMSE coefficients with
   an added guard-amount feature; interval form alpha*rhat + beta*lut_sd
   + gamma*dist_excess + delta*guard_amount grid-searched on calibration.
   Flag thresholds 0.12/0.18 unchanged.
Extra test-only spike scenarios (stronger than Exp27) check boundedness.
Synthetic only; no field claim; no masking; SL2P not used.
"""
import importlib.util
import json
import os
import pickle
import sys
import time
from pathlib import Path

# Sequential training (like Exp27): parallel workers x BLAS threads spin
# badly under the shared-CPU quota; cap BLAS threads before numpy loads.
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "2")

import numpy as np
import pandas as pd
from scipy.optimize import nnls
from scipy.spatial import cKDTree

HOME = Path.home()
REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/robustness/29_input_guard_uncertainty"
EXP25 = REPO / "experiments/25_pgml"
EXP27 = REPO / "experiments/robustness/27_robustness"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


rb = load("rb27", EXP27 / "src/robustness.py")   # imports mp + common20 path
mp = rb.mp
gd = load("guard29", EXP / "src/guard.py")
from common20 import transform as lut_transform  # noqa: E402

SEED = rb.SEED
SUBSET_SCEN = {"very_low_lai", "very_high_lai", "phenology_senescence",
               "phenology_emergence", "prior_shift_high_cab",
               "prior_shift_low_cw", "prior_shift_high_cw"}
CFG = mp.Cfg(w_aux=1.0, w_cons=0.1, w_range=0.1, aug=0.5, blend=0.25)
ORIG_BUILD = mp.build_features

def train_member(arm, seed, x_tr, Y_tr, guarded_build):
    mp.build_features = guarded_build if arm == "B" else ORIG_BUILD
    try:
        model, secs = mp.train_cfg(CFG, seed, x_tr, Y_tr)
    finally:
        mp.build_features = ORIG_BUILD
    state = dict(W=model.W, b=model.b, fmu=model.fmu, fsd=model.fsd,
                 ym=model.ym, ys=model.ys, ys_phys=model.ys_phys,
                 n_iter=int(model.n_iter_))
    return secs, state


def _restore(seed, state):
    m = mp.PGML(CFG, seed)
    for k, v in state.items():
        setattr(m, k, v)
    return m


def extra_spikes(x, Y, rng):
    n = len(x)
    S = {}
    for name, frac, amp, nbands, clip in [
            ("spikes_strong_pm03_50pct", 0.50, 0.30, 1, True),
            ("spikes_two_band_pm03_50pct", 0.50, 0.30, 2, True),
            ("spikes_unbounded_pm05_25pct", 0.25, 0.50, 1, False),
            ("spikes_all_rows_pm03", 1.00, 0.30, 1, True)]:
        xs = x.copy()
        rows = rng.random(n) < frac
        for _ in range(nbands):
            cols = rng.integers(0, 10, n)
            xs[rows, cols[rows]] += (rng.choice([-1, 1], rows.sum())
                                     * rng.uniform(0.8 * amp, amp,
                                                   rows.sum()))
        if clip:
            xs = np.clip(xs, 1e-4, None)
        S[name] = (xs, Y)
    return S


def rmse_bias(pred, truth):
    e = pred - truth
    return float(np.sqrt(np.mean(e ** 2))), float(np.mean(e))


def main():
    t0 = time.time()
    (EXP / "outputs").mkdir(parents=True, exist_ok=True)
    (EXP / "figures").mkdir(parents=True, exist_ok=True)
    x, Y, y = mp.load_dataset(EXP25 / "outputs/lut_v31.npz",
                              EXP25 / "outputs/lut_v31_parameters.csv")
    par = pd.read_csv(EXP25 / "outputs/lut_v31_parameters.csv")
    rng = np.random.default_rng(mp.SEED)
    idx = rng.permutation(len(x))
    fin, te, cal = idx[:51000], idx[51000:56000], idx[56000:]
    assert len(fin) == 51000 and len(te) == 5000 and len(cal) == 4000
    assert not (set(fin) & set(te)) and not (set(fin) & set(cal)) \
        and not (set(te) & set(cal))

    guard = gd.fit_guard(x[fin])
    guarded_build = gd.guarded_build_features(guard)
    print("guard hi", np.round(guard.hi, 3), "thr", np.round(guard.thr, 3),
          flush=True)

    xa, Ya = rb.edge_augment_copies(x[fin], Y[fin], par.iloc[fin],
                                    np.random.default_rng(SEED))
    x_tr = np.vstack([x[fin], xa]); Y_tr = np.vstack([Y[fin], Ya])
    # sequential, member states cached so a rerun never retrains
    cache_path = EXP / "outputs/member_cache.pkl"
    cache = pickle.load(open(cache_path, "rb")) if cache_path.exists() else {}
    models = {"A": [], "B": []}
    train_infos = []
    for arm in "AB":
        for s in range(4):
            seed = 700 + s
            if (arm, seed) not in cache:
                secs, state = train_member(arm, seed, x_tr, Y_tr,
                                           guarded_build)
                cache[(arm, seed)] = (secs, state)
                pickle.dump(cache, open(cache_path, "wb"))
            secs, state = cache[(arm, seed)]
            models[arm].append(_restore(seed, state))
            train_infos.append(dict(arm=arm, seed=seed, secs=secs,
                                    n_iter=state["n_iter"]))
            print(arm, seed, state["n_iter"], secs, flush=True)
    models["A"].sort(key=lambda m: m.seed)
    models["B"].sort(key=lambda m: m.seed)

    # LUT neighbour layer (tree reused; verified vs common20.lut_predict)
    A_lut, _ = lut_transform(x[fin], x[fin], "shape")
    tree = cKDTree(A_lut)
    y_fin = y[fin]

    def lut_query(xq):
        Q = lut_transform(x[fin], xq, "shape")[1]
        d, ii = tree.query(Q, k=40, workers=2)
        w = 1.0 / (d + 1e-6); w = w / w.sum(1, keepdims=True)
        yn = y_fin[ii]
        pred = np.einsum("ij,ijk->ik", w, yn)
        var = np.einsum("ij,ijk->ik", w, (yn - pred[:, None, :]) ** 2)
        return pred, np.sqrt(var), d[:, 0]

    p1, s1, d1 = lut_query(x[te][:200])
    p2, s2, d2, _, _ = rb.lut_predict(x[fin], y_fin, x[te][:200], "shape")
    lut_equiv = float(max(np.abs(p1 - p2).max(), np.abs(s1 - s2).max(),
                          np.abs(d1 - d2).max()))
    assert lut_equiv < 1e-9, lut_equiv

    def predict_B(xq):
        xg, diag = gd.guard_spectra(xq, guard, return_diag=True)
        mp.build_features = guarded_build
        try:
            P = np.stack([m.predict(xg) for m in models["B"]])
        finally:
            mp.build_features = ORIG_BUILD
        return P, xg, diag

    def predict_A(xq):
        return np.stack([m.predict(xq) for m in models["A"]])

    def scenario_arrays(xq, Yq, with_A):
        """Point preds + uncertainty inputs for B (and A metrics)."""
        P_B, xg, diag = predict_B(xq)
        lut_p, lut_sd, dist = lut_query(xg)
        out = dict(
            Y=Yq, pred_B=P_B.mean(0), ens_sd_B=P_B.std(0),
            lut_pred=lut_p, lut_sd=lut_sd, dist=dist,
            guard_amount=diag["max_abs_change"],
            n_repaired=diag["n_repaired"], clipped=diag["clipped"])
        if with_A:
            P_A = predict_A(xq)
            out["pred_A"] = P_A.mean(0)
            out["ens_sd_A"] = P_A.std(0)
            out["max_abs_pred_A_cwc"] = float(np.max(np.abs(P_A.mean(0)[:, 0])))
            out["max_abs_pred_B_cwc"] = float(
                np.max(np.abs(out["pred_B"][:, 0])))
        return out

    # ---- calibration split: clean + corruption/mixing scenarios ----
    cal_suite = rb.edge_suite(x[cal], Y[cal], par.iloc[cal],
                              np.random.default_rng(SEED + 11))
    cal_scen = {k: v for k, v in cal_suite.items() if k not in SUBSET_SCEN}
    cal_data = {k: scenario_arrays(v[0], v[1], with_A=False)
                for k, v in cal_scen.items()}
    print("calibration scenarios", list(cal_data), flush=True)

    # ---- test split: Exp27 suite (same rng) + extra strong spikes ----
    test_suite = rb.edge_suite(x[te], Y[te], par.iloc[te],
                               np.random.default_rng(SEED + 1))
    test_suite.update(extra_spikes(x[te], Y[te],
                                   np.random.default_rng(SEED + 21)))
    test_data = {}
    for k, (xq, Yq) in test_suite.items():
        test_data[k] = scenario_arrays(xq, Yq, with_A=True)
        print(k, "A", round(rmse_bias(test_data[k]["pred_A"][:, 0],
                                      Yq[:, 0])[0], 3),
              "B", round(rmse_bias(test_data[k]["pred_B"][:, 0],
                                   Yq[:, 0])[0], 3), flush=True)

    # ---- C: edge-aware recalibration (CWC + CCC) ----
    cal_old = json.load(open(EXP25 / "outputs/uncertainty_calibration.json"))

    def unc_features(d, j):
        """j=0 CWC (lut col 2), j=1 CCC (lut col 3)."""
        lc = 2 + j
        return np.column_stack([
            d["lut_sd"][:, lc] ** 2,
            np.maximum(d["dist"] - 0.05, 0) ** 2,
            d["ens_sd_B"][:, j] ** 2,
            (d["pred_B"][:, j] - d["lut_pred"][:, lc]) ** 2,
            d["guard_amount"] ** 2,
            np.ones(len(d["Y"]))])

    def fit_uncertainty(j, gamma_grid, delta_grid):
        Xs, es, ws, meta = [], [], [], []
        for k, d in cal_data.items():
            Xs.append(unc_features(d, j))
            es.append(np.abs(d["pred_B"][:, j] - d["Y"][:, j]))
            ws.append(np.full(len(d["Y"]),
                              1.0 / (len(cal_data) * len(d["Y"]))))
            meta += [k] * len(d["Y"])
        Xd = np.vstack(Xs); err = np.concatenate(es); w = np.concatenate(ws)
        meta = np.array(meta)
        sw = np.sqrt(w / w.mean())
        coef, _ = nnls(Xd * sw[:, None], (err ** 2) * sw)
        rhat = np.sqrt(np.maximum(Xd @ coef, 0))
        lut_sd = np.concatenate([cal_data[k]["lut_sd"][:, 2 + j]
                                 for k in cal_data])
        dist_ex = np.maximum(np.concatenate([cal_data[k]["dist"]
                                             for k in cal_data]) - 0.05, 0)
        gamt = np.concatenate([cal_data[k]["guard_amount"]
                               for k in cal_data])
        best = None
        for alpha in [0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5]:
            for beta in [0, 0.2, 0.35, 0.5, 0.7]:
                for gamma in gamma_grid:
                    base = alpha * rhat + beta * lut_sd + gamma * dist_ex
                    for delta in delta_grid:
                        half = base + delta * gamt
                        cov_s = np.array([np.mean(err[meta == k]
                                                  <= half[meta == k])
                                          for k in cal_data])
                        pooled = float(np.average(
                            [np.mean(err[meta == k] <= half[meta == k])
                             for k in cal_data]))
                        width = float(np.average(
                            [np.median(2 * half[meta == k])
                             for k in cal_data]))
                        short = float(np.mean(np.maximum(0, 0.88 - cov_s)))
                        score = (width + 1.5 * short
                                  + 5.0 * max(0.0, 0.90 - pooled))
                        if best is None or score < best[0]:
                            best = (score, alpha, beta, gamma, delta,
                                    pooled, width, float(cov_s.min()))
        _, alpha, beta, gamma, delta, pooled, width, cov_min = best
        return dict(coef=coef.tolist(), alpha=alpha, beta=beta,
                    gamma=gamma, delta=delta,
                    calib_coverage_eq_scen=pooled,
                    calib_width_med_eq_scen=width,
                    calib_coverage_min_scen=cov_min)

    unc = {"cwc": fit_uncertainty(0, [0, 0.5, 1, 2, 3],
                                  [0, 0.25, 0.5, 1, 1.5]),
           "ccc": fit_uncertainty(1, [0, 1, 2, 4, 6],
                                  [0, 0.5, 1, 2, 3])}
    print("uncertainty", json.dumps(unc, indent=1), flush=True)

    def apply_unc(d, j, u):
        rhat = np.sqrt(np.maximum(unc_features(d, j) @ np.array(u["coef"]), 0))
        half = (u["alpha"] * rhat + u["beta"] * d["lut_sd"][:, 2 + j]
                + u["gamma"] * np.maximum(d["dist"] - 0.05, 0)
                + u["delta"] * d["guard_amount"])
        return rhat, half

    def apply_old(d):
        c = cal_old["targets"]["cwc"]["coef"]
        coef = np.array([c[k] for k in ["a_sd_lut2", "b_dist2", "c_ens_sd2",
                                        "d_disagree2", "e_const"]])
        Xd = unc_features(d, 0)[:, [0, 1, 2, 3, 5]]
        rhat = np.sqrt(np.maximum(Xd @ coef, 0))
        half = (0.2 * rhat + 0.7 * d["lut_sd"][:, 2]
                + 2.0 * np.maximum(d["dist"] - 0.05, 0))
        return rhat, half

    # ---- metrics ----
    rows = []
    for k, d in test_data.items():
        Yq = d["Y"]
        r = dict(scenario=k, n=len(Yq),
                 max_abs_pred_A_cwc=d["max_abs_pred_A_cwc"],
                 max_abs_pred_B_cwc=d["max_abs_pred_B_cwc"],
                 guard_repaired_share=float(np.mean(d["n_repaired"] > 0)),
                 guard_mean_max_change=float(np.mean(d["guard_amount"])),
                 guard_clipped_share=float(np.mean(d["clipped"] > 0)))
        for arm in "AB":
            for j, t in enumerate(["cwc", "ccc"]):
                r[f"{arm}_{t}_rmse"], r[f"{arm}_{t}_bias"] = rmse_bias(
                    d[f"pred_{arm}"][:, j], Yq[:, j])
        err = np.abs(d["pred_B"][:, 0] - Yq[:, 0])
        for lab, (rhat, half) in [("old", apply_old(d)),
                                  ("new", apply_unc(d, 0, unc["cwc"]))]:
            r[f"cov90_{lab}"] = float(np.mean(err <= half))
            r[f"width90_med_{lab}"] = float(np.median(2 * half))
            r[f"rhat_med_{lab}"] = float(np.median(rhat))
            flag = np.where(rhat <= 0.12, 0, np.where(rhat <= 0.18, 1, 2))
            r[f"flag_uncertain_share_{lab}"] = float(np.mean(flag == 2))
            if lab == "new":
                for c, clab in enumerate(["good", "caution", "uncertain"]):
                    m = flag == c
                    r[f"flag_{clab}_share"] = float(np.mean(m))
                    r[f"flag_{clab}_rmse"] = (
                        float(np.sqrt(np.mean((d["pred_B"][m, 0]
                                               - Yq[m, 0]) ** 2)))
                        if m.sum() > 20 else np.nan)
        rhat_c, half_c = apply_unc(d, 1, unc["ccc"])
        r["cov90_ccc_new"] = float(np.mean(
            np.abs(d["pred_B"][:, 1] - Yq[:, 1]) <= half_c))
        r["width90_ccc_med_new"] = float(np.median(2 * half_c))
        rows.append(r)
    df = pd.DataFrame(rows)
    df.to_csv(EXP / "outputs/metrics.csv", index=False)

    cal_rows = []
    for k, d in cal_data.items():
        rhat, half = apply_unc(d, 0, unc["cwc"])
        rhat_o, half_o = apply_old(d)
        err = np.abs(d["pred_B"][:, 0] - d["Y"][:, 0])
        cal_rows.append(dict(scenario=k, n=len(d["Y"]),
                             cov90_new=float(np.mean(err <= half)),
                             width90_med_new=float(np.median(2 * half)),
                             cov90_old=float(np.mean(err <= half_o)),
                             width90_med_old=float(np.median(2 * half_o))))
    pd.DataFrame(cal_rows).to_csv(EXP / "outputs/calibration_metrics.csv",
                                  index=False)

    core = df[~df.scenario.isin(SUBSET_SCEN)
              & ~df.scenario.str.startswith("spikes_strong")
              & ~df.scenario.str.startswith("spikes_two")
              & ~df.scenario.str.startswith("spikes_unbounded")
              & ~df.scenario.str.startswith("spikes_all")]
    edge = core[core.scenario != "clean"]
    clean = df[df.scenario == "clean"].iloc[0]

    def pooled_flag(lab):
        # equal-scenario pooled class RMSE over core scenarios
        out = {}
        for c, clab in enumerate(["good", "caution", "uncertain"]):
            num = den = 0.0
            for k in core.scenario:
                d = test_data[k]
                rhat, _ = (apply_old(d) if lab == "old"
                           else apply_unc(d, 0, unc["cwc"]))
                flag = np.where(rhat <= 0.12, 0,
                                np.where(rhat <= 0.18, 1, 2))
                m = flag == c
                if m.sum():
                    num += np.sum((d["pred_B"][m, 0] - d["Y"][m, 0]) ** 2) \
                        / len(d["Y"])
                    den += m.sum() / len(d["Y"])
            out[clab] = dict(share=float(den / len(core)),
                             rmse=float(np.sqrt(num / den)) if den else None)
        return out

    import scipy
    import sklearn
    summary = dict(
        runtime_s=round(time.time() - t0, 1),
        env=dict(python=sys.version.split()[0], executable=sys.executable,
                 numpy=np.__version__, pandas=pd.__version__,
                 scipy=scipy.__version__, sklearn=sklearn.__version__),
        split=dict(train=51000, test=5000, calibration=4000,
                   seed_split=int(mp.SEED), seed_edge=int(SEED),
                   model_seeds=[700, 701, 702, 703]),
        guard=guard.to_dict(),
        lut_equivalence_max_diff=lut_equiv,
        train_infos=train_infos,
        clean=dict(A_cwc=float(clean.A_cwc_rmse), B_cwc=float(clean.B_cwc_rmse),
                   A_ccc=float(clean.A_ccc_rmse), B_ccc=float(clean.B_ccc_rmse),
                   B_vs_A_cwc_pct=float(100 * (clean.B_cwc_rmse
                                               / clean.A_cwc_rmse - 1))),
        edge_mean_cwc=dict(A=float(edge.A_cwc_rmse.mean()),
                           B=float(edge.B_cwc_rmse.mean())),
        edge_median_cwc=dict(A=float(edge.A_cwc_rmse.median()),
                             B=float(edge.B_cwc_rmse.median())),
        edge_worst_cwc=dict(
            A=float(edge.A_cwc_rmse.max()), B=float(edge.B_cwc_rmse.max()),
            A_scenario=str(edge.loc[edge.A_cwc_rmse.idxmax(), "scenario"]),
            B_scenario=str(edge.loc[edge.B_cwc_rmse.idxmax(), "scenario"])),
        extra_spikes={r.scenario: dict(A_cwc=r.A_cwc_rmse, B_cwc=r.B_cwc_rmse,
                                       A_max_abs=r.max_abs_pred_A_cwc,
                                       B_max_abs=r.max_abs_pred_B_cwc,
                                       cov90_new=r.cov90_new,
                                       cov90_old=r.cov90_old)
                      for r in df.itertuples()
                      if r.scenario.startswith("spikes_")
                      and r.scenario != "noise_spikes"},
        uncertainty_new=unc,
        uncertainty_old_cwc_coef=cal_old["targets"]["cwc"]["coef"],
        test_core_eq_scen=dict(
            cov90_old=float(core.cov90_old.mean()),
            cov90_new=float(core.cov90_new.mean()),
            width90_med_old=float(core.width90_med_old.mean()),
            width90_med_new=float(core.width90_med_new.mean()),
            cov90_new_min_scen=float(core.cov90_new.min()),
            cov90_new_min_scenario=str(
                core.loc[core.cov90_new.idxmin(), "scenario"]),
            cov90_old_min_scen=float(core.cov90_old.min()),
            cov90_ccc_new=float(core.cov90_ccc_new.mean()),
            width90_ccc_med_new=float(core.width90_ccc_med_new.mean())),
        flag_pooled_core=dict(old=pooled_flag("old"),
                              new=pooled_flag("new")),
        acceptance=dict(
            clean_within_plus1pct=bool(clean.B_cwc_rmse
                                       <= 1.01 * clean.A_cwc_rmse),
            edge_mean_better=bool(edge.B_cwc_rmse.mean()
                                  < edge.A_cwc_rmse.mean()),
            strong_spikes_bounded=bool(
                df[df.scenario.str.startswith("spikes_")]
                .B_cwc_rmse.max() < 0.35)),
        note="synthetic edge proxies only; no field claim; no masking; "
             "flag thresholds 0.12/0.18 unchanged")
    json.dump(summary, open(EXP / "outputs/summary.json", "w"), indent=1)
    print(json.dumps({k: summary[k] for k in
                      ["runtime_s", "clean", "edge_mean_cwc",
                       "edge_worst_cwc", "extra_spikes",
                       "test_core_eq_scen", "flag_pooled_core",
                       "acceptance"]}, indent=1))
    make_figure(df)


FA_LABELS = {
    "clean": "پاک", "extreme_dust": "غبار شدید", "thin_cloud": "ابر نازک",
    "cloud_shadow": "سایه ابر", "saturated_wet_soil": "خاک اشباع خیس",
    "salinity_bright_soil": "خاک شور روشن",
    "senescence_brown": "پیری قهوه‌ای", "harvest_residue": "بقایای برداشت",
    "geometry_extreme": "هندسه افراطی", "srf_s2a_s2b_shift": "جابه‌جایی SRF",
    "band_dropout_b11": "حذف باند B11", "band_dropout_b5": "حذف باند B5",
    "noise_spikes": "جهش نویز", "road_edge_mix": "لبه جاده",
    "water_edge_mix": "لبه آب", "very_low_lai": "LAI خیلی کم",
    "very_high_lai": "LAI خیلی زیاد", "phenology_senescence": "مرحله پیری",
    "phenology_emergence": "مرحله سبز شدن", "prior_shift_high_cab": "Cab بالا",
    "prior_shift_low_cw": "Cw کم", "prior_shift_high_cw": "Cw زیاد",
    "spikes_strong_pm03_50pct": "جهش قوی ±۰٫۳ (۵۰٪)",
    "spikes_two_band_pm03_50pct": "جهش دو باند ±۰٫۳",
    "spikes_unbounded_pm05_25pct": "جهش ±۰٫۵ بدون کلیپ",
    "spikes_all_rows_pm03": "جهش ±۰٫۳ همه ردیف‌ها"}


def make_figure(df):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
    for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
        if (fonts / f).exists():
            font_manager.fontManager.addfont(str(fonts / f))
    plt.rcParams["font.family"] = "Vazirmatn"
    plt.rcParams["axes.unicode_minus"] = False
    fa = lambda v, d=3: f"{v:.{d}f}".translate(
        str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫"))
    d = df.sort_values("B_cwc_rmse", ascending=True).reset_index(drop=True)
    fig, axes = plt.subplots(1, 2, figsize=(15, 11),
                             gridspec_kw=dict(width_ratios=[1.25, 1]))
    yy = np.arange(len(d)); h = 0.38
    ax = axes[1]
    for off, col, c, lab in [(-h / 2, "A_cwc_rmse", "#c65d21",
                              "v3.2-lite بدون گارد"),
                             (h / 2, "B_cwc_rmse", "#1b7a4d",
                              "v3.2-lite + گارد ورودی")]:
        vals = d[col].to_numpy()
        ax.barh(yy + off, np.minimum(vals, 0.7), h, color=c, label=lab)
        for yv, v in zip(yy + off, vals):
            ax.text(min(v, 0.7) + 0.008, yv,
                    fa(v) if v <= 0.7 else fa(v, 1) + " »",
                    va="center", fontsize=8)
    ax.set_xlim(0, 0.85)
    ax.set_yticks(yy)
    ax.set_yticklabels([FA_LABELS.get(s, s) for s in d.scenario], fontsize=9)
    ax.set_xlabel("خطای آب کانوپی CWC ‏(kg/m²)؛ کمتر = بهتر")
    ax.set_title("گارد ورودی در سناریوهای لبه", loc="right", fontsize=14,
                 fontweight="bold")
    ax.legend(loc="lower right", fontsize=9); ax.grid(axis="x", alpha=.3)

    ax = axes[0]
    for off, col, c, lab in [(-h / 2, "cov90_old", "#c65d21",
                              "کالیبراسیون قبلی"),
                             (h / 2, "cov90_new", "#1b7a4d",
                              "کالیبراسیون لبه‌آگاه")]:
        vals = d[col].to_numpy()
        ax.barh(yy + off, vals, h, color=c, label=lab)
        for yv, v in zip(yy + off, vals):
            ax.text(v + 0.008, yv, fa(v, 2), va="center", fontsize=8)
    ax.axvline(0.90, color="black", ls="--", lw=1.2)
    ax.text(0.905, len(d) - 0.4, "هدف ۰٫۹۰", fontsize=9)
    ax.set_xlim(0, 1.12)
    ax.set_yticks(yy); ax.set_yticklabels([])
    ax.set_xlabel("پوشش بازه ۹۰٪ روی تست؛ نزدیک ۰٫۹۰ = بهتر")
    ax.set_title("پوشش عدم‌قطعیت: قبل و بعد از کالیبراسیون لبه‌آگاه",
                 loc="right", fontsize=14, fontweight="bold")
    ax.legend(loc="lower right", fontsize=9); ax.grid(axis="x", alpha=.3)
    fig.suptitle("آزمایش ۲۹: گارد ورودی + کالیبراسیون عدم‌قطعیت لبه‌آگاه "
                 "(سنتتیک؛ بدون ادعای دقت زمینی)",
                 x=0.98, ha="right", fontsize=16, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(EXP / "figures/fig1-fa-guard-uncertainty.png", dpi=160)
    plt.close(fig)
    print("figure saved")


if __name__ == "__main__":
    main()
