#!/usr/bin/env python3
"""Frozen inference for the locked PGML version D + nob11_rhat (Exp35).

Standalone loader: numpy + scipy only, no imports from earlier
experiments. The bundle (.npz + manifest.json) freezes exactly the
Exp34 inference chain:

  raw spectrum (10 Sentinel-2 bands B2,B3,B4,B5,B6,B7,B8,B8A,B11,B12)
    -> dropout features from raw (guard neighbour residuals)
    -> input guard (Exp29: non-finite fill, per-band clip,
       single-band spike repair)          [xg: LUT query + diagnostics]
    -> member features via guarded build (guard again + guarded
       indices clipped to train range)    [replicates Exp34 exactly]
    -> 4 PGML members (seeds 700-703), ensemble mean, blend 0.25
    -> LUT layer: shape transform, k=40 inverse-distance neighbours
       on the arm-D own-training reference (71,825 rows)
    -> uncertainty: CWC = nob11_rhat calibration (no drop_b11 column),
       CCC = Exp34 arm-D base calibration; flag from CWC rhat with
       thresholds 0.12 / 0.18 kg/m2 (good / caution / uncertain)

No row is ever dropped or masked: every input row returns finite
CWC/CCC + 90% interval + three-level flag. Synthetic/candidate
evidence only -- no field-accuracy claim is attached to this bundle.

Usage:
    from inference import load_bundle
    model = load_bundle("outputs/bundle")          # or the .npz path
    out = model.predict(x)                          # x: (n, 10) float
    out["cwc"], out["ccc"], out["cwc_lo"], out["cwc_hi"], out["flag"]
"""
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
DENOM_FLOOR = 0.02
ND_DENOM_FLOOR = 0.04
FLAG_THRESHOLDS = (0.12, 0.18)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def indices_guarded(x):
    """Same 8 indices as Exp25/29, denominator floors (guard layer 3)."""
    b = {n: x[:, i] for i, n in enumerate(BANDS)}
    nd = lambda a, c: (a - c) / np.maximum(a + c, ND_DENOM_FLOOR)
    return np.column_stack([
        nd(b["B8"], b["B4"]), nd(b["B8A"], b["B5"]),
        b["B8A"] / np.maximum(b["B5"], DENOM_FLOOR) - 1,
        nd(b["B8"], b["B11"]), nd(b["B8A"], b["B11"]),
        b["B11"] / np.maximum(b["B8A"], DENOM_FLOOR),
        ((b["B8A"] + .1) - (b["B12"] + .02))
        / np.maximum((b["B8A"] + .1) + (b["B12"] + .02), ND_DENOM_FLOOR),
        nd(b["B6"], b["B5"])])


def flag_from_rhat(rhat):
    lo, hi = FLAG_THRESHOLDS
    return np.where(rhat <= lo, 0, np.where(rhat <= hi, 1, 2))


class FrozenModel:
    def __init__(self, arrays, manifest):
        self.a = arrays
        self.manifest = manifest
        cfg = manifest["config"]
        self.blend = float(cfg["blend"])
        self.n_members = int(cfg["n_members"])
        self.max_repairs = int(cfg["guard_max_repairs"])
        self.unc = manifest["uncertainty"]  # {"cwc": {...}, "ccc": {...}}
        for lab in ("cwc", "ccc"):
            u = self.unc[lab]
            expect = 7 if not u["use_b11"] else 8
            if len(u["coef"]) != expect:
                raise ValueError(
                    f"{lab} coef length {len(u['coef'])} != {expect} "
                    f"for use_b11={u['use_b11']}")
        self._tree = cKDTree(arrays["lut_ref_shape"])

    # ---- guard (Exp29 layers 1-2, parameters frozen in bundle) ----
    def _guard(self, x, return_diag=False):
        a = self.a
        x0 = np.asarray(x, float).copy()
        bad = ~np.isfinite(x0)
        if bad.any():
            x0[bad] = np.broadcast_to(a["guard_median"], x0.shape)[bad]
        xg = np.clip(x0, a["guard_lo"], a["guard_hi"])
        n_repaired = np.zeros(len(xg), int)
        for _ in range(self.max_repairs):
            pred = xg @ a["guard_neigh_M"].T + a["guard_neigh_c"]
            score = np.abs(xg - pred) / a["guard_thr"]
            j = np.argmax(score, axis=1)
            rows = score[np.arange(len(xg)), j] > 1.0
            if not rows.any():
                break
            xg[rows, j[rows]] = np.clip(
                pred[rows, j[rows]],
                a["guard_lo"][j[rows]], a["guard_hi"][j[rows]])
            n_repaired[rows] += 1
        xg = np.clip(xg, a["guard_lo"], a["guard_hi"])
        if return_diag:
            diag = dict(
                max_abs_change=np.max(np.abs(xg - x0), axis=1),
                n_repaired=n_repaired)
            return xg, diag
        return xg

    def _dropout_features(self, x):
        a = self.a
        x0 = np.asarray(x, float).copy()
        bad = ~np.isfinite(x0)
        if bad.any():
            x0[bad] = np.broadcast_to(a["guard_median"], x0.shape)[bad]
        xc = np.clip(x0, a["guard_lo"], a["guard_hi"])
        pred = xc @ a["guard_neigh_M"].T + a["guard_neigh_c"]
        z = np.abs(xc - pred) / a["guard_resid_sd"]
        return z.max(1), z[:, 8]          # drop_max, drop_b11

    def _member_predict(self, i, xg):
        """PGML member i on guarded spectra, guarded-build features."""
        a = self.a
        x2 = self._guard(xg)               # Exp34: guard inside build too
        idx = np.clip(indices_guarded(x2),
                      a["guard_index_lo"], a["guard_index_hi"])
        F = np.hstack([x2, idx])
        h = ((F - a[f"member{i}_fmu"]) / a[f"member{i}_fsd"]).astype(
            np.float32)
        for layer in range(2):
            h = np.maximum(h @ a[f"member{i}_W{layer}"]
                           + a[f"member{i}_b{layer}"], 0)
        out = h @ a[f"member{i}_W2"] + a[f"member{i}_b2"]
        P = np.maximum(out.astype(float) * a[f"member{i}_ys"]
                       + a[f"member{i}_ym"], 0)
        if self.blend > 0:
            derived = P.copy()
            derived[:, 0] = 10 * P[:, 3] * P[:, 2]        # CWC = 10*Cw*LAI
            derived[:, 1] = 0.01 * P[:, 4] * P[:, 2]      # CCC = .01*Cab*LAI
            P[:, :2] = ((1 - self.blend) * P[:, :2]
                        + self.blend * derived[:, :2])
        return P

    def _lut_query(self, xg):
        Q = xg / xg.mean(1, keepdims=True)                 # shape transform
        d, ii = self._tree.query(Q, k=40, workers=2)
        w = 1.0 / (d + 1e-6)
        w = w / w.sum(1, keepdims=True)
        yn = self.a["lut_y_ref"][ii]                       # [Cw,Cab,CWC,CCC,LAI]
        pred = np.einsum("ij,ijk->ik", w, yn)
        var = np.einsum("ij,ijk->ik", w, (yn - pred[:, None, :]) ** 2)
        return pred, np.sqrt(var), d[:, 0]

    def _apply_unc(self, d, j, u):
        lc = 2 + j
        cols = [d["lut_sd"][:, lc] ** 2,
                np.maximum(d["dist"] - 0.05, 0) ** 2,
                d["ens_sd"][:, j] ** 2,
                (d["pred"][:, j] - d["lut_pred"][:, lc]) ** 2,
                d["guard_amount"] ** 2,
                np.minimum(d["drop_max"], u["cap"]) ** 2]
        if u["use_b11"]:
            cols.append(np.minimum(d["drop_b11"], u["cap"]) ** 2)
        cols.append(np.ones(len(d["pred"])))
        X = np.column_stack(cols)
        rhat = np.sqrt(np.maximum(X @ np.array(u["coef"], float), 0))
        half = (u["alpha"] * rhat + u["beta"] * d["lut_sd"][:, lc]
                + u["gamma"] * np.maximum(d["dist"] - 0.05, 0)
                + u["delta"] * d["guard_amount"]
                + u["eps_drop"] * np.minimum(d["drop_max"], u["cap"])
                / u["cap"])
        return rhat, half

    def predict(self, x, chunk=8192):
        """Predict all rows; never drops/masks. Returns dict of arrays."""
        x = np.asarray(x, float)
        if x.ndim != 2 or x.shape[1] != 10:
            raise ValueError(f"expected (n, 10) spectra, got {x.shape}")
        parts = []
        for s0 in range(0, len(x), chunk):
            parts.append(self._predict_chunk(x[s0:s0 + chunk]))
        if not parts:
            parts = [self._predict_chunk(x)]
        return {k: np.concatenate([p[k] for p in parts])
                for k in parts[0]}

    def _predict_chunk(self, x):
        drop_max, drop_b11 = self._dropout_features(x)
        xg, diag = self._guard(x, return_diag=True)
        P = np.stack([self._member_predict(i, xg)
                      for i in range(self.n_members)])
        lut_pred, lut_sd, dist = self._lut_query(xg)
        d = dict(pred=P.mean(0), ens_sd=P.std(0), lut_pred=lut_pred,
                 lut_sd=lut_sd, dist=dist,
                 guard_amount=diag["max_abs_change"],
                 drop_max=drop_max, drop_b11=drop_b11)
        rhat_cwc, half_cwc = self._apply_unc(d, 0, self.unc["cwc"])
        rhat_ccc, half_ccc = self._apply_unc(d, 1, self.unc["ccc"])
        pred = d["pred"]
        return dict(
            cwc=pred[:, 0], ccc=pred[:, 1],
            cwc_lo=np.maximum(pred[:, 0] - half_cwc, 0.0),
            cwc_hi=pred[:, 0] + half_cwc, cwc_half90=half_cwc,
            ccc_lo=np.maximum(pred[:, 1] - half_ccc, 0.0),
            ccc_hi=pred[:, 1] + half_ccc, ccc_half90=half_ccc,
            rhat_cwc=rhat_cwc, rhat_ccc=rhat_ccc,
            flag=flag_from_rhat(rhat_cwc),
            dist=dist, lut_sd_cwc=lut_sd[:, 2], lut_sd_ccc=lut_sd[:, 3],
            guard_amount=d["guard_amount"],
            n_repaired=diag["n_repaired"],
            drop_max=drop_max, drop_b11=drop_b11)


def load_bundle(path):
    """Load bundle from a directory (bundle .npz + manifest.json) or
    directly from the .npz path (manifest.json beside it if present).
    Verifies the bundle sha256 against the manifest; refuses mismatch."""
    path = Path(path)
    if path.is_dir():
        npzs = sorted(path.glob("*.npz"))
        if len(npzs) != 1:
            raise ValueError(f"expected one .npz in {path}, got {npzs}")
        npz_path, manifest_path = npzs[0], path / "manifest.json"
    else:
        npz_path, manifest_path = path, path.parent / "manifest.json"
    manifest = json.load(open(manifest_path))
    expect = manifest["bundle"]["sha256"]
    actual = sha256_file(npz_path)
    if actual != expect:
        raise ValueError(
            f"bundle sha256 mismatch: manifest {expect}, file {actual}")
    with np.load(npz_path) as z:
        arrays = {k: z[k] for k in z.files}
    return FrozenModel(arrays, manifest)
