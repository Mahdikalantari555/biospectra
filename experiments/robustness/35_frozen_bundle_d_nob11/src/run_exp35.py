#!/usr/bin/env python3
"""Exp35 wave7: freeze locked D + nob11_rhat into a standalone inference
bundle and verify it. No retraining, no calibration refit:
  members   Exp34 arm D cache (seeds 700-703)
  guard     Exp29 guard refit deterministically on the 51k train split
            (same fit as Exp34; parameters frozen into the bundle)
  LUT ref   arm D own-training set rebuilt with Exp34 functions
            (71,825 rows; shape-transformed spectra + y_ref frozen)
  CWC unc   nob11_rhat row read from Exp34 outputs/flag_ab.csv
  CCC unc   Exp34 arm D base calibration from outputs/summary.json
Then ALL evaluation goes through the loaded bundle via the standalone
src/inference.py (numpy+scipy only): separate-process load check,
synthetic reproduction vs Exp34 recorded numbers (tolerances
predeclared in FINDING.md), real-candidate smoke test on the 4 sample
dates only (all 21,462 blocks/date; NO 96-date product), Persian
figure. No field claim; SL2P not used; no masking; Hajeb/Landsat
untouched; phenology candidates, no crop labels; no push.
Sequential CPU, BLAS=2.
"""
import importlib.util
import json
import os
import pickle
import subprocess
import sys
import time
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "2")

import numpy as np
import pandas as pd

HOME = Path.home()
REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/robustness/35_frozen_bundle_d_nob11"
EXP25 = REPO / "experiments/25_pgml"
EXP28 = REPO / "experiments/robustness/28_crop_generalization"
EXP34 = REPO / "experiments/robustness/34_full_physical_dropout_dose"
BUNDLE_DIR = EXP / "outputs/bundle"
BUNDLE_NPZ = BUNDLE_DIR / "pgml_d_nob11_bundle.npz"
ARM = "D_full_physical_dropout_aug"
DATES = ["20200301", "20200405", "20200828", "20201017"]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


r34 = load("run_exp34", EXP34 / "src/run_exp34.py")
r33, r32, r31, rb, mp, gd, mc, cg = (r34.r33, r34.r32, r34.r31, r34.rb,
                                     r34.mp, r34.gd, r34.mc, r34.cg)
inf = load("exp35_inference", EXP / "src/inference.py")
SEED, SUBSET_SCEN, STRONG = r34.SEED, r34.SUBSET_SCEN, r34.STRONG


def build_bundle(x, Y, par, fin):
    guard = gd.fit_guard(x[fin])
    n_aug = int(.35 * len(fin))
    xa_phys, Ya_phys, edge_info = r34.edge_augment_copies_physwet(
        x[fin], Y[fin], par.iloc[fin], np.random.default_rng(SEED),
        frac=.175)
    xm_phys, Ym_phys, manifest_phys = r33.multicrop_copies_physwet(
        x[fin], Y[fin], np.random.default_rng(SEED + 7),
        n_aug - len(xa_phys))
    x_drop, Y_drop, drop_manifest = r33.band_dropout_copies(
        x[fin], Y[fin], np.random.default_rng(SEED + 77))
    x_tr = np.vstack([x[fin], xa_phys, xm_phys, x_drop])
    Y_tr = np.vstack([Y[fin], Ya_phys, Ym_phys, Y_drop])
    assert x_tr.shape == (71825, 10), x_tr.shape
    print("D train set rebuilt", x_tr.shape, edge_info, manifest_phys,
          drop_manifest, flush=True)

    cache = pickle.load(open(EXP34 / "outputs/cache/member_cache.pkl", "rb"))
    arrays = {}
    member_info = []
    for i, seed in enumerate(range(700, 704)):
        secs, state = cache[(ARM, seed)]
        for layer in range(3):
            arrays[f"member{i}_W{layer}"] = np.asarray(state["W"][layer])
            arrays[f"member{i}_b{layer}"] = np.asarray(state["b"][layer])
        for k in ("fmu", "fsd", "ym", "ys", "ys_phys"):
            arrays[f"member{i}_{k}"] = np.asarray(state[k], float)
        member_info.append(dict(seed=seed, train_secs=float(secs),
                                n_iter=int(state["n_iter"])))
    arrays.update(
        guard_median=guard.median, guard_lo=guard.lo, guard_hi=guard.hi,
        guard_neigh_M=guard.neigh_M, guard_neigh_c=guard.neigh_c,
        guard_resid_sd=guard.resid_sd, guard_thr=guard.thr,
        guard_index_lo=guard.index_lo, guard_index_hi=guard.index_hi,
        lut_ref_shape=x_tr / x_tr.mean(1, keepdims=True),
        lut_y_ref=mc.y_ref(Y_tr))
    BUNDLE_DIR.mkdir(parents=True, exist_ok=True)
    np.savez(BUNDLE_NPZ, **arrays)

    flag = pd.read_csv(EXP34 / "outputs/flag_ab.csv")
    row = flag[(flag.arm == ARM) & (flag.variant == "nob11_rhat")].iloc[0]
    exp34_summary = json.load(open(EXP34 / "outputs/summary.json"))
    unc_cwc = dict(coef=[float(c) for c in json.loads(row["coef"])],
                   alpha=float(row["alpha"]), beta=float(row["beta"]),
                   gamma=float(row["gamma"]), delta=float(row["delta"]),
                   eps_drop=float(row["eps_drop"]), cap=float(row["cap"]),
                   use_b11=bool(row["use_b11"]),
                   variant="nob11_rhat",
                   source="experiments/robustness/34_full_physical_dropout_dose/"
                          "outputs/flag_ab.csv (coef stored rounded to "
                          "6 decimals there)")
    unc_ccc = dict(exp34_summary["arms"][ARM]["uncertainty"]["ccc"])
    unc_ccc.update(variant="base_cap10_b11",
                   source="experiments/robustness/34_full_physical_dropout_dose/"
                          "outputs/summary.json arms D uncertainty.ccc "
                          "(flag A/B refit only the CWC layer)")
    import scipy
    import sklearn
    sources = [
        EXP34 / "outputs/cache/member_cache.pkl",
        EXP34 / "outputs/flag_ab.csv",
        EXP34 / "outputs/summary.json",
        EXP25 / "outputs/lut_v31.npz",
        EXP25 / "outputs/lut_v31_parameters.csv",
        EXP / "src/inference.py"]
    manifest = dict(
        bundle=dict(file=BUNDLE_NPZ.name,
                    sha256=inf.sha256_file(BUNDLE_NPZ),
                    bytes=BUNDLE_NPZ.stat().st_size,
                    format="numpy .npz (uncompressed) + this manifest; "
                           "loader verifies sha256 and refuses mismatch"),
        locked_version=dict(
            arm=ARM, flag_variant="nob11_rhat",
            rule="Exp34 predeclared lock + flag rules (FINDING.md Exp34)",
            wave="7 (2026-12-29 07:05 Asia/Tehran)"),
        config=dict(bands=inf.BANDS, n_members=4,
                    member_seeds=[700, 701, 702, 703], hidden=[192, 96],
                    features="idx (guarded spectra + 8 guarded indices)",
                    blend=0.25, transform="std",
                    guard_max_repairs=int(guard.max_repairs),
                    lut=dict(reference="arm D own-training set, 71825 rows",
                             transform="shape x/mean(x)", k=40,
                             weighting="inverse distance",
                             y_ref_columns=["Cw", "Cab", "CWC", "CCC", "LAI"]),
                    flag_thresholds_rhat_kg_m2=[0.12, 0.18],
                    flag_labels=["good", "caution", "uncertain"],
                    masking="none: every input row returns a prediction"),
        members=member_info,
        uncertainty=dict(cwc=unc_cwc, ccc=unc_ccc),
        split=dict(train=51000, test=5000, calibration=4000,
                   seed_split=int(mp.SEED), seed_edge=int(SEED)),
        sources=[dict(path=str(p.relative_to(REPO)),
                      sha256=inf.sha256_file(p), bytes=p.stat().st_size)
                 for p in sources],
        env=dict(python=sys.version.split()[0], executable=sys.executable,
                 numpy=np.__version__, pandas=pd.__version__,
                 scipy=scipy.__version__, sklearn=sklearn.__version__,
                 geo="unavailable (~/micromamba/envs absent), as Exp33/34"),
        load_command="from inference import load_bundle; "
                     "model = load_bundle('outputs/bundle'); "
                     "out = model.predict(x)  # x (n,10) "
                     "B2,B3,B4,B5,B6,B7,B8,B8A,B11,B12 reflectance",
        honest_gaps=[
            "No field-accuracy claim; synthetic + phenology-candidate "
            "evidence only; SL2P not used and is not truth.",
            "Physical wet-proxy coverage 0.758 (Exp34, base flag).",
            "No robustness claim against whole-spectrum darkening "
            "(report-only nonphysical bound D 0.509 kg/m2, cov 0.471).",
            "Rice-like candidate median shifted 0.604 (C) -> 0.719 (D); "
            "value not quotable as rice CWC.",
            "Winter-cereal candidate Aug uncertain 0.22% under nob11 "
            "cannot be distinguished from under-flagging without real "
            "labels; base flag (3.2%) is the conservative alternative."],
        created="2026-12-29 (wave 7)")
    for p in (BUNDLE_DIR / "manifest.json", EXP / "bundle_manifest.json"):
        json.dump(manifest, open(p, "w"), indent=1)
    print("bundle saved", BUNDLE_NPZ, manifest["bundle"]["bytes"],
          "bytes sha256", manifest["bundle"]["sha256"][:16], flush=True)
    return manifest


def build_test_scenarios(x, Y, par, te):
    """Identical construction to Exp34 build_scenarios(te, SEED+1,
    SEED+11, with_strong=True)."""
    suite = rb.edge_suite(x[te], Y[te], par.iloc[te],
                          np.random.default_rng(SEED + 1))
    scen = {k: v for k, v in suite.items()
            if k not in SUBSET_SCEN and k != "saturated_wet_soil"}
    s = r32.recover_wet_strength(len(te), SEED + 1)
    f_soil = par.iloc[te]["f_soil"].to_numpy(float)
    scen["wet_soil_physical"] = (
        r32.wet_soil_physical(x[te], s, f_soil), Y[te])
    scen.update(r31.extra_spikes(x[te], Y[te],
                                 np.random.default_rng(SEED + 21)))
    prng = np.random.default_rng(SEED + 11)
    scen["flooded_proxy"] = mc.flooded(x[te].copy(), Y[te].copy(), prng,
                                       "eval")
    scen["senescence_proxy"] = mc.senescence(x[te].copy(), Y[te].copy(),
                                             prng, "eval")
    scen["wet_soil_physical_proxy"] = r33.wet_physical_proxy(
        x[te].copy(), Y[te].copy(), prng, "eval")
    prng2 = np.random.default_rng(SEED + 11)
    mc.flooded(x[te].copy(), Y[te].copy(), prng2, "eval")
    mc.senescence(x[te].copy(), Y[te].copy(), prng2, "eval")
    old = {"saturated_wet_soil_old_nonphysical":
           suite["saturated_wet_soil"],
           "wet_soil_proxy_old_nonphysical": mc.wet_soil(
               x[te].copy(), Y[te].copy(), prng2, "eval")}
    return scen, old


def main():
    t0 = time.time()
    for sub in ("outputs", "outputs/bundle", "figures"):
        (EXP / sub).mkdir(parents=True, exist_ok=True)
    x, Y, _y = mp.load_dataset(EXP25 / "outputs/lut_v31.npz",
                               EXP25 / "outputs/lut_v31_parameters.csv")
    par = pd.read_csv(EXP25 / "outputs/lut_v31_parameters.csv")
    rng = np.random.default_rng(mp.SEED)
    idx = rng.permutation(len(x))
    fin, te, cal = idx[:51000], idx[51000:56000], idx[56000:]
    assert len(fin) == 51000 and len(te) == 5000 and len(cal) == 4000

    manifest = build_bundle(x, Y, par, fin)
    model = inf.load_bundle(BUNDLE_DIR)      # evaluate via loaded bundle

    # ---- separate-process load check ----
    sample_x = x[te][:128]
    expected = model.predict(sample_x)
    np.savez(EXP / "outputs/subprocess_sample.npz", x=sample_x,
             cwc=expected["cwc"], ccc=expected["ccc"],
             flag=expected["flag"])
    code = (
        "import importlib.util, json, sys, numpy as np;"
        f"spec=importlib.util.spec_from_file_location('inference',"
        f"{str(EXP / 'src/inference.py')!r});"
        "m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);"
        f"model=m.load_bundle({str(BUNDLE_DIR)!r});"
        f"s=np.load({str(EXP / 'outputs/subprocess_sample.npz')!r});"
        "out=model.predict(s['x']);"
        "print(json.dumps(dict(max_cwc_diff=float(np.abs(out['cwc']-s['cwc']).max()),"
        "max_ccc_diff=float(np.abs(out['ccc']-s['ccc']).max()),"
        "flag_equal=bool((out['flag']==s['flag']).all()),n=int(len(s['x'])))))")
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True,
                          text=True, timeout=600)
    assert proc.returncode == 0, proc.stderr
    sub_check = json.loads(proc.stdout.strip().splitlines()[-1])
    print("separate-process check", sub_check, flush=True)

    # ---- synthetic reproduction through the bundle ----
    scen, old = build_test_scenarios(x, Y, par, te)
    rows = []
    for name, (xq, Yq) in {**scen, **old}.items():
        out = model.predict(xq)
        rows.append(dict(
            scenario=name, n=len(Yq), in_pooled=name in scen
            and name not in STRONG,
            cwc_rmse=float(np.sqrt(np.mean((out["cwc"] - Yq[:, 0]) ** 2))),
            ccc_rmse=float(np.sqrt(np.mean((out["ccc"] - Yq[:, 1]) ** 2))),
            cov90_cwc=float(np.mean(np.abs(out["cwc"] - Yq[:, 0])
                                    <= out["cwc_half90"])),
            cov90_ccc=float(np.mean(np.abs(out["ccc"] - Yq[:, 1])
                                    <= out["ccc_half90"])),
            width90_med=float(np.median(2 * out["cwc_half90"])),
            flag_uncertain_share=float(np.mean(out["flag"] == 2)),
            nan_count=int(sum(np.isnan(out[k]).sum() for k in
                              ("cwc", "ccc", "cwc_lo", "cwc_hi")))))
        print(name, rows[-1]["cwc_rmse"], rows[-1]["cov90_cwc"], flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(EXP / "outputs/reproduction_metrics.csv", index=False)
    by = df.set_index("scenario")
    pooled_cov = float(df[df.in_pooled].cov90_cwc.mean())
    assert int(df.in_pooled.sum()) == 18

    flag34 = pd.read_csv(EXP34 / "outputs/flag_ab.csv")
    frow = flag34[(flag34.arm == ARM)
                  & (flag34.variant == "nob11_rhat")].iloc[0]
    met34 = pd.read_csv(EXP34 / "outputs/metrics.csv")
    m34 = met34[met34.arm == ARM].set_index("scenario")
    repro = dict(
        clean_cwc_rmse=dict(bundle=float(by.loc["clean", "cwc_rmse"]),
                            exp34=float(m34.loc["clean", "cwc_rmse"])),
        clean_ccc_rmse=dict(bundle=float(by.loc["clean", "ccc_rmse"]),
                            exp34=float(m34.loc["clean", "ccc_rmse"])),
        pooled_cov90=dict(bundle=pooled_cov,
                          exp34_nob11=float(frow["pooled_cov90"])),
        b11_cov90=dict(bundle=float(by.loc["band_dropout_b11", "cov90_cwc"]),
                       exp34_nob11=float(frow["b11_cov90"])),
        b11_cwc_rmse=dict(
            bundle=float(by.loc["band_dropout_b11", "cwc_rmse"]),
            exp34=float(m34.loc["band_dropout_b11", "cwc_rmse"])),
        physical_wet_cov90=dict(
            bundle=float(by.loc["wet_soil_physical", "cov90_cwc"]),
            exp34_nob11=float(frow["physical_wet_cov90"])),
        physical_wet_cwc_rmse=dict(
            bundle=float(by.loc["wet_soil_physical", "cwc_rmse"]),
            exp34=float(m34.loc["wet_soil_physical", "cwc_rmse"])),
        clean_cov90=dict(bundle=float(by.loc["clean", "cov90_cwc"]),
                         exp34_nob11=float(frow["clean_cov90"])),
        wet_proxy_cov90_bundle_nob11=float(
            by.loc["wet_soil_physical_proxy", "cov90_cwc"]),
        wet_proxy_cov90_exp34_base=float(
            m34.loc["wet_soil_physical_proxy", "cov90_cwc"]),
        old_nonphysical=dict(
            cwc_rmse_bundle=float(
                by.loc["saturated_wet_soil_old_nonphysical", "cwc_rmse"]),
            cov90_bundle_nob11=float(
                by.loc["saturated_wet_soil_old_nonphysical", "cov90_cwc"]),
            cwc_rmse_exp34=float(
                m34.loc["saturated_wet_soil_old_nonphysical", "cwc_rmse"]),
            cov90_exp34_base=float(
                m34.loc["saturated_wet_soil_old_nonphysical", "cov90_cwc"])))
    for v in repro.values():
        if isinstance(v, dict) and "bundle" in v:
            ref = v.get("exp34", v.get("exp34_nob11"))
            v["abs_diff"] = abs(v["bundle"] - ref)
    print("reproduction", json.dumps(repro, indent=1), flush=True)

    # ---- real-candidate smoke test: 4 sample dates, all blocks ----
    cmap = np.load(EXP28 / "outputs/cluster_map.npz")
    labels, farm = cmap["labels"], cmap["farm"]
    bh, bw = labels.shape
    ds = cg.scene_dirs()
    groups = [("sugarcane_farms_ref", farm.ravel())] + \
             [(f"cluster{k}_{mc.GROUP_NAMES[k]}", labels.ravel() == k)
              for k in range(7)]
    short = {"sugarcane_farms_ref": "farms",
             "cluster0_bare_bright_candidate": "bare",
             "cluster5_winter_cereal_like_candidate": "winter_cereal",
             "cluster4_rice_like_flooded_candidate": "rice_like"}
    real34 = pd.read_csv(EXP34 / "outputs/real_candidate_metrics.csv")
    smoke_rows, share_diffs, median_diffs = [], {}, {}
    for dstr in DATES:
        xs, _scl, _tr, _crs = cg.read_scene(ds[dstr])
        xb = xs[:bh * 5, :bw * 5].reshape(bh, 5, bw, 5, 10)
        xbm = np.nan_to_num(np.nanmedian(xb, axis=(1, 3)).reshape(-1, 10),
                            nan=0.0)
        out = model.predict(xbm)
        np.savez_compressed(
            EXP / f"outputs/smoke_predictions_{dstr}.npz",
            **{k: out[k].astype(np.float32) if out[k].dtype != int
               else out[k] for k in
               ("cwc", "ccc", "cwc_lo", "cwc_hi", "ccc_lo", "ccc_hi",
                "rhat_cwc", "flag", "dist")})
        nan_total = int(sum(np.isnan(out[k]).sum() + np.isinf(out[k]).sum()
                            for k in ("cwc", "ccc", "cwc_lo", "cwc_hi",
                                      "ccc_lo", "ccc_hi", "rhat_cwc")))
        assert len(out["cwc"]) == bh * bw and nan_total == 0
        assert (out["cwc_lo"] <= out["cwc"]).all() \
            and (out["cwc"] <= out["cwc_hi"]).all()
        for gname, sel in groups:
            if sel.sum() < 20:
                continue
            r = dict(date=dstr, group=gname, n=int(sel.sum()),
                     cwc_med=float(np.median(out["cwc"][sel])),
                     ccc_med=float(np.median(out["ccc"][sel])),
                     dist_med=float(np.median(out["dist"][sel])),
                     rhat_med=float(np.median(out["rhat_cwc"][sel])),
                     width90_med=float(np.median(
                         2 * out["cwc_half90"][sel])),
                     flag_good=float((out["flag"][sel] == 0).mean()),
                     flag_caution=float((out["flag"][sel] == 1).mean()),
                     flag_uncertain=float((out["flag"][sel] == 2).mean()))
            smoke_rows.append(r)
            if gname in short:
                ref_share = float(frow[f"{short[gname]}_{dstr}_uncertain"])
                share_diffs[f"{short[gname]}_{dstr}"] = dict(
                    bundle=r["flag_uncertain"], exp34_nob11=ref_share,
                    abs_diff=abs(r["flag_uncertain"] - ref_share))
                ref34 = real34[(real34.arm == ARM)
                               & (real34.date.astype(str) == dstr)
                               & (real34.group == gname)]
                if len(ref34):
                    median_diffs[f"{short[gname]}_{dstr}"] = dict(
                        bundle=r["cwc_med"],
                        exp34=float(ref34.iloc[0]["cwc_med"]),
                        abs_diff=abs(r["cwc_med"]
                                     - float(ref34.iloc[0]["cwc_med"])))
        print("smoke", dstr, "rows", len(out["cwc"]), "nan", nan_total,
              "uncertain overall", float(np.mean(out["flag"] == 2)),
              flush=True)
    smoke = pd.DataFrame(smoke_rows)
    smoke.to_csv(EXP / "outputs/smoke_by_group.csv", index=False)

    acceptance = dict(
        separate_process_max_diff_le_1e12=bool(
            sub_check["max_cwc_diff"] <= 1e-12
            and sub_check["max_ccc_diff"] <= 1e-12
            and sub_check["flag_equal"]),
        clean_rmse_diff_le_1e6=bool(
            repro["clean_cwc_rmse"]["abs_diff"] <= 1e-6),
        pooled_cov_diff_le_0p001=bool(
            repro["pooled_cov90"]["abs_diff"] <= 0.001),
        b11_cov_diff_le_0p001=bool(repro["b11_cov90"]["abs_diff"] <= 0.001),
        physical_wet_cov_diff_le_0p001=bool(
            repro["physical_wet_cov90"]["abs_diff"] <= 0.001),
        clean_cov_diff_le_0p001=bool(
            repro["clean_cov90"]["abs_diff"] <= 0.001),
        real_uncertain_share_diffs_le_0p002=bool(
            max(v["abs_diff"] for v in share_diffs.values()) <= 0.002),
        real_median_diffs_le_1e6=bool(
            max(v["abs_diff"] for v in median_diffs.values()) <= 1e-6),
        smoke_no_nan_no_mask=True)
    summary = dict(
        runtime_s=round(time.time() - t0, 1),
        bundle=manifest["bundle"], locked_version=manifest["locked_version"],
        env=manifest["env"], separate_process_check=sub_check,
        reproduction=repro, acceptance=acceptance,
        acceptance_pass=int(sum(acceptance.values())),
        acceptance_total=len(acceptance),
        smoke=dict(dates=DATES, blocks_per_date=int(bh * bw),
                   note="sample dates only; full 96-date product NOT "
                        "produced; all blocks predicted, none masked",
                   uncertain_share_diffs_vs_exp34_nob11=share_diffs,
                   cwc_median_diffs_vs_exp34=median_diffs),
        note="frozen bundle verification only; no retraining/refit; "
             "synthetic + phenology-candidate evidence; no field claim; "
             "candidate values not quotable as crop CWC; no masking")
    json.dump(summary, open(EXP / "outputs/summary.json", "w"), indent=1)
    print(json.dumps(acceptance, indent=1), flush=True)
    make_figure(repro, smoke)
    print("runtime", summary["runtime_s"], "s", flush=True)


def make_figure(repro, smoke):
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
    fa = lambda v, d=1: f"{v:.{d}f}".translate(
        str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫"))
    fig, axes = plt.subplots(1, 2, figsize=(15, 7))

    ax = axes[1]
    items = [("pooled_cov90", "پوشش ادغام‌شده (۱۸ سناریو)"),
             ("clean_cov90", "پوشش پاک"),
             ("physical_wet_cov90", "پوشش خاک خیس فیزیکی"),
             ("b11_cov90", "پوشش حذف باند B11")]
    yy = np.arange(len(items)); h = 0.36
    for i, (key, c, lab) in enumerate([
            ("exp34_nob11", "#8a8d93", "عدد ثبت‌شده آزمایش ۳۴"),
            ("bundle", "#1b7a4d", "باندل منجمد (آزمایش ۳۵)")]):
        vals = np.array([repro[k][key] for k, _ in items]) * 100
        ax.barh(yy + (i - 0.5) * h, vals, h, color=c, label=lab)
        for yv, v in zip(yy + (i - 0.5) * h, vals):
            ax.text(v + 0.6, yv, fa(v) + "٪", va="center", fontsize=9.5)
    ax.set_xlim(0, 112)
    ax.set_yticks(yy)
    ax.set_yticklabels([lab for _, lab in items], fontsize=10)
    ax.set_xlabel("پوشش بازه ۹۰٪ روی تست سنتتیک (٪)")
    ax.set_title("الف) بازتولید عددهای آزمایش ۳۴ با باندل منجمد",
                 loc="right", fontsize=13, fontweight="bold")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14),
              fontsize=9.5, ncol=2); ax.grid(axis="x", alpha=.3)

    ax = axes[0]
    aug = smoke[smoke.date.astype(str) == "20200828"].set_index("group")
    groups = [("sugarcane_farms_ref", "مزارع نیشکر (مرجع)"),
              ("cluster0_bare_bright_candidate", "نامزد خاک لخت روشن"),
              ("cluster5_winter_cereal_like_candidate",
               "نامزد غلات زمستانه‌مانند"),
              ("cluster4_rice_like_flooded_candidate",
               "نامزد برنج‌مانند غرقابی")]
    yy = np.arange(len(groups))
    left = np.zeros(len(groups))
    for col, c, lab in [("flag_good", "#1b7a4d", "خوب (≤۰٫۱۲)"),
                        ("flag_caution", "#e0a100", "احتیاط (≤۰٫۱۸)"),
                        ("flag_uncertain", "#b03a2e", "نامطمئن (>۰٫۱۸)")]:
        vals = np.array([aug.loc[g, col] for g, _ in groups]) * 100
        ax.barh(yy, vals, 0.55, left=left, color=c, label=lab)
        for yv, v, l in zip(yy, vals, left):
            if v >= 4:
                ax.text(l + v / 2, yv, fa(v) + "٪", va="center",
                        ha="center", fontsize=9.5, color="white")
        left += vals
    for yv, (g, _) in zip(yy, groups):
        ax.text(101.5, yv,
                "نامطمئن " + fa(aug.loc[g, "flag_uncertain"] * 100, 2)
                + "٪", va="center", fontsize=9.5, color="#b03a2e")
    ax.set_xlim(0, 122)
    ax.set_yticks(yy)
    ax.set_yticklabels([lab for _, lab in groups], fontsize=10)
    ax.set_xlabel("سهم فلگ عدم‌قطعیت در ۲۸ اوت ۲۰۲۰ (٪ بلوک‌های ۱۰۰ متری)")
    ax.set_title("ب) تست دود: سهم فلگ‌ها روی تاریخ نمونه",
                 loc="right", fontsize=13, fontweight="bold")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14),
              fontsize=9.5, ncol=3); ax.grid(axis="x", alpha=.3)
    fig.suptitle("آزمایش ۳۵: باندل استنتاج منجمد نسخه قفل‌شده "
                 "(بدون ادعای دقت زمینی؛ هیچ ردیفی حذف نشده)",
                 x=0.98, ha="right", fontsize=14.5, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(EXP / "figures/fig1-fa-frozen-bundle.png", dpi=160)
    plt.close(fig)
    print("figure saved", flush=True)


if __name__ == "__main__":
    main()
