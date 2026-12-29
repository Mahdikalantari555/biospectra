# Experiment 30 — Multi-crop synthetic augmentation (wave 2)

Proxies (not PROSAIL physics, not crop truth) for flooded background,
cereal senescence and wet saturated soil on top of v3.1 spectra.
PGML v3.2-lite (Exp27, 35% edge copies) vs v3.3-multicrop (same total
augmentation budget: 17.5% edge + 17.5% multi-crop copies), 4-seed
ensembles. Synthetic held-out proxy scenarios + Exp28 real candidate
protocol (phenology candidate classes only, no crop labels; values not
quotable as rice/wheat CWC). No field accuracy claim, no masking,
Hajeb/Landsat untouched.

Run: `~/workspace/RS/Thesis/data/priors-env/bin/python experiments/robustness/30_multicrop_synthetic/src/multicrop.py`
Tests: `~/workspace/RS/Thesis/data/priors-env/bin/python -m pytest experiments/robustness/30_multicrop_synthetic/tests -q`
See FINDING.md for design, acceptance criteria and results.
