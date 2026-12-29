#!/usr/bin/env python3
"""Exp21: realistic synthetic v3 for sugarcane Sentinel-2 PROSAIL retrieval.

Diagnosis of the Exp20 synthetic-vs-real spectral gap, then a
phenology-correlated v3 training distribution, then validation:
spectral realism, synthetic retrieval guards, real farm protocol.
No field accuracy claimed; SL2P is comparison only, never tuned to.
"""
import json, sys, time, platform
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm, matplotlib.pyplot as plt

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/21_synthetic_v3"; OUT = EXP / "outputs"; FIG = EXP / "figures"
EXP20 = REPO / "experiments/20_domain_gap_repair"
sys.path.insert(0, str(REPO / "experiments/19_prior_constrained_inversion/src"))
sys.path.insert(0, str(REPO / "experiments/17_target_feasibility_and_screening/src"))
sys.path.insert(0, str(EXP20 / "src"))
from common import DEFAULT_SRF_DIR, WAVELENGTH_NM, ident
from priors import sample_prior
from common20 import BANDS, load_real, lut_predict, evaluate

SEED = 20261228; N = 50000; SIGMA = 0.003
STAGES = ["bare", "emergence", "growth", "peak", "senescence"]
# Stage probability by month (rows Jan..Dec), from real farm NDVI phenology
# (median NDVI: Mar 0.16, Apr 0.26, May 0.46, Jun-Oct 0.59-0.64, Dec 0.43)
# with wide spread because farms are asynchronous (plant/ratoon/harvest).
STAGE_P = np.array([
    [.25, .05, .10, .35, .25], [.35, .10, .10, .20, .25],
    [.45, .25, .10, .05, .15], [.25, .35, .25, .05, .10],
    [.10, .25, .40, .20, .05], [.05, .10, .40, .40, .05],
    [.03, .05, .32, .55, .05], [.03, .03, .24, .65, .05],
    [.03, .03, .19, .65, .10], [.05, .03, .17, .60, .15],
    [.10, .03, .12, .50, .25], [.20, .05, .10, .35, .30]])
# Stage parameter ranges: (lo, hi) uniform unless noted. Rationale in FINDING.
STAGE_PAR = {
    #          bare        emergence   growth      peak        senescence
    "LAI":    [(0.05, 0.7), (0.4, 1.9), (1.5, 3.9), (3.0, 6.2), (0.8, 3.6)],
    "Cab":    [(12, 45),    (25, 58),   (35, 72),   (40, 82),   (14, 48)],
    "Cm":     [(0.004, .012), (.003, .008), (.004, .011), (.005, .014), (.008, .020)],
    "Cbrown": [(0.02, .45), (0.0, .08), (0.0, .05), (0.0, .12), (0.08, .65)],
    "lidfa":  [(48, 70),    (50, 72),   (55, 78),   (58, 82),   (50, 75)],
    "hspot":  [(0.10, .40), (0.08, .35), (0.04, .25), (0.02, .18), (0.05, .30)],
}

def tn(rng, mu, sd, lo, hi, n):
    return stats.truncnorm.rvs((lo - mu) / sd, (hi - mu) / sd, loc=mu,
                               scale=sd, size=n, random_state=rng)

def ndvi(x):
    return (x[:, 6] - x[:, 2]) / (x[:, 6] + x[:, 2])

def load_scenes():
    """Real per-date geometry/platform from scene MTL.json files."""
    rows = []
    s2 = HOME / "workspace/RS/Thesis/data/s2-data/s2_output"
    for p in sorted(s2.iterdir()):
        if p.name.startswith("sentinel_"):
            d = json.load(open(p / "MTL.json"))
            rows.append(dict(date=d["datetime"][:10], platform=d["platform"],
                             sun_elev=d["view:sun_elevation"],
                             sun_az=d["view:sun_azimuth"]))
    df = pd.DataFrame(rows).drop_duplicates("date").sort_values("date")
    return df.reset_index(drop=True)

def sample_v3(n, rng, scenes):
    """Phenology-correlated parameter sets. 80% stage-correlated,
    20% flat-coverage (v2-like independent) so target coverage stays wide."""
    sc = scenes.iloc[rng.integers(0, len(scenes), n)].reset_index(drop=True)
    month = pd.to_datetime(sc.date).dt.month.to_numpy()
    stage = np.array([rng.choice(5, p=STAGE_P[m - 1]) for m in month])
    df = sample_prior(n, rng)  # base for N, Car ratio, soil params
    for par, ranges in STAGE_PAR.items():
        lo = np.array([ranges[s][0] for s in stage])
        hi = np.array([ranges[s][1] for s in stage])
        df[par] = rng.uniform(lo, hi)
    # Cw tied to Cm through relative water content (leaf physics), with a
    # stressed tail; wider than the SL2P tie.
    rwc = tn(rng, 0.78, 0.07, 0.55, 0.92, n)
    stressed = rng.random(n) < 0.15
    rwc[stressed] = rng.uniform(0.45, 0.65, stressed.sum())
    df["Cw"] = np.clip(df.Cm * rwc / (1 - rwc), 0.003, 0.040)
    df["Car"] = np.clip(df.Cab / tn(rng, 5.2, 1.6, 2.8, 10, n), 1, 25)
    # wet/dry soil inside PROSAIL: 40% wet (dark, low psoil/rsoil)
    wet = rng.random(n) < 0.40
    df.loc[wet, "psoil"] = tn(rng, 0.45, 0.15, 0.15, 0.8, wet.sum())
    df.loc[wet, "rsoil"] = tn(rng, 0.55, 0.12, 0.3, 0.85, wet.sum())
    # real geometry: sun zenith from elevation; psi approx from sun azimuth
    df["tts"] = 90.0 - sc.sun_elev.to_numpy()
    df["tto"] = rng.uniform(0, 8, n)
    df["psi"] = np.clip(sc.sun_az.to_numpy() - rng.uniform(0, 25, n), 90, 180)
    df["stage"] = [STAGES[s] for s in stage]
    df["month"] = month; df["platform"] = sc.platform.to_numpy()
    df["date"] = sc.date.to_numpy(); df["wet_soil"] = wet
    # 20% flat-coverage arm: independent wide targets like v2
    flat = rng.random(n) < 0.20
    df.loc[flat, "Cw"] = rng.uniform(0.004, 0.035, flat.sum())
    df.loc[flat, "Cab"] = rng.uniform(10, 90, flat.sum())
    df.loc[flat, "LAI"] = rng.uniform(0.1, 6.5, flat.sum())
    df["flat_arm"] = flat
    return df

def targets(df):
    return np.column_stack([df.Cw, df.Cab, 10 * df.Cw * df.LAI,
                            0.01 * df.Cab * df.LAI, df.LAI])

_SRF = {}
def _init():
    _SRF["Sentinel-2A"] = ident.load_srf(DEFAULT_SRF_DIR / "srf_v5_s2a_msi.csv")
    _SRF["Sentinel-2B"] = ident.load_srf(DEFAULT_SRF_DIR / "srf_v5_s2b_msi.csv")
def _chunk(args):
    recs, platform = args
    specs = np.array([ident.run_prosail_d_spectrum(
        r, geometry={k: r[k] for k in ("tts", "tto", "psi")}) for r in recs])
    return ident.convolve_spectra(WAVELENGTH_NM, specs, _SRF[platform])
def simulate(df, pool):
    """PROSAIL + SRF of the sampled platform (S2A/S2B separately)."""
    out = np.zeros((len(df), 10))
    for platform in ["Sentinel-2A", "Sentinel-2B"]:
        idx = np.nonzero(df.platform.to_numpy() == platform)[0]
        if len(idx) == 0:
            continue
        recs = df.iloc[idx].to_dict("records")
        chunks = [(recs[i:i + 250], platform) for i in range(0, len(recs), 250)]
        out[idx] = np.vstack(pool.map(_chunk, chunks))
    return out

WET_FACTOR = np.array([0.82, 0.82, 0.83, 0.84, 0.85, 0.85, 0.86, 0.86, 0.72, 0.62])
HAZE_DECAY = np.array([1, .85, .7, .55, .45, .4, .35, .33, .15, .12])

def observe(x, df, rng, soil_pool, trash_pool):
    """Observation model: row-gap soil + trash mixing, shadow, haze/dust.
    Targets area-weighted by green fraction (soil/trash carry no green
    CWC/CCC). Returns spectra, targets, fractions dict."""
    n = len(x); x = x.copy(); y = targets(df)
    lai = df.LAI.to_numpy()
    # soil gap fraction falls with LAI (row closure); Beta around the mean
    # +0.16 floor calibrated on real NDVI distribution (KS 0.19->0.09);
    # farm-mean spectra keep a large soil/trash background even at peak
    f_mean = np.clip(0.72 * np.exp(-0.55 * lai) + 0.16, 0.12, 0.85)
    conc = 6.0
    f_soil = rng.beta(f_mean * conc, (1 - f_mean) * conc)
    # trash/senescent litter fraction: high in bare/senescence stages
    stage = df.stage.to_numpy()
    f_trash = np.where(np.isin(stage, ["bare", "senescence"]),
                       rng.beta(2.0, 5.0, n) * 0.6, rng.beta(1.2, 8.0, n) * 0.4)
    f_trash = np.minimum(f_trash, 0.85 - f_soil)
    f_green = 1 - f_soil - f_trash
    soil = soil_pool[rng.integers(0, len(soil_pool), n)].copy()
    wet = rng.random(n) < 0.40          # irrigated/wet soil: SWIR darkening
    soil[wet] *= WET_FACTOR
    trash = trash_pool[rng.integers(0, len(trash_pool), n)]
    x = f_green[:, None] * x + f_soil[:, None] * soil + f_trash[:, None] * trash
    # row shadow: darker at high sun zenith and high LAI, near-neutral
    shadow = 1 - rng.uniform(0, 0.22, n) * np.clip((df.tts.to_numpy() - 25) / 35, 0, 1) \
             * np.clip(lai / 4, 0.2, 1)
    x = x * shadow[:, None]
    # haze: usually tiny; 5% dust events with blue-decaying additive term
    amp = rng.uniform(0, 0.015, n)
    dust = rng.random(n) < 0.05
    amp[dust] = rng.uniform(0.04, 0.13, dust.sum())
    x = x + amp[:, None] * HAZE_DECAY[None, :]
    # sensor noise + small per-band gain error
    x = x * np.exp(rng.normal(0, 0.01, x.shape)) + rng.normal(0, SIGMA, x.shape)
    y[:, 2] *= f_green; y[:, 3] *= f_green; y[:, 4] *= f_green
    return np.clip(x, 0.001, None), y, dict(f_soil=f_soil, f_trash=f_trash,
                                            f_green=f_green, dust=dust)

def recon_stats(x_lut, y_lut, X, m):
    """Neighbour reconstruction residuals of real spectra vs a LUT."""
    p, sd, dist, idx, d = lut_predict(x_lut, y_lut, X, "shape")
    w = 1 / (d + 1e-6); w /= w.sum(1, keepdims=True)
    recon = np.einsum("ij,ijk->ik", w, x_lut[idx])
    resid = X - recon
    out = m[["date"]].copy(); out["dist"] = dist
    out["ndvi_calc"] = ndvi(X); out["month"] = pd.to_datetime(out.date).dt.month
    for k, b in enumerate(BANDS):
        out["r_" + b] = resid[:, k]
    return p, sd, dist, resid, out

def realism(x_syn, X_real, m_real):
    """NDVI distribution + band means by NDVI class, synthetic vs real."""
    ns, nr = ndvi(x_syn), ndvi(X_real)
    rows = []
    for lo, hi in [(-1, .15), (.15, .35), (.35, .55), (.55, .75), (.75, 1.01)]:
        ms, mr = (ns > lo) & (ns <= hi), (nr > lo) & (nr <= hi)
        row = dict(ndvi_lo=lo, ndvi_hi=hi, share_real=float(mr.mean()),
                   share_syn=float(ms.mean()))
        for k, b in enumerate(BANDS):
            row[b + "_real"] = float(X_real[mr, k].mean()) if mr.any() else np.nan
            row[b + "_syn"] = float(x_syn[ms, k].mean()) if ms.any() else np.nan
        rows.append(row)
    ks = float(stats.ks_2samp(nr, ns).statistic)
    return pd.DataFrame(rows), ks

def main():
    t0 = time.time(); rng = np.random.default_rng(SEED)
    OUT.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)
    m = load_real(); X = m[BANDS].to_numpy(float)
    scenes = load_scenes()
    print("real", m.shape, "scenes", len(scenes), flush=True)
    # endmember pools from real farm spectra (not SL2P): bare soil and
    # senescent/trash-like low-NDVI autumn spectra
    nd = ndvi(X); month_real = pd.to_datetime(m.date).dt.month.to_numpy()
    soil_pool = X[nd < 0.12]
    trash_pool = X[(nd > 0.12) & (nd < 0.38) & np.isin(month_real, [10, 11, 12, 1, 2, 3])]
    print("soil pool", soil_pool.shape, "trash pool", trash_pool.shape, flush=True)

    # ---- diagnosis vs current LUT ----
    zc = np.load(EXP20 / "outputs/lut_final_mix.npz"); x_cur, y_cur = zc["x"], zc["y"]
    _, _, dist_cur, resid_cur, diag = recon_stats(x_cur, y_cur, X, m)
    diag.to_csv(OUT / "diagnosis_residuals_current.csv", index=False)
    season = pd.cut(diag.month, [0, 3, 6, 9, 12],
                    labels=["Jan-Mar", "Apr-Jun", "Jul-Sep", "Oct-Dec"])
    diag_season = diag.groupby(season, observed=True)[
        ["dist"] + ["r_" + b for b in BANDS]].mean()
    diag_ndvi = diag.groupby(pd.cut(diag.ndvi_calc, [-1, .15, .35, .55, .75, 1]),
                             observed=True)[["dist"] + ["r_" + b for b in BANDS]].mean()
    real_cur, ks_cur = realism(x_cur, X, m)
    print("current dist median", float(np.median(dist_cur)), "NDVI KS", ks_cur, flush=True)
    print(diag_season.round(3).to_string(), flush=True)

    # ---- build v3 ----
    with Pool(4, initializer=_init) as pool:
        df = sample_v3(N, np.random.default_rng(SEED + 1), scenes)
        ckpt = OUT / "checkpoint_pure_v3.npz"
        if ckpt.exists():
            x_pure = np.load(ckpt)["x"]
            print("loaded checkpoint", x_pure.shape, flush=True)
        else:
            x_pure = simulate(df, pool)
            np.savez_compressed(ckpt, x=x_pure)
        x_v3, y_v3, frac = observe(x_pure, df, np.random.default_rng(SEED + 2),
                                   soil_pool, trash_pool)
        # held-out truth sets
        df_t = sample_v3(3000, np.random.default_rng(SEED + 10), scenes)
        x_t_pure = simulate(df_t, pool)
        x_truth_v3, y_truth_v3, _ = observe(x_t_pure, df_t,
                                            np.random.default_rng(SEED + 11),
                                            soil_pool, trash_pool)
        # v2-style truth (flat independent + simple soil mixing, Exp20 recipe)
        df_v2 = sample_prior(3000, np.random.default_rng(SEED + 12))
        df_v2["Cw"] = rng.uniform(0.004, 0.035, 3000)
        df_v2["Cab"] = rng.uniform(10, 90, 3000)
        df_v2["Cm"] = tn(rng, 0.008, 0.004, 0.002, 0.025, 3000)
        df_v2["hspot"] = rng.uniform(0.01, 0.10, 3000)
        df_v2["lidfa"] = tn(rng, 65, 8, 45, 82, 3000)
        df_v2["tts"] = rng.uniform(26, 57, 3000); df_v2["tto"] = rng.uniform(0, 8, 3000)
        df_v2["psi"] = rng.uniform(115, 170, 3000)
        df_v2["platform"] = "Sentinel-2A"; df_v2["stage"] = "growth"
        x_v2_pure = simulate(df_v2, pool)
        f = rng.beta(1.2, 3.0, 3000)[:, None]
        soil = soil_pool[rng.integers(0, len(soil_pool), 3000)]
        x_truth_v2 = (1 - f) * x_v2_pure + f * soil
        y_truth_v2 = targets(df_v2); y_truth_v2[:, 2:5] *= (1 - f)
        # stress truth: v3 truth + extra haze/noise/gain corruption
        x_stress = x_truth_v3 * np.exp(rng.normal(0, 0.04, x_truth_v3.shape)) \
            + rng.uniform(0, 0.08, (3000, 1)) * HAZE_DECAY \
            + rng.normal(0, 0.008, x_truth_v3.shape)
    np.savez_compressed(OUT / "lut_v3.npz", x=x_v3, y=y_v3,
                        cols=np.array(["Cw", "Cab", "CWC_green", "CCC", "LAI"]),
                        bands=np.array(BANDS))
    par = df.copy()
    for k, v in frac.items():
        par[k] = v
    par.to_csv(OUT / "lut_v3_parameters.csv", index=False)
    print("v3 built", x_v3.shape, "stage shares",
          df.stage.value_counts(normalize=True).round(3).to_dict(), flush=True)

    # ---- validation ----
    _, _, dist_v3, resid_v3, diag_v3 = recon_stats(x_v3, y_v3, X, m)
    real_v3, ks_v3 = realism(x_v3, X, m)
    real_cur.to_csv(OUT / "realism_current.csv", index=False)
    real_v3.to_csv(OUT / "realism_v3.csv", index=False)
    diag_v3_season = diag_v3.groupby(season, observed=True)[
        ["dist"] + ["r_" + b for b in BANDS]].mean()
    # seasonal NDVI trajectory: real monthly median vs v3 by sampled month
    traj = pd.DataFrame(dict(
        month=range(1, 13),
        ndvi_real=[float(np.median(nd[month_real == mo])) for mo in range(1, 13)],
        ndvi_v3=[float(np.median(ndvi(x_v3)[df.month.to_numpy() == mo]))
                 for mo in range(1, 13)],
        ndvi_cur=float(np.median(ndvi(x_cur)))))
    traj.to_csv(OUT / "seasonal_ndvi.csv", index=False)
    # synthetic guards
    guard_rows = []
    for arm, (xl, yl) in [("current", (x_cur, y_cur)), ("v3", (x_v3, y_v3))]:
        for tname, (xt, yt) in [("truth_v3", (x_truth_v3, y_truth_v3)),
                                ("truth_v2", (x_truth_v2, y_truth_v2)),
                                ("truth_stress", (x_stress, y_truth_v3))]:
            p, sd, dist, _, _ = lut_predict(xl, yl, xt, "shape")
            for j, tgt in [(2, "CWC"), (3, "CCC"), (4, "LAI")]:
                err = p[:, j] - yt[:, j]
                guard_rows.append(dict(arm=arm, truth=tname, target=tgt,
                    rmse=float(np.sqrt((err ** 2).mean())), bias=float(err.mean()),
                    r2=float(1 - (err ** 2).sum() / ((yt[:, j] - yt[:, j].mean()) ** 2).sum())))
    guards = pd.DataFrame(guard_rows); guards.to_csv(OUT / "guards.csv", index=False)
    # real protocol
    proto = {}
    for arm, (xl, yl) in [("current", (x_cur, y_cur)), ("v3", (x_v3, y_v3))]:
        p, sd, dist, _, _ = lut_predict(xl, yl, X, "shape")
        proto[arm] = evaluate(m, p, dist)
        proto[arm]["sd_cwc_median"] = float(np.median(sd[:, 2]))
        print(arm, {k: round(v, 3) for k, v in proto[arm].items()
                    if isinstance(v, float)}, flush=True)
    summary = dict(seed=SEED, n_v3=N, runtime_s=round(time.time() - t0, 1),
        env=dict(python=platform.python_version(), numpy=np.__version__,
                 scipy=__import__("scipy").__version__, pandas=pd.__version__,
                 prosail="2.0.5", interpreter=sys.executable),
        diagnosis=dict(dist_median_current=float(np.median(dist_cur)),
                       dist_median_v3=float(np.median(dist_v3)),
                       ndvi_ks_current=ks_cur, ndvi_ks_v3=ks_v3,
                       resid_bias_current=dict(zip(BANDS, resid_cur.mean(0).round(4).tolist())),
                       resid_bias_v3=dict(zip(BANDS, resid_v3.mean(0).round(4).tolist())),
                       resid_rmse_current=dict(zip(BANDS, np.sqrt((resid_cur ** 2).mean(0)).round(4).tolist())),
                       resid_rmse_v3=dict(zip(BANDS, np.sqrt((resid_v3 ** 2).mean(0)).round(4).tolist()))),
        protocol=proto,
        note="Synthetic realism/calibration only; no field accuracy claimed. SL2P comparison only.")
    json.dump(summary, open(OUT / "summary.json", "w"), indent=1, ensure_ascii=False)
    diag_season.to_csv(OUT / "diagnosis_by_season_current.csv")
    diag_v3_season.to_csv(OUT / "diagnosis_by_season_v3.csv")
    diag_ndvi.to_csv(OUT / "diagnosis_by_ndvi_current.csv")
    make_figures(diag_season, diag_v3_season, real_cur, real_v3, traj, proto,
                 nd, ndvi(x_cur), ndvi(x_v3))
    print("done", round(time.time() - t0, 1), "s", flush=True)

def make_figures(diag_season, diag_v3_season, real_cur, real_v3, traj, proto,
                 nd_real, nd_cur, nd_v3):
    fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
    for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
        fm.fontManager.addfont(str(fonts / f))
    plt.rcParams["font.family"] = "Vazirmatn"; plt.rcParams["axes.unicode_minus"] = False
    def num(x, d=2):
        return f"{x:.{d}f}".translate(str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-"))
    seasons_fa = ["زمستان", "بهار", "تابستان", "پاییز"]
    # fig1: reconstruction residual bias per band, current vs v3, by season
    fig, axes = plt.subplots(2, 2, figsize=(13, 8), sharex=True, sharey=True)
    for ax, (idx, lab) in zip(axes.ravel()[::-1], enumerate(seasons_fa)):
        for diag, col, name in [(diag_season, "#8a8d93", "سنتتیک فعلی"),
                                (diag_v3_season, "#146c43", "سنتتیک نسخه ۳")]:
            vals = [diag.iloc[idx]["r_" + b] for b in BANDS]
            ax.plot(BANDS, vals, "o-", color=col, lw=2, label=name)
        ax.axhline(0, color="#333", lw=1); ax.grid(alpha=.25)
        ax.set_title(lab, loc="right", fontsize=13); ax.legend(fontsize=10)
        ax.set_ylabel("اختلاف طیف واقعی و بازسازی")
    fig.suptitle("کجای طیف واقعی با سنتتیک نمی‌خواند؟ اختلاف به تفکیک باند و فصل",
                 x=0.99, ha="right", fontsize=15, fontweight="bold")
    fig.tight_layout(); fig.savefig(FIG / "fig1-fa-residual-by-season.png",
                                    dpi=200, bbox_inches="tight"); plt.close(fig)
    # fig2: NDVI distribution + share by class
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.4))
    bins = np.linspace(-0.1, 1, 45)
    for vals, col, lab in [(nd_real, "#b02a37", "واقعی"),
                           (nd_cur, "#8a8d93", "سنتتیک فعلی"),
                           (nd_v3, "#146c43", "سنتتیک نسخه ۳")]:
        axes[1].hist(vals, bins=bins, density=True, histtype="step", lw=2.2,
                     color=col, label=lab)
    axes[1].set_xlabel("شاخص سبزی NDVI"); axes[1].set_ylabel("چگالی")
    axes[1].grid(alpha=.25); axes[1].legend(fontsize=11)
    axes[1].set_title("توزیع سبزی مزرعه‌ها", loc="right", fontsize=13)
    labels = ["تقریباً لخت", "کم‌پوشش", "متوسط", "متراکم", "خیلی متراکم"]
    xc = np.arange(5)
    for df_r, col, lab, off in [(real_cur, "#8a8d93", "سنتتیک فعلی", -0.27),
                                (real_v3, "#146c43", "سنتتیک نسخه ۳", 0.0)]:
        bars = axes[0].bar(xc + off, df_r.share_syn * 100, 0.27, color=col, label=lab)
        for b, v in zip(bars, df_r.share_syn * 100):
            axes[0].text(b.get_x() + b.get_width() / 2, v + 0.6, num(v, 0),
                         ha="center", fontsize=10)
    bars = axes[0].bar(xc + 0.27, real_cur.share_real * 100, 0.27,
                       color="#b02a37", label="واقعی")
    for b, v in zip(bars, real_cur.share_real * 100):
        axes[0].text(b.get_x() + b.get_width() / 2, v + 0.6, num(v, 0),
                     ha="center", fontsize=10, fontweight="bold")
    axes[0].set_xticks(xc); axes[0].set_xticklabels(labels, fontsize=11)
    axes[0].set_ylabel("سهم از کل (٪)"); axes[0].grid(axis="y", alpha=.25)
    axes[0].legend(fontsize=11)
    axes[0].set_title("سهم هر طبقه پوشش", loc="right", fontsize=13)
    fig.suptitle("سنتتیک نسخه ۳ به توزیع پوشش واقعی نزدیک‌تر است؟",
                 x=0.99, ha="right", fontsize=15, fontweight="bold")
    fig.tight_layout(); fig.savefig(FIG / "fig2-fa-ndvi-distribution.png",
                                    dpi=200, bbox_inches="tight"); plt.close(fig)
    # fig3: seasonal trajectory + real protocol means
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.4))
    axes[1].plot(traj.month, traj.ndvi_real, "o-", color="#b02a37", lw=2.4, label="واقعی")
    axes[1].plot(traj.month, traj.ndvi_v3, "o-", color="#146c43", lw=2.4,
                 label="سنتتیک نسخه ۳")
    axes[1].axhline(traj.ndvi_cur.iloc[0], color="#8a8d93", ls="--", lw=2,
                    label="میانه سنتتیک فعلی (بدون فصل)")
    axes[1].set_xlabel("ماه"); axes[1].set_ylabel("میانه شاخص سبزی NDVI")
    axes[1].set_xticks(range(1, 13)); axes[1].grid(alpha=.25); axes[1].legend(fontsize=11)
    axes[1].set_title("مسیر فصلی سبزی", loc="right", fontsize=13)
    cats = ["آب کانوپی\nCWC (kg/m²)", "کلروفیل\nCCC (g/m²)", "مزرعه لخت\nCWC", "پوشش متراکم\nCWC"]
    cur = [proto["current"]["cwc"], proto["current"]["ccc"],
           proto["current"]["bare_cwc"], proto["current"]["dense_cwc"]]
    v3 = [proto["v3"]["cwc"], proto["v3"]["ccc"],
          proto["v3"]["bare_cwc"], proto["v3"]["dense_cwc"]]
    xc = np.arange(4)
    for vals, col, lab, off in [(cur, "#8a8d93", "مدل فعلی", -0.19),
                                (v3, "#146c43", "نسخه ۳", 0.19)]:
        bars = axes[0].bar(xc + off, vals, 0.38, color=col, label=lab)
        for b, v in zip(bars, vals):
            axes[0].text(b.get_x() + b.get_width() / 2, v + 0.02, num(v, 3),
                         ha="center", fontsize=10, fontweight="bold")
    axes[0].set_xticks(xc); axes[0].set_xticklabels(cats, fontsize=11)
    axes[0].grid(axis="y", alpha=.25); axes[0].legend(fontsize=11)
    axes[0].set_title("میانگین روی طیف واقعی مزرعه‌ها", loc="right", fontsize=13)
    fig.suptitle("مسیر فصلی و خروجی روی داده واقعی، مدل فعلی در برابر نسخه ۳",
                 x=0.99, ha="right", fontsize=15, fontweight="bold")
    fig.tight_layout(); fig.savefig(FIG / "fig3-fa-seasonal-protocol.png",
                                    dpi=200, bbox_inches="tight"); plt.close(fig)

if __name__ == "__main__":
    main()
