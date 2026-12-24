# Literature Synthesis — Locally Supplied Papers (`/home/mahdi/Desktop/papers/`, 2026-12-24)

This synthesis records verified notes from all **7 PDFs** in `/home/mahdi/Desktop/papers/` read directly during Stage-1 feasibility planning (`experiments/17_target_feasibility_and_screening/`). Two papers (Zérah et al. 2024; Ma et al. 2025) already have dedicated notes in this directory; the remaining **5 papers** are newly synthesized here.

> **Verification rule:** Every number, DOI, study area, unit, and caveat below was extracted directly from the local PDF text on 2026-12-24. No unverified publisher claims or missing table cells are interpolated.

---

## 1. Quick Comparison Matrix

| Paper | Venue / DOI | Crop & Region | Target Variable(s) & Units | Method & Sensor | Key Quantitative Result | Core Implication for BioSpectra Thesis |
|---|---|---|---|---|---|---|
| **Hajeb et al. (2023)** | *JAG* 116:103168 · `10.1016/j.jag.2022.103168` | Sugarcane, **Amir Kabir, Khuzestan** (136 ESUs, May–Aug 2020, 5 varieties, 7 ratoons) | `LAI` (m² m⁻²), **`LSM` (% wb, leaf sheath)**, `LCC` (µg cm⁻², via SPAD), `LNC` (%) | Multi-output BRANN vs LM-ANN; S2A (10 bands, 20 m) + S2B mapping | Simultaneous BRANN (201 bootstraps, mean): `LAI` RMSE `0.49` (`RRMSE 38.3%`, **`R² 0.41`**); `LSM` RMSE `2.36 % wb` (`RRMSE 2.92%`, **`R² 0.40`**); `LCC` RMSE `5.85` (`RRMSE 16.4%`, **`R² 0.24`**); `LNC` RMSE `0.232%` (`RRMSE 15.5%`, **`R² 0.09`**). | **Exact same region & 25 ha farm layout.** Even with 136 local ESUs, real-world single-date S2 `R²` is modest (`0.09–0.41`). **Critical unit trap:** `LSM` (% wb in sheath) ≠ PROSAIL `Cw` (cm) ≠ `CWC_green` (kg m⁻²). |
| **Qiu et al. (2025)** | *Remote Sens.* 17(12):2014 · `10.3390/rs17122014` | Sugarcane field + black-cover weed manipulation (Fujian, China) | `LAI` (m² m⁻²) | PROSAIL-D (170k sims) + RF; tower & UAV hyperspectral | Weed layer changed NIR reflectance by **`+13.58%` (tower)** and **`+42.53%` (UAV)**. Low `LAI` (`< 3`) + erectophile leaves most susceptible; PROSAIL overestimates sugarcane `LAI` over weed backgrounds. | Directly validates WP1/WP2/WP3 `weed_mixture` stress testing and `LAI`-stratified identifiability. Separating crop vs weed `LAI`/`CWC` matters before full-season closure. |
| **Fang et al. (2024)** | *Forests* 15(8):1463 · `10.3390/f15081463` | Multi-vegetation (March 2005 synchronous campaign) | Leaf `EWT` & canopy `CWC` (`EWT × LAI`) | Canopy-to-leaf spectral down-scaling (`PT`, `PG`, multiple-scattering `M`) + PROSPECT `SWI` inversion; Hyperion hyperspectral | Coupled `SWI` model: `nRMSE 15.28%`, adj `R² 0.77` (leaf `EWT`: `nRMSE 15.64%`, `R² 0.64`). | Shows why direct canopy CWC inversion suffers structure + soil confounding. **Transfer caution:** requires hyperspectral SWIR resolution; not proven on 10-band Sentinel-2 MSI. |
| **Filho et al. (2025)** | *Scientia Agropecuaria* 16(1):61–70 | Sugarcane (2 dryland commercial fields, Goiás, Brazil, 2021/22) | Leaf `N` via S2 PROSAIL `fAPAR`, `CCC`, `NDVI`, `GNDVI` | S2 time series + PROSAIL `fAPAR`/`CCC`; 7 tissue dates | `fAPAR` vs leaf `N`: `R² = 0.970, RMSE = 0.46` (RB867515) and `R² = 0.940, RMSE = 0.69` (CVSP7870). | Useful methodological reminder to note `fAPAR` as a future candidate. **Major caution:** `R² = 0.94–0.97` is fitted across only **7 dates on single cultivar fields**, so seasonal confounding/overfitting risk is high. |
| **Akbari, Hajeb, Jeihouni & Hamze (2025)** | *Iran J. Remote Sens. GIS* 16(4):17–33 · `10.48308/gisj.2023.103728` | Leaf-level optical modeling (Persian w/ English abstract) | Leaf `LCC`, `N` (structure), leaf water content | PROSPECT one-at-a-time sensitivity (400–2500 nm) | Highlights leaf-water critical response region around `0.03–0.04` (noted in abstract; exact units truncated in PDF text extraction — verify in PDF figure before quoting quantitatively). Explicitly warns PROSPECT omits soil background and recommends SAIL/SLC. | Confirms why canopy RT (`PROSAIL`), not leaf-only `PROSPECT`, is mandatory for Sentinel-2 pixel interpretation. |
| **Ma et al. (2025)** *(existing note)* | *RSE* 326:114801 · `10.1016/j.rse.2025.114801` | Multi-site global vegetation | `CWC` (g cm⁻²) | `St-5` compact 5-neuron MLP ensemble on PROSAIL + SRF + noise; S2/L8/MODIS | Overall reported `R = 0.81`, `RMSE = 0.046 g cm⁻²`. | Basis for Experiment 11 & 17's `12×5n` MLP baseline. Study-specific validation does not transfer automatically to Khuzestan sugarcane. |
| **Zérah, Valero & Inglada (2024)** *(existing note)* | *RSE* 312:114309 · `10.1016/j.rse.2024.114309` | European crops (4 campaigns) | `LAI`, `CCC` (joint PROSAIL posteriors) | PROSAIL-VAE (self-supervised on unlabeled S2) | Equivalent/better than SNAP BP on `LAI` and `CCC`. | Shows unlabeled S2 reconstruction helps, but priors dictate posteriors and validating `LAI`/`CCC` does not validate `Cw`/`CWC`. |

---

## 2. Detailed Notes on the 5 Newly Read Papers

### 2.1 Hajeb et al. (2023) — *Khuzestan Sugarcane Benchmark* (`1-s2.0-S1569843222003569-main.pdf`)
- **Authors:** Mohammad Hajeb, Saeid Hamzeh, Seyed Kazem Alavipanah, Lamya Neissi (Sugarcane Research & Training Institute and By-products Development of Khuzestan), Jochem Verrelst.
- **Study area:** Amir Kabir Sugarcane Agro-Industrial Zone, Khuzestan (14,000 ha total, ~10,000 ha cultivated in 2020, mostly 25 ha = 1000 × 250 m farms; ~266 mm/yr rain, ~2,788 mm/yr pan evaporation). Directly mirrors `Data/RoI/Farms.geojson` (12,071 ha, 9,965 ha cultivated, ~25 ha farms).
- **Field protocol:** 136 ESUs (3 × 1.83 m = 5.49 m²) collected over 8 dates (15 May – 23 Aug 2020) concurrent with S2A, across 5 varieties and 7 ratoons (PC, R1–R8).
  - `LAI`: destructive, 3 plants/ESU scanned for one-sided leaf area scaled by plant count / `5.49 m²`.
  - `LSM`: leaf **sheaths** detached, oven-dried 80 °C for 24 h: `LSM (% wb) = (FW - DW) / FW × 100`.
  - `LCC`: SPAD-502 (10 samples × 3 readings), converted via Markwell et al. (1995) `Chl = 10^(SPAD^0.265)` then × `893.51` molar mass to µg cm⁻². (Proxy-calibrated, not wet-lab spectrophotometry.)
  - `LNC`: Kjeldahl titration of leaf lamina 3–6 (midrib/veins discarded).
- **Sensor setup:** Sentinel-2A/2B L2A, 10 bands (`B2–B8, B8A, B11, B12`), 10 m bands resampled to 20 m (nearest neighbor) in SNAP.
- **Critical scientific lessons for this thesis:**
  1. **Low-CV `RRMSE` illusion:** `LSM` shows `RRMSE = 2.92%` yet **`R² = 0.40`** (mean) / `0.42` (median). Reporting `RRMSE` alone without `R²` or target CV severely overstates retrieval skill!
  2. **Empirical ceiling in Khuzestan:** Even with 136 concurrent destructive ESUs, single-date empirical S2A `R²` stayed between `0.09` (`LNC`) and `0.42` (`LAI`/`LSM`). That sets realistic expectations for any **uncalibrated / physics-only** retrieval without local field labels!
  3. **High-LAI underestimation:** explicitly documents saturation above `LAI ≈ 4–5` for ANNs.
  4. **Unit firewall:** Do **not** compare BioSpectra's `CWC_green` (kg m⁻² ground, leaf-blade only) or `Cw` (cm) directly against Hajeb's `LSM` (% wb, leaf sheath).

### 2.2 Qiu et al. (2025) — *Weed Layer Confounding in Sugarcane* (`remotesensing-17-02014.pdf`)
- **Setup:** Sugarcane field with an experimental black-material cover masking the weed layer vs bare soil vs unmasked weed layer; tower & UAV hyperspectral measurements; PROSAIL-D (170,000 simulations, spherical LADF) + Random Forest `LAI` inversion.
- **Key findings:**
  - Weed background changed NIR reflectance by **`13.58%` (tower)** and **`42.53%` (UAV)**.
  - Effect is governed by **overstory gap fraction**: severe when **`LAI < 3`** and leaves are erectophile, diminishing sharply once **`LAI > 3`**.
  - Hybrid PROSAIL-based `LAI` inversion performed well over bare soil but **overestimated sugarcane `LAI`** over weed layers.
- **Gap vs our `proposal/identifiability/`:** Qiu et al. physically motivate a **two-layer radiative transfer** treatment; our current linear band-space mixture `(1 - f) R_cane + f R_weed` is explicitly a first-order stress test that ignores multiple scattering between layers and should be cited as such.

### 2.3 Fang et al. (2024) — *Canopy-to-Leaf Down-Scaling for CWC* (`forests-15-01463-v2.pdf`)
- **Core idea:** Rather than inverting canopy CWC directly from reflectance (heavily confounded by structure + soil), analytically down-scale canopy reflectance to leaf reflectance using sunlit-foliage (`PT`) and background (`PG`) viewing probabilities and a multiple-scattering factor (`M`), invert leaf `EWT` via a `PROSPECT`-calibrated `SWI` index, then compute `CWC = EWT × LAI`.
- **Results:** On Hyperion satellite hyperspectral data (2005 synchronous campaign), `SWI`-based `CWC` reached `nRMSE = 15.28%`, adj `R² = 0.77` (`EWT`: `nRMSE = 15.64%`, `R² = 0.64`).
- **Critical caveat:** This works using narrow-band hyperspectral SWIR features (`SWI`) and structural inputs (`clumping`, `crown radius`, `PT`/`PG`). Sentinel-2 MSI has only **two broad SWIR bands (`B11`, `B12`)** and no direct structural probability input; treat down-scaling as an intriguing hyperspectral idea rather than a drop-in S2 solution.

### 2.4 Filho et al. (2025) — *Brazilian Sugarcane PROSAIL fAPAR/CCC* (`2306-6741-agro-16-01-61.pdf`)
- **Setup:** Two rainfed commercial fields (`RB867515` 50.75 ha, `CVSP7870` 48.56 ha) in Goiás, Brazil (2021/22), S2 time series processed to `fAPAR`, `CCC` (via PROSAIL), `NDVI`, and `GNDVI`; 7 leaf-tissue sampling dates.
- **Takeaway & caveat:** Motivates keeping `fAPAR` on the radar alongside `LAI` and `CCC` for sugarcane phenology/nutrient tracking. However, `R² = 0.94–0.97` from 7 temporal points on single cultivar fields measures within-season covariance, **not** cross-field or cross-year predictive accuracy.

### 2.5 Akbari, Hajeb, Jeihouni & Hamze (2025) — *PROSPECT Leaf Sensitivity* (`حاجب علمی پژوهشی.pdf`)
- **Summary:** Persian paper (with English abstract) analyzing one-at-a-time leaf reflectance sensitivity to `LCC`, leaf structure, and leaf water content in `PROSPECT`. Highlights that `PROSPECT` excludes soil background and explicitly directs canopy-scale studies toward `SAIL`/`SLC`. Note: exact unit glyphs around `0.03–0.04` in the English abstract were stripped by PDF text encoding and should be verified visually in the PDF before quoting in thesis prose.

---

## 3. Synthesized Thesis-Direction Implications (Cross-Cutting)

1. **The hardest scientific problem is already visible across both literature and Experiments 01–17:** retrieving pure leaf-level `Cw` (EWT) or `Cm` from 10-band Sentinel-2 alone under varying `LAI`, soil, geometry, and weed layers is strongly ill-posed, whereas canopy-extensive traits (**`LAI`**, **`CCC`**, and **`CWC_green`**) carry much stronger S2 spectral variance — *at the cost of high-LAI saturation (`>4–5`) and weed-layer bias (`LAI < 3`)*.
2. **Real-world Khuzestan expectations must stay calibrated to Hajeb et al. (2023):** if even 136 local ESUs yielded `R² = 0.24–0.42`, an MSc thesis **without** new local field labels cannot credibly claim high absolute accuracy on Khuzestan sugarcane — its defensible contribution must be **methodological** (identifiability mapping, confounding/abstention quantification, fair physical-vs-index baselines, or **relative/temporal change** rather than absolute point estimates).
3. **Target firewall:** never merge `LSM` (% wb sheath moisture, Hajeb 2023), `LWC`, `RWC`, leaf `Cw`/`EWT` (cm), `CWC_green` (kg m⁻², leaf blades only), and whole-plant `VWC` (incl. sugarcane stalks, which hold the majority of standing water!).
4. **Immediate follow-up options after reviewing Experiment 17 outputs:**
   - **Option T1 — Canopy-extensive primary target (`CWC_green` or `CCC` + `LAI`) with selective abstention & weed/soil identifiability:** strongest spectral signal & external `LAI`/`CCC` literature base (Zérah 2024, Ma 2025, Hajeb 2023).
   - **Option T2 — Identifiability, confounding & abstention methodology study (multi-target benchmark):** directly tackles *when* Sentinel-2 fails (low-LAI weeds per Qiu 2025, high-LAI saturation per Hajeb 2023, cross-season SZA swing, missing `MTD_TL.xml` view angles) — scientifically rigorous even with zero new local destructive samples!
   - **Option T3 — Relative seasonal dynamics / anomaly monitoring (cancelling static soil/variety nuisances):** leverages the 93–96 clear S2A/S2B scenes per 2 years (`Data/s2_l2a/`) without claiming unvalidated absolute `g cm⁻²` or `kg m⁻²` accuracy.
