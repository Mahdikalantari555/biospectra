#!/usr/bin/env python3
"""Exp33 wave5: physical wet soil in calibration+training, dropout-flag
A/B, band-dropout augmentation. Arms (same 51k/5k/4k split, seeds 700-703):
  A exp32_physcal        Exp32 guard-train cache members + physical
                         calibration only (no retraining).
  B physwet_train        retrained guard-train recipe; Exp30 wet proxy
                         (0.25 floor) replaced by physical saturated
                         copies (soil-share only, no floor); physical
                         calibration.
  C physwet_dropout_aug  B training set + 2975 band-dropout copies
                         (2/3 B11, 1/3 B5) + physical calibration.
Physical wet scenario x*(1-s*f_soil*(1-wet)) replaces saturated_wet_soil
in calibration+acceptance; old scenario + old wet proxy are test
report-only labelled nonphysical bounds. Flag A/B on arm B: cap z=3 vs
10 and/or drop_b11 excluded from rhat (interval eps term only), criterion
predeclared in FINDING.md. No field claim; SL2P not used; no masking;
Hajeb/Landsat untouched; candidate classes are phenology candidates, no
crop labels; no push. Sequential CPU, BLAS=2, per-member cache.
"""
import importlib.util
import itertools
import json
import os
import pickle
import sys
import time
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "2")

import numpy as np
import pandas as pd
from scipy.optimize import nnls
from scipy.spatial import cKDTree

HOME = Path.home()
REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/robustness/33_physical_wetsoil_flag_ab"
EXP25 = REPO / "experiments/25_pgml"
EXP28 = REPO / "experiments/robustness/28_crop_generalization"
EXP32 = REPO / "experiments/robustness/32_guard_train_wetsoil_audit"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


r32 = load("run_exp32", EXP32 / "src/run_exp32.py")
r31, rb, mp, gd, mc, cg = r32.r31, r32.rb, r32.mp, r32.gd, r32.mc, r32.cg
from common20 import lut_predict, transform as lut_transform  # noqa: E402

SEED = r31.SEED
SUBSET_SCEN = r31.SUBSET_SCEN
CFG = r31.CFG
ORIG_BUILD = r31.ORIG_BUILD
STRONG = ["spikes_strong_pm03_50pct", "spikes_two_band_pm03_50pct",
          "spikes_unbounded_pm05_25pct", "spikes_all_rows_pm03"]
GRIDS = {"cwc": ([0, 0.5, 1, 2, 3], [0, 0.25, 0.5, 1, 1.5],
                 [0, 0.02, 0.05, 0.1, 0.2]),
         "ccc": ([0, 1, 2, 4, 6], [0, 0.5, 1, 2, 3],
                 [0, 0.04, 0.1, 0.2, 0.4])}


# ---------- physical wet proxy (Exp30 wet, soil-share only, no floor) ----
def wet_physical_proxy(x, Y, rng, variant="train"):
    n = len(x)
    s = rng.uniform(.4, 1.0, n) if variant == "train" \
        else rng.uniform(.6, 1.1, n)
    vec = mc.WET_TRAIN if variant == "train" else mc.WET_EVAL
    fsoil = np.clip(np.nan_to_num(Y[:, 5], nan=.2), 0, 1)
    s_eff = np.minimum(s * fsoil, 1.0)          # no 0.25 floor
    return np.clip(x * (1 - s_eff[:, None] * (1 - vec)), 1e-4, None), Y.copy()


def multicrop_copies_physwet(x, Y, rng, n_total):
    """mc.multicrop_copies with identical rng draws/order, wet physical."""
    per = n_total // 3
    elig = {"flooded": np.where(Y[:, 2] > 0.3)[0],
            "senescence": np.where((Y[:, 2] > 0.5) & (Y[:, 4] > 25))[0],
            "wet_soil": np.arange(len(x))}
    fns = {"flooded": mc.flooded, "senescence": mc.senescence,
           "wet_soil": wet_physical_proxy}
    xs, Ys, manifest = [], [], []
    for name in ("flooded", "senescence", "wet_soil"):
        idx = rng.choice(elig[name], per, replace=False)
        xo, Yo = fns[name](x[idx].copy(), Y[idx].copy(), rng, "train")
        xs.append(xo); Ys.append(Yo)
        manifest.append(dict(proxy=name, n=per,
                             source_pool=int(len(elig[name]))))
    return np.vstack(xs), np.vstack(Ys), manifest


def band_dropout_copies(x, Y, rng, n_total=2975):
    """Dropped band = neighbour average (edge-suite definition), Y kept."""
    idx = rng.choice(len(x), n_total, replace=False)
    xo, Yo = x[idx].copy(), Y[idx].copy()
    n_b11 = int(round(2 * n_total / 3))
    xo[:n_b11, 8] = 0.5 * (xo[:n_b11, 7] + xo[:n_b11, 9])   # B11
    xo[n_b11:, 3] = 0.5 * (xo[n_b11:, 2] + xo[n_b11:, 4])   # B5
    return xo, Yo, dict(n=n_total, n_b11=n_b11, n_b5=n_total - n_b11)


# ---------- uncertainty variants (cap / drop_b11-in-rhat) -----------------
def unc_features_v(d, j, cap=10.0, use_b11=True):
    lc = 2 + j
    cols = [d["lut_sd"][:, lc] ** 2,
            np.maximum(d["dist"] - 0.05, 0) ** 2,
            d["ens_sd"][:, j] ** 2,
            (d["pred"][:, j] - d["lut_pred"][:, lc]) ** 2,
            d["guard_amount"] ** 2,
            np.minimum(d["drop_max"], cap) ** 2]
    if use_b11:
        cols.append(np.minimum(d["drop_b11"], cap) ** 2)
    cols.append(np.ones(len(d["pred"])))
    return np.column_stack(cols)


def fit_uncertainty_v(cal_data, j, cap, use_b11, gamma_grid, delta_grid,
                      eps_grid):
    """Exp31 fit_uncertainty, generalised cap/use_b11; identical to it for
    cap=10, use_b11=True (drop term min(drop_max,cap)/cap = /10). Grid
    evaluated in the original nested-loop order, first-best tie-break."""
    keys = list(cal_data)
    Xs, es, ws = [], [], []
    for k in keys:
        d = cal_data[k]
        Xs.append(unc_features_v(d, j, cap, use_b11))
        es.append(np.abs(d["pred"][:, j] - d["Y"][:, j]))
        ws.append(np.full(len(d["Y"]), 1.0 / (len(keys) * len(d["Y"]))))
    Xd = np.vstack(Xs); err = np.concatenate(es); w = np.concatenate(ws)
    sw = np.sqrt(w / w.mean())
    coef, _ = nnls(Xd * sw[:, None], (err ** 2) * sw)
    rhat = np.sqrt(np.maximum(Xd @ coef, 0))
    comp = [rhat,
            np.concatenate([cal_data[k]["lut_sd"][:, 2 + j] for k in keys]),
            np.maximum(np.concatenate([cal_data[k]["dist"] for k in keys])
                       - 0.05, 0),
            np.concatenate([cal_data[k]["guard_amount"] for k in keys]),
            np.minimum(np.concatenate([cal_data[k]["drop_max"]
                                       for k in keys]), cap) / cap]
    combos = np.array(list(itertools.product(
        [0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5], [0, 0.2, 0.35, 0.5, 0.7],
        gamma_grid, delta_grid, eps_grid)), float)   # alpha,beta,g,d,eps
    bounds = np.cumsum([0] + [len(cal_data[k]["Y"]) for k in keys])
    cov = np.empty((len(keys), len(combos)))
    width = np.empty_like(cov)
    C = np.column_stack(comp)                          # n x 5
    for si in range(len(keys)):
        sl = slice(bounds[si], bounds[si + 1])
        for c0 in range(0, len(combos), 875):
            half = C[sl] @ combos[c0:c0 + 875].T       # n x chunk
            cov[si, c0:c0 + 875] = (err[sl, None] <= half).mean(0)
            width[si, c0:c0 + 875] = np.median(2 * half, axis=0)
    pooled = cov.mean(0)
    score = (width.mean(0) + 1.5 * np.maximum(0, 0.88 - cov).mean(0)
             + 5.0 * np.maximum(0.0, 0.90 - pooled))
    b = int(np.argmin(score))
    alpha, beta, gamma, delta, eps = combos[b]
    return dict(coef=coef.tolist(), alpha=float(alpha), beta=float(beta),
                gamma=float(gamma), delta=float(delta), eps_drop=float(eps),
                cap=float(cap), use_b11=bool(use_b11),
                calib_coverage_eq_scen=float(pooled[b]),
                calib_width_med_eq_scen=float(width.mean(0)[b]),
                calib_coverage_min_scen=float(cov[:, b].min()))


def apply_unc_v(d, j, u):
    rhat = np.sqrt(np.maximum(
        unc_features_v(d, j, u["cap"], u["use_b11"]) @ np.array(u["coef"]),
        0))
    half = (u["alpha"] * rhat + u["beta"] * d["lut_sd"][:, 2 + j]
            + u["gamma"] * np.maximum(d["dist"] - 0.05, 0)
            + u["delta"] * d["guard_amount"]
            + u["eps_drop"] * np.minimum(d["drop_max"], u["cap"]) / u["cap"])
    return rhat, half


def rmse_bias(pred, truth):
    return r31.rmse_bias(pred, truth)


def main():
    t0 = time.time()
    for sub in ("outputs", "outputs/cache", "figures"):
        (EXP / sub).mkdir(parents=True, exist_ok=True)
    x, Y, y = mp.load_dataset(EXP25 / "outputs/lut_v31.npz",
                              EXP25 / "outputs/lut_v31_parameters.csv")
    par = pd.read_csv(EXP25 / "outputs/lut_v31_parameters.csv")
    rng = np.random.default_rng(mp.SEED)
    idx = rng.permutation(len(x))
    fin, te, cal = idx[:51000], idx[51000:56000], idx[56000:]
    assert len(fin) == 51000 and len(te) == 5000 and len(cal) == 4000
    guard = gd.fit_guard(x[fin])
    guarded_build = gd.guarded_build_features(guard)

    # ---- training sets ----
    n_aug = int(.35 * len(fin))
    xa_edge, Ya_edge = rb.edge_augment_copies(
        x[fin], Y[fin], par.iloc[fin], np.random.default_rng(SEED),
        frac=.175)
    xm_old, Ym_old, manifest_old = mc.multicrop_copies(
        x[fin], Y[fin], np.random.default_rng(SEED + 7),
        n_aug - len(xa_edge))
    xm_phys, Ym_phys, manifest_phys = multicrop_copies_physwet(
        x[fin], Y[fin], np.random.default_rng(SEED + 7),
        n_aug - len(xa_edge))
    # isolation check: flooded/senescence thirds identical, wet differs
    per = (n_aug - len(xa_edge)) // 3
    assert np.array_equal(xm_old[:2 * per], xm_phys[:2 * per])
    assert not np.array_equal(xm_old[2 * per:], xm_phys[2 * per:])
    x_drop, Y_drop, drop_manifest = band_dropout_copies(
        x[fin], Y[fin], np.random.default_rng(SEED + 77))
    train_sets = {
        "A_exp32_physcal": (np.vstack([x[fin], xa_edge, xm_old]),
                            np.vstack([Y[fin], Ya_edge, Ym_old])),
        "B_physwet_train": (np.vstack([x[fin], xa_edge, xm_phys]),
                            np.vstack([Y[fin], Ya_edge, Ym_phys])),
        "C_physwet_dropout_aug": (
            np.vstack([x[fin], xa_edge, xm_phys, x_drop]),
            np.vstack([Y[fin], Ya_edge, Ym_phys, Y_drop]))}
    print({k: v[0].shape for k, v in train_sets.items()},
          manifest_phys, drop_manifest, flush=True)

    # ---- members: A from Exp32 cache, B/C retrained with own cache ----
    cache_path = EXP / "outputs/cache/member_cache.pkl"
    cache = pickle.load(open(cache_path, "rb")) if cache_path.exists() else {}
    exp32_cache = pickle.load(
        open(EXP32 / "outputs/cache/member_cache.pkl", "rb"))
    members, infos = {}, {}
    for arm, (x_tr, Y_tr) in train_sets.items():
        ms, inf = [], []
        for s in range(4):
            seed = 700 + s
            if arm.startswith("A_"):
                secs, state = exp32_cache[("v33_guard_train", seed)]
            else:
                key = (arm, seed)
                if key not in cache:
                    print("training", arm, seed, flush=True)
                    mp.build_features = guarded_build
                    try:
                        model, secs = mp.train_cfg(CFG, seed, x_tr, Y_tr)
                    finally:
                        mp.build_features = ORIG_BUILD
                    state = dict(W=model.W, b=model.b, fmu=model.fmu,
                                 fsd=model.fsd, ym=model.ym, ys=model.ys,
                                 ys_phys=model.ys_phys,
                                 n_iter=int(model.n_iter_))
                    cache[key] = (secs, state)
                    tmp = cache_path.with_suffix(".tmp")
                    pickle.dump(cache, open(tmp, "wb"))
                    tmp.replace(cache_path)
                    print("cached", arm, seed, round(secs, 1), "s n_iter",
                          state["n_iter"], flush=True)
                secs, state = cache[key]
            m = mp.PGML(CFG, seed)
            for k, v in state.items():
                setattr(m, k, v)
            ms.append(m)
            inf.append(dict(seed=seed, train_secs=secs,
                            n_iter=int(state["n_iter"])))
        members[arm], infos[arm] = ms, inf
    print("members ready", infos, flush=True)

    # ---- scenarios (physical in cal/test; old report-only on test) ----
    def build_scenarios(split_idx, suite_seed, proxy_seed, with_strong):
        suite = rb.edge_suite(x[split_idx], Y[split_idx],
                              par.iloc[split_idx],
                              np.random.default_rng(suite_seed))
        scen = {k: v for k, v in suite.items()
                if k not in SUBSET_SCEN and k != "saturated_wet_soil"}
        s = r32.recover_wet_strength(len(split_idx), suite_seed)
        rebuilt = r32.wet_soil_old(x[split_idx], s)
        assert np.abs(rebuilt
                      - suite["saturated_wet_soil"][0]).max() < 1e-12
        f_soil = par.iloc[split_idx]["f_soil"].to_numpy(float)
        scen["wet_soil_physical"] = (
            r32.wet_soil_physical(x[split_idx], s, f_soil), Y[split_idx])
        if with_strong:
            scen.update(r31.extra_spikes(x[split_idx], Y[split_idx],
                                         np.random.default_rng(SEED + 21)))
        # proxies: physical wet; flooded/senescence identical draws
        prng = np.random.default_rng(proxy_seed)
        scen["flooded_proxy"] = mc.flooded(x[split_idx].copy(),
                                           Y[split_idx].copy(), prng, "eval")
        scen["senescence_proxy"] = mc.senescence(
            x[split_idx].copy(), Y[split_idx].copy(), prng, "eval")
        scen["wet_soil_physical_proxy"] = wet_physical_proxy(
            x[split_idx].copy(), Y[split_idx].copy(), prng, "eval")
        # report-only nonphysical bounds (same draws, old transforms)
        prng2 = np.random.default_rng(proxy_seed)
        mc.flooded(x[split_idx].copy(), Y[split_idx].copy(), prng2, "eval")
        mc.senescence(x[split_idx].copy(), Y[split_idx].copy(), prng2, "eval")
        old = {"saturated_wet_soil_old_nonphysical":
               suite["saturated_wet_soil"],
               "wet_soil_proxy_old_nonphysical": mc.wet_soil(
                   x[split_idx].copy(), Y[split_idx].copy(), prng2, "eval")}
        return scen, old

    cal_scen, cal_old = build_scenarios(cal, SEED + 11, SEED + 41, False)
    test_scen, test_old = build_scenarios(te, SEED + 1, SEED + 11, True)
    print("cal scenarios", list(cal_scen), flush=True)
    print("test scenarios", list(test_scen), "+ report-only", list(test_old),
          flush=True)

    def make_lut_query(x_ref, Y_ref):
        y_ref = mc.y_ref(Y_ref)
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

    def scenario_arrays(ms, lut_query, xq, Yq):
        drop = r31.dropout_features(xq, guard)
        xg, diag = gd.guard_spectra(xq, guard, return_diag=True)
        mp.build_features = guarded_build
        try:
            P = np.stack([m.predict(xg) for m in ms])
        finally:
            mp.build_features = ORIG_BUILD
        lut_p, lut_sd, dist = lut_query(xg)
        return dict(Y=Yq, pred=P.mean(0), ens_sd=P.std(0),
                    lut_pred=lut_p, lut_sd=lut_sd, dist=dist,
                    guard_amount=diag["max_abs_change"],
                    n_repaired=diag["n_repaired"],
                    drop_max=drop["drop_max"], drop_b11=drop["drop_b11"])

    # real candidate spectra once (shared across arms)
    cmap = np.load(EXP28 / "outputs/cluster_map.npz")
    labels, farm = cmap["labels"], cmap["farm"]
    bh, bw = labels.shape
    ds = cg.scene_dirs()
    real_x, groups = {}, None
    for dstr in ["20200301", "20200405", "20200828", "20201017"]:
        xs, scl, _, _ = cg.read_scene(ds[dstr])
        xb = xs[:bh * 5, :bw * 5].reshape(bh, 5, bw, 5, 10)
        xbm = np.nan_to_num(np.nanmedian(xb, axis=(1, 3)).reshape(-1, 10),
                            nan=0.0)
        real_x[dstr] = xbm
    groups = [("sugarcane_farms_ref", farm.ravel())] + \
             [(f"cluster{k}_{mc.GROUP_NAMES[k]}", labels.ravel() == k)
              for k in range(7)]

    exp32_summary = json.load(open(EXP32 / "outputs/summary.json"))
    rows, cal_rows, real_rows, flag_rows = [], [], [], []
    arm_summary, unc_by_arm = {}, {}
    b_real_data, b_test_data = None, None
    for arm, (x_tr, Y_tr) in train_sets.items():
        lut_q = make_lut_query(x_tr, Y_tr)
        if arm.startswith("A_"):
            p1, s1, d1 = lut_q(x[te][:200])
            p2, s2, d2, _, _ = lut_predict(x_tr, mc.y_ref(Y_tr),
                                           x[te][:200], "shape")
            lut_equiv = float(max(np.abs(p1 - p2).max(),
                                  np.abs(s1 - s2).max(),
                                  np.abs(d1 - d2).max()))
            assert lut_equiv < 1e-9, lut_equiv
        cal_data = {k: scenario_arrays(members[arm], lut_q, v[0], v[1])
                    for k, v in cal_scen.items()}
        test_data = {k: scenario_arrays(members[arm], lut_q, v[0], v[1])
                     for k, v in test_scen.items()}
        old_data = {k: scenario_arrays(members[arm], lut_q, v[0], v[1])
                    for k, v in test_old.items()}
        unc = {}
        for lab, j in [("cwc", 0), ("ccc", 1)]:
            gg, dg, eg = GRIDS[lab]
            unc[lab] = fit_uncertainty_v(cal_data, j, 10.0, True, gg, dg, eg)
        unc_by_arm[arm] = unc
        print(arm, "unc cwc coef", np.round(unc["cwc"]["coef"], 5),
              "alpha/beta/gamma/delta/eps",
              [unc["cwc"][k] for k in ("alpha", "beta", "gamma", "delta",
                                       "eps_drop")], flush=True)

        if arm.startswith("A_"):
            # reproduction: old calibration (Exp32 protocol) refit
            old_cal = dict(cal_data)
            old_cal.pop("wet_soil_physical")
            old_cal.pop("wet_soil_physical_proxy")
            for k, v in cal_old.items():
                kk = ("saturated_wet_soil" if "saturated" in k
                      else "wet_soil_proxy")
                old_cal[kk] = scenario_arrays(members[arm], lut_q, v[0], v[1])
            gg, dg, eg = GRIDS["cwc"]
            unc_old = fit_uncertainty_v(old_cal, 0, 10.0, True, gg, dg, eg)
            coef_exp32 = exp32_summary["uncertainty_guard_train"]["cwc"]["coef"]
            repro = dict(
                clean_cwc=float(rmse_bias(test_data["clean"]["pred"][:, 0],
                                          Y[te][:, 0])[0]),
                clean_cwc_exp32=exp32_summary["clean"][
                    "v33guard_train_cwc"],
                old_cal_coef_max_abs_diff=float(np.abs(
                    np.array(unc_old["coef"]) - np.array(coef_exp32)).max()),
                old_cal_alpha_beta_gamma_delta_eps=[
                    unc_old[k] for k in ("alpha", "beta", "gamma", "delta",
                                         "eps_drop")],
                exp32_alpha_beta_gamma_delta_eps=[
                    exp32_summary["uncertainty_guard_train"]["cwc"][k]
                    for k in ("alpha", "beta", "gamma", "delta",
                              "eps_drop")])
            print("reproduction vs Exp32", repro, flush=True)
            arm_summary["reproduction_vs_exp32"] = repro

        def metrics_for(data, scen_name, in_pooled):
            d = data
            rhat, half = apply_unc_v(d, 0, unc["cwc"])
            rhat_c, half_c = apply_unc_v(d, 1, unc["ccc"])
            flag = r31.flag_from_rhat(rhat)
            r = dict(arm=arm, scenario=scen_name, n=len(d["Y"]),
                     in_pooled=in_pooled)
            for j, t in enumerate(["cwc", "ccc"]):
                r[f"{t}_rmse"], r[f"{t}_bias"] = rmse_bias(d["pred"][:, j],
                                                           d["Y"][:, j])
            r["cov90_cwc"] = float(np.mean(
                np.abs(d["pred"][:, 0] - d["Y"][:, 0]) <= half))
            r["cov90_ccc"] = float(np.mean(
                np.abs(d["pred"][:, 1] - d["Y"][:, 1]) <= half_c))
            r["width90_med"] = float(np.median(2 * half))
            r["rhat_med"] = float(np.median(rhat))
            r["flag_uncertain_share"] = float(np.mean(flag == 2))
            r["flag_good_share"] = float(np.mean(flag == 0))
            r["drop_max_med"] = float(np.median(d["drop_max"]))
            r["drop_b11_med"] = float(np.median(d["drop_b11"]))
            r["dist_med"] = float(np.median(d["dist"]))
            return r

        for k, d in test_data.items():
            rows.append(metrics_for(d, k, k not in STRONG))
        for k, d in old_data.items():
            rows.append(metrics_for(d, k, False))
        for k, d in cal_data.items():
            r = metrics_for(d, k, True)
            cal_rows.append(r)
        df_arm = pd.DataFrame([r for r in rows if r["arm"] == arm])
        pooled = df_arm[df_arm.in_pooled]
        by = df_arm.set_index("scenario")
        acc = dict(
            clean_le_0p1284=bool(by.loc["clean", "cwc_rmse"] <= 0.1284),
            noise_spikes_lt_0p25=bool(
                by.loc["noise_spikes", "cwc_rmse"] < 0.25),
            strong_spikes_all_lt_0p35=bool(
                df_arm[df_arm.scenario.isin(STRONG)].cwc_rmse.max() < 0.35),
            flooded_le_1p05x0p1264=bool(
                by.loc["flooded_proxy", "cwc_rmse"] <= 1.05 * 0.1264),
            pooled_coverage_0p88_0p92=bool(
                0.88 <= pooled.cov90_cwc.mean() <= 0.92),
            physical_wet_coverage_target_ge_0p80=bool(
                by.loc["wet_soil_physical", "cov90_cwc"] >= 0.80),
            b11_coverage_target_ge_0p80=bool(
                by.loc["band_dropout_b11", "cov90_cwc"] >= 0.80))
        arm_summary[arm] = dict(
            n_train=int(len(x_tr)), members=infos[arm],
            clean_cwc=float(by.loc["clean", "cwc_rmse"]),
            clean_ccc=float(by.loc["clean", "ccc_rmse"]),
            pooled_cov90=float(pooled.cov90_cwc.mean()),
            pooled_cov90_ccc=float(pooled.cov90_ccc.mean()),
            pooled_width90_med=float(pooled.width90_med.mean()),
            pooled_flag_uncertain=float(pooled.flag_uncertain_share.mean()),
            edge_mean_cwc=float(pooled[pooled.scenario != "clean"]
                                .cwc_rmse.mean()),
            key={k: dict(cwc_rmse=float(by.loc[k, "cwc_rmse"]),
                         cov90=float(by.loc[k, "cov90_cwc"]),
                         width90_med=float(by.loc[k, "width90_med"]))
                 for k in ["clean", "noise_spikes", "wet_soil_physical",
                           "wet_soil_physical_proxy",
                           "saturated_wet_soil_old_nonphysical",
                           "wet_soil_proxy_old_nonphysical",
                           "band_dropout_b11", "band_dropout_b5",
                           "extreme_dust", "flooded_proxy",
                           "senescence_proxy"] + STRONG},
            uncertainty=unc, acceptance=acc)
        print(arm, "clean", round(arm_summary[arm]["clean_cwc"], 4),
              "pooled_cov", round(arm_summary[arm]["pooled_cov90"], 3),
              "phys_wet", arm_summary[arm]["key"]["wet_soil_physical"],
              "b11", arm_summary[arm]["key"]["band_dropout_b11"],
              "acc", acc, flush=True)

        # real candidates, base calibration
        real_data = {}
        for dstr, xbm in real_x.items():
            d = scenario_arrays(members[arm], lut_q, xbm,
                                np.zeros((len(xbm), 6)))
            real_data[dstr] = d
            rhat, half = apply_unc_v(d, 0, unc["cwc"])
            flag = r31.flag_from_rhat(rhat)
            for gname, sel in groups:
                if sel.sum() < 20:
                    continue
                real_rows.append(dict(
                    arm=arm, date=dstr, group=gname, n=int(sel.sum()),
                    cwc_med=float(np.median(d["pred"][sel, 0])),
                    ccc_med=float(np.median(d["pred"][sel, 1])),
                    dist_med=float(np.median(d["dist"][sel])),
                    rmse_hat_med=float(np.median(rhat[sel])),
                    width90_med=float(np.median(2 * half[sel])),
                    drop_max_med=float(np.median(d["drop_max"][sel])),
                    drop_b11_med=float(np.median(d["drop_b11"][sel])),
                    flag_good=float((flag[sel] == 0).mean()),
                    flag_caution=float((flag[sel] == 1).mean()),
                    flag_uncertain=float((flag[sel] == 2).mean())))
        if arm.startswith("B_"):
            b_real_data, b_test_data, b_cal_data = real_data, test_data, cal_data
        print(arm, "real done", flush=True)

    # ---- flag A/B variants on arm B ----
    gg, dg, eg = GRIDS["cwc"]
    variants = {"base_cap10_b11": (10.0, True), "cap3": (3.0, True),
                "nob11_rhat": (10.0, False), "cap3_nob11": (3.0, False)}
    df = pd.DataFrame(rows)
    base_b11_cov = float(df[(df.arm == "B_physwet_train")
                            & (df.scenario == "band_dropout_b11")]
                         .cov90_cwc.iloc[0])
    for vname, (cap, use_b11) in variants.items():
        u = fit_uncertainty_v(b_cal_data, 0, cap, use_b11, gg, dg, eg)
        covs, widths = {}, {}
        for k, d in b_test_data.items():
            if k in STRONG:
                continue
            _, half = apply_unc_v(d, 0, u)
            covs[k] = float(np.mean(np.abs(d["pred"][:, 0] - d["Y"][:, 0])
                                    <= half))
            widths[k] = float(np.median(2 * half))
        pooled_cov = float(np.mean(list(covs.values())))
        r = dict(variant=vname, cap=cap, use_b11=use_b11,
                 coef=json.dumps([round(c, 6) for c in u["coef"]]),
                 alpha=u["alpha"], beta=u["beta"], gamma=u["gamma"],
                 delta=u["delta"], eps_drop=u["eps_drop"],
                 pooled_cov90=pooled_cov,
                 pooled_width90_med=float(np.mean(list(widths.values()))),
                 b11_cov90=covs["band_dropout_b11"],
                 b11_cov_loss_vs_base=base_b11_cov - covs["band_dropout_b11"],
                 physical_wet_cov90=covs["wet_soil_physical"],
                 clean_cov90=covs["clean"],
                 acceptable=bool(base_b11_cov - covs["band_dropout_b11"]
                                 <= 0.01 and 0.88 <= pooled_cov <= 0.92))
        for dstr in ["20200301", "20200405", "20200828", "20201017"]:
            d = b_real_data[dstr]
            rhat, _ = apply_unc_v(d, 0, u)
            flag = r31.flag_from_rhat(rhat)
            for gname, sel in groups:
                if sel.sum() < 20:
                    continue
                short = {"sugarcane_farms_ref": "farms",
                         "cluster0_bare_bright_candidate": "bare",
                         "cluster5_winter_cereal_like_candidate":
                         "winter_cereal",
                         "cluster4_rice_like_flooded_candidate":
                         "rice_like"}.get(gname)
                if short:
                    r[f"{short}_{dstr}_uncertain"] = float(
                        (flag[sel] == 2).mean())
                    r[f"{short}_{dstr}_rhat_med"] = float(
                        np.median(rhat[sel]))
        flag_rows.append(r)
        print("flag variant", vname, {k: r[k] for k in
              ("pooled_cov90", "b11_cov90", "b11_cov_loss_vs_base",
               "acceptable", "winter_cereal_20200828_uncertain",
               "farms_20200828_uncertain", "rice_like_20200828_uncertain")},
              flush=True)
    flag_df = pd.DataFrame(flag_rows)
    ok = flag_df[flag_df.acceptable]
    chosen = (str(ok.loc[ok.winter_cereal_20200828_uncertain.idxmin(),
                         "variant"]) if len(ok) else None)

    df.to_csv(EXP / "outputs/metrics.csv", index=False)
    pd.DataFrame(cal_rows).to_csv(EXP / "outputs/calibration_metrics.csv",
                                  index=False)
    real_df = pd.DataFrame(real_rows)
    real_df.to_csv(EXP / "outputs/real_candidate_metrics.csv", index=False)
    flag_df.to_csv(EXP / "outputs/flag_ab.csv", index=False)

    def real_row(arm, date, group):
        r = real_df[(real_df.arm == arm) & (real_df.date == date)
                    & (real_df.group == group)]
        return r.iloc[0].to_dict() if len(r) else {}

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
        train_manifest=dict(multicrop_old=manifest_old,
                            multicrop_physwet=manifest_phys,
                            band_dropout=drop_manifest),
        arms=arm_summary,
        flag_ab=dict(variants=flag_rows, chosen_by_predeclared_rule=chosen,
                     base_b11_cov90=base_b11_cov),
        real_aug={arm: {g: real_row(arm, "20200828", g) for g in [
            "sugarcane_farms_ref", "cluster0_bare_bright_candidate",
            "cluster5_winter_cereal_like_candidate",
            "cluster4_rice_like_flooded_candidate"]}
            for arm in train_sets},
        real_winter_cereal_seasonality={
            arm: {d: real_row(arm, d,
                              "cluster5_winter_cereal_like_candidate")
                  for d in ["20200301", "20200405", "20200828", "20201017"]}
            for arm in train_sets},
        note="physical wet soil replaces old scenario in calibration+"
             "acceptance; old kept report-only nonphysical bound; "
             "synthetic + candidate spectra only; no field/crop accuracy "
             "claim; candidate classes are phenology candidates without "
             "labels, values not quotable as rice/wheat CWC; no masking; "
             "flag thresholds 0.12/0.18 unchanged; no tuning on test; "
             "edge-augment whole-spectrum wet copies retained in all arms "
             "for isolation (disclosed)")
    json.dump(summary, open(EXP / "outputs/summary.json", "w"), indent=1,
              default=float)
    print(json.dumps({a: {k: arm_summary[a][k] for k in
                          ("clean_cwc", "pooled_cov90", "acceptance")}
                      for a in train_sets}, indent=1))
    print("flag chosen", chosen)
    make_figure(df, flag_df)


def make_figure(df, flag_df):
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
    # matplotlib shapes RTL natively; do NOT use arabic_reshaper/bidi
    fa = lambda v, d=3: f"{v:.{d}f}".translate(
        str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫"))
    scen = [("clean", "پاک"), ("flooded_proxy", "غرقابی (پروکسی)"),
            ("wet_soil_physical", "خاک خیس فیزیکی"),
            ("wet_soil_physical_proxy", "خاک خیس فیزیکی (پروکسی)"),
            ("saturated_wet_soil_old_nonphysical",
             "خاک اشباع قدیمی (غیرفیزیکی، فقط گزارش)"),
            ("band_dropout_b11", "حذف باند B11"),
            ("extreme_dust", "غبار شدید"), ("noise_spikes", "جهش نویز")]
    arms = [("A_exp32_physcal", "#8a8d93", "الف: مدل آزمایش ۳۲ + کالیبراسیون فیزیکی"),
            ("B_physwet_train", "#1b7a4d", "ب: آموزش خاک‌خیس فیزیکی"),
            ("C_physwet_dropout_aug", "#2456a6", "ج: ب + تقویت حذف باند")]
    fig, axes = plt.subplots(1, 2, figsize=(15, 7))
    ax = axes[1]
    yy = np.arange(len(scen)); h = 0.26
    for i, (arm, c, lab) in enumerate(arms):
        sub = df[df.arm == arm].set_index("scenario")
        vals = np.array([sub.loc[s, "cwc_rmse"] for s, _ in scen])
        ax.barh(yy + (i - 1) * h, vals, h, color=c, label=lab)
        for yv, v in zip(yy + (i - 1) * h, vals):
            ax.text(v + 0.006, yv, fa(v), va="center", fontsize=8)
    ax.set_xlim(0, 0.46)
    ax.set_yticks(yy)
    ax.set_yticklabels([lab for _, lab in scen], fontsize=9)
    ax.set_xlabel("خطای آب کانوپی CWC ‏(kg/m²)؛ کمتر = بهتر")
    ax.set_title("الف) خطای سنتتیک سه بازو", loc="right", fontsize=13,
                 fontweight="bold")
    ax.legend(loc="lower right", fontsize=8.5); ax.grid(axis="x", alpha=.3)

    ax = axes[0]
    vlab = {"base_cap10_b11": "پایه (سقف ۱۰)",
            "cap3": "سقف z=۳", "nob11_rhat": "بدون drop_b11 در rhat",
            "cap3_nob11": "سقف ۳ + بدون drop_b11"}
    yy2 = np.arange(len(flag_df))
    winter = flag_df.winter_cereal_20200828_uncertain.to_numpy() * 100
    b11cov = flag_df.b11_cov90.to_numpy() * 100
    ax.barh(yy2 - 0.19, winter, 0.36, color="#c65d21",
            label="سهم نامطمئن غلات زمستانه نامزد (اوت، واقعی؛ کمتر = کم‌محافظه‌کارتر)")
    ax.barh(yy2 + 0.19, b11cov, 0.36, color="#1b7a4d",
            label="پوشش سنتتیک حذف B11 ‏(٪؛ بیشتر = بهتر)")
    for yv, v in zip(yy2 - 0.19, winter):
        ax.text(v + 1, yv, fa(v, 1) + "٪", va="center", fontsize=9)
    for yv, v in zip(yy2 + 0.19, b11cov):
        ax.text(v + 1, yv, fa(v, 1) + "٪", va="center", fontsize=9)
    ax.axvline(80, color="black", ls="--", lw=1.1)
    ax.text(81.5, 3.42, "هدف پوشش ۸۰٪", fontsize=9)
    ax.set_xlim(0, 108)
    ax.set_yticks(yy2)
    ax.set_yticklabels([vlab.get(v, v) for v in flag_df.variant], fontsize=9.5)
    ax.set_xlabel("درصد")
    ax.set_title("ب) A/B ویژگی حذف باند (بازوی ب)", loc="right", fontsize=13,
                 fontweight="bold")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), fontsize=8.5)
    ax.grid(axis="x", alpha=.3)
    fig.suptitle("آزمایش ۳۳: خاک خیس فیزیکی، A/B فلگ حذف باند و تقویت "
                 "حذف باند (سنتتیک + نامزد واقعی؛ بدون ادعای دقت زمینی)",
                 x=0.98, ha="right", fontsize=14.5, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(EXP / "figures/fig1-fa-physical-wetsoil-flag-ab.png", dpi=160)
    plt.close(fig)
    print("figure saved")


if __name__ == "__main__":
    main()
