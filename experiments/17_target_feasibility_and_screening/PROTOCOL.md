# Protocol — Experiment 17 (Stage-1 Target Feasibility & Screening)

See controlling spec: `docs/superpowers/specs/2026-12-24-target-feasibility-and-screening-design.md`.

## Candidate Targets (Decision OPEN)

| Candidate | Formula | Unit | Scale | Stem/sheath water? | `weed_mixture` primary (`crop_share`) | `total_pixel` (side-by-side) |
|---|---|---|---|---|---|---|
| `LAI` | `LAI` | m² m⁻² | canopy | n/a | `(1-f)*LAI_c` | `(1-f)*LAI_c + f*LAI_w` |
| `Cab` | `Cab` | µg cm⁻² | leaf | n/a | `Cab_c` | LAI-weighted mean |
| `Cw` | `Cw` (EWT) | cm (≡ g cm⁻²) | leaf | excluded | `Cw_c` | LAI-weighted mean |
| `CWC_green` | `10 * Cw * LAI` | kg m⁻² | green leaf canopy | excluded | `(1-f)*CWC_c` | `(1-f)*CWC_c + f*CWC_w` |
| `Cm` | `Cm` (LMA) | g cm⁻² | leaf | n/a | `Cm_c` | LAI-weighted mean |
| `CCC` | `0.01 * Cab * LAI` | g m⁻² | canopy | n/a | `(1-f)*CCC_c` | `(1-f)*CCC_c + f*CCC_w` |

## Screening Bounds (Broad, Not Empirical Khuzestan Priors)

- PROSAIL-D (11): `Cw [0.005, 0.030]`, `LAI [0.2, 6.0]`, `Cab [10, 80]`, `Car [3, 20]`, `Cbrown [0.0, 0.5]`, `Cm [0.002, 0.020]`, `N [1.0, 2.5]`, `lidfa [30, 70]`, `hspot [0.01, 0.50]`, `psoil [0.0, 1.0]`, `rsoil [0.5, 1.5]`.
- Geometry (verified from `Data/s2_l2a/` S2B `MTL.json` spanning SZA `19.7°–56.7°`): `tts [15, 60]°`, `tto [0, 12]°`, `psi [0, 180]°`.
- Weed areal mixture: `weed_fraction [0.0, 0.5]` with fixed synthetic PROSAIL-D weed endmember (`proposal/identifiability/src/identifiability.py:WEED`).
- Official ESA v5 average SRFs: `experiments/shared/sentinel2_srf_v5/srf_v5_s2{a,b,c}_msi.csv` (10 bands `B2–B8, B8A, B11, B12`).

## Splits, Baselines & Leakage Rules

- Seeded LHS via `scipy.stats.qmc.LatinHypercube` with independent `SeedSequence` streams for `train`, `val`, `test_id`, `test_dense_slice`, `test_ood_high_lai`, `test_ood_corr_shift_{pos,neg}`, `test_weed_mixture`, and `9`-param clean→stress arms.
- `val` is used **only** to select `(degree, alpha)` and the best predeclared index per candidate.
- Models: 10 predeclared spectral indices (linear / deg-2 Ridge), vectorized chunked LUT (`k = max(10, min(50, round(0.01 * n_train)))`), `12×5`-neuron `tanh` `lbfgs` MLP ensemble (`alpha=1e-3`, median + SD), and `ExtraTreesRegressor(160, min_samples_leaf=2)`.
- Paired bootstrap (`2,000` reps) compares each model's RMSE against the `val`-selected best predeclared index on identical test samples.

## Evidence Classification

Every output distinguishes: `synthetic_prosail_d`, `real_s2_l2a_inventory_no_truth`, `selection_exposed_external`, and `prior_experiment_synthesis`. No synthetic metric or ground-truth-free S2 spectrum may be reported as field validation.
