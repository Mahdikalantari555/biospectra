"""Heuristic-learning general temporal growth-phase index (Exp39).

Rule iterations v1 (NDVI only) -> v2 (+CWC/NDWI cover) -> v3 (+LST anomaly,
duration/hysteresis). Plain idea: low+staying low=rest, rising=early growth,
high+staying high=peak, direct fall from high=decline/harvest.
"""
import json, time
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parents[1] / "outputs"
SEED = 20261229

def norm01(x, lo, hi):
    return np.clip((x - lo) / max(hi - lo, 1e-6), 0, 1)

def add_features(df):
    df = df.sort_values(["farm", "dt"]).copy()
    df["lst_anom"] = df["lst_c"] - df.groupby("dt")["lst_c"].transform("median")
    parts = []
    for farm, g in df.groupby("farm", sort=False):
        g = g.copy()
        for col in ["ndvi", "cwc", "ndwi"]:
            sm = g[col].rolling(3, center=True, min_periods=1).median()
            g[col + "_s"] = sm
            g["L_" + col] = norm01(sm, sm.quantile(0.10), sm.quantile(0.90))
        g["cover"] = 0.5 * g["L_ndvi"] + 0.3 * g["L_cwc"] + 0.2 * g["L_ndwi"]
        days = (g["dt"] - g["dt"].iloc[0]).dt.days.to_numpy(float)
        for name, col in [("slope_ndvi", "L_ndvi"), ("slope_cover", "cover")]:
            v = g[col].to_numpy(float); s = np.zeros(len(g))
            j = 0
            for i in range(len(g)):
                while days[i] - days[j] > 60 and j < i: j += 1
                dt = max(days[i] - days[j], 1.0)
                s[i] = (v[i] - v[j]) / dt * 30.0  # per 30 days
            g[name] = s
        g["cover_prev_max"] = g["cover"].rolling(6, min_periods=1).max()
        parts.append(g)
    return pd.concat(parts, ignore_index=True)

def classify(df, version):
    L = df["L_ndvi"] if version == 1 else df["cover"]
    s = df["slope_ndvi"] if version == 1 else df["slope_cover"]
    state = np.full(len(df), "peak", dtype=object)
    state[(L < 0.30) & (s.abs() <= 0.06)] = "rest"
    state[(s > 0.07) & (L < 0.80)] = "rising"
    state[(L >= 0.62) & (s >= -0.06)] = "peak"
    state[(s < -0.07) & (df["cover_prev_max"] > 0.55)] = "decline"
    state[(L < 0.22) & (s <= 0.02)] = "rest"
    if "ndvi_s" in df:  # absolute floor: relative norm alone invents cycles on bare soil
        state[df["ndvi_s"].to_numpy() < 0.25] = "rest"
        state[(df["ndvi_s"].to_numpy() < 0.45) & (state == "peak")] = "rising"
    if version >= 3:
        # hot + low cover = bare/rest even if slope noisy; cool + falling = decline
        state[(L < 0.35) & (df["lst_anom"] > 2.0) & (s > -0.12)] = "rest"
        state[(s < -0.05) & (L > 0.35) & (df["cover_prev_max"] > 0.65)] = "decline"
    return state

def phase_index(df):
    """Continuous 0..1: cover level nudged by momentum. 0=rest, ~0.5=rising/declining mid, 1=peak."""
    m = np.tanh(df["slope_cover"] / 0.10)
    return np.clip(df["cover"] + 0.15 * m, 0, 1), m

MAP38 = {"bare": "rest", "establishment": "rising", "active": "rising",
         "peak": "peak", "senescence": "decline"}

def main():
    t0 = time.time(); OUT.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(ROOT / "experiments/applications_and_benchmarks/37_stress_signals/outputs/farm_series_landsat.csv",
                     parse_dates=["dt"])
    df = add_features(df)
    for v in (1, 2, 3):
        df[f"state_v{v}"] = classify(df, v)
    df["gpi"], df["momentum"] = phase_index(df)
    # duration in state (observations)
    df["run"] = df.groupby(["farm", (df["state_v3"] != df.groupby("farm")["state_v3"].shift()).cumsum()]).cumcount() + 1

    ph = pd.read_csv(ROOT / "experiments/applications_and_benchmarks/38_phenology_cycles/outputs/phase_sample.csv", parse_dates=["date"])
    m = ph.merge(df, left_on=["farm", "date"], right_on=["farm", "dt"], how="inner")
    m["ref"] = m["phase"].map(MAP38)
    agree = {}
    for v in (1, 2, 3):
        agree[f"v{v}"] = float((m[f"state_v{v}"] == m["ref"]).mean())
        agree[f"v{v}_heldout_farms"] = float((m.loc[m.farm % 2 == 1, f"state_v{v}"] == m.loc[m.farm % 2 == 1, "ref"]).mean())
        agree[f"v{v}_heldout_years"] = float((m.loc[m.date_x.dt.year > 2020, f"state_v{v}"] == m.loc[m.date_x.dt.year > 2020, "ref"]).mean())
    conf = pd.crosstab(m["ref"], m["state_v3"], normalize="index").round(3)
    conf.to_csv(OUT / "confusion_v3.csv")

    # harvest timing: decline onset vs Exp38 cycle end
    cyc = pd.read_csv(ROOT / "experiments/applications_and_benchmarks/38_phenology_cycles/outputs/farm_cycles.csv", parse_dates=["start", "end"])
    cyc = cyc[cyc.complete == True]  # noqa: E712
    onsets = df[(df.state_v3 == "decline") & (df.groupby("farm").state_v3.shift() != "decline")]
    errs, hit = [], 0
    onset_by_farm = {f: g.dt.to_numpy() for f, g in onsets.groupby("farm")}
    for r in cyc.itertuples():
        cand = onset_by_farm.get(r.farm, np.array([], dtype="datetime64[ns]"))
        if len(cand) == 0: continue
        d = np.abs((cand - np.datetime64(r.end)).astype("timedelta64[D]").astype(float))
        if d.min() <= 90:
            hit += 1; errs.append(float(((cand[d.argmin()] - np.datetime64(r.end)) / np.timedelta64(1, "D"))))
    harvest = {"cycles": int(len(cyc)), "matched_90d_share": hit / max(len(cyc), 1),
               "median_err_d": float(np.median(errs)) if errs else None,
               "mae_d": float(np.mean(np.abs(errs))) if errs else None}

    # candidate crops from Exp28 monthly profiles: same rule on NDVI profile
    cl = pd.read_csv(ROOT / "experiments/robustness/28_crop_generalization/outputs/clusters.csv")
    months = [1, 3, 4, 6, 8, 10, 12]
    rows = []
    for r in cl.itertuples():
        prof = np.array([float(x) for x in str(r.profile).split(";")])  # 9 pts Jan..Dec-ish
        x = np.linspace(1, 12, len(prof)); nd = np.interp(np.arange(1, 13), x, prof)
        L = norm01(nd, np.quantile(nd, 0.1), np.quantile(nd, 0.9))
        s = np.gradient(L)  # per month
        fake = pd.DataFrame({"L_ndvi": L, "cover": L, "slope_ndvi": s, "slope_cover": s,
                             "cover_prev_max": pd.Series(L).rolling(4, min_periods=1).max(),
                             "lst_anom": 0.0, "ndvi_s": nd})
        st = classify(fake, 2)
        rows.append({"cluster": r.cluster, "candidate": r.candidate, "area_ha": r.area_ha,
                     **{f"m{mm}": st[mm - 1] for mm in range(1, 13)}})
    crops = pd.DataFrame(rows); crops.to_csv(OUT / "crop_candidate_states.csv", index=False)

    # stress gating proxy on phase_sample score: winter/spring alert rate
    thr = 0.8172926692477386
    ws = m[m.date_x.dt.month.isin([12, 1, 2, 3, 4])]
    gate = {}
    for name, mask in [("ungated", np.ones(len(ws), bool)),
                       ("exp38_gate", ws.phase.isin(["establishment", "active", "peak"]).to_numpy()),
                       ("index_gate", ws.state_v3.isin(["rising", "peak"]).to_numpy())]:
        gate[name] = float(((ws.score > thr).to_numpy() & mask).mean())

    df[["farm", "dt", "ndvi", "cwc", "ndwi", "lst_c", "lst_anom", "cover", "slope_cover",
        "momentum", "gpi", "state_v1", "state_v2", "state_v3", "run"]].to_csv(
        OUT / "farm_phase_index.csv", index=False)
    summary = {"seed": SEED, "runtime_s": round(time.time() - t0, 1), "n_rows": int(len(df)),
               "agreement_exp38": agree, "harvest_timing": harvest, "winter_spring_alert": gate,
               "state_share_v3": df.state_v3.value_counts(normalize=True).round(3).to_dict()}
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
