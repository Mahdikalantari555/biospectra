"""Train authoritative F1 Ma-2025 St-5 single-output 12x5-neuron median ensembles (S2A or S2B).

Physics grounded in Ma et al. (RSE 2025) & Weiss & Baret (2016/2020 SL2P):
- Inputs (St-5, 7 features): B4, B8A, B11, NDII=(B8A-B11)/(B8A+B11), cos(SZA), cos(VZA), cos(RAA)
- Separate single-output 12-member 5-hidden-neuron tanh MLP ensembles (median aggregation):
    - CWC_green_g_cm2 (= Cw_cm * LAI; kg m-2 = 10 * g cm-2)
    - LAI_m2_m2
    - Cw_cm
- PROSAIL-D forward simulations with right-skewed LAI, non-zero cbrown, coupled LWC=Cw/(Cw+Cm),
  wider soil brightness/wetness, and additive+multiplicative Gaussian Sentinel-2 reflectance noise.
- Never overwrites an existing output directory. Zero tuning on real evaluation data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import resource
import sys
import time
import warnings
from pathlib import Path

import joblib
import numpy as np
import prosail
import scipy
import sklearn
from sklearn.exceptions import ConvergenceWarning

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "experiments" / "11_retrieval_mlp"))
sys.path.insert(0, str(ROOT / "experiments" / "shared"))
from ablate_f1 import (  # noqa: E402
    add_s2_noise,
    extract_feature_set,
    fit_single_target_ensemble,
    metrics_dict,
    predict_ensemble_median,
    sample_weiss_params,
    simulate_database,
)
from retrieval_core import load_srf  # noqa: E402

MODEL_SCHEMA = "biospectra-f1-st5-weiss-v1"
FEATURE_NAMES = ("B4", "B8A", "B11", "NDII", "cos_solar_zenith", "cos_view_zenith", "cos_relative_azimuth")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(args: argparse.Namespace) -> dict:
    t0 = time.perf_counter()
    if args.out_dir.exists():
        raise FileExistsError(f"Refusing to overwrite {args.out_dir}")
    args.out_dir.mkdir(parents=True)
    srf = load_srf(args.srf)
    srf_sha = _sha256(args.srf)

    params, geom = sample_weiss_params(args.samples, args.seed)
    refl_clean = simulate_database(params, geom, srf, f"{args.sensor}_weiss")
    refl_noisy = add_s2_noise(refl_clean, args.seed + 2000, add_sigma=0.005, mult_sigma=0.025)

    x_all = extract_feature_set(refl_noisy, geom, "st5")
    targets = {
        "cwc_green_g_cm2": params["cw"] * params["lai"],
        "lai_m2_m2": params["lai"],
        "cw_cm": params["cw"],
    }

    rng = np.random.default_rng(args.seed + 3000)
    order = rng.permutation(args.samples)
    tr_end = int(0.70 * args.samples)
    va_end = int(0.85 * args.samples)
    tr_ids, va_ids, te_ids = order[:tr_end], order[tr_end:va_end], order[va_end:]

    bundles = {}
    metrics = {}
    convergence = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=ConvergenceWarning)
        warnings.filterwarnings("ignore", message="A column-vector y was passed")
        for idx, (tname, y_all) in enumerate(targets.items()):
            t_s = time.perf_counter()
            ests, iters = fit_single_target_ensemble(
                x_all[tr_ids], y_all[tr_ids],
                n_models=args.models, hidden=(5,),
                max_iter=args.max_iter, seed=args.seed + idx * 100,
            )
            bundles[tname] = ests
            convergence[tname] = {
                "member_n_iter": iters,
                "members_hitting_max_iter": sum(1 for n in iters if n >= args.max_iter),
            }
            m = {}
            for split_name, ids in (("validation", va_ids), ("locked_test", te_ids)):
                pred = predict_ensemble_median(ests, x_all[ids])
                m[split_name] = metrics_dict(y_all[ids], pred)
            metrics[tname] = m
            print(
                f"[{args.sensor} {tname}] {time.perf_counter() - t_s:.1f}s | "
                f"test RMSE={m['locked_test']['rmse']:.5f} R2={m['locked_test']['r2']:.4f} "
                f"sp={m['locked_test']['spearman']:.4f} hit_max={convergence[tname]['members_hitting_max_iter']}/{args.models}",
                flush=True,
            )

    artifact = {
        "schema": MODEL_SCHEMA,
        "sensor": args.sensor,
        "feature_mode": "st5",
        "feature_names": FEATURE_NAMES,
        "hidden_layer_sizes": (5,),
        "n_models": int(args.models),
        "aggregation": "median",
        "target_units": {
            "cwc_green_g_cm2": "g cm-2 (= 0.1 * kg m-2; green leaves only)",
            "lai_m2_m2": "m2 m-2",
            "cw_cm": "cm (= g cm-2 at rho_water=1 g cm-3)",
        },
        "srf_path": str(args.srf),
        "srf_sha256": srf_sha,
        "noise_model": {"type": "gaussian_add_mult", "add_sigma": 0.005, "mult_sigma": 0.025},
        "priors": "weiss_sl2p_inspired_cbrown_lwc_coupled_v1",
        "estimators": bundles,
    }
    model_path = args.out_dir / "model.joblib"
    joblib.dump(artifact, model_path, compress=3)
    report = {
        "schema": MODEL_SCHEMA,
        "sensor": args.sensor,
        "model_path": str(model_path),
        "model_sha256": _sha256(model_path),
        "srf_path": str(args.srf),
        "srf_sha256": srf_sha,
        "seed": args.seed,
        "samples": args.samples,
        "split": {"train": len(tr_ids), "validation": len(va_ids), "locked_test": len(te_ids)},
        "n_models": args.models,
        "max_iter": args.max_iter,
        "convergence": convergence,
        "metrics": metrics,
        "runtime_env": {
            "python": platform.python_version(),
            "executable": sys.executable,
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "sklearn": sklearn.__version__,
            "prosail": getattr(prosail, "__version__", "unknown"),
            "joblib": joblib.__version__,
            "peak_rss_kb": int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),
        },
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "evidence_scope": "synthetic PROSAIL-D holdout; evaluate separately on locked SMAPVEX16 and GROUNDED EO",
    }
    report_path = args.out_dir / "model.training.json"
    report_path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sensor", choices=("S2A", "S2B"), required=True)
    ap.add_argument("--srf", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--samples", type=int, default=80460)
    ap.add_argument("--models", type=int, default=12)
    ap.add_argument("--max-iter", type=int, default=500)
    ap.add_argument("--seed", type=int, default=42)
    run(ap.parse_args())


if __name__ == "__main__":
    main()
