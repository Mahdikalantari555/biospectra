"""Focused tests for the paired candidate-vs-NDMI robustness evaluation (F-07 resolution).

Covers:
  * paired bootstrap uses the SAME resampled indices for both models (not independent)
  * bootstrap determinism given a seed
  * frozen candidate deserialization preserves coefficients (no refit/coefficient change)
  * F-07: saved robustness.csv is reproducible from current code + frozen candidate
  * build_arms determinism and correct clean base
  * integration: outputs, structure, identical sample_ids/valid masks for both models,
    provenance metadata, and reproducibility from the recorded command/seed
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))

import paired_robustness as pr  # noqa: E402
import experiment as exp  # noqa: E402
from retrieval_core import load_srf, sample_truths, forward  # noqa: E402

EXP_ROOT = Path(__file__).resolve().parents[1]
MAIN_OUT = EXP_ROOT / "outputs" / "main_s2a_20261219"
SHARED = EXP_ROOT.parents[0] / "shared"
CANDIDATE_JSON = MAIN_OUT / "symbolic_candidate.json"
BASELINE_CSV = MAIN_OUT / "baseline_benchmark.csv"
SAVED_ROBUSTNESS = MAIN_OUT / "robustness.csv"
SRF_PATH = SHARED / "sentinel2_srf_v5" / "srf_v5_s2a_msi.csv"


def _args(out: Path, **overrides) -> object:
    argv = ["--out", str(out), "--n", "24", "--bootstrap-seed", "123", "--n-boot", "100"]
    for k, v in overrides.items():
        argv += [f"--{k.replace('_', '-')}", str(v)]
    return pr.parser().parse_args(argv)


def _arm_metrics_from_samples(samples: pd.DataFrame, arm_id: str) -> dict:
    sub = samples[samples.arm_id == arm_id]
    v = sub[sub.valid == True]
    yc = v.candidate_pred.to_numpy() - v.reference_cwc_kg_m2.to_numpy()
    yb = v.ndmi_pred.to_numpy() - v.reference_cwc_kg_m2.to_numpy()
    return {
        "candidate_rmse": float(np.sqrt(np.mean(yc ** 2))),
        "candidate_mae": float(np.mean(np.abs(yc))),
        "ndmi_rmse": float(np.sqrt(np.mean(yb ** 2))),
        "ndmi_mae": float(np.mean(np.abs(yb))),
    }


# --- paired bootstrap properties (no PROSAIL needed) ---

def test_paired_bootstrap_uses_same_indices_for_both_models():
    # If candidate == baseline exactly, every paired replicate delta must be exactly 0.
    # Independent resampling would produce non-zero deltas here.
    rng = np.random.default_rng(0)
    n = 60
    y = rng.uniform(0.1, 3.0, n)
    pred = y + rng.normal(0, 0.3, n)
    boot = pr.paired_bootstrap(y, pred, pred, seed=5, n_boot=300)
    assert np.allclose(boot["_d_rmse"], 0.0, atol=0.0)
    assert np.allclose(boot["_d_mae"], 0.0, atol=0.0)
    assert boot["delta_rmse_mean"] == pytest.approx(0.0, abs=0.0)


def test_paired_bootstrap_deterministic_given_seed():
    rng = np.random.default_rng(1)
    n = 80
    y = rng.uniform(0.1, 3.0, n)
    cand = y + rng.normal(0, 0.2, n)
    base = y + rng.normal(0, 0.8, n)
    b1 = pr.paired_bootstrap(y, cand, base, seed=999, n_boot=200)
    b2 = pr.paired_bootstrap(y, cand, base, seed=999, n_boot=200)
    assert np.array_equal(b1["_d_rmse"], b2["_d_rmse"])
    assert np.array_equal(b1["_d_mae"], b2["_d_mae"])
    assert b1["delta_rmse_ci95"] == b2["delta_rmse_ci95"]


def test_paired_bootstrap_correct_sign_when_candidate_strictly_better():
    # cand_err = 0.5 * base_err pointwise -> candidate strictly better on every sample,
    # so every paired replicate delta must be negative.
    rng = np.random.default_rng(2)
    n = 100
    y = rng.uniform(0.1, 3.0, n)
    base_err = rng.normal(0, 1.0, n)
    base = y + base_err
    cand = y + 0.5 * base_err
    boot = pr.paired_bootstrap(y, cand, base, seed=7, n_boot=300)
    assert np.all(boot["_d_rmse"] < 0)
    assert np.all(boot["_d_mae"] < 0)
    assert boot["delta_rmse_ci95"][1] < 0  # entire 95% CI below zero


# --- frozen candidate deserialization (no refit / coefficient change) ---

def test_reconstruct_candidate_matches_saved_coefficients():
    fit = pr.reconstruct_candidate(CANDIDATE_JSON)
    cand = json.loads(CANDIDATE_JSON.read_text())
    active = {t["term"]: t for t in cand["terms"]}
    assert len(cand["terms"]) == cand["n_active_terms"] == 17
    # Every active coefficient matches the saved standardized coefficient exactly.
    for term in cand["terms"]:
        idx = fit["feature_names"].index(term["term"])
        assert fit["model"].coef_[idx] == pytest.approx(term["standardized_coefficient"], abs=1e-15)
        assert fit["scaler"].mean_[idx] == pytest.approx(term["mean"], abs=1e-15)
        assert fit["scaler"].scale_[idx] == pytest.approx(term["scale"], abs=1e-15)
    assert fit["intercept"] == pytest.approx(cand["intercept"], abs=1e-15)
    # Inactive terms have exactly zero coefficient.
    assert np.count_nonzero(fit["model"].coef_) == 17


def test_reconstruct_candidate_reproduces_saved_locked_test():
    """Deserialized frozen model reproduces the original locked-test CWC RMSE (no refit)."""
    fit = pr.reconstruct_candidate(CANDIDATE_JSON)
    srf = load_srf(SRF_PATH)
    _, test_y, test_r = exp.make_design(512, 42 + 20000, srf)
    features, _ = exp._feature_matrix(exp.build_indices(test_r), test_r)
    pred = exp._predict_symbolic(fit, features)
    m = exp._metrics(test_y["cwc_kg_m2"].to_numpy(), pred)
    saved = json.loads((MAIN_OUT / "model_comparison.json").read_text())["symbolic_locked_test_metrics"]
    assert m["rmse"] == pytest.approx(saved["rmse"], abs=1e-12)
    assert m["mae"] == pytest.approx(saved["mae"], abs=1e-12)


# --- F-07: saved robustness.csv reproducibility ---

def test_check_saved_robustness_reproduces_saved_file():
    """F-07 resolution: current code + frozen candidate reproduces saved robustness.csv exactly."""
    srf = load_srf(SRF_PATH)
    variants = {}
    for platform_name in ("S2B", "S2C"):
        sibling = SRF_PATH.with_name(
            __import__("re").sub(r"s2[a-c]", platform_name.lower(), SRF_PATH.name, count=1))
        if sibling.is_file():
            variants[platform_name] = load_srf(sibling)
    repro = pr.check_saved_robustness(
        CANDIDATE_JSON, srf, variants, BASELINE_CSV, SAVED_ROBUSTNESS,
        n=256, base_seed=42 + 40000)
    assert repro["all_arms_matched_in_saved"] is True
    assert repro["max_abs_rmse_diff"] < 1e-12
    assert repro["reproduced_exactly_within_1e-12"] is True


# --- arm construction determinism ---

def test_build_arms_deterministic_and_clean_base_matches_forward():
    srf = load_srf(SRF_PATH)
    arms1 = pr.build_arms(64, 42 + 40000, srf, {})
    arms2 = pr.build_arms(64, 42 + 40000, srf, {})
    def digest(arms):
        return np.concatenate([a["observed"] for a in arms])
    assert np.array_equal(digest(arms1), digest(arms2))
    # clean arm observed == forward(sample_truths(64, base_seed))
    expected_clean = np.vstack([forward(p, srf) for p in sample_truths(64, 42 + 40000)])
    clean = [a for a in arms1 if a["arm_id"] == "clean_reference"][0]
    assert np.allclose(clean["observed"], expected_clean, atol=0.0)
    # 8 arms with no SRF variants (clean + 3 noise + geometry + soil + structure + correlation);
    # with S2B/S2C variants -> 10.
    assert len(arms1) == 8
    arms_full = pr.build_arms(64, 42 + 40000, srf,
                             {"S2B": load_srf(SRF_PATH.with_name("srf_v5_s2b_msi.csv")),
                              "S2C": load_srf(SRF_PATH.with_name("srf_v5_s2c_msi.csv"))})
    assert len(arms_full) == 10
    assert {a["arm_id"] for a in arms_full} == {
        "clean_reference", "noise_0.001", "noise_0.003", "noise_0.005",
        "geometry_shift", "soil_background_shift", "leaf_structure_shift",
        "cw_lai_correlation_shift", "srf_s2b", "srf_s2c"}


# --- integration: outputs, structure, metadata, reproducibility ---

def test_paired_evaluation_integration_small_n(tmp_path):
    out = tmp_path / "run"
    args = _args(out, n=24, bootstrap_seed=123, n_boot=100, orig_n=256)
    summary = pr.run(args)
    # Required files exist
    for name in ("summary.json", "arm_metrics.csv", "paired_bootstrap.csv",
                 "sample_predictions.csv", "robustness_reproduction_check.csv"):
        assert (out / name).is_file(), name
    arm = pd.read_csv(out / "arm_metrics.csv")
    samples = pd.read_csv(out / "sample_predictions.csv")
    boot = pd.read_csv(out / "paired_bootstrap.csv")
    assert len(arm) == 10
    assert {"candidate_rmse", "ndmi_rmse", "delta_rmse", "delta_mae",
            "delta_rmse_ci95_low", "delta_rmse_ci95_high"}.issubset(arm.columns)
    # per-arm metrics recompute from sample-level predictions
    for _, row in arm.iterrows():
        rec = _arm_metrics_from_samples(samples, row.arm_id)
        assert rec["candidate_rmse"] == pytest.approx(row.candidate_rmse, abs=1e-12)
        assert rec["ndmi_rmse"] == pytest.approx(row.ndmi_rmse, abs=1e-12)
        assert rec["candidate_mae"] == pytest.approx(row.candidate_mae, abs=1e-12)
        assert rec["ndmi_mae"] == pytest.approx(row.ndmi_mae, abs=1e-12)
    # both models share identical sample_ids and valid masks per arm
    for arm_id, sub in samples.groupby("arm_id"):
        assert (sub.candidate_pred.notna() == sub.ndmi_pred.notna()).all()
        assert sorted(sub.sample_id.tolist()) == list(range(len(sub)))
    # no missing/invalid
    assert (arm.candidate_missing_invalid == 0).all()
    assert (arm.ndmi_missing_invalid == 0).all()
    # bootstrap: 10 arms x n_boot
    assert boot.arm_id.nunique() == 10
    assert (boot.groupby("arm_id").size() == 100).all()
    # frozen coefficients unchanged and reproduction check exact
    assert summary["frozen_candidate"]["coefficients_match_saved"] is True
    assert summary["frozen_candidate"]["n_active_terms"] == 17
    assert summary["robustness_reproduction_check"]["reproduced_exactly_within_1e-12"] is True
    # provenance metadata present
    for key in ("exact_command", "seed", "robustness_base_seed", "bootstrap_seed_master",
                "n_boot", "rng_implementation", "git_commit", "script_sha256",
                "config_sha256", "candidate_json_sha256", "sample_set_sha256",
                "bootstrap_method", "metric_definitions", "perturbation_definitions"):
        assert key in summary, key
    assert summary["ndmi_baseline"]["note"].startswith("Frozen calibration")
    assert summary["frozen_candidate"]["note"].startswith("Deserialized")


def test_paired_evaluation_reproducible_from_recorded_command(tmp_path):
    """Re-running with the recorded command and seed reproduces the outputs."""
    run1 = tmp_path / "run1"
    run2 = tmp_path / "run2"
    common = dict(n=24, bootstrap_seed=123, n_boot=100, orig_n=256)
    pr.run(_args(run1, **common))
    pr.run(_args(run2, **common))
    a = pd.read_csv(run1 / "arm_metrics.csv")
    b = pd.read_csv(run2 / "arm_metrics.csv")
    assert a.equals(b)
    # F-07 reproduction check is also deterministic across runs.
    assert pd.read_csv(run1 / "robustness_reproduction_check.csv").equals(
        pd.read_csv(run2 / "robustness_reproduction_check.csv"))
    sa = json.loads((run1 / "summary.json").read_text())
    sb = json.loads((run2 / "summary.json").read_text())
    assert sa["sample_set_sha256"] == sb["sample_set_sha256"]
    assert sa["config_sha256"] == sb["config_sha256"]
    assert sa["script_sha256"] == sb["script_sha256"]
    assert sa["candidate_json_sha256"] == sb["candidate_json_sha256"]
    # sample-level predictions identical too
    assert pd.read_csv(run1 / "sample_predictions.csv").equals(
        pd.read_csv(run2 / "sample_predictions.csv"))
