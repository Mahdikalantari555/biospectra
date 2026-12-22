"""Real-data F3 H4/H5 evaluation on AmeriFlux Mead US-Ne1/Ne2 (irrigated) vs US-Ne3 (rainfed control).

Uses:
  - Platform-matched frozen F1 St-5 Weiss/SL2P ensembles:
      * S2A -> f1_st5_weiss_s2a_80460_20261222/model.joblib
      * S2B -> f1_st5_weiss_s2b_80460_20261222/model.joblib
  - Sentinel-2 L2A AWS Earth Search T15TTF time series (2017 all-corn & 2020 drought summer)
  - AmeriFlux BASE-BADM_20-5 daily tower forcing/validation:
      * et_mm_d from LE_1_1_1 (>=18/24 valid hours; LE_PI_F_1_1_1 is 0% on Ne1/Ne3!)
      * swc_pct_mean (mean daily volumetric soil water content %)
      * p_mm_sum from P_PI_F_1_1_1 (includes pivot water at US-Ne1/Ne2; rainfed-only at US-Ne3!)
      * Dated GRP_DM_WATER pivot irrigation logs from BADM .xlsx
  - Open-Meteo Archive daily ET0 & GDD (cached from F0!)

Runs two fair forcing regimes:
  A) actual_water: each tower receives its own P_PI_F_1_1_1 (includes pivot irrigation at Ne1/Ne2)
  B) blind_rainfed_forcing: ALL 3 towers receive rainfed US-Ne3 P_PI_F_1_1_1 (model is NOT told about irrigation)
     to test H5 irrigation-contrast detection (CWC/LAI/ET/S anomaly & residual against GRP_DM_WATER logs).
"""
from __future__ import annotations

import argparse
import glob
import json
import sys
import time
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "studio-app" / "backend" / "src"))
sys.path.insert(0, str(ROOT / "experiments" / "11_retrieval_mlp"))
sys.path.insert(0, str(ROOT / "experiments" / "13_kalman_smoother"))

from ablate_f1 import extract_feature_set  # noqa: E402
from biospectra.temporal import CanopyWaterProcess, ProcessParameters  # noqa: E402
from biospectra.temporal.meteorology import normalize_daily  # noqa: E402
from pipeline import assimilate_batch  # noqa: E402

SITES = ("US-Ne1", "US-Ne2", "US-Ne3")


def _predict_med_sd(ests: list, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    preds = np.stack([np.asarray(e.predict(x), dtype=np.float64).ravel() for e in ests])
    return np.median(preds, axis=0), np.std(preds, axis=0, ddof=1)


def _fetch_mead_et0_gdd(cache_dir: Path, start: str, end: str) -> pd.DataFrame:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cp = cache_dir / f"mead_{start}_{end}.json"
    if cp.exists():
        payload = json.loads(cp.read_text(encoding="utf-8"))
    else:
        url = (
            "https://archive-api.open-meteo.com/v1/archive?"
            f"latitude=41.1651&longitude=-96.4766&start_date={start}&end_date={end}"
            "&daily=temperature_2m_mean,temperature_2m_min,temperature_2m_max,"
            "precipitation_sum,et0_fao_evapotranspiration,shortwave_radiation_sum&timezone=UTC"
        )
        payload = None
        last_err = None
        for a in range(5):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "BioSpectra/1.0"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                time.sleep(1.5 * (a + 1))
        if payload is None:
            raise RuntimeError(f"Open-Meteo failed for Mead {start}..{end}: {last_err}")
        cp.write_text(json.dumps(payload), encoding="utf-8")
    norm = normalize_daily(payload, date.fromisoformat(start), date.fromisoformat(end), gdd_base_c=10.0)
    return pd.DataFrame({
        "date": norm["dates"].astype(str),
        "gdd": norm["gdd_c_day"],
        "et0": norm["et0_mm_day"],
        "om_rain": norm["precipitation_mm_day"],
    })


def _extract_irrig_dates(site: str, year: int) -> list[tuple[str, str]]:
    zips = glob.glob(str(ROOT / f"experiments/10_data_feasibility/data/f0_20261222/downloads/ameriflux/*{site}*.zip"))
    if not zips:
        return []
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    events: dict[str, dict[str, str]] = {}
    with zipfile.ZipFile(zips[0]) as z:
        xname = [n for n in z.namelist() if n.endswith(".xlsx")][0]
        with zipfile.ZipFile(z.open(xname)) as xz:
            ss = []
            if "xl/sharedStrings.xml" in xz.namelist():
                sr = ET.fromstring(xz.read("xl/sharedStrings.xml"))
                for si in sr.findall("m:si", ns):
                    ss.append("".join(t.text or "" for t in si.findall(".//m:t", ns)))
            sheet = ET.fromstring(xz.read("xl/worksheets/sheet1.xml"))
            for row in sheet.findall(".//m:row", ns):
                vals = {}
                for c in row.findall("m:c", ns):
                    col = "".join(ch for ch in c.attrib.get("r", "") if ch.isalpha())
                    v = c.find("m:v", ns)
                    if v is not None:
                        vals[col] = ss[int(v.text)] if c.attrib.get("t") == "s" else v.text
                if vals.get("C") == "GRP_DM_WATER" and vals.get("B"):
                    gid = vals["B"]
                    events.setdefault(gid, {})[vals.get("D", "")] = vals.get("E", "")
    out = []
    for gid, d in events.items():
        ds = str(d.get("DM_DATE_START", ""))
        de = str(d.get("DM_DATE_END", ds))
        if ds.startswith(str(year)):
            out.append((f"{ds[:4]}-{ds[4:6]}-{ds[6:8]}", f"{de[:4]}-{de[4:6]}-{de[6:8]}"))
    return sorted(out)


def _model_et_series(states: np.ndarray, et0: np.ndarray, params: ProcessParameters) -> np.ndarray:
    lai = states[1:, 0]
    s = states[1:, 2]
    stress = np.array([CanopyWaterProcess.water_response(float(v), params.water_stress_threshold) for v in s])
    kc = params.kc_min + (params.kc_max - params.kc_min) * np.minimum(lai / params.lai_max, 1.0)
    return et0 * kc * (0.35 + 0.65 * stress)


def _corr_rmse(truth: np.ndarray, pred: np.ndarray) -> dict:
    m = np.isfinite(truth) & np.isfinite(pred)
    if np.sum(m) < 5:
        return {"n": int(np.sum(m))}
    t, p = truth[m], pred[m]
    return {
        "n": int(np.sum(m)),
        "rmse": float(np.sqrt(np.mean((p - t) ** 2))),
        "bias": float(np.mean(p - t)),
        "pearson_r": float(np.corrcoef(t, p)[0, 1]) if np.std(t) > 0 and np.std(p) > 0 else None,
        "spearman": float(pd.Series(t).corr(pd.Series(p), method="spearman")),
        "sum_truth": float(np.sum(t)),
        "sum_pred": float(np.sum(p)),
    }


def _corr_only(truth: np.ndarray, pred: np.ndarray) -> dict:
    m = np.isfinite(truth) & np.isfinite(pred)
    if np.sum(m) < 5:
        return {"n": int(np.sum(m))}
    t, p = truth[m], pred[m]
    return {
        "n": int(np.sum(m)),
        "pearson_r": float(np.corrcoef(t, p)[0, 1]) if np.std(t) > 0 and np.std(p) > 0 else None,
        "spearman": float(pd.Series(t).corr(pd.Series(p), method="spearman")),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--s2-csv", type=Path, default=ROOT / "experiments/10_data_feasibility/data/f0_20261222/ameriflux_s2_aws/mead_2017_2020_s2_st5_aws.csv")
    ap.add_argument("--s2a-model", type=Path, default=ROOT / "experiments/11_retrieval_mlp/outputs/f1_st5_weiss_s2a_80460_20261222/model.joblib")
    ap.add_argument("--s2b-model", type=Path, default=ROOT / "experiments/11_retrieval_mlp/outputs/f1_st5_weiss_s2b_80460_20261222/model.joblib")
    ap.add_argument("--weather-cache", type=Path, default=ROOT / "experiments/10_data_feasibility/data/f0_20261222/open_meteo_f3_h2")
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(f"Refusing to overwrite {args.out_dir}")
    args.out_dir.mkdir(parents=True)

    s2 = pd.read_csv(args.s2_csv)
    # Fix upstream Earth Search v1 STAC offset bug on backfilled 2020 PB 05.00 scenes:
    # raster:bands[0].offset = -0.1 was applied despite raw COGs NOT carrying +1000 DN
    # (proven by US-Ne1 2020-10-11 PB05.00 +0.10 matching 2020-10-01 PB02.14 within 0.003!).
    pb5_mask = s2["offset_b4"].fillna(0.0) < 0.0
    n_pb5_fixed = int(pb5_mask.sum())
    if n_pb5_fixed > 0:
        for bcol in ("B4", "B8A", "B11"):
            s2.loc[pb5_mask, bcol] = s2.loc[pb5_mask, bcol] - s2.loc[pb5_mask, "offset_b4"]
    # Fail closed if any band remains outside valid TOC reflectance [0, 1]
    bad = ~((s2["B4"].between(0.0, 1.0)) & (s2["B8A"].between(0.0, 1.0)) & (s2["B11"].between(0.0, 1.0)))
    if bad.any():
        raise ValueError(f"Reflectance out of [0, 1] after offset fix: {int(bad.sum())} rows")
    s2["offset_reverted_for_pb05_bug"] = pb5_mask
    s2.to_csv(args.out_dir / "mead_2017_2020_s2_st5_corrected.csv", index=False)

    ests_s2a = joblib.load(args.s2a_model)["estimators"]
    ests_s2b = joblib.load(args.s2b_model)["estimators"]

    # Retrieve with platform-matched St-5 model!
    preds = []
    for _, row in s2.iterrows():
        ests = ests_s2b if "2b" in str(row["platform"]).lower() else ests_s2a
        refl = np.zeros((1, 10), dtype=np.float64)
        refl[0, 2] = float(row["B4"])
        refl[0, 7] = float(row["B8A"])
        refl[0, 8] = float(row["B11"])
        geom = np.array([[float(row["sza_deg"]), float(row["vza_deg"]), float(row["raa_deg"])]], dtype=np.float64)
        x = extract_feature_set(refl, geom, "st5")
        cwc_g, cwc_sd = _predict_med_sd(ests["cwc_green_g_cm2"], x)
        lai, lai_sd = _predict_med_sd(ests["lai_m2_m2"], x)
        cw, cw_sd = _predict_med_sd(ests["cw_cm"], x)
        ndii = (refl[0, 7] - refl[0, 8]) / max(refl[0, 7] + refl[0, 8], 1e-6)
        preds.append({
            **row.to_dict(),
            "pred_cwc_kg_m2": float(cwc_g[0] * 10.0),
            "pred_cwc_sd_kg_m2": float(cwc_sd[0] * 10.0),
            "pred_lai": float(lai[0]),
            "pred_lai_sd": float(lai_sd[0]),
            "pred_cw_cm": float(cw[0]),
            "pred_cw_sd_cm": float(cw_sd[0]),
            "ndii": float(ndii),
        })
    s2_pred = pd.DataFrame(preds)
    s2_pred.to_csv(args.out_dir / "mead_s2_st5_platform_matched_preds.csv", index=False)

    # Load AmeriFlux daily CSVs
    amf = {s: pd.read_csv(ROOT / f"experiments/10_data_feasibility/data/f0_20261222/ameriflux/{s}_daily_2016_2025.csv") for s in SITES}
    params = ProcessParameters(
        lai_max=5.5, lai_growth_per_gdd=0.008, lai_senescence_per_day=0.003,
        water_stress_threshold=0.35, cw_max_cm=0.025, cw_relaxation_days=6.0,
        soil_capacity_mm=180.0, kc_min=0.25, kc_max=1.15,
    )
    x0 = np.array([0.20, 0.015, 0.65], dtype=np.float64)
    p0 = np.diag([0.50, 2e-5, 0.15])
    q_mat = np.diag([0.015, 2e-6, 0.005])
    r_mat = np.diag([0.60**2, 0.007**2])

    summary = {
        "evidence_scope": "REAL_DATA_AMERIFLUX_MEAD_EXPLORATORY_H4_H5 (ET=LE_1_1_1>=18h, SWC=swc_pct_mean, P=P_PI_F_1_1_1; no leaf-level CWC harvest truth)",
        "s2_obs_counts": s2_pred.groupby(["year", "site"]).size().to_dict() if len(s2_pred) else {},
        "s2_obs_dates": {str(y): sorted(g["date"].unique().tolist()) for y, g in s2_pred.groupby("year")},
        "years": {},
    }
    # Fix tuple keys for JSON
    summary["s2_obs_counts"] = {f"{y}_{s}": int(v) for (y, s), v in summary["s2_obs_counts"].items()}

    all_daily_rows = []
    for yr in (2017, 2020):
        start, end = f"{yr}-04-15", f"{yr}-10-31"
        om = _fetch_mead_et0_gdd(args.weather_cache, start, end)
        dates = om["date"].tolist()
        t_len = len(dates)
        dmap = {d: i for i, d in enumerate(dates)}

        ne3_w = amf["US-Ne3"].set_index("date").reindex(dates)
        ne3_rain = np.nan_to_num(ne3_w["p_mm_sum"].to_numpy(float), nan=0.0)

        yr_out = {"window": [start, end], "n_days": t_len, "sites": {}}
        for s in SITES:
            df_w = amf[s].set_index("date").reindex(dates)
            et_obs = df_w["et_mm_d"].to_numpy(float)
            swc_obs = df_w["swc_pct_mean"].to_numpy(float)
            own_p = np.nan_to_num(df_w["p_mm_sum"].to_numpy(float), nan=0.0)
            gdd = om["gdd"].to_numpy(float)
            et0 = om["et0"].to_numpy(float)

            obs = np.full((1, t_len, 2), np.nan, dtype=np.float64)
            s_rows = s2_pred[(s2_pred["year"] == yr) & (s2_pred["site"] == s)]
            for _, rw in s_rows.iterrows():
                if rw["date"] in dmap:
                    ti = dmap[rw["date"]]
                    obs[0, ti, 0] = float(rw["pred_lai"])
                    obs[0, ti, 1] = float(rw["pred_cw_cm"])

            site_out = {
                "n_s2_obs": int(len(s_rows)),
                "p_own_sum_mm": float(np.sum(own_p)),
                "p_ne3_rainfed_sum_mm": float(np.sum(ne3_rain)),
                "irrig_events_badm": _extract_irrig_dates(s, yr),
                "regimes": {},
            }
            for regime, rain_vec in (("actual_water", own_p), ("blind_rainfed_forcing", ne3_rain)):
                forc = np.column_stack([gdd, rain_vec, et0])
                run = assimilate_batch(
                    obs, forc, x0, p0, q_mat, r_mat, params,
                    state_bounds=np.array([[0.0, 8.0], [0.0005, 0.05], [0.0, 1.0]]),
                )
                sm = run.smoothed_state[0]  # (T+1, 3)
                et_mod = _model_et_series(sm, et0, params)
                cwc_sm = 10.0 * sm[1:, 0] * sm[1:, 1]

                # Peak summer Jul-Aug stats
                ja_mask = np.array([("07-01" <= d[5:] <= "08-31") for d in dates])
                site_out["regimes"][regime] = {
                    "et_vs_tower_full": _corr_rmse(et_obs, et_mod),
                    "et_vs_tower_jul_aug": _corr_rmse(et_obs[ja_mask], et_mod[ja_mask]),
                    "S_vs_swc_full": _corr_only(swc_obs, sm[1:, 2]),
                    "S_mean_jul_aug": float(np.mean(sm[1:, 2][ja_mask])),
                    "LAI_max": float(np.max(sm[1:, 0])),
                    "CWC_green_kg_m2_max": float(np.max(cwc_sm)),
                    "CWC_green_kg_m2_jul_aug_mean": float(np.mean(cwc_sm[ja_mask])),
                }
                if regime == "blind_rainfed_forcing":
                    for i, d in enumerate(dates):
                        all_daily_rows.append({
                            "year": yr, "site": s, "date": d,
                            "lai_sm": float(sm[i + 1, 0]), "cw_sm": float(sm[i + 1, 1]),
                            "S_sm": float(sm[i + 1, 2]), "cwc_kg_m2_sm": float(cwc_sm[i]),
                            "et_mod_mm_d": float(et_mod[i]),
                            "et_tower_mm_d": float(et_obs[i]) if np.isfinite(et_obs[i]) else np.nan,
                            "swc_tower_pct": float(swc_obs[i]) if np.isfinite(swc_obs[i]) else np.nan,
                            "p_own_mm": float(own_p[i]), "p_ne3_mm": float(ne3_rain[i]),
                        })
            yr_out["sites"][s] = site_out
        summary["years"][str(yr)] = yr_out

    pd.DataFrame(all_daily_rows).to_csv(args.out_dir / "mead_daily_blind_forcing.csv", index=False)
    (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
