# Exp40 — GPR literature benchmark (Verrelst-style) on synthetic v3.1

Status: executed 2026-12-29. Env priors-env Python 3.12.3, sklearn 1.10.0,
numpy 2.5.5, pandas 3.1.2, scipy 1.18.1. Tests 3/3 passed. No commit/push.

## Design
Same split as Exp25 PGML locked test (seed 20261227, 42k/9k/9k of 60k
`lut_v31.npz`), same 8 spectral-stress corruptions (noise/gain/haze/tilt).
Separate GPR per target (CWC kg/m², CCC g/m²), isotropic RBF + WhiteKernel,
spectra+indices features (18 dims, standardized). Exact GPR does not scale
to 42k rows: training subset chosen on validation (2,000 vs 4,000 random;
spectra-only arm worse). Best: 4,000 subset, idx features. Final refit on
train+val subset, test evaluated once. ARD kernel optimisation over 18 dims
was prohibitively slow on this CPU and abandoned (documented); active
learning selection (Verrelst 2016) is the literature variant not tried.

Validation: idx/2000 clean 0.134/0.277 stress 0.166/0.340; idx/4000 clean
0.132/0.274 stress 0.165/0.332; spectra/2000 clean 0.136/0.279.
Final fit 283 s (both targets); kernels length_scale 6.98 (CWC), 8.67 (CCC).

## Locked test results (RMSE CWC/CCC)
| model | clean | stress |
|---|---|---|
| PGML (Exp25) | 0.126/0.264 | 0.151/0.313 |
| MLP plain | 0.126/0.262 | 0.156/0.323 |
| **GPR (4k subset)** | **0.130/0.268** | **0.160/0.327** |
| LUT | 0.135/0.278 | 0.156/0.326 |
| ExtraTrees | 0.135/0.293 | 0.156/0.348 |

GPR clean beats LUT/ExtraTrees and is close to PGML/MLP (+3%/+2% vs PGML);
under spectral stress it is the weakest of the five (CWC 0.160), driven by
gain/noise corruptions (gain0.06 0.224, noise0.01 0.209) — no augmentation
vaccine. Honest caveat: GPR saw only 4,000 of 51,000 available training rows;
more data / active learning would likely close part of the clean gap, but
stress weakness is structural (kernel distance inflates under corruption).

## Uncertainty (native GPR sigma, 90% interval)
CWC coverage clean 90.5% (median width 0.43), stress-mean 86.0% (width
0.44); CCC 90.0% / 85.7%. PGML interval: 90.5% / 90.3% at width 0.32/0.41.
So GPR sigma is well calibrated clean but under-covers under stress and is
~35% wider clean — PGML uncertainty layer is both sharper and more honest
under corruption. Sigma barely grows under stress (0.132→0.133 median),
i.e. it does not detect corrupted spectra.

## Real farm protocol (47,272 farm-dates, SL2P comparison-only)
Mean CWC 0.454, CCC 0.768; farm rank vs SL2P 0.981/0.995; seasonal r 0.988;
bare anchor 0.008; dense 1.023; dust jump +0.022. Comparable to PGML
(0.460, rank 0.982/0.995, bare 0.012, dust +0.013). No masking; no field
accuracy claim. Real prediction chunked after an OOM kill on full-batch
variance computation (47k×4k kernel) — a practical GPR scaling cost.

## Verdict
On our protocol the literature GPR is a strong clean-data baseline, better
than LUT/ExtraTrees, but PGML beats it clean, clearly beats it under
spectral stress, and its uncertainty layer is sharper and stress-honest.
GPR's costs: subset training, ~5 min fit for 4k rows, chunked prediction.
This closes the reviewer gap: standard literature method was run head-to-head.
