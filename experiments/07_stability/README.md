# Experiment 07 — Stability

CPU-first repeated discovery under independent PROSAIL LHS designs. Panel A uses shared independent validation/test designs; Panel B uses independent train/validation/test triplets; Panel C uses explicitly synthetic sensitivity scenarios, not crop priors.

Run:
```bash
micromamba run -n geo python -m pytest experiments/07_stability/tests -q
micromamba run -n geo python experiments/07_stability/src/experiment.py --replicates 20 --out experiments/07_stability/outputs/run_<unique>
```
Start with `--replicates 2 --n-train 64 --n-validation 32 --n-test 64` in a new output directory. Default is 20 replicates/panel. Frozen Experiment 06 candidate is hashed, not refit or overwritten. Outputs are synthetic only.
