# Experiment 20 — Domain-gap repair

See FINDING.md. Run order (priors-env python):
1. `src/cache_farm_spectra.py` — farm-mean spectra, 96 dates
2. `src/distance_variants.py`, `src/pixel_key_dates.py` — diagnostics
3. `src/train_variants.py` — v2 / SL2P-like / domain-randomized LUTs
4. `src/ablation.py` — mixing/shadow/haze ablation, ExtraTrees/MLP
5. `src/final_model.py` — final model, abstention, closure
6. `src/make_figures.py` — Persian figures
7. `src/pixel_run_96.py` — pixel-level final model, all 96 dates
8. `src/pixel_uncertainty.py` — calibrated three-level flag + neighbour intervals, sample dates, no masking
Outputs are gitignored; figures are committed.
