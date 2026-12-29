#!/usr/bin/env python3
"""Exp32 wave4: (1) retrain v3.3 multi-crop with the Exp29 guard at
TRAINING-feature level (arm B recipe: guarded build_features inside
PGML.fit, incl. augmented rows; guarded spectra + guarded features at
inference) and re-test the Exp31 predeclared acceptance; (2) audit the
physics of the saturated_wet_soil edge scenario; (3) quantify the
synthetic->real flag domain gap (no fix applied, no real coverage claim).

Arms (same 51k/5k/4k split, seeds 700-703, v3.3 training set rebuilt
deterministically exactly as Exp30/31):
  v33_raw              Exp30 cache members, raw (reproduction anchor).
  v33_guard_inference  same members + guard at inference only (Exp31 arm,
                       recomputed; its recalibration refit identically).
  v33_guard_train      NEW: retrained on v3.3 data with guarded
                       build_features in training + guard at inference.
                       Members cached one by one in outputs/cache/ so an
                       interrupted run resumes without retraining.
  v32_guardB           Exp29 cache reference.
Recalibration for v33_guard_train exactly as Exp31 (NNLS expected-RMSE
with band-dropout features + interval grid, 4k calibration split,
clean + core edges + 3 proxies, equal scenario weight). No tuning on test.

Wet-soil audit: Exp27 saturated_wet_soil multiplies the WHOLE spectrum
x*(1-s*(1-wet)), s~U(0.5,1), wet SWIR 0.55/0.45 -- including dense
canopy where no soil is visible. In synthetic v3.1 (observe31) only the
soil component (share f_soil) is darkened. Audit: (a) error/bias/coverage
of the current scenario by f_soil and LAI terciles; (b) a first-order
physically corrected scenario x' = x*(1 - s*f_soil*(1-wet)) with the SAME
per-row s (recovered by replaying the edge_suite rng draws and verified
against the generated scenario) and same wet vector; (c) explicit verdict
whether the ~0.70 coverage wall is a scenario artefact or a model weakness.
The corrected scenario is audit-only: not in acceptance, not trained on.

Real flag gap: drop_max / rhat distributions and uncertain-flag share for
Exp28/30 phenology-candidate groups (farms, bare, winter-cereal-like,
rice-like; 4 dates) under the new model+recalibration vs the synthetic
calibration distribution (pooled scenarios and clean only), plus a
median decomposition of rhat^2 into NNLS terms to locate the
over-conservatism. Candidate classes are phenology candidates, NO crop
labels; values not quotable as rice/wheat CWC; no real coverage claim.
No field-accuracy claim; SL2P not used; no pixel masking; Hajeb and
Landsat untouched; no commit/push by this script; sequential CPU, BLAS=2.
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
EXP = REPO / "experiments/robustness/32_guard_train_wetsoil_audit"
EXP25 = REPO / "experiments/25_pgml"
EXP28 = REPO / "experiments/robustness/28_crop_generalization"
EXP29 = REPO / "experiments/robustness/29_input_guard_uncertainty"
EXP30 = REPO / "experiments/robustness/30_multicrop_synthetic"
EXP31 = REPO / "experiments/robustness/31_combined_guard_multicrop"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


# Exp31 module carries the shared protocol helpers (guard, dropout
# features, NNLS recalibration, extra spikes) and loads Exp27/29/30.
r31 = load("run_exp31", EXP31 / "src/run_exp31.py")
rb, mp, gd, mc, cg = r31.rb, r31.mp, r31.gd, r31.mc, r31.cg
from common20 import lut_predict, transform as lut_transform  # noqa: E402

SEED = r31.SEED
SUBSET_SCEN = r31.SUBSET_SCEN
CFG = r31.CFG
ORIG_BUILD = r31.ORIG_BUILD
WET_VEC = np.array([.97, .97, .97, .98, .98, .98, .96, .96, .55, .45])
UNC_TERM_NAMES = ["lut_sd2", "dist_excess2", "ens_sd2", "disagree2",
                  "guard_amount2", "drop_max2", "drop_b11_2", "const"]


def wet_soil_old(x, s):
    """Exp27 saturated_wet_soil: whole-spectrum darkening."""
    return x * (1 - s[:, None] * (1 - WET_VEC))


def wet_soil_physical(x, s, f_soil):
    """First-order corrected scenario: only the soil share darkens,
    x' = x*(1 - s*f_soil*(1-wet)). f_soil=0 -> identity (dense canopy,
    no soil visible); f_soil=1, s=1 -> x*wet (bare saturated soil)."""
    f = np.clip(np.asarray(f_soil, float), 0, 1)
    return x * (1 - (s * f)[:, None] * (1 - WET_VEC))


def recover_wet_strength(n, rng_seed):
    """Replay edge_suite rng draws up to saturated_wet_soil to recover the
    per-row strength s used for a suite built with default_rng(rng_seed).
    Draw order in rb.edge_suite: extreme_dust u, thin_cloud u,
    cloud_shadow u, u, then s=u(0.5,1)."""
    rng = np.random.default_rng(rng_seed)
    rng.uniform(.10, .20, n)   # extreme_dust
    rng.uniform(.10, .35, n)   # thin_cloud
    rng.uniform(.55, .80, n)   # cloud_shadow scale
    rng.uniform(0, .015, n)    # cloud_shadow haze
    return rng.uniform(.5, 1.0, n)


def tercile_masks(v):
    q1, q2 = np.quantile(v, [1 / 3, 2 / 3])
    return [("low", v <= q1), ("mid", (v > q1) & (v <= q2)),
            ("high", v > q2)], (float(q1), float(q2))


def rmse_bias(pred, truth):
    return r31.rmse_bias(pred, truth)


def quantiles(v):
    v = np.asarray(v, float)
    return dict(p10=float(np.quantile(v, .10)),
                p50=float(np.quantile(v, .50)),
                p90=float(np.quantile(v, .90)),
                p99=float(np.quantile(v, .99)))


def rhat_term_shares(d, coef):
    """Median share of each NNLS term in rhat^2 (rows with rhat^2>0)."""
    X = r31.unc_features(d, 0, use_dropout=True)
    contrib = X * np.asarray(coef)[None, :]
    tot = contrib.sum(1)
    ok = tot > 0
    shares = contrib[ok] / tot[ok, None]
    return {name: float(np.median(shares[:, i]))
            for i, name in enumerate(UNC_TERM_NAMES)}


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
    assert not (set(fin) & set(te)) and not (set(fin) & set(cal)) \
        and not (set(te) & set(cal))

    guard = gd.fit_guard(x[fin])
    guarded_build = gd.guarded_build_features(guard)
    print("guard hi", np.round(guard.hi, 3), "thr",
          np.round(guard.thr, 3), flush=True)

    # ---- v3.3 training set, deterministic reconstruction as Exp30/31 ----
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
    print("v33 train", x_tr33.shape, manifest, flush=True)

    # ---- cached reference members (stop if missing, do not retrain) ----
    v33_members, v33_infos = r31.restore_members(
        EXP30 / "outputs/member_cache.pkl", "pgml_v33_multi")
    v32B_members, v32B_infos = r31.restore_members(
        EXP29 / "outputs/member_cache.pkl", "B")

    # ---- NEW arm: retrain v3.3 with guard at training-feature level ----
    cache_path = EXP / "outputs/cache/member_cache.pkl"
    cache = pickle.load(open(cache_path, "rb")) if cache_path.exists() else {}
    gt_members, gt_infos = [], []
    for s in range(4):
        seed = 700 + s
        key = ("v33_guard_train", seed)
        if key not in cache:
            print("training guard-train member", seed, flush=True)
            mp.build_features = guarded_build
            try:
                model, secs = mp.train_cfg(CFG, seed, x_tr33, Y_tr33)
            finally:
                mp.build_features = ORIG_BUILD
            state = dict(W=model.W, b=model.b, fmu=model.fmu, fsd=model.fsd,
                         ym=model.ym, ys=model.ys, ys_phys=model.ys_phys,
                         n_iter=int(model.n_iter_))
            cache[key] = (secs, state)
            tmp = cache_path.with_suffix(".tmp")
            pickle.dump(cache, open(tmp, "wb"))
            tmp.replace(cache_path)   # per-member cache, resumable
            print("cached member", seed, secs, "s n_iter",
                  state["n_iter"], flush=True)
        secs, state = cache[key]
        m = mp.PGML(CFG, seed)
        for k, v in state.items():
            setattr(m, k, v)
        gt_members.append(m)
        gt_infos.append(dict(seed=seed, train_secs=secs,
                             n_iter=int(state["n_iter"])))
    print("guard-train members ready", gt_infos, flush=True)

    # ---- LUT neighbour layers ----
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

    lut33 = make_lut_query(x_tr33, y_tr33)
    lutB = make_lut_query(x[fin], y[fin])
    p1, s1, d1 = lut33(x[te][:200])
    p2, s2, d2, _, _ = lut_predict(x_tr33, y_tr33, x[te][:200], "shape")
    lut_equiv = float(max(np.abs(p1 - p2).max(), np.abs(s1 - s2).max(),
                          np.abs(d1 - d2).max()))
    assert lut_equiv < 1e-9, lut_equiv

    def predict_guarded(members, xq):
        xg, diag = gd.guard_spectra(xq, guard, return_diag=True)
        mp.build_features = guarded_build
        try:
            P = np.stack([m.predict(xg) for m in members])
        finally:
            mp.build_features = ORIG_BUILD
        return P, xg, diag

    def scenario_arrays(xq, Yq):
        drop = r31.dropout_features(xq, guard)
        P_raw = np.stack([m.predict(xq) for m in v33_members])
        P_gi, xg, diag = predict_guarded(v33_members, xq)
        # guard-train members see the same guarded spectra/features
        mp.build_features = guarded_build
        try:
            P_gt = np.stack([m.predict(xg) for m in gt_members])
            P_b = np.stack([m.predict(xg) for m in v32B_members])
        finally:
            mp.build_features = ORIG_BUILD
        lut_p, lut_sd, dist = lut33(xg)
        lut_p_b, lut_sd_b, dist_b = lutB(xg)
        return dict(
            Y=Yq,
            pred_raw=P_raw.mean(0), ens_sd_raw=P_raw.std(0),
            pred_gi=P_gi.mean(0), ens_sd_gi=P_gi.std(0),
            pred=P_gt.mean(0), ens_sd=P_gt.std(0),
            pred_b=P_b.mean(0), ens_sd_b=P_b.std(0),
            lut_pred=lut_p, lut_sd=lut_sd, dist=dist,
            lut_pred_b=lut_p_b, lut_sd_b=lut_sd_b, dist_b=dist_b,
            guard_amount=diag["max_abs_change"],
            n_repaired=diag["n_repaired"], clipped=diag["clipped"],
            drop_max=drop["drop_max"], drop_b11=drop["drop_b11"],
            max_abs_raw=float(np.max(np.abs(P_raw.mean(0)[:, 0]))),
            max_abs_gi=float(np.max(np.abs(P_gi.mean(0)[:, 0]))),
            max_abs_gt=float(np.max(np.abs(P_gt.mean(0)[:, 0]))),
            max_abs_b=float(np.max(np.abs(P_b.mean(0)[:, 0]))))

    def gi_view(d):
        """View of a scenario dict with guard-inference arm as 'pred'
        (for its Exp31-identical recalibration / coverage)."""
        return dict(d, pred=d["pred_gi"], ens_sd=d["ens_sd_gi"])

    def proxy_scenarios(xq, Yq, rng):
        return {f"{name}_proxy": fn(xq.copy(), Yq.copy(), rng, "eval")
                for name, fn in mc.PROXIES.items()}

    # ---- calibration scenarios (Exp31 protocol) ----
    cal_suite = rb.edge_suite(x[cal], Y[cal], par.iloc[cal],
                              np.random.default_rng(SEED + 11))
    cal_scen = {k: v for k, v in cal_suite.items() if k not in SUBSET_SCEN}
    cal_scen.update(proxy_scenarios(x[cal], Y[cal],
                                    np.random.default_rng(SEED + 41)))
    cal_data = {k: scenario_arrays(v[0], v[1]) for k, v in cal_scen.items()}
    print("calibration scenarios", list(cal_data), flush=True)

    # ---- test scenarios (Exp31 protocol) ----
    test_suite = rb.edge_suite(x[te], Y[te], par.iloc[te],
                               np.random.default_rng(SEED + 1))
    test_scen = {k: v for k, v in test_suite.items()
                 if k not in SUBSET_SCEN}
    test_scen.update(r31.extra_spikes(x[te], Y[te],
                                      np.random.default_rng(SEED + 21)))
    test_scen.update(proxy_scenarios(x[te], Y[te],
                                     np.random.default_rng(SEED + 11)))
    test_data = {}
    for k, (xq, Yq) in test_scen.items():
        test_data[k] = scenario_arrays(xq, Yq)
        print(k, "raw", round(rmse_bias(test_data[k]["pred_raw"][:, 0],
                                        Yq[:, 0])[0], 3),
              "guard_inf", round(rmse_bias(test_data[k]["pred_gi"][:, 0],
                                           Yq[:, 0])[0], 3),
              "guard_train", round(rmse_bias(test_data[k]["pred"][:, 0],
                                             Yq[:, 0])[0], 3), flush=True)

    # ---- recalibration: guard-train (main) + guard-inference (Exp31) ----
    unc, unc_gi = {}, {}
    for lab, j, gg, dg, eg in [("cwc", 0, [0, 0.5, 1, 2, 3],
                                [0, 0.25, 0.5, 1, 1.5],
                                [0, 0.02, 0.05, 0.1, 0.2]),
                               ("ccc", 1, [0, 1, 2, 4, 6],
                                [0, 0.5, 1, 2, 3],
                                [0, 0.04, 0.1, 0.2, 0.4])]:
        unc[lab] = r31.fit_uncertainty(cal_data, j, True, gg, dg, eg)
        unc_gi[lab] = r31.fit_uncertainty(
            {k: gi_view(d) for k, d in cal_data.items()}, j, True, gg, dg, eg)
    print("uncertainty guard-train", json.dumps(unc, indent=1), flush=True)
    print("uncertainty guard-inference (Exp31 refit)",
          json.dumps(unc_gi, indent=1), flush=True)

    # ---- synthetic metrics ----
    rows = []
    for k, d in test_data.items():
        Yq = d["Y"]
        r = dict(scenario=k, n=len(Yq),
                 max_abs_pred_raw_cwc=d["max_abs_raw"],
                 max_abs_pred_gi_cwc=d["max_abs_gi"],
                 max_abs_pred_gt_cwc=d["max_abs_gt"],
                 guard_repaired_share=float(np.mean(d["n_repaired"] > 0)),
                 guard_mean_max_change=float(np.mean(d["guard_amount"])),
                 drop_max_med=float(np.median(d["drop_max"])),
                 drop_b11_med=float(np.median(d["drop_b11"])),
                 dist_med=float(np.median(d["dist"])))
        for arm, pk in [("v33raw", "pred_raw"), ("v33guard_inf", "pred_gi"),
                        ("v33guard_train", "pred"), ("v32guardB", "pred_b")]:
            for j, t in enumerate(["cwc", "ccc"]):
                r[f"{arm}_{t}_rmse"], r[f"{arm}_{t}_bias"] = rmse_bias(
                    d[pk][:, j], Yq[:, j])
        err = np.abs(d["pred"][:, 0] - Yq[:, 0])
        rhat, half = r31.apply_unc(d, 0, unc["cwc"])
        r["cov90_gt"] = float(np.mean(err <= half))
        r["width90_med_gt"] = float(np.median(2 * half))
        r["rhat_med_gt"] = float(np.median(rhat))
        flag = r31.flag_from_rhat(rhat)
        for c, clab in enumerate(["good", "caution", "uncertain"]):
            m = flag == c
            r[f"flag_{clab}_share_gt"] = float(np.mean(m))
            r[f"flag_{clab}_rmse_gt"] = (
                float(np.sqrt(np.mean((d["pred"][m, 0] - Yq[m, 0]) ** 2)))
                if m.sum() > 20 else np.nan)
        rhat_c, half_c = r31.apply_unc(d, 1, unc["ccc"])
        r["cov90_ccc_gt"] = float(np.mean(
            np.abs(d["pred"][:, 1] - Yq[:, 1]) <= half_c))
        err_gi = np.abs(d["pred_gi"][:, 0] - Yq[:, 0])
        _, half_gi = r31.apply_unc(gi_view(d), 0, unc_gi["cwc"])
        r["cov90_gi"] = float(np.mean(err_gi <= half_gi))
        r["width90_med_gi"] = float(np.median(2 * half_gi))
        rows.append(r)
    df = pd.DataFrame(rows)
    df.to_csv(EXP / "outputs/metrics.csv", index=False)
    by = df.set_index("scenario")

    cal_rows = []
    for k, d in cal_data.items():
        err = np.abs(d["pred"][:, 0] - d["Y"][:, 0])
        rhat, half = r31.apply_unc(d, 0, unc["cwc"])
        cal_rows.append(dict(
            scenario=k, n=len(d["Y"]),
            v33guard_train_cwc_rmse=rmse_bias(d["pred"][:, 0],
                                              d["Y"][:, 0])[0],
            cov90_gt=float(np.mean(err <= half)),
            width90_med_gt=float(np.median(2 * half)),
            rhat_med=float(np.median(rhat)),
            drop_max_med=float(np.median(d["drop_max"]))))
    pd.DataFrame(cal_rows).to_csv(
        EXP / "outputs/calibration_metrics.csv", index=False)

    strong = ["spikes_strong_pm03_50pct", "spikes_two_band_pm03_50pct",
              "spikes_unbounded_pm05_25pct", "spikes_all_rows_pm03"]
    core_proxy = [k for k in test_data if k not in strong]
    core = df[df.scenario.isin(core_proxy)]
    edge = core[core.scenario != "clean"]
    clean = by.loc["clean"]
    pooled_cov = float(core.cov90_gt.mean())

    # ================= wet-soil physics audit =================
    f_soil_te = par.iloc[te]["f_soil"].to_numpy(float)
    lai_te = par.iloc[te]["LAI"].to_numpy(float)
    s_te = recover_wet_strength(len(te), SEED + 1)
    x_wet_old_rebuilt = wet_soil_old(x[te], s_te)
    x_wet_old_actual = test_scen["saturated_wet_soil"][0]
    s_recovery_max_diff = float(np.abs(x_wet_old_rebuilt
                                       - x_wet_old_actual).max())
    assert s_recovery_max_diff < 1e-12, s_recovery_max_diff
    x_wet_phys = wet_soil_physical(x[te], s_te, f_soil_te)
    phys_data = scenario_arrays(x_wet_phys, Y[te])
    print("wet physical corrected: gt rmse",
          rmse_bias(phys_data["pred"][:, 0], Y[te][:, 0]), flush=True)

    def scen_stats(d, mask=None):
        m = np.ones(len(d["Y"]), bool) if mask is None else mask
        rhat, half = r31.apply_unc(d, 0, unc["cwc"])
        out = {}
        for arm, pk in [("raw", "pred_raw"), ("guard_inf", "pred_gi"),
                        ("guard_train", "pred")]:
            out[f"{arm}_rmse"], out[f"{arm}_bias"] = rmse_bias(
                d[pk][m, 0], d["Y"][m, 0])
        out["cov90_gt"] = float(np.mean(
            np.abs(d["pred"][m, 0] - d["Y"][m, 0]) <= half[m]))
        out["width90_med_gt"] = float(np.median(2 * half[m]))
        out["rhat_med_gt"] = float(np.median(rhat[m]))
        out["flag_uncertain_share_gt"] = float(np.mean(
            r31.flag_from_rhat(rhat[m]) == 2))
        return out

    audit_rows = []
    scen_map = {"clean": test_data["clean"],
                "saturated_wet_soil_old_whole_spectrum":
                    test_data["saturated_wet_soil"],
                "wet_soil_physical_soil_share_only": phys_data,
                "wet_soil_proxy_exp30": test_data["wet_soil_proxy"]}
    for sname, d in scen_map.items():
        audit_rows.append(dict(scenario=sname, stratum="all", n=len(te),
                               f_soil_med=float(np.median(f_soil_te)),
                               lai_med=float(np.median(lai_te)),
                               **scen_stats(d)))
        for var, vals in [("f_soil", f_soil_te), ("lai", lai_te)]:
            masks, _ = tercile_masks(vals)
            for tname, m in masks:
                audit_rows.append(dict(
                    scenario=sname, stratum=f"{var}_{tname}",
                    n=int(m.sum()),
                    f_soil_med=float(np.median(f_soil_te[m])),
                    lai_med=float(np.median(lai_te[m])),
                    **scen_stats(d, m)))
    audit = pd.DataFrame(audit_rows)
    audit.to_csv(EXP / "outputs/wetsoil_audit.csv", index=False)

    def audit_row(scen, stratum="all"):
        r = audit[(audit.scenario == scen) & (audit.stratum == stratum)]
        return r.iloc[0].to_dict()

    # spectral darkening actually imposed, old vs physical (B11/B12)
    def mean_rel_change(x_new):
        rel = (x_new - x[te]) / np.maximum(x[te], 1e-6)
        return dict(B8=float(rel[:, 6].mean()), B11=float(rel[:, 8].mean()),
                    B12=float(rel[:, 9].mean()))
    dark_old = mean_rel_change(x_wet_old_actual)
    dark_phys = mean_rel_change(x_wet_phys)
    # dense-canopy subset: soil essentially invisible
    dense = (f_soil_te < 0.10) & (lai_te > 3.0)
    audit_dense = dict(
        n=int(dense.sum()),
        old=scen_stats(test_data["saturated_wet_soil"], dense),
        physical=scen_stats(phys_data, dense),
        clean=scen_stats(test_data["clean"], dense))

    # ================= real candidates + flag domain gap =================
    # synthetic calibration reference distributions (equal scenario weight
    # = plain concatenation, all scenarios have n=4000)
    cal_rhat_all, cal_drop_all = [], []
    for k, d in cal_data.items():
        rhat_k, _ = r31.apply_unc(d, 0, unc["cwc"])
        cal_rhat_all.append(rhat_k)
        cal_drop_all.append(d["drop_max"])
    cal_rhat_all = np.concatenate(cal_rhat_all)
    cal_drop_all = np.concatenate(cal_drop_all)
    cal_clean_rhat, _ = r31.apply_unc(cal_data["clean"], 0, unc["cwc"])
    cal_ref = dict(
        pooled_scenarios=dict(
            drop_max=quantiles(cal_drop_all), rhat=quantiles(cal_rhat_all),
            flag_uncertain_share=float(np.mean(
                r31.flag_from_rhat(cal_rhat_all) == 2))),
        clean_only=dict(
            drop_max=quantiles(cal_data["clean"]["drop_max"]),
            rhat=quantiles(cal_clean_rhat),
            flag_uncertain_share=float(np.mean(
                r31.flag_from_rhat(cal_clean_rhat) == 2))))

    cmap = np.load(EXP28 / "outputs/cluster_map.npz")
    labels, farm = cmap["labels"], cmap["farm"]
    bh, bw = labels.shape
    ds = cg.scene_dirs()
    rrows = []
    for dstr in ["20200301", "20200405", "20200828", "20201017"]:
        xs, scl, _, _ = cg.read_scene(ds[dstr])
        assert xs.shape[0] // 5 == bh and xs.shape[1] // 5 == bw, xs.shape
        xb = xs[:bh * 5, :bw * 5].reshape(bh, 5, bw, 5, 10)
        xbm = np.nanmedian(xb, axis=(1, 3)).reshape(-1, 10)
        xbm = np.nan_to_num(xbm, nan=0.0)
        groups = [("sugarcane_farms_ref", farm.ravel())] + \
                 [(f"cluster{k}_{mc.GROUP_NAMES[k]}", labels.ravel() == k)
                  for k in range(7)]
        d_real = scenario_arrays(xbm, np.zeros((len(xbm), 6)))
        for model, pk, u in [("v33_guard_train", "pred", unc["cwc"]),
                             ("v33_guard_inference", "pred_gi",
                              unc_gi["cwc"])]:
            view = d_real if pk == "pred" else gi_view(d_real)
            rhat, half = r31.apply_unc(view, 0, u)
            flag = r31.flag_from_rhat(rhat)
            P = d_real[pk]
            for gname, sel in groups:
                if sel.sum() < 20:
                    continue
                shares = rhat_term_shares(
                    {kk: (vv[sel] if isinstance(vv, np.ndarray)
                          and len(vv) == len(xbm) else vv)
                     for kk, vv in view.items()}, u["coef"])
                rrows.append(dict(
                    date=dstr, group=gname, model=model, n=int(sel.sum()),
                    cwc_med=float(np.median(P[sel, 0])),
                    ccc_med=float(np.median(P[sel, 1])),
                    lut_cwc_med=float(np.median(d_real["lut_pred"][sel, 2])),
                    dist_med=float(np.median(d_real["dist"][sel])),
                    dist_p90=float(np.quantile(d_real["dist"][sel], .9)),
                    sd_med=float(np.median(d_real["lut_sd"][sel, 2])),
                    rmse_hat_med=float(np.median(rhat[sel])),
                    rmse_hat_p90=float(np.quantile(rhat[sel], .9)),
                    width90_med=float(np.median(2 * half[sel])),
                    guard_repaired_share=float(
                        np.mean(d_real["n_repaired"][sel] > 0)),
                    drop_max_med=float(np.median(d_real["drop_max"][sel])),
                    drop_max_p90=float(np.quantile(
                        d_real["drop_max"][sel], .9)),
                    drop_b11_med=float(np.median(d_real["drop_b11"][sel])),
                    flag_good=float((flag[sel] == 0).mean()),
                    flag_caution=float((flag[sel] == 1).mean()),
                    flag_uncertain=float((flag[sel] == 2).mean()),
                    **{f"rhat2_share_{k}": v for k, v in shares.items()}))
        print("real", dstr, flush=True)
    real = pd.DataFrame(rrows)
    real.to_csv(EXP / "outputs/real_candidate_metrics.csv", index=False)

    def real_row(date, group, model="v33_guard_train"):
        r = real[(real.date == date) & (real.group == group)
                 & (real.model == model)]
        return r.iloc[0].to_dict() if len(r) else {}

    exp31_summary = json.load(open(EXP31 / "outputs/summary.json"))

    import scipy
    import sklearn
    acceptance = dict(
        clean_le_0p1284=bool(clean.v33guard_train_cwc_rmse <= 0.1284),
        clean_within_plus1pct_of_raw=bool(
            clean.v33guard_train_cwc_rmse
            <= 1.01 * clean.v33raw_cwc_rmse),
        noise_spikes_cwc_lt_0p25=bool(
            by.loc["noise_spikes", "v33guard_train_cwc_rmse"] < 0.25),
        strong_spikes_all_lt_0p35=bool(
            df[df.scenario.isin(strong)].v33guard_train_cwc_rmse.max()
            < 0.35),
        flooded_within_plus5pct_of_0p1264=bool(
            by.loc["flooded_proxy", "v33guard_train_cwc_rmse"]
            <= 1.05 * 0.1264),
        pooled_coverage_0p88_0p92=bool(0.88 <= pooled_cov <= 0.92),
        wet_soil_coverage_target_ge_0p80=bool(
            by.loc["saturated_wet_soil", "cov90_gt"] >= 0.80),
        b11_dropout_coverage_target_ge_0p80=bool(
            by.loc["band_dropout_b11", "cov90_gt"] >= 0.80))
    summary = dict(
        runtime_s=round(time.time() - t0, 1),
        env=dict(python=sys.version.split()[0], executable=sys.executable,
                 numpy=np.__version__, pandas=pd.__version__,
                 scipy=scipy.__version__, sklearn=sklearn.__version__),
        split=dict(train=51000, test=5000, calibration=4000,
                   seed_split=int(mp.SEED), seed_edge=int(SEED),
                   model_seeds=[700, 701, 702, 703]),
        members=dict(v33_guard_train=gt_infos,
                     v33_raw_cached=v33_infos,
                     v32_guardB_cached=v32B_infos),
        guard=guard.to_dict(),
        lut_equivalence_max_diff=lut_equiv,
        v33_train=dict(n=int(len(x_tr33)), manifest=manifest),
        clean=dict(
            v33raw_cwc=float(clean.v33raw_cwc_rmse),
            v33guard_inference_cwc=float(clean.v33guard_inf_cwc_rmse),
            v33guard_train_cwc=float(clean.v33guard_train_cwc_rmse),
            v32guardB_cwc=float(clean.v32guardB_cwc_rmse),
            v33raw_ccc=float(clean.v33raw_ccc_rmse),
            v33guard_inference_ccc=float(clean.v33guard_inf_ccc_rmse),
            v33guard_train_ccc=float(clean.v33guard_train_ccc_rmse),
            guard_train_vs_raw_pct=float(
                100 * (clean.v33guard_train_cwc_rmse
                       / clean.v33raw_cwc_rmse - 1)),
            guard_inference_vs_raw_pct=float(
                100 * (clean.v33guard_inf_cwc_rmse
                       / clean.v33raw_cwc_rmse - 1))),
        edge_mean_cwc_core_proxy=dict(
            v33raw=float(edge.v33raw_cwc_rmse.mean()),
            v33guard_inference=float(edge.v33guard_inf_cwc_rmse.mean()),
            v33guard_train=float(edge.v33guard_train_cwc_rmse.mean()),
            v32guardB=float(edge.v32guardB_cwc_rmse.mean())),
        key_scenarios_cwc={k: dict(
            v33raw=float(by.loc[k, "v33raw_cwc_rmse"]),
            v33guard_inference=float(by.loc[k, "v33guard_inf_cwc_rmse"]),
            v33guard_train=float(by.loc[k, "v33guard_train_cwc_rmse"]),
            v32guardB=float(by.loc[k, "v32guardB_cwc_rmse"]),
            cov90_guard_train=float(by.loc[k, "cov90_gt"]),
            cov90_guard_inference=float(by.loc[k, "cov90_gi"]),
            width90_med_guard_train=float(by.loc[k, "width90_med_gt"]))
            for k in ["clean", "noise_spikes", "saturated_wet_soil",
                      "band_dropout_b11", "band_dropout_b5",
                      "extreme_dust", "thin_cloud", "flooded_proxy",
                      "senescence_proxy", "wet_soil_proxy"] + strong},
        uncertainty_guard_train=unc,
        uncertainty_guard_inference_refit=unc_gi,
        test_core_proxy_eq_scen=dict(
            n_scenarios=int(len(core)),
            cov90_guard_train=float(core.cov90_gt.mean()),
            cov90_guard_inference=float(core.cov90_gi.mean()),
            cov90_ccc_guard_train=float(core.cov90_ccc_gt.mean()),
            width90_med_guard_train=float(core.width90_med_gt.mean()),
            cov90_min_scen=float(core.cov90_gt.min()),
            cov90_min_scenario=str(
                core.loc[core.cov90_gt.idxmin(), "scenario"]),
            flag_uncertain_share=float(core.flag_uncertain_share_gt.mean())),
        reproduction_vs_exp31=dict(
            clean_guard_inference_exp31=exp31_summary["clean"][
                "v33guard_cwc"],
            clean_guard_inference_recomputed=float(
                clean.v33guard_inf_cwc_rmse),
            noise_spikes_guard_inference_exp31=exp31_summary[
                "key_scenarios_cwc"]["noise_spikes"]["v33guard"],
            noise_spikes_guard_inference_recomputed=float(
                by.loc["noise_spikes", "v33guard_inf_cwc_rmse"])),
        wetsoil_audit=dict(
            s_recovery_max_diff=s_recovery_max_diff,
            wet_vec=WET_VEC.tolist(),
            mean_rel_darkening_old=dark_old,
            mean_rel_darkening_physical=dark_phys,
            f_soil_tercile_cuts=tercile_masks(f_soil_te)[1],
            lai_tercile_cuts=tercile_masks(lai_te)[1],
            all=dict(
                clean=audit_row("clean"),
                old_whole_spectrum=audit_row(
                    "saturated_wet_soil_old_whole_spectrum"),
                physical_soil_share=audit_row(
                    "wet_soil_physical_soil_share_only"),
                exp30_proxy=audit_row("wet_soil_proxy_exp30")),
            by_f_soil={t: dict(
                old=audit_row("saturated_wet_soil_old_whole_spectrum",
                              f"f_soil_{t}"),
                physical=audit_row("wet_soil_physical_soil_share_only",
                                   f"f_soil_{t}"),
                clean=audit_row("clean", f"f_soil_{t}"))
                for t in ["low", "mid", "high"]},
            by_lai={t: dict(
                old=audit_row("saturated_wet_soil_old_whole_spectrum",
                              f"lai_{t}"),
                physical=audit_row("wet_soil_physical_soil_share_only",
                                   f"lai_{t}"),
                clean=audit_row("clean", f"lai_{t}"))
                for t in ["low", "mid", "high"]},
            dense_canopy_fsoil_lt0p10_lai_gt3=audit_dense),
        real_flag_gap=dict(
            calibration_reference=cal_ref,
            groups_20200828={g: real_row("20200828", g) for g in [
                "sugarcane_farms_ref",
                "cluster0_bare_bright_candidate",
                "cluster5_winter_cereal_like_candidate",
                "cluster4_rice_like_flooded_candidate"]},
            winter_cereal_all_dates={
                d: real_row(d, "cluster5_winter_cereal_like_candidate")
                for d in ["20200301", "20200405", "20200828", "20201017"]},
            farms_all_dates={
                d: real_row(d, "sugarcane_farms_ref")
                for d in ["20200301", "20200405", "20200828", "20201017"]}),
        acceptance=acceptance,
        note="guard at training-feature level (Exp29 arm B recipe) on "
             "v3.3 data; synthetic + candidate spectra only; no field/crop "
             "accuracy claim; candidate classes are phenology candidates "
             "without labels, values not quotable as rice/wheat CWC; no "
             "masking; flag thresholds 0.12/0.18 unchanged; no tuning on "
             "test; wet-soil physical scenario is audit-only")
    json.dump(summary, open(EXP / "outputs/summary.json", "w"), indent=1,
              default=float)
    print(json.dumps({k: summary[k] for k in
                      ["runtime_s", "clean", "edge_mean_cwc_core_proxy",
                       "key_scenarios_cwc", "test_core_proxy_eq_scen",
                       "acceptance"]}, indent=1, default=float))
    print("wet audit all:", json.dumps(summary["wetsoil_audit"]["all"],
                                       indent=1, default=float))
    make_figure(df, audit)


FA_LABELS = {
    "clean": "پاک", "extreme_dust": "غبار شدید", "thin_cloud": "ابر نازک",
    "saturated_wet_soil": "خاک اشباع خیس (سناریوی قدیمی)",
    "band_dropout_b11": "حذف باند B11", "noise_spikes": "جهش نویز",
    "flooded_proxy": "غرقابی (پروکسی)",
    "wet_soil_proxy": "خاک خیس (پروکسی)",
    "spikes_strong_pm03_50pct": "جهش قوی ±۰٫۳ (۵۰٪)",
    "spikes_unbounded_pm05_25pct": "جهش ±۰٫۵ بدون کلیپ"}


def make_figure(df, audit):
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
                             (0.0, "v33guard_inf_cwc_rmse", "#8a8d93",
                              "گارد فقط در استنتاج (آزمایش ۳۱)"),
                             (h, "v33guard_train_cwc_rmse", "#1b7a4d",
                              "گارد در آموزش + استنتاج (آزمایش ۳۲)")]:
        vals = by.loc[scen, col].to_numpy()
        ax.barh(yy + off, np.minimum(vals, 0.7), h, color=c, label=lab)
        for yv, v in zip(yy + off, vals):
            ax.text(min(v, 0.7) + 0.008, yv,
                    fa(v) if v < 10 else fa(v, 1) + " »",
                    va="center", fontsize=8)
    ax.set_xlim(0, 0.9)
    ax.set_yticks(yy)
    ax.set_yticklabels([FA_LABELS.get(s, s) for s in scen], fontsize=9)
    ax.set_xlabel("خطای آب کانوپی CWC ‏(kg/m²)؛ کمتر = بهتر")
    ax.set_title("الف) خطای سنتتیک: گارد سطح‌آموزش در برابر فقط‌استنتاج",
                 loc="right", fontsize=13, fontweight="bold")
    ax.legend(loc="lower right", fontsize=9); ax.grid(axis="x", alpha=.3)

    ax = axes[0]
    strata = [("f_soil_low", "سهم خاک کم"), ("f_soil_mid", "سهم خاک متوسط"),
              ("f_soil_high", "سهم خاک زیاد"), ("all", "همه")]
    yy2 = np.arange(len(strata))
    for off, scen_name, c, lab in [
            (-h / 2 - 0.02, "saturated_wet_soil_old_whole_spectrum",
             "#c65d21", "سناریوی قدیمی: تیره‌سازی کل طیف"),
            (h / 2 + 0.02, "wet_soil_physical_soil_share_only",
             "#1b7a4d", "سناریوی فیزیکی: فقط سهم خاک")]:
        vals, covs = [], []
        for stratum, _ in strata:
            r = audit[(audit.scenario == scen_name)
                      & (audit.stratum == stratum)].iloc[0]
            vals.append(r.guard_train_rmse); covs.append(r.cov90_gt)
        ax.barh(yy2 + off, vals, h + 0.04, color=c, label=lab)
        for yv, v, cv in zip(yy2 + off, vals, covs):
            ax.text(v + 0.008, yv, f"{fa(v)} ‏(پوشش {fa(cv, 2)})",
                    va="center", fontsize=8.5)
    clean_all = audit[(audit.scenario == "clean")
                      & (audit.stratum == "all")].iloc[0]
    ax.axvline(clean_all.guard_train_rmse, color="black", ls="--", lw=1.2)
    ax.text(clean_all.guard_train_rmse + 0.006, -0.62,
            f"پاک {fa(clean_all.guard_train_rmse)}", fontsize=9,
            bbox=dict(facecolor="white", alpha=0.85, edgecolor="none",
                      pad=1))
    ax.set_xlim(0, 0.62)
    ax.set_yticks(yy2)
    ax.set_yticklabels([lab for _, lab in strata], fontsize=10)
    ax.set_xlabel("خطای CWC ‏(kg/m²) و پوشش بازه ۹۰٪؛ کمتر = بهتر")
    ax.set_title("ب) ممیزی خاک خیس: سناریوی قدیمی در برابر فیزیکی",
                 loc="right", fontsize=13, fontweight="bold")
    ax.legend(loc="center right", fontsize=9); ax.grid(axis="x", alpha=.3)
    fig.suptitle("آزمایش ۳۲: بازآموزی v3.3 با گارد سطح‌آموزش و ممیزی "
                 "فیزیک خاک خیس (سنتتیک؛ بدون ادعای دقت زمینی)",
                 x=0.98, ha="right", fontsize=15, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(EXP / "figures/fig1-fa-guard-train-wetsoil-audit.png",
                dpi=160)
    plt.close(fig)
    print("figure saved")


if __name__ == "__main__":
    main()
