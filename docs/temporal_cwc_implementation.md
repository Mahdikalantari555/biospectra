# Temporal CWC implementation notes

## Reusable package

The experiment code consumes modules under \`studio-app/backend/src/biospectra/\`:

- \`retrieval.MLPEnsemble\`: multi-output LAI/Cw MLP ensemble, schema-checked artifacts, per-target spread and derived leaf-green CWC.
- \`temporal.CanopyWaterProcess\`: transparent daily [LAI, Cw, relative storage] process baseline.
- \`temporal.ekf_rts_smoother\`: generic EKF + RTS smoother with partial and fully missing observation rows.
- \`temporal.identifiability_report\`: scale-aware local sensitivity rank diagnostics.
- \`temporal.calibrate_abstention\`: validation-only empirical risk threshold and coverage-risk curve.
- \`temporal.cwc_green_kg_m2\`: explicit leaf-green CWC unit conversion.

Experiments 11–14 are thin runners around those reusable APIs. No model or algorithm is duplicated inside experiment scripts.

## Unit conventions

- LAI: m² leaf m⁻² ground.
- PROSAIL leaf Cw: cm (numerically equivalent to EWT g cm⁻² at water density 1 g cm⁻³).
- Leaf-green canopy CWC: 10 × Cw[cm] × LAI, kg m⁻² ground.
- Relative storage S: dimensionless [0, 1].
- The CWC target excludes stem/sheath water and must not be relabelled as total plant water.

## Install and test on Fedora

Use the repository-required micromamba \`geo\` environment:

\`\`\`bash
micromamba run -n geo python -m pip install -e "studio-app/backend[test,retrieval]"
micromamba run -n geo python -m pytest \\
  studio-app/backend/tests/test_temporal_cwc.py \\
  studio-app/backend/tests/test_retrieval_ensemble.py -q
\`\`\`

For Experiment 11, also install \`prosail-upstream\` and run the command in its FINDING.md. Experiments 12–14 need no external data or PROSAIL install:

\`\`\`bash
PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/12_twin_identifiability/run_synthetic.py
PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/13_kalman_smoother/run_synthetic.py
PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/14_abstention/run_synthetic.py
PYTHONPATH=studio-app/backend/src micromamba run -n geo python experiments/15_unknown_irrigation/run_synthetic.py
\`\`\`

## Scientific boundaries

The process coefficients are deliberately illustrative. The EKF Gaussian covariance is not calibrated uncertainty. The local Jacobian rank is not global identifiability. The abstention threshold is an empirical validation-set threshold, not a risk guarantee. Same-model synthetic recovery does not establish real-world accuracy.

Experiment 15 now tests local sensitivity to one hidden irrigation pulse's magnitude and timing. This is not an operational irrigation estimator: rainfall, irrigation, soil capacity and ET0 can be confounded, and process coefficients remain illustrative. The EKF does not yet infer unknown inputs. The F0 data feasibility gate and real-data validation remain separate prerequisites.
