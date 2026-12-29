# Experiment 21 — Realistic synthetic v3

Diagnose why the Exp20 synthetic distribution does not look like real
temporal sugarcane spectra, then build a phenology-correlated v3 training
distribution (stage-correlated LAI/Cab/Cw/Cm/Cbrown, wet/dry soil, trash,
row-gap soil fraction tied to LAI, shadow, haze/dust events, real per-date
geometry and S2A/S2B SRF) and validate spectral realism + retrieval guards
+ the real farm protocol against the current final LUT.

Run (geo env unavailable on this machine; priors-env used and recorded):

    ~/workspace/RS/Thesis/data/priors-env/bin/python \
      experiments/21_synthetic_v3/src/synthetic_v3.py

Outputs in `outputs/` (gitignored): `lut_v3.npz`, parameter table,
diagnosis/validation CSV+JSON. Persian figures in `figures/`.
No field accuracy claimed; SL2P is comparison only, never tuned to.
