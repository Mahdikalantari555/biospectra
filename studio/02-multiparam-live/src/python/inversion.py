"""
PROSAIL Inversion Engine
========================
LUT, optimization, and ML inversion. Vectorized for fast batch processing.
"""

import numpy as np
from scipy.optimize import minimize
from sklearn.ensemble import RandomForestRegressor
from typing import Dict, List, Tuple, Optional, Any
import warnings
import time

from prosail import (
    run_prosail, prospect5_vec, sail_vec, S2_SRF, S2_BAND_ORDER,
    DEFAULT_PARAMS, PARAM_RANGES, WAVELENGTHS
)

RETRIEVAL_PARAMS = ["Cab", "Cw", "Cm", "LAI", "ALA", "N"]
RETRIEVAL_FULL = ["N", "Cab", "Car", "Cbrown", "Cw", "Cm",
                  "LAI", "ALA", "hot", "psoil"]

# Default fixed geometry (Sentinel-2-like: nadir, 30° SZA)
_FIXED_GEOM = {"sza": 30.0, "oza": 0.0, "rAA": 0.0, "skyl": 0.1}


def _bounds_vector():
    lo, hi = [], []
    for p in RETRIEVAL_PARAMS:
        l, h, _, _ = PARAM_RANGES[p]
        lo.append(l); hi.append(h)
    return np.array(lo), np.array(hi)


LO, HI = _bounds_vector()

_LUT_CACHE: Dict[str, Any] = {}
_RF_CACHE = None


def build_lut(n_samples: int = 5000, seed: int = 42, add_noise: float = 0.002,
              noise_seed: int = 7) -> Dict[str, Any]:
    key = (n_samples, seed, add_noise, noise_seed)
    if key in _LUT_CACHE:
        return _LUT_CACHE[key]
    rng = np.random.default_rng(seed)
    # Sampling ranges for all free parameters
    lo_full = []; hi_full = []
    for p in RETRIEVAL_FULL:
        l, h, _, _ = PARAM_RANGES[p]
        lo_full.append(l); hi_full.append(h)
    lo_full = np.array(lo_full); hi_full = np.array(hi_full)
    U = rng.uniform(size=(n_samples, len(RETRIEVAL_FULL)))
    X_full = lo_full + U*(hi_full - lo_full)

    N      = X_full[:, 0]
    Cab    = X_full[:, 1]
    Car    = X_full[:, 2]
    Cbrown = X_full[:, 3]
    Cw     = X_full[:, 4]
    Cm     = X_full[:, 5]
    LAI    = X_full[:, 6]
    ALA    = X_full[:, 7]
    hot    = X_full[:, 8]
    psoil  = X_full[:, 9]

    R_leaf, T_leaf = prospect5_vec(N, Cab, Car, Cbrown, Cw, Cm)
    brf = sail_vec(R_leaf, T_leaf, LAI, ALA, hot, psoil,
                   sza=_FIXED_GEOM["sza"], oza=_FIXED_GEOM["oza"],
                   rAA=_FIXED_GEOM["rAA"], skyl=_FIXED_GEOM["skyl"])
    y = brf @ S2_SRF.T

    if add_noise > 0:
        rng_n = np.random.default_rng(noise_seed)
        y = y + rng_n.normal(0, add_noise, size=y.shape)
        y = np.clip(y, 0.0, 0.9)

    # Reduce to retrieval params
    idx_keep = [RETRIEVAL_FULL.index(p) for p in RETRIEVAL_PARAMS]
    X_ret = X_full[:, idx_keep]

    lut = {"X": X_ret, "X_full": X_full, "y": y,
           "param_names": list(RETRIEVAL_PARAMS),
           "param_names_full": list(RETRIEVAL_FULL)}
    _LUT_CACHE[key] = lut
    return lut


def get_rf(n_samples: int = 8000) -> RandomForestRegressor:
    global _RF_CACHE
    if _RF_CACHE is None:
        lut = build_lut(n_samples=n_samples)
        rf = RandomForestRegressor(
            n_estimators=250, max_depth=22, min_samples_leaf=4,
            n_jobs=-1, random_state=42, oob_score=True,
        )
        rf.fit(lut["y"], lut["X"])
        _RF_CACHE = rf
    return _RF_CACHE


# =============================================================================
# Single-pixel inversion methods
# =============================================================================
def _params_from_x(x):
    params = dict(DEFAULT_PARAMS)
    params.update(_FIXED_GEOM)
    for i, name in enumerate(RETRIEVAL_PARAMS):
        params[name] = float(np.clip(x[i], LO[i], HI[i]))
    return params


def _rmse(x, y_obs):
    params = _params_from_x(x)
    res = run_prosail(params, use_fast=True)
    return float(np.sqrt(np.mean((res["s2_reflectance"] - y_obs) ** 2)))


def invert_lut(y_obs: np.ndarray, lut: Optional[Dict] = None, k: int = 30,
               robust: bool = True) -> Dict[str, Any]:
    if lut is None:
        lut = build_lut(n_samples=5000)
    d = np.sqrt(np.mean((lut["y"] - y_obs[None, :]) ** 2, axis=1))
    order = np.argsort(d)
    best_k = order[:k]
    Xb = lut["X"][best_k]
    if robust:
        x = np.median(Xb, axis=0)
    else:
        x = Xb.mean(axis=0)
    x_std = Xb.std(axis=0)
    # Clip to bounds
    x = np.clip(x, LO, HI)
    # Evaluate forward model at solution for modeled spectrum
    params = _params_from_x(x)
    sim = run_prosail(params)
    return {
        "x": x, "x_std": x_std,
        "rmse": float(d[order[0]]),
        "rmse_solution": float(np.sqrt(np.mean((sim["s2_reflectance"] - y_obs)**2))),
        "y_mod": sim["s2_reflectance"], "reflectance_full": sim["reflectance"],
        "k_best": k, "param_names": list(RETRIEVAL_PARAMS),
    }


def invert_optim(y_obs: np.ndarray, x0: Optional[np.ndarray] = None,
                 method: str = "Nelder-Mead", max_iter: int = 120
                 ) -> Dict[str, Any]:
    if x0 is None:
        x0 = np.array([DEFAULT_PARAMS[p] for p in RETRIEVAL_PARAMS])
    x0 = np.clip(x0, LO, HI)
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    res = minimize(_rmse, x0, args=(y_obs,), method=method,
                   options={"maxiter": max_iter, "xatol": 1e-2,
                            "fatol": 1e-4, "adaptive": True})
    x = np.clip(res.x, LO, HI)
    params = _params_from_x(x)
    sim = run_prosail(params)
    return {
        "x": x, "rmse": float(res.fun), "n_iter": int(res.nit),
        "success": bool(res.success), "y_mod": sim["s2_reflectance"],
        "reflectance_full": sim["reflectance"],
        "param_names": list(RETRIEVAL_PARAMS),
    }


def invert_rf(y_obs: np.ndarray,
              rf: Optional[RandomForestRegressor] = None) -> Dict[str, Any]:
    if rf is None:
        rf = get_rf()
    x = rf.predict(y_obs.reshape(1, -1))[0]
    x = np.clip(x, LO, HI)
    params = _params_from_x(x)
    sim = run_prosail(params)
    return {
        "x": x,
        "rmse": float(np.sqrt(np.mean((sim["s2_reflectance"] - y_obs)**2))),
        "y_mod": sim["s2_reflectance"],
        "reflectance_full": sim["reflectance"],
        "param_names": list(RETRIEVAL_PARAMS),
    }


def invert_hybrid(y_obs: np.ndarray) -> Dict[str, Any]:
    rf_res = invert_rf(y_obs)
    opt_res = invert_optim(y_obs, x0=rf_res["x"], max_iter=80)
    opt_res["x_rf"] = rf_res["x"]
    opt_res["x_rf_rmse"] = rf_res["rmse"]
    return opt_res


# =============================================================================
# Batch inversion (vectorized LUT + RF)
# =============================================================================
def invert_pixels_lut(y_pixels: np.ndarray, k: int = 25,
                      lut: Optional[Dict] = None,
                      chunk: int = 512) -> Dict[str, np.ndarray]:
    """
    Vectorized LUT inversion for pixel array (n_pix, n_bands).
    """
    if lut is None:
        lut = build_lut(n_samples=4000)
    n_pix = y_pixels.shape[0]
    n_params = len(lut["param_names"])
    X_lut = lut["X"]
    y_lut = lut["y"]
    X_mean = np.zeros((n_pix, n_params), dtype=np.float32)
    X_std = np.zeros((n_pix, n_params), dtype=np.float32)
    rmse = np.zeros(n_pix, dtype=np.float32)
    for s in range(0, n_pix, chunk):
        e = min(s + chunk, n_pix)
        yb = y_pixels[s:e].astype(np.float32)
        d = np.sqrt(((yb[:, None, :] - y_lut[None, :, :].astype(np.float32))**2).mean(2))
        order = np.argsort(d, axis=1)[:, :k]
        for j in range(e - s):
            Xb = X_lut[order[j]]
            X_mean[s+j] = np.median(Xb, axis=0)
            X_std[s+j] = Xb.std(axis=0)
            rmse[s+j] = d[j, order[j, 0]]
    out = {"rmse": rmse}
    out["uncertainty"] = np.mean(X_std, axis=1)
    for j, name in enumerate(lut["param_names"]):
        out[name] = X_mean[:, j]
        out[name + "_std"] = X_std[:, j]
    return out


def invert_pixels_rf(y_pixels: np.ndarray) -> Dict[str, np.ndarray]:
    rf = get_rf()
    X = rf.predict(y_pixels)
    out = {}
    for j, name in enumerate(RETRIEVAL_PARAMS):
        out[name] = X[:, j]
    return out


# =============================================================================
# Sensitivity analysis
# =============================================================================
def sensitivity_analysis(n_samples: int = 3000) -> Dict[str, Any]:
    lut = build_lut(n_samples=n_samples)
    X = lut["X"]
    y = lut["y"]
    total_var = y.var(axis=0)
    sens = np.zeros((X.shape[1], y.shape[1]))
    for j in range(X.shape[1]):
        nbins = 12
        edges = np.quantile(X[:, j], np.linspace(0, 1, nbins+1))
        bins = np.clip(np.digitize(X[:, j], edges[1:-1]), 0, nbins-1)
        between = np.zeros(y.shape[1])
        for b in range(nbins):
            m = bins == b
            if m.sum() < 5: continue
            between += m.sum() * (y[m].mean(0) - y.mean(0))**2
        between /= len(X)
        sens[j] = between / (total_var + 1e-12)
    total_sens = sens.mean(axis=1)
    return {
        "per_band": sens, "total": total_sens,
        "param_names": list(RETRIEVAL_PARAMS),
        "bands": list(S2_BAND_ORDER),
    }


# =============================================================================
# Synthetic ground-truth generation for evaluation
# =============================================================================
def generate_ground_truth(n_samples: int = 200, seed: int = 123,
                          noise_sigma: float = 0.003) -> Dict[str, Any]:
    # Use a freshly sampled LUT with different seed to avoid in-sample
    lut = build_lut(n_samples=max(n_samples*3, 2000), seed=999)
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(lut["X"]), size=n_samples, replace=False)
    X = lut["X"][idx]
    y = lut["y"][idx]
    y_obs = np.clip(y + rng.normal(0, noise_sigma, size=y.shape), 0.0, 0.9)
    return {"X_true": X, "y_true": y, "y_obs": y_obs,
            "param_names": list(RETRIEVAL_PARAMS)}


def evaluate_algorithm(invert_fn, n_samples: int = 100, **kwargs):
    """
    Run inversion on ground-truth samples and compute R², RMSE, bias
    for each parameter.
    """
    gt = generate_ground_truth(n_samples=n_samples)
    X_true = gt["X_true"]
    y_obs = gt["y_obs"]
    n_params = X_true.shape[1]
    X_est = np.zeros_like(X_true)
    rmses = np.zeros(len(y_obs))
    for i in range(len(y_obs)):
        res = invert_fn(y_obs[i], **kwargs)
        X_est[i] = res["x"]
        rmses[i] = res.get("rmse_solution", res.get("rmse", 0.0))
    metrics = []
    for j, name in enumerate(RETRIEVAL_PARAMS):
        residual = X_est[:, j] - X_true[:, j]
        rmse_p = float(np.sqrt(np.mean(residual**2)))
        bias = float(np.mean(residual))
        var_true = float(np.var(X_true[:, j]))
        r2 = 1.0 - float(np.sum(residual**2)) / float(np.sum((X_true[:, j] - X_true[:, j].mean())**2) + 1e-12)
        metrics.append({
            "param": name, "rmse": rmse_p, "bias": bias,
            "r2": r2, "std_true": float(np.std(X_true[:, j])),
            "mean_true": float(np.mean(X_true[:, j])),
        })
    return {
        "metrics": metrics,
        "mean_rmse_spectral": float(np.mean(rmses)),
        "X_true": X_true, "X_est": X_est,
        "param_names": list(RETRIEVAL_PARAMS),
    }


if __name__ == "__main__":
    import time as T
    print("Building LUT...")
    t0 = T.time()
    lut = build_lut(n_samples=4000)
    print(f"LUT built in {T.time()-t0:.1f}s  X={lut['X'].shape} y={lut['y'].shape}")

    true_p = {"N": 1.6, "Cab": 45.0, "Cw": 0.02, "Cm": 0.008,
              "LAI": 2.8, "ALA": 58.0}
    params = dict(DEFAULT_PARAMS)
    params.update(_FIXED_GEOM)
    params.update(true_p)
    sim = run_prosail(params)
    y_obs = sim["s2_reflectance"]
    print("\nTrue S2 reflectances:", np.round(y_obs, 3))

    print("\n--- LUT inversion ---")
    t0 = T.time()
    res = invert_lut(y_obs, lut)
    for n, v, s, tv in zip(res["param_names"], res["x"], res["x_std"],
                           [true_p.get(p, DEFAULT_PARAMS[p]) for p in res["param_names"]]):
        print(f"  {n:6s}: {v:7.3f} ± {s:5.3f}  (true: {tv:7.3f})")
    print(f"  RMSE: {res['rmse_solution']:.4f}  ({T.time()-t0:.3f}s)")

    print("\n--- RF inversion ---")
    t0 = T.time()
    res = invert_rf(y_obs)
    for n, v in zip(res["param_names"], res["x"]):
        print(f"  {n:6s}: {v:7.3f}")
    print(f"  RMSE: {res['rmse']:.4f}  ({T.time()-t0:.3f}s)")

    print("\n--- Nelder-Mead optimization ---")
    t0 = T.time()
    res = invert_optim(y_obs, max_iter=100)
    for n, v in zip(res["param_names"], res["x"]):
        print(f"  {n:6s}: {v:7.3f}")
    print(f"  RMSE: {res['rmse']:.4f}  (iters: {res['n_iter']}, {T.time()-t0:.2f}s)")
