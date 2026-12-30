# Cycle 1 — Surrogate state completeness and the 0.0267 floor

Status: executed 2026-12-30 (see outputs/summary.json for exact numbers).
Synthetic v3.1 only; no field-accuracy claim; PGML D+nob11 remains main.

## Question
Exp26's surrogate reconstructed held-out synthetic spectra at RMSE 0.0267
from the true state, while the encoder's (wrong) state reconstructed at
0.0145 — the encoder exploits surrogate error. Is the 0.0267 floor because
the surrogate input omitted recorded state (Car, hspot, psoil, separate
trash/stem fractions, platform), or because the v3.1 observation model draws
soil/trash/stem endmember spectra, wet-soil, shadow, haze amplitude and
noise per sample without recording them in `lut_v31_parameters.csv`?
Acceptance target from the overnight directive: spectral RMSE < 0.01.

## Design
Same split as Exp26 (seed 20261230; 6k test / 6k val / 48k train), NumPy MLP
manual backprop, priors-env Python 3.12.3 / numpy 2.5.5 / pandas 3.1.2.
Arms: old13_128_35 (Exp26 inputs/architecture), full_128_35 (all recorded
PROSAIL params + separate fractions + dust/platform), full_256_80 (bigger,
cosine LR), fullctx_256_80 (+ month/stage context, proxy-leakage check).
Analytic lower bound for the unrecorded-endmember floor from the real
soil/trash pools of `synthetic_v31.observe31`: per-band
sqrt(E[f_soil^2]Var(soil) + E[f_trash^2]Var(trash) + E[f_stem^2]Var(stem)).
Command:
`OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2 ~/workspace/RS/Thesis/data/priors-env/bin/python experiments/26_closed_loop/cycles/cycle1_surrogate_state/src/run_cycle1.py`
Tests: `pytest tests -q` (2 passed).

## Results (held-out synthetic test, 6k)
| arm | test spectral RMSE | note |
|---|---|---|
| old13_128_35 | 0.0267 | exact replication of Exp26 floor |
| full_128_35 | **0.0244** | full recorded state, −8.6% |
| full_256_80 | 0.0259 | val min 0.0246 @ep20, then rises: fits unrecorded noise |
| fullctx_256_80 | 0.0266 | month/stage context adds nothing |
| analytic endmember floor | 0.0209 | lower bound, soil identity alone 0.0203 |

- Gains concentrate in visible bands (B2 0.0229→0.0157, dust subset
  0.0508→0.0289); SWIR is unchanged (B11 0.0301→0.0296, B12 0.0337→0.0336).
- Residual scales with soil fraction (full_128): f_soil<0.1 → 0.0117,
  0.1–0.3 → 0.0148, 0.3–0.5 → 0.0224, >0.5 → 0.0363. Soil endmember
  identity is the dominant unknown; even near-closed canopy stays >0.01.
- Bigger/longer nets overfit the unrecorded draws (val RMSE rises after
  epoch ~20 in both 256-wide arms). Capacity is not the bottleneck.
- Timing in this run is contaminated by parallel jobs on the shared
  4-CPU machine (load ~5.7); train seconds are not comparable to Exp26.
  Inference 100k spectra: 0.77 s (full_128) vs 0.79 s (old13).

## Interpretation
The <0.01 target is **impossible for a recorded-state → mixed-spectrum
surrogate** on v3.1: unrecorded endmember draws alone impose ≈0.021, and
wet-soil redraw, shadow, haze amplitude and noise explain the rest of the
0.0244. This is a formulation error, not a capacity error. The decoder must
be decomposed: pure-canopy PROSAIL surrogate (deterministic in the full
parameter state) + analytic linear mixing whose endmember latent variables
(soil/trash/stem PCA coefficients, wet factor, shadow, haze) are predicted
by the encoder from the spectrum itself, where they are observable, under
priors. Only then is recon <0.01 a meaningful acceptance test, and only
then is the reconstruction gradient w.r.t. Cw/Cab/LAI uncontaminated by
soil identity. This local observation-model decoder is also the candidate
scientific distinction from Zérah et al. 2024 (pure PROSAIL decoder,
uniform prior, no row-mixing endmembers) — to be proven by ablation, not
claimed yet.

## Next (cycle 2)
Simulate pure PROSAIL spectra for the existing parameter rows, train the
pure surrogate (acceptance <0.01), and measure oracle-latent mixing
reconstruction vs latent dimension (true state/fractions, PCA endmember
latents fitted per sample) to bound what the decomposed decoder can reach.
