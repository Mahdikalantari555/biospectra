# Cycle 7 — Real-spectra domain shift + flag-weighted adaptation (2026-12-30 06:05)

Status: executed and reviewed. 2 seeds, 504 s total, peak RSS 1032 MB,
interpreter `~/workspace/RS/Thesis/data/priors-env/bin/python`
(Python 3.12.3, NumPy 2.5.5, pandas 3.1.2; same as cycles 1–6; `geo`
micromamba env not present on this machine). Tests: 3 passed
(real recon gradient = finite difference of recon+prior loss via
self-target trick, flag weights mean-1 and never zero, flag shares cover
all). Figure checked visually:
`figures/fig_cycle7_real_domain_shift_fa.png`.
Command: `OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
priors-env/bin/python .../cycle7_real_domain_shift/src/run_cycle7.py`.

## Question
Cycle 6: recon/latent features lose to spectrum-only as per-pixel
uncertainty on synthetic data; the residual's one unique behaviour is
aggregate reaction to corruption. Does the frozen diagnostic layer detect
domain shift on real farm spectra (dust day especially), and does
flag-weighted real adaptation change any real outcome vs uniform /
heuristic / spectrum-flag weighting?

## Design
Frozen cond architecture + cycle-6 error predictors (spectrum-only and
recon-latent) retrained identically (same split/seeds; test recon 0.0058
both seeds, exact cycle-5/6 replication). Part A: recon/latent/shadow/
haze/flag-share distributions on synthetic clean, synthetic stress
pooled, real farm-date spectra (47,272 rows, 96 dates, 490 farms;
dust 2020-09-02 = 490 rows; NDVI bare/dense), per-date median recon vs
median B2, per-farm dust CWC jump vs dust-date diagnostics. Part B:
adaptation from joint w_recon=0.05 encoder (cycle-4 arm), 15 epochs,
synthetic anchor (supervised + w 0.05, batch 1024) + real recon-only
(w 0.1 = Exp26 absolute dose, batch 512, latent prior 0.05), real
weights mean-normalised (matched dose): uniform / heuristic (Exp26:
dust 0.1, B2>0.12 0.3) / recon-flag / spectrum-flag (1/0.3/0.05 by CWC
sigma tertile, downweight never delete). Flags computed pre-adaptation
from the frozen layer.

**Geometry caveat (found this cycle):** real farm spectra carry no
sun/view geometry at all (`sun_zenith`/`sun_azimuth` 100% missing), so
the decoder ran with assumed tts=35, tto=4, psi=150 vs synthetic means
32.2/4.0/128.0. The encoder never sees geometry, so retrieval is
unaffected; recon/latents absorb the geometry error. Real recon levels
and per-date variation are partly geometry mismatch, not pure domain
shift. Haze conclusions are less exposed (dust signal is spectral), but
absolute real recon should not be over-read until geometry is recovered
from scene metadata.

## Results A — domain shift (seed means)
| condition | recon RMSE | median | haze | shadow | unc. share recon flag | unc. share spec flag |
|---|---|---|---|---|---|---|
| synth clean | 0.0058 | 0.0048 | 0.0142 | 0.966 | 0.349 | 0.332 |
| synth stress | 0.0085 | 0.0065 | 0.0217 | 0.966 | 0.379 | 0.333 |
| real non-dust | 0.0067 | 0.0054 | 0.0083 | 0.972 | 0.357 | 0.402 |
| real dust | 0.0068 | 0.0063 | **0.0329** | 0.962 | **0.754** | **0.716** |
| real bare | 0.0054 | 0.0048 | 0.0088 | 0.983 | 0.001 | 0.000 |
| real dense | 0.0081 | 0.0065 | 0.0051 | 0.964 | 0.691 | 0.945 |

- **The residual does not detect the dust day; the haze latent does.**
  Dust recon (0.0068) is barely above non-dust real (0.0067) and below
  synthetic stress (0.0085); per-date median recon ranks the dust date
  only 40th/22nd of 96 (seeds), and date-median recon correlates
  *negatively* with date-median B2 (Spearman −0.42/−0.35). The decoder
  absorbs dust into the haze latent by design: haze 0.033 on dust vs
  0.0083 non-dust (×4), date-level Spearman(haze, B2) = +0.67/+0.66.
  Domain-shift signal lives in the latent state, not the residual.
- Both flags react to dust (uncertain share 0.75 recon vs 0.72
  spectrum, from ~0.35/0.40 baseline) — the recon flag has no unique
  advantage; spectrum sigma flags the dust day nearly as strongly
  because dust spectra look dense/high-CWC. On real data overall the
  spectrum flag inflates more (uncertain 0.405 vs recon 0.361; synth
  clean 0.332 vs 0.349), a mild calibration-drift difference, not a
  detection win. Dense canopy is the hard regime for both (recon
  0.0081, uncertain 0.69/0.95); bare is trivially clean (0.0054,
  uncertain ≈0).
- Real recon is only +15% over synthetic clean (0.0067 vs 0.0058):
  the decomposed decoder is not wildly out of domain on farm-mean
  spectra — subject to the geometry caveat above and farm-mean
  smoothing (pixels will be harder).
- Per-farm dust jump (frozen encoder; mean jump 0.026/0.014 by seed —
  seed spread itself is a warning): sign correlations with dust-date
  diagnostics are inconsistent across seeds (recon −0.07/−0.16,
  sigma_recon +0.14/−0.14, sigma_spec +0.16/−0.00, haze +0.21/+0.06),
  but |jump| vs recon residual is consistent (+0.31/+0.25): the
  residual gauges how much a farm was perturbed, not the direction.

## Results B — flag-weighted adaptation (seed means)
| arm | synth CWC | synth CCC | synth Cab | stress CWC | real CWC | dust jump | bare CWC | real recon | mean \|ΔCWC\| |
|---|---|---|---|---|---|---|---|---|---|
| no_adapt | 0.1288 | 0.2643 | 9.583 | 0.1575 | 0.4561 | 0.0090 | 0.0120 | 0.0083 | 0 |
| adapt_uniform | 0.1288 | 0.2650 | 9.554 | 0.1579 | 0.4647 | 0.0126 | 0.0104 | 0.0060 | 0.0097 |
| adapt_heuristic | 0.1289 | 0.2649 | 9.552 | 0.1579 | 0.4651 | 0.0125 | 0.0112 | 0.0061 | 0.0097 |
| adapt_recon_flag | 0.1288 | 0.2649 | 9.551 | 0.1578 | 0.4637 | 0.0101 | 0.0098 | 0.0064 | 0.0089 |
| adapt_spec_flag | 0.1288 | 0.2649 | 9.549 | 0.1579 | 0.4636 | 0.0111 | 0.0097 | 0.0064 | 0.0088 |

- Adaptation at Exp26 dose is synthetic-safe (CWC unchanged, CCC
  +0.0006, Cab slightly better, stress CWC +0.0004) and moves real
  predictions up (mean CWC 0.456→0.464–0.465, mean |ΔCWC| ≈0.009)
  while real recon improves 0.0083→0.0060–0.0064. Whether the upward
  shift is correction or drift is unknowable without ground data; it
  moves *away* from PGML's real mean (0.417) and toward SL2P only
  because SL2P reads higher — SL2P is not truth.
- Guards split: bare anchor improves in all arms (0.0120→0.0097–0.0112,
  flag arms best), dust jump worsens in all arms (0.0090→0.0101–0.0126),
  farm rank vs SL2P dips slightly (0.9800→0.9791). Adaptation trades
  one guard against another; it is not a free win.
- **Weighting scheme barely matters, and recon-flag ≈ spectrum-flag.**
  Flag weighting (either) drifts ~8% less than uniform/heuristic
  (|ΔCWC| 0.0088–0.0089 vs 0.0097) and worsens the dust jump least
  (recon-flag 0.0101, spec-flag 0.0111, uniform/heuristic 0.0125–26).
  Heuristic ≈ uniform because dust is 1% of rows and B2>0.12 is rare.
  Real mean CWC differs by ≤0.0015 across all weighting schemes. The
  recon flag's small edge over spectrum flag on dust jump is within
  seed noise (2 seeds) and does not support a claim.

## Verdict
The frozen layer's real-data value is the **latent state as a
domain-shift diagnostic** (haze ×4 on dust, date ρ≈0.67 with B2), not
the residual (absorbed by latents; dust rank 22–40/96) and not the
recon flag (spectrum flag matches it on dust detection and on
adaptation weighting). Flag-weighted adaptation is a slightly gentler
drift, not a demonstrated correction; unweighted/heuristic adaptation
at this dose worsens the dust guard. Scientific value of the loop
narrows to: decomposed decoder with explicit nuisance latents +
architectural isolation (zero retrieval risk) + latent diagnostics.
That is a coherent, bounded contribution; per-pixel uncertainty and
real adaptation claims do not survive cycles 6–7.

Limits: farm-mean spectra, assumed geometry, 2 seeds, one dust date,
SL2P comparison-only, no field claim, Hajeb untouched, PGML D+nob11
stays main. Next (cycle 8): parameter identifiability / band-sensitivity
of the decomposed decoder + synthesis and paper ideas for the 08:00
report.
