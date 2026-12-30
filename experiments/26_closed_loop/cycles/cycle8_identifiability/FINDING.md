# Cycle 8 — Parameter identifiability / band sensitivity (2026-12-30 07:05)

Status: executed and reviewed. No retraining; Jacobian through the frozen
decomposed decoder at the true test state (6000 rows, split seed 20261230;
recon at true state 0.0048, exact cycle-2 oracle replication). 3.3 s,
peak RSS 410 MB, interpreter `~/workspace/RS/Thesis/data/priors-env/bin/python`
(Python 3.12.3, NumPy 2.5.5, pandas 3.1.2; same as cycles 1–7). Tests:
3 passed (haze Jacobian column = HAZE_DECAY×sd exactly, posterior SD ≤
prior, absorption ratio in [0,1]). Figure checked visually:
`figures/fig_cycle8_identifiability_fa.png` (band shares renormalised for
display; CSV holds raw medians).
Command: `OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 priors-env/bin/python
.../cycle8_identifiability/src/run_cycle8.py`.

## Question
Last untested axis: which parameter is read from which band, how
identifiable each of the 23 state variables (11 PROSAIL params, 4
fractions, 6 endmember latents, shadow, haze) is from 10 bands, and
whether nuisance variables can absorb target-parameter signal
(wrong-parameter-good-spectrum in Jacobian form).

## Method
Central finite differences (h=0.1 SD, state standardised by train SD)
through the exact cycles 3–7 decoder at the true state. Band shares
|J|; signal ||J_col|| per +1 SD; linear-Gaussian posterior SD
diag inv(J'J/σ²+I) in prior-SD units, σ=0.0058 recon residual (0.0038
noise-floor sensitivity in CSV); nuisance absorption = residual ratio
after ridge projection of each parameter column onto the 12 nuisance
columns with prior-cost λ=σ² (unregularised projection is trivial: 12
nuisance dims span the 10-band space); singular values of J/σ;
delta-method posterior SD of CWC/CCC; LAI-tertile strata.

## Results (medians, test)
| variable | signal/+1SD | posterior SD | absorption resid | read mainly from |
|---|---|---|---|---|
| Cab | 0.017 | **0.60** | **0.67** | B5 31% + B6 30% + B3 23% |
| Cw | 0.018 | 0.68 | 0.44 | **B11 56% + B12 29%** |
| LAI | 0.062 | 0.70 | 0.14 | B7/B8/B8A ~24% each + B6 12% |
| Cbrown | 0.020 | 0.71 | 0.35 | B6 25% + B7 30% |
| Cm | 0.027 | 0.96 | 0.12 | same NIR plateau as LAI |
| N | 0.010 | 0.98 | 0.19 | diffuse |
| Car, hspot | 0.002–0.013 | 0.99 | 0.43/0.08 | — |
| lidfa | 0.043 | 0.96 | **0.05** | NIR, but mimicked |
| psoil, rsoil | 0.009 | 1.00 | 0.09–0.10 | — |
| f_green / f_soil | 0.175 | 0.50 / 0.44 | — | broadband |
| haze | 0.032 | **0.44** | — | B2 20% → B12 2% decay |
| soil PC1 / PC2 | 0.048 / 0.014 | 0.94 / 0.70 | — | flat |
| trash/stem PC1–2 | 0.002–0.006 | 1.00 | — | unreadable |
| shadow | 0.024 | 1.00 | — | mimicked by fractions |

- **Only ~6 of 10 band dimensions carry signal above the recon
  residual**: median singular values of J/σ = 47.5, 15.9, 5.6, 2.6,
  1.8, 1.3, 0.74, 0.32, 0.12, 0.07; median count >1 is 6. The 23-dim
  state is read through an effectively 6-dim channel — identifiability
  is rationed, and the prior does the rest.
- **Target parameters are the readable ones, by band separation**: Cw
  lives almost only in SWIR (85% B11+B12, absorption residual 0.44 —
  nuisance cannot mimic it cheaply), Cab in red-edge+green (residual
  0.67, the least absorbable parameter — explains why cycle 3/4 recon
  gradient hurt Cab specifically: it is the parameter the spectrum
  actually constrains, so it absorbs the pull). LAI signal is largest
  (0.062) but absorption residual only 0.14: fractions/latents mimic
  LAI cheaply.
- **Cm is not identifiable separately from LAI**: near-identical band
  shares (NIR plateau), posterior SD 0.96, absorption residual 0.12.
  Any Cm (hence LMA-type) claim from these 10 bands is prior, not
  measurement. Same for N, Car, lidfa (big signal 0.043, residual
  0.05 — fully mimicked), hspot, psoil, rsoil: posterior ≈ prior.
  Fixing them from priors (advisor direction) loses almost no spectral
  information; estimating them adds variance, not signal.
- **Haze is the most identifiable nuisance** (posterior 0.44, visible
  decay signature) — the Jacobian reason cycle 7's haze latent caught
  the dust day while the residual did not. Trash/stem latents and
  shadow are unreadable (1.00), confirming cycle 2/3/5 (shadow worse
  than its mean; trash/stem observability ~0): they are prior-only
  shock absorbers, not diagnostics. Soil PC2 (0.70) is more readable
  than PC1 (0.94, flat spectrum mimicked by fractions).
- **Saturation is LAI-specific**: LAI signal falls 0.089 (low tertile)
  → 0.036 (high), posterior SD 0.89 at high LAI; Cw signal rises with
  LAI (0.007 → 0.025, posterior 0.53 at high LAI) and Cab too
  (0.007 → 0.021). Dense canopy: water/chlorophyll still readable,
  LAI itself saturates — read CWC/CCC by rank/direction there, not
  absolute LAI (consistent with thesis Q6).
- Posterior correlations (median): Cw–LAI −0.40, Cab–Cw +0.34,
  Cab–LAI −0.28 — the visible/NIR trade-off triangle; Cm nearly
  uncorrelated because it is prior-dominated.
- Delta-method posterior SD with independent unit prior: CWC RMS
  0.195, CCC RMS 0.383 — *worse* than the encoder's RMSE (0.129/0.265).
  Not a contradiction: the encoder exploits the joint prior structure
  of the synthetic distribution (phenology coupling between params),
  which the independent-prior Fisher bound ignores. So this bound
  cannot certify the encoder is at the information limit; it does show
  a large share of retrieval accuracy is prior structure, not spectral
  information — a claim boundary for any "physics-only" framing.

## Verdict
Parameter intelligence is real but rationed: ~6 effective dimensions;
Cw (SWIR) and Cab (red-edge) are genuinely read and hard for nuisance
to mimic; LAI is strong but mimickable and saturates; Cm/N/Car/lidfa/
hspot/psoil/rsoil and trash/stem/shadow latents are prior-only. This
justifies, with numbers, fixing non-target parameters from priors and
spending model capacity on Cw/Cab/LAI + haze/soil diagnostics. It also
closes the loop's story: the decomposed decoder's scientific value is
(a) explicit nuisance state, of which only haze (and soil PC2) is a
real diagnostic, (b) architectural isolation, (c) this identifiability
budget. Per-pixel uncertainty and real adaptation claims remain dead
(cycles 6–7).

Limits: linearised at true state, independent prior, surrogate Jacobian
(surrogate error 0.0021, small vs signals of readable vars, comparable
to trash/stem signals — those are upper bounds), synthetic only, no
field claim, Hajeb untouched, PGML D+nob11 stays main. Next: 08:00
synthesis report (8 cycles, feasibility verdict, paper ideas) in the
experiments side chat; then delete the hourly job.
