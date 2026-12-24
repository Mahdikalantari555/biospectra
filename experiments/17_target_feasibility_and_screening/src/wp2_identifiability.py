"""WP2 — Identifiability stress tests, CORE_6/CANOPY_9/FULL FIMs, SVD loadings, equifinality pairs."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from common import (
    BANDS,
    BROAD_14_RANGES,
    CANDIDATES,
    CANOPY_9,
    CORE_6,
    DEFAULT_GEOMETRY,
    FULL_11,
    FULL_14,
    FULL_15,
    NOMINAL,
    PROSAIL_11_RANGES,
    STRESS_15_RANGES,
    candidate_gradient_scaled,
    candidate_matrix_from_df,
    ident,
)

SCENARIO_CONFIGS = (
    ("clean_reference", {"psoil": 0.5, "rsoil": 1.0, "tts": 30.0, "tto": 0.0, "psi": 0.0}, 0.0),
    ("geometry_variation", {"psoil": 0.5, "rsoil": 1.0, "tts": 52.0, "tto": 8.0, "psi": 120.0}, 0.0),
    ("soil_variation", {"psoil": 0.75, "rsoil": 1.30, "tts": 30.0, "tto": 0.0, "psi": 0.0}, 0.0),
    ("weed_mixture", {"psoil": 0.5, "rsoil": 1.0, "tts": 30.0, "tto": 0.0, "psi": 0.0}, 0.25),
    ("combined_stress", {"psoil": 0.75, "rsoil": 1.30, "tts": 52.0, "tto": 8.0, "psi": 120.0}, 0.25),
)

LAI_REGIMES = (("low_LAI", 0.5), ("mid_LAI", 2.5), ("nominal", 3.0), ("high_LAI", 5.0))
NOISE_LEVELS = (0.001, 0.003, 0.005, 0.010)


def _eval_candidate_ses(
    diag: dict,
    base: dict[str, float],
    param_names: tuple[str, ...],
    ranges_map: dict[str, tuple[float, float]],
    weed_fraction: float,
    weed_target: str = "crop_share",
) -> list[dict]:
    full_rank = diag["full_column_rank"]
    cov_unreg = np.linalg.pinv(np.asarray(diag["fim"], dtype=float), hermitian=True)
    cov_map = np.asarray(diag["prior_augmented_cov"], dtype=float) if "prior_augmented_cov" in diag else None
    rows = []
    for cand in CANDIDATES:
        g = candidate_gradient_scaled(base, cand, param_names, ranges_map, weed_fraction, weed_target)
        se_unreg = float(np.sqrt(max(0.0, g @ cov_unreg @ g))) if full_rank else None
        se_map = float(np.sqrt(max(0.0, g @ cov_map @ g))) if cov_map is not None else None
        rows.append({
            "candidate": cand,
            "weed_target": weed_target,
            "unreg_delta_method_se": se_unreg,
            "map_delta_method_se": se_map,
        })
    return rows


def find_equifinality_pairs(
    bands: np.ndarray,
    df_params: pd.DataFrame,
    sigma: float = 0.003,
    seed: int = 42,
    max_pairs: int = 5000,
) -> tuple[pd.DataFrame, dict]:
    """Identify distinct latent states producing nearly indistinguishable noisy S2 spectra."""
    rng = np.random.default_rng(seed)
    noisy = np.asarray(bands, dtype=float) + rng.normal(0.0, sigma, size=bands.shape)
    radius = float(2.0 * np.sqrt(bands.shape[1]) * sigma)
    tree = cKDTree(noisy)
    raw_pairs = list(tree.query_pairs(r=radius, output_type="ndarray"))
    n_total_pairs = len(raw_pairs)
    mode = "radius_2sqrtM_sigma"
    if n_total_pairs == 0:
        # Fallback: report each sample's single closest spectral twin with actual distance recorded
        dists, idxs = tree.query(noisy, k=2)
        pairs = np.column_stack([np.arange(len(noisy)), idxs[:, 1]])
        n_total_pairs = len(pairs)
        mode = "nearest_neighbor_fallback"
        d_spec = dists[:, 1]
    else:
        pairs = np.asarray(raw_pairs, dtype=int)
        if len(pairs) > max_pairs:
            pick = rng.choice(len(pairs), size=max_pairs, replace=False)
            pairs = pairs[pick]
        d_spec = np.linalg.norm(noisy[pairs[:, 0]] - noisy[pairs[:, 1]], axis=1)

    cands = candidate_matrix_from_df(df_params)
    summary = {
        "mode": mode, "radius": radius, "sigma": sigma,
        "n_pool": int(len(noisy)), "n_pairs_found": int(n_total_pairs),
        "n_pairs_sampled": int(len(pairs)),
        "mean_spectral_dist": float(np.mean(d_spec)),
        "min_spectral_dist": float(np.min(d_spec)),
    }
    rows = []
    for cand in CANDIDATES:
        vals = cands[cand].to_numpy(float)
        span = float(max(vals.max() - vals.min(), 1e-12))
        diff = np.abs(vals[pairs[:, 0]] - vals[pairs[:, 1]])
        rel = diff / span
        rows.append({
            "candidate": cand,
            "n_pairs": int(len(pairs)),
            "median_abs_delta": float(np.median(diff)),
            "p90_abs_delta": float(np.percentile(diff, 90)),
            "p99_abs_delta": float(np.percentile(diff, 99)),
            "median_rel_delta_of_span": float(np.median(rel)),
            "p90_rel_delta_of_span": float(np.percentile(rel, 90)),
            "max_rel_delta_of_span": float(np.max(rel)),
            "mean_spectral_dist": float(np.mean(d_spec)),
        })
    return pd.DataFrame(rows), summary


def run_wp2(
    out_dir: Path,
    srfs: dict[str, tuple[dict, Path, str]],
    pool_clean_df: pd.DataFrame,
    pool_clean_bands_s2a: np.ndarray,
    seed: int = 42,
) -> dict:
    """Execute WP2 identifiability diagnostics and save tables under out_dir/wp2/."""
    wp2_dir = out_dir / "wp2"
    wp2_dir.mkdir(parents=True, exist_ok=True)
    srf_s2a = srfs["S2A"][0]

    diag_rows = []
    se_rows = []
    loadings_rows = []
    cosine_export = {}

    for scenario, overrides, wf in SCENARIO_CONFIGS:
        for lai_label, lai_val in LAI_REGIMES:
            base = dict(NOMINAL)
            base.update(DEFAULT_GEOMETRY)
            base.update(overrides)
            base["LAI"] = lai_val
            geom = {k: base[k] for k in ("tts", "tto", "psi")}

            subsets = [
                ("CORE_6", CORE_6, PROSAIL_11_RANGES),
                ("CANOPY_9", CANOPY_9, PROSAIL_11_RANGES),
                ("FULL_15" if wf > 0 else "FULL_14", FULL_15 if wf > 0 else FULL_14, STRESS_15_RANGES if wf > 0 else BROAD_14_RANGES),
            ]
            for sname, pnames, rmap in subsets:
                _, diag = ident.scenario_jacobian_at(
                    base=base, weed_fraction=wf, param_names=pnames,
                    ranges_map=rmap, srf=srf_s2a, sigma=0.003,
                    geometry=geom, prior_std_scaled=0.5,
                    return_svd_vectors=(lai_label == "nominal" and sname.startswith("FULL_")),
                )
                diag_rows.append({
                    "platform": "S2A",
                    "scenario": scenario,
                    "lai_regime": lai_label,
                    "subset": sname,
                    "n_bands": diag["n_bands"],
                    "n_parameters": diag["n_parameters"],
                    "rank": diag["rank"],
                    "full_column_rank": diag["full_column_rank"],
                    "condition_number_unreg": diag["condition_number"],
                    "condition_number_map": diag["prior_augmented_condition_number"],
                    "sv_max": diag["singular_values"][0],
                    "sv_min": diag["singular_values"][-1],
                    "weed_fraction": wf,
                })
                for r in _eval_candidate_ses(diag, base, pnames, rmap, wf, weed_target="crop_share"):
                    se_rows.append({
                        "platform": "S2A", "scenario": scenario, "lai_regime": lai_label,
                        "subset": sname, "sigma_refl": 0.003, **r,
                    })
                if lai_label == "nominal" and sname.startswith("FULL_"):
                    v_mat = np.asarray(diag["right_singular_vectors"], dtype=float)
                    for k_mode in range(min(4, v_mat.shape[1])):
                        for p_idx, pname in enumerate(pnames):
                            loadings_rows.append({
                                "scenario": scenario, "subset": sname, "mode": f"v{k_mode+1}",
                                "singular_value": diag["singular_values"][k_mode],
                                "parameter": pname, "loading": float(v_mat[p_idx, k_mode]),
                            })
                    if scenario in ("clean_reference", "combined_stress"):
                        cosine_export[scenario] = {
                            "parameters": list(pnames),
                            "cosine_similarity": diag["column_cosine_similarity"],
                        }

    # Noise sensitivity sweep on CORE_6 & CANOPY_9 at nominal clean_reference
    noise_rows = []
    base_nom = dict(NOMINAL)
    base_nom.update(DEFAULT_GEOMETRY)
    for sigma in NOISE_LEVELS:
        for sname, pnames in (("CORE_6", CORE_6), ("CANOPY_9", CANOPY_9)):
            _, diag = ident.scenario_jacobian_at(
                base=base_nom, weed_fraction=0.0, param_names=pnames,
                ranges_map=PROSAIL_11_RANGES, srf=srf_s2a, sigma=sigma,
                geometry=DEFAULT_GEOMETRY, prior_std_scaled=0.5,
            )
            for r in _eval_candidate_ses(diag, base_nom, pnames, PROSAIL_11_RANGES, 0.0):
                noise_rows.append({"subset": sname, "sigma_refl": sigma, "condition_number_unreg": diag["condition_number"], **r})

    # S2A vs S2B vs S2C identifiability stability at nominal CORE_6 & CANOPY_9
    plat_rows = []
    for plat in ("S2A", "S2B", "S2C"):
        for sname, pnames in (("CORE_6", CORE_6), ("CANOPY_9", CANOPY_9)):
            _, diag = ident.scenario_jacobian_at(
                base=base_nom, weed_fraction=0.0, param_names=pnames,
                ranges_map=PROSAIL_11_RANGES, srf=srfs[plat][0], sigma=0.003,
                geometry=DEFAULT_GEOMETRY, prior_std_scaled=0.5,
            )
            plat_rows.append({
                "platform": plat, "subset": sname,
                "rank": diag["rank"],
                "condition_number_unreg": diag["condition_number"],
                "condition_number_map": diag["prior_augmented_condition_number"],
            })

    # Equifinality / near-indistinguishable spectra pairs on noisy clean pool
    eq_df, eq_summary = find_equifinality_pairs(pool_clean_bands_s2a, pool_clean_df, sigma=0.003, seed=seed)

    diag_df = pd.DataFrame(diag_rows)
    se_df = pd.DataFrame(se_rows)
    loadings_df = pd.DataFrame(loadings_rows)
    noise_df = pd.DataFrame(noise_rows)
    plat_df = pd.DataFrame(plat_rows)

    diag_df.to_csv(wp2_dir / "jacobian_diagnostics.csv", index=False)
    se_df.to_csv(wp2_dir / "candidate_delta_method_se.csv", index=False)
    loadings_df.to_csv(wp2_dir / "svd_right_singular_loadings.csv", index=False)
    noise_df.to_csv(wp2_dir / "noise_sweep_fim_se.csv", index=False)
    plat_df.to_csv(wp2_dir / "platform_identifiability_stability.csv", index=False)
    if not eq_df.empty:
        eq_df.to_csv(wp2_dir / "equifinality_pairs_summary.csv", index=False)
    (wp2_dir / "cosine_similarity.json").write_text(json.dumps(cosine_export, indent=2))
    (wp2_dir / "equifinality_meta.json").write_text(json.dumps(eq_summary, indent=2))

    # Candidate nominal identifiability summary for decision matrix
    nom_c6 = se_df[(se_df["scenario"] == "clean_reference") & (se_df["lai_regime"] == "nominal") & (se_df["subset"] == "CORE_6")]
    nom_c9 = se_df[(se_df["scenario"] == "clean_reference") & (se_df["lai_regime"] == "nominal") & (se_df["subset"] == "CANOPY_9")]
    comb_f = se_df[(se_df["scenario"] == "combined_stress") & (se_df["lai_regime"] == "nominal") & (se_df["subset"] == "FULL_15")]
    summary = {
        "evidence_class": "synthetic_prosail_d",
        "equifinality": eq_summary,
        "clean_nominal_core6_cond": float(diag_df[(diag_df["scenario"] == "clean_reference") & (diag_df["lai_regime"] == "nominal") & (diag_df["subset"] == "CORE_6")]["condition_number_unreg"].iloc[0]),
        "clean_nominal_canopy9_cond": float(diag_df[(diag_df["scenario"] == "clean_reference") & (diag_df["lai_regime"] == "nominal") & (diag_df["subset"] == "CANOPY_9")]["condition_number_unreg"].iloc[0]),
        "clean_nominal_full14_unreg_rank": int(diag_df[(diag_df["scenario"] == "clean_reference") & (diag_df["lai_regime"] == "nominal") & (diag_df["subset"] == "FULL_14")]["rank"].iloc[0]),
        "clean_nominal_full14_map_cond": float(diag_df[(diag_df["scenario"] == "clean_reference") & (diag_df["lai_regime"] == "nominal") & (diag_df["subset"] == "FULL_14")]["condition_number_map"].iloc[0]),
        "n_core6_rows": int(len(nom_c6)),
        "n_canopy9_rows": int(len(nom_c9)),
        "n_comb_full15_rows": int(len(comb_f)),
    }
    (wp2_dir / "wp2_summary.json").write_text(json.dumps(summary, indent=2))
    return {
        "summary": summary,
        "diagnostics": diag_df,
        "candidate_se": se_df,
        "loadings": loadings_df,
        "noise_sweep": noise_df,
        "platform_stability": plat_df,
        "equifinality": eq_df,
        "cosine": cosine_export,
    }
