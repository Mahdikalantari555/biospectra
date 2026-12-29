# Exp26 — Closed-loop physics-guided prototype

Encoder spectrum→bounded physical state, analytic CWC/CCC, differentiable
PROSAIL surrogate reconstruction, optional self-supervised real-spectra
adaptation. CPU feasibility + ablation vs constraint-only. See FINDING.md.

Run: `OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
~/workspace/RS/Thesis/data/priors-env/bin/python src/closed_loop.py`
then `src/make_figures.py`. Tests: `pytest tests -q` (3 passed).
Outputs in `outputs/` (summary.json, synthetic/real metrics CSVs, run.log).
