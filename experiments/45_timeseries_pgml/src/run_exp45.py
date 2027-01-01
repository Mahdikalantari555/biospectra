#!/usr/bin/env python3
"""Exp45: does time help PGML? Synthetic phenology trajectories + real 96 dates.

Frozen D+nob11 single-date baseline vs temporal arms:
 A uncertainty-weighted robust RTS smoother (state-space, innovation reweight)
 B phase-conditional prior shrinkage (phase from NDVI level+slope)
 C multi-date context (uncertainty-weighted +-1 date mean)
 D temporal-consistency flag (innovation z) + its corruption detection
Predeclared positive criterion: >=5% synthetic CWC RMSE gain vs single-date,
detection delay of sudden stress-like drop not worse, ~90% coverage,
real jitter lower without flattening real steps. No masking, no field claim.
Tuning (process noise, coverage scale) on validation farms only.
"""
import importlib.util, json, os, sys, time
from multiprocessing import Pool
from pathlib import Path
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "2")
import numpy as np, pandas as pd
from scipy import stats

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/45_timeseries_pgml"; OUT = EXP / "outputs"
SEED = int(os.environ.get("EXP45_SEED", "20270101")); N_FARM = 240

def load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); sys.modules[name] = m
    spec.loader.exec_module(m); return m

v31 = load_mod("synthetic_v31", REPO / "experiments/25_pgml/src/synthetic_v31.py")
v3 = v31.v3
infer = load_mod("frozen_inference",
                 REPO / "experiments/robustness/35_frozen_bundle_d_nob11/src/inference.py")
BUNDLE = REPO / "experiments/robustness/35_frozen_bundle_d_nob11/outputs/bundle"

# ---------- synthetic trajectories ----------
def build_trajectories(rng):
    scenes = v3.load_scenes()                      # 96 real dates
    dates = pd.to_datetime(scenes.date)
    t = (dates - dates.iloc[0]).dt.days.to_numpy(float)
    base = v3.sample_prior(N_FARM, rng)            # per-farm leaf/soil params
    base = v31.apply_levers(base, v31.CHOSEN)
    rows, meta = [], []
    for f in range(N_FARM):
        cycle = rng.uniform(350, 430)              # plant/ratoon cycle length
        phase0 = rng.uniform(0, cycle)             # asynchronous farms
        age = (t + phase0) % cycle
        lai_peak = rng.uniform(3.4, 6.0)
        # logistic growth, senescence decline, harvest at cycle end
        grow = 1 / (1 + np.exp(-(age - 110) / 32))
        sen = 1 / (1 + np.exp((age - (cycle - 55)) / 22))
        lai = 0.15 + lai_peak * grow * (0.35 + 0.65 * sen)
        cab = 22 + rng.uniform(34, 48) * grow * (0.45 + 0.55 * sen)
        cm = np.full(len(t), base.Cm.iloc[f])
        rwc0 = rng.uniform(0.68, 0.86)
        rwc = rwc0 + 0.03 * np.sin(2 * np.pi * (t + rng.uniform(0, 365)) / 365)
        # sudden stress-like drop on 45% of farms during peak canopy
        stress = rng.random() < 0.45
        onset = dur = drop = None
        if stress:
            cand = np.nonzero((lai > 2.6) & (t > 60) & (t < t[-1] - 80))[0]
            if len(cand):
                oi = int(rng.choice(cand)); onset = oi
                dur = rng.uniform(25, 55); drop = rng.uniform(0.22, 0.40)
                tt = t - t[oi]
                shape = np.where((tt >= 0) & (tt < dur), 1.0,
                                 np.where(tt >= dur, np.exp(-(tt - dur) / 25), 0))
                rwc = rwc - drop * rwc0 * shape
            else:
                stress = False
        cw = np.clip(cm * rwc / (1 - rwc), 0.003, 0.040)
        df = pd.DataFrame({c: np.repeat(base[c].iloc[f], len(t))
                           for c in base.columns})
        df["LAI"] = lai; df["Cab"] = cab; df["Cw"] = cw
        df["Car"] = np.clip(cab / 5.2, 1, 25)
        df["Cbrown"] = np.where(sen < 0.6, rng.uniform(0.05, 0.3), 0.02)
        df["tts"] = 90 - scenes.sun_elev.to_numpy()
        df["tto"] = rng.uniform(0, 8, len(t))
        df["psi"] = np.clip(scenes.sun_az.to_numpy() - 12, 90, 180)
        df["stage"] = np.where(lai < 0.8, "bare",
                        np.where(grow < 0.7, "growth",
                        np.where(sen < 0.6, "senescence", "peak")))
        df["month"] = dates.dt.month.to_numpy()
        df["platform"] = scenes.platform.to_numpy()
        df["date"] = scenes.date.to_numpy()
        df["farm"] = f; df["t"] = t
        rows.append(df)
        meta.append(dict(farm=f, stress=bool(stress), onset=onset,
                         drop=float(drop) if drop else 0.0))
    return pd.concat(rows, ignore_index=True), scenes, pd.DataFrame(meta)

# ---------- temporal arms ----------
def rts(y, r, dt, q, robust_k=None, iters=3):
    """Local-level RTS smoother. y obs, r obs sd, dt gaps, q process sd/sqrt(day).
    Returns smoothed mean, sd, one-step innovation z."""
    n = len(y); w = np.ones(n)
    for _ in range(iters if robust_k else 1):
        rv = (r ** 2) * w
        mf = np.empty(n); Pf = np.empty(n); innov = np.empty(n); S = np.empty(n)
        m, P = y[0], rv[0]
        for i in range(n):
            if i > 0:
                P = P + q ** 2 * dt[i - 1]
            innov[i] = y[i] - m; S[i] = P + rv[i]
            K = P / S[i]; m = m + K * innov[i]; P = (1 - K) * P
            mf[i], Pf[i] = m, P
        ms = mf.copy(); Ps = Pf.copy()
        for i in range(n - 2, -1, -1):
            Pp = Pf[i] + q ** 2 * dt[i]
            J = Pf[i] / Pp
            ms[i] = mf[i] + J * (ms[i + 1] - mf[i])
            Ps[i] = Pf[i] + J ** 2 * (Ps[i + 1] - Pp)
        if robust_k:
            z = np.abs(innov) / np.sqrt(S)
            w = np.maximum(1.0, (z / robust_k) ** 2)
    return ms, np.sqrt(np.maximum(Ps, 1e-9)), innov / np.sqrt(S)

def apply_arms(Y, R, dt, q, phase_stats=None, phases=None):
    """Y,R: (n_farm, n_date). Returns dict arm -> (mean, sd or None), innov z."""
    F, T = Y.shape
    sm = np.empty_like(Y); ssd = np.empty_like(Y); zz = np.empty_like(Y)
    ctx = np.empty_like(Y)
    for f in range(F):
        sm[f], ssd[f], zz[f] = rts(Y[f], R[f], dt, q, robust_k=2.5)
        for i in range(T):
            idx = [j for j in (i - 1, i, i + 1) if 0 <= j < T]
            dd = np.abs(np.concatenate([[0], np.cumsum(dt)])[idx] -
                        np.concatenate([[0], np.cumsum(dt)])[i])
            w = np.exp(-dd / 15) / R[f, idx] ** 2
            ctx[f, i] = np.sum(w * Y[f, idx]) / np.sum(w)
    out = {"single": (Y, None), "smoother": (sm, ssd), "context": (ctx, None)}
    if phase_stats is not None:
        mu = np.array([phase_stats[p][0] for p in phases.ravel()]).reshape(Y.shape)
        sd = np.array([phase_stats[p][1] for p in phases.ravel()]).reshape(Y.shape)
        post = (Y / R ** 2 + mu / sd ** 2) / (1 / R ** 2 + 1 / sd ** 2)
        out["phase_prior"] = (post, None)
    return out, zz

def phases_from_ndvi(ndvi, dt):
    """0 rest,1 growth,2 peak,3 decline from level + ~60d slope."""
    F, T = ndvi.shape; ph = np.zeros_like(ndvi, dtype=int)
    tt = np.concatenate([[0], np.cumsum(dt)])
    for f in range(F):
        sm = pd.Series(ndvi[f]).rolling(5, center=True, min_periods=1).mean().to_numpy()
        for i in range(T):
            j = np.searchsorted(tt, tt[i] - 60); k = np.searchsorted(tt, tt[i] + 60)
            k = min(k, T - 1)
            slope = (sm[k] - sm[j]) / max(tt[k] - tt[j], 1) * 60
            if sm[i] < 0.25: ph[f, i] = 0
            elif slope > 0.08: ph[f, i] = 1
            elif slope < -0.08: ph[f, i] = 3
            else: ph[f, i] = 2
    return ph

def rmse(a, b): return float(np.sqrt(np.mean((a - b) ** 2)))

def main():
    t0 = time.time(); rng = np.random.default_rng(SEED)
    df, scenes, meta = build_trajectories(rng)
    dates = pd.to_datetime(scenes.date); T = len(dates)
    dt = np.diff(dates.to_numpy()).astype("timedelta64[D]").astype(float)
    # real soil/trash pools for observation model
    real = pd.read_csv(REPO / "experiments/20_domain_gap_repair/outputs/farm_spectra.csv")
    Xreal = real[infer.BANDS].to_numpy(float)
    mreal = real[["date"]].copy()
    soil_pool, trash_pool = v31.pools(Xreal, mreal)
    with Pool(4, initializer=v3._init) as pool:
        x_can = v3.simulate(df, pool)
    x, y, aux = v31.observe31(x_can, df, rng, soil_pool, trash_pool, v31.CHOSEN)
    # forced dust date (all farms), like a real dust day
    dust_idx = int(np.argmin(np.abs((dates - pd.Timestamp("2020-09-02")).dt.days)))
    dust_mask = (df.date == scenes.date.iloc[dust_idx]).to_numpy()
    x[dust_mask] += 0.08 * v3.HAZE_DECAY[None, :]
    corrupt = aux["dust"].copy(); corrupt[dust_mask] = True
    truth_cwc = y[:, 2].reshape(N_FARM, T); truth_ccc = y[:, 3].reshape(N_FARM, T)
    corrupt = corrupt.reshape(N_FARM, T)

    model = infer.load_bundle(str(BUNDLE))
    pred = model.predict(x)
    Y = pred["cwc"].reshape(N_FARM, T); R = np.maximum(pred["rhat_cwc"], 0.03).reshape(N_FARM, T)
    Yc = pred["ccc"].reshape(N_FARM, T); Rc = np.maximum(pred["rhat_ccc"], 0.05).reshape(N_FARM, T)
    ndvi = ((x[:, 6] - x[:, 2]) / (x[:, 6] + x[:, 2])).reshape(N_FARM, T)
    ph = phases_from_ndvi(ndvi, dt)
    val, test = slice(0, N_FARM // 2), slice(N_FARM // 2, N_FARM)

    # tune q on validation farms
    best = None
    for q in [0.004, 0.007, 0.01, 0.015, 0.022, 0.032, 0.045, 0.07, 0.11, 0.16, 0.24]:
        sm = np.stack([rts(Y[f], R[f], dt, q, robust_k=2.5)[0] for f in range(N_FARM // 2)])
        e = rmse(sm, truth_cwc[val])
        if best is None or e < best[1]: best = (q, e)
    q = best[0]
    # coverage scale on validation
    sm_v = [rts(Y[f], R[f], dt, q, robust_k=2.5) for f in range(N_FARM // 2)]
    zres = np.abs(np.stack([s[0] for s in sm_v]) - truth_cwc[val]) / np.stack([s[1] for s in sm_v])
    scale = float(np.quantile(zres, 0.90) / 1.645)
    # phase prior stats from validation predictions
    phase_stats = {}
    for p in range(4):
        v = Y[val][ph[val] == p]
        phase_stats[p] = (float(np.median(v)), float(max(np.std(v), 0.08)))

    arms, zz = apply_arms(Y, R, dt, q, phase_stats, ph)
    phase_stats_c = {}
    for p in range(4):
        v = Yc[val][ph[val] == p]
        phase_stats_c[p] = (float(np.median(v)), float(max(np.std(v), 0.15)))
    arms_c, _ = apply_arms(Yc, Rc, dt, q * 2.2, phase_stats_c, ph)
    # controls: global shrinkage (not temporal) and combined phase+smoother
    g_mu, g_sd = float(np.median(Y[val])), float(max(np.std(Y[val]), 0.08))
    arms["global_prior"] = ((Y / R ** 2 + g_mu / g_sd ** 2) /
                            (1 / R ** 2 + 1 / g_sd ** 2), None)
    mu_ph = np.array([phase_stats[p][0] for p in ph.ravel()]).reshape(Y.shape)
    sd_ph = np.array([phase_stats[p][1] for p in ph.ravel()]).reshape(Y.shape)
    post_sd = 1 / np.sqrt(1 / R ** 2 + 1 / sd_ph ** 2)
    arms["phase_prior"] = (arms["phase_prior"][0], post_sd)
    comb = np.stack([rts(arms["phase_prior"][0][f],
                         np.maximum(post_sd[f], 0.03), dt, q, robust_k=2.5)[0]
                     for f in range(N_FARM)])
    arms["phase_plus_smoother"] = (comb, None)
    arms_c["global_prior"] = (Yc, None); arms_c["phase_plus_smoother"] = (Yc, None)
    res = {"q_per_sqrt_day": q, "phase_stats": {str(k): v for k, v in phase_stats.items()},
           "global_prior": [g_mu, g_sd], "coverage_scale": scale,
           "n_farm": N_FARM, "n_dates": T, "dust_date": str(scenes.date.iloc[dust_idx]),
           "synthetic": {}, "real": {}}
    for name, (est, sd) in arms.items():
        r = {"cwc_rmse_test": rmse(est[test], truth_cwc[test]),
             "cwc_rmse_clean_test": rmse(est[test][~corrupt[test]], truth_cwc[test][~corrupt[test]]),
             "cwc_rmse_dust_test": rmse(est[test][corrupt[test]], truth_cwc[test][corrupt[test]]),
             "ccc_rmse_test": rmse(arms_c[name][0][test], truth_ccc[test])}
        if sd is not None:
            sc = scale
            if name == "phase_prior":
                zr = np.abs(est[val] - truth_cwc[val]) / sd[val]
                sc = float(np.quantile(zr, 0.90) / 1.645)
            half = 1.645 * sc * sd[test]
            r["coverage90_test"] = float(np.mean(np.abs(est[test] - truth_cwc[test]) <= half))
        res["synthetic"][name] = r
    truth_unscaled = (y[:, 2] / np.maximum(aux["f_green"], 0.05)).reshape(N_FARM, T)
    for name, (est, sd) in arms.items():
        res["synthetic"][name]["cwc_rmse_vs_unscaled_truth_test"] = \
            rmse(est[test], truth_unscaled[test])
    base = res["synthetic"]["single"]["cwc_rmse_test"]
    for name in arms:
        res["synthetic"][name]["cwc_gain_pct_vs_single"] = \
            100 * (base - res["synthetic"][name]["cwc_rmse_test"]) / base
    # single-date interval coverage for reference
    half = pred["cwc_half90"].reshape(N_FARM, T)[test]
    res["synthetic"]["single"]["coverage90_test"] = float(
        np.mean(np.abs(Y[test] - truth_cwc[test]) <= half))
    # detection delay of stress drop (test farms)
    delays = {"single": [], "smoother": [], "context": [], "phase_prior": [], "phase_plus_smoother": []}
    for f in range(N_FARM // 2, N_FARM):
        m = meta.iloc[f]
        if not m.stress or m.onset is None: continue
        oi = int(m.onset)
        pre_t = truth_cwc[f, max(0, oi - 3):oi].mean()
        post_t = truth_cwc[f, oi + 1:oi + 4].mean()
        drop = pre_t - post_t
        if drop < 0.08: continue
        for name in delays:
            est = arms[name][0][f]
            pre_e = est[max(0, oi - 3):oi].mean()
            hit = np.nonzero(est[oi:oi + 12] < pre_e - 0.5 * drop)[0]
            delays[name].append(float((dates.iloc[oi + hit[0]] - dates.iloc[oi]).days)
                                 if len(hit) else 999.0)
    res["detection_delay_days_median"] = {
        k: (float(np.median([d for d in v if d < 999])) if v else None)
        for k, v in delays.items()}
    res["detection_rate"] = {k: float(np.mean([d < 999 for d in v])) if v else None
                             for k, v in delays.items()}
    res["n_stress_test"] = len(delays["single"])
    # temporal-consistency flag: corruption detection AUC (test)
    from sklearn.metrics import roc_auc_score
    res["flag_auc_corrupt_test"] = float(roc_auc_score(
        corrupt[test].ravel(), np.abs(zz[test]).ravel()))
    res["flag_auc_rhat_test"] = float(roc_auc_score(
        corrupt[test].ravel(), R[test].ravel()))

    # ---------- real 96 dates ----------
    real = real.sort_values(["farm", "date"])
    farms = real.farm.unique(); rdates = sorted(real.date.unique())
    pr = model.predict(real[infer.BANDS].to_numpy(float))
    real["cwc"] = pr["cwc"]; real["rhat"] = np.maximum(pr["rhat_cwc"], 0.03)
    real["flag"] = pr["flag"]
    Yr = real.pivot(index="farm", columns="date", values="cwc").reindex(columns=rdates)
    Rr = real.pivot(index="farm", columns="date", values="rhat").reindex(columns=rdates)
    ok = Yr.notna().all(axis=1)
    Yr, Rr = Yr[ok].to_numpy(), Rr[ok].to_numpy()
    dtr = np.diff(pd.to_datetime(rdates).to_numpy()).astype("timedelta64[D]").astype(float)
    ndvi_r = ((real.B8 - real.B4) / (real.B8 + real.B4)).to_numpy()
    real["ndvi"] = ndvi_r
    ND = real.pivot(index="farm", columns="date", values="ndvi").reindex(columns=rdates)
    ND = ND[ok].to_numpy()
    ph_r = phases_from_ndvi(ND, dtr)
    # population phase prior from all complete farms (leave-one-out negligible)
    mu_r = np.zeros_like(Yr); sd_r = np.zeros_like(Yr)
    for p in range(4):
        v = Yr[ph_r == p]
        mu_r[ph_r == p] = np.median(v); sd_r[ph_r == p] = max(np.std(v), 0.08)
    arms_r, zz_r = apply_arms(Yr, Rr, dtr, q)
    arms_r["phase_prior"] = ((Yr / Rr ** 2 + mu_r / sd_r ** 2) /
                             (1 / Rr ** 2 + 1 / sd_r ** 2), None)
    psd_r = 1 / np.sqrt(1 / Rr ** 2 + 1 / sd_r ** 2)
    arms_r["phase_plus_smoother"] = (np.stack([
        rts(arms_r["phase_prior"][0][f], np.maximum(psd_r[f], 0.03), dtr, q,
            robust_k=2.5)[0] for f in range(Yr.shape[0])]), None)
    def jitter(A):
        d = np.abs(np.diff(A, axis=1)) / np.sqrt(dtr)[None, :] * np.sqrt(10)
        return float(np.median(d))
    def roughness(A):
        return float(np.median(np.abs(A[:, 2:] - 2 * A[:, 1:-1] + A[:, :-2])))
    # harvest-step preservation: large single drops, amplitude retained over 2 steps
    steps = []
    d1 = np.diff(Yr, axis=1)
    fi, ti = np.nonzero((d1 < -0.25) & (dtr[None, :] <= 20))
    for f, i in zip(fi, ti):
        if i + 2 < Yr.shape[1]:
            steps.append((f, i))
    retain = {}
    for name in ("smoother", "context", "phase_prior", "phase_plus_smoother"):
        A = arms_r[name][0]
        vals = [(A[f, i] - A[f, min(i + 2, A.shape[1] - 1)]) /
                max(Yr[f, i] - Yr[f, min(i + 2, Yr.shape[1] - 1)], 1e-6)
                for f, i in steps]
        retain[name] = float(np.median(vals)) if vals else None
    dust_r = rdates.index("2020-09-02") if "2020-09-02" in rdates else None
    res["real"] = {
        "n_farms_complete": int(Yr.shape[0]), "n_dates": len(rdates),
        "jitter_median_per10d": {k: jitter(v[0]) for k, v in arms_r.items()},
        "roughness_median": {k: roughness(v[0]) for k, v in arms_r.items()},
        "n_large_drops": len(steps), "step_amplitude_retained": retain,
        "flag_share": {str(k): float(np.mean(real.flag == k)) for k in range(3)},
        "rank_stability_median": float(np.median([
            stats.spearmanr(Yr[:, i], Yr[:, i + 1]).statistic
            for i in range(Yr.shape[1] - 1)])),
        "rank_stability_smoother_median": float(np.median([
            stats.spearmanr(arms_r["smoother"][0][:, i],
                            arms_r["smoother"][0][:, i + 1]).statistic
            for i in range(Yr.shape[1] - 1)])),
    }
    if dust_r:
        for name in ("single", "smoother", "phase_prior", "phase_plus_smoother"):
            A = arms_r[name][0]
            res["real"][f"dust_jump_{name}"] = float(
                np.median(A[:, dust_r] - A[:, dust_r - 1]))
    # verdict
    gain = res["synthetic"]["smoother"]["cwc_gain_pct_vs_single"]
    cov = res["synthetic"]["smoother"].get("coverage90_test", 0)
    delay_ok = (res["detection_delay_days_median"]["smoother"] is not None and
                res["detection_delay_days_median"]["single"] is not None and
                res["detection_delay_days_median"]["smoother"] <=
                res["detection_delay_days_median"]["single"])
    jitter_ok = (res["real"]["jitter_median_per10d"]["smoother"] <
                 res["real"]["jitter_median_per10d"]["single"])
    step_ok = (retain.get("smoother") or 0) >= 0.8
    res["criterion"] = dict(gain_pct=gain, gain_ok=bool(gain >= 5),
                            coverage=cov, coverage_ok=bool(0.88 <= cov <= 0.92),
                            delay_ok=bool(delay_ok), jitter_ok=bool(jitter_ok),
                            step_ok=bool(step_ok))
    res["positive"] = bool(gain >= 5 and 0.88 <= cov <= 0.92 and delay_ok
                           and jitter_ok and step_ok)
    res["runtime_s"] = round(time.time() - t0, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(OUT / f"summary_seed{SEED}.json", "w"), indent=1)
    np.savez_compressed(OUT / "synthetic_series.npz", truth=truth_cwc,
                        single=Y, smoother=arms["smoother"][0],
                        dates=np.array(scenes.date), meta_stress=meta.stress.to_numpy())
    print(json.dumps(res, indent=1))

if __name__ == "__main__":
    main()
