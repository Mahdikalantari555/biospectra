# Experiment 24 — Heuristic Learning prototype

Research question: what is Heuristic Learning (Weng 2026,
github.com/Trinkle23897/beating-neural-nets), and can an explicit,
agent-iterated rule/index program complement LUT_top40 / MLP for
Sentinel-2 spectral CWC/CCC retrieval?

- Persian report: `~/workspace/RS/Thesis/docs/heuristic-learning-fa.md`
- Prototype: `src/prototype.py` (v1 index ridge -> v2 NDVI-gated ridge ->
  v3 feature-clipped gated ridge; LUT and MLP baselines; clean + stress)
- Figure: `src/make_figure.py` -> `figures/fig1-fa-heuristic-vs-lut-mlp.png`
- Outputs: `outputs/prototype_results.csv`, `outputs/prototype_summary.json`

Run (geo env unavailable on this machine; priors-env used):
```
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 ~/workspace/RS/Thesis/data/priors-env/bin/python experiments/24_heuristic_learning/src/prototype.py
~/workspace/RS/Thesis/data/priors-env/bin/python experiments/24_heuristic_learning/src/make_figure.py
```
Synthetic evidence only. No field-accuracy claim. No code copied from the
upstream repo (it has no licence file).
