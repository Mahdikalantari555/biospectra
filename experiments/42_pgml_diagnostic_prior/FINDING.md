# Exp42 — Diagnostic layer inside PGML + spectrum-or-prior test

Executed 2026-12-30, priors-env Python 3.12.3 / numpy 2.5.5 /
pandas 3.1.2 / sklearn 1.10.0 / prosail 2.0.5 (geo env unavailable on
this machine), seed 20261230, runtime 729 s, peak RSS 541 MB.
Command: `priors-env/bin/python experiments/42_pgml_diagnostic_prior/src/run_exp42.py`
(exit 0). No ground-accuracy claim; SL2P comparison only; Hajeb
untouched; no masking; candidates are phenology candidates only.

## Part A — diagnostic beside frozen PGML D+nob11

Cycle-5 architecturally-isolated decomposed decoder (2 seeds,
retrained identically) attached next to the frozen bundle.
**Frozen CWC/CCC/rhat/flag change by exactly 0.0** on all 47,272
real farm-date spectra. Diagnostic outputs (haze, shadow, latent
RMS, recon residual) are reported beside the three-level flag.

Discrimination AUC (diagnostic vs current flag rhat):

| pair | haze | latent RMS | recon | rhat (flag) |
|---|---|---|---|---|
| real dust vs other dates | **0.952** | 0.535 | 0.624 | 0.763 |
| rice-like candidate vs farm (Aug) | 0.603 | **0.942** | 0.881 | 0.668 |
| winter-cereal candidate vs farm (Apr) | 0.160 | 0.742 | 0.771 | **0.867** |
| bare candidate vs farm (Aug) | 0.402 | 0.820 | 0.811 | 0.154 |
| synthetic wet vs dry soil | 0.511 | 0.551 | 0.474 | 0.496 |
| real bare vs dense | 0.783 | 0.625 | 0.256 | 0.000 |

Verdict: **not redundant, but selective.** Haze latent separates the
real dust day far better than the flag (0.952 vs 0.763; flag already
marks 70.0% of dust rows uncertain vs 24.4% other dates) and latent
RMS separates rice-like/bare candidates from farm spectra where the
flag is weak or inverted. It does **not** separate wet from dry soil
(all ≈0.5 — neither does the flag) and does not beat the flag on
winter-cereal candidates. So the diagnostic adds *type* of domain
shift (dust vs out-of-domain surface), not a better generic flag.
Bare real spectra keep CWC median 0.009 and flag-good 99.98%.

## Part B — where does the model read the spectrum, where guess prior?

Fresh v3.1 synthetic 12k; parameter columns permuted independently
before PROSAIL simulation (marginals exact, joint correlations
broken). Frozen PGML RMSE baseline → permute-all:

- CWC 0.1315 → 0.1363 (+3.6%), CCC 0.2720 → 0.2789 (+2.5%):
  **canopy targets are read from the spectrum**, not prior guessing.
  Skill vs prior-only mean: ~70% both.
- LAI_eff 0.4818 → 0.5320 (+10.4%), Cw 0.0067 → 0.0072 (+7.6%).
- **Cab 9.45 → 11.83 (+25.2%)**: leaf chlorophyll leans hard on prior
  correlation. Permuting LAI alone or Cab alone each reproduces the
  full damage (11.92 / 11.88) — it is the LAI–Cab stage coupling.
  CCC survives because Cab×LAI product is spectrally constrained
  even when the split is prior-driven.
- Cm (encoder) 0.0029 → 0.0034 = prior-only level; N skill only 4%
  and unchanged by permutation; lidfa 6.63 → 7.63, skill 17%.
  These are prior guesses, consistent with cycle-8 posterior SD
  (Cm/N/lidfa ≈ prior) and nuisance-absorption residuals.
- Flag does not notice prior breaking: uncertain share 21.3% →
  20.8%, rhat median unchanged. Prior-shift is invisible to the
  current uncertainty layer — a genuine gap the diagnostic also
  does not close (haze/recon medians unchanged).
- Retrain check (sklearn MLP, 30k): trained on permute-all and
  tested on permute-all recovers CWC 0.1303 / CCC 0.2642, at or
  better than baseline-trained on baseline (0.1307 / 0.2695). The
  spectrum carries the canopy information; the frozen model's small
  permute-all loss is prior leaning, not missing signal.

Caveat: saved `LAI_enc_rmse` compares raw encoder LAI to effective
(LAI×f_green) truth and is invalid — excluded; script fixed to
`LAI_raw_enc_rmse` for reruns. PGML LAI is effective and valid.

## Publishability

Plain identifiability budget is already published (Arp 2026;
Zurita-Milla 2015; de Sá 2021; Verhoef 2007/Laurent 2011 SVD;
Combal 2000/2002). The defensible angle remains: nuisance-marginalised
identifiability + prior-breaking on a real phenology row canopy,
showing (i) canopy products are spectrum-read while leaf Cab split
is prior-driven, (ii) uncertainty flag is blind to prior shift,
(iii) diagnostic latents type the domain shift the flag only scores.
Needs direct GSA/SVD comparison on same states and phenology-resolved
analysis before submission; as-is it is a strong section of the
diagnostic-layer paper, not yet a standalone paper.

Figure: `figures/fig1-fa-diagnostic-prior.png` (visually checked).
Outputs: `outputs/summary.json`, `diagnostic_conditions.csv`,
`diagnostic_auc.csv`, `prior_breaking.csv`.
