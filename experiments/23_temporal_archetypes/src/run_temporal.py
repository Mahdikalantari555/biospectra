#!/usr/bin/env python3
"""Exp23: real temporal archetypes + phenology-matched synthetic series.

Real farm trajectories (490 farms x 96 dates, 2020-2021) -> archetypes and
phenology metrics. Correlated seasonal PROSAIL parameter trajectories ->
synthetic farm time series, validated against real archetypes. Temporal
uncertainty/jump diagnostic + uncertainty-weighted anomaly prototype
(dust event + synthetic injection only; no stress ground-truth claim).
"""
import json, os, sys, time, platform
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score, roc_auc_score
from sklearn.preprocessing import StandardScaler
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt

HOME = Path.home()
REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/23_temporal_archetypes"
OUT, FIG = EXP / "outputs", EXP / "figures"
EXP20 = REPO / "experiments/20_domain_gap_repair"
BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
SEED = 20261227
N_SYN = int(os.environ.get("N_SYN", "240"))
SYN_DOY = np.arange(15, 366, 18)  # 20 dates/year
ARCH_LABELS = {0: "کم‌پوشش و دیررشد", 1: "فصل کامل، اوج پاییزه",
               2: "اوج تابستانه، افت پاییزه"}

sys.path.insert(0, str(EXP20 / "src"))
sys.path.insert(0, str(REPO / "proposal/identifiability/src"))
from common20 import load_real  # noqa: E402
import identifiability as ident  # noqa: E402

FONTS = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    fm.fontManager.addfont(str(FONTS / f))
plt.rcParams["font.family"] = "Vazirmatn"
plt.rcParams["axes.unicode_minus"] = False

def num(x, d=2):
    return f"{x:.{d}f}".translate(str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-"))

def ndvi_of(x):
    x = np.asarray(x, float)
    return (x[..., 6] - x[..., 2]) / np.maximum(x[..., 6] + x[..., 2], 1e-9)

# ---------------- phenology metrics ----------------
def smooth(y, k=3):
    if len(y) < k:
        return y.copy()
    pad = np.pad(y, k // 2, mode="edge")
    return np.convolve(pad, np.ones(k) / k, mode="valid")[:len(y)]

def phenology_metrics(doy, ndvi):
    """Trough/SOS/peak/senescence/harvest-drop from one NDVI trajectory."""
    doy = np.asarray(doy, float); y = smooth(np.asarray(ndvi, float))
    grid = np.arange(1, 366)
    yg = np.interp(grid, doy, y)
    trough_doy = int(grid[30:150][np.argmin(yg[30:150])])
    peak_doy = int(grid[150:330][np.argmax(yg[150:330])])
    peak = float(yg[peak_doy - 1]); trough = float(yg[trough_doy - 1])
    thr = trough + 0.5 * (peak - trough)
    sos = next((int(d) for d in grid[trough_doy:peak_doy] if yg[d - 1] >= thr), peak_doy)
    eos = next((int(d) for d in grid[peak_doy:365] if yg[d - 1] <= thr), 365)
    # largest drop within any <=25-day window (harvest-like)
    drops = []
    for i in range(len(doy)):
        for j in range(i + 1, len(doy)):
            if doy[j] - doy[i] > 25:
                break
            drops.append((y[j] - y[i], doy[i], doy[j]))
    drop, drop_from, drop_to = min(drops) if drops else (0.0, np.nan, np.nan)
    return dict(trough_doy=trough_doy, trough_ndvi=trough, sos_doy=sos,
                peak_doy=peak_doy, peak_ndvi=peak, eos_doy=eos,
                amplitude=peak - trough, integral=float(np.trapezoid(yg, grid) / 365),
                max_drop=float(drop), drop_from_doy=float(drop_from),
                drop_to_doy=float(drop_to), mean_ndvi=float(np.mean(y)))

# ---------------- synthetic generator ----------------
def logistic(t, t0, scale):
    return 1.0 / (1.0 + np.exp(-(t - t0) / max(scale, 1.0)))

def farm_parameters(rng, doy):
    """Correlated seasonal PROSAIL parameter trajectory for one farm."""
    # archetype mixture matching real shares: low/late, main late-peak,
    # early-peak with autumn decline (asynchronous planting/ratoon/harvest)
    arch = rng.choice(3, p=[0.22, 0.42, 0.36])
    if arch == 0:      # low cover most of year, late weak growth
        trough = float(np.clip(rng.normal(120, 45), 20, 220))
        grow_mid = trough + rng.normal(150, 35)
        sen_mid = rng.normal(345, 20)
        lai_min, lai_max = rng.uniform(0.1, 0.6), rng.uniform(0.8, 2.1)
        lai_end_frac = rng.uniform(0.5, 0.9); harvest_p = 0.15
        cab_peak = rng.uniform(24, 40)
    elif arch == 1:    # main full season, peak Sep-Oct
        trough = float(np.clip(rng.normal(66, 24), -10, 150))
        grow_mid = trough + rng.normal(98, 22)
        sen_mid = rng.normal(326, 24)
        lai_min, lai_max = rng.uniform(0.15, 0.8), rng.uniform(3.3, 5.5)
        lai_end_frac = rng.uniform(0.3, 0.6); harvest_p = 0.35
        cab_peak = rng.uniform(28, 46)
    else:              # early peak Aug, autumn senescence/harvest
        trough = float(np.clip(rng.normal(46, 22), -20, 120))
        grow_mid = trough + rng.normal(88, 20)
        sen_mid = rng.normal(292, 26)
        lai_min, lai_max = rng.uniform(0.15, 0.8), rng.uniform(3.1, 5.3)
        lai_end_frac = rng.uniform(0.15, 0.45); harvest_p = 0.55
        cab_peak = rng.uniform(27, 44)
    grow_scale = rng.uniform(22, 42)
    sen_scale = rng.uniform(18, 40)
    lai_end = lai_max * lai_end_frac
    g = logistic(doy, grow_mid, grow_scale)
    s = logistic(doy, sen_mid, sen_scale)
    carry = rng.uniform(0.22, 0.52) if arch > 0 else rng.uniform(0.1, 0.4)
    g = np.maximum(g, carry * (1 - logistic(doy, trough, 12)))
    lai = lai_min + (lai_max - lai_min) * g
    lai = lai * (1 - s) + lai_end * s
    # occasional harvest drop late in year
    if rng.random() < harvest_p:
        h = rng.normal(335, 25)
        lai = lai * (1 - rng.uniform(0.4, 0.8) * logistic(doy, h, 4))
    cab_min = rng.uniform(18, 30)
    cab = cab_min + (cab_peak - cab_min) * g
    cab = cab * (1 - s) + cab_min * rng.uniform(0.8, 1.1) * s
    cw_peak, cw_min = rng.uniform(0.014, 0.021), rng.uniform(0.008, 0.012)
    cw = cw_min + (cw_peak - cw_min) * g
    cw = cw * (1 - s) + cw_min * s
    cm = rng.uniform(0.0035, 0.0055) + rng.uniform(0.002, 0.0045) * logistic(doy, grow_mid + 60, 60)
    cbrown = rng.uniform(0, 0.03) + rng.uniform(0.04, 0.28) * s
    soil_frac = np.clip(rng.uniform(0.55, 0.85) * np.exp(-0.35 * lai)
                        + rng.uniform(0.12, 0.28), 0.08, 0.72)
    shadow = np.clip(rng.uniform(0.015, 0.04) + rng.uniform(0.03, 0.09) * (lai / 6.0), 0, 0.16)
    base = dict(N=float(np.clip(rng.normal(1.65, 0.22), 1.15, 2.2)),
                lidfa=float(np.clip(rng.normal(58, 7), 42, 76)),
                hspot=float(np.clip(rng.normal(0.14, 0.07), 0.02, 0.4)),
                psoil=float(np.clip(rng.normal(0.74, 0.16), 0.3, 1.0)),
                rsoil=float(np.clip(rng.normal(0.62, 0.13), 0.38, 1.0)),
                car_ratio=float(np.clip(rng.normal(5.2, 1.4), 3.0, 9.0)))
    return dict(arch=int(arch), trough=trough, grow_mid=grow_mid, sen_mid=sen_mid,
                LAI=lai, Cab=cab, Cw=cw, Cm=cm, Cbrown=cbrown,
                soil_frac=soil_frac, shadow=shadow, base=base)

def srf_matrix():
    srf = ident.load_srf(REPO / "experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv")
    wave = ident.WAVELENGTH_NM; W = []
    for band in BANDS:
        w, r = srf[band]
        weights = np.interp(wave, w, r, left=0, right=0)
        W.append(weights / np.trapezoid(weights, wave))
    return np.array(W)

def generate_synthetic(rng, bare_pool, n_farms=N_SYN):
    W = srf_matrix()
    doy = SYN_DOY.astype(float)
    rows, spectra = [], []
    for fi in range(n_farms):
        par = farm_parameters(rng, doy)
        soil_spec = bare_pool[rng.integers(0, len(bare_pool))] * np.array(
            [0.78, 0.78, 0.80, 0.82, 0.85, 0.88, 0.90, 0.90, 0.82, 0.80])  # wet-soil darkening
        haze_day = rng.integers(0, len(doy)) if rng.random() < 0.25 else -1
        for ti, d in enumerate(doy):
            p = dict(N=par["base"]["N"], Cab=float(par["Cab"][ti]),
                     Car=float(par["Cab"][ti] / par["base"]["car_ratio"]),
                     Cbrown=float(par["Cbrown"][ti]), Cw=float(par["Cw"][ti]),
                     Cm=float(par["Cm"][ti]), LAI=float(par["LAI"][ti]),
                     lidfa=par["base"]["lidfa"], hspot=par["base"]["hspot"],
                     psoil=par["base"]["psoil"], rsoil=par["base"]["rsoil"])
            tts = 40 - 15 * np.cos(2 * np.pi * (d - 172) / 365)
            spec = W @ ident.run_prosail_d_spectrum(
                p, geometry=dict(tts=float(tts), tto=2.0, psi=140.0))
            f = float(par["soil_frac"][ti])
            spec = (1 - f) * spec + f * soil_spec
            # shadow darkening, stronger in NIR/SWIR than visible
            sh = float(par["shadow"][ti])
            spec = spec * (1 - sh * np.array([.3, .3, .35, .5, .7, .85, 1, 1, .9, .8]))
            spec = spec + rng.normal(0, 0.004, len(BANDS))
            if ti == haze_day:  # dust/haze event, blue-decaying
                spec = spec + rng.uniform(0.03, 0.09) * np.array(
                    [1, .85, .7, .55, .45, .38, .3, .28, .15, .1])
            spec = np.clip(spec, 0.001, 0.9)
            spectra.append(spec)
            rows.append(dict(farm=f"SYN{fi:03d}", doy=int(d),
                             LAI=p["LAI"], Cab=p["Cab"], Cw=p["Cw"], Cm=p["Cm"],
                             Cbrown=p["Cbrown"], soil_frac=f, shadow=sh,
                             arch=par["arch"], trough=par["trough"], grow_mid=par["grow_mid"],
                             sen_mid=par["sen_mid"], haze=int(ti == haze_day),
                             cwc_true=10 * p["Cw"] * p["LAI"] * (1 - f),
                             ccc_true=0.01 * p["Cab"] * p["LAI"] * (1 - f),
                             ndvi=float(ndvi_of(spec))))
    df = pd.DataFrame(rows)
    X = np.array(spectra)
    for i, b in enumerate(BANDS):
        df[b] = X[:, i]
    return df, X

# ---------------- anomaly prototype ----------------
def anomaly_scores(df, value="cwc", rmse_col="rmse_hat"):
    """Negative deviation from farm rolling median, uncertainty-weighted."""
    out = []
    for farm, g in df.sort_values(["farm", "date"]).groupby("farm"):
        v = g[value].to_numpy(float)
        med = pd.Series(v).rolling(5, center=True, min_periods=3).median().to_numpy()
        resid = v - med
        mad = np.nanmedian(np.abs(resid)) * 1.4826 + 1e-6
        denom = np.sqrt(g[rmse_col].to_numpy(float) ** 2 + mad ** 2)
        gg = g.copy()
        gg["resid"] = resid
        gg["score_weighted"] = -resid / denom
        gg["score_raw"] = -resid
        out.append(gg)
    return pd.concat(out, ignore_index=True)

def main():
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    # ---------- real trajectories ----------
    m = load_real()
    m["date"] = pd.to_datetime(m["date"])
    m = m.groupby(["farm", "date"], as_index=False).median(numeric_only=True)
    m["year"] = m.date.dt.year; m["doy"] = m.date.dt.day_of_year
    m["month"] = m.date.dt.month
    print("real", m.shape, m.farm.nunique(), m.date.nunique(), flush=True)

    phen_rows, monthly = [], {}
    for (farm, year), g in m.sort_values("date").groupby(["farm", "year"]):
        if len(g) < 30:
            continue
        pm = phenology_metrics(g.doy.to_numpy(), g.ndvi.to_numpy())
        phen_rows.append(dict(farm=farm, year=year, n=len(g), **pm))
        mm = g.groupby("month").ndvi.median()
        monthly[(farm, year)] = mm.reindex(range(1, 13)).interpolate(
            limit_direction="both").to_numpy()
    phen = pd.DataFrame(phen_rows)
    keys = [(r.farm, r.year) for r in phen.itertuples()]
    M = np.array([monthly[k] for k in keys])
    feats = np.column_stack([M, phen[["amplitude", "peak_doy", "sos_doy",
                                       "trough_doy", "mean_ndvi"]].to_numpy()])
    feats[:, 12:] = feats[:, 12:] / np.array([0.3, 60, 60, 60, 0.3])
    Xs = StandardScaler().fit_transform(feats)
    sils = {}
    for k in range(3, 7):
        lab = KMeans(k, n_init=20, random_state=SEED).fit_predict(Xs)
        sils[k] = float(silhouette_score(Xs, lab))
    k_best = max(sils, key=sils.get)
    km = KMeans(k_best, n_init=20, random_state=SEED).fit(Xs)
    phen["archetype"] = km.labels_
    print("silhouette", sils, "k", k_best, flush=True)

    arch_rows, arch_curves = [], {}
    for a, g in phen.groupby("archetype"):
        idx = [keys.index((r.farm, r.year)) for r in g.itertuples()]
        curve = np.median(M[idx], axis=0)
        arch_curves[int(a)] = curve
        arch_rows.append(dict(
            archetype=int(a), n_farm_year=len(g), share=len(g) / len(phen),
            mean_ndvi=float(g.mean_ndvi.mean()), peak_ndvi=float(g.peak_ndvi.mean()),
            peak_doy=float(g.peak_doy.median()), sos_doy=float(g.sos_doy.median()),
            trough_doy=float(g.trough_doy.median()),
            eos_doy=float(g.eos_doy.median()),
            amplitude=float(g.amplitude.mean()),
            jan_ndvi=float(curve[0]), mar_ndvi=float(curve[2]),
            aug_ndvi=float(curve[7]), nov_ndvi=float(curve[10])))
    arch = pd.DataFrame(arch_rows).sort_values("archetype")
    phen.to_csv(OUT / "farm_year_phenology.csv", index=False)
    arch.to_csv(OUT / "archetypes.csv", index=False)
    np.savez(OUT / "archetype_curves.npz",
             **{f"arch{a}": c for a, c in arch_curves.items()})

    # variability decomposition per band (between farm / seasonal / residual)
    var_rows = []
    for b in BANDS + ["ndvi"]:
        total = m[b].var()
        farm_mean = m.groupby("farm")[b].transform("mean")
        date_mean = m.groupby("date")[b].transform("mean")
        grand = m[b].mean()
        resid = m[b] - farm_mean - date_mean + grand
        var_rows.append(dict(band=b, total_var=float(total),
                             between_farm_share=float(farm_mean.var() / total),
                             seasonal_share=float(date_mean.var() / total),
                             residual_share=float(resid.var() / total)))
    var_df = pd.DataFrame(var_rows)
    var_df.to_csv(OUT / "variability_decomposition.csv", index=False)

    # jumps: regional + farm level
    m = m.sort_values(["farm", "date"])
    m["dndvi"] = m.groupby("farm").ndvi.diff()
    m["ddays"] = m.groupby("farm").date.diff().dt.days
    reg_jump = m.groupby("date").agg(
        ndvi_median=("ndvi", "median"), dndvi_median=("dndvi", "median"),
        B2_median=("B2", "median")).reset_index()
    reg_jump.to_csv(OUT / "regional_jumps.csv", index=False)
    dust = reg_jump[reg_jump.date == "2020-09-02"].iloc[0]
    jump_stats = dict(
        farm_abs_dndvi_p50=float(m.dndvi.abs().median()),
        farm_abs_dndvi_p95=float(m.dndvi.abs().quantile(0.95)),
        farm_abs_dndvi_p99=float(m.dndvi.abs().quantile(0.99)),
        dust_dndvi_median=float(dust.dndvi_median),
        dust_ndvi_median=float(dust.ndvi_median),
        largest_regional_drops=reg_jump.nsmallest(5, "dndvi_median")
            .assign(date=lambda d: d.date.astype(str)).to_dict("records"))

    # ---------- synthetic generator ----------
    bare = m[m.ndvi < 0.15][BANDS].to_numpy(float)
    print("bare pool", bare.shape, "generating", N_SYN, "farms", flush=True)
    syn, Xsyn = generate_synthetic(rng, bare)
    syn.to_csv(OUT / "synthetic_trajectories.csv", index=False)
    syn_phen = pd.DataFrame([
        dict(farm=f, **phenology_metrics(g.doy.to_numpy(), g.ndvi.to_numpy()))
        for f, g in syn.groupby("farm")])
    syn_phen.to_csv(OUT / "synthetic_phenology.csv", index=False)

    # validation: phenology distributions, per-band seasonal bias, distance
    phen_cmp = {}
    for c in ["trough_doy", "sos_doy", "peak_doy", "eos_doy", "peak_ndvi",
              "amplitude", "mean_ndvi"]:
        phen_cmp[c] = dict(real_median=float(phen[c].median()),
                           real_iqr=[float(phen[c].quantile(.25)),
                                     float(phen[c].quantile(.75))],
                           syn_median=float(syn_phen[c].median()),
                           syn_iqr=[float(syn_phen[c].quantile(.25)),
                                    float(syn_phen[c].quantile(.75))])
    seasons = {"early(1-90)": (1, 90), "growth(91-180)": (91, 180),
               "peak(181-300)": (181, 300), "late(301-365)": (301, 365)}
    bias_rows = []
    for sname, (lo, hi) in seasons.items():
        r = m[(m.doy >= lo) & (m.doy <= hi)]
        s = syn[(syn.doy >= lo) & (syn.doy <= hi)]
        for b in BANDS + ["ndvi"]:
            bias_rows.append(dict(season=sname, band=b,
                                  real_median=float(r[b].median()),
                                  syn_median=float(s[b].median()),
                                  bias=float(s[b].median() - r[b].median())))
    bias_df = pd.DataFrame(bias_rows)
    bias_df.to_csv(OUT / "seasonal_band_bias.csv", index=False)

    def shape_norm(X):
        return X / np.maximum(X.mean(1, keepdims=True), 1e-9)
    dist_rows = []
    lut = np.load(EXP20 / "outputs/lut_final_mix.npz")["x"]
    for sname, (lo, hi) in seasons.items():
        r = m[(m.doy >= lo) & (m.doy <= hi)]
        s = syn[(syn.doy >= lo) & (syn.doy <= hi)]
        tree = cKDTree(shape_norm(r[BANDS].to_numpy(float)))
        d_syn, _ = tree.query(shape_norm(s[BANDS].to_numpy(float)), k=1)
        # real-to-real baseline: query held-out half against other half
        Xr = shape_norm(r[BANDS].to_numpy(float))
        half = len(Xr) // 2
        d_real, _ = cKDTree(Xr[:half]).query(Xr[half:], k=1)
        d_iid, _ = tree.query(shape_norm(lut[rng.integers(0, len(lut), 2000)]), k=1)
        dist_rows.append(dict(season=sname,
                              syn_dist_median=float(np.median(d_syn)),
                              real_dist_median=float(np.median(d_real)),
                              iid_lut_dist_median=float(np.median(d_iid))))
    dist_df = pd.DataFrame(dist_rows)
    dist_df.to_csv(OUT / "spectral_distance_by_season.csv", index=False)
    print(bias_df[bias_df.band.isin(["ndvi", "B4", "B8", "B11"])].round(3).to_string())
    print(dist_df.round(4).to_string(), flush=True)

    # ---------- temporal uncertainty diagnostic ----------
    fin = pd.read_csv(EXP20 / "outputs/final_farm_date.csv", parse_dates=["date"])
    fin = fin.groupby(["farm", "date"], as_index=False).median(numeric_only=True)
    coef = (0.8692561870991526, 0.33783057913366094, 0.0005620671966496232)
    fin["rmse_hat"] = np.sqrt(np.maximum(
        coef[0] * fin.sd_cwc ** 2 + coef[1] * np.maximum(fin.dist - 0.05, 0) ** 2
        + coef[2], 0))
    fin["flag"] = np.select([fin.rmse_hat <= 0.12, fin.rmse_hat <= 0.18], [0, 1], 2)
    fin = fin.sort_values(["farm", "date"])
    fin["dcwc"] = fin.groupby("farm").cwc.diff()
    fin["dflag"] = fin.groupby("farm").flag.diff()
    temp_stats = dict(
        dcwc_abs_p50=float(fin.dcwc.abs().median()),
        dcwc_abs_p95=float(fin.dcwc.abs().quantile(0.95)),
        rmse_hat_median=float(fin.rmse_hat.median()),
        flag_shares=[float((fin.flag == k).mean()) for k in range(3)],
        jump_by_flag={str(k): float(fin[fin.flag == k].dcwc.abs().median())
                      for k in range(3)},
        corr_absjump_rmse=float(fin[["dcwc", "rmse_hat"]].dropna()
                               .assign(dcwc=lambda d: d.dcwc.abs()).corr().iloc[0, 1]),
        dust_flag_shares=[float((fin[fin.date == "2020-09-02"].flag == k).mean())
                          for k in range(3)],
        dust_rmse_median=float(fin[fin.date == "2020-09-02"].rmse_hat.median()))
    fin.to_csv(OUT / "farm_date_temporal.csv", index=False)

    # anomaly prototype: dust + synthetic dip injection
    scored = anomaly_scores(fin)
    dust_scores = scored[scored.date == "2020-09-02"]
    normal = scored[~scored.date.isin(pd.to_datetime(
        ["2020-09-02", "2020-08-28", "2020-09-07"]))]
    inj = fin.copy()
    inj["injected"] = 0
    farms = rng.choice(inj.farm.unique(), size=120, replace=False)
    for f in farms:
        g = inj[(inj.farm == f) & (inj.date.dt.month.isin([7, 8, 9, 10]))]
        if len(g) < 4:
            continue
        start = rng.integers(0, len(g) - 2)
        idx = g.index[start:start + 2]
        inj.loc[idx, "cwc"] *= 0.65
        inj.loc[idx, "injected"] = 1
    inj_scored = anomaly_scores(inj)
    eval_mask = inj_scored.date.dt.month.isin([7, 8, 9, 10])
    auc_w = roc_auc_score(inj_scored.loc[eval_mask, "injected"],
                          inj_scored.loc[eval_mask, "score_weighted"])
    auc_r = roc_auc_score(inj_scored.loc[eval_mask, "injected"],
                          inj_scored.loc[eval_mask, "score_raw"])
    anomaly_stats = dict(
        dust_score_median=float(dust_scores.score_weighted.median()),
        normal_score_median=float(normal.score_weighted.median()),
        dust_score_p90=float(dust_scores.score_weighted.quantile(0.9)),
        normal_score_p90=float(normal.score_weighted.quantile(0.9)),
        injection_auc_weighted=float(auc_w), injection_auc_raw=float(auc_r),
        n_injected=int(inj.injected.sum()))
    scored.to_csv(OUT / "anomaly_scores.csv", index=False)

    summary = dict(seed=SEED, n_syn_farms=N_SYN, syn_dates=len(SYN_DOY),
                   env=dict(python=platform.python_version(), numpy=np.__version__,
                            pandas=pd.__version__),
                   runtime_s=round(time.time() - t0, 1),
                   silhouette=sils, k_archetypes=k_best,
                   archetypes=arch.to_dict("records"),
                   phenology_real={c: dict(median=float(phen[c].median()),
                                           iqr=[float(phen[c].quantile(.25)),
                                                float(phen[c].quantile(.75))])
                                   for c in ["trough_doy", "sos_doy", "peak_doy",
                                             "eos_doy", "peak_ndvi", "amplitude",
                                             "max_drop"]},
                   phenology_compare=phen_cmp, jumps=jump_stats,
                   temporal=temp_stats, anomaly=anomaly_stats,
                   note="Satellite/synthetic evidence only; no field or stress claim.")
    json.dump(summary, open(OUT / "summary.json", "w"), indent=1, ensure_ascii=False)
    print(json.dumps({k: summary[k] for k in ["temporal", "anomaly"]}, indent=1))

    # ---------- figures ----------
    months = np.arange(1, 13)
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.4))
    for a in sorted(arch_curves):
        row = arch[arch.archetype == a].iloc[0]
        axes[1].plot(months, arch_curves[a], "o-", lw=2.4,
                     label=f"{ARCH_LABELS.get(a, a)}: {num(row.share*100,0)}٪")
    axes[1].set_xlabel("ماه میلادی"); axes[1].set_ylabel("NDVI میانه")
    axes[1].grid(alpha=.25); axes[1].legend(fontsize=10)
    axes[1].set_title("کهن‌الگوهای مسیر فصلی مزرعه‌های واقعی", loc="right", fontsize=13)
    syn_monthly = syn.assign(month=(syn.doy // 30 + 1).clip(1, 12)).groupby("month").ndvi.median()
    real_monthly = m.groupby("month").ndvi.median()
    syn_q = syn.assign(month=(syn.doy // 30 + 1).clip(1, 12)).groupby("month").ndvi.quantile([.25, .75]).unstack()
    axes[0].fill_between(months, syn_q[0.25], syn_q[0.75], alpha=.25, color="#146c43",
                         label="سنتتیک فنولوژی‌محور (چارک‌ها)")
    axes[0].plot(months, syn_monthly.reindex(months), "o-", color="#146c43", lw=2.4, label="میانه سنتتیک")
    axes[0].plot(months, real_monthly.reindex(months), "s--", color="#b02a37", lw=2.4, label="میانه واقعی")
    axes[0].set_xlabel("ماه میلادی"); axes[0].set_ylabel("NDVI")
    axes[0].grid(alpha=.25); axes[0].legend(fontsize=10)
    axes[0].set_title("مسیر NDVI سنتتیک در برابر واقعی", loc="right", fontsize=13)
    fig.suptitle("مسیر زمانی نیشکر: کهن‌الگوهای واقعی و بازسازی سنتتیک",
                 x=0.99, ha="right", fontsize=15, fontweight="bold")
    fig.tight_layout(); fig.savefig(FIG / "fig1-fa-archetypes-ndvi.png", dpi=200,
                                    bbox_inches="tight"); plt.close(fig)

    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    for ax, b, title in zip(axes.ravel()[::-1], ["B2", "B4", "B8", "B11"],
                            ["آبی B2", "قرمز B4", "فروسرخ نزدیک B8", "موج کوتاه B11"]):
        rm = m.groupby("month")[b].median()
        sm = syn.assign(month=(syn.doy // 30 + 1).clip(1, 12)).groupby("month")[b].median()
        ax.plot(months, rm.reindex(months), "s--", color="#b02a37", lw=2.2, label="واقعی")
        ax.plot(months, sm.reindex(months), "o-", color="#146c43", lw=2.2, label="سنتتیک")
        ax.set_title(title, loc="right", fontsize=12); ax.grid(alpha=.25)
        ax.set_xlabel("ماه میلادی"); ax.set_ylabel("بازتاب میانه"); ax.legend(fontsize=10)
    fig.suptitle("بازتاب فصلی باندها: سنتتیک فنولوژی‌محور در برابر واقعی",
                 x=0.99, ha="right", fontsize=15, fontweight="bold")
    fig.tight_layout(); fig.savefig(FIG / "fig2-fa-seasonal-bands.png", dpi=200,
                                    bbox_inches="tight"); plt.close(fig)

    fig, axes = plt.subplots(2, 3, figsize=(15, 8.5))
    panels = [("LAI", "شاخص سطح برگ LAI"), ("Cab", "کلروفیل برگ Cab"),
              ("Cw", "آب برگ Cw"), ("Cbrown", "رنگدانه قهوه‌ای Cbrown"),
              ("soil_frac", "سهم خاک لخت در طیف"), ("cwc_true", "آب کانوپی حقیقی سنتتیک")]
    for ax, (col, title) in zip(axes.ravel()[::-1], panels):
        q = syn.groupby("doy")[col].quantile([.25, .5, .75]).unstack()
        ax.fill_between(q.index, q[0.25], q[0.75], alpha=.25, color="#146c43")
        ax.plot(q.index, q[0.5], color="#146c43", lw=2.4)
        ax.set_title(title, loc="right", fontsize=12); ax.grid(alpha=.25)
        ax.set_xlabel("روز سال")
    fig.suptitle("مسیر فصلی پارامترهای مولد سنتتیک (میانه و چارک‌ها)",
                 x=0.99, ha="right", fontsize=15, fontweight="bold")
    fig.tight_layout(); fig.savefig(FIG / "fig3-fa-parameter-trajectories.png",
                                    dpi=200, bbox_inches="tight"); plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(14, 5.4))
    labels = ["سنتتیک\nفنولوژی‌محور", "واقعی در برابر\nواقعی", "سنتتیک قدیمی\nبدون فنولوژی"]
    vals = [dist_df.syn_dist_median.mean(), dist_df.real_dist_median.mean(),
            dist_df.iid_lut_dist_median.mean()]
    bars = axes[1].bar(range(3), vals, 0.58, color=["#146c43", "#5b8db8", "#b02a37"])
    for bar, v in zip(bars, vals):
        axes[1].text(bar.get_x() + bar.get_width() / 2, v + 0.004, num(v, 3),
                     ha="center", fontsize=12, fontweight="bold")
    axes[1].set_xticks(range(3)); axes[1].set_xticklabels(labels, fontsize=11)
    axes[1].set_ylabel("فاصله طیفی تا نزدیک‌ترین طیف واقعی هم‌فصل")
    axes[1].grid(axis="y", alpha=.25); axes[1].set_ylim(0, max(vals) * 1.18)
    axes[1].set_title("شباهت طیفی به داده واقعی", loc="right", fontsize=13)
    auc_vals = [auc_r, auc_w]
    bars = axes[0].bar(range(2), auc_vals, 0.5, color=["#8a8d93", "#146c43"])
    for bar, v in zip(bars, auc_vals):
        axes[0].text(bar.get_x() + bar.get_width() / 2, v + 0.02, num(v, 3),
                     ha="center", fontsize=12, fontweight="bold")
    axes[0].axhline(0.5, color="#888", ls="--")
    axes[0].set_xticks(range(2))
    axes[0].set_xticklabels(["افت خام CWC", "امتیاز وزن‌دار\nبا عدم‌قطعیت"], fontsize=11)
    axes[0].set_ylabel("AUC تشخیص افت تزریق‌شده")
    axes[0].set_ylim(0, 1.05); axes[0].grid(axis="y", alpha=.25)
    axes[0].set_title("تشخیص ناهنجاری زمانی (آزمون تزریق)", loc="right", fontsize=13)
    fig.suptitle("اعتبارسنجی مولد زمانی و امتیاز ناهنجاری",
                 x=0.99, ha="right", fontsize=15, fontweight="bold")
    fig.tight_layout(); fig.savefig(FIG / "fig4-fa-validation-anomaly.png",
                                    dpi=200, bbox_inches="tight"); plt.close(fig)
    print("done", round(time.time() - t0, 1), "s")

if __name__ == "__main__":
    main()
