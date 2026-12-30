# Cycle 6 — Uncertainty layer on the frozen architecture (2026-12-30 05:05)

Status: executed and reviewed. 2 seeds, 376 s total, peak RSS 518 MB,
interpreter `~/workspace/RS/Thesis/data/priors-env/bin/python`
(Python 3.12.3, NumPy 2.5.5, pandas 3.1.2; same interpreter as cycles 1–5).
Tests: 3 passed (Spearman/calibration scale, flag assigns every pixel —
no masking, feature shapes/residual identity). Figure checked visually:
`figures/fig_cycle6_uncertainty_layer_fa.png`.

## Question
Cycle 5: frozen constraint encoder + conditional latent net reconstructs
0.0058 with parameters exactly unchanged; the loop became a diagnostic
layer. Does per-pixel reconstruction residual / latent magnitude / haze
predict CWC/CCC retrieval error on held-out synthetic clean + spectral
stress, well enough for calibrated expected-RMSE and a 3-level flag
(no masking), and does it beat a spectrum-only error predictor?

## Design
Same data/split/seeds/init as cycles 3–5 (48k/6k/6k); frozen cond arm
retrained identically (test recon 0.0058, CWC 0.1290, CCC 0.2649 — exact
cycle-5 replication). Error predictors (MLP 48×48 → log err² for CWC/CCC)
fit only on the clean 6k validation split with 2-fold cross-fitting;
cross-fitted predictions calibrate the sigma scale (RMS matching) and flag
tertile thresholds; fold-averaged models predict the 6k test split clean
and under the same 8 stress corruptions (seed+4), so stress is OOD for
the predictor. Feature sets: spectrum_only (10 bands + indices, 18),
recon_latent (log recon RMSE, log max/band-group residuals, latent norms,
shadow, haze; 12), combined (30).

## Results (seed means, test 6k clean; stress = 8 corruptions pooled)

| arm | Spearman CWC clean/stress | Spearman CCC clean/stress | cov90 CWC clean/stress | cov90 CCC clean/stress | flag RMSE CWC clean (good/caution/uncertain) | flag RMSE CWC stress |
|---|---|---|---|---|---|---|
| spectrum_only | **0.665 / 0.637** | **0.688 / 0.650** | **0.899 / 0.810** | **0.895 / 0.794** | 0.033 / 0.100 / 0.198 (×6.0) | 0.055 / 0.139 / 0.237 (×4.3) |
| recon_latent | 0.462 / 0.420 | 0.585 / 0.518 | 0.859 / 0.816 | 0.846 / 0.785 | 0.061 / 0.128 / 0.170 (×2.8) | 0.086 / 0.156 / 0.203 (×2.4) |
| combined | 0.652 / 0.617 | 0.671 / 0.628 | 0.873 / 0.789 | 0.870 / 0.775 | 0.034 / 0.099 / 0.195 (×5.7) | 0.055 / 0.140 / 0.232 (×4.2) |

- **Acceptance fails for the recon layer as an uncertainty source:**
  recon/latent features predict error (Spearman 0.42–0.58, flag separation
  ×2.4–3.7, real and monotone) but are clearly worse than the spectrum
  alone (0.64–0.69, ×4.3–6.3), and combined is slightly *worse* than
  spectrum-only in Spearman and coverage in every case, both seeds —
  recon features add no
  incremental per-pixel error information beyond the spectrum, clean or
  under stress. CCC flag RMSE clean: spectrum 0.063/0.221/0.396 (×6.3)
  vs recon 0.100/0.250/0.364 (×3.7).
- Raw signals are weak: per-pixel recon RMSE alone Spearman vs |err|
  0.11/0.17 (CWC/CCC clean), 0.14/0.18 stress; latent RMS ≈ 0 to −0.13;
  haze −0.06/−0.16 (negative); strongest single is shadow (−0.28/−0.38
  clean), which is a state proxy, not a residual. The recon MLP's 0.46/0.58
  is mostly shadow + band-group residuals, not the headline residual.
- Calibration: spectrum-only clean coverage is essentially exact
  (0.899/0.895 for nominal 0.90); recon undercovers even clean
  (0.859/0.846 — sigma spread too narrow after RMS scaling, scale ≈2.0).
  Under stress all arms undercover (0.78–0.82): predictors trained clean
  do not widen enough. Recon sigma does respond to corruption (mean sigma
  CWC +10% under stress, uncertain share 0.34→0.38; spectrum sigma flat,
  share flat) and recon RMSE itself jumps per corruption (clean 0.0058 →
  gain0.06 0.0136, noise0.01 0.0099, haze0.1 0.0074) — it detects that
  corruption is present, just not which pixels' retrieval suffers.
- Fixed PGML-style CWC thresholds (0.12/0.18) on recon sigma: clean shares
  0.62/0.27/0.12 with RMSE 0.098/0.161/0.182; stress 0.59/0.26/0.15 with
  0.127/0.189/0.219. Compare PGML uncertainty (Exp25): coverage
  90.5%/90.3% clean/stress, flag RMSE 0.059/0.148/0.213 clean — the
  frozen-loop recon flag is not competitive with the existing layer.
- No masking anywhere: flag shares sum to 1 in every condition (tested).

## Interpretation / limits
Synthetic only (redrawn observation); no field claim; Hajeb untouched;
PGML D+nob11 stays main. The frozen loop's diagnostic signal does not earn
its place as a per-pixel uncertainty layer on synthetic data: whatever the
residual knows about error, the spectrum already knows better, because
error magnitude is largely a function of canopy state, which the spectrum
encodes directly. The one thing recon does that spectrum sigma does not
is react to corruption/domain shift in aggregate. Its remaining
scientific value is therefore domain-shift detection on real spectra —
where a spectrum-only error predictor calibrated on synthetic data can
fail silently — not synthetic uncertainty. Stress coverage failure is
partly by design (clean-only predictor training); PGML's layer, trained
with stress, covers 90.3% under stress, so that gap is closable and is
not evidence for recon features.

Next (cycle 7): real-spectra domain-shift test of the frozen layer —
recon residual/latent/flag distributions on real farm spectra vs
synthetic clean/stress, dust-day behaviour, and whether recon-flag
weighting changes any real-data conclusion vs spectrum-only sigma
(weighted adaptation with flag). If recon does not separate real shift
either, the loop's value is closed and cycle 8 writes that up.
