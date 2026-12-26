# Experiment 19 — Prior-constrained PROSAIL inversion

Question: do documented sugarcane priors (distributions, not fixed constants)
improve LUT_top40 retrieval of canopy water (`CWC_green`, kg/m²) and canopy
chlorophyll (`CCC`, g/m²) over the broad-range Experiment 17/18 baseline,
and what happens when the priors are wrong?

Arms (same estimator, only training distribution differs):
- `A_broad`: 14 parameters uniform over broad ranges (Exp 17/18 baseline)
- `B_prior`: documented priors in `src/priors.py`; Cw/Cab are the free
  targets, all other parameters sampled from their prior distributions

Synthetic truth sets: prior-drawn, broad-drawn, prior-shifted
(LAI +30%, lidfa −15°, rsoil +30%, N +15%).
Real: farm-mean spectra, 490 farms × 96 Sentinel-2 dates (2020–2021),
plus pixel level on 2020-03-01 / 2020-08-28 / 2020-09-02 (dust day),
compared with existing SL2P farm means. SL2P is a model, not ground truth;
no Khuzestan field accuracy is claimed.

Run:
```bash
~/workspace/RS/Thesis/data/priors-env/bin/python src/run_exp19.py
~/workspace/RS/Thesis/data/priors-env/bin/python src/run_real.py
~/workspace/RS/Thesis/data/priors-env/bin/python src/make_figures.py
```
Prior data and provenance: `~/workspace/RS/Thesis/data/priors/README.md`.
Results and interpretation: `FINDING.md`.
