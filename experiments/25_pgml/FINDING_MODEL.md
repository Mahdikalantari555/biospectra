# Exp25 stream 2 — PGML model (physics-guided machine learning)

Status: executed 2026-12-28 on synthetic v3 (`lut_v3.npz`, 50k).
Command: `~/workspace/RS/Thesis/data/priors-env/bin/python experiments/25_pgml/src/model_pgml.py`
Env: priors-env Python 3.12.3, numpy 2.5.5, pandas 3.1.2, sklearn 1.10.0
(geo unavailable on this machine). Runtime 1331.9 s under shared CPU load.
Tests: `pytest experiments/25_pgml/tests/test_pgml.py -q` → 6 passed.
Split seed 20261227: train 35k / val 7.5k / locked test 7.5k (same as
Exp22 v3 integration). Tuning on validation only; locked test once.
No field-accuracy claim; SL2P comparison-only. Hajeb/Landsat untouched.

## Design — where physics enters
1. PROSAIL synthetic training distribution (phenology-correlated v3).
2. Auxiliary physical targets: leaf Cw, Cab, LAI_eff (= LAI × green
   fraction) and soil fraction f_soil (from v3 parameters CSV), weight 0.3.
3. Physics-consistency penalty on the exact label identities
   CWC = 10·Cw·LAI_eff, CCC = 0.01·Cab·LAI_eff (weight 0.1), plus
   physical-range penalties (weight 0.1), plus a validation-chosen 0.25
   blend toward the analytically derived CWC/CCC.
4. Spectral indices (NDVI/NDRE/CIrededge/NDMI/NDWI/MSI/GVMI/red-edge slope).
5. Observation augmentation (noise, per-band gain, haze/dust kept as
   vaccine, tilt, brightness), strength 0.5.
6. 8-seed ensemble. LUT features are not inputs (Exp22: they hurt);
   LUT remains the uncertainty layer (stream 3).
Best config: hidden (192,96), alpha 0.03, lr 0.0015, idx features,
w_aux 0.3, w_cons 0.1, w_range 0.1, aug 0.5, std targets, v3 only,
blend 0.25. Reusable on v3.1:
`python model_pgml.py --dataset .../lut_v31.npz --params .../lut_v31_parameters.csv --tag model_v31`
(full ladder+tuning rerun; ~22 min under shared load).

## Locked-test results (synthetic v3, RMSE)
| model | CWC clean | CCC clean | CWC stress | CCC stress |
|---|---|---|---|---|
| **PGML ensemble (8)** | 0.142 | 0.289 | **0.174** | **0.350** |
| PGML single | 0.143 | 0.292 | 0.175 | 0.353 |
| Exp22-style MLP ens (6) | **0.140** | 0.289 | 0.178 | 0.362 |
| LUT_top40 | 0.161 | 0.310 | 0.190 | 0.368 |
| ExtraTrees | 0.155 | 0.329 | 0.181 | 0.394 |
| Heuristic v1 index ridge | 0.176 | 0.333 | 0.202 | 0.412 |

PGML is best under spectral stress (−2.3% CWC, −3.1% CCC vs Exp22-style)
and ties CCC clean, but is 1.3% worse on clean CWC. Honest claim:
best stress-robust retrieval; clean-synthetic parity, not superiority.
Ensemble helps both PGML and baseline. MAE/bias in
`outputs/model_synthetic.csv` (PGML CWC MAE 0.094, bias −0.009).

## Real farm protocol (490 farms × 96 dates, SL2P comparison-only)
PGML: mean CWC 0.417, CCC 0.734, farm rank vs SL2P 0.977/0.992,
seasonal r 0.985, bare anchor 0.014, dense 0.873, dust jump +0.030.
Exp22-style: 0.416, 0.727, 0.977/0.991, 0.986, 0.011, 0.884, +0.013.
LUT: 0.443, rank 0.972/0.988, bare 0.016, dust jump +0.101.
PGML and Exp22-style are indistinguishable on real protocol except a
slightly larger dust jump for PGML; both far calmer than LUT on dust.

## Ablation verdict (validation, score = clean+stress CWC/CCC)
- Indices help (2.225 → 2.206); extended log-ratio features hurt (2.227).
- Aux physical targets help (→ 2.196) and make the derived
  CWC = 10·Cw·LAI_eff nearly as accurate as the direct head
  (val RMSE 0.149 vs 0.145; without aux heads derived is 0.284).
- Consistency and range penalties: neutral on score (2.198/2.199) at
  weight 0.1; kept for physical coherence/derived-head quality, not
  claimed as accuracy gains. w_cons 1.0 scored 2.167 in tuning.
- Augmentation is the biggest stress win: weak (0.5) best overall
  (2.169); strong (1.5) and log-target hurt clean accuracy.
- Mixing v2 data (weight 0.5/1.0) improves stress slightly but hurts
  clean v3 accuracy; not selected.
- Architecture (128,64)/(256,128)/(192,96,48) all worse than (192,96);
  alpha 0.1 and lr 0.0015 tied best in coordinate tuning (2.165);
  winner combinations were not recombined (a validation combo check was
  started but killed under shared-CPU load before completion).

## Limitations
Synthetic-only accuracy; v3 distribution still imperfect (summer NIR);
single-seed validation differences ~0.001–0.005 score are within seed
noise; coordinate tuning did not recombine all winners; ensemble spread
(median sd 0.018 kg/m²) understates true uncertainty — use stream-3
LUT-neighbour layer. Retrain on lut_v31.npz before final claim.

Artifacts: `src/model_pgml.py`, `tests/test_pgml.py`,
`outputs/model_{ablation,synthetic,real,summary.json,preds.npz,run.log}`,
`figures/fig_model_{rmse,ablation}.png` (Persian, visually checked).
