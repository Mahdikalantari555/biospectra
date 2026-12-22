"""F2 re-evaluation with frozen Ma-2025 St-5 F1 retrieval and realistic above-threshold irrigation pulses.

Compares against the previous 20k stand-in finding (f2_full_20261222) and explicitly tests whether
irrigation pulse magnitude and timing become locally identifiable when soil storage S crosses
water_stress_threshold (unlike the earlier drydown-locked irrigation_pulse scenarios).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "studio-app" / "backend" / "src"))
sys.path.insert(0, str(ROOT / "experiments" / "shared"))
sys.path.insert(0, str(ROOT / "experiments" / "11_retrieval_mlp"))
sys.path.insert(0, str(ROOT / "experiments" / "12_twin_identifiability"))

from ablate_f1 import extract_feature_set, predict_ensemble_median  # noqa: E402
from biospectra.temporal import CanopyWaterProcess, ProcessParameters, finite_difference_jacobian, identifiability_report  # noqa: E402
from retrieval_core import forward, load_srf  # noqa: E402


def _simulate_traj(params: ProcessParameters, initial: np.ndarray, forcing: dict, pulses: list[tuple[int, float]]) -> np.ndarray:
    proc = CanopyWaterProcess(params)
    t_len = len(forcing["gdd"])
    state = np.array(initial, dtype=float)
    out = np.empty((t_len, 3), dtype=float)
    irr = np.zeros(t_len, dtype=float)
    for d, amt in pulses:
        if 0 <= d < t_len:
            irr[d] += amt
    for t in range(t_len):
        state = proc.step(
            state,
            np.array([
                float(forcing["gdd"][t]),
                float(forcing["rain"][t]),
                float(forcing["et0"][t]),
                float(irr[t]),
            ], dtype=np.float64),
        )
        out[t] = state
    return out


def _make_forcing(n_days: int, seed: int, et0_mean: float = 5.0, rain_prob: float = 0.08, rain_mm: float = 8.0) -> dict:
    rng = np.random.default_rng(seed)
    gdd = rng.uniform(12.0, 20.0, n_days)
    et0 = np.clip(rng.normal(et0_mean, 0.8, n_days), 2.5, 8.0)
    rain = (rng.random(n_days) < rain_prob) * rng.uniform(0.5 * rain_mm, 1.5 * rain_mm, n_days)
    return {"gdd": gdd, "et0": et0, "rain": rain}


def _render_and_retrieve(
    traj: np.ndarray, obs_days: np.ndarray, srf: dict, st5_ests: dict, sigma_refl: float, seed: int,
) -> dict:
    rng = np.random.default_rng(seed)
    refl = np.empty((len(obs_days), 10), dtype=np.float64)
    geom = np.empty((len(obs_days), 3), dtype=np.float64)
    for i, d in enumerate(obs_days):
        geom[i] = [28.0 + 6.0 * np.sin(d / 35.0), 4.0, 120.0]
        r_clean = forward({
            "lai": float(max(0.05, traj[d, 0])),
            "cw": float(np.clip(traj[d, 1], 0.0005, 0.05)),
            "cab": 42.0, "car": 9.0, "cm": 0.007, "n": 1.5,
            "lidfa": 50.0, "hspot": 0.12, "rsoil": 1.0, "psoil": 0.7,
            "tts": float(geom[i, 0]), "tto": float(geom[i, 1]), "psi": float(geom[i, 2]),
        }, srf)
        refl[i] = np.clip(r_clean + rng.normal(0.0, sigma_refl, 10), 0.0, 1.0)
    x = extract_feature_set(refl, geom, "st5")
    pred_lai = predict_ensemble_median(st5_ests["lai_m2_m2"], x)
    pred_cw = predict_ensemble_median(st5_ests["cw_cm"], x)
    pred_cwc_kg = predict_ensemble_median(st5_ests["cwc_green_g_cm2"], x) * 10.0

    t_lai = traj[obs_days, 0]
    t_cw = traj[obs_days, 1]
    t_cwc_kg = 10.0 * t_lai * t_cw

    def _m(t, p):
        return {
            "rmse": float(np.sqrt(mean_squared_error(t, p))),
            "bias": float(np.mean(p - t)),
            "r2": float(r2_score(t, p)) if np.std(t) > 1e-9 else None,
        }

    return {"LAI_m2_m2": _m(t_lai, pred_lai), "Cw_cm": _m(t_cw, pred_cw), "CWC_green_kg_m2": _m(t_cwc_kg, pred_cwc_kg)}


def _state_identifiability(params: ProcessParameters, initial: np.ndarray, forcing: dict, obs_days: np.ndarray, pulses: list[tuple[int, float]]) -> dict:
    scales = np.array([1.0, 0.01, 1.0])
    def obs_fn(x0):
        tr = _simulate_traj(params, np.clip(x0, [0.05, 0.0005, 0.0], [10.0, 0.05, 1.0]), forcing, pulses)
        return np.column_stack([tr[obs_days, 0], tr[obs_days, 1] / 0.01]).ravel()
    jac = finite_difference_jacobian(obs_fn, initial, step=1e-4)
    rep = identifiability_report(jac, parameter_scales=scales, relative_tolerance=1e-6)
    cond = rep["condition_number"]
    return {
        "rank": int(rep["rank"]),
        "condition_number": float(cond) if cond is not None and np.isfinite(cond) else 1e6,
        "singular_values": [float(s) for s in rep["singular_values"]],
        "k2_fallback": bool(rep["rank"] < 3),
    }


def _irrigation_identifiability(params: ProcessParameters, initial: np.ndarray, forcing: dict, obs_days: np.ndarray, pulse_day: int, pulse_mm: float) -> dict:
    def obs_fn(theta):
        scale, day_shift = float(theta[0]), float(theta[1])
        # Smooth continuous timing via linear split between adjacent days
        d_raw = float(np.clip(pulse_day + day_shift, 0.0, len(forcing["gdd"]) - 2.0))
        di = int(np.floor(d_raw))
        w = d_raw - di
        amt = max(0.0, scale) * pulse_mm
        ps = [(di, amt * (1.0 - w)), (di + 1, amt * w)]
        tr = _simulate_traj(params, initial, forcing, ps)
        return np.column_stack([tr[obs_days, 0], tr[obs_days, 1] / 0.01]).ravel()
    jac = finite_difference_jacobian(obs_fn, np.array([1.0, 0.0]), step=0.05)
    rep = identifiability_report(jac, relative_tolerance=1e-6)
    cond = rep["condition_number"]
    return {
        "rank": int(rep["rank"]),
        "condition_number": float(cond) if cond is not None and np.isfinite(cond) else 1e6,
        "singular_values": [float(s) for s in rep["singular_values"]],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", type=Path, required=True)
    ap.add_argument("--srf", type=Path, default=ROOT / "experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    if args.out_dir.exists():
        raise FileExistsError(f"Refusing to overwrite {args.out_dir}")
    args.out_dir.mkdir(parents=True)

    t0 = time.perf_counter()
    bundle = joblib.load(args.model)
    st5_ests = bundle["estimators"]
    srf = load_srf(args.srf)

    base_params = ProcessParameters(
        lai_max=5.5, lai_growth_per_gdd=0.008, lai_senescence_per_day=0.002,
        water_stress_threshold=0.35, cw_max_cm=0.025, cw_relaxation_days=6.0,
        soil_capacity_mm=160.0, kc_min=0.25, kc_max=1.10,
    )
    obs_days_5d = np.arange(0, 120, 5)
    obs_days_gap = np.array([d for d in obs_days_5d if not (45 <= d <= 65)])

    scenarios = [
        ("baseline_active_growth", base_params, np.array([0.8, 0.015, 0.70]), _make_forcing(120, 101, et0_mean=4.2, rain_prob=0.12), obs_days_5d, [], 0.003, None),
        ("irrigation_crossing_threshold", base_params, np.array([1.2, 0.014, 0.55]), _make_forcing(120, 102, et0_mean=4.5, rain_prob=0.03), obs_days_5d, [(35, 35.0), (70, 35.0)], 0.003, (35, 35.0)),
        ("irrigation_crossing_high_noise", base_params, np.array([1.2, 0.014, 0.55]), _make_forcing(120, 102, et0_mean=4.5, rain_prob=0.03), obs_days_5d, [(35, 35.0), (70, 35.0)], 0.012, (35, 35.0)),
        ("irrigation_drydown_locked_ctrl", base_params, np.array([1.2, 0.014, 0.25]), _make_forcing(120, 103, et0_mean=6.0, rain_prob=0.01), obs_days_5d, [(40, 10.0)], 0.003, (40, 10.0)),
        ("cloud_gap_20d", base_params, np.array([0.8, 0.015, 0.70]), _make_forcing(120, 101, et0_mean=4.2, rain_prob=0.12), obs_days_gap, [], 0.003, None),
        ("no_growth_negative_control", ProcessParameters(lai_max=5.5, lai_growth_per_gdd=1e-9, lai_senescence_per_day=0.0, water_stress_threshold=1.0, cw_max_cm=0.025, cw_relaxation_days=6.0, soil_capacity_mm=160.0, kc_min=0.25, kc_max=1.10), np.array([3.0, 0.015, 0.30]), _make_forcing(120, 104, et0_mean=4.5), obs_days_5d, [], 0.003, None),
    ]

    results = {}
    for name, params, x0, forcing, obs_days, pulses, sigma, irr_test in scenarios:
        traj = _simulate_traj(params, x0, forcing, pulses)
        days_fw_pos = int(np.sum(traj[:, 2] > params.water_stress_threshold))
        retr = _render_and_retrieve(traj, obs_days, srf, st5_ests, sigma, args.seed + hash(name) % 1000)
        sid = _state_identifiability(params, x0, forcing, obs_days, pulses)
        iid = _irrigation_identifiability(params, x0, forcing, obs_days, irr_test[0], irr_test[1]) if irr_test else None
        results[name] = {
            "n_obs": int(len(obs_days)),
            "sigma_refl": sigma,
            "days_S_above_threshold": days_fw_pos,
            "S_min_max": [float(traj[:, 2].min()), float(traj[:, 2].max())],
            "LAI_min_max": [float(traj[:, 0].min()), float(traj[:, 0].max())],
            "retrieval": retr,
            "state_identifiability": sid,
            "irrigation_identifiability": iid,
        }
        irr_str = f"irr_rank={iid['rank']}/2 (cond={iid['condition_number']:.1f})" if iid else "irr=n/a"
        print(
            f"[{name}] S>thr={days_fw_pos}/120 | state={sid['rank']}/3 (cond={sid['condition_number']:.1f}) | {irr_str} | "
            f"LAI RMSE={retr['LAI_m2_m2']['rmse']:.3f} bias={retr['LAI_m2_m2']['bias']:+.3f} | "
            f"Cw RMSE={retr['Cw_cm']['rmse']:.5f} bias={retr['Cw_cm']['bias']:+.5f} | "
            f"CWC RMSE={retr['CWC_green_kg_m2']['rmse']:.3f} bias={retr['CWC_green_kg_m2']['bias']:+.3f}",
            flush=True,
        )

    out = {
        "model": str(args.model),
        "model_schema": bundle.get("schema"),
        "srf": str(args.srf),
        "evidence_scope": "synthetic PROSAIL-D twin with frozen F1 St-5 Weiss/SL2P ensemble; NOT field validation",
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "scenarios": results,
    }
    (args.out_dir / "summary.json").write_text(json.dumps(out, indent=2, allow_nan=False) + "\n")
    print(f"Wrote {args.out_dir / 'summary.json'} in {out['elapsed_s']}s", flush=True)


if __name__ == "__main__":
    main()
