#!/usr/bin/env python3
"""Exp31 wave3: combined candidate version = Exp30 v3.3 multi-crop training
+ Exp29 input guard (inference-only) + edge-aware uncertainty recalibration
with an explicit band-dropout detection feature, as ONE version.

Inference-only combination from member caches -- NO retraining:
  v33_raw     Exp30 cache pgml_v33_multi members, raw spectra/features.
  v33_guard   same members + Exp29 guard at inference (guard fitted on the
              51k train split; guarded spectra + guarded build_features,
              exactly as Exp29 predict_B). Members were trained WITHOUT the
              guard, so this tests whether the guard is a free inference
              layer on top of v3.3 (Exp29 arm B had guard in training too).
  v32_guardB  reference: Exp29 cache arm B (v3.2-lite, guard at training
              and inference), guarded inference as in Exp29.

Same split/protocol as Exp27/29/30: 51k train / 5k test / 4k calibration
(split rng mp.SEED), model seeds 700-703. The v3.3 training set is
reconstructed deterministically exactly as Exp30 code (edge copies frac
0.175 rng SEED=20261229; multi-crop copies rng SEED+7) ONLY for the
own-training LUT distance/neighbour layer; cKDTree shape transform as
Exp29 lut_query, verified against common20.lut_predict on a sample.

Scenarios (test): Exp27 edge_suite core (rng SEED+1, SUBSET_SCEN excluded
as in Exp29) + Exp29 extra strong spikes (rng SEED+21) + Exp30 eval
proxies flooded/senescence/wet_soil (rng SEED+11, same order/transforms
as Exp30, imported from multicrop.py). Calibration split: clean + core
edge scenarios (rng SEED+11 as Exp29) + the 3 eval proxies (rng SEED+41),
equal scenario weight. No tuning on test.

Recalibration for v33_guard (NNLS expected-RMSE + interval grid search as
Exp29) PLUS band-dropout detection features from guard internals, computed
BEFORE repair on the layer-1 clipped spectrum: standardised spectral-
neighbour residuals z_j = |x_j - neighbour_pred_j| / resid_sd_j;
drop_max = max_j z_j and drop_b11 = z_B11, each capped at 10, squared in
the NNLS features; interval adds eps * min(drop_max,10)/10 (grid). An
identical recalibration WITHOUT the dropout features is fitted in the
same run as an ablation (B11-dropout coverage / good-class RMSE).

Real candidates: Exp28/30 protocol exactly (100 m blocks, cluster_map
phenology-candidate classes, 4 dates), v33_guard spectra, distance to the
v33 own training set, recalibrated flag; v33_raw recomputed alongside for
direct comparison with Exp30 recorded numbers. Candidate classes are
phenology candidates, NO crop labels; values not quotable as rice/wheat
CWC. No field-accuracy claim; SL2P not used; no pixel masking (guard
repairs/clips only); Hajeb and Landsat untouched; no commit/push.
"""
import importlib.util
import json
import os
import pickle
import sys
import time
from pathlib import Path

# Sequential CPU only; cap BLAS threads before numpy loads (wave-2 lesson).
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "2")

import numpy as np
import pandas as pd
from scipy.optimize import nnls
from scipy.spatial import cKDTree

HOME = Path.home()
REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/robustness/31_combined_guard_multicrop"
EXP25 = REPO / "experiments/25_pgml"
EXP27 = REPO / "experiments/robustness/27_robustness"
EXP28 = REPO / "experiments/robustness/28_crop_generalization"
EXP29 = REPO / "experiments/robustness/29_input_guard_uncertainty"
EXP30 = REPO / "experiments/robustness/30_multicrop_synthetic"

SEED = 20261229          # Exp27/29/30 scenario/augmentation seed
DROP_CAP = 10.0          # cap for standardised neighbour-residual features
SUBSET_SCEN = {"very_low_lai", "very_high_lai", "phenology_senescence",
               "phenology_emergence", "prior_shift_high_cab",
               "prior_shift_low_cw", "prior_shift_high_cw"}
CFG = None               # set after mp import (Exp25 PGML config)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


rb = load("rb27", EXP27 / "src/robustness.py")   # imports mp + common20 path
mp = rb.mp
gd = load("guard29", EXP29 / "src/guard.py")
mc = load("mc30", EXP30 / "src/multicrop.py")    # proxy fns; main guarded
cg = mc.cg                                       # Exp28 scene reader
from common20 import lut_predict, transform as lut_transform  # noqa: E402

CFG = mp.Cfg(w_aux=1.0, w_cons=0.1, w_range=0.1, aug=0.5, blend=0.25)
ORIG_BUILD = mp.build_features
assert rb.SEED == SEED and mc.SEED == SEED


def extra_spikes(x, Y, rng):
    """Exp29 extra strong spikes, copied exactly (logic and rng use)."""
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


def dropout_features(x, guard):
    """Band-dropout detection features from guard internals, BEFORE repair.

    Layer-1 projection only (non-finite fill + per-band clip, as in
    guard_spectra), then standardised spectral-neighbour residuals
    z_j = |x_j - (neigh_M x + neigh_c)_j| / resid_sd_j.
    Returns drop_max = max_j z_j and drop_b11 = z at B11 (index 8).
    A dropped band (replaced by a neighbour average) leaves a large
    neighbour residual even though the spectrum stays smooth-looking;
    spikes also score high, which is fine -- both should widen intervals.
    """
    x0 = np.asarray(x, float).copy()
    bad = ~np.isfinite(x0)
    if bad.any():
        x0[bad] = np.broadcast_to(guard.median, x0.shape)[bad]
    xc = np.clip(x0, guard.lo, guard.hi)
    pred = xc @ guard.neigh_M.T + guard.neigh_c
    z = np.abs(xc - pred) / guard.resid_sd
    return dict(drop_max=z.max(1), drop_b11=z[:, 8])


def rmse_bias(pred, truth):
    e = pred - truth
    return float(np.sqrt(np.mean(e ** 2))), float(np.mean(e))


def flag_from_rhat(rhat):
    """Flag thresholds 0.12/0.18 unchanged (user decision pending)."""
    return np.where(rhat <= 0.12, 0, np.where(rhat <= 0.18, 1, 2))


def unc_features(d, j, use_dropout=True):
    """NNLS design for target j (0=CWC lut col 2, 1=CCC lut col 3).

    Base columns as Exp29; dropout columns (capped, squared) inserted
    before the constant when use_dropout.
    """
    lc = 2 + j
    cols = [d["lut_sd"][:, lc] ** 2,
            np.maximum(d["dist"] - 0.05, 0) ** 2,
            d["ens_sd"][:, j] ** 2,
            (d["pred"][:, j] - d["lut_pred"][:, lc]) ** 2,
            d["guard_amount"] ** 2]
    if use_dropout:
        cols += [np.minimum(d["drop_max"], DROP_CAP) ** 2,
                 np.minimum(d["drop_b11"], DROP_CAP) ** 2]
    cols.append(np.ones(len(d["pred"])))
    return np.column_stack(cols)


def fit_uncertainty(cal_data, j, use_dropout, gamma_grid, delta_grid,
                    eps_grid):
    """Exp29 recalibration: NNLS expected-RMSE + interval grid search,
    equal scenario weight, worst-scenario shortfall penalty. Calibration
    split only."""
    Xs, es, ws, meta = [], [], [], []
    for k, d in cal_data.items():
        Xs.append(unc_features(d, j, use_dropout))
        es.append(np.abs(d["pred"][:, j] - d["Y"][:, j]))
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
    gamt = np.concatenate([cal_data[k]["guard_amount"] for k in cal_data])
    drop = np.minimum(np.concatenate([cal_data[k]["drop_max"]
                                      for k in cal_data]), DROP_CAP) / 10.0
    scen_masks = [meta == k for k in cal_data]
    best = None
    for alpha in [0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5]:
        for beta in [0, 0.2, 0.35, 0.5, 0.7]:
            for gamma in gamma_grid:
                base = alpha * rhat + beta * lut_sd + gamma * dist_ex
                for delta in delta_grid:
                    base2 = base + delta * gamt
                    for eps in (eps_grid if use_dropout else [0.0]):
                        half = base2 + eps * drop
                        cov_s = np.array([np.mean(err[m] <= half[m])
                                          for m in scen_masks])
                        pooled = float(cov_s.mean())
                        width = float(np.mean([np.median(2 * half[m])
                                               for m in scen_masks]))
                        short = float(np.mean(np.maximum(0, 0.88 - cov_s)))
                        score = (width + 1.5 * short
                                  + 5.0 * max(0.0, 0.90 - pooled))
                        if best is None or score < best[0]:
                            best = (score, alpha, beta, gamma, delta, eps,
                                    pooled, width, float(cov_s.min()))
    _, alpha, beta, gamma, delta, eps, pooled, width, cov_min = best
    return dict(coef=coef.tolist(), alpha=alpha, beta=beta, gamma=gamma,
                delta=delta, eps_drop=eps, use_dropout=bool(use_dropout),
                calib_coverage_eq_scen=pooled,
                calib_width_med_eq_scen=width,
                calib_coverage_min_scen=cov_min)


def apply_unc(d, j, u):
    rhat = np.sqrt(np.maximum(
        unc_features(d, j, u["use_dropout"]) @ np.array(u["coef"]), 0))
    half = (u["alpha"] * rhat + u["beta"] * d["lut_sd"][:, 2 + j]
            + u["gamma"] * np.maximum(d["dist"] - 0.05, 0)
            + u["delta"] * d["guard_amount"]
            + u.get("eps_drop", 0.0)
            * np.minimum(d["drop_max"], DROP_CAP) / 10.0)
    return rhat, half


def restore_members(cache_path, key_prefix):
    """Restore 4 cached members; STOP (raise) if cache missing/incomplete
    instead of retraining."""
    if not cache_path.exists():
        raise FileNotFoundError(
            f"member cache missing: {cache_path}; not retraining")
    cache = pickle.load(open(cache_path, "rb"))
    members, infos = [], []
    for s in range(4):
        seed = 700 + s
        if (key_prefix, seed) not in cache:
            raise KeyError(f"cache {cache_path} lacks {(key_prefix, seed)}; "
                           "not retraining")
        secs, state = cache[(key_prefix, seed)]
        m = mp.PGML(CFG, seed)
        for k, v in state.items():
            setattr(m, k, v)
        members.append(m)
        infos.append(dict(seed=seed, cached_train_secs=secs,
                          n_iter=int(state["n_iter"])))
    return members, infos


def main():
    t0 = time.time()
    for sub in ("outputs", "figures"):
        (EXP / sub).mkdir(parents=True, exist_ok=True)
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
          "resid_sd", np.round(guard.resid_sd, 4), flush=True)

    # ---- members from caches only (no retraining) ----
    v33_members, v33_infos = restore_members(
        EXP30 / "outputs/member_cache.pkl", "pgml_v33_multi")
    v32B_members, v32B_infos = restore_members(
        EXP29 / "outputs/member_cache.pkl", "B")
    print("members restored from cache", flush=True)

    # ---- reconstruct v3.3 training set exactly as Exp30 (LUT layer only)
    n_aug = int(.35 * len(fin))
    xa_edge, Ya_edge = rb.edge_augment_copies(
        x[fin], Y[fin], par.iloc[fin], np.random.default_rng(SEED),
        frac=.175)
    xm, Ym, manifest = mc.multicrop_copies(
        x[fin], Y[fin], np.random.default_rng(SEED + 7),
        n_aug - len(xa_edge))
    x_tr33 = np.vstack([x[fin], xa_edge, xm])
    Y_tr33 = np.vstack([Y[fin], Ya_edge, Ym])
    y_tr33 = mc.y_ref(Y_tr33)
    print("v33 train reconstruct", x_tr33.shape, manifest, flush=True)

    def make_lut_query(x_ref, y_ref):
        A, _ = lut_transform(x_ref, x_ref, "shape")
        tree = cKDTree(A)

        def lut_query(xq):
            Q = lut_transform(x_ref, xq, "shape")[1]
            d, ii = tree.query(Q, k=40, workers=2)
            w = 1.0 / (d + 1e-6); w = w / w.sum(1, keepdims=True)
            yn = y_ref[ii]
            pred = np.einsum("ij,ijk->ik", w, yn)
            var = np.einsum("ij,ijk->ik", w, (yn - pred[:, None, :]) ** 2)
            return pred, np.sqrt(var), d[:, 0]
        return lut_query

    lut33 = make_lut_query(x_tr33, y_tr33)     # v33 own-training LUT
    lutB = make_lut_query(x[fin], y[fin])      # Exp29 arm-B LUT (51k)
    # verify cKDTree query equivalence vs common20.lut_predict (sample)
    p1, s1, d1 = lut33(x[te][:200])
    p2, s2, d2, _, _ = lut_predict(x_tr33, y_tr33, x[te][:200], "shape")
    lut_equiv = float(max(np.abs(p1 - p2).max(), np.abs(s1 - s2).max(),
                          np.abs(d1 - d2).max()))
    assert lut_equiv < 1e-9, lut_equiv
    print("lut equivalence max diff", lut_equiv, flush=True)

    def predict_arm(members, xq, guarded):
        if guarded:
            xg, diag = gd.guard_spectra(xq, guard, return_diag=True)
            mp.build_features = guarded_build
            try:
                P = np.stack([m.predict(xg) for m in members])
            finally:
                mp.build_features = ORIG_BUILD
            return P, xg, diag
        return np.stack([m.predict(xq) for m in members]), xq, None

    def scenario_arrays(xq, Yq):
        """Point preds for 3 arms + uncertainty inputs for v33_guard
        (own LUT) and v32_guardB reference (Exp29 LUT)."""
        drop = dropout_features(xq, guard)
        P_raw, _, _ = predict_arm(v33_members, xq, guarded=False)
        P_g, xg, diag = predict_arm(v33_members, xq, guarded=True)
        P_b, _, _ = predict_arm(v32B_members, xq, guarded=True)
        lut_p, lut_sd, dist = lut33(xg)
        lut_p_b, lut_sd_b, dist_b = lutB(xg)
        return dict(
            Y=Yq,
            pred_raw=P_raw.mean(0), ens_sd_raw=P_raw.std(0),
            pred=P_g.mean(0), ens_sd=P_g.std(0),
            pred_b=P_b.mean(0), ens_sd_b=P_b.std(0),
            lut_pred=lut_p, lut_sd=lut_sd, dist=dist,
            lut_pred_b=lut_p_b, lut_sd_b=lut_sd_b, dist_b=dist_b,
            guard_amount=diag["max_abs_change"],
            n_repaired=diag["n_repaired"], clipped=diag["clipped"],
            drop_max=drop["drop_max"], drop_b11=drop["drop_b11"],
            max_abs_raw=float(np.max(np.abs(P_raw.mean(0)[:, 0]))),
            max_abs_guard=float(np.max(np.abs(P_g.mean(0)[:, 0]))),
            max_abs_b=float(np.max(np.abs(P_b.mean(0)[:, 0]))))

    def proxy_scenarios(xq, Yq, rng):
        out = {}
        for name, fn in mc.PROXIES.items():   # flooded, senescence, wet
            out[f"{name}_proxy"] = fn(xq.copy(), Yq.copy(), rng, "eval")
        return out

    # ---- calibration: clean + core edges (Exp29 rng) + 3 proxies ----
    cal_suite = rb.edge_suite(x[cal], Y[cal], par.iloc[cal],
                              np.random.default_rng(SEED + 11))
    cal_scen = {k: v for k, v in cal_suite.items() if k not in SUBSET_SCEN}
    cal_scen.update(proxy_scenarios(x[cal], Y[cal],
                                    np.random.default_rng(SEED + 41)))
    cal_data = {k: scenario_arrays(v[0], v[1]) for k, v in cal_scen.items()}
    print("calibration scenarios", list(cal_data), flush=True)

    # ---- test: core edges (Exp29 rng) + strong spikes + Exp30 proxies --
    test_suite = rb.edge_suite(x[te], Y[te], par.iloc[te],
                               np.random.default_rng(SEED + 1))
    test_scen = {k: v for k, v in test_suite.items()
                 if k not in SUBSET_SCEN}
    test_scen.update(extra_spikes(x[te], Y[te],
                                  np.random.default_rng(SEED + 21)))
    # Exp30 eval proxies exactly: rng SEED+11, order flooded/senescence/wet
    test_scen.update(proxy_scenarios(x[te], Y[te],
                                     np.random.default_rng(SEED + 11)))
    test_data = {}
    for k, (xq, Yq) in test_scen.items():
        test_data[k] = scenario_arrays(xq, Yq)
        print(k, "raw", round(rmse_bias(test_data[k]["pred_raw"][:, 0],
                                        Yq[:, 0])[0], 3),
              "guard", round(rmse_bias(test_data[k]["pred"][:, 0],
                                       Yq[:, 0])[0], 3),
              "v32B", round(rmse_bias(test_data[k]["pred_b"][:, 0],
                                      Yq[:, 0])[0], 3), flush=True)

    # ---- recalibration: with dropout features + identical ablation ----
    unc = {}
    unc_nodrop = {}
    for lab, j, gg, dg, eg in [("cwc", 0, [0, 0.5, 1, 2, 3],
                                [0, 0.25, 0.5, 1, 1.5],
                                [0, 0.02, 0.05, 0.1, 0.2]),
                               ("ccc", 1, [0, 1, 2, 4, 6],
                                [0, 0.5, 1, 2, 3],
                                [0, 0.04, 0.1, 0.2, 0.4])]:
        unc[lab] = fit_uncertainty(cal_data, j, True, gg, dg, eg)
        unc_nodrop[lab] = fit_uncertainty(cal_data, j, False, gg, dg, eg)
    print("uncertainty (dropout)", json.dumps(unc, indent=1), flush=True)
    print("uncertainty (ablation)", json.dumps(unc_nodrop, indent=1),
          flush=True)

    cal_old = json.load(open(EXP25 / "outputs/uncertainty_calibration.json"))
    exp29_unc = json.load(open(EXP29 / "outputs/summary.json"))[
        "uncertainty_new"]["cwc"]

    def apply_old(d):
        """Exp25 calibration coefficients on v33_guard features (context)."""
        c = cal_old["targets"]["cwc"]["coef"]
        coef = np.array([c[k] for k in ["a_sd_lut2", "b_dist2", "c_ens_sd2",
                                        "d_disagree2", "e_const"]])
        Xd = unc_features(d, 0, use_dropout=False)[:, [0, 1, 2, 3, 5]]
        rhat = np.sqrt(np.maximum(Xd @ coef, 0))
        half = (0.2 * rhat + 0.7 * d["lut_sd"][:, 2]
                + 2.0 * np.maximum(d["dist"] - 0.05, 0))
        return rhat, half

    def apply_exp29cal_b(d):
        """Exp29 recalibration applied to v32_guardB reference features."""
        d_b = dict(pred=d["pred_b"], ens_sd=d["ens_sd_b"],
                   lut_pred=d["lut_pred_b"], lut_sd=d["lut_sd_b"],
                   dist=d["dist_b"], guard_amount=d["guard_amount"],
                   drop_max=d["drop_max"], drop_b11=d["drop_b11"])
        u = dict(exp29_unc, use_dropout=False, eps_drop=0.0)
        return apply_unc(d_b, 0, u)

    # ---- synthetic metrics ----
    rows = []
    for k, d in test_data.items():
        Yq = d["Y"]
        r = dict(scenario=k, n=len(Yq),
                 max_abs_pred_v33raw_cwc=d["max_abs_raw"],
                 max_abs_pred_v33guard_cwc=d["max_abs_guard"],
                 max_abs_pred_v32guardB_cwc=d["max_abs_b"],
                 guard_repaired_share=float(np.mean(d["n_repaired"] > 0)),
                 guard_mean_max_change=float(np.mean(d["guard_amount"])),
                 guard_clipped_share=float(np.mean(d["clipped"] > 0)),
                 drop_max_med=float(np.median(d["drop_max"])),
                 drop_b11_med=float(np.median(d["drop_b11"])),
                 dist_med=float(np.median(d["dist"])))
        for arm, pk in [("v33raw", "pred_raw"), ("v33guard", "pred"),
                        ("v32guardB", "pred_b")]:
            for j, t in enumerate(["cwc", "ccc"]):
                r[f"{arm}_{t}_rmse"], r[f"{arm}_{t}_bias"] = rmse_bias(
                    d[pk][:, j], Yq[:, j])
        err = np.abs(d["pred"][:, 0] - Yq[:, 0])
        for lab, (rhat, half) in [("old", apply_old(d)),
                                  ("nodrop", apply_unc(d, 0,
                                                       unc_nodrop["cwc"])),
                                  ("new", apply_unc(d, 0, unc["cwc"]))]:
            r[f"cov90_{lab}"] = float(np.mean(err <= half))
            r[f"width90_med_{lab}"] = float(np.median(2 * half))
            r[f"rhat_med_{lab}"] = float(np.median(rhat))
            flag = flag_from_rhat(rhat)
            r[f"flag_uncertain_share_{lab}"] = float(np.mean(flag == 2))
            if lab in ("new", "nodrop"):
                for c, clab in enumerate(["good", "caution", "uncertain"]):
                    m = flag == c
                    r[f"flag_{clab}_share_{lab}"] = float(np.mean(m))
                    r[f"flag_{clab}_rmse_{lab}"] = (
                        float(np.sqrt(np.mean((d["pred"][m, 0]
                                               - Yq[m, 0]) ** 2)))
                        if m.sum() > 20 else np.nan)
        rhat_c, half_c = apply_unc(d, 1, unc["ccc"])
        r["cov90_ccc_new"] = float(np.mean(
            np.abs(d["pred"][:, 1] - Yq[:, 1]) <= half_c))
        r["width90_ccc_med_new"] = float(np.median(2 * half_c))
        err_b = np.abs(d["pred_b"][:, 0] - Yq[:, 0])
        _, half_b = apply_exp29cal_b(d)
        r["cov90_v32guardB_exp29cal"] = float(np.mean(err_b <= half_b))
        r["width90_v32guardB_med"] = float(np.median(2 * half_b))
        rows.append(r)
    df = pd.DataFrame(rows)
    df.to_csv(EXP / "outputs/metrics.csv", index=False)

    cal_rows = []
    for k, d in cal_data.items():
        err = np.abs(d["pred"][:, 0] - d["Y"][:, 0])
        row = dict(scenario=k, n=len(d["Y"]),
                   v33guard_cwc_rmse=rmse_bias(d["pred"][:, 0],
                                               d["Y"][:, 0])[0])
        for lab, (rhat, half) in [("old", apply_old(d)),
                                  ("nodrop", apply_unc(d, 0,
                                                       unc_nodrop["cwc"])),
                                  ("new", apply_unc(d, 0, unc["cwc"]))]:
            row[f"cov90_{lab}"] = float(np.mean(err <= half))
            row[f"width90_med_{lab}"] = float(np.median(2 * half))
        cal_rows.append(row)
    pd.DataFrame(cal_rows).to_csv(EXP / "outputs/calibration_metrics.csv",
                                  index=False)

    core_proxy = [k for k in test_data
                  if not k.startswith(("spikes_strong", "spikes_two",
                                       "spikes_unbounded", "spikes_all"))]
    core = df[df.scenario.isin(core_proxy)]
    edge = core[core.scenario != "clean"]
    clean = df[df.scenario == "clean"].iloc[0]
    by = df.set_index("scenario")

    def pooled_flag(u):
        out = {}
        for c, clab in enumerate(["good", "caution", "uncertain"]):
            num = den = 0.0
            for k in core_proxy:
                d = test_data[k]
                rhat, _ = apply_unc(d, 0, u)
                m = flag_from_rhat(rhat) == c
                if m.sum():
                    num += np.sum((d["pred"][m, 0] - d["Y"][m, 0]) ** 2) \
                        / len(d["Y"])
                    den += m.sum() / len(d["Y"])
            out[clab] = dict(share=float(den / len(core_proxy)),
                             rmse=float(np.sqrt(num / den)) if den else None)
        return out

    # ---- real candidate protocol (Exp28/30 exactly) ----
    coef25 = cal_old["targets"]["cwc"]["coef"]
    cmap = np.load(EXP28 / "outputs/cluster_map.npz")
    labels, farm = cmap["labels"], cmap["farm"]
    bh, bw = labels.shape
    lut_full = make_lut_query(x, y)      # Exp28 reference distance
    ds = cg.scene_dirs()
    rrows = []
    for dstr in ["20200301", "20200405", "20200828", "20201017"]:
        xs, scl, _, _ = cg.read_scene(ds[dstr])
        assert xs.shape[0] // 5 == bh and xs.shape[1] // 5 == bw, xs.shape
        xb = xs[:bh * 5, :bw * 5].reshape(bh, 5, bw, 5, 10)
        xbm = np.nanmedian(xb, axis=(1, 3)).reshape(-1, 10)
        xbm = np.nan_to_num(xbm, nan=0.0)
        _, _, dist_v31 = lut_full(xbm)
        groups = [("sugarcane_farms_ref", farm.ravel())] + \
                 [(f"cluster{k}_{mc.GROUP_NAMES[k]}", labels.ravel() == k)
                  for k in range(7)]
        # v33_raw: Exp30 protocol/flag approximation, recomputed
        P_raw, _, _ = predict_arm(v33_members, xbm, guarded=False)
        lut_p, lut_sd, dist = lut33(xbm)
        rhat_raw = np.sqrt(np.maximum(
            coef25["a_sd_lut2"] * lut_sd[:, 2] ** 2
            + coef25["b_dist2"] * np.maximum(dist - .05, 0) ** 2
            + coef25["d_disagree2"] * (P_raw.mean(0)[:, 0]
                                       - lut_p[:, 2]) ** 2
            + coef25["e_const"], 0))
        # v33_guard: guarded spectra, own LUT, recalibrated flag/interval
        P_g, xg, diag = predict_arm(v33_members, xbm, guarded=True)
        drop = dropout_features(xbm, guard)
        lut_pg, lut_sdg, dist_g = lut33(xg)
        d_real = dict(pred=P_g.mean(0), ens_sd=P_g.std(0),
                      lut_pred=lut_pg, lut_sd=lut_sdg, dist=dist_g,
                      guard_amount=diag["max_abs_change"],
                      drop_max=drop["drop_max"], drop_b11=drop["drop_b11"])
        rhat_g, half_g = apply_unc(d_real, 0, unc["cwc"])
        for model, P, lp, lsd, dst, rhat, half in [
                ("v33_raw", P_raw.mean(0), lut_p, lut_sd, dist, rhat_raw,
                 None),
                ("v33_guard", P_g.mean(0), lut_pg, lut_sdg, dist_g, rhat_g,
                 half_g)]:
            flag = flag_from_rhat(rhat)
            for gname, sel in groups:
                if sel.sum() < 20:
                    continue
                rrows.append(dict(
                    date=dstr, group=gname, model=model, n=int(sel.sum()),
                    cwc_med=float(np.median(P[sel, 0])),
                    ccc_med=float(np.median(P[sel, 1])),
                    lut_cwc_med=float(np.median(lp[sel, 2])),
                    dist_med=float(np.median(dst[sel])),
                    dist_v31_med=float(np.median(dist_v31[sel])),
                    sd_med=float(np.median(lsd[sel, 2])),
                    rmse_hat_med=float(np.median(rhat[sel])),
                    width90_med=(float(np.median(2 * half[sel]))
                                 if half is not None else np.nan),
                    guard_repaired_share=float(
                        np.mean(diag["n_repaired"][sel] > 0)),
                    guard_mean_max_change=float(
                        np.mean(diag["max_abs_change"][sel])),
                    drop_max_med=float(np.median(drop["drop_max"][sel])),
                    flag_good=float((flag[sel] == 0).mean()),
                    flag_caution=float((flag[sel] == 1).mean()),
                    flag_uncertain=float((flag[sel] == 2).mean())))
        print("real", dstr, flush=True)
    real = pd.DataFrame(rrows)
    real.to_csv(EXP / "outputs/real_candidate_metrics.csv", index=False)

    def real_row(date, group, model):
        r = real[(real.date == date) & (real.group == group)
                 & (real.model == model)]
        return r.iloc[0].to_dict() if len(r) else {}

    exp30_real = pd.read_csv(EXP30 / "outputs/real_candidate_metrics.csv")
    exp30_syn = pd.read_csv(EXP30 / "outputs/synthetic_metrics.csv")

    def exp30_row(date, group):
        r = exp30_real[(exp30_real.date == int(date))
                       & (exp30_real.group == group)
                       & (exp30_real.model == "pgml_v33_multi")]
        return r.iloc[0].to_dict() if len(r) else {}

    rice_g = real_row("20200828", "cluster4_rice_like_flooded_candidate",
                      "v33_guard")
    rice_r = real_row("20200828", "cluster4_rice_like_flooded_candidate",
                      "v33_raw")
    rice_30 = exp30_row("20200828", "cluster4_rice_like_flooded_candidate")
    farm_g = real_row("20200828", "sugarcane_farms_ref", "v33_guard")
    farm_30 = exp30_row("20200828", "sugarcane_farms_ref")
    bare_g = real_row("20200828", "cluster0_bare_bright_candidate",
                      "v33_guard")
    bare_30 = exp30_row("20200828", "cluster0_bare_bright_candidate")

    strong = ["spikes_strong_pm03_50pct", "spikes_two_band_pm03_50pct",
              "spikes_unbounded_pm05_25pct", "spikes_all_rows_pm03"]
    pooled_cov_new = float(core.cov90_new.mean())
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
        members=dict(v33_multi_cached=v33_infos, v32_guardB_cached=v32B_infos,
                     retrained=False),
        guard=guard.to_dict(),
        dropout_feature=dict(
            definition="z_j=|x_j-neighbour_pred_j|/resid_sd_j on layer-1 "
                       "clipped spectrum before repair; drop_max=max_j z_j, "
                       "drop_b11=z_B11; capped at 10, squared in NNLS; "
                       "interval eps*min(drop_max,10)/10",
            cap=DROP_CAP),
        lut_equivalence_max_diff=lut_equiv,
        v33_train_reconstruct=dict(n=int(len(x_tr33)), manifest=manifest),
        clean=dict(v33raw_cwc=float(clean.v33raw_cwc_rmse),
                   v33guard_cwc=float(clean.v33guard_cwc_rmse),
                   v32guardB_cwc=float(clean.v32guardB_cwc_rmse),
                   v33raw_ccc=float(clean.v33raw_ccc_rmse),
                   v33guard_ccc=float(clean.v33guard_ccc_rmse),
                   guard_vs_raw_cwc_pct=float(
                       100 * (clean.v33guard_cwc_rmse
                              / clean.v33raw_cwc_rmse - 1))),
        edge_mean_cwc_core_proxy=dict(
            v33raw=float(edge.v33raw_cwc_rmse.mean()),
            v33guard=float(edge.v33guard_cwc_rmse.mean()),
            v32guardB=float(edge.v32guardB_cwc_rmse.mean())),
        key_scenarios_cwc={k: dict(
            v33raw=float(by.loc[k, "v33raw_cwc_rmse"]),
            v33guard=float(by.loc[k, "v33guard_cwc_rmse"]),
            v32guardB=float(by.loc[k, "v32guardB_cwc_rmse"]),
            cov90_new=float(by.loc[k, "cov90_new"]),
            cov90_nodrop=float(by.loc[k, "cov90_nodrop"]),
            width90_med_new=float(by.loc[k, "width90_med_new"]))
            for k in ["clean", "noise_spikes", "saturated_wet_soil",
                      "band_dropout_b11", "band_dropout_b5",
                      "extreme_dust", "thin_cloud", "flooded_proxy",
                      "senescence_proxy", "wet_soil_proxy"] + strong},
        uncertainty_new=unc,
        uncertainty_ablation_nodrop=unc_nodrop,
        test_core_proxy_eq_scen=dict(
            n_scenarios=int(len(core)),
            cov90_old=float(core.cov90_old.mean()),
            cov90_nodrop=float(core.cov90_nodrop.mean()),
            cov90_new=float(core.cov90_new.mean()),
            width90_med_old=float(core.width90_med_old.mean()),
            width90_med_nodrop=float(core.width90_med_nodrop.mean()),
            width90_med_new=float(core.width90_med_new.mean()),
            cov90_new_min_scen=float(core.cov90_new.min()),
            cov90_new_min_scenario=str(
                core.loc[core.cov90_new.idxmin(), "scenario"]),
            cov90_ccc_new=float(core.cov90_ccc_new.mean()),
            flag_uncertain_share_new=float(
                core.flag_uncertain_share_new.mean())),
        dropout_ablation_b11=dict(
            cov90_new=float(by.loc["band_dropout_b11", "cov90_new"]),
            cov90_nodrop=float(by.loc["band_dropout_b11", "cov90_nodrop"]),
            width90_med_new=float(
                by.loc["band_dropout_b11", "width90_med_new"]),
            width90_med_nodrop=float(
                by.loc["band_dropout_b11", "width90_med_nodrop"]),
            flag_good_share_new=float(
                by.loc["band_dropout_b11", "flag_good_share_new"]),
            flag_good_share_nodrop=float(
                by.loc["band_dropout_b11", "flag_good_share_nodrop"]),
            flag_good_rmse_new=float(
                by.loc["band_dropout_b11", "flag_good_rmse_new"]),
            flag_good_rmse_nodrop=float(
                by.loc["band_dropout_b11", "flag_good_rmse_nodrop"]),
            drop_max_med=float(by.loc["band_dropout_b11", "drop_max_med"]),
            drop_b11_med=float(by.loc["band_dropout_b11", "drop_b11_med"]),
            drop_max_med_clean=float(by.loc["clean", "drop_max_med"]),
            drop_b11_med_clean=float(by.loc["clean", "drop_b11_med"])),
        flag_pooled_core_proxy=dict(new=pooled_flag(unc["cwc"]),
                                    nodrop=pooled_flag(unc_nodrop["cwc"])),
        reproduction_vs_exp30=dict(
            clean_v33raw_cwc_exp30=float(exp30_syn[
                (exp30_syn.scenario == "clean")
                & (exp30_syn.model == "pgml_v33_multi")].cwc_rmse.iloc[0]),
            noise_spikes_v33raw_cwc_exp30=float(exp30_syn[
                (exp30_syn.scenario == "edge_noise_spikes")
                & (exp30_syn.model == "pgml_v33_multi")].cwc_rmse.iloc[0]),
            flooded_v33raw_cwc_exp30=float(exp30_syn[
                (exp30_syn.scenario == "flooded_proxy")
                & (exp30_syn.model == "pgml_v33_multi")].cwc_rmse.iloc[0]),
            rice_dist_v33raw_recomputed=float(rice_r["dist_med"]),
            rice_dist_exp30=float(rice_30["dist_med"]),
            rice_uncertain_v33raw_recomputed=float(rice_r["flag_uncertain"]),
            rice_uncertain_exp30=float(rice_30["flag_uncertain"])),
        real_key=dict(
            rice_like_20200828=dict(v33_raw=rice_r, v33_guard=rice_g,
                                    exp30_v33=rice_30),
            sugarcane_farms_20200828=dict(v33_guard=farm_g,
                                          exp30_v33=farm_30),
            bare_20200828=dict(v33_guard=bare_g, exp30_v33=bare_30)),
        acceptance=dict(
            clean_within_plus1pct=bool(clean.v33guard_cwc_rmse
                                       <= 1.01 * clean.v33raw_cwc_rmse),
            noise_spikes_cwc_lt_0p25=bool(
                by.loc["noise_spikes", "v33guard_cwc_rmse"] < 0.25),
            strong_spikes_all_lt_0p35=bool(
                df[df.scenario.isin(strong)].v33guard_cwc_rmse.max() < 0.35),
            flooded_within_plus5pct_raw=bool(
                by.loc["flooded_proxy", "v33guard_cwc_rmse"]
                <= 1.05 * by.loc["flooded_proxy", "v33raw_cwc_rmse"]),
            pooled_coverage_0p88_0p92=bool(0.88 <= pooled_cov_new <= 0.92),
            wet_soil_coverage_target_ge_0p80=bool(
                by.loc["saturated_wet_soil", "cov90_new"] >= 0.80),
            b11_dropout_coverage_target_ge_0p80=bool(
                by.loc["band_dropout_b11", "cov90_new"] >= 0.80)),
        note="inference-only combination from caches; synthetic + candidate "
             "spectra only; no field/crop accuracy claim; candidate "
             "classes are phenology candidates without labels, values not "
             "quotable as rice/wheat CWC; no masking; flag thresholds "
             "0.12/0.18 unchanged; no tuning on test")
    json.dump(summary, open(EXP / "outputs/summary.json", "w"), indent=1,
              default=float)
    print(json.dumps({k: summary[k] for k in
                      ["runtime_s", "clean", "edge_mean_cwc_core_proxy",
                       "key_scenarios_cwc", "test_core_proxy_eq_scen",
                       "dropout_ablation_b11", "flag_pooled_core_proxy",
                       "acceptance"]}, indent=1, default=float))
    make_figure(df, real)


FA_LABELS = {
    "clean": "پاک", "extreme_dust": "غبار شدید", "thin_cloud": "ابر نازک",
    "saturated_wet_soil": "خاک اشباع خیس",
    "band_dropout_b11": "حذف باند B11", "noise_spikes": "جهش نویز",
    "flooded_proxy": "غرقابی (پروکسی)",
    "wet_soil_proxy": "خاک خیس (پروکسی)",
    "spikes_strong_pm03_50pct": "جهش قوی ±۰٫۳ (۵۰٪)",
    "spikes_unbounded_pm05_25pct": "جهش ±۰٫۵ بدون کلیپ"}


def make_figure(df, real):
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
    # matplotlib here shapes RTL natively; do NOT use arabic_reshaper/bidi
    # (double-reversed in Exp30).
    fa = lambda v, d=3: f"{v:.{d}f}".translate(
        str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫"))
    by = df.set_index("scenario")
    scen = ["clean", "flooded_proxy", "wet_soil_proxy",
            "saturated_wet_soil", "band_dropout_b11", "extreme_dust",
            "thin_cloud", "noise_spikes", "spikes_strong_pm03_50pct",
            "spikes_unbounded_pm05_25pct"]
    fig, axes = plt.subplots(1, 2, figsize=(15, 7))
    yy = np.arange(len(scen)); h = 0.26
    ax = axes[1]
    for off, col, c, lab in [(-h, "v33raw_cwc_rmse", "#c65d21",
                              "v3.3 خام (بدون گارد)"),
                             (0.0, "v33guard_cwc_rmse", "#1b7a4d",
                              "v3.3 + گارد ورودی"),
                             (h, "v32guardB_cwc_rmse", "#4a6fa5",
                              "v3.2-lite + گارد (مرجع)")]:
        vals = by.loc[scen, col].to_numpy()
        ax.barh(yy + off, np.minimum(vals, 0.7), h, color=c, label=lab)
        for yv, v in zip(yy + off, vals):
            ax.text(min(v, 0.7) + 0.008, yv,
                    fa(v) if v < 10 else fa(v, 1) + " »",
                    va="center", fontsize=8)
    ax.set_xlim(0, 0.88)
    ax.set_yticks(yy)
    ax.set_yticklabels([FA_LABELS.get(s, s) for s in scen], fontsize=9)
    ax.set_xlabel("خطای آب کانوپی CWC ‏(kg/m²)؛ کمتر = بهتر")
    ax.set_title("الف) خطای سنتتیک: ترکیب v3.3 + گارد", loc="right",
                 fontsize=13, fontweight="bold")
    ax.legend(loc="lower right", fontsize=9); ax.grid(axis="x", alpha=.3)

    ax = axes[0]
    for off, col, c, lab in [(-h / 2 - 0.02, "cov90_nodrop", "#c65d21",
                              "بازکالیبراسیون بدون ویژگی حذف باند"),
                             (h / 2 + 0.02, "cov90_new", "#1b7a4d",
                              "با ویژگی تشخیص حذف باند")]:
        vals = by.loc[scen, col].to_numpy()
        ax.barh(yy + off, vals, h + 0.04, color=c, label=lab)
        for yv, v in zip(yy + off, vals):
            ax.text(v + 0.008, yv, fa(v, 2), va="center", fontsize=8)
    ax.axvline(0.90, color="black", ls="--", lw=1.2)
    ax.text(0.905, len(scen) - 1.62, "هدف ۰٫۹۰", fontsize=9,
            bbox=dict(facecolor="white", alpha=0.85, edgecolor="none", pad=1))
    ax.set_xlim(0, 1.14)
    ax.set_yticks(yy)
    ax.set_yticklabels([FA_LABELS.get(s, s) for s in scen], fontsize=9)
    ax.set_xlabel("پوشش بازه ۹۰٪ روی تست؛ نزدیک ۰٫۹۰ = بهتر")
    ax.set_title("ب) پوشش عدم‌قطعیت v3.3 + گارد", loc="right",
                 fontsize=13, fontweight="bold")
    ax.legend(loc="center right", bbox_to_anchor=(0.995, 0.30),
              fontsize=8); ax.grid(axis="x", alpha=.3)
    fig.suptitle("آزمایش ۳۱: نسخه ترکیبی v3.3 چندمحصولی + گارد ورودی + "
                 "بازکالیبراسیون عدم‌قطعیت (سنتتیک؛ بدون ادعای دقت زمینی)",
                 x=0.98, ha="right", fontsize=15, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(EXP / "figures/fig1-fa-combined-guard-multicrop.png",
                dpi=160)
    plt.close(fig)
    print("figure saved")


if __name__ == "__main__":
    main()
