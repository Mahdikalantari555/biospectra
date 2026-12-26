# Experiment 19 — Prior-constrained PROSAIL inversion: FINDING

Status: **executed and reviewed, 2026-12-26 night**. Seed 20261226,
n_train 8000/arm, n_test 1500/truth-world, noise σ=0.003, LUT_top40,
S2A SRF, Python 3.12.3 / numpy 2.5.5 / pandas 3.1.2
(`~/workspace/RS/Thesis/data/priors-env`). Synthetic runtime 30 s,
real runtime 427 s. Outputs in `outputs/` (gitignored), figures in `figures/`.

## Question
Do documented sugarcane priors — distributions, not fixed constants —
improve retrieval of `CWC_green` (kg/m²) and `CCC` (g/m²) over the
broad-range Exp 17/18 LUT, and what happens when the priors are wrong?
Only Cw/Cab are free targets; every other parameter is sampled from its
prior (`src/priors.py`, sources recorded per parameter).

## Prior provenance (what was actually obtained)
- **Soil (local, measured):** bare-soil pixels from our own Sentinel-2
  scenes (369,325 pixel-obs, 6 dry scenes, SCL=5, NDVI<0.15) fit against
  PROSAIL soil endmembers: dry-season psoil≈0.95, rsoil≈0.75; all-season
  prior psoil~TN(0.82,0.18,[0.25,1]), rsoil~TN(0.72,0.14,[0.40,1.10]).
  The old broad rsoil range (0.5–1.5) was shifted bright: almost no real
  pixel exceeds 1.5, the lower tail reaches ~0.45.
- **OSSL v1.2 downloaded** (VisNIR + lab + site, ~190 MB). Bright/calcareous
  clusters match Khuzestan bare-soil spectral *shape* (SAM 1.4–1.8°) but are
  ~50–60% brighter in the lab; saline soils are essentially absent
  (EC≥4: n=11), so no saline cluster could be built. OSSL = shape prior,
  not field brightness.
- **Leaf (N, Cab, Car, Cw, Cm):** EcoSIS LOPEX/ANGERS downloads are now
  login-walled and opticleaf unreachable, so published summary statistics
  (Féret et al. 2008 tables: LOPEX N 1.668±0.326, Cab 47.3±17.3,
  Cw 0.011±0.007, LMA 0.005±0.002; ANGERS N 1.525±0.256, Cab 34.0±21.7)
  define the priors. Car is conditional on Cab (ratio ~5.2±1.6).
- **LAI:** EcoFi CIRAD Dataverse (doi:10.18167/DVN1/1GCL8F) was unreachable
  from this network (TLS timeout), so a literature stage mixture is used
  (early/mid/mature = 0.30/0.40/0.30; ratoon median 2.1–2.5, max ~4.5–5.0).
  Downloading EcoFi remains an open task.
- **lidfa:** erectophile prior TN(62°,7°) vs spherical 57°.
- **TRY:** not requested (needs registration; draft ready, user sends it).
- EcoFi stem/aerial moisture and LSM are never used as Cw/CWC priors.

## Synthetic results (truth known; NOT field accuracy)
| truth world | arm | CWC R² | CWC RMSE | CCC R² | CCC RMSE |
|---|---|---|---|---|---|
| prior-drawn | A_broad | 0.800 | 0.125 | 0.708 | 0.439 |
| prior-drawn | **B_prior** | **0.919** | **0.080** | **0.899** | **0.258** |
| broad-drawn | A_broad | 0.842 | 0.151 | 0.806 | 0.455 |
| broad-drawn | B_prior | 0.684 | 0.214 | 0.691 | 0.575 |
| prior-shifted | A_broad | 0.782 | 0.170 | 0.738 | 0.534 |
| prior-shifted | B_prior | 0.732 | 0.188 | 0.662 | 0.607 |

- When the truth lives inside the priors, B_prior wins clearly
  (CWC R² 0.80→0.92, CCC 0.71→0.90; bias ≈ 0) and beats NDII/GVMI
  (R²≈0.80) and CIrededge (0.88).
- When the truth is broad or the priors are shifted (LAI +30%, lidfa −15°,
  rsoil +30%, N +15%), B_prior loses to A_broad and biases low
  (CWC bias −0.07…−0.11). Priors are a bet, not a free lunch.
- Farm ranking (Spearman) stays 0.91–0.98 in every world for both arms:
  ranking is robust, absolute scale is what priors move.
- Neighbour-spread abstention (drop worst 10% SD) cuts CWC RMSE in all
  worlds (e.g. prior truth B_prior 0.080→~0.068).

## Real run (490 farms × 96 dates, farm-mean spectra; SL2P = model, not truth)
| arm | CWC mean | CCC mean | LAI mean | SL2P−arm CWC | farm Spearman CWC/CCC | abstain frac |
|---|---|---|---|---|---|---|
| A_broad | 0.246 | 0.423 | 1.09 | +0.318 | 0.966 / 0.987 | 0.53 |
| B_prior | 0.219 | 0.368 | 1.18 | +0.345 | 0.958 / 0.959 | 0.84 |
| SL2P | 0.565 | 0.672 | 1.38 | — | — | — |

- **Priors did NOT reduce the CWC underestimation vs SL2P**; B_prior is
  slightly *lower* than A_broad (0.219 vs 0.246 kg/m²) and abstains far
  more (84% vs 53% of farm-dates; pixel level 2020-08-28: 72% vs 37%).
- Dust day 2020-09-02: both arms abstain ~98–99% of pixels — the
  "I don't know" behaviour is preserved and strengthened.
- Interpretation: the binding constraint on real data is the
  synthetic–real **domain gap** (real spectra brighter in visible,
  darker in NIR than PROSAIL sugarcane), not prior width. Narrower,
  better-centred priors make the LUT *more* honest about the mismatch
  (more abstention) but cannot fix absolute scale. Retrieved LAI
  (1.18) sits far below the LAI prior mean (~3.1): the spectra pull the
  neighbours to low-LAI solutions regardless of the prior.
- Ranking/seasonality remain strong (regional Pearson vs SL2P 0.92).

## What this supports / does not support
Supports: documented priors improve synthetic retrieval *conditional on
the priors being right*, keep ranking robust, and sharpen abstention.
Does not support: any Khuzestan accuracy claim, or that priors fix the
absolute CWC scale. Next lever is domain-gap correction / sugarcane
structure calibration (row structure, SLC comparison), EcoFi LAI priors
once downloadable, and eventually locked ground validation.
