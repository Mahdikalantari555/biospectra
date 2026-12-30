# Cycle 4 (2026-12-30 03:05) — reconstruction gradient routing

Status: executed and reviewed (2 tests passed, incl. numeric gradient check
and stop-routing head isolation; interpreter
`~/workspace/RS/Thesis/data/priors-env/bin/python`, Python 3.12.3,
NumPy 2.5.5, pandas 3.1.2; total 1110 s, peak RSS 477 MB; timings may be
contaminated by parallel jobs). Figure
`figures/fig_cycle4_gradient_routing_fa.png` (checked). Synthetic only; no
field claim; Hajeb untouched; PGML D+nob11 remains the main architecture.
State file: `~/workspace/RS/Thesis/docs/closed-loop-hourly-2026-12-30-state-fa.md`.

## Question / critique of cycle 3

Cycle 3: decomposed reconstruction reached 0.0057 (k=2, latent prior 0.05,
w_recon=0.5) but CWC was +0.4% and Cab +0.9% worse than constraint-only,
with paired-bootstrap 90% CIs excluding zero for most metrics. Latent
supervision improved latent recovery without improving parameters, so the
remaining defect is how reconstruction gradient is routed/weighted, not
latent prediction quality. Cw was untouched in every arm.

## Design

Identical data/split/seeds/init/batch order/encoder/frozen pure surrogate
as cycle 3 (48k/6k/6k, 50 epochs, k=2, latent prior 0.05, 2 seeds/arm).
Only w_recon and gradient routing change:

| Arm | w_recon | Recon gradient to params | to fractions | to latents/shadow/haze |
|---|---|---|---|---|
| constraint_only | 0 | — | — | — |
| w0.05_full | 0.05 | yes | yes | yes |
| w0.15_full | 0.15 | yes | yes | yes |
| w0.5_full_ref | 0.5 | yes | yes | yes (cycle-3 replication anchor) |
| w0.5_stop_par | 0.5 | **no** | yes | yes |
| w0.5_stop_par_fr | 0.5 | **no** | **no** | yes |

Stop-gradient is applied at the raw-head level; the encoder trunk is still
shared, so stop arms also test trunk interference: if parameters still
degrade when both heads are stopped, the shared trunk is the leak and a
separate latent branch / two-stage training is required. If they match
constraint-only with reconstruction < 0.01, reconstruction becomes a
latent-only adapter (value: residual/uncertainty/real-data adaptation, not
parameter supervision).

Acceptance: reconstruction < 0.01 AND paired-bootstrap 90% CI for
CWC/CCC/Cab/LAI RMSE difference vs constraint-only not strictly positive
(lower bound <= 0). Gradient-component norms at initialization are logged
to explain the weight scale. Stress-spectra CWC/CCC as in cycle 3.

## Results (test, seed means)

| Arm | Recon | CWC | CCC | Cab | LAI | f_soil | stress CWC |
|---|---|---|---|---|---|---|---|
| constraint_only | 0.0271* | 0.1290 | 0.2649 | **9.563** | **0.885** | **0.0853** | 0.1582 |
| w0.05_full | 0.0080 | **0.1288** | **0.2643** | 9.583 | 0.887 | 0.0870 | 0.1575 |
| w0.15_full | 0.0065 | **0.1288** | 0.2647 | 9.594 | 0.894 | 0.0895 | 0.1573 |
| w0.5_full_ref | **0.0057** | 0.1294 | 0.2657 | 9.654 | 0.899 | 0.0898 | **0.1570** |
| w0.5_stop_par | 0.0061 | 0.1295 | 0.2658 | 9.643 | 0.888 | 0.0924 | 0.1580 |
| w0.5_stop_par_fr | 0.0065 | 0.1290 | 0.2653 | 9.660 | 0.893 | 0.0856 | 0.1587 |

*latent head untrained. Replication anchor holds: w0.5_full_ref matches
cycle-3 k2_prior0.05 (recon 0.0057, CWC 0.1294 vs 0.1295, Cab 9.654 vs
9.653). Train ~90-105 s/arm, inference 100k ~0.9-1.7 s (contaminated).

## Interpretation / what is not proved

- **Dose-response is monotone and explained by gradient scale.** At init,
  w_recon=0.5 recon gradient RMS on params is 94% of the supervised
  gradient (LAI 95%, Cab 45%, Cw 48%); at w=0.05 it is ~9%. Cab/LAI/f_soil
  degradation grows with w (Cab +0.21/+0.33/+0.96%, LAI +0.22/+0.93/+1.49%)
  while recon improves 0.0080/0.0065/0.0057. w_recon=0.5 was simply too
  strong relative to supervision; Exp26/cycle-3 inherited it unexamined.
- **Low dose flips the target sign.** w0.05: recon 0.0080 (<0.01), CWC
  -0.17% (bootstrap 90% CI [-0.00056,+0.00007], includes 0), CCC -0.25%
  (CI strictly negative), LAI +0.22% (CI includes 0) — but Cab +0.21%
  (CI [+0.004,+0.037], strictly positive). Strict acceptance (all four
  CIs not strictly positive) still fails, now on Cab alone and by 5x less
  than cycle 3. Target improvement is suggestive, not proved (2 seeds).
- **Stop-gradient at the heads does NOT isolate parameters — shared-trunk
  interference is real.** stop_par_fr (recon trains latents only) still
  degrades Cab +1.02% and LAI +0.91%, both CIs strictly positive, as much
  as full routing. stop_par protects LAI (+0.28%, CI includes 0) but
  fractions absorb the pull (f_soil +8.4%, worst arm) and CWC/CCC still
  degrade strictly. Head-level routing is the wrong lever; the trunk is
  the leak.
- **Stress robustness is bought by recon-to-params gradient.** Stress CWC
  improves with full-routing dose (-0.46/-0.60/-0.80%) and vanishes in
  stop arms (-0.13/+0.26%). Clean Cab cost vs stress CWC gain is the real
  trade-off to price, at low dose.
- Cw remains untouched in every arm (0.0068); shadow ~mean in stop arms
  (0.033-0.035), haze recovered everywhere closed (0.0074-0.0114).

## Next cycle (5)

Architectural isolation instead of head routing: (a) frozen
constraint-only encoder + separate latent network (spectrum -> latents,
recon-only training; parameters exact by construction, test recon<0.01);
(b) selective per-parameter routing at w=0.15 blocking Cab/Car/Cbrown
(visible trade-off) while allowing Cw/Cm/LAI/N; (c) finer low dose
w=0.02 full. Acceptance as cycle 4, plus stress-CWC retention for (b)/(c).
