# Experiment 29 — Input guard + edge-aware uncertainty (wave 2)

A) PGML v3.2-lite replicated (Exp27 protocol) vs B) same + deterministic
input guard (`src/guard.py`: per-band domain clipping, single-band spike
repair from spectral neighbours, index denominator floor + index clipping)
applied at training-feature level and inference, vs C) edge-aware
uncertainty recalibration on a disjoint 4,000-spectrum calibration split
(clean + Exp27 corruption scenarios, equal scenario weight; flag
thresholds 0.12/0.18 unchanged). Extra stronger spike scenarios on test
check boundedness. Reuses Exp27 `edge_suite`/`edge_augment_copies` by import.

Run:
`~/workspace/RS/Thesis/data/priors-env/bin/python experiments/robustness/29_input_guard_uncertainty/src/run_exp29.py`
Tests:
`~/workspace/RS/Thesis/data/priors-env/bin/python -m pytest experiments/robustness/29_input_guard_uncertainty/tests -q`

Synthetic edge proxies only; no field accuracy claim; no pixel masking;
SL2P not used; Hajeb/Landsat untouched.
