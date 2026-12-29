# Exp25 stream 3 — PGML uncertainty layer (MLP estimate + LUT neighbour trust)

Status: executed & reviewed 2026-12-28. Synthetic calibration only; no field
coverage claim. SL2P comparison only. No masking anywhere.

## Design
Point estimate: Exp22 spectra+indices MLP ensemble (192,96), 6 members.
Uncertainty: PROSAIL LUT neighbour distribution (shape distance, 40
neighbours vs train reference) — neighbour CWC spread `sd_lut`, spectral
distance `dist`, quantiles q05/q95 — plus MLP–LUT disagreement and ensemble
spread. Expected-RMSE model (NNLS, clean+stress equal block weight):

    E[err^2] = 0.610*sd_lut^2 + 0.136*max(dist-0.05,0)^2
               + 0.000*ens_sd^2 + 0.431*|MLP-LUT|^2 + 0.0008   (CWC, kg/m2)

Ensemble spread gets zero weight once neighbour spread and disagreement are
in — it carries no extra signal here. 90% interval centred on the MLP
estimate, half-width `1.0*rmse_hat + 0.1*(q95-q05)/2 + 2.0*max(dist-0.05,0)`,
grid-calibrated for ~90% coverage in BOTH clean and stress blocks (the
distance term widens only out-of-domain spectra). Flag tiers kept from
Exp20: good <=0.12, caution <=0.18, uncertain >0.18 kg/m2 expected RMSE.
CCC gets its own coefficients/interval (alpha/beta/gamma 1.4/0/1.8);
flag tiers are CWC-only.

Protocol: v2 `lut_final_mix` 40k, split 28k train / 6k calibration /
6k locked test (seed 20261228); uncertainty coefficients fit on calibration
split only (clean + 8 spectral-stress scenarios), evaluated once on test.

## Test results (CWC)
| method | clean RMSE | stress RMSE | clean cov90/width | stress cov90/width |
|---|---|---|---|---|
| PGML (MLP+neighbours) | 0.082 | 0.132 | 89.9% / 0.19 | 90.4% / 0.33 |
| LUT-only (Exp20 coef) | 0.095 | 0.127 | 93.2% / 0.25 | 89.9% / 0.33 |
| ensemble-sigma only | 0.082 | 0.132 | 95.2% / 0.33 | 86.6% / 0.34 |

Flag class actual RMSE (shares), PGML: clean good 0.058 (80%), caution
0.132 (17%), uncertain 0.189 (2.5%); stress good 0.084 (66%), caution
0.170 (24%), uncertain 0.237 (10%). Class errors sit inside/above their
tiers as designed — thresholds 0.12/0.18 are kept; no evidence to change.
LUT-only classes are similar (clean 0.063/0.146/0.196, stress
0.081/0.160/0.212) but flag more spectra uncertain. Ensemble-only flag is
useless: 100% "good" on clean, 89% "good" under stress with class RMSE
0.122 — it understates exactly when it matters.
CCC: PGML RMSE 0.251 clean / 0.393 stress, coverage 92.9% / 89.5%,
width 0.67 / 0.90 g/m2 (LUT-only 0.282/0.369, 92.3%/86.9%).

Verdict vs LUT-only uncertainty: PGML keeps the honest flag and ~90%
coverage in both blocks, with a better point estimate on clean spectra
and a narrower clean interval (0.19 vs 0.25); under stress the LUT point
estimate is still slightly better (0.127 vs 0.132) and interval width is
equal. The physics layer is doing the trust work; the MLP does the value.

## Real protocol (farm-mean spectra, 490 farms x 96 dates, no masking)
Flag shares good/caution/uncertain: all dates 65/32/2%; season start
2020-03-01 97/2/1% (median width 0.09); peak 2020-08-28 35/63/2%
(width 0.38); dust 2020-09-02 21/45/34% (width 0.96 — the interval
honestly blows up on dust); autumn 2020-10-17 70/30/0% (width 0.30).
Farm-mean spectra are easier than pixels (Exp20 pixel peak uncertain was
28%); do not compare shares across supports. No 96-date pixel product made.

## Reuse for v3.1 integration
    python experiments/25_pgml/src/uncertainty_pgml.py calibrate \
        --dataset experiments/25_pgml/outputs/lut_v31.npz
    python experiments/25_pgml/src/uncertainty_pgml.py apply \
        --dataset experiments/25_pgml/outputs/lut_v31.npz \
        --calibration experiments/25_pgml/outputs/uncertainty_calibration.json \
        --spectra queries.npz --mlp-pred preds.npy --ens-sd sd.npy --out out.npz
Dataset npz: x (n,10), y (n,5) cols [Cw,Cab,CWC,CCC,LAI]. Apply writes
value/rmse_hat/flag/lo90/hi90/sd_lut/dist for every row. Ensemble cache is
keyed by dataset stem+seed+members; delete it if the dataset file changes
under the same name. Recalibrate on v3.1 before quoting coefficients —
v2 coefficients above are not transferable by assertion.

## Artifacts / run record
- `src/uncertainty_pgml.py`, `tests/test_uncertainty_pgml.py` (4 passed)
- `outputs/uncertainty_calibration.json/.csv`,
  `outputs/uncertainty_real_protocol.csv`, ensemble cache npz
- `figures/fig_unc_pgml_calibration.png` (Persian, visually checked)
- Env: priors-env Python 3.12.3, numpy 2.5.5, scipy 1.18.1, pandas 3.1.2,
  sklearn 1.10.0 (geo unavailable on this machine). Runtime 1612 s under
  parallel-stream CPU load. No commit/push (main agent integrates).
