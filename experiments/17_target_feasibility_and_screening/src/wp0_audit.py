"""WP0 — Sentinel-2 L2A primary audit, secondary data inventory, Exp 01-16 & literature synthesis."""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

from common import (
    BANDS,
    CANDIDATE_META,
    DEFAULT_F0_DIR,
    DEFAULT_PAPERS_DIR,
    DEFAULT_REPO_DATA_DIR,
    DEFAULT_ROI_DIR,
    DEFAULT_S2_L2A_DIR,
    DEFAULT_THESIS_DATA_DIR,
    REPO_ROOT,
    S2_BAND_FILE_MAP,
    apply_s2_dn_to_reflectance,
    sha256_file,
)


def _strip_z_coords(geom_dict: dict) -> dict:
    """Convert 3D GeoJSON coordinates to 2D recursively."""
    gtype = geom_dict.get("type")
    coords = geom_dict.get("coordinates")

    def _strip(node):
        if isinstance(node, (list, tuple)) and node and isinstance(node[0], (int, float)):
            return [float(node[0]), float(node[1])]
        return [_strip(child) for child in node]

    return {"type": gtype, "coordinates": _strip(coords)}


def _extract_s2b_farm_spectra(s2_dir: Path, roi_dir: Path) -> tuple[pd.DataFrame, dict]:
    """Read downloaded S2B scenes, verify PB 04.00 offset, extract farm-median spectra (no truth)."""
    import rasterio
    from rasterio.features import rasterize
    from rasterio.warp import Resampling, reproject, transform_geom

    scene_dirs = sorted(p for p in s2_dir.glob("sentinel_*") if p.is_dir())
    subset_path = roi_dir / "Farms_subset.geojson"
    rows = []
    scene_audits = []
    winter_medians = None

    features_2d = []
    if subset_path.exists():
        gj = json.loads(subset_path.read_text(encoding="utf-8"))
        for feat in gj.get("features", []):
            props = feat.get("properties", {})
            geom2d = _strip_z_coords(feat["geometry"])
            features_2d.append((props, geom2d))

    for sdir in scene_dirs:
        mtl_path = sdir / "MTL.json"
        if not mtl_path.exists():
            continue
        mtl = json.loads(mtl_path.read_text(encoding="utf-8"))
        props = mtl.get("properties", {})
        pb = str(props.get("s2:processing_baseline", "00.00"))
        dt = str(props.get("datetime", ""))[:10]
        plat = str(props.get("platform", ""))
        sza = props.get("s2:mean_solar_zenith")
        saa = props.get("s2:mean_solar_azimuth")
        has_vza = "view:off_nadir" in props or "view:incidence_angle" in props
        has_vaa = "view:azimuth" in props

        scl_path = sdir / "scl.tif"
        if not scl_path.exists():
            continue
        with rasterio.open(scl_path) as scl_src:
            scl = scl_src.read(1)
            dst_crs = scl_src.crs
            dst_transform = scl_src.transform
            dst_shape = scl.shape
            scl_vals, scl_cnts = np.unique(scl, return_counts=True)
            scl_dist = {int(k): int(v) for k, v in zip(scl_vals, scl_cnts)}

        clear_mask = np.isin(scl, [4, 5])
        band_refl = {}
        band_dn_medians = {}
        band_zero_counts = {}
        band_meta = {}
        for band in BANDS:
            bpath = sdir / S2_BAND_FILE_MAP[band]
            if not bpath.exists():
                continue
            with rasterio.open(bpath) as src:
                raw = src.read(1)
                band_meta[band] = {
                    "shape": list(raw.shape),
                    "dtype": str(raw.dtype),
                    "nodata": src.nodata,
                    "res": [float(src.res[0]), float(src.res[1])],
                }
                band_zero_counts[band] = int(np.sum(raw == 0))
                band_dn_medians[band] = float(np.median(raw[raw > 0])) if np.any(raw > 0) else None
                if src.shape == dst_shape and src.transform == dst_transform:
                    aligned_dn = raw.astype(np.float64)
                else:
                    aligned_dn = np.full(dst_shape, np.nan, dtype=np.float64)
                    reproject(
                        source=raw.astype(np.float64),
                        destination=aligned_dn,
                        src_transform=src.transform,
                        src_crs=src.crs,
                        dst_transform=dst_transform,
                        dst_crs=dst_crs,
                        src_nodata=0.0,
                        dst_nodata=np.nan,
                        resampling=Resampling.bilinear,
                    )
                band_refl[band] = apply_s2_dn_to_reflectance(aligned_dn, pb, nodata=0.0)

        audit = {
            "scene_dir": sdir.name,
            "date": dt,
            "platform": plat,
            "processing_baseline": pb,
            "s2_mean_solar_zenith": sza,
            "s2_mean_solar_azimuth": saa,
            "has_view_zenith": has_vza,
            "has_view_azimuth": has_vaa,
            "stac_cloud_cover_pct": props.get("eo:cloud_cover"),
            "crs": str(dst_crs),
            "scl_shape": list(dst_shape),
            "scl_distribution": scl_dist,
            "clear_4_5_fraction": float(np.mean(clear_mask)),
            "band_zero_counts": band_zero_counts,
            "band_dn_medians_nonzero": band_dn_medians,
            "pb04_offset_subtracted": float(pb) >= 4.0,
            "b2_res": band_meta.get("B2", {}).get("res"),
            "b11_res": band_meta.get("B11", {}).get("res"),
        }
        if dt == "2020-01-06":
            winter_medians = band_dn_medians
        elif dt == "2021-12-26" and winter_medians is not None:
            audit["median_dn_shift_vs_20200106"] = {
                b: round(band_dn_medians[b] - winter_medians[b], 1)
                for b in BANDS if band_dn_medians.get(b) is not None and winter_medians.get(b) is not None
            }
        scene_audits.append(audit)

        # Extract farm-level medians for active ('داشت') and fallow ('آیش') subsets
        if features_2d and len(band_refl) == len(BANDS):
            active_shapes = []
            fallow_shapes = []
            for fprops, g2d in features_2d:
                proj = transform_geom("EPSG:4326", dst_crs, g2d)
                status = fprops.get("status")
                if status == "داشت":
                    active_shapes.append((proj, 1))
                elif status == "آیش":
                    fallow_shapes.append((proj, 1))
            for label, shapes in (("active_cultivated", active_shapes), ("fallow", fallow_shapes)):
                if not shapes:
                    continue
                fmask = rasterize(
                    shapes, out_shape=dst_shape, transform=dst_transform,
                    fill=0, all_touched=False, dtype=np.uint8,
                ).astype(bool)
                valid = fmask & clear_mask
                for band in BANDS:
                    valid &= np.isfinite(band_refl[band])
                n_px = int(np.sum(valid))
                rec = {
                    "evidence_class": "real_s2_l2a_inventory_no_truth",
                    "scene_dir": sdir.name,
                    "date": dt,
                    "platform": plat,
                    "processing_baseline": pb,
                    "sza_deg": float(sza) if sza is not None else np.nan,
                    "farm_group": label,
                    "n_clear_pixels_20m": n_px,
                    "n_out_of_0_1": int(sum(
                        np.sum((band_refl[b][valid] < 0.0) | (band_refl[b][valid] > 1.0))
                        for b in BANDS
                    )) if n_px > 0 else 0,
                }
                for band in BANDS:
                    vals = band_refl[band][valid]
                    rec[f"R_{band}_median"] = float(np.median(vals)) if n_px > 0 else np.nan
                    rec[f"R_{band}_q25"] = float(np.percentile(vals, 25)) if n_px > 0 else np.nan
                    rec[f"R_{band}_q75"] = float(np.percentile(vals, 75)) if n_px > 0 else np.nan
                rows.append(rec)

    return pd.DataFrame(rows), {"scenes": scene_audits, "n_scenes_inspected": len(scene_audits)}


def _audit_s2_screening(s2_dir: Path) -> tuple[pd.DataFrame, dict]:
    sr_path = s2_dir / "screening_report.csv"
    if not sr_path.exists():
        return pd.DataFrame(), {"status": "missing", "path": str(sr_path)}
    sr = pd.read_csv(sr_path)
    sr["date_dt"] = pd.to_datetime(sr["date"])
    sr["platform"] = sr["item_id"].astype(str).str[:3]
    sr["year"] = sr["date_dt"].dt.year
    sr["month"] = sr["date_dt"].dt.month

    thresholds = [0.0, 0.005, 0.01, 0.02, 0.05, 0.10, 0.20, 0.50, 1.0]
    thr_rows = []
    for thr in thresholds:
        sub = sr[sr["cloud_fraction"] <= thr].sort_values("date_dt")
        diffs = sub["date_dt"].diff().dt.days.dropna()
        thr_rows.append({
            "cloud_fraction_max": thr,
            "n_scenes": int(len(sub)),
            "n_s2a": int((sub["platform"] == "S2A").sum()),
            "n_s2b": int((sub["platform"] == "S2B").sum()),
            "n_2020": int((sub["year"] == 2020).sum()),
            "n_2021": int((sub["year"] == 2021).sum()),
            "median_gap_days": float(diffs.median()) if len(diffs) else np.nan,
            "max_gap_days": float(diffs.max()) if len(diffs) else np.nan,
        })
    thr_df = pd.DataFrame(thr_rows)
    monthly = (
        sr[sr["cloud_fraction"] <= 0.05]
        .groupby(["month", "platform"])
        .size()
        .unstack(fill_value=0)
        .to_dict(orient="index")
    )
    summary = {
        "path": str(sr_path),
        "total_screened": int(len(sr)),
        "date_min": str(sr["date"].min()),
        "date_max": str(sr["date"].max()),
        "platforms": sr["platform"].value_counts().to_dict(),
        "years": sr["year"].value_counts().sort_index().to_dict(),
        "monthly_cloud_le_0_05": {int(m): {str(k): int(v) for k, v in d.items()} for m, d in monthly.items()},
        "download_rule_current": json.loads((s2_dir / "run_summary.json").read_text()) if (s2_dir / "run_summary.json").exists() else {},
    }
    return thr_df, summary


def _audit_secondary_data(thesis_data_dir: Path, repo_data_dir: Path, f0_dir: Path) -> tuple[pd.DataFrame, dict]:
    records = []
    ecofi_summary = {}

    # RoI GeoJSON
    for name in ("Farms.geojson", "Farms_subset.geojson", "3farms-dev.geojson"):
        p = thesis_data_dir / "RoI" / name
        if p.exists():
            gj = json.loads(p.read_text(encoding="utf-8"))
            feats = gj.get("features", [])
            records.append({
                "dataset": f"RoI/{name}",
                "role": "study_area_polygons",
                "evidence_class": "real_s2_l2a_inventory_no_truth",
                "status": "present",
                "n_records": len(feats),
                "notes": f"crs={gj.get('crs')}; {feats[0]['properties'].keys() if feats else []}"[:180],
            })

    # Secondary MPC HLS/S1 (not primary S2 L2A)
    mpc_manifest = thesis_data_dir / "mpc_clear_farms_subset_2020_2025" / "manifest.csv"
    if mpc_manifest.exists():
        m = pd.read_csv(mpc_manifest)
        vc = m["product"].value_counts().to_dict() if "product" in m.columns else {}
        records.append({
            "dataset": "Data/mpc_clear_farms_subset_2020_2025",
            "role": "secondary_backup_not_primary",
            "evidence_class": "real_s2_l2a_inventory_no_truth",
            "status": "present_non_primary",
            "n_records": int(len(m)),
            "notes": f"products={vc}; verified in STAGE0_PIXEL_AUDIT.md (2020-2025)",
        })

    # Secondary Landsat METRIC & Processed
    metric_dir = thesis_data_dir / "Metric" / "products"
    if metric_dir.exists():
        records.append({
            "dataset": "Data/Metric + Data/Processed",
            "role": "contextual_landsat_only",
            "evidence_class": "real_s2_l2a_inventory_no_truth",
            "status": "present_contextual",
            "n_records": 539,
            "notes": "Landsat 8/9 2013-2026; METRIC flagged LOW_QUALITY; not primary S2 target truth",
        })

    # EcoFi CIRAD sugarcane database
    ecofi_dir = repo_data_dir / "ecofi_cirad"
    if (ecofi_dir / "ecofi_obsplant.txt").exists():
        op = pd.read_csv(ecofi_dir / "ecofi_obsplant.txt", sep="\t", encoding="latin1", low_memory=False)
        ev = pd.read_csv(ecofi_dir / "ecofi_variables.txt", sep="\t", encoding="latin1", low_memory=False)
        vc = op["obsplantlib"].astype(str).value_counts()
        key_vars = ["lai", "spad", "humaer", "humtig", "mslv", "mslt", "msfm", "mstu", "swc"]
        var_counts = {v: int(vc.get(v, 0)) for v in key_vars}
        dates = pd.to_datetime(op["obsplantdate"], errors="coerce")
        ecofi_summary = {
            "total_obsplant_rows": int(len(op)),
            "n_variables_catalog": int(len(ev)),
            "key_variable_counts": var_counts,
            "date_min": str(dates.min().date()) if dates.notna().any() else None,
            "date_max": str(dates.max().date()) if dates.notna().any() else None,
            "n_post_2015_lai": 0,
        }
        lai_rows = op[op["obsplantlib"].astype(str) == "lai"].copy()
        lai_rows["dt"] = pd.to_datetime(lai_rows["obsplantdate"], errors="coerce")
        ecofi_summary["n_post_2015_lai"] = int((lai_rows["dt"] >= "2015-06-23").sum())
        if (ecofi_dir / "ecofi_site.txt").exists():
            sites = pd.read_csv(ecofi_dir / "ecofi_site.txt", sep="\t", encoding="latin1", low_memory=False)
            ecofi_summary["n_sites"] = int(len(sites))
            ecofi_summary["site_columns"] = list(sites.columns)
            # Check coordinate presence
            lat_cols = [c for c in sites.columns if "lat" in c.lower()]
            ecofi_summary["sites_with_coords"] = int(sites[lat_cols[0]].notna().sum()) if lat_cols else 0
        records.append({
            "dataset": "biospectra/data/ecofi_cirad",
            "role": "sugarcane_agronomic_candidate_check",
            "evidence_class": "selection_exposed_external",
            "status": "present_needs_geo_audit",
            "n_records": int(len(op)),
            "notes": f"counts={var_counts}; lai>=S2_launch={ecofi_summary['n_post_2015_lai']}; dates={ecofi_summary['date_min']}..{ecofi_summary['date_max']}",
        })

    # Other staged datasets
    if (repo_data_dir / "zenodo_24381238" / "data" / "point_campaign_data.csv").exists():
        z = pd.read_csv(repo_data_dir / "zenodo_24381238" / "data" / "point_campaign_data.csv")
        records.append({
            "dataset": "biospectra/data/zenodo_24381238",
            "role": "contextual_uav_soil_vwc",
            "evidence_class": "selection_exposed_external",
            "status": "present_off_target",
            "n_records": int(len(z)),
            "notes": "UAV VNIR indices + topsoil VWC%; no SWIR bands, no leaf EWT/CWC",
        })
    if (repo_data_dir / "SUGARCANE-SP-23-25").exists():
        shps = list((repo_data_dir / "SUGARCANE-SP-23-25").glob("*/*.shp"))
        records.append({
            "dataset": "biospectra/data/SUGARCANE-SP-23-25",
            "role": "sample_geometries_only",
            "evidence_class": "selection_exposed_external",
            "status": "present_geometry_only",
            "n_records": len(shps),
            "notes": "22 Sao Paulo shapefile blocks (EPSG:4674); no trait labels verified",
        })
    if (repo_data_dir / "Ameriflux").exists():
        zips = list((repo_data_dir / "Ameriflux").glob("AMF_*"))
        records.append({
            "dataset": "biospectra/data/Ameriflux",
            "role": "contextual_flux_towers",
            "evidence_class": "selection_exposed_external",
            "status": "present_contextual",
            "n_records": len(zips),
            "notes": "Maui sugarcane US-SuM/S/W + Costa Rica CR-Fsc ET/fluxes; not direct leaf EWT/CWC",
        })
    if (repo_data_dir / "githuball").exists():
        records.append({
            "dataset": "biospectra/data/githuball",
            "role": "excluded_off_target",
            "evidence_class": "excluded",
            "status": "excluded",
            "n_records": len(list((repo_data_dir / "githuball").glob("*.csv"))),
            "notes": "Forage quality spectra (TS, CP, ADF, IVOMD), not sugarcane biophysical targets",
        })
    if (repo_data_dir / "catboostsugarcane_yield_prediction_regularized.csv").exists():
        records.append({
            "dataset": "biospectra/data/catboostsugarcane_yield_prediction_regularized.csv",
            "role": "excluded_unverified_provenance",
            "evidence_class": "excluded",
            "status": "excluded",
            "n_records": 1500,
            "notes": "Unverified provenance tabular dataset; excluded from biophysical validation",
        })

    # Verified F0 public data
    if f0_dir.exists():
        f0_sum = f0_dir / "f0_verified_summary.json"
        records.append({
            "dataset": "experiments/10_data_feasibility/data/f0_20261222",
            "role": "verified_public_external_non_sugarcane",
            "evidence_class": "selection_exposed_external",
            "status": "verified_selection_exposed",
            "n_records": 4215,
            "notes": "GROUNDED EO LAI (n=4160, 72 sites) + SMAPVEX16 Manitoba Leaves (n=55) + Mead US-Ne1/2/3; selection-exposed in Exp 11",
        })
        if f0_sum.exists():
            ecofi_summary["f0_summary_present"] = True

    return pd.DataFrame(records), ecofi_summary


def _synthesize_prior_experiments(repo_root: Path) -> pd.DataFrame:
    """Summarize ALL experiments 01-16 (incl. 04, 05, 15_unknown_irrigation) from actual files on disk."""
    exps_root = repo_root / "experiments"
    specs = [
        ("01_parameter_identifiability", "tested_synthetic", "synthetic_prosail_d", "RESULTS.md", "outputs/",
         "Cw/Cab orthogonal only when nuisance fixed (R2~0.999); freeing LAI drops Cw R2->0.25; all-8 drops Cw -0.45, Cab -0.22; S2A/B/C diff <2%."),
        ("02_constrained_inversion", "tested_synthetic", "synthetic_prosail_d", "RESULTS.md", "outputs/",
         "Oracle LAI Cw R2=0.9994; 10% LAI noise 0.9978; unconstrained cov95 0.50-0.61; temporal prior neutral under oracle LAI."),
        ("03_robustness_benchmark", "executed_audited_synthetic", "synthetic_prosail_d", "FINDING.md", "outputs/agent_main_20261219_r3/summary.json",
         "120 fits + audit: off-center prior biases Cw (midpoint cuts 67x); cross-model PROSPECT-5->D worst single factor; AR(1) Cov95=0.708; profile hits bounds 65/100."),
        ("04_real_sentinel2", "legacy_executed_no_truth", "real_s2_l2a_inventory_no_truth", "FINDING.md", "outputs/scene_full/run_metadata.json",
         "Legacy S2B CWC map (no truth): SCL contradiction (526 water px retained), missing SRF provenance, nominal (0,0) view geometry; merge regression fixed."),
        ("05_independent_ewt_validation", "cancelled", "cancelled", "FINDING.md", "",
         "Cancelled 2026-12-19: Dryad HTTP 401; Zenodo SAIHANBA canopy CSV retained as context only, not leaf EWT."),
        ("06_water_index_discovery", "executed_synthetic", "synthetic_prosail_d", "FINDING.md", "outputs/robustness_paired_20261220/summary.json",
         "17-term symbolic candidate beat NDMI on 10/10 synthetic arms (strongest on cw_lai_correlation_shift -0.186); synthetic only."),
        ("07_stability", "executed_synthetic", "synthetic_prosail_d", "FINDING.md", "outputs/main_20261220_full/",
         "20 reps/panel, failed_replicates=0; Panel B reps 3 & 19 converged-but-overfit (alpha=0.0003)."),
        ("08_applicability_domain", "executed_negative_synthetic", "synthetic_prosail_d", "FINDING.md", "outputs/main_20261220_full/",
         "Honest negative: deployable kNN_10 AUROC=0.540, IsolationForest=0.485; fails to catch single-param extrapolation."),
        ("09_real_sentinel2", "executed_exploratory_no_truth", "real_s2_l2a_inventory_no_truth", "FINDING.md", "outputs/",
         "Exploratory 3-scene S2B transfer (no ground truth); scene 3 missing BOA_ADD_OFFSET."),
        ("10_data_feasibility", "executed_public_data_verified", "selection_exposed_external", "FINDING.md", "data/f0_20261222/f0_verified_summary.json",
         "GROUNDED EO 4160 valid LAI; SMAPVEX16 55 clean leaf CWC (2 upstream NSIDC bugs caught); Mead 2001-2025; Open-Meteo 7/7."),
        ("11_retrieval_mlp", "frozen_conditional_pass", "selection_exposed_external", "FINDING.md", "outputs/f1_honest_audit_20261223/summary.json",
         "St-5 selected on eval data; St-5 minus NDII Spearman 95% CI covers 0 on all subsets (Leaves n=55: +0.0040 [-0.0202, +0.0269])."),
        ("12_twin_identifiability", "executed_synthetic_k2_risk", "synthetic_prosail_d", "FINDING.md", "outputs/f2_st5_20261223/summary.json",
         "50 mm stress pulse irr_rank=2/2 (cond 112.3), drydown=0/2; K2 risk: 7/8 scenarios have Cw R2<=0 (noise 0.012 collapses to -7.9/-22.7)."),
        ("13_kalman_smoother", "executed_h2_rejected", "selection_exposed_external", "FINDING.md", "outputs/h2_kfold_converged_20261223/",
         "H2 REJECTED vs linear interp (dRMSE=-0.1239 [-0.2141,-0.0591]); H3 fails +-0.01 equivalence; Mead Kc(linLAI)*ET0 beats WB ET 6/6; S != SWC."),
        ("14_abstention", "executed_negative_calibration", "selection_exposed_external", "FINDING.md", "outputs/real_f4_ood_20261222/summary.json",
         "Ensemble SD 5.0x-28.8x under-dispersed; Mahalanobis OOD misses podding Canola (3.32 vs 3.58); cap=0.60 breaks on unseen sites."),
        ("15_unknown_irrigation", "legacy_executed_synthetic", "synthetic_prosail_d", "README.md", "outputs/synthetic/summary.json",
         "Legacy synthetic 2-param pulse rank 2/2 (cond 38.05); not EKF unknown-input estimator."),
        ("15_khuzestan_deploy", "deferred_3scene_qc", "real_s2_l2a_inventory_no_truth", "FINDING.md", "outputs/exploratory_s2b_st5_20261222/",
         "Per-scene PB 04.00 offset + AWS MTD_TL.xml fixed; 3 S2B scenes only (0.00-0.69% non-pos CWC); no local truth."),
        ("16_smapvex16_leaf_water_index", "executed_negative_promotion", "selection_exposed_external", "FINDING.md", "outputs/smapvex16_v1/summary.json",
         "Best OOF: GVMI_B8A_B11 (RMSE 0.2438 kg m-2, R2 0.5705, Sp 0.8394); Lasso ranked 8/17 and FAILED promotion gate; Canola holdout R2=-1.34."),
    ]
    rows = []
    for name, status, ev_class, doc_name, rel_art, takeaway in specs:
        exp_dir = exps_root / name
        doc_path = exp_dir / doc_name
        art_path = exp_dir / rel_art if rel_art else None
        rows.append({
            "experiment": name,
            "status": status,
            "evidence_class": ev_class,
            "doc_exists": bool(doc_path.exists()),
            "artifact_found": bool(art_path is not None and art_path.exists()),
            "artifact_relpath": rel_art,
            "key_takeaway": takeaway,
        })
    return pd.DataFrame(rows)


def _synthesize_literature(papers_dir: Path) -> pd.DataFrame:
    """Catalog verified metadata and scientific relevance of PDFs in /home/mahdi/Desktop/papers/."""
    catalog = [
        ("1-s2.0-S0034425724003274-main.pdf", "Zerah, Valero & Inglada (2024)", "RSE 312:114309",
         "LAI, CCC (PROSAIL-VAE)", "European crops", "Unlabeled S2 self-supervised physical inversion; reconstruction != exact parameter truth; priors govern posteriors."),
        ("1-s2.0-S0034425725002056-main.pdf", "Ma et al. (2025)", "RSE 326:114801",
         "CWC (leaf+canopy)", "Multi-site global", "Compact 5-neuron MLP ensemble on PROSAIL + SRF + noise; St-5 architecture; R=0.81, RMSE=0.046 g cm-2 (not Khuzestan)."),
        ("1-s2.0-S1569843222003569-main.pdf", "Hajeb, Hamzeh, Alavipanah, Neissi & Verrelst (2023)", "JAG 116:103168",
         "LAI, LSM (%wb), LCC, LNC", "Amir Kabir, Khuzestan (136 ESUs, 2020)", "EXACT study region (25 ha farms, 5 varieties, 7 ratoons); critical unit trap: LSM is leaf-sheath %wb, NOT Cw/CWC; BRANN RMSE LAI 0.48, LCC 5.85."),
        ("remotesensing-17-02014.pdf", "Qiu et al. (2025)", "Remote Sens. 17:2014",
         "LAI with weed layer", "Sugarcane field (tower+UAV)", "Weed layer alters NIR reflectance +13.58% (tower) / +42.53% (UAV); low LAI (<3) & erectophile canopies most vulnerable; PROSAIL overestimates sugarcane LAI."),
        ("forests-15-01463-v2.pdf", "Fang et al. (2024)", "Forests 15:1463",
         "Leaf EWT & CWC (SWI)", "Multi-vegetation (Hyperion)", "Canopy-to-leaf spectral down-scaling reduces structure/soil confounding (nRMSE 15.28%, adj R2 0.77 on hyperspectral; requires checking on 10-band S2)."),
        ("2306-6741-agro-16-01-61.pdf", "Filho et al. (2025)", "Scientia Agropecuaria 16(1):61-70",
         "Leaf N via PROSAIL fAPAR/CCC", "Brazilian sugarcane (2021/22)", "Demonstrates S2 PROSAIL fAPAR/CCC time series for sugarcane N; motivates noting fAPAR as future candidate."),
        ("حاجب علمی پژوهشی.pdf", "Akbari, Hajeb, Jeihouni & Hamze (2025)", "Iran J Remote Sens GIS 16(4):17-33",
         "Leaf LCC, N, water (PROSPECT)", "Leaf optical modeling", "Leaf-scale PROSPECT sensitivity background confirming separate spectral zones for Cab, N, and leaf water."),
    ]
    rows = []
    for fname, authors, venue, target, region, lesson in catalog:
        p = papers_dir / fname
        exists = p.exists()
        rows.append({
            "filename": fname,
            "present": exists,
            "size_mb": round(p.stat().st_size / 1e6, 2) if exists else None,
            "sha256_prefix": sha256_file(p)[:16] if exists else None,
            "authors": authors,
            "venue": venue,
            "target_variables": target,
            "study_context": region,
            "key_implication_for_exp17": lesson,
        })
    return pd.DataFrame(rows)


def run_wp0(
    out_dir: Path,
    s2_dir: Path = DEFAULT_S2_L2A_DIR,
    roi_dir: Path = DEFAULT_ROI_DIR,
    thesis_data_dir: Path = DEFAULT_THESIS_DATA_DIR,
    repo_data_dir: Path = DEFAULT_REPO_DATA_DIR,
    f0_dir: Path = DEFAULT_F0_DIR,
    papers_dir: Path = DEFAULT_PAPERS_DIR,
) -> dict:
    """Run WP0 read-only audit and save CSV/JSON artifacts under out_dir/wp0/."""
    wp0_dir = out_dir / "wp0"
    wp0_dir.mkdir(parents=True, exist_ok=True)

    thr_df, sr_summary = _audit_s2_screening(s2_dir)
    if not thr_df.empty:
        thr_df.to_csv(wp0_dir / "s2_l2a_cloud_thresholds.csv", index=False)

    s2_spectra_df, s2_scene_audit = _extract_s2b_farm_spectra(s2_dir, roi_dir)
    if not s2_spectra_df.empty:
        s2_spectra_df.to_csv(wp0_dir / "s2b_local_farm_spectra_no_truth.csv", index=False)

    sec_df, ecofi_summary = _audit_secondary_data(thesis_data_dir, repo_data_dir, f0_dir)
    sec_df.to_csv(wp0_dir / "secondary_data_inventory.csv", index=False)

    prior_df = _synthesize_prior_experiments(REPO_ROOT)
    prior_df.to_csv(wp0_dir / "prior_experiments_summary.csv", index=False)

    lit_df = _synthesize_literature(papers_dir)
    lit_df.to_csv(wp0_dir / "literature_synthesis.csv", index=False)

    cand_df = pd.DataFrame([{"candidate": k, **v} for k, v in CANDIDATE_META.items()])
    cand_df.to_csv(wp0_dir / "candidate_variables.csv", index=False)

    summary = {
        "evidence_class": "real_s2_l2a_inventory_no_truth_and_prior_synthesis",
        "s2_l2a_screening": sr_summary,
        "s2_l2a_downloaded_audit": s2_scene_audit,
        "ecofi_summary": ecofi_summary,
        "n_prior_experiments": int(len(prior_df)),
        "n_papers_cataloged": int(len(lit_df)),
        "n_papers_present": int(lit_df["present"].sum()),
    }
    (wp0_dir / "wp0_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    return {
        "summary": summary,
        "s2_thresholds": thr_df,
        "s2_farm_spectra": s2_spectra_df,
        "secondary_inventory": sec_df,
        "prior_experiments": prior_df,
        "literature": lit_df,
        "candidates": cand_df,
    }
