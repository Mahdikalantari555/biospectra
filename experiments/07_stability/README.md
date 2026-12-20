# Experiment 07 — Stability

CPU-first repeated PROSAIL-D designs; all outputs are synthetic. Panel A uses independent training seeds with shared validation and locked test sets. Panel B uses independent train/validation/test triplets. Panel C evaluates distinct independent-uniform support and Cw–LAI rank-dependence scenarios; these are synthetic sensitivities, not empirical crop priors.

The frozen Experiment 06 NDMI affine calibration is used for every panel. Neither the candidate nor NDMI calibration is modified. Training-only scaling and validation-only alpha selection are retained.

**Pilot first** (new output path required):
```bash
micromamba run -n geo python experiments/07_stability/src/experiment.py \
  --replicates 2 --n-train 64 --n-validation 32 --n-test 64 --n-reference 64 \
  --out experiments/07_stability/outputs/pilot_<unique>
```
After reviewing runtime/RSS and convergence, run the pre-registered 20 replicates per A/B panel:
```bash
micromamba run -n geo python experiments/07_stability/src/experiment.py \
  --replicates 20 --out experiments/07_stability/outputs/main_<unique>
```

Outputs include per-replicate metrics and coefficient/term tables (including original-unit coefficient transforms), alpha sweeps, term inclusion denominators, coefficient sign/magnitude summaries, performance distributions, paired bootstrap CIs, common-reference per-sample predictions, prediction agreement/spread, term-collinearity diagnostics, failed replicates, runtime/RSS, performance_stability.png and term_inclusion.png. Do not interpret pilot estimates as confirmatory results.
