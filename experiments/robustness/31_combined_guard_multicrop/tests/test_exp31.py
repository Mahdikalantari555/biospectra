"""Fast unit tests for Exp31 helpers (no caches, no training, no scenes)."""
import importlib.util
import sys
from pathlib import Path

import numpy as np

EXP = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "run_exp31", EXP / "src/run_exp31.py")
r31 = importlib.util.module_from_spec(spec)
sys.modules["run_exp31"] = r31
spec.loader.exec_module(r31)
gd = r31.gd


def _smooth_spectra(n=400, seed=0):
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 1, 10)
    base = 0.05 + 0.35 * np.exp(-((t - 0.65) ** 2) / 0.08) \
        - 0.08 * np.exp(-((t - 0.9) ** 2) / 0.02)
    amp = rng.uniform(0.7, 1.3, (n, 1))
    return np.clip(base[None, :] * amp + rng.normal(0, 0.002, (n, 10)),
                   1e-3, None)


def test_dropout_feature_detects_b11_dropout():
    x = _smooth_spectra()
    guard = gd.fit_guard(x)
    clean = r31.dropout_features(x, guard)
    xd = x.copy()
    xd[:, 8] = 0.5 * (x[:, 7] + x[:, 9])     # Exp27 B11 dropout recipe
    drop = r31.dropout_features(xd, guard)
    assert np.median(drop["drop_b11"]) > 3 * np.median(clean["drop_b11"])
    assert np.median(drop["drop_max"]) > np.median(clean["drop_max"])


def test_dropout_feature_finite_on_extreme_input():
    x = _smooth_spectra(50)
    guard = gd.fit_guard(_smooth_spectra())
    x[0, 3] = np.nan
    x[1, 5] = -2.0
    x[2, 8] = 5.0
    d = r31.dropout_features(x, guard)
    assert np.isfinite(d["drop_max"]).all()
    assert np.isfinite(d["drop_b11"]).all()


def test_unc_features_shapes_and_cap():
    n = 7
    d = dict(pred=np.zeros((n, 6)), ens_sd=np.full((n, 6), 0.01),
             lut_pred=np.zeros((n, 5)), lut_sd=np.full((n, 5), 0.1),
             dist=np.full(n, 0.1), guard_amount=np.zeros(n),
             drop_max=np.full(n, 100.0), drop_b11=np.full(n, 50.0))
    X = r31.unc_features(d, 0, use_dropout=True)
    X0 = r31.unc_features(d, 0, use_dropout=False)
    assert X.shape == (n, 8) and X0.shape == (n, 6)
    # capped at DROP_CAP before squaring
    assert np.allclose(X[:, 5], r31.DROP_CAP ** 2)
    assert np.allclose(X[:, 6], r31.DROP_CAP ** 2)
    assert np.allclose(X[:, -1], 1.0)


def test_flag_thresholds_unchanged():
    rhat = np.array([0.05, 0.12, 0.13, 0.18, 0.19])
    assert list(r31.flag_from_rhat(rhat)) == [0, 0, 1, 1, 2]


def test_extra_spikes_deterministic_and_bounded_variants():
    rng_x = np.random.default_rng(1)
    x = rng_x.uniform(0.02, 0.4, (200, 10))
    Y = np.zeros((200, 6))
    a = r31.extra_spikes(x, Y, np.random.default_rng(21))
    b = r31.extra_spikes(x, Y, np.random.default_rng(21))
    assert set(a) == {"spikes_strong_pm03_50pct",
                      "spikes_two_band_pm03_50pct",
                      "spikes_unbounded_pm05_25pct",
                      "spikes_all_rows_pm03"}
    for k in a:
        assert np.array_equal(a[k][0], b[k][0])
    # clipped variant never goes below 1e-4; unclipped may go negative
    assert a["spikes_strong_pm03_50pct"][0].min() >= 1e-4


def test_apply_unc_half_nonnegative_with_dropout():
    n = 20
    d = dict(pred=np.zeros((n, 6)), ens_sd=np.full((n, 6), 0.01),
             lut_pred=np.zeros((n, 5)), lut_sd=np.full((n, 5), 0.1),
             dist=np.full(n, 0.1), guard_amount=np.zeros(n),
             drop_max=np.linspace(0, 30, n), drop_b11=np.zeros(n),
             Y=np.zeros((n, 6)))
    u = dict(coef=[0.5, 0.0, 1.0, 0.1, 0.0, 0.001, 0.0, 0.01],
             alpha=1.0, beta=0.2, gamma=0.0, delta=0.0, eps_drop=0.05,
             use_dropout=True)
    rhat, half = r31.apply_unc(d, 0, u)
    assert (rhat >= 0).all() and (half >= 0).all()
    # larger dropout feature -> wider or equal interval
    assert half[-1] >= half[0]
