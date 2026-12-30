# Exp41 — EcoFi + LOPEX/ANGERS priors, synthetic v4 candidate

Status: executed 2026-12-29/30, reviewed. Verdict: **do not adopt v4 as-is;
frozen D+nob11 stays.** Measured priors made spectral realism worse, not
better — a negative result with a clear mechanism.

## Prior decisions (every source documented)
- **LAI**: EcoFi sugarcane (`data/priors/ecofi/ecofi_prior_summary.json`,
  621 LAI obs 1987–2010), sampled by crop age × cycle (plant 376 /
  ratoon 245) from empirical p5–p95 quantiles; phenology stage sets the
  age range. Flat arm: age uniform 0–430 d, same EcoFi quantiles.
- **Cm**: EcoFi implied leaf Cm from paired mslv/LAI (n=326, median
  0.0103, p5 0.0064, p95 0.0142 g/cm²), lognormal, stage-scaled
  (emergence ×0.85, senescence ×1.15), clip 0.004–0.022. This is
  sugarcane-specific and far above generic LOPEX LMA median 0.0047.
- **Cab/Car/Cw/N**: joint empirical tuples from LOPEX93 (330 reflectance
  rows, 46 species) + ANGERS (276 rows, 47 species; 181/276 sycamore
  maple unweighted). Species-balanced weights: equal total weight per
  species within dataset, equal total per dataset — not a maple prior.
  Cab stage-scaled (bare ×0.55 … peak ×1.05, senescence ×0.60);
  15% stressed tail scales Cw ×0.55–0.80. N then gets the v3.1 +0.35
  brightening lever unchanged.
- **humaer/humtig**: mass-fraction moisture, **never** leaf Cw priors.
- Observation model, fractions, geometry, dust, seed: identical to v3.1.
  60,000 samples, generation 244 s, priors-env Python 3.12.3,
  numpy 2.5.5, prosail 2.0.5. Tests 2/2 passed.

## Spectral realism: v4 worse than v3.1 (monthly-median fig2b protocol)
Real: median ~490 farms, 96 dates; synthetic same-month, dust/flat
excluded; dust day 2020-09-02 marked in figure.
- All bands/months monthly RMSE: **v4 0.0287 vs v3.1 0.0207**
- Winter (Dec–Feb): **v4 0.0350 vs v3.1 0.0292** — winter gap did NOT shrink
- Summer (Jul–Sep): v4 0.0276 vs v3.1 0.0127
- B7 monthly RMSE: **v4 0.0355 vs v3.1 0.0301**; B8A: **0.0369 vs 0.0304**
  (task baseline quoted 0.033; recomputed same-protocol v3.1 is 0.030)
- Worst: B11 0.038 vs 0.013 — synthetic SWIR far too bright all year.
Monthly B7/B8A bias v4: Feb–Mar +0.06, Jun–Aug −0.01…−0.04, Dec +0.05.
Full table: `outputs/monthly_band_comparison.csv`.

## Model retrained on v4 vs frozen D+nob11 (same v4 locked test)
PGML config = v3.1 winner, 8 seeds, 70/15/15 split, stress = Exp25
8 spectral corruptions. NOTE: v4 test distribution is narrower/easier,
so absolute RMSEs are not comparable to v3.1 numbers; frozen D on the
same v4 test is the fair comparator.
- v4 model clean CWC/CCC RMSE **0.0785/0.2634**, stress **0.0997/0.3068**
- Frozen D clean **0.0976/0.3482**, stress **0.1162/0.3742**;
  its CWC interval coverage on v4 test 94.3%
- v4 uncertainty (Exp25 machinery recalibrated): CWC coverage
  89.4% clean / 89.8% stress, flag class RMSE clean 0.059/0.144/0.215;
  real flag shares good/caution/uncertain 49.6/18.4/32.0%
- Real protocol: v4 CWC mean 0.489, CCC 0.970, farm rank 0.983/0.995,
  seasonal r 0.987, bare 0.005, dense 1.122, dust jump +0.021.
  Frozen D: 0.451, 0.777, 0.982/0.996, 0.987, bare 0.011, dense 1.005,
  dust jump +0.024. SL2P comparison only, no ground-accuracy claim,
  no masking.

## Why measured priors hurt (mechanism)
Sampled means: LAI 3.22, Cab 38.7, Cw 0.0126, Cm 0.0107, N 2.04.
EcoFi LAI is high and the implied Cm likely carries stem/sheath mass
(mslv is not pure leaf), while generic LOPEX/ANGERS leaves are not
sugarcane; combined with the +0.35 N lever the canopy is too bright in
SWIR/red-edge, especially winter when real farms are harvested/bare but
stage→age mapping keeps LAI up. Priors are real but their joint/stage
mapping is not Khuzestan sugarcane — prior provenance ≠ prior validity.

## Verdict / thesis impact
Do not replace v3.1/frozen D with v4. Thesis value is a documented
prior-sensitivity result: measured-but-transferred priors can widen the
synthetic–real gap; next step is partial adoption ablation (EcoFi LAI
only; Cm only; leaf only) and joint calibration against spectral
realism, not wholesale prior swap. Frozen D+nob11 remains the model.
