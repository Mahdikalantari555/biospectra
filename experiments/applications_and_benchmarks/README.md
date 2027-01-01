# Applications and benchmarks (Experiments 36–41, 44)

Grouped 2026-12-30 so `experiments/` stays uncluttered, like
`experiments/robustness/` (27–35). These run after the frozen PGML
D+nob11 model and do not replace it.

- `36_landsat_stress` — Landsat 8/9 SRF feasibility; CWC acceptable,
  CCC weaker (no red edge), never quoted absolutely.
- `37_stress_signals` — possible-stress signal methods on Landsat
  CWC + LST; application only, no stress-type claim.
- `38_phenology_cycles` — per-farm phenology phases and phase gating.
- `39_heuristic_phase_index` — heuristic temporal growth-phase index
  (phase reading, not crop identification).
- `40_gpr_benchmark` — GPR benchmark against PGML/LUT on the locked
  v3.1 protocol.
- `41_ecofi_lopex_synthetic` — EcoFi + LOPEX93/ANGERS prior synthetic
  v4 candidate; not adopted, frozen D+nob11 stays.

Large regenerable outputs (farm series, LUTs, caches, bundles) stay
outside git; code, findings, small summaries and tests are tracked.
No ground-accuracy claim anywhere in this group; SL2P is not ground
truth.
- `44_regime_conformal_uncertainty` — Mondrian conformal recalibration of the frozen uncertainty layer; cell coverage fixed, scenario gaps remain, not adopted.
