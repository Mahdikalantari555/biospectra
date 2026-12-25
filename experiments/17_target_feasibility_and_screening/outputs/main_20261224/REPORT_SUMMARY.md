# Stage-1 Target Feasibility & Screening — Output Summary

> **Target decision: OPEN (`pending_user_review`).** No pass/fail cutoffs, weights, or composite scores are hard-coded.
> **Evidence class:** `synthetic_prosail_d` + `real_s2_l2a_inventory_no_truth` + `prior_experiment_synthesis` + literature review. Not field validation.

## Candidate Screening Matrix (Raw Metrics & Relative Ranks)

| Candidate | Unit | Scale | WP1 ST (rank) | WP2 C9 rel SE | WP2 Eq p90 | WP3 Best Model | ID R² (rank) | ID nRMSE | Idx R² | S2B R² | High-LAI R² | Weed R² |
|---|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| `LAI` | m2 m-2 | canopy | 0.831 (1) | 1.188 | 0.388 | `MLP_12x5n` | 0.805 (4) | 0.127 | 0.615 | 0.793 | -16.986 | 0.510 |
| `Cab` | ug cm-2 | leaf | 0.493 (2) | 1.410 | 0.302 | `MLP_12x5n` | 0.880 (2) | 0.100 | 0.478 | 0.878 | 0.877 | 0.789 |
| `Cw` | cm (= g cm-2) | leaf | 0.253 (5) | 2.052 | 0.379 | `MLP_12x5n` | 0.751 (5) | 0.144 | 0.361 | 0.735 | 0.806 | 0.679 |
| `CWC_green` | kg m-2 | green_leaf_canopy | 0.416 (4) | 0.285 | 0.170 | `MLP_12x5n` | 0.904 (1) | 0.067 | 0.853 | 0.896 | 0.343 | 0.822 |
| `Cm` | g cm-2 | leaf | 0.186 (6) | 0.282 | 0.490 | `MLP_12x5n` | 0.651 (6) | 0.170 | 0.159 | 0.635 | 0.798 | 0.560 |
| `CCC` | g m-2 | canopy | 0.451 (3) | 0.077 | 0.251 | `MLP_12x5n` | 0.852 (3) | 0.084 | 0.759 | 0.843 | 0.254 | 0.715 |

## Reference-Data & Risk Flags

- **`LAI`:** GROUNDED_EO(n=4160,non-cane,sel-exp)+SMAPVEX16_PAI(n=48)+EcoFi_lai(check_geo) | Flags: `selection_exposed_external;no_local_khuzestan_truth;rank_deficient_unreg_at_FULL14_15`
- **`Cab`:** EcoFi_spad(proxy_only_no_lab_Cab) | Flags: `no_direct_Cab_ref;no_local_khuzestan_truth;rank_deficient_unreg_at_FULL14_15`
- **`Cw`:** none_locally(Exp05_Dryad_HTTP401_cancelled) | Flags: `no_local_ref_data;stem_water_excluded;rank_deficient_unreg_at_FULL14_15;distinguish_from_Hajeb2023_LSM_pct_wb`
- **`CWC_green`:** SMAPVEX16_Leaves(n=55,non-cane,sel-exp);Hajeb2023_is_LSM_pct_wb_NOT_CWC | Flags: `selection_exposed_external;stem_water_excluded;no_local_khuzestan_truth;rank_deficient_unreg_at_FULL14_15;distinguish_from_Hajeb2023_LSM_pct_wb`
- **`Cm`:** none_direct(EcoFi_mslv_is_T_ha_biomass) | Flags: `no_direct_LMA_ref;no_local_khuzestan_truth;rank_deficient_unreg_at_FULL14_15`
- **`CCC`:** derived_from_Cab_x_LAI(no_direct_khuzestan_CCC) | Flags: `no_direct_CCC_ref;no_local_khuzestan_truth;rank_deficient_unreg_at_FULL14_15`

## Key WP0 Sentinel-2 L2A Fact
- Screened tile-`39RTQ` scenes (2020–2021): **145** (only 3 downloaded at `cloud_fraction <= 0.0`; relaxing to `<= 0.01` unlocks 93, `<= 0.05` unlocks 96).

See `wp0/`, `wp1/`, `wp2/`, `wp3/`, and `figures/` for full machine-readable tables and 12 diagnostic plots.
