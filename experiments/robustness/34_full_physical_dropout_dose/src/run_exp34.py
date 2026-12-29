#!/usr/bin/env python3
"""Exp34 wave6: full physical consistency (edge-augment wet rows made
physical), dropout-augmentation half dose, flag A/B refit on Exp33 arm C,
member/seed variance of contrasts. Arms (same 51k/5k/4k split, 700-703):
  B physwet_train             Exp33 cache (no retraining), reported.
  C physwet_dropout_aug       Exp33 cache; clean must reproduce Exp33
                              summary 0.12813983385544025 exactly.
  D full_physical_dropout_aug C recipe; whole-spectrum saturated_wet_soil
                              rows inside edge-augment copies replaced by
                              physical soil-share copies (same rows, same
                              rng draws/choices/strengths). Retrained.
  E full_physical_half_dose   D with 1,488 dropout copies (exact subset:
                              first 992 B11 + first 496 B5 of the 2,975).
                              Retrained. Base=D predeclared in FINDING.md.
Acceptance + lock rule + flag A/B rule predeclared in FINDING.md (same 7
criteria and same flag rule as Exp33). No field claim; SL2P not used; no
masking; Hajeb/Landsat untouched; phenology candidates, no crop labels;
no push. Sequential CPU, BLAS=2, per-member cache.
"""
import importlib.util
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
from scipy.spatial import cKDTree

HOME = Path.home()
REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/robustness/34_full_physical_dropout_dose"
EXP25 = REPO / "experiments/25_pgml"
EXP28 = REPO / "experiments/robustness/28_crop_generalization"
EXP33 = REPO / "experiments/robustness/33_physical_wetsoil_flag_ab"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


r33 = load("run_exp33", EXP33 / "src/run_exp33.py")
r32, r31, rb, mp, gd, mc, cg = (r33.r32, r33.r31, r33.rb, r33.mp,
                                r33.gd, r33.mc, r33.cg)
from common20 import transform as lut_transform  # noqa: E402

SEED, SUBSET_SCEN, CFG, ORIG_BUILD = (r33.SEED, r33.SUBSET_SCEN,
                                      r33.CFG, r33.ORIG_BUILD)
STRONG, GRIDS = r33.STRONG, r33.GRIDS
WET_VEC = np.array([.97, .97, .97, .98, .98, .98, .96, .96, .55, .45])
KEY_SCEN = ["clean", "noise_spikes", "wet_soil_physical",
            "wet_soil_physical_proxy",
            "saturated_wet_soil_old_nonphysical",
            "wet_soil_proxy_old_nonphysical",
            "band_dropout_b11", "band_dropout_b5",
            "extreme_dust", "flooded_proxy", "senescence_proxy"] + STRONG
MEMBER_SCEN = ["clean", "wet_soil_physical", "band_dropout_b11",
               "flooded_proxy"]


def edge_augment_copies_physwet(x, Y, par, rng, frac=0.175):
    """rb.edge_augment_copies with identical rng discipline, except rows
    whose chosen transform is whole-spectrum saturated_wet_soil are
    replaced by physical soil-share copies x*(1-s*f_soil*(1-wet)) using
    the same per-row strength s (recovered by rng-state replay) and
    f_soil from the parameter table. Returns (xo, Yo, info)."""
    idx = rng.choice(len(x), int(frac * len(x)), replace=False)
    xs, Ys, ps = x[idx].copy(), Y[idx].copy(), par.iloc[idx]
    state = rng.bit_generator.state
    suite = rb.edge_suite(xs, Ys, ps, rng)
    keys = [k for k in suite if k != "clean" and len(suite[k][0]) == len(xs)]
    choice = rng.choice(len(keys), len(xs))
    # replay suite draws to recover wet strength s (draw order in
    # rb.edge_suite: dust, thin_cloud, cloud_shadow x2, then s)
    rng2 = np.random.default_rng()
    rng2.bit_generator.state = state
    n = len(xs)
    rng2.uniform(.10, .20, n); rng2.uniform(.10, .35, n)
    rng2.uniform(.55, .80, n); rng2.uniform(0, .015, n)
    s = rng2.uniform(.5, 1.0, n)
    rebuilt = xs * (1 - s[:, None] * (1 - WET_VEC))
    assert np.abs(rebuilt - suite["saturated_wet_soil"][0]).max() < 1e-12
    f_soil = ps["f_soil"].to_numpy(float)
    xo, Yo = xs.copy(), Ys.copy()
    wet_j = keys.index("saturated_wet_soil")
    for j, k in enumerate(keys):
        m = choice == j
        if not m.any():
            continue
        if j == wet_j:
            xo[m] = xs[m] * (1 - (s[m] * f_soil[m])[:, None] * (1 - WET_VEC))
            Yo[m] = Ys[m]
        else:
            xo[m], Yo[m] = suite[k][0][m], suite[k][1][m]
    info = dict(n_edge=int(len(xs)), n_wet_rows=int((choice == wet_j).sum()),
                n_keys=len(keys),
                f_soil_vs_Y5_max_abs_diff=float(
                    np.abs(f_soil - Ys[:, 5]).max()))
    return xo, Yo, info


def half_dose_copies(x_drop, Y_drop):
    """Exact subset of the 2,975 full-dose copies: first 992 B11 rows
    (of 1,983) + first 496 B5 rows (of 992) = 1,488, same 2/3-1/3 mix."""
    n_b11_full = int(round(2 * len(x_drop) / 3))
    sel = np.concatenate([np.arange(992),
                          n_b11_full + np.arange(496)])
    return x_drop[sel], Y_drop[sel], dict(n=int(len(sel)), n_b11=992,
                                          n_b5=496, subset_of_full=True)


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
    xa_phys, Ya_phys, edge_info = edge_augment_copies_physwet(
        x[fin], Y[fin], par.iloc[fin], np.random.default_rng(SEED),
        frac=.175)
    # isolation: identical Y, spectra differ only on wet-chosen rows
    assert np.array_equal(Ya_edge, Ya_phys)
    diff_rows = np.where(np.abs(xa_edge - xa_phys).max(1) > 0)[0]
    print("edge copies", edge_info, "rows changed", len(diff_rows),
          flush=True)
    xm_phys, Ym_phys, manifest_phys = r33.multicrop_copies_physwet(
        x[fin], Y[fin], np.random.default_rng(SEED + 7),
        n_aug - len(xa_edge))
    x_drop, Y_drop, drop_manifest = r33.band_dropout_copies(
        x[fin], Y[fin], np.random.default_rng(SEED + 77))
    x_half, Y_half, half_manifest = half_dose_copies(x_drop, Y_drop)
    train_sets = {
        "B_physwet_train": (np.vstack([x[fin], xa_edge, xm_phys]),
                            np.vstack([Y[fin], Ya_edge, Ym_phys])),
        "C_physwet_dropout_aug": (
            np.vstack([x[fin], xa_edge, xm_phys, x_drop]),
            np.vstack([Y[fin], Ya_edge, Ym_phys, Y_drop])),
        "D_full_physical_dropout_aug": (
            np.vstack([x[fin], xa_phys, xm_phys, x_drop]),
            np.vstack([Y[fin], Ya_phys, Ym_phys, Y_drop])),
        "E_full_physical_half_dose": (
            np.vstack([x[fin], xa_phys, xm_phys, x_half]),
            np.vstack([Y[fin], Ya_phys, Ym_phys, Y_half]))}
    print({k: v[0].shape for k, v in train_sets.items()},
          manifest_phys, drop_manifest, half_manifest, flush=True)

    # ---- members: B/C from Exp33 cache, D/E retrained with own cache ----
    cache_path = EXP / "outputs/cache/member_cache.pkl"
    cache = pickle.load(open(cache_path, "rb")) if cache_path.exists() else {}
    exp33_cache = pickle.load(
        open(EXP33 / "outputs/cache/member_cache.pkl", "rb"))
    members, infos = {}, {}
    for arm, (x_tr, Y_tr) in train_sets.items():
        ms, inf = [], []
        for s in range(4):
            seed = 700 + s
            if arm[0] in "BC":
                secs, state = exp33_cache[(arm, seed)]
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

    # ---- scenarios: identical construction to Exp33 ----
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
        prng = np.random.default_rng(proxy_seed)
        scen["flooded_proxy"] = mc.flooded(x[split_idx].copy(),
                                           Y[split_idx].copy(), prng, "eval")
        scen["senescence_proxy"] = mc.senescence(
            x[split_idx].copy(), Y[split_idx].copy(), prng, "eval")
        scen["wet_soil_physical_proxy"] = r33.wet_physical_proxy(
            x[split_idx].copy(), Y[split_idx].copy(), prng, "eval")
        prng2 = np.random.default_rng(proxy_seed)
        mc.flooded(x[split_idx].copy(), Y[split_idx].copy(), prng2, "eval")
        mc.senescence(x[split_idx].copy(), Y[split_idx].copy(), prng2, "eval")
        old = {"saturated_wet_soil_old_nonphysical":
               suite["saturated_wet_soil"],
               "wet_soil_proxy_old_nonphysical": mc.wet_soil(
                   x[split_idx].copy(), Y[split_idx].copy(), prng2, "eval")}
        return scen, old

    cal_scen, _ = build_scenarios(cal, SEED + 11, SEED + 41, False)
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

    def scenario_arrays(ms, lut_query, xq, Yq, member_rmse=False):
        drop = r31.dropout_features(xq, guard)
        xg, diag = gd.guard_spectra(xq, guard, return_diag=True)
        mp.build_features = guarded_build
        try:
            P = np.stack([m.predict(xg) for m in ms])
        finally:
            mp.build_features = ORIG_BUILD
        lut_p, lut_sd, dist = lut_query(xg)
        d = dict(Y=Yq, pred=P.mean(0), ens_sd=P.std(0),
                 lut_pred=lut_p, lut_sd=lut_sd, dist=dist,
                 guard_amount=diag["max_abs_change"],
                 n_repaired=diag["n_repaired"],
                 drop_max=drop["drop_max"], drop_b11=drop["drop_b11"])
        if member_rmse:
            d["member_cwc_rmse"] = [
                float(np.sqrt(np.mean((P[i, :, 0] - Yq[:, 0]) ** 2)))
                for i in range(len(ms))]
        return d

    # real candidate spectra once (shared across arms)
    cmap = np.load(EXP28 / "outputs/cluster_map.npz")
    labels, farm = cmap["labels"], cmap["farm"]
    bh, bw = labels.shape
    ds = cg.scene_dirs()
    real_x = {}
    for dstr in ["20200301", "20200405", "20200828", "20201017"]:
        xs, scl, _, _ = cg.read_scene(ds[dstr])
        xb = xs[:bh * 5, :bw * 5].reshape(bh, 5, bw, 5, 10)
        real_x[dstr] = np.nan_to_num(
            np.nanmedian(xb, axis=(1, 3)).reshape(-1, 10), nan=0.0)
    groups = [("sugarcane_farms_ref", farm.ravel())] + \
             [(f"cluster{k}_{mc.GROUP_NAMES[k]}", labels.ravel() == k)
              for k in range(7)]
    short = {"sugarcane_farms_ref": "farms",
             "cluster0_bare_bright_candidate": "bare",
             "cluster5_winter_cereal_like_candidate": "winter_cereal",
             "cluster4_rice_like_flooded_candidate": "rice_like"}

    exp33_summary = json.load(open(EXP33 / "outputs/summary.json"))
    rows, cal_rows, real_rows, flag_rows, member_rows = [], [], [], [], []
    arm_summary = {}
    for arm, (x_tr, Y_tr) in train_sets.items():
        lut_q = make_lut_query(x_tr, Y_tr)
        cal_data = {k: scenario_arrays(members[arm], lut_q, v[0], v[1])
                    for k, v in cal_scen.items()}
        test_data = {k: scenario_arrays(members[arm], lut_q, v[0], v[1],
                                        member_rmse=k in MEMBER_SCEN)
                     for k, v in test_scen.items()}
        old_data = {k: scenario_arrays(members[arm], lut_q, v[0], v[1])
                    for k, v in test_old.items()}
        for k in MEMBER_SCEN:
            for i, v in enumerate(test_data[k]["member_cwc_rmse"]):
                member_rows.append(dict(arm=arm, scenario=k,
                                        seed=700 + i, member_cwc_rmse=v))
        unc = {}
        for lab, j in [("cwc", 0), ("ccc", 1)]:
            gg, dg, eg = GRIDS[lab]
            unc[lab] = r33.fit_uncertainty_v(cal_data, j, 10.0, True,
                                             gg, dg, eg)
        print(arm, "unc cwc coef", np.round(unc["cwc"]["coef"], 5),
              flush=True)

        def metrics_for(d, scen_name, in_pooled):
            rhat, half = r33.apply_unc_v(d, 0, unc["cwc"])
            _, half_c = r33.apply_unc_v(d, 1, unc["ccc"])
            flag = r31.flag_from_rhat(rhat)
            r = dict(arm=arm, scenario=scen_name, n=len(d["Y"]),
                     in_pooled=in_pooled)
            for j, t in enumerate(["cwc", "ccc"]):
                r[f"{t}_rmse"], r[f"{t}_bias"] = r31.rmse_bias(
                    d["pred"][:, j], d["Y"][:, j])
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
            cal_rows.append(metrics_for(d, k, True))
        df_arm = pd.DataFrame([r for r in rows if r["arm"] == arm])
        pooled = df_arm[df_arm.in_pooled]
        by = df_arm.set_index("scenario")
        acc = dict(
            clean_le_0p1284=bool(by.loc["clean", "cwc_rmse"] <= 0.1284),
            noise_spikes_lt_0p25=bool(
                by.loc["noise_spikes", "cwc_rmse"] < 0.25),
            strong_spikes_all_lt_0p35=bool(
                df_arm[df_arm.scenario.isin(STRONG)].cwc_rmse.max() < 0.35),
            flooded_le_0p1327=bool(
                by.loc["flooded_proxy", "cwc_rmse"] <= 0.1327),
            pooled_coverage_0p88_0p92=bool(
                0.88 <= pooled.cov90_cwc.mean() <= 0.92),
            physical_wet_coverage_ge_0p80=bool(
                by.loc["wet_soil_physical", "cov90_cwc"] >= 0.80),
            b11_coverage_ge_0p80=bool(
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
            strong_spikes_max=float(
                df_arm[df_arm.scenario.isin(STRONG)].cwc_rmse.max()),
            key={k: dict(cwc_rmse=float(by.loc[k, "cwc_rmse"]),
                         cov90=float(by.loc[k, "cov90_cwc"]),
                         width90_med=float(by.loc[k, "width90_med"]))
                 for k in KEY_SCEN},
            uncertainty=unc, acceptance=acc,
            acceptance_pass=int(sum(acc.values())))
        if arm[0] in "BC":
            ref = exp33_summary["arms"][arm]["clean_cwc"]
            arm_summary[arm]["reproduction_vs_exp33"] = dict(
                clean_cwc=arm_summary[arm]["clean_cwc"],
                clean_cwc_exp33=ref,
                abs_diff=abs(arm_summary[arm]["clean_cwc"] - ref))
            assert abs(arm_summary[arm]["clean_cwc"] - ref) < 1e-9, arm
            print(arm, "reproduces Exp33 clean exactly", ref, flush=True)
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
            rhat, half = r33.apply_unc_v(d, 0, unc["cwc"])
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
        print(arm, "real done", flush=True)

        # flag A/B on C (primary), D, E (secondary, for lock flag choice)
        if arm[0] in "CDE":
            gg, dg, eg = GRIDS["cwc"]
            variants = {"base_cap10_b11": (10.0, True),
                        "cap3": (3.0, True),
                        "nob11_rhat": (10.0, False),
                        "cap3_nob11": (3.0, False)}
            base_b11_cov = float(by.loc["band_dropout_b11", "cov90_cwc"])
            for vname, (cap, use_b11) in variants.items():
                u = r33.fit_uncertainty_v(cal_data, 0, cap, use_b11,
                                          gg, dg, eg)
                covs, widths = {}, {}
                for k, d in test_data.items():
                    if k in STRONG:
                        continue
                    _, half = r33.apply_unc_v(d, 0, u)
                    covs[k] = float(np.mean(
                        np.abs(d["pred"][:, 0] - d["Y"][:, 0]) <= half))
                    widths[k] = float(np.median(2 * half))
                pooled_cov = float(np.mean(list(covs.values())))
                r = dict(arm=arm, variant=vname, cap=cap, use_b11=use_b11,
                         coef=json.dumps([round(c, 6) for c in u["coef"]]),
                         alpha=u["alpha"], beta=u["beta"],
                         gamma=u["gamma"], delta=u["delta"],
                         eps_drop=u["eps_drop"],
                         pooled_cov90=pooled_cov,
                         pooled_width90_med=float(
                             np.mean(list(widths.values()))),
                         b11_cov90=covs["band_dropout_b11"],
                         b11_cov_loss_vs_base=base_b11_cov
                         - covs["band_dropout_b11"],
                         physical_wet_cov90=covs["wet_soil_physical"],
                         clean_cov90=covs["clean"],
                         acceptable=bool(
                             base_b11_cov - covs["band_dropout_b11"] <= 0.01
                             and 0.88 <= pooled_cov <= 0.92))
                for dstr in ["20200301", "20200405", "20200828", "20201017"]:
                    d = real_data[dstr]
                    rhat, _ = r33.apply_unc_v(d, 0, u)
                    flag = r31.flag_from_rhat(rhat)
                    for gname, sel in groups:
                        if sel.sum() < 20 or gname not in short:
                            continue
                        r[f"{short[gname]}_{dstr}_uncertain"] = float(
                            (flag[sel] == 2).mean())
                        r[f"{short[gname]}_{dstr}_rhat_med"] = float(
                            np.median(rhat[sel]))
                flag_rows.append(r)
                print("flag", arm, vname,
                      {k: r[k] for k in ("pooled_cov90", "b11_cov90",
                                         "b11_cov_loss_vs_base",
                                         "acceptable",
                                         "winter_cereal_20200828_uncertain",
                                         "farms_20200828_uncertain",
                                         "rice_like_20200828_uncertain")},
                      flush=True)
        del cal_data, test_data, old_data, real_data

    # ---- member/seed variance of contrasts (paired by seed) ----
    mem = pd.DataFrame(member_rows)
    contrasts = {}
    for name, a, b in [("C_minus_B", "C_physwet_dropout_aug",
                        "B_physwet_train"),
                       ("D_minus_C", "D_full_physical_dropout_aug",
                        "C_physwet_dropout_aug"),
                       ("E_minus_D", "E_full_physical_half_dose",
                        "D_full_physical_dropout_aug")]:
        contrasts[name] = {}
        for scen in MEMBER_SCEN:
            va = mem[(mem.arm == a) & (mem.scenario == scen)] \
                .sort_values("seed").member_cwc_rmse.to_numpy()
            vb = mem[(mem.arm == b) & (mem.scenario == scen)] \
                .sort_values("seed").member_cwc_rmse.to_numpy()
            d = va - vb
            contrasts[name][scen] = dict(
                per_seed_diff=[float(v) for v in d],
                mean_diff=float(d.mean()), sd_diff=float(d.std(ddof=1)),
                n_same_sign=int(max((d > 0).sum(), (d < 0).sum())),
                member_rmse_a=[float(v) for v in va],
                member_rmse_b=[float(v) for v in vb],
                ensemble_rmse_a=arm_summary[a]["key"][scen]["cwc_rmse"],
                ensemble_rmse_b=arm_summary[b]["key"][scen]["cwc_rmse"])
    print("contrasts", json.dumps(
        {k: {s: (round(v["mean_diff"], 4), round(v["sd_diff"], 4),
                 v["n_same_sign"]) for s, v in c.items()}
         for k, c in contrasts.items()}), flush=True)

    # ---- lock candidate by predeclared rule ----
    C, D, E = (arm_summary[a] for a in
               ("C_physwet_dropout_aug", "D_full_physical_dropout_aug",
                "E_full_physical_half_dose"))
    if D["acceptance_pass"] == 7 or E["acceptance_pass"] == 7:
        if (E["acceptance_pass"] == 7
                and D["key"]["band_dropout_b11"]["cov90"]
                - E["key"]["band_dropout_b11"]["cov90"] <= 0.01
                and E["clean_cwc"] <= D["clean_cwc"]):
            lock = "E_full_physical_half_dose"
        elif D["acceptance_pass"] == 7:
            lock = "D_full_physical_dropout_aug"
        else:
            lock = "E_full_physical_half_dose"
    else:
        lock = "C_physwet_dropout_aug"
    flag_df = pd.DataFrame(flag_rows)
    chosen = {}
    for arm in flag_df.arm.unique():
        sub = flag_df[(flag_df.arm == arm) & flag_df.acceptable]
        chosen[arm] = (str(sub.loc[
            sub.winter_cereal_20200828_uncertain.idxmin(), "variant"])
            if len(sub) else None)
    print("lock candidate", lock, "flag chosen", chosen, flush=True)

    df = pd.DataFrame(rows)
    df.to_csv(EXP / "outputs/metrics.csv", index=False)
    pd.DataFrame(cal_rows).to_csv(EXP / "outputs/calibration_metrics.csv",
                                  index=False)
    real_df = pd.DataFrame(real_rows)
    real_df.to_csv(EXP / "outputs/real_candidate_metrics.csv", index=False)
    flag_df.to_csv(EXP / "outputs/flag_ab.csv", index=False)
    mem.to_csv(EXP / "outputs/member_metrics.csv", index=False)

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
        edge_copies=dict(**edge_info,
                         rows_changed_vs_exp33_edge=int(len(diff_rows))),
        train_manifest=dict(multicrop_physwet=manifest_phys,
                            band_dropout_full=drop_manifest,
                            band_dropout_half=half_manifest),
        arms=arm_summary,
        flag_ab=dict(variants=flag_rows,
                     chosen_by_predeclared_rule=chosen),
        member_contrasts=contrasts,
        lock_candidate=dict(arm=lock, flag_variant=chosen.get(lock),
                            rule="predeclared in FINDING.md"),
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
        note="full physical consistency in D/E (edge-augment wet rows "
             "physical); half-dose E on D base (predeclared); synthetic + "
             "candidate spectra only; no field/crop accuracy claim; "
             "candidate classes are phenology candidates without labels, "
             "values not quotable as rice/wheat CWC; no masking; flag "
             "thresholds 0.12/0.18 unchanged; no tuning on test; member "
             "contrasts bound seed/init variance only (shared training "
             "data/split/scenarios)")
    json.dump(summary, open(EXP / "outputs/summary.json", "w"), indent=1,
              default=float)
    print(json.dumps({a: {k: arm_summary[a][k] for k in
                          ("clean_cwc", "pooled_cov90", "acceptance_pass")}
                      for a in train_sets}, indent=1))
    make_figure(df, flag_df, lock)


def make_figure(df, flag_df, lock):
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
            ("band_dropout_b11", "حذف باند B11"),
            ("extreme_dust", "غبار شدید"), ("noise_spikes", "جهش نویز")]
    arms = [("C_physwet_dropout_aug", "#8a8d93",
             "ج: نسخه آزمایش ۳۳ (کش)"),
            ("D_full_physical_dropout_aug", "#1b7a4d",
             "د: کاملاً فیزیکی، دوز کامل حذف باند"),
            ("E_full_physical_half_dose", "#2456a6",
             "هـ: کاملاً فیزیکی، نیم‌دوز حذف باند")]
    fig, axes = plt.subplots(1, 2, figsize=(15, 7))
    ax = axes[1]
    yy = np.arange(len(scen)); h = 0.26
    for i, (arm, c, lab) in enumerate(arms):
        sub = df[df.arm == arm].set_index("scenario")
        vals = np.array([sub.loc[s, "cwc_rmse"] for s, _ in scen])
        ax.barh(yy + (i - 1) * h, vals, h, color=c, label=lab)
        for yv, v in zip(yy + (i - 1) * h, vals):
            ax.text(v + 0.005, yv, fa(v), va="center", fontsize=8.5)
    ax.axvline(0.1284, color="black", ls="--", lw=1.0)
    ax.text(0.131, -0.62, "سقف پذیرش پاک ۰٫۱۲۸۴", fontsize=8.5)
    ax.set_xlim(0, 0.30)
    ax.set_yticks(yy)
    ax.set_yticklabels([lab for _, lab in scen], fontsize=9.5)
    ax.set_xlabel("خطای آب کانوپی CWC ‏(kg/m²)؛ کمتر = بهتر")
    ax.set_title("الف) خطای سنتتیک سه نسخه", loc="right", fontsize=13,
                 fontweight="bold")
    ax.legend(loc="lower right", fontsize=8.5); ax.grid(axis="x", alpha=.3)

    ax = axes[0]
    cov_scen = [("pooled", "پوشش ادغام‌شده (۱۸ سناریو)"),
                ("wet_soil_physical", "پوشش خاک خیس فیزیکی"),
                ("band_dropout_b11", "پوشش حذف باند B11")]
    yy2 = np.arange(len(cov_scen))
    for i, (arm, c, lab) in enumerate(arms):
        sub = df[df.arm == arm]
        pooled_cov = sub[sub.in_pooled].cov90_cwc.mean()
        vals = np.array([pooled_cov] + [
            sub[sub.scenario == s].cov90_cwc.iloc[0]
            for s, _ in cov_scen[1:]]) * 100
        ax.barh(yy2 + (i - 1) * h, vals, h, color=c, label=lab)
        for yv, v in zip(yy2 + (i - 1) * h, vals):
            ax.text(v + 0.7, yv, fa(v, 1) + "٪", va="center", fontsize=9)
    ax.axvline(80, color="black", ls="--", lw=1.1)
    ax.text(80.7, -0.45, "هدف ۸۰٪", fontsize=9)
    ax.axvspan(88, 92, color="#1b7a4d", alpha=0.10)
    ax.text(84.0, 1.62, "بازه ادغام‌شده ۸۸–۹۲٪", fontsize=8.5)
    ax.set_xlim(0, 108)
    ax.set_yticks(yy2)
    ax.set_yticklabels([lab for _, lab in cov_scen], fontsize=9.5)
    ax.set_xlabel("پوشش بازه ۹۰٪ (٪؛ بیشتر = بهتر تا سقف بازه)")
    ax.set_title("ب) پوشش عدم‌قطعیت سه نسخه", loc="right", fontsize=13,
                 fontweight="bold")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16),
              fontsize=8.5); ax.grid(axis="x", alpha=.3)
    fig.suptitle("آزمایش ۳۴: فیزیکی‌کردن کامل خاک خیس و نیم‌دوز تقویت "
                 "حذف باند (سنتتیک؛ بدون ادعای دقت زمینی)",
                 x=0.98, ha="right", fontsize=14.5, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(EXP / "figures/fig1-fa-full-physical-dose.png", dpi=160)
    plt.close(fig)
    print("figure saved, lock", lock)


if __name__ == "__main__":
    main()
