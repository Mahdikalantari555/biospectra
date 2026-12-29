"""Fast unit tests for Exp35 frozen-bundle inference (tiny fixture bundle,
no Exp34 cache, no scenes, no training)."""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

EXP = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "exp35_inference", EXP / "src/inference.py")
inf = importlib.util.module_from_spec(spec)
sys.modules["exp35_inference"] = inf
spec.loader.exec_module(inf)


def _make_bundle(tmp_path, n_ref=200, seed=0):
    rng = np.random.default_rng(seed)
    arrays = {}
    for i in range(4):
        arrays[f"member{i}_W0"] = rng.normal(0, 0.05, (18, 192)).astype(np.float32)
        arrays[f"member{i}_b0"] = np.zeros(192, np.float32)
        arrays[f"member{i}_W1"] = rng.normal(0, 0.05, (192, 96)).astype(np.float32)
        arrays[f"member{i}_b1"] = np.zeros(96, np.float32)
        arrays[f"member{i}_W2"] = rng.normal(0, 0.05, (96, 6)).astype(np.float32)
        arrays[f"member{i}_b2"] = np.zeros(6, np.float32)
        arrays[f"member{i}_fmu"] = np.zeros(18)
        arrays[f"member{i}_fsd"] = np.ones(18)
        arrays[f"member{i}_ym"] = np.array([0.8, 1.4, 2.0, 0.02, 40.0, 0.3])
        arrays[f"member{i}_ys"] = np.array([0.5, 0.8, 1.0, 0.01, 15.0, 0.2])
        arrays[f"member{i}_ys_phys"] = arrays[f"member{i}_ys"]
    ref = rng.uniform(0.02, 0.45, (n_ref, 10))
    arrays.update(
        guard_median=np.median(ref, 0), guard_lo=np.full(10, 0.002),
        guard_hi=np.full(10, 0.85), guard_neigh_M=np.zeros((10, 10)),
        guard_neigh_c=np.median(ref, 0), guard_resid_sd=np.full(10, 0.02),
        guard_thr=np.full(10, 0.1), guard_index_lo=np.full(8, -2.0),
        guard_index_hi=np.full(8, 3.0),
        lut_ref_shape=ref / ref.mean(1, keepdims=True),
        lut_y_ref=np.column_stack([rng.uniform(0.005, 0.04, n_ref),
                                   rng.uniform(5, 90, n_ref),
                                   rng.uniform(0, 2.2, n_ref),
                                   rng.uniform(0, 5, n_ref),
                                   rng.uniform(0, 6, n_ref)]))
    # neighbour weights: average of spectral neighbours
    for j in range(10):
        if j == 0:
            arrays["guard_neigh_M"][j, 1] = 1.0
        elif j == 9:
            arrays["guard_neigh_M"][j, 8] = 1.0
        else:
            arrays["guard_neigh_M"][j, j - 1] = 0.5
            arrays["guard_neigh_M"][j, j + 1] = 0.5
        arrays["guard_neigh_c"][j] = 0.0
    bundle_dir = tmp_path / "bundle"
    bundle_dir.mkdir()
    npz = bundle_dir / "tiny_bundle.npz"
    np.savez(npz, **arrays)
    manifest = dict(
        bundle=dict(file=npz.name,
                    sha256=hashlib.sha256(npz.read_bytes()).hexdigest(),
                    bytes=npz.stat().st_size),
        config=dict(blend=0.25, n_members=4, guard_max_repairs=3),
        uncertainty=dict(
            cwc=dict(coef=[0.59, 0.0, 2.87, 0.04, 0.77, 0.0, 0.0047],
                     alpha=1.25, beta=0.2, gamma=0.0, delta=0.0,
                     eps_drop=0.0, cap=10.0, use_b11=False),
            ccc=dict(coef=[0.64, 0.0, 2.31, 0.0, 0.0, 0.0006, 0.00065,
                           0.00615],
                     alpha=1.0, beta=0.35, gamma=1.0, delta=2.0,
                     eps_drop=0.0, cap=10.0, use_b11=True)))
    json.dump(manifest, open(bundle_dir / "manifest.json", "w"))
    return bundle_dir


def test_bundle_roundtrip_predicts_all_rows_finite(tmp_path):
    model = inf.load_bundle(_make_bundle(tmp_path))
    rng = np.random.default_rng(1)
    x = rng.uniform(0.02, 0.45, (57, 10))
    out = model.predict(x)
    assert len(out["cwc"]) == 57
    for k in ("cwc", "ccc", "cwc_lo", "cwc_hi", "ccc_lo", "ccc_hi",
              "rhat_cwc", "dist"):
        assert np.isfinite(out[k]).all(), k
    assert (out["cwc_lo"] <= out["cwc"]).all()
    assert (out["cwc"] <= out["cwc_hi"]).all()
    assert set(np.unique(out["flag"])) <= {0, 1, 2}


def test_no_masking_nan_and_spike_rows(tmp_path):
    model = inf.load_bundle(_make_bundle(tmp_path))
    x = np.tile(np.linspace(0.05, 0.35, 10), (4, 1))
    x[0, 3] = np.nan
    x[1, :] = np.inf
    x[2, 6] += 5.0                       # unbounded single-band spike
    x[3, :] = -1.0
    out = model.predict(x)
    assert len(out["cwc"]) == 4          # nothing dropped
    assert np.isfinite(out["cwc"]).all() and np.isfinite(out["ccc"]).all()
    assert out["n_repaired"][2] >= 1     # spike repaired by guard
    assert out["guard_amount"][2] > 1.0  # ...and reported, not hidden


def test_manifest_hash_mismatch_refused(tmp_path):
    bundle_dir = _make_bundle(tmp_path)
    npz = bundle_dir / "tiny_bundle.npz"
    data = bytearray(npz.read_bytes())
    data[-50] ^= 0xFF
    npz.write_bytes(bytes(data))
    with pytest.raises(ValueError, match="sha256 mismatch"):
        inf.load_bundle(bundle_dir)


def test_flag_thresholds_and_nob11_coef_contract(tmp_path):
    rhat = np.array([0.0, 0.12, 0.1201, 0.18, 0.1801, 1.0])
    assert list(inf.flag_from_rhat(rhat)) == [0, 0, 1, 1, 2, 2]
    model = inf.load_bundle(_make_bundle(tmp_path))
    assert model.unc["cwc"]["use_b11"] is False
    assert len(model.unc["cwc"]["coef"]) == 7   # no drop_b11 column
    assert len(model.unc["ccc"]["coef"]) == 8
