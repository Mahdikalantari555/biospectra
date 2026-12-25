# Experiment 18 Credibility Pass — Compact Summary (L1/L2 Only — No Accuracy Claims)

- **SRF check:** `S2A/S2B/S2C` ALL present in ESA v5 xlsx & CSVs. Frozen Exp 17 used **S2A only**. Archive units: **S2A (42)**, **S2B (55 / 54 primary)**, **S2C (0)**.
- **Metadata XMLs:** `95/97` exact local match; `1` misplaced (`2021-12-26 6T182320` held `N0400` XML belonging to `8T121313`, cross-matched by `PRODUCT_URI` -> `8T121313` got `-1000`, `6T182320` got `0` verified by pixel DN `blue=667` vs `1742`); `8` redundant nested `metadata/metadata/` copies; `max|SZA_TL − SZA_MTL| = 0.00e+00°`.
- **Retrain status:** **`CONFIRMED & RETRAINED (POST-HOC PRIMARY)`** — same 4,000 draws, `seed=42`, `σ=0.003`, `k=40`; frozen S2A-only kept untouched as reference.
- **In-farm cloud:** `2020-07-14` stays IN primary series (eo:cc `25.89%`, full bbox `15.92%`, **in-farm SCL {3,8,9,10,11} = `6.10%`**, NOT 0% — discrepancy flagged!).
- **SCL caveats:** excluded `{0,1,3,8,9,10,11}` only. Winter (Nov–Feb) `SCL 7` mean `15.2%` (max `35.7%`); `SCL 6` max `4.9%`.
- **B2 > 0.08 haze flags:** **`96/96`** dates cross `>5%` in-farm pixels (bright arid bare soil triggers `B2>0.08` even on clean peak dates: `2020-08-28 = 20.4%`, `2020-09-12 = 19.8%` vs hazy `2020-09-02 = 99.4%`).
- **2021-12-26 duplicate:** `PB 03.00` primary (`kept farm mean = 0.1430`), `PB 04.00` sensitivity (`0.1389`).
- **Homogeneous `S2A + PB 02.12` subset (`n=30` dates):** kept farm mean `0.2679 kg m⁻²`.

## Abstention & Haze Rates (96 Primary Dates)

| Rule | Pooled Px (%) | Date Med (%) | Date Min (%) | Date Max (%) |
|---|---:|---:|---:|---:|
| PRIMARY combined (SD>0.2888 OR recon>0.3277) | 35.23% | 33.88% | 7.48% | 92.40% |
| recon-only (recon_rmse_std>0.3277) | 34.80% | 33.58% | 7.27% | 92.40% |
| comparison spread-only (SD>0.2888) | 0.51% | 0.21% | 0.00% | 4.13% |
| frozen S2A-only combined (ref) | 35.47% | 34.00% | 7.67% | 92.56% |
| B2>0.08 haze flag (% of valid px) | 35.74% | 29.21% | 8.62% | 99.68% |
| B2>0.08 haze flag (% of all 301,709 in-farm px) | 35.66% | 29.19% | 8.58% | 99.39% |

## Frozen S2A-Only vs Post-Hoc Per-Unit LUT (`kg m⁻²`, combined-kept)

| Subset | n Dates | Post-hoc Farm | Frozen Farm | Δ (Post-hoc−Frozen) | Post-hoc Pooled | Frozen Pooled |
|---|---:|---:|---:|---:|---:|---:|
| all_96_primary_dates | 96 | 0.2782 | 0.2786 | -0.0003 | 0.3016 | 0.3019 |
| S2B_only_54_primary_dates | 54 | 0.2704 | 0.2710 | -0.0006 | 0.2942 | 0.2947 |
| sensitivity_S2A_plus_PB0212 | 30 | 0.2679 | 0.2679 | +0.0000 | 0.2885 | 0.2885 |

## Band Domain Gap (Real − Nominal PROSAIL-D, 96 Primary Dates)

| Band | Real | Nominal | Mean Δ | Median Δ | IQR | Pct > 0 |
|---|---:|---:|---:|---:|---|---:|
| `B2` | 0.0769 | 0.0291 | +0.0477 | +0.0485 | [+0.0387, +0.0579] | 100% |
| `B3` | 0.1124 | 0.0707 | +0.0418 | +0.0415 | [+0.0301, +0.0527] | 100% |
| `B4` | 0.1205 | 0.0213 | +0.0993 | +0.0974 | [+0.0847, +0.1136] | 100% |
| `B5` | 0.1610 | 0.0938 | +0.0672 | +0.0670 | [+0.0550, +0.0805] | 100% |
| `B6` | 0.2554 | 0.3467 | -0.0913 | -0.0826 | [-0.1167, -0.0657] | 0% |
| `B7` | 0.2984 | 0.4340 | -0.1357 | -0.1159 | [-0.1822, -0.0971] | 0% |
| `B8` | 0.3124 | 0.4381 | -0.1258 | -0.1084 | [-0.1718, -0.0832] | 0% |
| `B8A` | 0.3145 | 0.4394 | -0.1249 | -0.1055 | [-0.1710, -0.0825] | 0% |
| `B11` | 0.2233 | 0.2042 | +0.0191 | +0.0197 | [+0.0040, +0.0329] | 80% |
| `B12` | 0.1659 | 0.0755 | +0.0904 | +0.0888 | [+0.0747, +0.1058] | 100% |
