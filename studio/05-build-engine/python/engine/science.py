"""PROSAIL Inversion Studio - scientific core.

Forward model : PROSPECT-D (leaf) + 4SAIL (canopy), vendored in prosail_core.
Inversion      : LUT k-nearest-neighbour (Verhoef-style look-up table),
                 PCA-polynomial ridge emulator (ML baseline),
                 LUT-initialised Levenberg-Marquardt refinement (physics-based
                 optimisation with projected bounds).

Retrieved state vector (6 parameters, physical units):
    N    : leaf structure parameter              [-]
    Cab  : leaf chlorophyll a+b                  [ug cm-2]
    EWT  : equivalent water thickness (Cw)       [g cm-2  == cm]
    Cm   : leaf dry matter (LMA)                 [g cm-2]
    LAI  : leaf area index                       [m2 m-2]
    ALA  : average leaf inclination angle        [deg]

Fixed (documented assumptions): Car = 8 ug cm-2, Cbrown = 0, anthocyanin = 0,
hot-spot = 0.05, soil = two-component mix of dry/wet soil spectra (rsoil, psoil).
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import warnings

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree
from scipy.stats import qmc

import prosail_core as pc

ENGINE_VERSION = "1.0.0"
WL = np.arange(400, 2501)  # 2101 wavelengths, 1 nm, as used by PROSPECT/4SAIL spectral libraries

KEYS = ["n", "cab", "cw", "cm", "lai", "ala"]
LABELS = {"n": "N", "cab": "Cab", "cw": "EWT", "cm": "Cm", "lai": "LAI", "ala": "ALA"}
UNITS = {"n": "-", "cab": "µg cm⁻²", "cw": "g cm⁻²", "cm": "g cm⁻²", "lai": "m² m⁻²", "ala": "°"}
DEFAULT_PRIORS = {
    "n": [1.2, 2.2],
    "cab": [5.0, 80.0],
    "cw": [0.003, 0.030],
    "cm": [0.003, 0.020],
    "lai": [0.5, 7.0],
    "ala": [25.0, 75.0],
}
DEFAULT_PARAMS = {"n": 1.5, "cab": 40.0, "cw": 0.012, "cm": 0.009, "lai": 3.0, "ala": 50.0}
FIXED = {"car": 8.0, "cbrown": 0.0, "hspot": 0.05, "ant": 0.0}
DEFAULT_GEO = {"tts": 30.0, "tto": 5.0, "psi": 20.0}
DEFAULT_SOIL = {"rsoil": 1.0, "psoil": 0.5}

S2_BANDS = [
    # name, centre nm, FWHM nm (approximate Sentinel-2A MSI spectral response)
    ("B2", 492.4, 66.0),
    ("B3", 559.8, 36.0),
    ("B4", 664.6, 31.0),
    ("B5", 704.1, 15.0),
    ("B6", 740.5, 15.0),
    ("B7", 782.8, 20.0),
    ("B8", 832.8, 106.0),
    ("B8A", 864.7, 21.0),
    ("B11", 1613.7, 91.0),
    ("B12", 2202.4, 175.0),
]


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def priors_array(priors: dict | None) -> np.ndarray:
    pr = dict(DEFAULT_PRIORS)
    if priors:
        for k, v in priors.items():
            if k in pr and v is not None:
                lo, hi = float(v[0]), float(v[1])
                if hi <= lo:
                    raise ValueError(f"Prior range for {k} must have max > min")
                pr[k] = [lo, hi]
    return np.array([pr[k] for k in KEYS], dtype=float)


def to_phys(Pn: np.ndarray, pri: np.ndarray) -> np.ndarray:
    return pri[:, 0] + Pn * (pri[:, 1] - pri[:, 0])


def to_norm(P: np.ndarray, pri: np.ndarray) -> np.ndarray:
    return (P - pri[:, 0]) / (pri[:, 1] - pri[:, 0])


def geo_of(d: dict | None) -> dict:
    g = dict(DEFAULT_GEO)
    if d:
        g.update({k: float(v) for k, v in d.items() if k in g and v is not None})
    return g


def soil_of(d: dict | None) -> dict:
    s = dict(DEFAULT_SOIL)
    if d:
        s.update({k: float(v) for k, v in d.items() if k in s and v is not None})
    return s


def params_of(d: dict | None) -> dict:
    p = dict(DEFAULT_PARAMS)
    if d:
        p.update({k: float(v) for k, v in d.items() if k in p and v is not None})
    return p


def cache_key(obj) -> str:
    return hashlib.sha1(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


def sensor_matrix(sensor: str) -> tuple[np.ndarray, list[str], list[float]]:
    """Return band-spectral-response matrix W (nb x 2101), names, centres.

    s2     : Gaussian approximations of the 10 Sentinel-2 10/20 m reflectance bands.
    hyper  : 10 nm top-hat binning over 400-2499 nm (hyperspectral reference).
    """
    if sensor == "s2":
        centres = np.array([c for _, c, _ in S2_BANDS])
        fwhm = np.array([f for _, _, f in S2_BANDS])
        sig = fwhm / 2.3548
        W = np.exp(-0.5 * ((WL[None, :] - centres[:, None]) / sig[:, None]) ** 2)
        W /= W.sum(axis=1, keepdims=True)
        return W, [b for b, _, _ in S2_BANDS], centres.tolist()
    if sensor == "hyper":
        rows, centres = [], []
        for lo in range(400, 2500, 10):
            m = ((WL >= lo) & (WL < lo + 10)).astype(float)
            rows.append(m / m.sum())
            centres.append(lo + 5.0)
        return np.array(rows), [f"{int(c)}" for c in centres], centres
    raise ValueError(f"Unknown sensor '{sensor}'")


def forward(p: dict, geo: dict, soil: dict) -> np.ndarray:
    """PROSAIL top-of-canopy directional reflectance over 400-2500 nm (2101 values)."""
    R = pc.run_prosail(
        p["n"], p["cab"], FIXED["car"], FIXED["cbrown"], p["cw"], p["cm"],
        p["lai"], p["ala"], FIXED["hspot"], geo["tts"], geo["tto"], geo["psi"],
        ant=FIXED["ant"], prospect_version="D", typelidf=2,
        rsoil=soil["rsoil"], psoil=soil["psoil"],
    )
    return np.clip(np.asarray(R, dtype=float), 0.0, 1.0)


def forward_vec(P_phys: np.ndarray, geo: dict, soil: dict) -> np.ndarray:
    out = np.empty((P_phys.shape[0], WL.size))
    for i, row in enumerate(P_phys):
        out[i] = forward(dict(zip(KEYS, row)), geo, soil)
    return out


def band_values(R_full: np.ndarray, W: np.ndarray) -> np.ndarray:
    return R_full @ W.T


def spectrum_5nm(R: np.ndarray) -> list:
    return [round(float(v), 5) for v in R[::5]]


# --------------------------------------------------------------------------- #
# LUT
# --------------------------------------------------------------------------- #
def build_lut(n: int, seed: int, pri: np.ndarray, geo: dict, soil: dict,
              sensor: str, cache_dir: str | None = None) -> tuple[np.ndarray, np.ndarray, bool]:
    """Latin-hypercube sampled look-up table of band-convolved reflectance.

    Returns (P_phys [n x 6], X_bands [n x nb], cache_hit).
    """
    key = cache_key({"n": n, "seed": seed, "pri": pri.tolist(), "geo": geo,
                     "soil": soil, "sensor": sensor, "v": ENGINE_VERSION,
                     "fixed": FIXED})
    path = os.path.join(cache_dir, f"lut_{key}.npz") if cache_dir else None
    if path and os.path.exists(path):
        d = np.load(path)
        return d["P"], d["X"], True
    U = qmc.LatinHypercube(d=len(KEYS), seed=seed).random(n)
    P = to_phys(U, pri)
    W, _, _ = sensor_matrix(sensor)
    X = np.empty((n, W.shape[0]))
    for i in range(n):
        X[i] = W @ forward(dict(zip(KEYS, P[i])), geo, soil)
    if path:
        os.makedirs(cache_dir, exist_ok=True)
        np.savez_compressed(path, P=P, X=X)
    return P, X, False


# --------------------------------------------------------------------------- #
# Inversion algorithms
# --------------------------------------------------------------------------- #
def knn_predict(X_lut: np.ndarray, Pn_lut: np.ndarray, Xq: np.ndarray, k: int = 5):
    """Distance-weighted k-NN retrieval.

    Returns normalised mean [q x 6], ensemble std [q x 6], best-match distance [q].
    """
    k = int(max(1, min(k, X_lut.shape[0])))
    tree = cKDTree(X_lut)
    d, idx = tree.query(Xq, k=k)
    if k == 1:
        d = d[:, None]
        idx = idx[:, None]
    w = 1.0 / (d + 1e-9)
    w /= w.sum(axis=1, keepdims=True)
    Pn = Pn_lut[idx]  # q x k x 6
    mean = np.einsum("qk,qkp->qp", w, Pn)
    var = np.einsum("qk,qkp->qp", w, (Pn - mean[:, None, :]) ** 2)
    # Residual RMSE of the weighted-neighbour fit (Euclidean distance / sqrt(n_bands)).
    rms = np.sqrt(np.einsum("qk,qk->q", w, d ** 2) / X_lut.shape[1])
    return mean, np.sqrt(var), rms


class PolyRidge:
    """PCA(12) -> quadratic feature expansion -> ridge regression.

    A lightweight, CPU-trivial ML emulator trained on the LUT. It is a fair
    data-driven baseline against which physics-based inversion is compared.
    """

    def __init__(self, ncomp: int = 12, alpha: float = 1e-2):
        self.ncomp = ncomp
        self.alpha = alpha

    def _feat(self, X):
        Z = (X - self.mu) @ self.V / self.zs
        n, k = Z.shape
        cols = [np.ones((n, 1)), Z]
        iu = np.triu_indices(k)
        cols.append((Z[:, :, None] * Z[:, None, :])[:, iu[0], iu[1]])
        return np.hstack(cols)

    def fit(self, X, Pn, snr: float | None = None, seed: int = 0, copies: int = 3):
        """Fit on the LUT. If `snr` is given, the training set is augmented with
        noisy copies at the expected observation noise level. This makes the
        emulator robust to measurement noise (PCA components with tiny variance
        otherwise dominate the regression once observations are noisy)."""
        if snr:
            rng = np.random.default_rng(seed)
            sig = X.mean(axis=1, keepdims=True) / snr
            X = np.vstack([X] + [np.clip(X + rng.normal(size=X.shape) * sig, 0, 1)
                                 for _ in range(copies)])
            Pn = np.vstack([Pn] * (copies + 1))
        self.mu = X.mean(axis=0)
        _, s, Vt = np.linalg.svd(X - self.mu, full_matrices=False)
        self.V = Vt[: self.ncomp].T
        Z = (X - self.mu) @ self.V
        self.zs = np.full(self.V.shape[1], float(np.sqrt(np.mean(Z ** 2))) + 1e-12)
        F = self._feat(X)
        A = F.T @ F + self.alpha * np.eye(F.shape[1])
        self.W = np.linalg.solve(A, F.T @ Pn)
        return self

    def predict(self, X):
        return np.clip(self._feat(X) @ self.W, 0.0, 1.0)


def _solve(A, g):
    try:
        return np.linalg.solve(A, g)
    except np.linalg.LinAlgError:
        return np.linalg.lstsq(A, g, rcond=None)[0]


def lm_refine(u0: np.ndarray, obs: np.ndarray, W: np.ndarray, geo: dict, soil: dict,
              pri: np.ndarray, max_iter: int = 15, record: bool = False):
    """Projected Levenberg-Marquardt in normalised parameter space u in [0,1]^6.

    Numerical Jacobian (forward differences), adaptive damping, box constraints
    enforced by projection. Returns (u_final, cost, trace).
    """
    lo, hi = pri[:, 0], pri[:, 1]
    span = hi - lo

    def model(u):
        p = dict(zip(KEYS, lo + u * span))
        return W @ forward(p, geo, soil)

    u = np.clip(np.asarray(u0, dtype=float), 0.0, 1.0)
    f = model(u)
    r = f - obs
    cost = 0.5 * float(r @ r)
    lam = 1e-2
    h = 1e-3
    trace = []
    if record:
        trace.append({"iter": 0, "cost": cost, "params": (lo + u * span).tolist(),
                      "model": f.tolist()})
    for it in range(1, max_iter + 1):
        J = np.empty((f.size, len(KEYS)))
        for j in range(len(KEYS)):
            du = np.zeros(len(KEYS))
            du[j] = h if u[j] + h <= 1.0 else -h
            J[:, j] = (model(np.clip(u + du, 0, 1)) - f) / du[j]
        A = J.T @ J
        g = J.T @ r
        improved = False
        prev_cost = cost
        for _ in range(10):
            Ad = A + lam * np.diag(np.diag(A) + 1e-12)
            step = -_solve(Ad, g)
            un = np.clip(u + step, 0.0, 1.0)
            fn = model(un)
            rn = fn - obs
            cn = 0.5 * float(rn @ rn)
            if cn < cost:
                u, f, r, cost = un, fn, rn, cn
                lam = max(lam / 3.0, 1e-7)
                improved = True
                break
            lam *= 4.0
        if record:
            trace.append({"iter": it, "cost": cost, "params": (lo + u * span).tolist(),
                          "model": f.tolist()})
        if not improved or (prev_cost - cost) <= 1e-8 * max(prev_cost, 1e-12):
            break
    return u, cost, trace


def metrics(P_true: np.ndarray, P_pred: np.ndarray, pri: np.ndarray) -> dict:
    err = P_pred - P_true
    rmse = np.sqrt(np.mean(err ** 2, axis=0))
    mae = np.mean(np.abs(err), axis=0)
    bias = np.mean(err, axis=0)
    ss_res = np.sum(err ** 2, axis=0)
    ss_tot = np.sum((P_true - P_true.mean(axis=0)) ** 2, axis=0) + 1e-12
    r2 = 1.0 - ss_res / ss_tot
    nrmse = rmse / (pri[:, 1] - pri[:, 0])
    out = {}
    for j, k in enumerate(KEYS):
        out[k] = {"label": LABELS[k], "unit": UNITS[k], "rmse": float(rmse[j]),
                  "mae": float(mae[j]), "bias": float(bias[j]), "r2": float(r2[j]),
                  "nrmse": float(nrmse[j])}
    out["_mean_nrmse"] = float(np.mean(nrmse))
    out["_mean_r2"] = float(np.mean(r2))
    return out


# --------------------------------------------------------------------------- #
# High-level workflows
# --------------------------------------------------------------------------- #
def simulate(cfg: dict) -> dict:
    p = params_of(cfg.get("params"))
    geo = geo_of(cfg.get("geo"))
    soil = soil_of(cfg.get("soil"))
    sensor = cfg.get("sensor", "s2")
    R = forward(p, geo, soil)
    W, names, centres = sensor_matrix(sensor)
    B = W @ R
    return {
        "wl": WL[::5].tolist(),
        "refl": spectrum_5nm(R),
        "bands": names,
        "centres": centres,
        "band_values": [round(float(v), 5) for v in B],
        "sensor": sensor,
        "params": p,
    }


def sensitivity(cfg: dict) -> dict:
    p = params_of(cfg.get("params"))
    geo = geo_of(cfg.get("geo"))
    soil = soil_of(cfg.get("soil"))
    sensor = cfg.get("sensor", "s2")
    pri = priors_array(cfg.get("priors"))
    W, names, centres = sensor_matrix(sensor)
    base = forward(p, geo, soil)

    # 1) Spectral effect of sweeping each parameter across its full prior range.
    range_effect = {}
    for j, k in enumerate(KEYS):
        lo_p, hi_p = dict(p), dict(p)
        lo_p[k], hi_p[k] = pri[j, 0], pri[j, 1]
        dR = forward(hi_p, geo, soil) - forward(lo_p, geo, soil)
        range_effect[k] = [round(float(v), 5) for v in dR[::5]]

    # 2) Normalised Jacobian (band reflectance vs normalised parameter) -> identifiability.
    u0 = to_norm(np.array([p[k] for k in KEYS]), pri)
    u0 = np.clip(u0, 0.02, 0.98)
    f0 = W @ base
    J = np.empty((W.shape[0], len(KEYS)))
    h = 0.01
    for j in range(len(KEYS)):
        up = u0.copy(); up[j] += h
        um = u0.copy(); um[j] -= h
        fp = W @ forward(dict(zip(KEYS, to_phys(up, pri))), geo, soil)
        fm = W @ forward(dict(zip(KEYS, to_phys(um, pri))), geo, soil)
        J[:, j] = (fp - fm) / (2 * h)
    Jn = J / (np.linalg.norm(J, axis=0, keepdims=True) + 1e-12)
    corr = np.corrcoef(Jn.T) if len(KEYS) > 1 else np.ones((1, 1))
    sv = np.linalg.svd(Jn, compute_uv=False)
    cond = float(sv[0] / max(sv[-1], 1e-12))
    sens_index = {k: float(np.linalg.norm(J[:, j])) for j, k in enumerate(KEYS)}
    max_s = max(sens_index.values()) or 1.0
    sens_index = {k: v / max_s for k, v in sens_index.items()}

    # 3) Response curves: key bands vs each parameter across prior range.
    sweep_bands = {"B4": 664.6, "B8": 832.8, "B11": 1613.7}
    band_idx = {b: names.index(b) for b in sweep_bands} if "B8" in names else {}
    responses = {}
    for j, k in enumerate(KEYS):
        xs = np.linspace(pri[j, 0], pri[j, 1], 13)
        ys = {}
        for b in (band_idx.keys() if band_idx else []):
            ys[b] = []
        ys_full = {b: [] for b in ys}
        for x in xs:
            q = dict(p); q[k] = float(x)
            Rq = W @ forward(q, geo, soil)
            for b in ys_full:
                ys_full[b].append(round(float(Rq[band_idx[b]]), 5))
        responses[k] = {"x": [round(float(x), 5) for x in xs], "y": ys_full}

    return {
        "wl": WL[::5].tolist(),
        "base": spectrum_5nm(base),
        "range_effect": range_effect,
        "corr": corr.tolist(),
        "keys": KEYS,
        "labels": [LABELS[k] for k in KEYS],
        "singular_values": [float(s) for s in sv],
        "condition_number": cond,
        "sensitivity_index": sens_index,
        "responses": responses,
        "sweep_bands": list(band_idx.keys()),
        "bands": names,
        "base_band_values": [round(float(v), 5) for v in f0],
    }


def synthetic_run(cfg: dict) -> dict:
    t_all = time.time()
    seed = int(cfg.get("seed", 42))
    n_lut = int(cfg.get("nLut", 2000))
    n_test = int(cfg.get("nTest", 60))
    snr = float(cfg.get("snr", 80.0))
    k = int(cfg.get("k", 5))
    sensor = cfg.get("sensor", "s2")
    geo = geo_of(cfg.get("geo"))
    soil = soil_of(cfg.get("soil"))
    pri = priors_array(cfg.get("priors"))
    algos = cfg.get("algorithms") or ["knn", "ridge", "lmhyb"]
    cache_dir = cfg.get("cacheDir")
    if not (50 <= n_lut <= 20000):
        raise ValueError("LUT size must be between 50 and 20000")
    if not (5 <= n_test <= 300):
        raise ValueError("Test samples must be between 5 and 300")

    W, names, centres = sensor_matrix(sensor)

    t = time.time()
    P_lut, X_lut, hit = build_lut(n_lut, seed, pri, geo, soil, sensor, cache_dir)
    t_lut = time.time() - t
    Pn_lut = to_norm(P_lut, pri)

    # Independent test population (different LHS seed, never in the LUT by construction).
    U_test = qmc.LatinHypercube(d=len(KEYS), seed=seed + 1000).random(n_test)
    P_test = to_phys(U_test, pri)
    rng = np.random.default_rng(seed + 2000)
    R_test = forward_vec(P_test, geo, soil)
    clean = R_test @ W.T
    sigma = clean.mean(axis=1, keepdims=True) / snr
    obs = clean + rng.normal(size=clean.shape) * sigma
    obs = np.clip(obs, 0.0, 1.0)

    preds, timing, unc, fits = {}, {}, {}, {}
    knn_mean = knn_std = knn_rms = None
    if "knn" in algos or "lmhyb" in algos:
        t = time.time()
        knn_mean, knn_std, knn_rms = knn_predict(X_lut, Pn_lut, obs, k)
        timing["knn"] = time.time() - t
    if "knn" in algos:
        preds["knn"] = to_phys(knn_mean, pri)
        unc["knn"] = knn_std.mean(axis=1).tolist()
    ridge_pn = None
    if "ridge" in algos or "lmhyb" in algos:
        t = time.time()
        emu = PolyRidge().fit(X_lut, Pn_lut, snr=snr, seed=seed)
        ridge_pn = emu.predict(obs)
        timing["ridge"] = time.time() - t
    if "ridge" in algos:
        preds["ridge"] = to_phys(ridge_pn, pri)
    if "lmhyb" in algos:
        # Physics-based refinement: Levenberg-Marquardt on the full PROSAIL forward
        # model, initialised from the ridge emulator estimate.
        t = time.time()
        out = np.empty_like(ridge_pn)
        for i in range(n_test):
            u, _, _ = lm_refine(ridge_pn[i], obs[i], W, geo, soil, pri, max_iter=12)
            out[i] = u
        preds["lmhyb"] = to_phys(out, pri)
        timing["lmhyb"] = time.time() - t

    # Metrics per algorithm
    results = {}
    for a, P in preds.items():
        m = metrics(P_test, P, pri)
        results[a] = {
            "metrics": m,
            "pred": P.tolist(),
            "time_s": timing.get(a, 0.0),
            "time_per_sample_ms": 1000 * timing.get(a, 0.0) / n_test,
            "unc": unc.get(a),
        }
        # Spectral fit for the first test sample (band space + full spectrum)
        fits[a] = {"bands": (W @ forward(dict(zip(KEYS, P[0])), geo, soil)).tolist(),
                   "params": P[0].tolist()}

    # Learning curve: how inversion error scales with LUT size (k-NN and ridge).
    lc_sizes = sorted({max(50, n_lut // 8), max(50, n_lut // 4), max(50, n_lut // 2), n_lut})
    learning = {"sizes": lc_sizes, "knn": [], "ridge": []}
    for m_size in lc_sizes:
        mm, _, _ = knn_predict(X_lut[:m_size], Pn_lut[:m_size], obs, k)
        learning["knn"].append(metrics(P_test, to_phys(mm, pri), pri)["_mean_nrmse"])
        emu = PolyRidge().fit(X_lut[:m_size], Pn_lut[:m_size], snr=snr, seed=seed)
        learning["ridge"].append(metrics(P_test, to_phys(emu.predict(obs), pri), pri)["_mean_nrmse"])

    # Optimisation trace for sample 0, starting from the k-NN estimate.
    start_u = ridge_pn[0] if ridge_pn is not None else np.full(len(KEYS), 0.5)
    _, _, trace = lm_refine(start_u, obs[0], W, geo, soil, pri, max_iter=15, record=True)

    truth_full = R_test[0]
    return {
        "engine_version": ENGINE_VERSION,
        "sensor": sensor,
        "bands": names,
        "centres": centres,
        "keys": KEYS,
        "labels": [LABELS[k] for k in KEYS],
        "units": [UNITS[k] for k in KEYS],
        "priors": pri.tolist(),
        "truth": P_test.tolist(),
        "obs": obs.tolist(),
        "snr": snr,
        "truth_wl": WL[::5].tolist(),
        "truth_refl": spectrum_5nm(truth_full),
        "truth_band": (W @ truth_full).tolist(),
        "results": results,
        "fits": fits,
        "learning": learning,
        "trace": trace,
        "timing": {"lut_s": t_lut, "lut_cache_hit": hit, "total_s": time.time() - t_all,
                   "n_lut": n_lut, "n_test": n_test},
    }


def optimize(cfg: dict) -> dict:
    seed = int(cfg.get("seed", 7))
    sensor = cfg.get("sensor", "s2")
    geo = geo_of(cfg.get("geo"))
    soil = soil_of(cfg.get("soil"))
    pri = priors_array(cfg.get("priors"))
    truth = params_of(cfg.get("truth"))
    start = params_of(cfg.get("start")) if cfg.get("start") else None
    snr = float(cfg.get("snr", 80.0))
    max_iter = int(cfg.get("maxIter", 25))
    W, names, centres = sensor_matrix(sensor)
    clean = W @ forward(truth, geo, soil)
    rng = np.random.default_rng(seed)
    sigma = clean.mean() / snr
    obs = np.clip(clean + rng.normal(size=clean.shape) * sigma, 0, 1)
    u0 = to_norm(np.array([start[k] for k in KEYS]), pri) if start else np.full(len(KEYS), 0.5)
    t = time.time()
    u, cost, trace = lm_refine(u0, obs, W, geo, soil, pri, max_iter=max_iter, record=True)
    return {
        "bands": names,
        "centres": centres,
        "keys": KEYS,
        "labels": [LABELS[k] for k in KEYS],
        "priors": pri.tolist(),
        "obs": obs.tolist(),
        "clean": clean.tolist(),
        "truth": [truth[k] for k in KEYS],
        "start": [float(v) for v in (u0 * (pri[:, 1] - pri[:, 0]) + pri[:, 0])],
        "final": to_phys(u, pri).tolist(),
        "final_cost": cost,
        "trace": trace,
        "time_s": time.time() - t,
        "rmse_final": float(np.sqrt(np.mean((np.array(trace[-1]["model"]) - obs) ** 2))),
    }
