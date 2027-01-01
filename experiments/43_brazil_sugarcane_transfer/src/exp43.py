#!/usr/bin/env python3
"""Exp43: Brazil sugarcane 4TU (Molijn, Capivari 2014-2015) transfer test.

Ground: destructive leaf/stalk/whole-plant fresh mass + wet-basis water %
(oven 65C/72h) at ESUBs, LAI (LICOR-2000), cane density, GPS coords.
Constructed leaf CWC (kg/m2) = leaf fresh mass per stalk x leaf wet
fraction x cane density (stalks/row/m) / row spacing (m).
Row spacing: readme LAI-validation plot = two rows 0.9+1.5 m over 2.4 m
width -> paired rows, mean spacing 1.2 m (sensitivity 1.0/1.5 reported).
EWT = CWC / LAI where same-date LAI exists. Whole-plant water per area
also constructed for definition contrast (includes stalk; NOT the model
target). No retraining on Brazil: Landsat path = Exp36/37 synthetic-trained
ensemble procedure (paired PROSAIL synthetic, seeds as Exp37), flag
recalibrated on synthetic exactly as Exp37. Sentinel-2 frozen D+nob11
bundle run on the only two 2015 L2A dates as secondary check.
Transfer test only; no Khuzestan accuracy claim; no pixel masking.
"""
import importlib.util, json, re, sys, time, urllib.parse, urllib.request, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
import numpy as np, pandas as pd
from scipy.optimize import nnls
from scipy.spatial import cKDTree
from scipy.stats import spearmanr, pearsonr

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/43_brazil_sugarcane_transfer"
OUT = EXP / "outputs"; FIG = EXP / "figures"
DATA = HOME / "workspace/RS/Thesis/data/brazil-sugarcane-4tu"
EXT = DATA / "extracted/Ground Observations/Measurements"
SEED = 20261229
ROW_SPACING = 1.2

def load(name, path):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s); sys.modules[name] = m
    s.loader.exec_module(m); return m

e36 = load("e36", REPO / "experiments/applications_and_benchmarks/36_landsat_stress/src/landsat_stress.py")

# ---------- xlsx parsing (reuse Exp36 parser) ----------
read_xlsx_sheets = e36.read_xlsx_sheets

def fnum(v):
    try: return float(v)
    except (TypeError, ValueError): return np.nan

COORDS = {  # Biophysics_processed_detailed.xlsx Sheet3
    "F1_B1": (-22.957898, -47.460001), "F1_B2": (-22.959596, -47.458978),
    "F1_B3": (-22.960436, -47.457734), "F2_B": (-22.844007, -47.429205),
    "F3_B": (-22.873565, -47.525621), "F5_B": (-22.893344, -47.514701),
}

def parse_ground():
    # processed biophysics: LAI + cane density per date/field/ESU
    sheets = read_xlsx_sheets(EXT / "Biophysics/Biophysics_processed_detailed.xlsx")
    proc = []
    for r in sheets["Processed"][1:]:
        proc.append(dict(date=r.get("A"), field="F" + str(r.get("B")), esu=str(r.get("C")),
                         cane_density=fnum(r.get("P")), plant_density=fnum(r.get("R")),
                         lai=fnum(r.get("T")), stalk_height=fnum(r.get("J"))))
    proc = pd.DataFrame(proc)
    # weights files
    rows = []
    for f in sorted((EXT / "Biomass and water content").glob("*.xlsx")):
        for sheet, srows in read_xlsx_sheets(f).items():
            if len(srows) < 6: continue
            field = esu = None; collected = None; recs = {}
            for r in srows:
                vals = [r[k] for k in sorted(r)]
                if not vals: continue
                if vals[0] in ("F1", "F2", "F3", "F4", "F5") and len(vals) > 1:
                    field, esu = vals[0], vals[1]
                m = re.search(r"date \((\d{8})", str(vals[0]))
                if m: collected = m.group(1)
                if vals[0] in ("leaves from 8 canes", "stalks from 8 canes") or str(vals[0]).startswith("plant "):
                    # total biomass = col B; % wet content = last numeric col
                    nums = [fnum(v) for v in vals[1:]]
                    wet = [x for x in nums if 40 < x < 95]
                    recs[vals[0]] = dict(total=fnum(vals[1]) if len(vals) > 1 else np.nan,
                                         wet_pct=wet[-1] if wet else np.nan)
            if field and recs:
                rows.append(dict(file=f.name, sheet=sheet, field=field, esu=esu,
                                 collected=collected, recs=recs))
    out = []
    for r in rows:
        leaf = r["recs"].get("leaves from 8 canes", {})
        stalk = r["recs"].get("stalks from 8 canes", {})
        plants = [v for k, v in r["recs"].items() if k.startswith("plant ")]
        # unit: early files grams, later kg. Leaf total >50 -> grams.
        def kg(x): return x / 1000.0 if x == x and x > 50 else x
        leaf_kg, stalk_kg = kg(leaf.get("total", np.nan)), kg(stalk.get("total", np.nan))
        plant_kg = np.nanmedian([kg(p["total"]) for p in plants]) if plants else np.nan
        plant_wet = np.nanmedian([p["wet_pct"] for p in plants]) if plants else np.nan
        # match processed row: same field, ESU B/B1/B2, nearest date <=14d
        esu_key = {"ESUB": "B", "ESUB1": "B1", "ESUB2": "B2"}.get(r["esu"], r["esu"])
        # processed table numbers the 9th-cycle field as 4; weights/GPS call it F5
        proc_field = "F4" if r["field"] == "F5" else r["field"]
        if r["file"].startswith("20151027"):
            r["collected"] = "20151027"  # sheet header 20150927 is a typo; file/photo/processed agree
        cand = proc[(proc.field == proc_field) & (proc.esu == esu_key)].copy()
        cand["dd"] = (pd.to_datetime(cand.date) - pd.to_datetime(r["collected"])).dt.days.abs()
        cand = cand[cand.dd <= 14].sort_values("dd")
        dens = cand.cane_density.iloc[0] if len(cand) and cand.cane_density.notna().any() else np.nan
        if dens != dens:  # fall back to field-date median density
            fd = proc[(proc.field == proc_field)]
            fd = fd[(pd.to_datetime(fd.date) - pd.to_datetime(r["collected"])).dt.days.abs() <= 14]
            dens = fd.cane_density.median()
        lai = cand.lai.iloc[0] if len(cand) else np.nan
        pdens = cand.plant_density.iloc[0] if len(cand) else np.nan
        if pdens != pdens:
            fd = proc[(proc.field == proc_field)]
            fd = fd[(pd.to_datetime(fd.date) - pd.to_datetime(r["collected"])).dt.days.abs() <= 14]
            pdens = fd.plant_density.median()
        coord_key = f"{r['field']}_{esu_key}"
        lat, lon = COORDS.get(coord_key, (np.nan, np.nan))
        cwc_leaf = (leaf_kg / 8.0) * (leaf.get("wet_pct", np.nan) / 100.0) * dens / ROW_SPACING \
            if leaf_kg == leaf_kg else np.nan
        cwc_plant = plant_kg * (plant_wet / 100.0) * pdens / ROW_SPACING \
            if plant_kg == plant_kg and pdens == pdens else np.nan
        out.append(dict(date=r["collected"], field=r["field"], esu=r["esu"], lat=lat, lon=lon,
                        leaf_fresh_8canes_kg=leaf_kg, leaf_wet_pct=leaf.get("wet_pct"),
                        stalk_fresh_8canes_kg=stalk_kg, stalk_wet_pct=stalk.get("wet_pct"),
                        plant_fresh_median_kg=plant_kg, plant_wet_pct=plant_wet,
                        cane_density=dens, plant_density=pdens, lai=lai,
                        cwc_leaf_kg_m2=cwc_leaf, cwc_plant_kg_m2=cwc_plant,
                        ewt_g_cm2=(cwc_leaf / lai * 0.1) if lai == lai and lai > 0 else np.nan,
                        source_file=r["file"], sheet=r["sheet"]))
    return pd.DataFrame(out).sort_values(["date", "field", "esu"]).reset_index(drop=True)

# ---------- MPC STAC extraction ----------
def stac_search(collection, bbox, dt, limit=100):
    body = json.dumps({"collections": [collection], "bbox": bbox, "datetime": dt,
                       "limit": limit}).encode()
    req = urllib.request.Request("https://planetarycomputer.microsoft.com/api/stac/v1/search",
                                 data=body, headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=90))["features"]

_sign_cache = {}
def signed(href):
    if href not in _sign_cache:
        u = "https://planetarycomputer.microsoft.com/api/sas/v1/sign?href=" + urllib.parse.quote(href, safe="")
        _sign_cache[href] = json.load(urllib.request.urlopen(u, timeout=90))["href"]
    return _sign_cache[href]

def window_median(href, lat, lon, half=1, scale=1.0, offset=0.0, qa_href=None):
    import rasterio
    from rasterio.windows import Window
    from rasterio.warp import transform
    with rasterio.open(signed(href)) as s:
        x, y = transform("EPSG:4326", s.crs, [lon], [lat])
        r, c = s.index(x[0], y[0])
        w = s.read(1, window=Window(c - half, r - half, 2 * half + 1, 2 * half + 1)).astype(float)
    clear = np.ones(w.shape, bool)
    if qa_href:
        with rasterio.open(signed(qa_href)) as s:
            x, y = transform("EPSG:4326", s.crs, [lon], [lat])
            r, c = s.index(x[0], y[0])
            qa = s.read(1, window=Window(c - half, r - half, 2 * half + 1, 2 * half + 1)).astype(int)
        clear = ((qa >> 6) & 1) == 1  # QA_PIXEL clear bit
    vals = w[clear & (w != 0)]
    if len(vals) == 0: return np.nan, 0.0
    return float(np.median(vals) * scale + offset), float(clear.mean())

L_ASSETS = ["blue", "green", "red", "nir08", "swir16", "swir22"]

def landsat_match(ground):
    bbox = [-47.53, -22.98, -47.41, -22.83]
    feats = stac_search("landsat-c2-l2", bbox, "2014-10-01T00:00:00Z/2015-11-30T23:59:59Z", 200)
    feats = [f for f in feats if f["properties"].get("platform") == "landsat-8"]
    rows = []
    for _, g in ground.iterrows():
        gd = pd.to_datetime(g.date)
        cands = sorted(feats, key=lambda f: abs((pd.to_datetime(f["properties"]["datetime"]).tz_localize(None) - gd).days))
        best = None
        for f in cands[:10]:
            dt_days = (pd.to_datetime(f["properties"]["datetime"]).tz_localize(None) - gd).days
            if abs(dt_days) > 32: continue
            qa = f["assets"]["qa_pixel"]["href"]
            _, clear_frac = window_median(qa, g.lat, g.lon, half=1, qa_href=qa)
            score = abs(dt_days) + (0 if clear_frac >= 0.5 else 100)
            if best is None or score < best[0]:
                best = (score, f, dt_days, clear_frac)
        if best is None:
            rows.append(dict(scene=None)); continue
        _, f, dt_days, clear_frac = best
        rec = dict(scene=f["id"], scene_date=f["properties"]["datetime"][:10],
                   dt_days=int(dt_days), scene_cloud=f["properties"].get("eo:cloud_cover"),
                   clear_frac_3x3=clear_frac)
        qa = f["assets"]["qa_pixel"]["href"]
        for i, a in enumerate(L_ASSETS):
            rec[f"r{i}"], _ = window_median(f["assets"][a]["href"], g.lat, g.lon,
                                            scale=0.0000275, offset=-0.2, qa_href=qa)
        lst, _ = window_median(f["assets"]["lwir11"]["href"], g.lat, g.lon,
                               scale=0.00341802, offset=149.0, qa_href=qa)
        rec["lst_c"] = lst - 273.15
        rows.append(rec)
        print("landsat", g.date, g.field, g.esu, rec["scene"], "dt", dt_days, "clear", round(clear_frac, 2))
    return pd.concat([ground.reset_index(drop=True), pd.DataFrame(rows)], axis=1)

def sentinel2_match(ground):
    bbox = [-47.53, -22.98, -47.41, -22.83]
    feats = stac_search("sentinel-2-l2a", bbox, "2015-06-23T00:00:00Z/2015-12-31T23:59:59Z", 50)
    print("S2 scenes", [(f["id"], f["properties"].get("eo:cloud_cover")) for f in feats])
    bands = ["B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B11", "B12"]
    rows = []
    for _, g in ground.iterrows():
        gd = pd.to_datetime(g.date)
        cands = [f for f in feats if abs((pd.to_datetime(f["properties"]["datetime"]).tz_localize(None) - gd).days) <= 45]
        if not cands:
            rows.append(dict(s2_scene=None)); continue
        f = min(cands, key=lambda f: abs((pd.to_datetime(f["properties"]["datetime"]).tz_localize(None) - gd).days))
        rec = dict(s2_scene=f["id"], s2_date=f["properties"]["datetime"][:10],
                   s2_dt_days=int((pd.to_datetime(f["properties"]["datetime"]).tz_localize(None) - gd).days),
                   s2_cloud=f["properties"].get("eo:cloud_cover"))
        for b in bands:
            asset = f["assets"].get(b) or f["assets"].get(b.lower())
            if asset is None: rec["s2_" + b] = np.nan; continue
            rb = (asset.get("raster:bands") or [{}])[0]
            rec["s2_" + b], _ = window_median(asset["href"], g.lat, g.lon, half=1,
                                              scale=rb.get("scale", 0.0001), offset=rb.get("offset", 0.0))
        rows.append(rec)
        print("s2", g.date, g.field, rec["s2_scene"], rec["s2_dt_days"])
    return pd.concat([ground.reset_index(drop=True), pd.DataFrame(rows)], axis=1)

def metrics(obs, pred, rmse_hat=None):
    m = np.isfinite(obs) & np.isfinite(pred)
    obs, pred = np.asarray(obs)[m], np.asarray(pred)[m]
    if len(obs) < 3: return dict(n=int(len(obs)))
    slope, intercept = np.polyfit(obs, pred, 1)
    d = dict(n=int(len(obs)), rmse=float(np.sqrt(np.mean((pred - obs) ** 2))),
             bias=float(np.mean(pred - obs)), mae=float(np.mean(np.abs(pred - obs))),
             slope_pred_on_obs=float(slope), intercept=float(intercept),
             spearman=float(spearmanr(obs, pred).statistic),
             pearson=float(pearsonr(obs, pred).statistic),
             obs_mean=float(obs.mean()), pred_mean=float(pred.mean()),
             obs_range=[float(obs.min()), float(obs.max())])
    if rmse_hat is not None:
        rh = np.asarray(rmse_hat)[m]
        d["coverage90"] = float(np.mean(np.abs(pred - obs) <= 1.645 * rh))
        d["mean_rmse_hat"] = float(np.mean(rh))
    return d

def main():
    t0 = time.time(); OUT.mkdir(parents=True, exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)
    ground = parse_ground()
    print(ground.to_string())
    ground.to_csv(OUT / "ground_constructed.csv", index=False)

    df = landsat_match(ground)
    # Exp37 Landsat path, no Brazil retraining
    z = np.load(REPO / "experiments/applications_and_benchmarks/36_landsat_stress/outputs/paired_synthetic.npz")
    x_l = np.vstack([z["x_l8"], z["x_l9"]]); y = np.vstack([z["y"], z["y"]])
    rng = np.random.default_rng(SEED); idx = rng.permutation(len(x_l))
    tr, te = idx[:30000], idx[30000:]
    p_te, _ = e36.train_eval(x_l[tr], y[tr], x_l[te], y[te], "l", seed0=7)
    ref, ref_y = x_l[tr][::4], y[tr][::4]
    mu, sdv = ref.mean(0), ref.std(0) + 1e-6
    tree = cKDTree((ref - mu) / sdv)
    dist, nn = tree.query((x_l[te] - mu) / sdv, k=40)
    spread = ref_y[nn, 2].std(1); disagree = np.abs(p_te[:, 0] - ref_y[nn, 2].mean(1))
    A = np.column_stack([spread ** 2, np.maximum(dist[:, 0] - 0.05, 0) ** 2, disagree ** 2, np.ones(len(te))])
    coef, _ = nnls(A, (p_te[:, 0] - y[te, 2]) ** 2)
    synth_cover = float(np.mean(np.abs(p_te[:, 0] - y[te, 2]) <= 1.645 * np.sqrt(A @ coef)))
    print("flag coef", coef, "synth cover", synth_cover)

    Xf = np.clip(df[[f"r{i}" for i in range(6)]].to_numpy(float), 0.001, None)
    p, ens_sd = e36.train_eval(x_l, y, Xf, None, "l", seed0=99)
    dist, nn = tree.query((Xf - mu) / sdv, k=40)
    spread = ref_y[nn, 2].std(1); disagree = np.abs(p[:, 0] - ref_y[nn, 2].mean(1))
    A = np.column_stack([spread ** 2, np.maximum(dist[:, 0] - 0.05, 0) ** 2, disagree ** 2, np.ones(len(df))])
    df["cwc_pred"], df["rmse_hat"] = p[:, 0], np.sqrt(A @ coef)
    df["flag"] = np.where(df.rmse_hat <= 0.12, "good", np.where(df.rmse_hat <= 0.18, "caution", "uncertain"))
    b, g_, r_, nir, s1, s2 = [Xf[:, i] for i in range(6)]
    df["ndvi"] = (nir - r_) / (nir + r_ + 1e-6); df["ndwi"] = (nir - s1) / (nir + s1 + 1e-6)
    df.to_csv(OUT / "matchups_landsat.csv", index=False)
    print(df[["date", "field", "esu", "scene_date", "dt_days", "cwc_leaf_kg_m2", "cwc_pred",
              "rmse_hat", "flag", "lst_c", "ndvi", "ndwi", "lai", "ewt_g_cm2"]].to_string())

    qc = df[(df.ewt_g_cm2.between(0.003, 0.04)) | df.ewt_g_cm2.isna()]
    summary = dict(
        row_spacing_m=ROW_SPACING, synth_flag_cover90=synth_cover, flag_coef=coef.tolist(),
        landsat_all=metrics(df.cwc_leaf_kg_m2, df.cwc_pred, df.rmse_hat),
        landsat_dt16=metrics(df[df.dt_days.abs() <= 16].cwc_leaf_kg_m2,
                             df[df.dt_days.abs() <= 16].cwc_pred, df[df.dt_days.abs() <= 16].rmse_hat),
        landsat_qc_ewt=metrics(qc.cwc_leaf_kg_m2, qc.cwc_pred, qc.rmse_hat),
        landsat_vs_plant_water=metrics(df.cwc_plant_kg_m2, df.cwc_pred),
        flag_shares=df.flag.value_counts(normalize=True).round(3).to_dict(),
        spacing_sensitivity={str(s): metrics(df.cwc_leaf_kg_m2 * ROW_SPACING / s, df.cwc_pred)
                             for s in (1.0, 1.5)},
        lst_vs_pred_cwc=metrics(df.lst_c, df.cwc_pred),
        lst_vs_leaf_wet_pct=metrics(df.leaf_wet_pct, df.lst_c),
        lst_vs_ground_cwc=metrics(df.cwc_leaf_kg_m2, df.lst_c),
        ndwi_vs_ground=metrics(df.cwc_leaf_kg_m2, df.ndwi),
        ndvi_vs_ground=metrics(df.cwc_leaf_kg_m2, df.ndvi),
        lai_vs_ground_cwc=metrics(df.cwc_leaf_kg_m2, df.lai),
        runtime_s=round(time.time() - t0, 1))
    # Sentinel-2 frozen bundle secondary
    try:
        df2 = sentinel2_match(ground)
        sys.path.insert(0, str(REPO / "experiments/robustness/35_frozen_bundle_d_nob11/src"))
        from inference import load_bundle
        model = load_bundle(str(REPO / "experiments/robustness/35_frozen_bundle_d_nob11/outputs/bundle"))
        bands = ["B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B11", "B12"]
        sub = df2[df2.s2_scene.notna()].copy()
        if len(sub):
            X = np.clip(sub[["s2_" + b for b in bands]].to_numpy(float), 0.001, None)
            out = model.predict(X)
            sub["s2_cwc_pred"] = out["cwc"]; sub["s2_flag"] = out["flag"]
            sub["s2_rmse_hat"] = (out["cwc_hi"] - out["cwc_lo"]) / (2 * 1.645)
            summary["sentinel2_frozen"] = metrics(sub.cwc_leaf_kg_m2, sub.s2_cwc_pred, sub.s2_rmse_hat)
            summary["sentinel2_rows"] = sub[["date", "field", "esu", "s2_date", "s2_dt_days",
                                             "cwc_leaf_kg_m2", "s2_cwc_pred", "s2_flag"]].round(3).to_dict("records")
        df2.to_csv(OUT / "matchups_sentinel2.csv", index=False)
    except Exception as e:
        summary["sentinel2_error"] = repr(e); print("S2 failed", e)
    json.dump(summary, open(OUT / "summary.json", "w"), indent=1, ensure_ascii=False)
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    make_fig(df, summary)

def make_fig(df, summary):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
    for fn in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
        if (fonts / fn).exists(): font_manager.fontManager.addfont(str(fonts / fn))
    plt.rcParams["font.family"] = "Vazirmatn"
    d = df[np.isfinite(df.cwc_leaf_kg_m2) & np.isfinite(df.cwc_pred)].copy()
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    ax = axes[0]
    ax.errorbar(d.cwc_leaf_kg_m2, d.cwc_pred, yerr=1.645 * d.rmse_hat, fmt="o", ms=6,
                ecolor="gray", capsize=3, color="#1b7f5a")
    lim = [0, 3.2]  # 7.21 outlier annotated, not hidden
    ax.plot(lim, lim, "k--", lw=1); ax.set_xlim(lim); ax.set_ylim(lim)
    for _, r in d.iterrows():
        ax.annotate(f"{r.field}\n{r.date[2:4]}-{r.date[4:6]}", (r.cwc_leaf_kg_m2, r.cwc_pred),
                    fontsize=7, xytext=(3, 3), textcoords="offset points")
    ax.annotate("F1 15-09: زمینی ۷٫۲۱ (پرت)", (1.9, 0.85), fontsize=8, ha="center")
    m = summary["landsat_all"]
    ax.set_xlabel("آب برگ زمینی ساخته‌شده (kg/m²)"); ax.set_ylabel("برآورد لندست (kg/m²)")
    ax.set_title(f"آزمون انتقال نیشکر برزیل\nn={m['n']}  RMSE={m['rmse']:.3f}  سوگیری={m['bias']:+.3f}  اسپیرمن={m['spearman']:.2f}")
    ax = axes[1]
    d2 = d.sort_values("date")
    ax.plot(pd.to_datetime(d2.date), d2.cwc_leaf_kg_m2, "o-", label="زمینی (برگ)")
    ax.plot(pd.to_datetime(d2.date), d2.cwc_pred, "s-", label="برآورد لندست")
    ax.plot(pd.to_datetime(d2.date), d2.cwc_plant_kg_m2, "^--", label="آب کل گیاه (با ساقه)")
    ax.set_ylabel("kg/m²"); ax.set_title("سری زمانی نمونه‌های زمینی"); ax.legend(fontsize=8)
    ax.tick_params(axis="x", rotation=30)
    ax = axes[2]
    ax.scatter(d.lst_c, d.cwc_pred, c="#c0392b", label="برآورد CWC")
    ax.scatter(d.lst_c, d.cwc_leaf_kg_m2, c="#1b7f5a", marker="s", label="زمینی CWC")
    ax.set_xlabel("دمای سطح لندست (°C)"); ax.set_ylabel("CWC (kg/m²)")
    ax.set_title("دمای سطح در برابر آب کانوپی"); ax.legend(fontsize=8); ax.set_ylim(-0.3, 3.2)
    ax.annotate("زمینی ۷٫۲۱ (پرت)", (25.07, 3.0), fontsize=8, ha="center")
    for ax in axes: ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "fig1-fa-brazil-transfer.png", dpi=200)
    print("fig saved")

if __name__ == "__main__":
    main()
