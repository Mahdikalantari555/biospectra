# Experiment 02 — Constrained PROSAIL Inversion and Cw Identifiability

**Status:** implementation scaffold committed; local scientific execution and validation pending.

## Objective

Experiment 01 showed that the existing two-parameter inversion is vulnerable to nuisance-parameter mismatch. Experiment 02 asks whether external LAI information and explicit nuisance priors improve synthetic recovery of PROSAIL Cw (leaf equivalent water thickness) and Cab.

This is a **synthetic identifiability study**, not a real-image retrieval or field-validation experiment.

## Cases

| Case | Free parameters | Auxiliary information | Purpose |
|---|---|---|---|
| A — Oracle LAI | Cw, Cab | All nuisance parameters fixed to their true synthetic values, including LAI | Idealized upper-bound control; not operationally realistic |
| B — Noisy LAI | Cw, Cab, LAI | LAI prior with 5%, 10%, or 20% relative standard deviation | Sensitivity to independent LAI uncertainty |
| C — Constrained nuisance | All eight parameters | Noisy Gaussian priors on nuisance parameters; Cw/Cab unregularized | Test whether external structural/biophysical information stabilizes retrieval |
| D — Temporal prior | Per-date Cw, Cab, LAI | Noisy LAI observations and first-difference penalties on Cw/LAI | Synthetic temporal regularization proof-of-concept |
| E — Unconstrained | All eight parameters | No nuisance priors | Negative/control baseline |

For B, nuisance parameters other than LAI are fixed to their true synthetic values to isolate LAI-prior sensitivity. This is intentionally optimistic and must not be interpreted as a complete real-world retrieval setup.

Case C uses synthetic noisy prior centers generated from the known truth. It is an oracle-designed controlled test of prior precision, not a claim that equivalent priors are already available from real data. The fractions are provisional design settings and should be swept in follow-up tests.

Case D uses smooth illustrative Cw/LAI trajectories. It is not a calibrated sugarcane phenology model. A temporal penalty can suppress genuine abrupt changes; harvest, irrigation and stress onset must be represented before applying it to real time series.

## Diagnostics

- Cw/Cab MAE, RMSE, bias and R² on synthetic samples.
- Optimizer success rate and weighted residual cost.
- Full eight-parameter range-scaled local Jacobian SVD and Fisher-information eigenvalues at the median design point.
- Multi-start optimization for cases C/E to reduce dependence on a single initialization.
- Temporal comparison between independent-date and first-difference-regularized fits.

Condition numbers are scale-dependent. The Jacobian columns are multiplied by configured parameter ranges before SVD. Local rank/condition diagnostics do not establish global identifiability. The next validation stage should add profile likelihoods, repeated seeds, prior-strength sweeps, empirical interval coverage and parameter-wise recovery plots.

## Run

Use the same Python environment and PROSAIL installation as Experiment 01:

\`\`\`bash
python experiments/02_constrained_inversion/src/experiment.py \
  --srf experiments/01_parameter_identifiability/data/srf_s2a_msi.csv \
  --samples 80 --seed 42 --noise-std 0.001 \
  --multistart 5 --n-dates 12 --temporal-lambda 0.05 \
  --out experiments/02_constrained_inversion/outputs/s2a_seed42
\`\`\`

Repeat separately for S2B and S2C by changing only the SRF path and output directory. Never combine satellite SRFs in one run.

Outputs are written to the requested new directory:
- \`results.json\`: all static and temporal metrics, diagnostics and run metadata.
- \`parameter_design.csv\`: reproducible synthetic parameter design.

The output directory must not already exist. Large outputs are intentionally not committed.

## Interpretation rules

1. A better Cw score under Oracle LAI is an upper bound, not evidence that LAI can be known perfectly in practice.
2. B quantifies how LAI measurement uncertainty propagates into Cw/Cab retrieval under otherwise ideal nuisance knowledge.
3. C is only meaningful after prior standard deviations are justified by independent measurement accuracy or literature.
4. D is a regularization experiment; improved synthetic fit does not prove that temporal smoothing is physically valid for harvested/irrigated sugarcane.
5. E may be unstable or fail. A failed optimizer is not proof of structural non-identifiability.
6. Negative R² is a predictive failure relative to the sample mean, not by itself a mathematical proof of non-identifiability.
7. Do not run inversion on real KSC imagery or report EWT maps based on these synthetic experiments alone.

## Next validation tasks

- Run unit tests and a tiny PROSAIL smoke test.
- Verify Cw units and parameter conventions against the installed PROSAIL version.
- Repeat with multiple independent seeds and all three SRFs.
- Sweep LAI prior uncertainty and all nuisance prior strengths.
- Add profile-likelihood curves and bootstrap/Monte-Carlo uncertainty coverage.
- Review whether the temporal penalty should be applied to Cw, LAI, both, or neither under explicit event-aware dynamics.
- Only then decide whether real-image reconnaissance or a constrained real inversion is justified.
