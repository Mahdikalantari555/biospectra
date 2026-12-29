import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from model_pgml import (Cfg, PGML, augment, build_features, indices,
                        structured)


def _toy(n=300, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.uniform(0.02, 0.45, (n, 10))
    lai = rng.uniform(0.1, 5, n); cw = rng.uniform(0.005, 0.03, n)
    cab = rng.uniform(15, 80, n)
    Y = np.column_stack([10 * cw * lai, 0.01 * cab * lai, lai, cw, cab,
                         rng.uniform(0, 0.8, n)])
    return x, Y


def test_indices_and_features_shape():
    x, _ = _toy(50)
    assert indices(x).shape == (50, 8)
    assert build_features(x, "spectra").shape == (50, 10)
    assert build_features(x, "idx").shape == (50, 18)
    assert build_features(x, "ext").shape == (50, 28)
    assert np.isfinite(build_features(x, "ext")).all()


def test_augment_shape_nonneg_and_off_identity():
    x, _ = _toy(50)
    rng = np.random.default_rng(1)
    xa = augment(x, rng, 1.0)
    assert xa.shape == x.shape and (xa > 0).all()
    assert np.array_equal(augment(x, rng, 0), x)


def test_structured_identity():
    _, Y = _toy(50)
    Q = structured(Y)
    assert np.allclose(Q[:, 0], Y[:, 0]) and np.allclose(Q[:, 1], Y[:, 1])


def test_consistency_gradient_numeric():
    x, Y = _toy(64)
    cfg = Cfg(hidden=(16,), w_aux=0.3, w_cons=0.5, w_range=0.2, aug=0)
    m = PGML(cfg, 0)
    m.ym = np.nanmean(Y, 0); m.ys = np.nanstd(Y, 0)
    m.ys_phys = np.nanstd(Y, 0)
    rng = np.random.default_rng(2)
    out = rng.normal(0, 0.5, (64, 6))
    wb = np.ones(64)
    loss, grad = m._loss_grad(out, Y, wb)
    eps = 1e-6
    for j in range(6):
        o2 = out.copy(); o2[0, j] += eps
        l2, _ = m._loss_grad(o2, Y, wb)
        o3 = out.copy(); o3[0, j] -= eps
        l3, _ = m._loss_grad(o3, Y, wb)
        assert abs((l2 - l3) / (2 * eps) - grad[0, j]) < 1e-4, j
    assert np.isfinite(loss)


def test_fit_predict_smoke_and_blend():
    x, Y = _toy(800)
    cfg = Cfg(hidden=(32, 16), max_epochs=30, patience=8, blend=0.5)
    m = PGML(cfg, 0).fit(x, Y)
    P = m.predict(x[:20])
    assert P.shape == (20, 6) and np.isfinite(P).all() and (P >= 0).all()


def test_missing_aux_target_masked():
    x, Y = _toy(800)
    Y[:, 5] = np.nan
    cfg = Cfg(hidden=(32, 16), max_epochs=20, patience=6)
    m = PGML(cfg, 0).fit(x, Y)
    assert np.isfinite(m.predict(x[:5])).all()
