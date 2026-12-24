"""WP1 — 400-2500 nm spectral signatures, local Jacobians, PRCC, Saltelli-Sobol, and S2A/B/C SRF diffs."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import qmc, rankdata

from common import (
    BANDS,
    BROAD_14_RANGES,
    CANDIDATES,
    DEFAULT_GEOMETRY,
    FULL_14,
    FULL_15,
    INDEX_NAMES,
    NOMINAL,
    STRESS_15_RANGES,
    WAVELENGTH_NM,
    WEED,
    candidate_matrix_from_df,
    compute_indices_array,
    ident,
)

SWEEP_PARAMS = ("LAI", "Cab", "Cw", "Cm", "N", "Cbrown", "psoil", "rsoil", "tts")


def _prcc(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Partial rank correlation coefficient between each column of x and each column of y."""
    xr = np.apply_along_axis(rankdata, 0, x)
    yr = np.apply_along_axis(rankdata, 0, y)
    n, p = xr.shape
    m = yr.shape[1]
    out = np.full((p, m), np.nan, dtype=float)
    ones = np.ones((n, 1), dtype=float)
    for j in range(p):
        other = np.delete(xr, j, axis=1)
        design = np.hstack([ones, other])
        coef_x, *_ = np.linalg.lstsq(design, xr[:, j], rcond=None)
        rx = xr[:, j] - design @ coef_x
        coef_y, *_ = np.linalg.lstsq(design, yr, rcond=None)
        ry = yr - design @ coef_y
        rx_norm = np.linalg.norm(rx)
        ry_norm = np.linalg.norm(ry, axis=0)
        denom = rx_norm * ry_norm
        valid = denom > 0
        out[j, valid] = (rx @ ry[:, valid]) / denom[valid]
    return out


def compute_sobol_indices(
    y_a: np.ndarray,
    y_b: np.ndarray,
    y_ab: np.ndarray,
    n_boot: int = 500,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Saltelli (2010) S1 and Jansen (1999) ST estimators with vectorized bootstrap 95% CIs.

    y_a, y_b: (N, M)
    y_ab:     (p, N, M)
    Returns:  s1, s1_lo, s1_hi, st, st_lo, st_hi each of shape (p, M).
    """
    n, m = y_a.shape
    p = y_ab.shape[0]
    y_all = np.vstack([y_a, y_b])
    var = np.var(y_all, axis=0, ddof=1)
    safe_var = np.where(var > 1e-18, var, np.nan)

    s1_num = y_b[None, :, :] * (y_ab - y_a[None, :, :])
    st_num = 0.5 * (y_a[None, :, :] - y_ab) ** 2
    s1 = np.mean(s1_num, axis=1) / safe_var[None, :]
    st = np.mean(st_num, axis=1) / safe_var[None, :]

    if n_boot <= 0 or n < 8:
        nan_arr = np.full_like(s1, np.nan)
        return s1, nan_arr, nan_arr, st, nan_arr, nan_arr

    rng = np.random.default_rng(seed)
    s1_boot = np.empty((n_boot, p, m), dtype=float)
    st_boot = np.empty((n_boot, p, m), dtype=float)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        ya_b = y_a[idx]
        yb_b = y_b[idx]
        var_b = np.var(np.vstack([ya_b, yb_b]), axis=0, ddof=1)
        safe_v = np.where(var_b > 1e-18, var_b, np.nan)
        s1_boot[b] = np.mean(s1_num[:, idx, :], axis=1) / safe_v[None, :]
        st_boot[b] = np.mean(st_num[:, idx, :], axis=1) / safe_v[None, :]

    s1_lo, s1_hi = np.nanpercentile(s1_boot, [2.5, 97.5], axis=0)
    st_lo, st_hi = np.nanpercentile(st_boot, [2.5, 97.5], axis=0)
    return s1, s1_lo, s1_hi, st, st_lo, st_hi


def _run_batch_spectra(df: pd.DataFrame) -> np.ndarray:
    """Run PROSAIL-D 1-nm spectra for each row of df containing 14 broad parameters."""
    n = len(df)
    specs = np.empty((n, WAVELENGTH_NM.size), dtype=float)
    records = df.to_dict(orient="records")
    for i, rec in enumerate(records):
        geom = {"tts": rec["tts"], "tto": rec["tto"], "psi": rec["psi"]}
        specs[i] = ident.run_prosail_d_spectrum(rec, geometry=geom)
    return specs


def _generate_spectral_sweeps(srf_s2a: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate 400-2500 nm curves for parameter sweeps and weed linear mixtures."""
    rows = []
    # Subsample wavelength grid to 5 nm for compact CSV storage while preserving all spectral features
    wl_idx = np.arange(0, WAVELENGTH_NM.size, 5)
    wl_sub = WAVELENGTH_NM[wl_idx]

    nominal_spec = ident.run_prosail_d_spectrum(NOMINAL, geometry=DEFAULT_GEOMETRY)
    weed_spec = ident.run_prosail_d_spectrum(WEED, geometry=DEFAULT_GEOMETRY)
    band_rows = []

    def _record(group: str, param_val: str, spec: np.ndarray):
        for w, r in zip(wl_sub, spec[wl_idx]):
            rows.append({"sweep": group, "level": param_val, "wavelength_nm": float(w), "reflectance": float(r)})
        s2 = ident.convolve_spectra(WAVELENGTH_NM, spec, srf_s2a)[0]
        band_rows.append({"sweep": group, "level": param_val, **{f"R_{b}": float(v) for b, v in zip(BANDS, s2)}})

    _record("nominal", "nominal", nominal_spec)
    _record("weed_endmember", "pure_weed", weed_spec)
    for fw in (0.0, 0.25, 0.5):
        _record("weed_mixture", f"f={fw:.2f}", (1.0 - fw) * nominal_spec + fw * weed_spec)

    for param in SWEEP_PARAMS:
        lo, hi = BROAD_14_RANGES[param]
        levels = np.linspace(lo, hi, 5)
        for val in levels:
            p = dict(NOMINAL)
            g = dict(DEFAULT_GEOMETRY)
            if param in ("tts", "tto", "psi"):
                g[param] = float(val)
            else:
                p[param] = float(val)
            spec = ident.run_prosail_d_spectrum(p, geometry=g)
            _record(param, f"{val:.4g}", spec)

    return pd.DataFrame(rows), pd.DataFrame(band_rows)


def _generate_local_sensitivity(srf_s2a: dict) -> pd.DataFrame:
    frames = []
    regimes = [("nominal", 3.0, 0.0), ("low_LAI", 0.5, 0.0), ("mid_LAI", 2.5, 0.0), ("high_LAI", 5.0, 0.0)]
    for label, lai_val, wf in regimes:
        base = dict(NOMINAL)
        base["LAI"] = lai_val
        base.update(DEFAULT_GEOMETRY)
        sens, _ = ident.scenario_jacobian_at(
            base=base, weed_fraction=wf, param_names=FULL_14,
            ranges_map=BROAD_14_RANGES, srf=srf_s2a, sigma=0.003,
        )
        sens.insert(0, "regime", label)
        frames.append(sens)

    for label, lai_val in (("weed_nominal", 3.0), ("weed_low_LAI", 0.5)):
        base = dict(NOMINAL)
        base["LAI"] = lai_val
        base.update(DEFAULT_GEOMETRY)
        sens, _ = ident.scenario_jacobian_at(
            base=base, weed_fraction=0.25, param_names=FULL_15,
            ranges_map=STRESS_15_RANGES, srf=srf_s2a, sigma=0.003,
        )
        sens.insert(0, "regime", label)
        frames.append(sens)
    return pd.concat(frames, ignore_index=True)


def run_wp1(
    out_dir: Path,
    srfs: dict[str, tuple[dict, Path, str]],
    n_sobol_base: int = 256,
    n_global_prcc: int = 600,
    n_boot: int = 500,
    seed: int = 42,
) -> dict:
    """Execute WP1 and write tables under out_dir/wp1/."""
    wp1_dir = out_dir / "wp1"
    wp1_dir.mkdir(parents=True, exist_ok=True)
    srf_s2a, srf_s2b, srf_s2c = srfs["S2A"][0], srfs["S2B"][0], srfs["S2C"][0]

    # 1. 400-2500 nm spectral signature sweeps
    curves_df, sweep_bands_df = _generate_spectral_sweeps(srf_s2a)
    curves_df.to_csv(wp1_dir / "spectral_signatures_400_2500nm.csv", index=False)
    sweep_bands_df.to_csv(wp1_dir / "spectral_sweeps_s2a_bands.csv", index=False)

    # 2. Local finite-difference sensitivities across LAI regimes + weed
    local_df = _generate_local_sensitivity(srf_s2a)
    local_df.to_csv(wp1_dir / "local_sensitivity_jacobians.csv", index=False)

    # 3. Saltelli-Sobol (14 clean params) + free S2A/S2B/S2C SRF difference comparison on A matrix
    d = len(FULL_14)
    sobol_gen = qmc.Sobol(d=2 * d, scramble=True, seed=seed)
    m_pow2 = int(np.ceil(np.log2(max(2, n_sobol_base))))
    n_base = 2 ** m_pow2
    raw = sobol_gen.random_base2(m=m_pow2)
    lower = np.array([BROAD_14_RANGES[k][0] for k in FULL_14], dtype=float)
    upper = np.array([BROAD_14_RANGES[k][1] for k in FULL_14], dtype=float)
    mat_a = qmc.scale(raw[:, :d], lower, upper)
    mat_b = qmc.scale(raw[:, d:], lower, upper)

    df_a = pd.DataFrame(mat_a, columns=list(FULL_14))
    df_b = pd.DataFrame(mat_b, columns=list(FULL_14))
    specs_a = _run_batch_spectra(df_a)
    specs_b = _run_batch_spectra(df_b)

    bands_a_s2a = ident.convolve_spectra(WAVELENGTH_NM, specs_a, srf_s2a)
    bands_b_s2a = ident.convolve_spectra(WAVELENGTH_NM, specs_b, srf_s2a)
    idx_a_s2a = compute_indices_array(bands_a_s2a)
    idx_b_s2a = compute_indices_array(bands_b_s2a)
    outputs_a = np.hstack([bands_a_s2a, idx_a_s2a])
    outputs_b = np.hstack([bands_b_s2a, idx_b_s2a])
    out_names = list(BANDS) + list(INDEX_NAMES)

    outputs_ab = np.empty((d, n_base, len(out_names)), dtype=float)
    for i in range(d):
        mat_abi = mat_a.copy()
        mat_abi[:, i] = mat_b[:, i]
        df_abi = pd.DataFrame(mat_abi, columns=list(FULL_14))
        specs_abi = _run_batch_spectra(df_abi)
        b_abi = ident.convolve_spectra(WAVELENGTH_NM, specs_abi, srf_s2a)
        outputs_ab[i] = np.hstack([b_abi, compute_indices_array(b_abi)])

    s1, s1_lo, s1_hi, st, st_lo, st_hi = compute_sobol_indices(
        outputs_a, outputs_b, outputs_ab, n_boot=n_boot, seed=seed + 101
    )
    sobol_rows = []
    for i, pname in enumerate(FULL_14):
        for j, oname in enumerate(out_names):
            sobol_rows.append({
                "parameter": pname,
                "output": oname,
                "output_type": "band" if j < len(BANDS) else "index",
                "S1": float(s1[i, j]), "S1_ci_lo": float(s1_lo[i, j]), "S1_ci_hi": float(s1_hi[i, j]),
                "ST": float(st[i, j]), "ST_ci_lo": float(st_lo[i, j]), "ST_ci_hi": float(st_hi[i, j]),
            })
    sobol_df = pd.DataFrame(sobol_rows)
    sobol_df.to_csv(wp1_dir / "sobol_indices_clean14.csv", index=False)

    # 4. S2A vs S2B vs S2C SRF difference on identical 1-nm spectra (df_a)
    bands_a_s2b = ident.convolve_spectra(WAVELENGTH_NM, specs_a, srf_s2b)
    bands_a_s2c = ident.convolve_spectra(WAVELENGTH_NM, specs_a, srf_s2c)
    srf_rows = []
    for label, b_other in (("S2A_vs_S2B", bands_a_s2b), ("S2A_vs_S2C", bands_a_s2c)):
        diff = np.abs(bands_a_s2a - b_other)
        for j, band in enumerate(BANDS):
            srf_rows.append({
                "comparison": label, "feature": band, "feature_type": "band",
                "mean_abs_diff": float(np.mean(diff[:, j])),
                "p95_abs_diff": float(np.percentile(diff[:, j], 95)),
                "max_abs_diff": float(np.max(diff[:, j])),
            })
        idiff = np.abs(idx_a_s2a - compute_indices_array(b_other))
        for j, iname in enumerate(INDEX_NAMES):
            srf_rows.append({
                "comparison": label, "feature": iname, "feature_type": "index",
                "mean_abs_diff": float(np.nanmean(idiff[:, j])),
                "p95_abs_diff": float(np.nanpercentile(idiff[:, j], 95)),
                "max_abs_diff": float(np.nanmax(idiff[:, j])),
            })
    srf_diff_df = pd.DataFrame(srf_rows)
    srf_diff_df.to_csv(wp1_dir / "srf_platform_differences.csv", index=False)

    # 5. Global LHS-PRCC (clean 14 + combined_stress 15 incl. weed_fraction)
    ss = np.random.SeedSequence(seed + 202).spawn(2)
    df_clean = ident.sample_lhs(BROAD_14_RANGES, n_global_prcc, int(ss[0].generate_state(1)[0]))
    specs_clean = _run_batch_spectra(df_clean)
    b_clean = ident.convolve_spectra(WAVELENGTH_NM, specs_clean, srf_s2a)
    y_clean = np.hstack([b_clean, compute_indices_array(b_clean)])
    prcc_clean = _prcc(df_clean[list(FULL_14)].to_numpy(float), y_clean)

    df_weed = ident.sample_lhs(STRESS_15_RANGES, n_global_prcc, int(ss[1].generate_state(1)[0]))
    specs_cane_w = _run_batch_spectra(df_weed[list(FULL_14)])
    b_cane_w = ident.convolve_spectra(WAVELENGTH_NM, specs_cane_w, srf_s2a)
    b_mix = np.empty_like(b_cane_w)
    for idx_r, rec in enumerate(df_weed.to_dict(orient="records")):
        wp = dict(WEED)
        wp["psoil"] = rec["psoil"]
        wp["rsoil"] = rec["rsoil"]
        geom = {"tts": rec["tts"], "tto": rec["tto"], "psi": rec["psi"]}
        b_w = ident.convolve_spectra(WAVELENGTH_NM, ident.run_prosail_d_spectrum(wp, geometry=geom), srf_s2a)[0]
        fw = rec["weed_fraction"]
        b_mix[idx_r] = (1.0 - fw) * b_cane_w[idx_r] + fw * b_w
    y_weed = np.hstack([b_mix, compute_indices_array(b_mix)])
    prcc_weed = _prcc(df_weed[list(FULL_15)].to_numpy(float), y_weed)

    prcc_rows = []
    for pool_name, pnames, mat in (
        ("clean_14", FULL_14, prcc_clean),
        ("combined_stress_15_with_weed", FULL_15, prcc_weed),
    ):
        for i, pname in enumerate(pnames):
            for j, oname in enumerate(out_names):
                prcc_rows.append({
                    "pool": pool_name,
                    "parameter": pname,
                    "output": oname,
                    "output_type": "band" if j < len(BANDS) else "index",
                    "prcc": float(mat[i, j]),
                })
    prcc_df = pd.DataFrame(prcc_rows)
    prcc_df.to_csv(wp1_dir / "prcc_sensitivity.csv", index=False)

    # Candidate sensitivity summary for decision matrix (max |ST| and max |PRCC| across 10 bands)
    cand_sens = []
    for cand in CANDIDATES:
        target_params = ("Cw", "LAI") if cand == "CWC_green" else ("Cab", "LAI") if cand == "CCC" else (cand,)
        sub_s = sobol_df[(sobol_df["output_type"] == "band") & (sobol_df["parameter"].isin(target_params))]
        sub_p = prcc_df[(prcc_df["pool"] == "clean_14") & (prcc_df["output_type"] == "band") & (prcc_df["parameter"].isin(target_params))]
        best_band_st = sub_s.groupby("output")["ST"].mean().sort_values(ascending=False)
        cand_sens.append({
            "candidate": cand,
            "mean_top_band_ST": float(best_band_st.iloc[0]),
            "top_band_ST": str(best_band_st.index[0]),
            "max_abs_band_PRCC": float(sub_p["prcc"].abs().max()),
        })
    pd.DataFrame(cand_sens).to_csv(wp1_dir / "candidate_sensitivity_summary.csv", index=False)

    # Save a compact target correlation check against spectral indices (clean 14 pool)
    cands_clean = candidate_matrix_from_df(df_clean)
    idx_clean_df = pd.DataFrame(y_clean[:, len(BANDS):], columns=list(INDEX_NAMES))
    corr_rows = []
    for cand in CANDIDATES:
        for iname in INDEX_NAMES:
            corr_rows.append({
                "candidate": cand,
                "index": iname,
                "spearman_clean14": float(cands_clean[cand].corr(idx_clean_df[iname], method="spearman")),
                "pearson_clean14": float(cands_clean[cand].corr(idx_clean_df[iname], method="pearson")),
            })
    pd.DataFrame(corr_rows).to_csv(wp1_dir / "candidate_index_correlations.csv", index=False)

    summary = {
        "evidence_class": "synthetic_prosail_d",
        "n_sobol_base": int(n_base),
        "n_sobol_prosail_calls": int(n_base * (d + 2)),
        "n_global_prcc_per_pool": int(n_global_prcc),
        "n_boot_sobol": int(n_boot),
        "s2a_vs_s2b_max_band_diff": float(srf_diff_df[(srf_diff_df["comparison"] == "S2A_vs_S2B") & (srf_diff_df["feature_type"] == "band")]["max_abs_diff"].max()),
        "s2a_vs_s2c_max_band_diff": float(srf_diff_df[(srf_diff_df["comparison"] == "S2A_vs_S2C") & (srf_diff_df["feature_type"] == "band")]["max_abs_diff"].max()),
    }
    (wp1_dir / "wp1_summary.json").write_text(json.dumps(summary, indent=2))
    return {
        "summary": summary,
        "curves": curves_df,
        "sweep_bands": sweep_bands_df,
        "local": local_df,
        "sobol": sobol_df,
        "prcc": prcc_df,
        "srf_diff": srf_diff_df,
        "pool_clean_df": df_clean,
        "pool_clean_bands_s2a": b_clean,
        "pool_weed_df": df_weed,
        "pool_weed_bands_s2a": b_mix,
    }
