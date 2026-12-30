"""Exp38: per-farm planting/harvest cycle extraction + phase-aware stress score.
Input: Exp37 Landsat farm series (490 farms, 746 dates 2013-2026).
Output: anomaly / visit priority only; no stress-type claim."""
import json, time
import numpy as np, pandas as pd
from pathlib import Path
from sklearn.metrics import roc_auc_score
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

HOME = Path.home(); ROOT = HOME/"workspace/RS/Thesis/biospectra"
EXP = ROOT/"experiments/applications_and_benchmarks/38_phenology_cycles"; OUT = EXP/"outputs"; FIG = EXP/"figures"
OUT.mkdir(parents=True, exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)
fonts = HOME/"workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
    if (fonts/f).exists(): font_manager.fontManager.addfont(str(fonts/f))
plt.rcParams["font.family"] = "Vazirmatn"; plt.rcParams["axes.unicode_minus"] = False
SEED = 20261229
PHASES = ["bare", "establishment", "active", "peak", "senescence"]
PH_FA = {"bare": "لخت/آیش", "establishment": "استقرار", "active": "رشد فعال",
         "peak": "اوج پوشش", "senescence": "پیری/پیش‌برداشت"}
WEIGHT = {"bare": 0.0, "establishment": 0.5, "active": 1.0, "peak": 1.0, "senescence": 0.3}

def temporal(M, sign):
    stack = np.dstack([np.roll(M, k, axis=1) for k in (1, 2, 3)]); stack[:, :3, :] = np.nan
    base = np.nanmedian(stack, axis=2); resid = sign*(M-base)
    scale = np.nanmedian(np.abs(resid-np.nanmedian(resid)))*1.4826+1e-6
    return resid/scale

def combined(C, L, RH):
    return 0.5*np.nan_to_num(temporal(C, -1)/(1+RH/0.12)) + 0.5*np.nan_to_num(temporal(L, 1))

def smooth_row(x, t, win=45):
    """time-window median smoothing, NaN-aware"""
    out = np.full_like(x, np.nan, dtype=float)
    ok = np.isfinite(x)
    for j in range(len(x)):
        m = ok & (np.abs(t-t[j]) <= win)
        if m.sum() >= 2: out[j] = np.median(x[m])
    return out

def extract_cycles(nd, cw, t):
    """Harvest = smoothed NDVI falls from >=0.45 to <=0.30 within 75 d (or CWC drop>=0.30).
    Returns harvest indices, phase array."""
    n = len(nd); phase = np.array(["bare"]*n, dtype=object)
    dnd = np.gradient(np.nan_to_num(nd, nan=0.0), t) * 30  # per 30 d
    for j in range(n):
        if not np.isfinite(nd[j]): phase[j] = "bare"; continue
        if nd[j] < 0.20: phase[j] = "bare"
        elif dnd[j] < -0.06 and nd[j] < 0.55: phase[j] = "senescence"
        elif nd[j] >= 0.55 and abs(dnd[j]) <= 0.06: phase[j] = "peak"
        elif nd[j] < 0.40 and dnd[j] > 0.02: phase[j] = "establishment"
        elif dnd[j] > 0.02: phase[j] = "active"
        elif nd[j] >= 0.40: phase[j] = "peak" if dnd[j] > -0.06 else "senescence"
        else: phase[j] = "establishment"
    harvest = []
    j = 0
    while j < n:
        if np.isfinite(nd[j]) and nd[j] >= 0.45:
            k = j+1
            while k < n and t[k]-t[j] <= 75:
                if np.isfinite(nd[k]) and nd[k] <= 0.30:
                    harvest.append(k); j = k; break
                k += 1
        j += 1
    return harvest, phase

def main():
    t0 = time.time()
    fr = pd.read_csv(ROOT/"experiments/applications_and_benchmarks/37_stress_signals/outputs/farm_series_landsat.csv")
    dates = np.sort(fr.date.unique()); dts = pd.to_datetime(dates, format="%Y%m%d")
    t = (dts - dts[0]).days.to_numpy(float); doy = dts.dayofyear.to_numpy(); month = dts.month.to_numpy()
    def mat(col):
        piv = fr.groupby(["farm", "date"])[col].median().unstack().reindex(columns=dates)
        return piv.to_numpy(float), piv.index.to_numpy()
    C, farms = mat("cwc"); L, _ = mat("lst_c"); ND, _ = mat("ndvi"); RH, _ = mat("rmse_hat")
    nf, nd_ = C.shape
    PHASE = np.array([["bare"]*nd_]*nf, dtype=object)
    cycles = []
    for i in range(nf):
        nds = smooth_row(ND[i], t); cws = smooth_row(C[i], t)
        harv, ph = extract_cycles(nds, cws, t)
        PHASE[i] = ph
        bounds = [0] + harv + [nd_-1]
        for a, b in zip(bounds[:-1], bounds[1:]):
            seg_nd = nds[a:b+1]
            if np.isfinite(seg_nd).sum() < 5: continue
            cycles.append(dict(farm=int(farms[i]), start=str(dts[a].date()), end=str(dts[b].date()),
                               length_d=float(t[b]-t[a]), peak_ndvi=float(np.nanmax(seg_nd)),
                               harvest_month=int(dts[b].month) if b in harv else None,
                               complete=bool(b in harv)))
    cyc = pd.DataFrame(cycles); cyc.to_csv(OUT/"farm_cycles.csv", index=False)
    comp = cyc[cyc.complete & (cyc.length_d > 180)]
    phase_share = {p: float(np.mean(PHASE[np.isfinite(C)] == p)) for p in PHASES}

    S = combined(C, L, RH)
    W = np.vectorize(WEIGHT.get)(PHASE).astype(float)
    G = S * W
    # thresholds: ungated global 95th (growing season, as Exp37); gated phase-specific 95th
    grow = (doy >= 120) & (doy <= 300)
    thr_u = np.nanpercentile(S[:, grow], 95)
    thr_phase = {p: float(np.nanpercentile(S[PHASE == p], 95)) if (PHASE == p).sum() > 100 else np.nan
                 for p in PHASES}
    alert_u = S > thr_u
    alert_g = np.zeros_like(alert_u)
    for p in PHASES:
        if p in ("active", "peak", "establishment"):
            alert_g |= (PHASE == p) & (S > thr_phase[p])
    fa_month = []
    for m in range(1, 13):
        cols = month == m; ok = np.isfinite(C[:, cols])
        fa_month.append(dict(month=m, ungated=float(alert_u[:, cols][ok].mean()),
                             gated=float(alert_g[:, cols][ok].mean()), n=int(ok.sum())))
    fa = pd.DataFrame(fa_month); fa.to_csv(OUT/"false_alarm_by_month.csv", index=False)

    # injection, same protocol as Exp37 + all-phase variant
    rng = np.random.default_rng(SEED+5)
    cand = np.argwhere(np.isfinite(C) & grow[None, :] & (C > 0.35)); cand = cand[cand[:, 1] < nd_-1]
    sel = cand[rng.choice(len(cand), size=min(800, len(cand)), replace=False)]
    Ci, Li = C.copy(), L.copy()
    for i, j in sel:
        for k in (j, j+1): Ci[i, k] -= 0.25; Li[i, k] += 3.0
    Si = combined(Ci, Li, RH); Gi = Si * W
    def auc(pos, neg):
        y = np.r_[np.ones(len(pos)), np.zeros(len(neg))]; s = np.r_[pos, neg]; m = np.isfinite(s)
        return float(roc_auc_score(y[m], s[m]))
    neg_u = S[:, grow][np.isfinite(S[:, grow])]
    neg_g = G[:, grow][np.isfinite(G[:, grow])]
    res = dict(
        auc_ungated=auc(np.array([Si[i, j] for i, j in sel]), neg_u),
        auc_gated=auc(np.array([Gi[i, j] for i, j in sel]), neg_g),
        detect1_ungated=float(np.mean(np.array([Si[i, j] for i, j in sel]) > thr_u)),
        detect1_gated=float(np.mean([alert_g[i, j] or (Si[i, j] > thr_phase.get(PHASE[i, j], np.inf)
                                    and PHASE[i, j] in ("active", "peak", "establishment"))
                                    for i, j in sel])),
    )
    # AUC by phase of injected point (negatives = same phase)
    by_phase = {}
    for p in PHASES:
        selp = [(i, j) for i, j in sel if PHASE[i, j] == p]
        if len(selp) >= 20:
            negp = S[PHASE == p]; negp = negp[np.isfinite(negp)]
            by_phase[p] = dict(n=len(selp), auc_ungated=auc(np.array([Si[i, j] for i, j in selp]), negp))
    summary = dict(seed=SEED, runtime_s=round(time.time()-t0, 1), n_farms=int(nf), n_dates=int(nd_),
                   phase_share={k: round(v, 3) for k, v in phase_share.items()},
                   cycles_total=int(len(cyc)), cycles_complete=int(len(comp)),
                   cycle_length_median_d=float(comp.length_d.median()) if len(comp) else None,
                   cycle_length_iqr=[float(comp.length_d.quantile(.25)), float(comp.length_d.quantile(.75))] if len(comp) else None,
                   harvest_month_counts=comp.harvest_month.value_counts().sort_index().to_dict() if len(comp) else {},
                   cycles_per_farm_median=float(comp.groupby("farm").size().median()) if len(comp) else None,
                   thr_ungated=float(thr_u), thr_phase=thr_phase, **res, auc_by_phase=by_phase,
                   fa_winter_spring_ungated=float(fa[fa.month.isin([12,1,2,3,4])].ungated.mean()),
                   fa_winter_spring_gated=float(fa[fa.month.isin([12,1,2,3,4])].gated.mean()),
                   fa_summer_ungated=float(fa[fa.month.isin([6,7,8,9])].ungated.mean()),
                   fa_summer_gated=float(fa[fa.month.isin([6,7,8,9])].gated.mean()))
    json.dump(summary, open(OUT/"summary.json", "w"), indent=1, ensure_ascii=False)
    pd.DataFrame([dict(farm=int(farms[i]), date=str(dts[j].date()), phase=PHASE[i, j],
                       score=float(S[i, j]), gated=float(G[i, j]))
                  for i in range(0, nf, 7) for j in range(nd_) if np.isfinite(C[i, j])]).to_csv(
        OUT/"phase_sample.csv", index=False)
    make_figs(C, ND, L, S, PHASE, dts, t, fa, summary, farms)
    print(json.dumps(summary, indent=1, ensure_ascii=False))

def make_figs(C, ND, L, S, PHASE, dts, t, fa, summary, farms):
    colors = {"bare": "#c9b896", "establishment": "#a8c686", "active": "#4c956c",
              "peak": "#1b4332", "senescence": "#d9a05b"}
    # pick 3 farms with many cycles / varied
    counts = [len(set(PHASE[i])) for i in range(C.shape[0])]
    picks = [int(np.argmax(np.isfinite(C).sum(1))), 10, 200]
    fig, axes = plt.subplots(3, 1, figsize=(13, 9), sharex=True)
    sel = (dts.year >= 2018) & (dts.year <= 2024)
    for ax, i in zip(axes, picks):
        for j in np.where(sel)[0]:
            ax.axvspan(dts[j], dts[min(j+1, len(dts)-1)], color=colors[PHASE[i, j]], alpha=.35, lw=0)
        ax.plot(dts[sel], ND[i, sel], ".", ms=3, color="#1b4332", label="NDVI")
        ax.plot(dts[sel], C[i, sel], ".", ms=3, color="#b5651d", label="آب کانوپی (kg/m²)")
        ax.set_ylabel(f"مزرعه {farms[i]}"); ax.grid(alpha=.3); ax.legend(fontsize=8, loc="upper left")
    from matplotlib.patches import Patch
    axes[0].legend(handles=[Patch(color=colors[p], label=PH_FA[p]) for p in PHASES], ncol=5, fontsize=9,
                   loc="upper center", bbox_to_anchor=(.5, 1.28))
    axes[0].set_title("چرخه کاشت تا برداشت و فاز فنولوژی سه مزرعه نمونه (پس‌زمینه = فاز)", pad=55)
    fig.tight_layout(); fig.savefig(FIG/"fig1-fa-farm-cycles-phases.png", dpi=150); plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))
    shares = [summary["phase_share"][p]*100 for p in PHASES]
    axes[0].bar([PH_FA[p] for p in PHASES], shares, color=[colors[p] for p in PHASES])
    for x, v in enumerate(shares): axes[0].text(x, v+1, f"{v:.0f}٪", ha="center")
    axes[0].set_title("سهم فازها در کل مشاهده‌ها"); axes[0].set_ylabel("درصد"); axes[0].tick_params(axis="x", rotation=30, labelsize=8)
    axes[1].plot(fa.month, fa.ungated*100, "o-", label="بدون گیت فاز", color="#b03a3a")
    axes[1].plot(fa.month, fa.gated*100, "o-", label="با گیت فاز", color="#1b4332")
    axes[1].set_xticks(range(1, 13)); axes[1].set_xlabel("ماه میلادی"); axes[1].set_ylabel("نرخ هشدار (٪)")
    axes[1].set_title("نرخ هشدار واقعی به تفکیک ماه"); axes[1].legend(); axes[1].grid(alpha=.3)
    labels = ["بدون گیت", "با گیت فاز"]; vals = [summary["auc_ungated"], summary["auc_gated"]]
    axes[2].bar(labels, vals, color=["#b03a3a", "#1b4332"]); axes[2].set_ylim(.5, 1)
    for x, v in enumerate(vals): axes[2].text(x, v+.01, f"{v:.3f}", ha="center")
    axes[2].set_title("AUC تزریق مصنوعی (فصل رشد)"); axes[2].set_ylabel("AUC")
    fig.tight_layout(); fig.savefig(FIG/"fig2-fa-phase-gating.png", dpi=150); plt.close(fig)

if __name__ == "__main__":
    main()
