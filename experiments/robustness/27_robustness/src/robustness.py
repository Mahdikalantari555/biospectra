#!/usr/bin/env python3
"""Exp27 wave1: edge scenarios, robustness, generalization of PGML Exp25.

Edge suite on held-out v3.1 test spectra (spectral proxies, truth known):
observation corruptions keep targets; subpixel mixing scales canopy targets
area-weighted. Models: PGML v3.1 cfg, Exp22-style plain MLP, LUT_top40,
and PGML v3.2-lite = PGML + targeted edge augmentation copies in training.
Acceptance: clean CWC RMSE within +2% of PGML, edge-mean CWC better.
Synthetic only; no field claim.
"""
import importlib.util, json, sys, time
from pathlib import Path
import numpy as np, pandas as pd

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/robustness/27_robustness"; EXP25 = REPO / "experiments/25_pgml"
EXP20 = REPO / "experiments/20_domain_gap_repair"
spec = importlib.util.spec_from_file_location("mp", EXP25 / "src/model_pgml.py")
mp = importlib.util.module_from_spec(spec); spec.loader.exec_module(mp)
sys.path.insert(0, str(EXP20 / "src"))
from common20 import lut_predict  # noqa: E402

SEED = 20261229
HAZE = np.array([1, .85, .7, .55, .45, .38, .3, .28, .15, .1])
CLOUD = np.array([.55, .56, .56, .55, .55, .54, .53, .53, .45, .35])
SALT = np.array([.48, .50, .52, .53, .54, .55, .55, .55, .48, .42])
RESIDUE = np.array([.10, .13, .17, .20, .23, .26, .30, .30, .34, .30])
ROAD = np.array([.16, .17, .18, .19, .20, .21, .22, .22, .24, .23])
WATER = np.array([.06, .05, .035, .02, .012, .008, .005, .004, .002, .001])
SRF_SHIFT = np.array([1.012, 1.008, 1.005, 0.998, 0.995, 0.997, 1.004,
                      1.006, 0.992, 0.990])

def mix(x, Y, endmember, f):
    """Subpixel mixing; canopy targets area-weighted, leaf targets kept."""
    f = f[:, None]; Y2 = Y.copy()
    Y2[:, [0, 1, 2]] *= (1 - f); Y2[:, 5] = np.clip(Y[:, 5] + f[:, 0], 0, 1)
    return (1 - f) * x + f * endmember, Y2

def edge_suite(x, Y, par, rng):
    n = len(x); u = lambda a, b: rng.uniform(a, b, n)
    S = {}
    S["clean"] = (x, Y)
    S["extreme_dust"] = (x + u(.10, .20)[:, None] * HAZE, Y)
    f = u(.10, .35); S["thin_cloud"] = ((1-f[:,None])*x + f[:,None]*CLOUD, Y)
    S["cloud_shadow"] = (x * u(.55, .80)[:, None]
                         + u(0, .015)[:, None] * HAZE, Y)
    s = u(.5, 1.0)[:, None]
    wet = np.array([.97,.97,.97,.98,.98,.98,.96,.96,.55,.45])
    S["saturated_wet_soil"] = (x * (1 - s * (1 - wet)), Y)
    S["salinity_bright_soil"] = mix(x, Y, SALT, u(.10, .40))
    brown = np.array([1.05,1.08,1.22,1.10,1.02,.98,.88,.88,1.08,1.12])
    S["senescence_brown"] = (x * (1 + u(.5,1.0)[:,None]*(brown-1)), Y)
    S["harvest_residue"] = mix(x, Y, RESIDUE, u(.15, .45))
    geo = np.array([.92,.94,.96,.98,1.0,1.02,1.10,1.10,1.03,1.02])
    S["geometry_extreme"] = (x * (1 + u(.6,1.2)[:,None]*(geo-1)), Y)
    S["srf_s2a_s2b_shift"] = (x * SRF_SHIFT, Y)
    xd = x.copy(); xd[:, 8] = 0.5*(x[:, 7] + x[:, 9])
    S["band_dropout_b11"] = (xd, Y)
    xd = x.copy(); xd[:, 3] = 0.5*(x[:, 2] + x[:, 4])
    S["band_dropout_b5"] = (xd, Y)
    xs = x.copy(); rows = rng.random(n) < .25
    cols = rng.integers(0, 10, n)
    xs[rows, cols[rows]] += rng.choice([-1, 1], rows.sum()) * u(.05, .15)[rows]
    S["noise_spikes"] = (np.clip(xs, 1e-4, None), Y)
    S["road_edge_mix"] = mix(x, Y, ROAD, u(.10, .35))
    S["water_edge_mix"] = mix(x, Y, WATER, u(.10, .35))
    # subset scenarios (distribution / phenology / prior shift)
    lai = Y[:, 2]
    for name, m in [("very_low_lai", lai < 0.3), ("very_high_lai", lai > 3.5),
                    ("phenology_senescence", par.stage.to_numpy() == "senescence"),
                    ("phenology_emergence", par.stage.to_numpy() == "emergence"),
                    ("prior_shift_high_cab", par.Cab.to_numpy() > 70),
                    ("prior_shift_low_cw", par.Cw.to_numpy() < 0.008),
                    ("prior_shift_high_cw", par.Cw.to_numpy() > 0.025)]:
        if m.sum() >= 50:
            S[name] = (x[m], Y[m])
    return S

def edge_augment_copies(x, Y, par, rng, frac=0.35):
    """v3.2-lite targeted copies: random edge transform per sampled row."""
    idx = rng.choice(len(x), int(frac * len(x)), replace=False)
    xs, Ys, ps = x[idx].copy(), Y[idx].copy(), par.iloc[idx]
    suite = edge_suite(xs, Ys, ps, rng)
    keys = [k for k in suite if k != "clean" and len(suite[k][0]) == len(xs)]
    choice = rng.choice(len(keys), len(xs))
    xo, Yo = xs.copy(), Ys.copy()
    for j, k in enumerate(keys):
        m = choice == j
        if m.any():
            xo[m], Yo[m] = suite[k][0][m], suite[k][1][m]
    return xo, Yo

def rmse_bias(pred, truth):
    e = pred - truth
    return float(np.sqrt(np.mean(e**2))), float(np.mean(e))

def main():
    t0 = time.time()
    x, Y, y = mp.load_dataset(EXP25/"outputs/lut_v31.npz",
                              EXP25/"outputs/lut_v31_parameters.csv")
    par = pd.read_csv(EXP25/"outputs/lut_v31_parameters.csv")
    rng = np.random.default_rng(mp.SEED); idx = rng.permutation(len(x))
    fin, te = idx[:51000], idx[51000:]
    te = te[:5000]
    cfgs = {
        "pgml_v31": mp.Cfg(w_aux=1.0, w_cons=0.1, w_range=0.1, aug=0.5,
                           blend=0.25),
        "mlp_exp22": mp.Cfg(w_aux=0.0, w_cons=0.0, w_range=0.0, aug=0.0),
        "pgml_v32lite": mp.Cfg(w_aux=1.0, w_cons=0.1, w_range=0.1, aug=0.5,
                               blend=0.25),
    }
    xa, Ya = edge_augment_copies(x[fin], Y[fin], par.iloc[fin],
                                 np.random.default_rng(SEED))
    train = {"pgml_v31": (x[fin], Y[fin]), "mlp_exp22": (x[fin], Y[fin]),
             "pgml_v32lite": (np.vstack([x[fin], xa]),
                              np.vstack([Y[fin], Ya]))}
    models = {}
    for name, cfg in cfgs.items():
        members = []
        for s in range(4):
            m, secs = mp.train_cfg(cfg, 700+s, *train[name])
            members.append(m); print(name, s, m.n_iter_, secs, flush=True)
        models[name] = members
    suite = edge_suite(x[te], Y[te], par.iloc[te],
                       np.random.default_rng(SEED+1))
    # uncertainty coefficients v3.1 (Exp25 calibration)
    cal = json.load(open(EXP25/"outputs/uncertainty_calibration.json"))
    coef = np.array([cal["targets"]["cwc"]["coef"][k] for k in
                     ["a_sd_lut2","b_dist2","c_ens_sd2","d_disagree2","e_const"]])
    rows = []
    for scen, (xq, Yq) in suite.items():
        lut_p, lut_sd, dist, _, _ = lut_predict(x[fin], y[fin], xq, "shape")
        preds = {}
        for name, members in models.items():
            P = np.stack([m.predict(xq) for m in members])
            preds[name] = (P.mean(0), P.std(0)[:, 0])
        preds["lut"] = (np.column_stack([lut_p[:,2], lut_p[:,3], lut_p[:,4]]),
                        np.zeros(len(xq)))
        for name, (P, esd) in preds.items():
            r = dict(scenario=scen, model=name, n=len(xq))
            for j, t in enumerate(["cwc", "ccc"]):
                r[f"{t}_rmse"], r[f"{t}_bias"] = rmse_bias(P[:, j], Yq[:, j])
            if name.startswith("pgml"):
                Xd = np.column_stack([lut_sd[:,2]**2,
                                      np.maximum(dist-.05,0)**2, esd**2,
                                      (P[:,0]-lut_p[:,2])**2,
                                      np.ones(len(xq))])
                rhat = np.sqrt(np.maximum(Xd @ coef, 0))
                flag = np.where(rhat <= .12, 0, np.where(rhat <= .18, 1, 2))
                err = np.abs(P[:,0] - Yq[:,0])
                r["flag_uncertain_share"] = float(np.mean(flag == 2))
                r["rmse_hat_med"] = float(np.median(rhat))
                for c, lab in enumerate(["good","caution","uncertain"]):
                    m = flag == c
                    r[f"class_{lab}_rmse"] = (float(np.sqrt(np.mean(
                        (P[m,0]-Yq[m,0])**2))) if m.sum() > 20 else np.nan)
                # interval: alpha/beta/gamma from calibration if present
                a = cal["targets"]["cwc"].get("alpha", 0.2)
                b_ = cal["targets"]["cwc"].get("beta", 0.7)
                g = cal["targets"]["cwc"].get("gamma", 2.0)
                # neighbour q05/q95 approx via sd: width term uses sd proxy
                half = a*rhat + b_*lut_sd[:,2] + g*np.maximum(dist-.05,0)
                r["cov90"] = float(np.mean(err <= half))
                r["width90_med"] = float(np.median(2*half))
            rows.append(r)
        print(scen, {k: round(v[0][:,0].mean(),3) for k,v in preds.items()},
              flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(EXP/"outputs/edge_metrics.csv", index=False)
    piv = df.pivot(index="scenario", columns="model", values="cwc_rmse")
    edge = piv.drop(index="clean")
    summary = dict(
        runtime_s=round(time.time()-t0,1),
        clean_cwc={m: float(piv.loc["clean", m]) for m in piv.columns},
        edge_mean_cwc={m: float(edge[m].mean()) for m in piv.columns},
        edge_worst_cwc={m: float(edge[m].max()) for m in piv.columns},
        ranked_failures_pgml=edge["pgml_v31"].sort_values(
            ascending=False).round(3).to_dict(),
        acceptance=dict(
            clean_within_2pct=bool(piv.loc["clean","pgml_v32lite"]
                                   <= 1.02*piv.loc["clean","pgml_v31"]),
            edge_mean_better=bool(edge["pgml_v32lite"].mean()
                                  < edge["pgml_v31"].mean())),
        note="synthetic edge proxies only; no field claim; no masking")
    json.dump(summary, open(EXP/"outputs/summary.json","w"), indent=1)
    print(json.dumps(summary, indent=1))
    make_figure(df)

def make_figure(df):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    fonts = HOME/"workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
    for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
        if (fonts/f).exists():
            font_manager.fontManager.addfont(str(fonts/f))
    plt.rcParams["font.family"] = "Vazirmatn"
    fa = lambda s: s  # Vazirmatn + matplotlib handle shaping; no reshaper
    piv = df.pivot(index="scenario", columns="model", values="cwc_rmse")
    order = piv.drop(index="clean")["pgml_v31"].sort_values().index.tolist()
    labels = {"extreme_dust":"غبار شدید","thin_cloud":"ابر نازک",
      "cloud_shadow":"سایه ابر","saturated_wet_soil":"خاک اشباع خیس",
      "salinity_bright_soil":"خاک شور روشن","senescence_brown":"پیری قهوه‌ای",
      "harvest_residue":"بقایای برداشت","geometry_extreme":"هندسه افراطی",
      "srf_s2a_s2b_shift":"جابه‌جایی SRF","band_dropout_b11":"حذف باند B11",
      "band_dropout_b5":"حذف باند B5","noise_spikes":"جهش نویز",
      "road_edge_mix":"لبه جاده","water_edge_mix":"لبه آب",
      "very_low_lai":"LAI خیلی کم","very_high_lai":"LAI خیلی زیاد",
      "phenology_senescence":"مرحله پیری","phenology_emergence":"مرحله سبز شدن",
      "prior_shift_high_cab":"Cab بالا","prior_shift_low_cw":"Cw کم",
      "prior_shift_high_cw":"Cw زیاد"}
    fig, ax = plt.subplots(figsize=(13, 8))
    yy = np.arange(len(order)); h = 0.2
    for i, (m, c, lab) in enumerate([
            ("pgml_v31","#c65d21","PGML فعلی"), ("pgml_v32lite","#1b7a4d","PGML مقاوم v3.2-lite"),
            ("mlp_exp22","#2a9d8f","MLP قبلی"), ("lut","#6c757d","LUT")]):
        vals = piv.loc[order, m].to_numpy()
        ax.barh(yy + (i-1.5)*h, np.minimum(vals, 0.65), h, color=c,
                label=fa(lab))
        for yv, v in zip(yy + (i-1.5)*h, vals):
            ax.text(min(v, 0.65)+0.004, yv,
                    f"{v:.3f}" if v <= 0.65 else f"{v:.1f} »",
                    va="center", fontsize=8)
    ax.set_xlim(0, 0.78)
    ax.axvline(piv.loc["clean","pgml_v31"], color="#c65d21", ls="--", lw=1)
    ax.set_yticks(yy); ax.set_yticklabels([fa(labels.get(o,o)) for o in order])
    ax.set_xlabel(fa("خطای آب کانوپی CWC در سناریوی لبه (kg/m²)؛ کمتر = بهتر"))
    ax.set_title(fa("سناریوهای لبه: کجا مدل می‌شکند و نسخه مقاوم چقدر بهتر است؟"),
                 fontsize=15, loc="right")
    ax.legend(loc="lower right"); ax.grid(axis="x", alpha=.3)
    fig.tight_layout()
    fig.savefig(EXP/"figures/fig1-fa-edge-scenarios.png", dpi=170)
    plt.close(fig)

if __name__ == "__main__":
    main()
