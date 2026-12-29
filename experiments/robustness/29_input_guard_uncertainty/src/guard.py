#!/usr/bin/env python3
"""Deterministic input guard for PGML spectra (Exp29).

Three documented layers, all parameters fitted on training spectra only:
1. Non-finite fill (per-band train median) + per-band reflectance clipping
   to [0.002, clip(1.25 * train p99.99, 0.35, 0.85)]. This is a *domain*
   projection (vegetation/soil surfaces in the synthetic training domain),
   not a claim that brighter reflectance is physically impossible
   (cloud/snow/salt can exceed it); the amount clipped is returned as a
   diagnostic so the uncertainty layer can flag projected pixels.
2. Single-band spike detection-repair: each band is predicted from its two
   spectral neighbours by a linear model fitted on train (endpoints use
   the two nearest bands). Per row, only the band with the largest
   |residual| / threshold is repaired (replaced by its neighbour
   prediction), then residuals are recomputed; at most ``max_repairs``
   bands per row. Threshold per band = max(0.06, 5 * train residual sd),
   so smooth spectral changes (dust, wet soil, phenology) are mostly left
   alone and only isolated-band excursions are repaired. Repairing one
   band at a time avoids a spiked neighbour contaminating the repair of
   good adjacent bands.
3. Index guard: ratio-index denominators floored at 0.02 (normalised-
   difference denominators at 0.04) and every index clipped to its train
   [p0.01, p99.99] range expanded by 10% of span. This bounds the feature
   vector even if a spectrum survives layers 1-2 in an extreme state.

The guard never drops/masks a pixel: every input row returns a finite,
bounded spectrum plus diagnostics (max absolute change, repaired-band
count) for the uncertainty layer.
"""
from dataclasses import dataclass, field

import numpy as np

BANDS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
DENOM_FLOOR = 0.02        # ratio indices
ND_DENOM_FLOOR = 0.04     # normalised-difference denominators
LO = 0.002                # reflectance floor (below train minimum ~0.011)


def indices_guarded(x, denom_floor=DENOM_FLOOR, nd_floor=ND_DENOM_FLOOR):
    """Same 8 indices as Exp25 model_pgml.indices, with denominator floors."""
    b = {n: x[:, i] for i, n in enumerate(BANDS)}
    nd = lambda a, c: (a - c) / np.maximum(a + c, nd_floor)
    return np.column_stack([
        nd(b["B8"], b["B4"]), nd(b["B8A"], b["B5"]),
        b["B8A"] / np.maximum(b["B5"], denom_floor) - 1,
        nd(b["B8"], b["B11"]), nd(b["B8A"], b["B11"]),
        b["B11"] / np.maximum(b["B8A"], denom_floor),
        ((b["B8A"] + .1) - (b["B12"] + .02))
        / np.maximum((b["B8A"] + .1) + (b["B12"] + .02), nd_floor),
        nd(b["B6"], b["B5"])])


def _neighbour_design(x, j):
    if j == 0:
        return np.column_stack([x[:, 1], x[:, 2], np.ones(len(x))])
    if j == 9:
        return np.column_stack([x[:, 8], x[:, 7], np.ones(len(x))])
    return np.column_stack([x[:, j - 1], x[:, j + 1], np.ones(len(x))])


@dataclass
class GuardParams:
    median: np.ndarray
    lo: np.ndarray
    hi: np.ndarray
    neigh_M: np.ndarray          # (10,10) neighbour-prediction weights
    neigh_c: np.ndarray          # (10,) intercepts
    resid_sd: np.ndarray
    thr: np.ndarray
    index_lo: np.ndarray
    index_hi: np.ndarray
    max_repairs: int = 3

    def to_dict(self):
        return dict(
            bands=BANDS, lo=self.lo.tolist(), hi=self.hi.tolist(),
            median=self.median.tolist(), resid_sd=self.resid_sd.tolist(),
            thr=self.thr.tolist(), index_lo=self.index_lo.tolist(),
            index_hi=self.index_hi.tolist(), max_repairs=self.max_repairs,
            denom_floor=DENOM_FLOOR, nd_denom_floor=ND_DENOM_FLOOR)


def fit_guard(x_train):
    """Fit all guard parameters on training spectra only."""
    x = np.asarray(x_train, float)
    median = np.median(x, axis=0)
    hi = np.clip(1.25 * np.quantile(x, 0.9999, axis=0), 0.35, 0.85)
    lo = np.full(10, LO)
    M = np.zeros((10, 10)); c = np.zeros(10); sd = np.zeros(10)
    for j in range(10):
        coef, *_ = np.linalg.lstsq(_neighbour_design(x, j), x[:, j],
                                   rcond=None)
        if j == 0:
            M[j, 1], M[j, 2] = coef[0], coef[1]
        elif j == 9:
            M[j, 8], M[j, 7] = coef[0], coef[1]
        else:
            M[j, j - 1], M[j, j + 1] = coef[0], coef[1]
        c[j] = coef[2]
        sd[j] = np.std(x[:, j] - _neighbour_design(x, j) @ coef)
    thr = np.maximum(0.06, 5.0 * sd)
    idx = indices_guarded(np.clip(x, lo, hi))
    ilo = np.quantile(idx, 0.0001, axis=0)
    ihi = np.quantile(idx, 0.9999, axis=0)
    span = ihi - ilo
    return GuardParams(median=median, lo=lo, hi=hi, neigh_M=M, neigh_c=c,
                       resid_sd=sd, thr=thr,
                       index_lo=ilo - 0.1 * span, index_hi=ihi + 0.1 * span)


def guard_spectra(x, params: GuardParams, return_diag=False):
    """Apply layers 1-2. Returns guarded spectra (finite, bounded)."""
    x0 = np.asarray(x, float).copy()
    bad = ~np.isfinite(x0)
    if bad.any():
        x0[bad] = np.broadcast_to(params.median, x0.shape)[bad]
    xg = np.clip(x0, params.lo, params.hi)
    n_repaired = np.zeros(len(xg), int)
    for _ in range(params.max_repairs):
        pred = xg @ params.neigh_M.T + params.neigh_c
        score = np.abs(xg - pred) / params.thr
        j = np.argmax(score, axis=1)
        rows = score[np.arange(len(xg)), j] > 1.0
        if not rows.any():
            break
        xg[rows, j[rows]] = np.clip(pred[rows, j[rows]],
                                    params.lo[j[rows]], params.hi[j[rows]])
        n_repaired[rows] += 1
    xg = np.clip(xg, params.lo, params.hi)
    if return_diag:
        diag = dict(max_abs_change=np.max(np.abs(xg - x0), axis=1),
                    n_repaired=n_repaired,
                    clipped=np.max(np.abs(np.clip(x0, params.lo, params.hi)
                                          - x0), axis=1))
        return xg, diag
    return xg


def guarded_build_features(params: GuardParams):
    """Drop-in replacement for Exp25 build_features(x, kind), kind idx/spectra."""
    def build(x, kind):
        xg = guard_spectra(x, params)
        if kind == "spectra":
            return xg
        if kind == "idx":
            idx = np.clip(indices_guarded(xg),
                          params.index_lo, params.index_hi)
            return np.hstack([xg, idx])
        raise ValueError(kind)
    return build
