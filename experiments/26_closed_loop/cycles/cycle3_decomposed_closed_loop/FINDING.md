# Cycle 3 (2026-12-30 02:05) — full decomposed closed loop

Status: executed and reviewed (2 tests passed, incl. numeric gradient check;
interpreter `~/workspace/RS/Thesis/data/priors-env/bin/python`, Python
3.12.3, NumPy 2.5.5, pandas 3.1.2; total 1150 s, peak RSS 452 MB; timings
contaminated by parallel jobs). Figure
`figures/fig_cycle3_decomposed_loop_fa.png` (checked). Synthetic only; no field claim; Hajeb
untouched; PGML D+nob11 remains the main architecture. State file:
`~/workspace/RS/Thesis/docs/closed-loop-hourly-2026-12-30-state-fa.md`.

## Question

Cycle 2: pure-canopy surrogate 0.0021, oracle decomposed reconstruction
0.0090 (k=1/endmember) / 0.0048 (k=2), shadow/haze latents mandatory.
Unproved: an encoder can predict the latents well enough, and latent freedom
does not absorb canopy signal (wrong-parameter failure migrating into the
latents). Prior strength on latents is the control knob.

## Design

Cycle-2 redrawn observation (recorded draws), same split seed 20261230
(48k/6k/6k). Encoder spectrum -> 11 bounded PROSAIL params + 4 fractions +
latents (k PCA coefficients per endmember soil/trash/stem + shadow + haze).
Decoder: frozen pure-canopy surrogate (256x2, 80 ep) + analytic linear
mixing. Latents unsupervised (reconstruction + prior only) except one
diagnostic latent-supervised arm. w_recon=0.5, recon scale 0.02 (as Exp26),
50 epochs, batch 1024, 2 seeds/arm, same init/batch order per seed.
Arms: constraint_only; k1 prior0.05; k2 prior 0 / 0.05 / 0.5;
k2 prior0.05 + latent supervision (diagnostic).
Acceptance (from cycle 2): reconstruction < 0.01 without parameter error
worse than constraint-only. Judged jointly on parameter RMSE, CWC/CCC,
reconstruction, latent recovery/magnitude, spectral-stress mean, with paired
bootstrap CIs vs constraint-only.

## Results (test, seed means)

| Arm | Recon | CWC | CCC | Cab | Cw | LAI | lat RMS | stress CWC/CCC |
|---|---|---|---|---|---|---|---|---|
| constraint_only | 0.0271* | **0.1290** | **0.2647** | **9.571** | 0.0068 | **0.885** | 0.01 | 0.1583/0.3231 |
| k1 prior0.05 | 0.0068 | 0.1308 | 0.2666 | 9.787 | 0.0068 | 0.907 | 0.45 | 0.1577/0.3239 |
| k2 prior0 | **0.0054** | 0.1291 | 0.2660 | 9.644 | 0.0068 | 0.894 | 2.17 | 0.1580/0.3230 |
| k2 prior0.05 | 0.0057 | 0.1295 | 0.2657 | 9.653 | 0.0068 | 0.899 | 0.43 | **0.1570/0.3227** |
| k2 prior0.5 | 0.0071 | 0.1303 | 0.2670 | 9.769 | 0.0068 | 0.939 | 0.21 | 0.1576/0.3241 |
| k2 prior0.05 + lat-sup (diagnostic) | 0.0056 | 0.1297 | 0.2661 | 9.645 | 0.0068 | 0.894 | 0.52 | 0.1575/0.3225 |

*constraint-only latent head untrained; its recon is not a trained quantity.
Surrogate retrained identically to cycle 2: test 0.0021. Train ~90 s/arm
(50 ep, 48k), constraint 62 s; inference 100k ~1.0-1.7 s (contaminated).

## Interpretation / what is not proved

- Reconstruction < 0.01 in every closed arm, close to oracle (k2 prior0
  0.0054 vs oracle 0.0048; k1 0.0068 even beats k1 oracle 0.0090 because
  latents/params jointly compensate). The encoder CAN predict latents well
  enough for reconstruction: haze RMSE 0.0076 (prior sd 0.018), soil PC1/PC2
  standardized RMSE 0.81/0.88 at prior0.05; shadow barely beats its mean
  (0.0317 vs sd 0.033), as cycle-2 observability predicted.
- Strict acceptance FAILS: parameter/target error is slightly worse than
  constraint-only in every closed arm, and paired bootstrap 90% CIs exclude
  zero for most (k2 prior0.05: CWC +0.0005 [0.0001,0.0009], CCC +0.0010,
  Cab +0.082, LAI +0.014). But magnitude collapsed vs Exp26: Cab degradation
  +19% there, +0.9% here; CWC +0.4%. Decomposition fixed surrogate
  exploitation; a small recon-gradient pull on Cab/LAI/Cbrown remains.
  Cw is untouched (0.0068 all arms) — SWIR water signal is protected; the
  visible/NIR Cab-LAI trade-off absorbs the pull.
- Latent absorption is real without prior: lat RMS 2.17 (prior scale 1),
  latent standardized RMSE 2.36, shadow RMSE 0.063 (worse than prior mean) —
  yet parameters degrade least. Prior0.5 over-shrinks (RMS 0.21) and forces
  error into fractions/LAI (f_soil 0.116 vs 0.085, LAI +6.1%). Prior0.05 is
  the balanced point (RMS 0.43).
- Latent supervision improves latent recovery (std RMSE 0.95->0.91, soil PC2
  0.88->0.68, haze 0.0076->0.0046) but does NOT improve parameters. So latent
  prediction quality is not the bottleneck; the reconstruction gradient
  routing/weight is.
- Small robustness hint: stress CWC slightly better closed (0.1570 vs
  0.1583) despite clean worse. Not yet a claim.
- Next cycle: gradient-routing ablation — w_recon sweep (0.05/0.15),
  stop-gradient to physical params (recon trains latents+fractions only),
  stop-gradient to params+fractions (latents only). Acceptance: recon < 0.01
  with parameter diff CI including <= 0.
