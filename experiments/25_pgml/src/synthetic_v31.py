#!/usr/bin/env python3
"""Exp25 stream 1: synthetic v3.1 for the PGML final architecture.

Fixes two Exp21 v3 defects, nothing else redesigned:
(a) negative f_trash in 5.2% of rows (cap 0.85-f_soil went negative when
    f_soil>0.85). Fractions are now capped sequentially, all >=0,
    sum<=0.90, f_green>=0.10 (unit-tested invariant).
(b) summer NIR too dark (B8 neighbour-reconstruction bias +0.035).
    Physical brightening levers only, chosen by a small paired ablation
    on spectral realism (summer band bias, NDVI distribution, neighbour
    distance), never by SL2P or retrieval means:
      N      leaf structure parameter up (NIR plateau reflectance rises)
      lidfa  more horizontal leaves (brighter nadir NIR)
      stem   stem/sheath endmember fraction (bright NIR/SWIR, weak red
             absorption; proxy endmember from real senescent spectra
             NIR/SWIR-brightened, documented as proxy)
      hspot  smaller hotspot (row clumping effective parameter)
      shadow halved row-shadow scaling (observation-model lever)
    `--ablate` runs the grid; the chosen combination is then hard-coded
    in CHOSEN below with the ablation table saved to outputs/.

Kept from v3: phenology-correlated parameters, wet soil, residue,
shadow, dust in training (MLP vaccine finding 2026-12-28), real
geometry/platform/SRF, 20% flat-coverage arm, identical targets
CWC=10*Cw*LAI kg/m2, CCC=0.01*Cab*LAI g/m2 area-weighted by f_green.
No field accuracy claimed; SL2P comparison only. Hajeb/Landsat untouched.
"""
import argparse, importlib.util, json, sys, time, platform
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm, matplotlib.pyplot as plt

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/25_pgml"; OUT = EXP / "outputs"; FIG = EXP / "figures"
EXP20 = REPO / "experiments/20_domain_gap_repair"
EXP21 = REPO / "experiments/21_synthetic_v3"
spec = importlib.util.spec_from_file_location(
    "synthetic_v3", EXP21 / "src/synthetic_v3.py")
v3 = importlib.util.module_from_spec(spec)
sys.modules["synthetic_v3"] = v3  # picklable for multiprocessing Pool
spec.loader.exec_module(v3)
sys.path.insert(0, str(EXP20 / "src"))
from common20 import BANDS, load_real, lut_predict, evaluate

SEED = 20261229; N = 60000
# Chosen by --ablate grid (see outputs/lut_v31_ablation.csv); filled after run.
# Ablation (12k paired, outputs/lut_v31_ablation.csv): lidfa is the big
# lever, N helps, stem alone hurts NDVI KS but in combination restores it;
# hspot/shadow levers negligible. Chosen = N+lidfa+stem: summer resid B8
# 0.057->0.013, NDVI KS 0.098->0.105, dist 0.062->0.057.
CHOSEN = dict(n_shift=0.35, lidfa_shift=-12.0, stem=True, hspot_scale=1.0,
              shadow_scale=1.0)

def apply_levers(df, cfg):
    df = df.copy()
    if cfg["n_shift"]:
        df["N"] = np.clip(df["N"] + cfg["n_shift"], 1.05, 2.6)
    if cfg["lidfa_shift"]:
        df["lidfa"] = np.clip(df["lidfa"] + cfg["lidfa_shift"], 35, 85)
    if cfg["hspot_scale"] != 1.0:
        df["hspot"] = df["hspot"] * cfg["hspot_scale"]
    return df

def sample_fractions(df, rng, stem=False):
    """All fractions >=0, sum<=0.90, f_green>=0.10 by construction."""
    n = len(df); lai = df.LAI.to_numpy(); stage = df.stage.to_numpy()
    f_mean = np.clip(0.72 * np.exp(-0.55 * lai) + 0.16, 0.12, 0.85)
    f_soil = np.minimum(rng.beta(f_mean * 6.0, (1 - f_mean) * 6.0), 0.80)
    f_trash = np.where(np.isin(stage, ["bare", "senescence"]),
                       rng.beta(2.0, 5.0, n) * 0.6, rng.beta(1.2, 8.0, n) * 0.4)
    f_trash = np.minimum(f_trash, np.maximum(0.0, 0.85 - f_soil))
    if stem:
        # stem/sheath visible fraction grows with canopy development
        f_stem = np.where(np.isin(stage, ["growth", "peak"]),
                          rng.beta(1.5, 8.0, n) * 0.55, rng.beta(1.0, 12.0, n) * 0.3)
        f_stem = np.minimum(f_stem, np.maximum(0.0, 0.90 - f_soil - f_trash))
    else:
        f_stem = np.zeros(n)
    f_green = 1.0 - f_soil - f_trash - f_stem
    assert (f_soil >= 0).all() and (f_trash >= 0).all() and (f_stem >= 0).all()
    assert (f_green >= 0.10 - 1e-9).all(), f_green.min()
    return f_soil, f_trash, f_stem, f_green

# Stem/sheath proxy endmember: real senescent/trash spectra are the closest
# observed bright, low-chlorophyll surface; stems are brighter in NIR/SWIR
# and less red-absorbing than trash, applied as a documented spectral lift.
STEM_LIFT = np.array([1.05, 1.05, 1.10, 1.15, 1.25, 1.30, 1.35, 1.35, 1.25, 1.20])

def observe31(x, df, rng, soil_pool, trash_pool, cfg):
    n = len(x); x = x.copy(); y = v3.targets(df)
    f_soil, f_trash, f_stem, f_green = sample_fractions(df, rng, cfg["stem"])
    soil = soil_pool[rng.integers(0, len(soil_pool), n)].copy()
    wet = rng.random(n) < 0.40
    soil[wet] *= v3.WET_FACTOR
    trash = trash_pool[rng.integers(0, len(trash_pool), n)]
    stem = np.clip(trash_pool[rng.integers(0, len(trash_pool), n)] * STEM_LIFT,
                   None, 0.85)
    x = (f_green[:, None] * x + f_soil[:, None] * soil
         + f_trash[:, None] * trash + f_stem[:, None] * stem)
    lai = df.LAI.to_numpy()
    shadow = 1 - cfg["shadow_scale"] * rng.uniform(0, 0.22, n) \
        * np.clip((df.tts.to_numpy() - 25) / 35, 0, 1) * np.clip(lai / 4, 0.2, 1)
    x = x * shadow[:, None]
    amp = rng.uniform(0, 0.015, n)
    dust = rng.random(n) < 0.05
    amp[dust] = rng.uniform(0.04, 0.13, dust.sum())
    x = x + amp[:, None] * v3.HAZE_DECAY[None, :]
    x = x * np.exp(rng.normal(0, 0.01, x.shape)) + rng.normal(0, v3.SIGMA, x.shape)
    y[:, 2] *= f_green; y[:, 3] *= f_green; y[:, 4] *= f_green
    return np.clip(x, 0.001, None), y, dict(
        f_soil=f_soil, f_trash=f_trash, f_stem=f_stem, f_green=f_green, dust=dust)

def pools(X, m):
    nd = v3.ndvi(X); month = pd.to_datetime(m.date).dt.month.to_numpy()
    return X[nd < 0.12], X[(nd > 0.12) & (nd < 0.38)
                           & np.isin(month, [10, 11, 12, 1, 2, 3])]

def realism_metrics(x_syn, df_syn, X, m):
    """Spectral realism only: NDVI KS, summer band-mean bias (syn-real),
    neighbour-reconstruction residual bias on real summer spectra."""
    month_r = pd.to_datetime(m.date).dt.month.to_numpy()
    summer_r = np.isin(month_r, [7, 8, 9]); summer_s = np.isin(df_syn.month, [7, 8, 9])
    ks = float(stats.ks_2samp(v3.ndvi(X), v3.ndvi(x_syn)).statistic)
    band_bias = x_syn[summer_s].mean(0) - X[summer_r].mean(0)
    # reconstruction of real summer spectra from this synthetic set
    y_dummy = np.zeros((len(x_syn), 5))
    p, sd, dist, idx, d = lut_predict(x_syn, y_dummy, X[summer_r], "shape")
    w = 1 / (d + 1e-6); w /= w.sum(1, keepdims=True)
    recon = np.einsum("ij,ijk->ik", w, x_syn[idx])
    resid = X[summer_r] - recon
    return dict(ndvi_ks=ks, dist_med_summer=float(np.median(dist)),
                summer_ndvi_syn=float(np.median(v3.ndvi(x_syn)[summer_s])),
                summer_ndvi_real=float(np.median(v3.ndvi(X)[summer_r])),
                **{f"bias_{b}": float(band_bias[k]) for k, b in enumerate(BANDS)},
                **{f"resid_{b}": float(resid[:, k].mean()) for k, b in enumerate(BANDS)},
                resid_rmse_b8=float(np.sqrt((resid[:, 6] ** 2).mean())))

ARMS = {
    "base_v3fix": dict(n_shift=0.0, lidfa_shift=0.0, stem=False,
                       hspot_scale=1.0, shadow_scale=1.0),
    "N+0.35": dict(n_shift=0.35, lidfa_shift=0.0, stem=False,
                   hspot_scale=1.0, shadow_scale=1.0),
    "lidfa-12": dict(n_shift=0.0, lidfa_shift=-12.0, stem=False,
                     hspot_scale=1.0, shadow_scale=1.0),
    "stem": dict(n_shift=0.0, lidfa_shift=0.0, stem=True,
                 hspot_scale=1.0, shadow_scale=1.0),
    "hspot*0.5": dict(n_shift=0.0, lidfa_shift=0.0, stem=False,
                      hspot_scale=0.5, shadow_scale=1.0),
    "shadow*0.5": dict(n_shift=0.0, lidfa_shift=0.0, stem=False,
                       hspot_scale=1.0, shadow_scale=0.5),
    "N+lidfa": dict(n_shift=0.35, lidfa_shift=-12.0, stem=False,
                    hspot_scale=1.0, shadow_scale=1.0),
    "N+lidfa+stem": dict(n_shift=0.35, lidfa_shift=-12.0, stem=True,
                         hspot_scale=1.0, shadow_scale=1.0),
    "N+lidfa+stem+shadow": dict(n_shift=0.35, lidfa_shift=-12.0, stem=True,
                                hspot_scale=1.0, shadow_scale=0.5),
    "mild_N+lidfa+stem": dict(n_shift=0.20, lidfa_shift=-7.0, stem=True,
                              hspot_scale=1.0, shadow_scale=1.0),
}

def ablate(n=12000):
    t0 = time.time(); OUT.mkdir(parents=True, exist_ok=True)
    m = load_real(); X = m[BANDS].to_numpy(float)
    soil_pool, trash_pool = pools(X, m); scenes = v3.load_scenes()
    df0 = v3.sample_v3(n, np.random.default_rng(SEED + 1), scenes)
    rows = []
    with Pool(4, initializer=v3._init) as pool:
        for name, cfg in ARMS.items():
            df = apply_levers(df0, cfg)
            x_pure = v3.simulate(df, pool)
            x, y, frac = observe31(x_pure, df, np.random.default_rng(SEED + 2),
                                   soil_pool, trash_pool, cfg)
            r = realism_metrics(x, df, X, m); r["arm"] = name
            r["neg_frac"] = float(min(frac["f_soil"].min(), frac["f_trash"].min(),
                                      frac["f_stem"].min()))
            rows.append(r)
            print(name, {k: round(v, 3) for k, v in r.items()
                         if isinstance(v, float)}, flush=True)
    tab = pd.DataFrame(rows).set_index("arm")
    tab.to_csv(OUT / "lut_v31_ablation.csv")
    print(tab[["ndvi_ks", "dist_med_summer", "resid_B8", "resid_B8A",
               "resid_B4", "resid_B11", "bias_B8"]].round(3).to_string())
    print("ablation", round(time.time() - t0, 1), "s")
    return tab

def build(n=N, cfg=None):
    cfg = cfg or CHOSEN; t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)
    m = load_real(); X = m[BANDS].to_numpy(float)
    soil_pool, trash_pool = pools(X, m); scenes = v3.load_scenes()
    with Pool(4, initializer=v3._init) as pool:
        df = apply_levers(v3.sample_v3(n, np.random.default_rng(SEED + 1), scenes), cfg)
        x_pure = v3.simulate(df, pool)
        x, y, frac = observe31(x_pure, df, np.random.default_rng(SEED + 2),
                               soil_pool, trash_pool, cfg)
        # held-out truths: v3.1 clean, v3.1 mixed/stress, v2-style
        df_t = apply_levers(v3.sample_v3(3000, np.random.default_rng(SEED + 10), scenes), cfg)
        x_t, y_t, _ = observe31(v3.simulate(df_t, pool), df_t,
                                np.random.default_rng(SEED + 11),
                                soil_pool, trash_pool, cfg)
        rng = np.random.default_rng(SEED + 12)
        x_stress = x_t * np.exp(rng.normal(0, 0.04, x_t.shape)) \
            + rng.uniform(0, 0.08, (3000, 1)) * v3.HAZE_DECAY \
            + rng.normal(0, 0.008, x_t.shape)
    np.savez_compressed(OUT / "lut_v31.npz", x=x, y=y,
                        cols=np.array(["Cw", "Cab", "CWC_green", "CCC", "LAI"]),
                        bands=np.array(BANDS))
    par = df.copy()
    for k, v in frac.items():
        par[k] = v
    par.to_csv(OUT / "lut_v31_parameters.csv", index=False)
    # ---- validation vs v3 and v2-final ----
    z3 = np.load(EXP21 / "outputs/lut_v3.npz"); z2 = np.load(EXP20 / "outputs/lut_final_mix.npz")
    arms = {"v2_final": (z2["x"], z2["y"]), "v3": (z3["x"], z3["y"]), "v31": (x, y)}
    proto, realism_rows, guard_rows = {}, {}, []
    for name, (xl, yl) in arms.items():
        p, sd, dist, _, _ = lut_predict(xl, yl, X, "shape")
        proto[name] = evaluate(m, p, dist)
        proto[name]["sd_cwc_median"] = float(np.median(sd[:, 2]))
        df_syn = df if name == "v31" else pd.DataFrame(
            dict(month=np.tile(np.arange(1, 13), len(xl) // 12 + 1)[:len(xl)]))
        if name == "v3":
            df_syn = pd.read_csv(EXP21 / "outputs/lut_v3_parameters.csv",
                                 usecols=["month"])
        realism_rows[name] = realism_metrics(xl, df_syn, X, m) if name != "v2_final" \
            else dict(ndvi_ks=float(stats.ks_2samp(v3.ndvi(X), v3.ndvi(xl)).statistic))
        for tname, (xt, yt) in [("truth_v31_clean", (x_t, y_t)),
                                ("truth_v31_stress", (x_stress, y_t))]:
            pp, _, _, _, _ = lut_predict(xl, yl, xt, "shape")
            for j, tgt in [(2, "CWC"), (3, "CCC"), (4, "LAI")]:
                err = pp[:, j] - yt[:, j]
                guard_rows.append(dict(arm=name, truth=tname, target=tgt,
                    rmse=float(np.sqrt((err ** 2).mean())), bias=float(err.mean())))
        print(name, {k: round(v, 3) for k, v in proto[name].items()
                     if isinstance(v, float)}, flush=True)
    guards = pd.DataFrame(guard_rows); guards.to_csv(OUT / "lut_v31_guards.csv", index=False)
    pd.DataFrame(realism_rows).T.to_csv(OUT / "lut_v31_realism.csv")
    summary = dict(seed=SEED, n=n, chosen=cfg, runtime_s=round(time.time() - t0, 1),
        env=dict(python=platform.python_version(), numpy=np.__version__,
                 scipy=__import__("scipy").__version__, pandas=pd.__version__,
                 prosail="2.0.5", interpreter=sys.executable),
        fractions=dict(neg_share=float(((par.f_soil < 0) | (par.f_trash < 0)
                                        | (par.f_stem < 0)).mean()),
                       f_green_min=float(par.f_green.min()),
                       f_soil_mean=float(par.f_soil.mean()),
                       f_trash_mean=float(par.f_trash.mean()),
                       f_stem_mean=float(par.f_stem.mean()),
                       dust_share=float(par.dust.mean())),
        realism=realism_rows, protocol=proto,
        note="Synthetic realism/calibration only; no field accuracy. SL2P comparison only.")
    json.dump(summary, open(OUT / "lut_v31_summary.json", "w"), indent=1,
              ensure_ascii=False, default=float)
    make_figures(x, df, X, m, proto, realism_rows)
    print("done", round(time.time() - t0, 1), "s", flush=True)
    return summary

def make_figures(x, df, X, m, proto, realism_rows):
    fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
    for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
        fm.fontManager.addfont(str(fonts / f))
    plt.rcParams["font.family"] = "Vazirmatn"; plt.rcParams["axes.unicode_minus"] = False
    def num(v, d=3):
        return f"{v:.{d}f}".translate(str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-"))
    # fig1: summer reconstruction residual bias per band, v3 vs v3.1
    fig, ax = plt.subplots(figsize=(11, 5.6))
    for name, col, lab in [("v3", "#8a8d93", "نسخه ۳"), ("v31", "#146c43", "نسخه ۳٫۱")]:
        vals = [realism_rows[name][f"resid_{b}"] for b in BANDS]
        ax.plot(BANDS, vals, "o-", color=col, lw=2.4, label=lab)
        for b, v in zip(BANDS, vals):
            ax.annotate(num(v), (b, v), textcoords="offset points",
                        xytext=(0, 8), ha="center", fontsize=9)
    ax.axhline(0, color="#333", lw=1); ax.grid(alpha=.25); ax.legend(fontsize=12)
    ax.set_ylabel("اختلاف طیف واقعی تابستان و بازسازی سنتتیک")
    ax.set_title("روشنایی فروسرخ تابستان درست شد؟ اختلاف بازسازی به تفکیک باند",
                 loc="right", fontsize=15, fontweight="bold")
    fig.tight_layout(); fig.savefig(FIG / "fig_v31_residual_summer.png",
                                    dpi=200, bbox_inches="tight"); plt.close(fig)
    # fig2: NDVI distribution + protocol bars
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.4))
    bins = np.linspace(-0.1, 1, 45)
    z3 = np.load(EXP21 / "outputs/lut_v3.npz")
    for vals, col, lab in [(v3.ndvi(X), "#b02a37", "واقعی"),
                           (v3.ndvi(z3["x"]), "#8a8d93", "نسخه ۳"),
                           (v3.ndvi(x), "#146c43", "نسخه ۳٫۱")]:
        axes[1].hist(vals, bins=bins, density=True, histtype="step", lw=2.2,
                     color=col, label=lab)
    axes[1].set_xlabel("شاخص سبزی NDVI"); axes[1].set_ylabel("چگالی")
    axes[1].grid(alpha=.25); axes[1].legend(fontsize=11)
    axes[1].set_title("توزیع سبزی مزرعه‌ها", loc="right", fontsize=13)
    cats = ["آب کانوپی\nCWC", "کلروفیل\nCCC", "مزرعه لخت", "پوشش متراکم", "روز غبار"]
    keys = ["cwc", "ccc", "bare_cwc", "dense_cwc", "dust_cwc"]
    xc = np.arange(len(cats))
    for name, col, lab, off in [("v3", "#8a8d93", "نسخه ۳", -0.19),
                                ("v31", "#146c43", "نسخه ۳٫۱", 0.19)]:
        vals = [proto[name][k] for k in keys]
        bars = axes[0].bar(xc + off, vals, 0.38, color=col, label=lab)
        for b, v in zip(bars, vals):
            axes[0].text(b.get_x() + b.get_width() / 2, v + 0.02, num(v),
                         ha="center", fontsize=10, fontweight="bold")
    axes[0].set_xticks(xc); axes[0].set_xticklabels(cats, fontsize=11)
    axes[0].grid(axis="y", alpha=.25); axes[0].legend(fontsize=11)
    axes[0].set_title("میانگین روی طیف واقعی مزرعه‌ها", loc="right", fontsize=13)
    fig.suptitle("نسخه ۳٫۱ در برابر نسخه ۳: توزیع پوشش و خروجی روی داده واقعی",
                 x=0.99, ha="right", fontsize=15, fontweight="bold")
    fig.tight_layout(); fig.savefig(FIG / "fig_v31_ndvi_protocol.png",
                                    dpi=200, bbox_inches="tight"); plt.close(fig)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ablate", action="store_true")
    ap.add_argument("--n", type=int, default=N)
    args = ap.parse_args()
    if args.ablate:
        ablate()
    else:
        build(n=args.n)
