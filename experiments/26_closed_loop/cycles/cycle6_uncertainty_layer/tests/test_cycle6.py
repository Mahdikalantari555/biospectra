import importlib.util, sys
from pathlib import Path
import numpy as np

CYC = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("run_cycle6", CYC / "src/run_cycle6.py")
rc = importlib.util.module_from_spec(spec)
sys.modules["run_cycle6"] = rc; spec.loader.exec_module(rc)


def test_spearman_and_calibration():
    rng = np.random.default_rng(0)
    a = rng.normal(size=500)
    assert abs(rc.spearman(a, a) - 1.0) < 1e-12
    assert abs(rc.spearman(a, -a) + 1.0) < 1e-12
    # calibration scale makes mean(err^2/sigma^2) == 1 on calibration set
    sigma = np.abs(rng.normal(0.1, 0.03, (1000, 2))) + 0.01
    err = rng.normal(0, 1, (1000, 2)) * sigma * np.array([1.3, 0.7])
    scale, thr = rc.calibrate(sigma, err)
    # scale matches RMS of sigma to RMS of error on the calibration set
    assert np.allclose(np.sqrt(((sigma * scale) ** 2).mean(0)),
                       np.sqrt((err ** 2).mean(0)))
    assert np.all(thr[0] < thr[1])  # tertile thresholds ordered


def test_flag_assigns_every_pixel_no_masking():
    rng = np.random.default_rng(1)
    sigma = np.abs(rng.normal(0.15, 0.08, (2000, 2))) + 0.005
    err = rng.normal(0, 1, (2000, 2)) * sigma
    _, thr = rc.calibrate(sigma, err)
    flags = rc.flag_levels(sigma, thr)
    assert flags.shape == sigma.shape
    assert set(np.unique(flags)) <= {0, 1, 2}
    ev = rc.eval_condition(sigma, err, thr)
    for t in rc.TARGETS:
        shares = [lv["share"] for lv in ev[t]["flag"]]
        assert abs(sum(shares) - 1.0) < 1e-9   # no pixel removed
        assert all(lv["rmse"] is not None for lv in ev[t]["flag"])
        assert 0.0 <= ev[t]["coverage90"] <= 1.0


def test_pixel_features_shapes_and_residual():
    rng = np.random.default_rng(2)
    n = 16
    X = rng.uniform(0.02, 0.5, (n, 10))
    pr = dict(rec=X + 0.01, lat=rng.normal(size=(n, 6)),
              shadow=np.full(n, 0.98), haze=np.full(n, 0.02))
    feats = rc.pixel_features(pr, X)
    for cols in rc.FEATURE_SETS.values():
        F = np.column_stack([feats[c] for c in cols])
        assert F.shape == (n, len(cols)) and np.isfinite(F).all()
    # constant +0.01 residual -> recon_rmse exactly 0.01
    assert np.allclose(feats["recon_rmse"], 0.01)
    assert np.allclose(np.exp(feats["log_resid_swir"]), 0.01, atol=1e-5)
