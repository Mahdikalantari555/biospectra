# Experiment 22 — Physics-guided MLP hybrid

Question: can MLP (tuned spectra-only, or hybrid with vegetation indices
+ leakage-free LUT neighbour features + seed ensemble) honestly beat
the Exp20 LUT_top40? See `FINDING.md` for design and verdict.

Run (priors-env python):
1. `src/mlp_hybrid.py` — selection, ablation, final ensembles,
   synthetic clean/stress + real farm protocol; outputs in `outputs/`.
2. `src/spectra_idx_ensemble.py` — validation-selected spectra+indices ensemble.
3. `src/make_figures.py` — Persian figures in `figures/`.
3. `tests/test_mlp_hybrid.py` — unit tests.

No field accuracy claimed; SL2P is comparison-only, not truth.
