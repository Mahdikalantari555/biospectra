"""CLI runner for Experiment 17 — Stage-1 Target Feasibility & Screening."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from common import (  # noqa: E402
    DEFAULT_F0_DIR,
    DEFAULT_PAPERS_DIR,
    DEFAULT_REPO_DATA_DIR,
    DEFAULT_ROI_DIR,
    DEFAULT_S2_L2A_DIR,
    DEFAULT_SRF_DIR,
    DEFAULT_THESIS_DATA_DIR,
    REPO_ROOT,
    collect_env_info,
    ensure_fresh_output_dir,
    json_default,
    load_all_s2_srfs,
    peak_rss_mb,
)
from decision_matrix import build_decision_matrix  # noqa: E402
from plots import generate_all_plots  # noqa: E402
from wp0_audit import run_wp0  # noqa: E402
from wp1_sensitivity import run_wp1  # noqa: E402
from wp2_identifiability import run_wp2  # noqa: E402
from wp3_baselines import run_wp3  # noqa: E402

MODE_DEFAULTS = {
    "pilot": {
        "n_train": 200, "n_val": 80, "n_test": 100, "n_stress": 80,
        "n_sobol_base": 32, "n_global_prcc": 150, "n_boot_sobol": 100,
        "n_mlp_members": 3, "mlp_max_iter": 150, "n_boot_wp3": 500,
    },
    "main": {
        "n_train": 4000, "n_val": 1000, "n_test": 1500, "n_stress": 500,
        "n_sobol_base": 256, "n_global_prcc": 600, "n_boot_sobol": 500,
        "n_mlp_members": 12, "mlp_max_iter": 400, "n_boot_wp3": 2000,
    },
}


def _git_head() -> str:
    try:
        r = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else "unknown"
    except Exception:
        return "unknown"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=("pilot", "main"), default="pilot")
    p.add_argument("--out", required=True, help="Fresh output directory (refuses non-empty unless --force).")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--srf-dir", type=Path, default=DEFAULT_SRF_DIR)
    p.add_argument("--s2-l2a-dir", type=Path, default=DEFAULT_S2_L2A_DIR)
    p.add_argument("--roi-dir", type=Path, default=DEFAULT_ROI_DIR)
    p.add_argument("--thesis-data-dir", type=Path, default=DEFAULT_THESIS_DATA_DIR)
    p.add_argument("--repo-data-dir", type=Path, default=DEFAULT_REPO_DATA_DIR)
    p.add_argument("--f0-dir", type=Path, default=DEFAULT_F0_DIR)
    p.add_argument("--papers-dir", type=Path, default=DEFAULT_PAPERS_DIR)
    p.add_argument("--n-train", type=int, default=None)
    p.add_argument("--n-val", type=int, default=None)
    p.add_argument("--n-test", type=int, default=None)
    p.add_argument("--n-stress", type=int, default=None)
    p.add_argument("--n-sobol-base", type=int, default=None)
    p.add_argument("--n-global-prcc", type=int, default=None)
    p.add_argument("--n-mlp-members", type=int, default=None)
    p.add_argument("--mlp-max-iter", type=int, default=None)
    p.add_argument("--force", action="store_true")
    return p


def main(argv=None) -> int:
    t0 = time.perf_counter()
    args = build_parser().parse_args(argv)
    cfg = dict(MODE_DEFAULTS[args.mode])
    for key in ("n_train", "n_val", "n_test", "n_stress", "n_sobol_base", "n_global_prcc", "n_mlp_members", "mlp_max_iter"):
        val = getattr(args, key)
        if val is not None:
            cfg[key] = int(val)

    out_dir = ensure_fresh_output_dir(args.out, force=args.force)
    srfs = load_all_s2_srfs(args.srf_dir)

    timings = {}
    t = time.perf_counter()
    wp0_res = run_wp0(
        out_dir=out_dir, s2_dir=args.s2_l2a_dir, roi_dir=args.roi_dir,
        thesis_data_dir=args.thesis_data_dir, repo_data_dir=args.repo_data_dir,
        f0_dir=args.f0_dir, papers_dir=args.papers_dir,
    )
    timings["wp0_s"] = round(time.perf_counter() - t, 3)

    t = time.perf_counter()
    wp1_res = run_wp1(
        out_dir=out_dir, srfs=srfs,
        n_sobol_base=cfg["n_sobol_base"],
        n_global_prcc=cfg["n_global_prcc"],
        n_boot=cfg["n_boot_sobol"],
        seed=args.seed,
    )
    timings["wp1_s"] = round(time.perf_counter() - t, 3)

    t = time.perf_counter()
    wp2_res = run_wp2(
        out_dir=out_dir, srfs=srfs,
        pool_clean_df=wp1_res["pool_clean_df"],
        pool_clean_bands_s2a=wp1_res["pool_clean_bands_s2a"],
        seed=args.seed,
    )
    timings["wp2_s"] = round(time.perf_counter() - t, 3)

    t = time.perf_counter()
    wp3_res = run_wp3(
        out_dir=out_dir, srfs=srfs,
        n_train=cfg["n_train"], n_val=cfg["n_val"], n_test=cfg["n_test"], n_stress=cfg["n_stress"],
        n_mlp_members=cfg["n_mlp_members"], mlp_max_iter=cfg["mlp_max_iter"],
        n_boot=cfg["n_boot_wp3"], seed=args.seed,
    )
    timings["wp3_s"] = round(time.perf_counter() - t, 3)

    dm_df = build_decision_matrix(out_dir, wp1_res, wp2_res, wp3_res, wp0_res)

    t = time.perf_counter()
    figs = generate_all_plots(out_dir, srfs, wp0_res, wp1_res, wp2_res, wp3_res, dm_df)
    timings["plots_s"] = round(time.perf_counter() - t, 3)

    total_s = round(time.perf_counter() - t0, 3)
    metadata = {
        "experiment": "17_target_feasibility_and_screening",
        "mode": args.mode,
        "status": "executed_stage1_screening_target_open",
        "target_decision": "OPEN_pending_user_review",
        "evidence_classes": [
            "synthetic_prosail_d",
            "real_s2_l2a_inventory_no_truth",
            "selection_exposed_external",
            "prior_experiment_synthesis",
        ],
        "seed": args.seed,
        "config": cfg,
        "git_head": _git_head(),
        "environment": collect_env_info(),
        "srf_provenance": {plat: {"path": str(path), "sha256": h} for plat, (_, path, h) in srfs.items()},
        "timings_seconds": timings,
        "total_runtime_seconds": total_s,
        "peak_rss_mb": round(peak_rss_mb(), 2),
        "figures_generated": figs,
        "command": " ".join(sys.argv),
    }
    (out_dir / "run_metadata.json").write_text(json.dumps(metadata, indent=2, default=json_default))
    print(json.dumps({
        "output_directory": str(out_dir),
        "mode": args.mode,
        "total_runtime_seconds": total_s,
        "timings_seconds": timings,
        "peak_rss_mb": metadata["peak_rss_mb"],
        "figures_count": len(figs),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
