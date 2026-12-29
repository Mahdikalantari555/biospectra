# Exp26 — Closed-loop physics-guided prototype + CPU feasibility

Status: executed 2026-12-28 (prototype subset). Synthetic accuracy only;
real protocol comparison-only, SL2P is not truth, no field claim.

## Question
Is the closed-loop architecture (encoder spectrum→bounded physical state,
CWC=10·Cw·LAI·f_green and CCC=0.01·Cab·LAI·f_green derived analytically,
differentiable PROSAIL surrogate state+geometry→spectrum, synthetic
supervision + reconstruction + weak prior + self-supervised reconstruction
on unlabeled real farm spectra with synthetic anchor and dust downweighting)
CPU-feasible, and does reconstruction/real consistency help CWC/CCC or just
produce wrong parameters with good spectra?

## Design
- Data: Exp25 `lut_v31.npz` (60k) + parameters; split 6k test / 6k val /
  48k train pool; encoder prototype trained on 30k subset, surrogate on 48k.
- State: Cw, Cab, LAI, Cbrown, Cm, N, lidfa, rsoil (bounded sigmoid) +
  softmax fractions green/soil/residue. Effective nuisance params justified:
  N (NIR brightness), lidfa (row/leaf-angle), rsoil (soil brightness),
  Cbrown/Cm (senescence/dry matter). Surrogate input = state + f_soil,
  f_residue, geometry (tts, tto, psi). Missing nuisance (Car, hspot, psoil,
  shadow, haze, dust) is the surrogate noise floor.
- NumPy manual backprop (torch/jax absent in priors-env; not installed —
  a parallel stream was installing torch, not needed for feasibility).
  Encoder 11,403 params (18→128→64→11), surrogate 19,594 (13→128→128→10).
- Arms: constraint_only (no recon), closed_synth, closed_real
  (+47,272 real farm-date spectra, dust date weight 0.1, B2>0.12 weight 0.3,
  real recon weight 0.2×, grad clip 5.0 — unclipped first run diverged to
  NaN, documented), closed_noprior.
- Command: `OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
  priors-env/bin/python experiments/26_closed_loop/src/closed_loop.py`
  (thread cap essential: uncapped BLAS under parallel-stream load made the
  first attempt >12 min for the surrogate alone). Seed 20261230.
  Env: Python 3.12.3, numpy 2.5.5, pandas 3.1.2. Tests 3 passed
  (derived targets, bounds/fractions, gradient check).

## CPU timing (measured, this machine, 4 CPUs shared with parallel streams)
| stage | measured | epoch median | extrapolation |
|---|---|---|---|
| surrogate 35 ep × 48k | 13.0 s | 0.39 s | 60k×50 ep ≈ 0.3 min |
| constraint_only 30 ep × 30k | 7.9 s | 0.28 s | — |
| closed_synth | 21.7 s | 0.70 s | — |
| closed_real (+real batches) | 72.8 s | 2.41 s | full 48k ≈ 1.9 min |
| closed_noprior | 49.4 s | 1.70 s | — |
| inference encoder 100k spectra | 0.39 s | — | 26.8M px ≈ 1.7 min |
| inference encoder+surrogate 100k | 0.81 s | — | 26.8M px ≈ 3.6 min |

Peak RSS 553 MB. Whole experiment 182 s. Ensemble of 6 + full data +
hyperparameter sweep ×20 stays well under an hour on CPU. **Feasible —
compute is not the bottleneck; surrogate fidelity is.**

## Scientific results (held-out synthetic 6k, CWC/CCC RMSE)
| arm | clean | stress mean | recon RMSE |
|---|---|---|---|
| constraint_only | 0.142 / 0.274 | 0.168 / 0.333 | 0.027 |
| closed_synth | 0.140 / 0.279 | 0.163 / 0.339 | 0.015 |
| closed_real | 0.140 / 0.280 | 0.163 / 0.338 | 0.014 |
| closed_noprior | 0.138 / 0.275 | 0.162 / 0.335 | 0.014 |
| Exp25 PGML ens (full 48k, reference) | 0.142 / 0.289 | 0.170 / 0.344 | — |

- Reconstruction helps CWC slightly (clean −0.002, stress −0.005) and hurts
  CCC slightly (+0.005 clean). Real self-supervision adds nothing on
  synthetic; it shifts real means down (CWC 0.468→0.429, toward PGML 0.417),
  bare anchor 0.005→0.003, dust jump 0.015→0.021, rank unchanged 0.981/0.995.
  Whether that shift is correction or drift cannot be known without ground
  data. No-prior is best synthetic but worst dust jump (+0.051): prior buys
  real-world restraint, not synthetic score.
- **Wrong params, good spectra — confirmed.** Surrogate at the TRUE state
  reconstructs with RMSE 0.0267 (missing-nuisance floor), but the encoder's
  predicted state reconstructs at 0.0145: it exploits surrogate error.
  Parameter RMSEs worsen under closed loop (Cab 10.2→12.2, LAI 0.93→1.03,
  f_soil 0.092→0.151) while derived CWC improves. Reconstruction loss alone
  does not identify the physical state; supervision + prior anchor it.
- Surrogate per-band RMSE 0.023–0.034 — too coarse vs spectral signal;
  improving it (full nuisance state incl. Car/hspot/psoil/shadow/haze,
  bigger net, more epochs — all cheap) is the highest-value next step
  before trusting real-data adaptation.

## Verdict
CPU-feasible easily (minutes, <0.6 GB). Scientifically promising but not
yet superior: closed loop ≈ constraint-only on CWC/CCC at prototype scale,
real adaptation unproven. Lighter variant if needed: constraint-only encoder
(8 s) already captures most of the gain; add recon only with a better
surrogate. Recommended full plan: (1) full-nuisance surrogate, target spec
RMSE <0.01; (2) full 48k + ensemble 6 closed_real vs PGML same protocol;
(3) uncertainty from ensemble + LUT neighbour layer as before; (4) only
then judge real-adaptation shift with seasonal/bare/dust guards.
