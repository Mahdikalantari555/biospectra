# Experiment 11 — Synthetic PROSAIL MLP retrieval

**Status:** Implemented; PROSAIL integration smoke passed in GitHub Actions; full 80,460-sample workstation run pending.

## Question
Can a compact five-hidden-neuron MLP ensemble retrieve LAI and leaf Cw from Sentinel-2 band reflectances and acquisition geometry simulated with PROSAIL-D?

## Design
- 80,460 synthetic PROSAIL-D samples by default, using the existing shared forward operator and Sentinel-2A SRF.
- Deterministic 70/15/15 train/validation/locked-test split; seed 42.
- Twelve independent MLP regressors, one hidden layer with five tanh neurons.
- Feature and multi-output target scaling are fit on training data only.
- Targets: LAI (m² m⁻²) and leaf Cw (cm). Derived leaf-green CWC = 10 × Cw × LAI (kg m⁻²); excludes stems and sheaths.
- Report RMSE, MAE and R² independently for LAI and Cw.

## Acceptance / review
- Feature and artifact schemas are unit-tested; CI executes a 300-sample real PROSAIL-D forward/training/artifact smoke.
- The 300-sample smoke is intentionally underpowered: locked-test LAI R² 0.159 and Cw R² 0.644; two members hit the 120-iteration cap. It verifies integration only, not retrieval quality.
- Locked-test metrics are synthetic-domain diagnostics only, not field or satellite accuracy.
- Ensemble SD is between-model dispersion, not a calibrated prediction interval.

## Run
From repository root:

\`\`\`bash
micromamba run -n geo python -m pip install -e "studio-app/backend[retrieval,prosail-upstream]"
PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/11_retrieval_mlp/train.py \\
  --srf experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \\
  --out experiments/11_retrieval_mlp/outputs/main_20261221/model.joblib
\`\`\`

The output path must be fresh. Raw synthetic samples are not persisted; the model and training metadata are saved.

## Limitations
This is not yet an exact reproduction of Ma et al. The paper's input-band selection, preprocessing, priors and split must be verified against the full text before claiming reproduction. PROSAIL synthetic performance is not field validation.
