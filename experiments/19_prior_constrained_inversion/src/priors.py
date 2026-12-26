"""Documented PROSAIL priors for Khuzestan sugarcane (Experiment 19).

Every distribution below is a *distribution*, not a fixed constant: the
fixed-parameter ablation (2026-12-25) showed exact assumed constants create
false precision and collapse when 20% wrong.  Sources are recorded per
parameter in PRIOR_SOURCES; see FINDING.md for the full audit trail,
including what could NOT be downloaded tonight (EcoFi Dataverse unreachable,
EcoSIS LOPEX/ANGERS login-walled, TRY needs registration).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

PRIOR_SOURCES = {
    "N": "LOPEX93 mean 1.668 sd 0.326; ANGERS mean 1.525 sd 0.256 "
         "(Feret et al. 2008 datasets, summary tables in Yang et al. / "
         "leaf-SIP paper); sugarcane PROSAIL studies use N=1.5 (Qiu et al. 2025)",
    "Cab": "LOPEX93 mean 47.3 sd 17.3; ANGERS mean 34.0 sd 21.7 ug/cm2 "
           "(published summary tables); free target, prior only shapes LUT density",
    "Cw": "LOPEX93 EWT mean 0.011 sd 0.007 g/cm2 (published summary table); "
          "free target, prior only shapes LUT density. EcoFi stem/aerial "
          "moisture and LSM are NOT EWT and are never used here",
    "Car": "Conditional on Cab: LOPEX93 Cab/Car ratio ~4.6; Qiu et al. 2025 "
           "used Car=Cab/7 for sugarcane; ratio sampled, never independent",
    "Cm": "LOPEX93 LMA mean 0.005 sd 0.002 g/cm2; widened upward for thick "
          "sugarcane leaves",
    "Cbrown": "No direct dataset; stage mixture: mostly near zero in active "
              "growth, a senescent tail (farms are asynchronous)",
    "LAI": "Sugarcane literature: ratoon median 2.1-2.5, max 3.9-5.0 "
           "(throughfall study); plant cane max ~5.0, ratoon max ~4.5 "
           "(Brazilian savanna lysimeter study); EcoFi CIRAD 621 LAI records "
           "exist (doi:10.18167/DVN1/1GCL8F) but Dataverse was unreachable "
           "2026-12-26 night, so literature stage mixture used instead",
    "lidfa": "Erectophile sugarcane canopy; spherical=57 deg, erectophile "
             "toward 90 (Campbell ellipsoidal LIDF, typelidf=2)",
    "hspot": "Weakly identified; broad prior around nominal 0.10-0.15",
    "psoil": "Soil brightness/moisture mixing; local bare-soil pixels + OSSL "
             "bright-soil cluster (see soil_summary.json); kept wide",
    "rsoil": "Soil reflectance scale; local bare-soil spectra vs PROSAIL "
             "default soil (see soil_summary.json); kept wide",
    "geometry": "Known per scene from Sentinel-2 MTL sun angles; tto~0, "
                "psi from sun azimuth; never sampled blindly for real scenes",
}


def _tn(rng, mu, sd, lo, hi, n):
    a, b = (lo - mu) / sd, (hi - mu) / sd
    return stats.truncnorm.rvs(a, b, loc=mu, scale=sd, size=n, random_state=rng)


def sample_prior(n: int, rng: np.random.Generator,
                 tts_range=(24.0, 58.0), shift: dict | None = None) -> pd.DataFrame:
    """Draw n parameter sets from the documented priors.

    shift: optional dict of multiplicative/additive perturbations used for
    the prior-misspecification synthetic arm, e.g. {"LAI": 1.3, "lidfa": -15}.
    """
    cab = _tn(rng, 40.0, 18.0, 8.0, 95.0, n)
    ratio = _tn(rng, 5.2, 1.6, 2.8, 10.0, n)
    # LAI stage mixture: early / mid / mature, farms asynchronous
    comp = rng.choice(3, size=n, p=[0.30, 0.40, 0.30])
    lai = np.empty(n)
    for c, (mu, sd) in enumerate([(1.2, 0.7), (3.2, 0.9), (4.6, 0.8)]):
        m = comp == c
        lai[m] = _tn(rng, mu, sd, 0.15, 6.5, int(m.sum()))
    senescent = rng.random(n) < 0.20
    cbrown = np.where(senescent, rng.uniform(0.05, 0.30, n),
                      rng.uniform(0.0, 0.05, n))
    df = pd.DataFrame({
        "N": _tn(rng, 1.55, 0.28, 1.05, 2.3, n),
        "Cab": cab,
        "Car": np.clip(cab / ratio, 1.0, 25.0),
        "Cbrown": cbrown,
        "Cw": _tn(rng, 0.0135, 0.006, 0.0035, 0.034, n),
        "Cm": _tn(rng, 0.0065, 0.0028, 0.0018, 0.016, n),
        "LAI": lai,
        "lidfa": _tn(rng, 62.0, 7.0, 42.0, 80.0, n),
        "hspot": _tn(rng, 0.15, 0.09, 0.02, 0.45, n),
        # Local bare-soil fit (369k pixel-obs, 6 dry scenes): dry-season
        # psoil~0.95/rsoil~0.75; widened downward for irrigated soil under
        # canopy and wet-season scenes (soil_summary.json).
        "psoil": _tn(rng, 0.82, 0.18, 0.25, 1.0, n),
        "rsoil": _tn(rng, 0.72, 0.14, 0.40, 1.10, n),
        "tts": rng.uniform(tts_range[0], tts_range[1], n),
        "tto": rng.uniform(0.0, 10.0, n),
        "psi": rng.uniform(120.0, 160.0, n),
    })
    if shift:
        for k, v in shift.items():
            if k in ("lidfa", "tts"):
                df[k] = df[k] + v
            else:
                df[k] = df[k] * v
        df["LAI"] = df["LAI"].clip(0.1, 7.5)
        df["lidfa"] = df["lidfa"].clip(25.0, 85.0)
        df["rsoil"] = df["rsoil"].clip(0.4, 1.9)
    return df


def prior_summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for c in df.columns:
        s = df[c]
        rows.append(dict(param=c, mean=s.mean(), sd=s.std(),
                         p05=s.quantile(0.05), p50=s.quantile(0.50),
                         p95=s.quantile(0.95),
                         source=PRIOR_SOURCES.get(c, "")))
    return pd.DataFrame(rows)
