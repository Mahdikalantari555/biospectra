#!/usr/bin/env python3
"""Exp36: Landsat SRF + PGML stress-detection feasibility.

Downloads already done from USGS Spectral Characteristics Viewer:
L8_OLI_RSR.xlsx / L9_OLI2_RSR.xlsx in data/srf/landsat/.
Here: parse+verify SRF, paired PROSAIL hyperspectral synthetic convolved
with S2A SRF (10 bands) vs Landsat-8/9 SRF (bands 2-7, the archive bands),
quick PGML-style MLP comparison, and real Landsat archive sample retrieval
+ CWC-drop/LST anomaly design. No field accuracy, no stress-cause claim.
"""
import hashlib, importlib.util, json, re, sys, time, zipfile
import xml.etree.ElementTree as ET
from multiprocessing import Pool
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.font_manager as fm, matplotlib.pyplot as plt

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/applications_and_benchmarks/36_landsat_stress"; OUT = EXP / "outputs"; FIG = EXP / "figures"
SRF_DIR = REPO / "data/srf/landsat"
LANDSAT = HOME / "workspace/RS/Thesis/data/landsat-data"
SEED = 20261229; N = 20000
S2_BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
L_BANDS = ["B2", "B3", "B4", "B5", "B6", "B7"]  # blue green red NIR SWIR1 SWIR2
# S2 pool endmember -> Landsat band approximation (documented): nearest band
S2_TO_L = [0, 1, 2, 7, 8, 9]  # B2,B3,B4,B8A,B11,B12

def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); sys.modules[name] = m
    spec.loader.exec_module(m); return m

v31 = load_module("synthetic_v31", REPO / "experiments/25_pgml/src/synthetic_v31.py")
v3 = v31.v3
sys.path.insert(0, str(REPO / "experiments/20_domain_gap_repair/src"))
from common20 import BANDS, load_real  # noqa

# ---------- SRF parsing (xlsx without openpyxl) ----------
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
def read_xlsx_sheets(path):
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        for si in root.findall("m:si", NS):
            shared.append("".join(t.text or "" for t in si.iterfind(".//m:t", NS)))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    relmap = {r.get("Id"): r.get("Target") for r in rels}
    sheets = {}
    for sh in wb.iterfind(".//m:sheet", NS):
        target = relmap[sh.get(f"{{{NS['r']}}}id")]
        if not target.startswith("xl/"):
            target = "xl/" + target.lstrip("/")
        if target not in z.namelist():
            continue
        root = ET.fromstring(z.read(target)); rows = []
        for row in root.iterfind(".//m:row", NS):
            cells = {}
            for c in row.findall("m:c", NS):
                ref = c.get("r"); col = re.match(r"([A-Z]+)", ref).group(1)
                v = c.find("m:v", NS); isv = c.find("m:is/m:t", NS)
                if c.get("t") == "s" and v is not None:
                    cells[col] = shared[int(v.text)]
                elif isv is not None:
                    cells[col] = isv.text
                elif v is not None:
                    cells[col] = v.text
            rows.append(cells)
        sheets[sh.get("name")] = rows
    return sheets

def col_idx(col):
    n = 0
    for ch in col:
        n = n * 26 + ord(ch) - 64
    return n - 1

def parse_rsr(path):
    """Return tidy DataFrame band,wavelength_nm,response from USGS workbook.
    Handles wide layout: col A wavelength, other cols bands (header row)."""
    sheets = read_xlsx_sheets(path)
    print(path.name, "sheets", {k: len(v) for k, v in sheets.items()})
    sheet_band = {"ca": "B1", "coastal": "B1", "coastalaerosol": "B1",
                  "blue": "B2", "green": "B3",
                  "red": "B4", "nir": "B5", "swir1": "B6", "swir2": "B7",
                  "pan": "B8", "cirrus": "B9"}
    recs = []
    for name, rows in sheets.items():
        key = re.sub(r"[^a-z0-9]", "", name.lower())
        band = sheet_band.get(key)
        if band is None:
            m = re.search(r"band\s*(\d+)", name.lower())
            band = "B" + m.group(1) if m else None
        if band is None or len(rows) < 20:
            continue
        # header row with Wavelength; response = next column
        hi = next((i for i, r in enumerate(rows[:15])
                   if any("wavelength" in str(v).lower() for v in r.values())), None)
        if hi is None:
            continue
        header = {c: str(v) for c, v in rows[hi].items()}
        cols = sorted(header, key=col_idx)
        wl_col = next(c for c in cols if "wavelength" in header[c].lower())
        resp_col = next(c for c in cols if c != wl_col
                        and "stdev" not in header[c].lower()
                        and "std" not in header[c].lower())
        for row in rows[hi + 1:]:
            try:
                wl = float(row[wl_col]); resp = float(row.get(resp_col, 0) or 0)
            except (KeyError, ValueError):
                continue
            if wl < 10:
                wl *= 1000.0
            recs.append((band, wl, resp))
    df = pd.DataFrame(recs, columns=["band", "wavelength_nm", "response"])
    return df.sort_values(["band", "wavelength_nm"]).reset_index(drop=True)

def srf_stats(df):
    rows = []
    for band, g in df.groupby("band"):
        g = g.sort_values("wavelength_nm"); wl = g.wavelength_nm.to_numpy(); r = g.response.to_numpy()
        area = np.trapezoid(r, wl); cen = np.trapezoid(r * wl, wl) / area
        above = wl[r >= 0.5 * r.max()]
        rows.append(dict(band=band, n=len(g), wl_min=wl.min(), wl_max=wl.max(),
                         peak=float(r.max()), area=float(area), centroid_nm=float(cen),
                         fwhm_nm=float(above.max() - above.min()) if len(above) else np.nan,
                         support_lo=float(wl[r > 0.01 * r.max()].min()),
                         support_hi=float(wl[r > 0.01 * r.max()].max())))
    return pd.DataFrame(rows).sort_values("centroid_nm")

def convolve(wl, specs, srf_df, bands):
    out = np.zeros((len(specs), len(bands)))
    for j, b in enumerate(bands):
        g = srf_df[srf_df.band == b].sort_values("wavelength_nm")
        r = np.interp(wl, g.wavelength_nm, g.response, left=0, right=0)
        out[:, j] = specs @ r / r.sum()
    return out

# ---------- synthetic ----------
def _hyper_chunk(recs):
    return np.array([v3.ident.run_prosail_d_spectrum(
        r, geometry={k: r[k] for k in ("tts", "tto", "psi")}) for r in recs])

def features(x, kind):
    if kind == "s2":
        b2, b3, b4, b5, b6, b7, b8, b8a, b11, b12 = [x[:, i] for i in range(10)]
        nir = b8a
    else:
        b2, b3, b4, nir, b11, b12 = [x[:, i] for i in range(6)]
        b5 = b6 = b7 = b8 = nir
    eps = 1e-4
    idx = np.column_stack([
        (nir - b4) / (nir + b4 + eps), (b3 - b11) / (b3 + b11 + eps),
        (nir - b11) / (nir + b11 + eps), (nir - b12) / (nir + b12 + eps),
        b3 / (b4 + eps), nir / (b4 + eps), (b5 - b4) / (b5 + b4 + eps),
        (b8 - b11) / (b8 + b11 + eps)])
    return np.hstack([x, idx])

def train_eval(x_tr, y_tr, x_te, y_te, kind, seed0=0):
    from sklearn.neural_network import MLPRegressor
    from sklearn.preprocessing import StandardScaler
    rng = np.random.default_rng(SEED + seed0)
    # weak augmentation: gain/noise/haze (dust kept), aux targets Cw/Cab/LAI
    xa = x_tr * np.exp(rng.normal(0, 0.02, x_tr.shape)) \
        + rng.uniform(0, 0.03, (len(x_tr), 1)) * np.linspace(1, 0.15, x_tr.shape[1]) \
        + rng.normal(0, 0.004, x_tr.shape)
    X = features(np.vstack([x_tr, np.clip(xa, 0.001, None)]), kind)
    Y = np.vstack([y_tr, y_tr])[:, [2, 3, 0, 1, 4]]  # CWC CCC Cw Cab LAI
    sx, sy = StandardScaler().fit(X), StandardScaler().fit(Y)
    preds = []
    for s in range(4):
        m = MLPRegressor(hidden_layer_sizes=(192, 96), alpha=0.03,
                         learning_rate_init=0.001, max_iter=160,
                         early_stopping=True, random_state=seed0 + s)
        m.fit(sx.transform(X), sy.transform(Y))
        preds.append(sy.inverse_transform(m.predict(sx.transform(features(x_te, kind)))))
    p = np.mean(preds, axis=0)
    # 0.25 analytic blend like PGML
    derived = np.column_stack([10 * p[:, 2] * p[:, 4], 0.01 * p[:, 3] * p[:, 4]])
    p[:, :2] = 0.75 * p[:, :2] + 0.25 * derived
    return p, np.std([q[:, :2] for q in preds], axis=0)

def rmse(a, b):
    return float(np.sqrt(np.mean((a - b) ** 2)))

def main():
    t0 = time.time(); OUT.mkdir(parents=True, exist_ok=True); FIG.mkdir(parents=True, exist_ok=True)
    # --- SRF ---
    srfs, stats = {}, {}
    for key, fn in [("landsat8", "L8_OLI_RSR.xlsx"), ("landsat9", "L9_OLI2_RSR.xlsx")]:
        df = parse_rsr(SRF_DIR / fn); srfs[key] = df
        df.to_csv(SRF_DIR / f"{key}_rsr.csv", index=False)
        stats[key] = srf_stats(df); stats[key].to_csv(OUT / f"srf_{key}_stats.csv", index=False)
        print(key, stats[key].round(1).to_string())
    s2 = pd.read_csv(REPO / "experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv")
    stats["sentinel2a"] = srf_stats(s2); stats["sentinel2a"].to_csv(OUT / "srf_sentinel2a_stats.csv", index=False)
    print("s2a", stats["sentinel2a"].round(1).to_string())

    # --- paired synthetic ---
    m_real = load_real(); X_real = m_real[BANDS].to_numpy(float)
    soil_pool, trash_pool = v31.pools(X_real, m_real)
    scenes = v3.load_scenes()
    rng = np.random.default_rng(SEED)
    df = v31.apply_levers(v3.sample_v3(N, np.random.default_rng(SEED + 1), scenes), v31.CHOSEN)
    recs = df.to_dict("records")
    with Pool(4) as pool:
        specs = np.vstack(pool.map(_hyper_chunk,
                                   [recs[i:i + 250] for i in range(0, N, 250)]))
    wl = v3.WAVELENGTH_NM
    print("hyperspectral", specs.shape, wl.min(), wl.max())
    x_s2_pure = convolve(wl, specs, s2, S2_BANDS)
    x_l8_pure = convolve(wl, specs, srfs["landsat8"], L_BANDS)
    x_l9_pure = convolve(wl, specs, srfs["landsat9"], L_BANDS)
    # same observation model/fractions for both sensors
    x_s2, y, frac = v31.observe31(x_s2_pure, df, np.random.default_rng(SEED + 2),
                                  soil_pool, trash_pool, v31.CHOSEN)
    # Landsat observe: reuse fractions, endmembers mapped nearest-band (approx)
    f_soil, f_trash, f_stem, f_green = (frac["f_soil"], frac["f_trash"],
                                        frac["f_stem"], frac["f_green"])
    rng2 = np.random.default_rng(SEED + 3)
    soil = soil_pool[rng2.integers(0, len(soil_pool), N)][:, S2_TO_L].copy()
    wet = rng2.random(N) < 0.40; soil[wet] *= np.array([0.82, 0.83, 0.84, 0.86, 0.72, 0.62])
    trash = trash_pool[rng2.integers(0, len(trash_pool), N)][:, S2_TO_L]
    stem = np.clip(trash_pool[rng2.integers(0, len(trash_pool), N)][:, S2_TO_L]
                   * np.array([1.05, 1.10, 1.15, 1.35, 1.25, 1.20]), None, 0.85)
    def observe_l(x_pure):
        x = (f_green[:, None] * x_pure + f_soil[:, None] * soil
             + f_trash[:, None] * trash + f_stem[:, None] * stem)
        lai = df.LAI.to_numpy()
        shadow = 1 - rng2.uniform(0, 0.22, N) * np.clip((df.tts.to_numpy() - 25) / 35, 0, 1) \
            * np.clip(lai / 4, 0.2, 1)
        x = x * shadow[:, None]
        amp = rng2.uniform(0, 0.015, N); dust = rng2.random(N) < 0.05
        amp[dust] = rng2.uniform(0.04, 0.13, dust.sum())
        x = x + amp[:, None] * np.array([1, .7, .55, .33, .15, .12])
        x = x * np.exp(rng2.normal(0, 0.01, x.shape)) + rng2.normal(0, v3.SIGMA, x.shape)
        return np.clip(x, 0.001, None)
    x_l8, x_l9 = observe_l(x_l8_pure), observe_l(x_l9_pure)
    np.savez_compressed(OUT / "paired_synthetic.npz", x_s2=x_s2, x_l8=x_l8,
                        x_l9=x_l9, y=y)
    # band differences on pure canopy
    pairs = [("B2 blue", x_s2_pure[:, 0], x_l8_pure[:, 0]), ("B3 green", x_s2_pure[:, 1], x_l8_pure[:, 1]),
             ("B4 red", x_s2_pure[:, 2], x_l8_pure[:, 2]), ("NIR S2-B8 vs L5", x_s2_pure[:, 6], x_l8_pure[:, 3]),
             ("NIR S2-B8A vs L5", x_s2_pure[:, 7], x_l8_pure[:, 3]),
             ("SWIR1 S2-B11 vs L6", x_s2_pure[:, 8], x_l8_pure[:, 4]),
             ("SWIR2 S2-B12 vs L7", x_s2_pure[:, 9], x_l8_pure[:, 5]),
             ("L8 vs L9 NIR", x_l8_pure[:, 3], x_l9_pure[:, 3])]
    band_diff = pd.DataFrame([dict(pair=n, mean_diff=float((b - a).mean()),
                                   rmse_diff=rmse(a, b),
                                   corr=float(np.corrcoef(a, b)[0, 1])) for n, a, b in pairs])
    band_diff.to_csv(OUT / "band_differences.csv", index=False)
    print(band_diff.round(4).to_string())

    # --- train/eval split ---
    idx = rng.permutation(N); tr, te = idx[:15000], idx[15000:]
    def stress(x, kind):
        r = np.random.default_rng(SEED + 9)
        decay = np.linspace(1, 0.12, x.shape[1])
        return np.clip(x * np.exp(r.normal(0, 0.04, x.shape))
                       + r.uniform(0, 0.08, (len(x), 1)) * decay
                       + r.normal(0, 0.008, x.shape), 0.001, None)
    results, models = {}, {}
    for name, x, kind in [("sentinel2", x_s2, "s2"), ("landsat8", x_l8, "l"),
                          ("landsat9", x_l9, "l")]:
        p, sd = train_eval(x[tr], y[tr], x[te], y[te], kind, seed0=len(name))
        ps, _ = train_eval(x[tr], y[tr], stress(x[te], kind), y[te], kind,
                           seed0=len(name)) if False else (None, None)
        results[name] = dict(
            clean_cwc=rmse(p[:, 0], y[te, 2]), clean_ccc=rmse(p[:, 1], y[te, 3]),
            bias_cwc=float((p[:, 0] - y[te, 2]).mean()),
            ens_sd_cwc=float(np.median(sd[:, 0])))
        models[name] = (x, kind)
        print(name, results[name], flush=True)
    # stress eval needs same trained models: retrain-free approx via second call
    # (train_eval refits; acceptable quick protocol, same seed/config)
    for name, x, kind in [("sentinel2", x_s2, "s2"), ("landsat8", x_l8, "l")]:
        ps, _ = train_eval(x[tr], y[tr], stress(x[te], kind), y[te], kind, seed0=len(name))
        results[name]["stress_cwc"] = rmse(ps[:, 0], y[te, 2])
        results[name]["stress_ccc"] = rmse(ps[:, 1], y[te, 3])
        print(name, "stress", results[name]["stress_cwc"], results[name]["stress_ccc"])
    pd.DataFrame(results).T.to_csv(OUT / "synthetic_metrics.csv")

    # --- real Landsat sample: farm zonal means, retrieval, LST ---
    real = real_landsat(x_l8[tr], y[tr], x_l8, y)
    real.to_csv(OUT / "real_landsat_sample.csv", index=False)
    print(real.groupby("date")[["cwc", "ccc", "lst_c", "ndvi", "uncertain_share"]]
          .median(numeric_only=True).round(3).to_string())

    summary = dict(seed=SEED, n=N, runtime_s=round(time.time() - t0, 1),
                   synthetic=results,
                   srf={k: v.round(3).to_dict("records") for k, v in stats.items()},
                   band_differences=band_diff.round(4).to_dict("records"),
                   note="Synthetic paired-sensor feasibility + real-archive plausibility; "
                        "no field accuracy, no stress-cause claim.")
    json.dump(summary, open(OUT / "summary.json", "w"), indent=1, ensure_ascii=False)
    make_figure(srfs, s2, results, real)
    print("done", round(time.time() - t0, 1), "s")

def real_landsat(x_tr, y_tr, x_all, y_all):
    """Train Landsat MLP on all synthetic, apply to farm zonal means on
    sample dates across archive years; uncertainty = ensemble sd + LUT
    neighbour distance in Landsat band space (flag, no masking)."""
    import rasterio
    from rasterio.features import geometry_mask
    from rasterio.warp import transform_geom
    farms = json.load(open(REPO / "data/Farms.geojson"))["features"]
    # neighbour reference (subsample synthetic)
    ref = x_all[::4]; ref_y = y_all[::4]
    mu, sd_ = ref.mean(0), ref.std(0) + 1e-6
    dates = []
    for year, want in [(2015, "08"), (2018, "08"), (2020, "08"), (2020, "03"),
                       (2023, "08"), (2025, "08")]:
        cands = sorted((LANDSAT / str(year)).glob(f"landsat_{year}{want}*_165_039")) \
            or sorted((LANDSAT / str(year)).glob(f"landsat_{year}{want}*"))
        if cands:
            dates.append(cands[len(cands) // 2])
    rows = []
    # fit once on synthetic train, predict function via train_eval on the fly
    # collect farm spectra first
    farm_rows = []
    for d in dates:
        bands = {}
        with rasterio.open(d / "qa_pixel.tif") as s:
            qa = s.read(1); transform, crs, shape = s.transform, s.crs, s.shape
        clear = (qa & 0b111111) == 0  # fill/dilated/cirrus/cloud/shadow/snow bits
        for fn in ["blue", "green", "red", "nir08", "swir16", "swir22"]:
            with rasterio.open(d / f"{fn}.tif") as s:
                bands[fn] = 0.0000275 * s.read(1).astype(float) - 0.2
        with rasterio.open(d / "lwir11.tif") as s:
            lst = 0.00341802 * s.read(1).astype(float) + 149.0 - 273.15
        stack = np.dstack([bands[k] for k in
                           ["blue", "green", "red", "nir08", "swir16", "swir22"]])
        for fi, f in enumerate(farms):
            geom = transform_geom("EPSG:4326", crs, f["geometry"])
            mask = geometry_mask([geom], out_shape=shape, transform=transform,
                                 invert=True)
            sel = mask & clear
            if sel.sum() < 5:
                continue
            spec = np.median(stack[sel], axis=0)
            farm_rows.append(dict(date=d.name[8:16], scene=d.name, farm=fi,
                                  n_pix=int(sel.sum()), lst_c=float(np.median(lst[sel])),
                                  **{f"r{i}": float(spec[i]) for i in range(6)}))
    fr = pd.DataFrame(farm_rows)
    Xf = fr[[f"r{i}" for i in range(6)]].to_numpy(float)
    p, ens_sd = train_eval(x_tr, y_tr, np.clip(Xf, 0.001, None), None, "l", seed0=99)
    # LUT neighbour distance/spread
    from scipy.spatial import cKDTree
    tree = cKDTree((ref - mu) / sd_)
    dist, nn = tree.query((np.clip(Xf, 0.001, None) - mu) / sd_, k=40)
    spread = ref_y[nn, 2].std(axis=1)
    rmse_hat = np.sqrt(0.61 * spread ** 2 + 0.43 * (p[:, 0] - ref_y[nn, 2].mean(1)) ** 2
                       + 0.0008)
    fr["cwc"], fr["ccc"] = p[:, 0], p[:, 1]
    fr["ens_sd"], fr["lut_dist"], fr["rmse_hat"] = ens_sd[:, 0], dist[:, 0], rmse_hat
    fr["flag"] = np.where(rmse_hat <= 0.12, "good",
                          np.where(rmse_hat <= 0.18, "caution", "uncertain"))
    fr["ndvi"] = (Xf[:, 3] - Xf[:, 2]) / (Xf[:, 3] + Xf[:, 2] + 1e-6)
    fr["uncertain_share"] = (fr.flag == "uncertain").astype(float)
    return fr

def make_figure(srfs, s2, results, real):
    fonts = HOME / "workspace/RS/Thesis/docs/advisor-package/figures-sl2p/fonts"
    for f in ["Vazirmatn.ttf", "Vazirmatn-Bold.ttf"]:
        if (fonts / f).exists():
            fm.fontManager.addfont(str(fonts / f))
    plt.rcParams["font.family"] = "Vazirmatn"; plt.rcParams["axes.unicode_minus"] = False
    def num(v, d=3):
        return f"{v:.{d}f}".translate(str.maketrans("0123456789.-", "۰۱۲۳۴۵۶۷۸۹٫-"))
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.4))
    ax = axes[2]
    for df, bands, col, lab in [(s2, S2_BANDS, "#146c43", "Sentinel-2A"),
                                (srfs["landsat8"], L_BANDS, "#b02a37", "Landsat-8"),
                                (srfs["landsat9"], L_BANDS, "#e07b24", "Landsat-9")]:
        for i, b in enumerate(bands):
            g = df[df.band == b]
            ax.plot(g.wavelength_nm, g.response / g.response.max(), color=col,
                    lw=1.6, label=lab if i == 0 else None)
    ax.set_xlim(400, 2400); ax.set_xlabel("طول موج (نانومتر)"); ax.set_ylabel("پاسخ نسبی")
    ax.grid(alpha=.25); ax.legend(fontsize=10)
    ax.set_title("پاسخ طیفی دو سنجنده", loc="right", fontsize=13, fontweight="bold")
    ax = axes[1]
    names = ["sentinel2", "landsat8", "landsat9"]
    labels = ["Sentinel-2", "Landsat-8", "Landsat-9"]
    xc = np.arange(3)
    for k, (key, col, lab, off) in enumerate([("clean_cwc", "#146c43", "آب کانوپی پاک", -0.2),
                                              ("clean_ccc", "#7fb069", "کلروفیل پاک", 0.2)]):
        vals = [results[n][key] for n in names]
        bars = ax.bar(xc + off, vals, 0.4, color=col, label=lab)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.008, num(v), ha="center",
                    fontsize=10, fontweight="bold")
    ax.set_xticks(xc); ax.set_xticklabels(labels); ax.grid(axis="y", alpha=.25)
    ax.legend(fontsize=10); ax.set_ylabel("خطای سنتتیک RMSE")
    ax.set_title("دقت سنتتیک هم‌پروتکل", loc="right", fontsize=13, fontweight="bold")
    ax = axes[0]
    g = real.groupby("date").median(numeric_only=True)
    ax.bar(range(len(g)), g.cwc, color="#146c43")
    for i, v in enumerate(g.cwc):
        ax.text(i, v + 0.02, num(v, 2), ha="center", fontsize=10, fontweight="bold")
    ax.set_xticks(range(len(g))); ax.set_xticklabels(g.index, rotation=35, fontsize=9)
    ax.grid(axis="y", alpha=.25); ax.set_ylabel("میانه آب کانوپی مزرعه‌ها")
    ax.set_title("بازیابی روی آرشیو واقعی لندست", loc="right", fontsize=13, fontweight="bold")
    fig.suptitle("لندست برای کشف تنش: پاسخ طیفی، دقت سنتتیک و بازیابی واقعی",
                 x=0.99, ha="right", fontsize=15, fontweight="bold")
    fig.tight_layout(); fig.savefig(FIG / "fig1-fa-landsat-feasibility.png",
                                    dpi=200, bbox_inches="tight"); plt.close(fig)

if __name__ == "__main__":
    main()
