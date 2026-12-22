"""Temporal state-space demonstration endpoint (clearly labelled synthetic)."""

from __future__ import annotations

import numpy as np
from fastapi import APIRouter

from biospectra.api.schemas import TemporalDemoRequest
from biospectra.temporal import (
    CanopyWaterProcess,
    cwc_green_kg_m2,
    ekf_rts_smoother,
    observe_canopy_state,
    simulate_irrigation_pulse,
)

router = APIRouter(tags=["temporal"])


@router.post("/temporal/demo")
def temporal_demo(payload: TemporalDemoRequest) -> dict:
    """Run a synthetic EKF-RTS canopy-water assimilation demo with irrigation pulse."""
    days = int(payload.days)
    seed = int(payload.seed)
    obs_interval = int(payload.obs_interval_days)
    noise_std = float(payload.noise_std)
    irrigation_day = int(min(max(payload.irrigation_day, 1), days - 2))
    irrigation_mm = float(payload.irrigation_mm)

    rng = np.random.default_rng(seed)
    process = CanopyWaterProcess()

    # Smooth seasonal-like forcing: [GDD, rain_mm, ET0_mm]
    t = np.arange(days, dtype=np.float64)
    gdd = 11.0 + 3.0 * np.sin(2.0 * np.pi * t / max(days, 30))
    rain = np.where((np.arange(days) % 14) == 6, 4.0, 0.0)
    et0 = 4.2 + 1.0 * np.sin(2.0 * np.pi * (t - 10.0) / max(days, 30))
    base_forcings = np.column_stack([gdd, rain, et0])

    initial_truth = np.array([1.2, 0.018, 0.55], dtype=np.float64)
    truth_states = simulate_irrigation_pulse(
        process,
        initial_truth,
        base_forcings,
        magnitude_mm=irrigation_mm,
        pulse_day=float(irrigation_day),
    )
    truth_lai = truth_states[:, 0]
    truth_cw = truth_states[:, 1]
    truth_cwc = cwc_green_kg_m2(truth_cw, truth_lai)

    # Observations are generated at regular intervals with a simulated cloud gap.
    obs = np.full((days, 2), np.nan, dtype=np.float64)
    lai_noise = max(noise_std * 2.5, 0.0)
    cw_noise = max(noise_std * 0.025, 0.0)
    gap_start = min(max(irrigation_day - 3, 5), max(days - 8, 5))
    gap_end = min(gap_start + 5, days - 1)
    for k in range(days):
        if (k + 1) % obs_interval == 0 and not (gap_start <= k < gap_end):
            obs[k, 0] = max(0.0, truth_states[k + 1, 0] + float(rng.normal(0.0, lai_noise)))
            obs[k, 1] = max(0.0, truth_states[k + 1, 1] + float(rng.normal(0.0, cw_noise)))

    # Filter/smoother does NOT see the unknown irrigation pulse in forcing.
    r_lai = max(lai_noise ** 2, 1e-4)
    r_cw = max(cw_noise ** 2, 1e-6)
    result = ekf_rts_smoother(
        observations=obs,
        forcings=base_forcings,
        initial_state=np.array([1.1, 0.017, 0.50], dtype=np.float64),
        initial_covariance=np.diag([0.25, 4e-5, 0.08]),
        process_covariance=np.diag([0.004, 2e-6, 0.015]),
        observation_covariance=np.diag([r_lai, r_cw]),
        transition=lambda x, u: process.step(x, u),
        observation=observe_canopy_state,
    )

    smoothed_lai = np.maximum(0.0, result.smoothed_state[:, 0])
    smoothed_cw = np.maximum(0.0, result.smoothed_state[:, 1])
    smoothed_cwc = cwc_green_kg_m2(smoothed_cw, smoothed_lai)

    # First-order Gaussian delta-method std for CWC = 10 * LAI * Cw.
    cov = result.smoothed_covariance
    var_lai = np.maximum(cov[:, 0, 0], 0.0)
    var_cw = np.maximum(cov[:, 1, 1], 0.0)
    cov_lc = cov[:, 0, 1]
    var_cwc = 100.0 * np.maximum(
        smoothed_cw ** 2 * var_lai
        + smoothed_lai ** 2 * var_cw
        + 2.0 * smoothed_lai * smoothed_cw * cov_lc,
        0.0,
    )
    smoothed_std = np.sqrt(var_cwc)

    obs_mask = np.all(np.isfinite(obs), axis=1)
    obs_indices = np.flatnonzero(obs_mask)
    observed_days = [int(i + 1) for i in obs_indices.tolist()]
    observed_cwc_arr = cwc_green_kg_m2(obs[obs_indices, 1], obs[obs_indices, 0]) if obs_indices.size else np.array([], dtype=np.float64)

    rmse_obs = (
        float(np.sqrt(np.mean((observed_cwc_arr - truth_cwc[obs_indices + 1]) ** 2)))
        if obs_indices.size
        else 0.0
    )
    rmse_smoothed = float(np.sqrt(np.mean((smoothed_cwc - truth_cwc) ** 2)))
    mean_std = float(np.mean(smoothed_std))

    return {
        "evidence_level": "synthetic_demo",
        "claim_level": "synthetic-recovery-software-test",
        "target_note": "leaf-green CWC = 10 * Cw [cm] * LAI (kg m⁻² ground); excludes stem and sheath water.",
        "caveats": [
            "این نمایش صرفاً یک شبیه‌سازی مصنوعی (inverse-crime twin) برای تست نرم‌افزار است و اعتبارسنجی میدانی محسوب نمی‌شود.",
            "کواریانس هموارساز EKF-RTS یک تقریب گوسی موضعی است و بدون کالیبراسیون بیرونی نباید به‌عنوان بازه پسین یا اعتبار آماری تفسیر شود.",
            "هدف محاسبه‌شده CWC برگ سبز (10×Cw×LAI بر حسب kg m⁻²) است و آب ساقه/غلاف را شامل نمی‌شود.",
        ],
        "dates_day": [int(i) for i in range(days + 1)],
        "truth_cwc": [round(float(v), 6) for v in truth_cwc.tolist()],
        "truth_lai": [round(float(v), 6) for v in truth_lai.tolist()],
        "observed_days": observed_days,
        "observed_cwc": [round(float(v), 6) for v in observed_cwc_arr.tolist()],
        "smoothed_cwc": [round(float(v), 6) for v in smoothed_cwc.tolist()],
        "smoothed_std": [round(float(v), 6) for v in smoothed_std.tolist()],
        "smoothed_lai": [round(float(v), 6) for v in smoothed_lai.tolist()],
        "irrigation_days": [irrigation_day] if irrigation_mm > 0 else [],
        "metrics": {
            "rmse_obs": round(rmse_obs, 6),
            "rmse_smoothed": round(rmse_smoothed, 6),
            "mean_std": round(mean_std, 6),
        },
        "config": {
            "days": days,
            "seed": seed,
            "obs_interval_days": obs_interval,
            "noise_std": noise_std,
            "irrigation_day": irrigation_day,
            "irrigation_mm": irrigation_mm,
        },
    }
