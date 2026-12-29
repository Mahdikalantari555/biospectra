#!/usr/bin/env python3
"""Exp30 wave2: multi-crop synthetic augmentation proxies on v3.1 spectra.

Question: can documented spectral *proxies* (NOT PROSAIL physics, NOT crop
truth) for flooded background, cereal senescence and wet saturated soil,
added to PGML training, bring the Exp28 rice-like flooded candidate spectra
closer to the training manifold (lower spectral distance / uncertain-flag
share) without hurting clean sugarcane, bare anchors or sugarcane farms?

Models (same total augmentation budget, 35% extra copies over 51k train):
  pgml_v32lite    Exp27 recipe: 35% targeted edge-augmentation copies.
  pgml_v33_multi  half the budget reallocated: 17.5% edge copies +
                  17.5% multi-crop proxy copies (flooded / senescence /
                  wet-soil, equal thirds). Documented reallocation, so the
                  comparison isolates *what* the budget is spent on.
4-seed ensembles, Exp25 PGML config, held-out v3.1 test (5,000) as Exp27.

Proxies (bands B2 B3 B4 B5 B6 B7 B8 B8A B11 B12):
  flooded     mix spectrum with a water endmember (clear / turbid /
              muddy variants, lognormal jitter), fraction f~U(0.05,0.60);
              canopy targets CWC/CCC/LAI area-weighted by (1-f), leaf
              Cw/Cab unchanged, f_soil -> f + (1-f)*f_soil.
  senescence  stronger brown multiplier vector (red up, red-edge up,
              NIR down, SWIR up) with strength s~U(0.3,1.0); documented
              target adjustment: Cab & CCC scaled by (1-0.55 s), Cw & CWC
              by (1-0.30 s), LAI unchanged (total incl. senesced leaves);
              identities CWC=10*Cw*LAI, CCC=0.01*Cab*LAI preserved.
              This is a low-Cab / high-Cbrown-*like* spectral proxy only.
  wet_soil    saturated-soil darkening, strongest in SWIR (B11 x0.42,
              B12 x0.32 at full strength), strength s~U(0.4,1.0) scaled by
              (0.25+0.75*f_soil) since the effect acts on the background;
              targets unchanged (observation/background state).
Eval variants use shifted parameters (algae-green water endmember, a
different brown vector, stronger SWIR darkening) so the synthetic test is
not the exact training transform.

Real protocol reuses Exp28 exactly: 100 m block-median spectra, cluster_map
candidate classes (phenology candidates, NO crop labels; cluster names per
Exp28 FINDING manual correction), dates 2020-03-01/04-05/08-28/10-17.
Per model, spectral distance and neighbour sd come from a shape-distance
LUT over that model's own training set (51k + its augmentation copies);
the common Exp28 reference distance to the full v3.1 LUT is also reported
(it cannot change). Flag: Exp25 expected-RMSE coefficients with the
model's own distance/sd and PGML-vs-own-LUT disagreement (approximation,
not recalibrated). No pixel masking; no field/crop accuracy claim; values
on candidate classes are NOT quotable as rice/wheat CWC without labels.
Hajeb and Landsat untouched. No commit/push by this script.
"""
import importlib.util, json, os, pickle, platform, sys, time
from pathlib import Path

# Sequential training: parallel workers x BLAS threads spin badly under
# the shared-CPU quota; cap BLAS threads before numpy loads (as Exp29).
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "2")

import numpy as np, pandas as pd

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/robustness/30_multicrop_synthetic"
EXP25 = REPO / "experiments/25_pgml"; EXP27 = REPO / "experiments/robustness/27_robustness"
EXP28 = REPO / "experiments/robustness/28_crop_generalization"
EXP20 = REPO / "experiments/20_domain_gap_repair"

def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod

mp = _load("mp", EXP25 / "src/model_pgml.py")
rb = _load("rb", EXP27 / "src/robustness.py")
cg = _load("cg", EXP28 / "src/crop_generalization.py")
sys.path.insert(0, str(EXP20 / "src"))
from common20 import lut_predict  # noqa: E402

SEED = 20261229
# water endmembers (reflectance, 10 bands)
WATER_TRAIN = np.array([
    [.060, .050, .035, .020, .012, .008, .005, .004, .0020, .0010],   # clear
    [.045, .055, .040, .025, .015, .010, .008, .006, .0030, .0015],   # turbid
    [.070, .075, .065, .040, .022, .014, .010, .008, .0040, .0020],   # muddy
])
WATER_EVAL = np.array([.038, .062, .045, .030, .018, .011, .009, .007,
                       .0035, .0018])  # algae-green, held-out variant
BROWN_TRAIN = np.array([1.08, 1.12, 1.35, 1.18, 1.05, 0.97, 0.82, 0.82,
                        1.15, 1.22])
BROWN_EVAL = np.array([1.05, 1.10, 1.30, 1.22, 1.08, 0.99, 0.85, 0.85,
                       1.12, 1.18])
WET_TRAIN = np.array([.88, .88, .88, .90, .90, .90, .88, .88, .42, .32])
WET_EVAL = np.array([.86, .86, .86, .89, .89, .89, .86, .86, .36, .27])

# Y cols: cwc, ccc, lai, cw, cab, f_soil
def flooded(x, Y, rng, variant="train"):
    n = len(x)
    if variant == "train":
        f = rng.uniform(.05, .60, n)
        end = WATER_TRAIN[rng.integers(0, len(WATER_TRAIN), n)]
    else:
        f = rng.uniform(.10, .65, n)
        end = np.tile(WATER_EVAL, (n, 1))
    end = end * np.exp(rng.normal(0, .15, end.shape))
    Y2 = Y.copy(); Y2[:, [0, 1, 2]] *= (1 - f)[:, None]
    Y2[:, 5] = np.clip(f + (1 - f) * np.nan_to_num(Y[:, 5]), 0, 1)
    return np.clip((1 - f)[:, None] * x + f[:, None] * end, 1e-4, None), Y2

def senescence(x, Y, rng, variant="train"):
    n = len(x)
    s = rng.uniform(.3, 1.0, n) if variant == "train" \
        else rng.uniform(.4, 1.1, n)
    vec = BROWN_TRAIN if variant == "train" else BROWN_EVAL
    mult = 1 + s[:, None] * (vec - 1)
    Y2 = Y.copy()
    cab_f = 1 - .55 * np.minimum(s, 1.0); cw_f = 1 - .30 * np.minimum(s, 1.0)
    Y2[:, 1] *= cab_f; Y2[:, 4] *= cab_f      # CCC, Cab
    Y2[:, 0] *= cw_f; Y2[:, 3] *= cw_f        # CWC, Cw ; LAI unchanged
    return np.clip(x * mult, 1e-4, None), Y2

def wet_soil(x, Y, rng, variant="train"):
    n = len(x)
    s = rng.uniform(.4, 1.0, n) if variant == "train" \
        else rng.uniform(.6, 1.1, n)
    vec = WET_TRAIN if variant == "train" else WET_EVAL
    fsoil = np.clip(np.nan_to_num(Y[:, 5], nan=.2), 0, 1)
    s_eff = np.minimum(s * (.25 + .75 * fsoil), 1.0)
    mult = 1 - s_eff[:, None] * (1 - vec)
    return np.clip(x * mult, 1e-4, None), Y.copy()

PROXIES = {"flooded": flooded, "senescence": senescence, "wet_soil": wet_soil}

def multicrop_copies(x, Y, rng, n_total):
    """Equal thirds per proxy; source rows prefer vegetated spectra."""
    per = n_total // 3
    elig = {
        "flooded": np.where(Y[:, 2] > 0.3)[0],
        "senescence": np.where((Y[:, 2] > 0.5) & (Y[:, 4] > 25))[0],
        "wet_soil": np.arange(len(x)),
    }
    xs, Ys, manifest = [], [], []
    for name, fn in PROXIES.items():
        idx = rng.choice(elig[name], per, replace=False)
        xo, Yo = fn(x[idx].copy(), Y[idx].copy(), rng, "train")
        xs.append(xo); Ys.append(Yo)
        manifest.append(dict(proxy=name, n=per, source_pool=int(len(elig[name]))))
    return np.vstack(xs), np.vstack(Ys), manifest

def y_ref(Y):
    """Y [cwc,ccc,lai,cw,cab,fsoil] -> LUT y [Cw,Cab,CWC,CCC,LAI]."""
    return Y[:, [3, 4, 0, 1, 2]]

def rmse_bias(pred, truth):
    e = pred - truth
    return float(np.sqrt(np.mean(e ** 2))), float(np.mean(e))

GROUP_NAMES = {0: "bare_bright_candidate", 1: "perennial_or_sugarcane_like_outside",
               2: "low_cover_candidate", 3: "double_crop_candidate",
               4: "rice_like_flooded_candidate", 5: "winter_cereal_like_candidate",
               6: "summer_crop_candidate"}

def main():
    t0 = time.time()
    x, Y, y = mp.load_dataset(EXP25 / "outputs/lut_v31.npz",
                              EXP25 / "outputs/lut_v31_parameters.csv")
    par = pd.read_csv(EXP25 / "outputs/lut_v31_parameters.csv")
    rng = np.random.default_rng(mp.SEED); idx = rng.permutation(len(x))
    fin, te = idx[:51000], idx[51000:][:5000]   # same split as Exp27
    cfg = mp.Cfg(w_aux=1.0, w_cons=0.1, w_range=0.1, aug=0.5, blend=0.25)

    n_aug = int(.35 * len(fin))
    xa32, Ya32 = rb.edge_augment_copies(x[fin], Y[fin], par.iloc[fin],
                                        np.random.default_rng(SEED), frac=.35)
    xa_edge, Ya_edge = rb.edge_augment_copies(
        x[fin], Y[fin], par.iloc[fin], np.random.default_rng(SEED), frac=.175)
    xm, Ym, manifest = multicrop_copies(x[fin], Y[fin],
                                        np.random.default_rng(SEED + 7),
                                        n_aug - len(xa_edge))
    train = {
        "pgml_v32lite": (np.vstack([x[fin], xa32]), np.vstack([Y[fin], Ya32])),
        "pgml_v33_multi": (np.vstack([x[fin], xa_edge, xm]),
                           np.vstack([Y[fin], Ya_edge, Ym])),
    }
    assert len(train["pgml_v32lite"][0]) == len(train["pgml_v33_multi"][0])
    pd.DataFrame(manifest + [dict(proxy="edge_v32lite", n=len(xa32),
                                  source_pool=len(fin)),
                             dict(proxy="edge_v33", n=len(xa_edge),
                                  source_pool=len(fin))]) \
        .to_csv(EXP / "outputs/augmentation_manifest.csv", index=False)
    print("train sizes", {k: len(v[0]) for k, v in train.items()}, flush=True)

    # Member states cached (as Exp29) so an interrupted run never retrains.
    cache_path = EXP / "outputs/member_cache.pkl"
    cache = pickle.load(open(cache_path, "rb")) if cache_path.exists() else {}
    models = {}
    for name, (xtr, Ytr) in train.items():
        members = []
        for s in range(4):
            seed = 700 + s
            if (name, seed) not in cache:
                m, secs = mp.train_cfg(cfg, seed, xtr, Ytr)
                state = dict(W=m.W, b=m.b, fmu=m.fmu, fsd=m.fsd, ym=m.ym,
                             ys=m.ys, ys_phys=m.ys_phys,
                             n_iter=int(m.n_iter_))
                cache[(name, seed)] = (secs, state)
                pickle.dump(cache, open(cache_path, "wb"))
            secs, state = cache[(name, seed)]
            m = mp.PGML(cfg, seed)
            for k, v in state.items():
                setattr(m, k, v)
            members.append(m)
            print(name, s, m.n_iter, secs, flush=True)
        models[name] = members

    def ens_pred(name, xq):
        P = np.stack([m.predict(xq) for m in models[name]])
        return P.mean(0), P.std(0)[:, 0]

    # ---- synthetic held-out ----
    erng = np.random.default_rng(SEED + 11)
    scen = {"clean": (x[te], Y[te])}
    for name, fn in PROXIES.items():
        scen[f"{name}_proxy"] = fn(x[te].copy(), Y[te].copy(), erng, "eval")
    edge = rb.edge_suite(x[te], Y[te], par.iloc[te],
                         np.random.default_rng(SEED + 1))
    for k in ["noise_spikes", "thin_cloud", "extreme_dust",
              "saturated_wet_soil", "senescence_brown", "water_edge_mix"]:
        scen[f"edge_{k}"] = edge[k]
    rows = []
    for sname, (xq, Yq) in scen.items():
        lut_p, _, dist, _, _ = lut_predict(x[fin], y[fin], xq, "shape")
        preds = {name: ens_pred(name, xq) for name in models}
        preds["lut_v31"] = (np.column_stack([lut_p[:, 2], lut_p[:, 3]]),
                            np.zeros(len(xq)))
        for name, (P, esd) in preds.items():
            r = dict(scenario=sname, model=name, n=len(xq),
                     dist_v31_med=float(np.median(dist)),
                     ens_sd_cwc_med=float(np.median(esd)))
            for j, t in enumerate(["cwc", "ccc"]):
                r[f"{t}_rmse"], r[f"{t}_bias"] = rmse_bias(P[:, j], Yq[:, j])
            rows.append(r)
        print(sname, {k: round(rows[-3 + i]["cwc_rmse"], 3)
                      for i, k in enumerate(preds)}, flush=True)
    syn = pd.DataFrame(rows)
    syn.to_csv(EXP / "outputs/synthetic_metrics.csv", index=False)

    # ---- real candidate protocol (Exp28 reuse) ----
    cal = json.load(open(EXP25 / "outputs/uncertainty_calibration.json"))
    coef = cal["targets"]["cwc"]["coef"]
    cmap = np.load(EXP28 / "outputs/cluster_map.npz")
    labels, farm = cmap["labels"], cmap["farm"]
    bh, bw = labels.shape
    ds = cg.scene_dirs()
    rrows = []
    for d in ["20200301", "20200405", "20200828", "20201017"]:
        xs, scl, _, _ = cg.read_scene(ds[d])
        assert xs.shape[0] // 5 == bh and xs.shape[1] // 5 == bw, xs.shape
        xb = xs[:bh * 5, :bw * 5].reshape(bh, 5, bw, 5, 10)
        xbm = np.nanmedian(xb, axis=(1, 3)).reshape(-1, 10)
        xbm = np.nan_to_num(xbm, nan=0.0)
        _, _, dist_v31, _, _ = lut_predict(x, y, xbm, "shape")  # Exp28 ref
        groups = [("sugarcane_farms_ref", farm.ravel())] + \
                 [(f"cluster{k}_{GROUP_NAMES[k]}", labels.ravel() == k)
                  for k in range(7)]
        for name, (xtr, Ytr) in train.items():
            P, esd = ens_pred(name, xbm)
            lut_p, lut_sd, dist, _, _ = lut_predict(xtr, y_ref(Ytr), xbm,
                                                    "shape")
            rhat = np.sqrt(np.maximum(
                coef["a_sd_lut2"] * lut_sd[:, 2] ** 2
                + coef["b_dist2"] * np.maximum(dist - .05, 0) ** 2
                + coef["d_disagree2"] * (P[:, 0] - lut_p[:, 2]) ** 2
                + coef["e_const"], 0))
            flag = np.where(rhat <= .12, 0, np.where(rhat <= .18, 1, 2))
            for gname, sel in groups:
                if sel.sum() < 20:
                    continue
                rrows.append(dict(
                    date=d, group=gname, model=name, n=int(sel.sum()),
                    cwc_med=float(np.median(P[sel, 0])),
                    ccc_med=float(np.median(P[sel, 1])),
                    lut_cwc_med=float(np.median(lut_p[sel, 2])),
                    dist_med=float(np.median(dist[sel])),
                    dist_v31_med=float(np.median(dist_v31[sel])),
                    sd_med=float(np.median(lut_sd[sel, 2])),
                    ens_sd_med=float(np.median(esd[sel])),
                    rmse_hat_med=float(np.median(rhat[sel])),
                    flag_good=float((flag[sel] == 0).mean()),
                    flag_caution=float((flag[sel] == 1).mean()),
                    flag_uncertain=float((flag[sel] == 2).mean())))
        print("real", d, flush=True)
    real = pd.DataFrame(rrows)
    real.to_csv(EXP / "outputs/real_candidate_metrics.csv", index=False)

    piv = syn.pivot(index="scenario", columns="model", values="cwc_rmse")
    def real_row(date, group, model):
        r = real[(real.date == date) & (real.group == group)
                 & (real.model == model)]
        return r.iloc[0].to_dict() if len(r) else {}
    rice32 = real_row("20200828", "cluster4_rice_like_flooded_candidate",
                      "pgml_v32lite")
    rice33 = real_row("20200828", "cluster4_rice_like_flooded_candidate",
                      "pgml_v33_multi")
    summary = dict(
        runtime_s=round(time.time() - t0, 1),
        python=platform.python_version(),
        versions=dict(numpy=np.__version__, pandas=pd.__version__),
        n_train={k: int(len(v[0])) for k, v in train.items()},
        n_aug_budget=int(n_aug), seeds=[700, 701, 702, 703],
        clean_cwc={m: float(piv.loc["clean", m]) for m in piv.columns},
        proxy_cwc={s: {m: float(piv.loc[s, m]) for m in piv.columns}
                   for s in ["flooded_proxy", "senescence_proxy",
                             "wet_soil_proxy"]},
        acceptance=dict(
            clean_within_2pct=bool(piv.loc["clean", "pgml_v33_multi"]
                                   <= 1.02 * piv.loc["clean", "pgml_v32lite"]),
            flooded_better=bool(piv.loc["flooded_proxy", "pgml_v33_multi"]
                                < piv.loc["flooded_proxy", "pgml_v32lite"]),
            rice_dist_drops=bool(rice33["dist_med"] < rice32["dist_med"]),
            rice_uncertain_drops=bool(rice33["flag_uncertain"]
                                      < rice32["flag_uncertain"])),
        rice_like_20200828=dict(v32lite=rice32, v33_multi=rice33),
        note="proxies only, not PROSAIL physics or crop truth; candidate "
             "classes are phenology candidates without labels; values not "
             "quotable as rice/wheat CWC; no field claim; no masking")
    json.dump(summary, open(EXP / "outputs/summary.json", "w"), indent=1,
              default=float)
    print(json.dumps({k: summary[k] for k in
                      ["runtime_s", "clean_cwc", "proxy_cwc", "acceptance"]},
                     indent=1))
    make_figure(syn, real)

def make_figure(syn, real):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    import arabic_reshaper
    from bidi.algorithm import get_display
    fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
    for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
        if (fonts / f).exists():
            font_manager.fontManager.addfont(str(fonts / f))
    plt.rcParams["font.family"] = "Vazirmatn"
    # matplotlib here shapes RTL natively (raqm); reshaper+bidi on top
    # double-reverses the text (verified vs Exp29 figure, wave 2).
    fa = lambda s: s
    piv = syn.pivot(index="scenario", columns="model", values="cwc_rmse")
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    scen = ["clean", "flooded_proxy", "senescence_proxy", "wet_soil_proxy"]
    labs = ["نیشکر تمیز", "غرقابی (پروکسی)", "پیرشدن غلات (پروکسی)",
            "خاک خیس اشباع (پروکسی)"]
    xx = np.arange(len(scen)); w = .36
    for i, (m, c, lab) in enumerate([
            ("pgml_v32lite", "#c65d21", "v3.2-lite (فقط لبه)"),
            ("pgml_v33_multi", "#1b7a4d", "v3.3 چندمحصولی")]):
        vals = piv.loc[scen, m].to_numpy()
        axes[0].bar(xx + (i - .5) * w, vals, w, color=c, label=fa(lab))
        for xv, v in zip(xx + (i - .5) * w, vals):
            axes[0].text(xv, v + .004, f"{v:.3f}", ha="center", fontsize=9)
    axes[0].set_xticks(xx); axes[0].set_xticklabels([fa(s) for s in labs],
                                                    fontsize=10)
    axes[0].set_ylabel(fa("خطای CWC سنتتیک (kg/m²)؛ کمتر = بهتر"))
    axes[0].set_title(fa("الف) آزمون سنتتیک نگه‌داشته‌شده"), loc="right")
    axes[0].legend(); axes[0].grid(axis="y", alpha=.3)
    axes[0].set_ylim(0, max(piv.loc[scen].max().max() * 1.18, .2))
    picks = [("20200828", "cluster4_rice_like_flooded_candidate",
              "برنج‌مانند غرقابی\n۲۸ اوت"),
             ("20200828", "cluster3_double_crop_candidate",
              "دوکشته نامزد\n۲۸ اوت"),
             ("20200405", "cluster5_winter_cereal_like_candidate",
              "غلات زمستانه نامزد\n۵ آوریل"),
             ("20200828", "sugarcane_farms_ref", "مزارع نیشکر\n۲۸ اوت"),
             ("20200828", "cluster0_bare_bright_candidate",
              "خاک لخت\n۲۸ اوت")]
    xx = np.arange(len(picks))
    for i, (m, c, lab) in enumerate([
            ("pgml_v32lite", "#c65d21", "v3.2-lite"),
            ("pgml_v33_multi", "#1b7a4d", "v3.3 چندمحصولی")]):
        vals = []
        for d, g, _ in picks:
            r = real[(real.date == d) & (real.group == g) & (real.model == m)]
            vals.append(float(r.flag_uncertain.iloc[0]) * 100)
        axes[1].bar(xx + (i - .5) * w, vals, w, color=c, label=fa(lab))
        for xv, v in zip(xx + (i - .5) * w, vals):
            axes[1].text(xv, v + 1.2, f"{v:.0f}٪", ha="center", fontsize=9)
    axes[1].set_xticks(xx)
    axes[1].set_xticklabels([fa(p[2]) for p in picks], fontsize=9)
    axes[1].set_ylabel(fa("سهم پرچم «نامطمئن» (٪)"))
    axes[1].set_title(fa("ب) کلاس‌های نامزد واقعی (بدون برچسب محصول)"),
                      loc="right")
    axes[1].legend(); axes[1].grid(axis="y", alpha=.3)
    axes[1].set_ylim(0, 105)
    fig.suptitle(fa("تقویت چندمحصولی v3.3: پروکسی‌های غرقابی/پیرشدن/خاک خیس "
                    "در برابر v3.2-lite (بودجه تقویت یکسان)"), fontsize=14)
    fig.tight_layout()
    fig.savefig(EXP / "figures/fig1-fa-multicrop.png", dpi=170)
    plt.close(fig)

if __name__ == "__main__":
    main()
