# Experiment 17 — Stage-1 Target Feasibility, Sensitivity, Identifiability & Baseline Screening (Sentinel-2 L2A)

**Status:** Implementing; execution pending.  
**Target-variable decision:** **OPEN** (this experiment screens 6 candidates without freezing a final target).  
**Primary sensor:** Sentinel-2 L2A (official ESA v5 SRFs: S2A, S2B, S2C; local Khuzestan archive `/home/mahdi/RS/Thesis/Data/s2_l2a/`).

## Scope

Executes WP0, WP1, WP2, and diagnostic WP3 of `proposal/RESEARCH_DIRECTION_v0.1_EN.md`, reusing the repaired CWC soil/weed engine in `proposal/identifiability/`.

- **WP0:** Primary `Data/s2_l2a/` audit (screening curve, `MTL.json`, PB `04.00` `+1000` DN offset check, real S2B farm-median spectra over `Farms_subset.geojson` without truth), secondary inventory (`RoI/`, `mpc_clear_farms_subset_2020_2025/`, `Metric/`, `Processed/`, `Weather/`, `biospectra/data/`, `f0_20261222/`), synthesis of `experiments/01–16`, and literature summary of `/home/mahdi/Desktop/papers/`.
- **WP1:** 400–2500 nm spectral signatures (candidate, soil, weed, geometry sweeps + S2A/B/C v5 SRF overlays + real S2B points), local finite-difference Jacobians, global LHS-PRCC (incl. `weed_fraction`), 14-param Saltelli–Sobol (`S1`, `ST` + 500 bootstrap CIs), and S2A/B/C SRF differences.
- **WP2:** Identifiability stress tests (`clean`, `geometry`, `soil`, `weed`, `combined`, noise sweep, LAI strata) across `CORE_6`, `CANOPY_9` (unregularized full-rank-gated FIM), and `FULL_11/14/15` (SVD + loadings + cosine similarity + prior-augmented MAP FIM), plus noisy equifinality nearest-neighbor pairs.
- **Diagnostic WP3:** `14`-param broad headline (`test_id` at `σ ∈ {0, 0.003, 0.005}`, `test_s2b_transfer`, geometry-feature ablation `[10b]` / `[10b+cos_sza]` / `[10b+cos_sza+cos_vza+cos_raa]`, `test_dense_slice`, extrapolated `test_ood_high_lai`, `ρ = ±0.7` `Cw–LAI` correlation shifts, `weed_mixture` `crop_share` + `total_pixel`) and secondary `9`-param clean→stress attribution across predeclared indices (`val`-selected Ridge), vectorized LUT, `12×5n` `lbfgs` MLP ensemble, and `ExtraTrees`.
- **Decision Matrix & Figures:** Raw WP0–WP3 metrics, relative ranks, and risk flags for all 7 proposal criteria (`pending_user_review`), plus 12 PNG figures under `<out>/figures/`.

## Run

From repository root using `micromamba geo`:

```bash
# Focused tests
micromamba run -n geo python -m pytest proposal/identifiability/tests experiments/17_target_feasibility_and_screening/tests -q

# Pilot smoke check
micromamba run -n geo python experiments/17_target_feasibility_and_screening/src/run_experiment.py \
  --mode pilot \
  --out experiments/17_target_feasibility_and_screening/outputs/pilot_20261224

# Main Stage-1 run (fresh directory; never overwrite pilot)
micromamba run -n geo python experiments/17_target_feasibility_and_screening/src/run_experiment.py \
  --mode main \
  --out experiments/17_target_feasibility_and_screening/outputs/main_20261224
```

Outputs are gitignored under `experiments/17_target_feasibility_and_screening/outputs/<run_name>/`.
