# Experiment 43 — Brazil sugarcane (4TU) transfer test

Status: **Executed and reviewed 2027-01-01.** Transfer test only; no
Khuzestan accuracy claim; no retraining on Brazil; no pixel masking;
Landsat CCC not quoted.

## Question
Does the synthetic-trained PGML Landsat path (Exp36/37 procedure) and the
frozen Sentinel-2 D+nob11 bundle (Exp35) transfer to independent sugarcane
ground data from another continent, and what does the ground "water content"
actually measure?

## Data
- 4TU.ResearchData article 12688730, "Sugarcane ground reference data over
  four fields in São Paulo state, Brazil, taken in 2014 and 2015"
  (Capivari, approx. -22.889, -47.511). data.zip 3,271,607,609 B,
  md5 b25081a6f7846242cf3d037a0f59f3e9 verified; readme.pdf 1,477,866 B,
  md5 f95ea53f8eaea05197b0e50183b00993; fields.kml 49,555 B,
  md5 ab7d090e303e29c396cc41c942b05319. Raw data outside Git at
  `~/workspace/RS/Thesis/data/brazil-sugarcane-4tu/`; only measurement
  tables extracted.
- Ground method (readme): 4 whole plants cut at ground level; leaves
  stripped from stalks and weighed separately; shredded subsamples of leaf
  and stalk weighed, oven-dried 65 °C / 72 h. "Wet matter content" =
  1 − dry/fresh of the subsample: wet-basis water fraction (%), separately
  for leaf, stalk and whole plant. It is **not** CWC or EWT by itself.
- Constructed leaf CWC (kg/m²) = (leaf fresh mass of 8 canes / 8) × leaf
  wet fraction × cane density (stalks/row/m) / row spacing (m).
  Row spacing is not stated in the readme; the LAI-validation plot is two
  rows at 0.9 + 1.5 m over 2.4 m width → paired rows, mean 1.2 m assumed;
  sensitivity at 1.0/1.5 m reported (ground CWC scales as 1/spacing).
  EWT (g/cm²) = 0.1 × CWC / LAI where same-date LAI exists. Whole-plant
  water per area (incl. stalk) constructed only for definition contrast.
- 10 ESUB destructive records, 2014-11-19 … 2015-10-27, fields F1/F2/F3/F5
  (F5 = readme's F4, 59 ha 9th cycle; processed table numbers it 4).
  GPS coords from Biophysics_processed_detailed.xlsx Sheet3.
  2015-01-29 F2 leaf/stalk total mass is NA → leaf CWC not constructible
  (n=9). The 2015-10-27 sheet header says "20150927 collected"; file name,
  photo layer and processed table agree on 2015-10-27 → treated as typo.
  Outliers are **not** removed by the dataset (readme) and not by us:
  2015-09-18 F1-ESUB2 leaf fresh 9.11 kg/8 canes → CWC 7.21 kg/m²,
  EWT 0.210 g/cm² (physically implausible; probable recording error).
  Dec-2014 F1 records and 2015-10-27 F2 also imply EWT 0.045–0.055 g/cm².
  A physical-QC subset (EWT ≤ 0.035 g/cm² or LAI missing, n=5) is reported
  alongside all records; nothing is silently dropped.
- Imagery: Microsoft Planetary Computer STAC, windowed COG reads.
  Landsat 8 C2 L2: 41 scenes paths 219/220 row 076, Oct 2014–Oct 2015.
  Nearest clear scene within ±32 d (clear = QA_PIXEL bit 6, 3×3 median at
  ESU, ~90×90 m support); |dt| ≤ 16 d subset also reported. Bands
  blue/green/red/nir08/swir16/swir22, reflectance 0.0000275·DN − 0.2;
  LST from lwir11, 0.00341802·DN + 149.0 K.
  Sentinel-2 L2A 2015: only 2015-08-24 (74% cloud) and 2015-10-03
  (~100% cloud) over the fields; L1C none. Frozen D+nob11 run on those
  dates as secondary check only.
- Model: Exp36/37 Landsat procedure unchanged — 4-member MLP ensemble
  trained on paired PROSAIL synthetic (seed0=99), analytic blend 0.25,
  LUT-neighbour uncertainty, flag recalibrated on synthetic split
  (seed0=7; coef [0.513, 0, 0.087, 0], synthetic 90% coverage 0.92).
  Training on synthetic is the frozen procedure, not retraining on Brazil.

## Results (Landsat 8, leaf CWC kg/m²)
| subset | n | RMSE | bias | slope | Spearman | 90% coverage |
|---|---|---|---|---|---|---|
| all records | 9 | 2.431 | −1.366 | 0.030 | 0.77 | 0.11 |
| \|dt\| ≤ 16 d | 5 | 1.154 | −0.821 | 0.004 | 0.10 | 0.20 |
| physical-QC EWT | 5 | 0.421 | −0.397 | 0.484 | 0.90 | 0.20 |

- Predictions 0.17–0.53 kg/m² (QC mean 0.22) vs constructed ground
  0.39–0.95 (QC mean 0.62): systematic underestimation by roughly half on
  plausible records, with correct ranking (Spearman 0.90, QC). Flag shares
  good/caution/uncertain = 40/30/30%; intervals do **not** cover the
  Brazil ground values (coverage 0.20 QC) — the synthetic-calibrated
  uncertainty does not transfer as-is.
- Row-spacing sensitivity (all n=9): spacing 1.0 m → bias −1.703,
  RMSE 2.962; 1.5 m → bias −1.029, RMSE 1.901. Even the widest plausible
  spacing does not close the gap.
- Whole-plant water (with stalk) is 2.3–10.4 kg/m², mean 7.98 — an order
  of magnitude above leaf CWC; comparing the model to it would be a
  definition error (bias −7.60). This is the same leaf-vs-total trap as
  microwave VWC datasets.
- LST at matchups 22.0–44.2 °C. LST vs predicted CWC Spearman −0.15
  (n=10), vs ground leaf CWC −0.33 (n=9), vs leaf wet % +0.48: no usable
  LST–CWC relation at this n; seasonal confounding dominates.
- NDWI vs ground Spearman 0.78, NDVI 0.40 (n=9, outlier-influenced).
- Sentinel-2 frozen D+nob11: 2015-08-24 (74% cloud) F2 pred 0.124 vs
  ground 0.489, flag good; 2015-10-03 (~100% cloud) preds 0.61–0.90 with
  flag uncertain and rmse_hat 0.31–0.38 — flag correctly rejects cloud,
  but there is no clear-sky Sentinel-2 matchup, so no S2 transfer number.

## Interpretation
What is supported: ranking of leaf-water variation transfers (QC
Spearman 0.90); absolute level does not — predictions sit ~0.4 kg/m²
below constructed Brazil leaf CWC and synthetic 90% intervals under-cover
badly. Candidate causes, not separable at n=5–9: (1) definition — stripped
"leaves" may include sheath and senesced leaf water that PROSAIL green-leaf
Cw×LAI excludes; (2) row-spacing assumption (bounded above, insufficient
alone); (3) real domain gap (variety, structure, soil, atmosphere) of the
Khuzestan-tuned synthetic; (4) temporal offsets up to 27 d and 90 m support
vs 8-cane samples; (5) noisy ground records (documented outliers).
What is **not** supported: any Khuzestan accuracy number, any claim that
the frozen bundle is field-validated, or LST as a CWC proxy here.
Next: SMAPVEX16 leaf-only component (Manitoba 2016) as the cleaner
transfer test; BELSAR / Bulgaria wheat (open, likely whole-plant
definition); Hassanpour Tabriz maize (exact CWC=EWT×LAI definition, not
public — author request).

## Run record
- Command: `~/workspace/RS/Thesis/data/priors-env/bin/python -u
  experiments/43_brazil_sugarcane_transfer/src/exp43.py`
  (geo env unavailable on this machine; priors-env Python 3.12.3,
  NumPy 2.5.5, pandas 3.1.2, scikit-learn 1.10.0, SciPy 1.18.1,
  rasterio 1.5.2). Exit 0, runtime 750 s. Sentinel-2 leg rerun separately
  with GDAL_HTTP_UNSAFESSL=YES after an SSL chain error on the ESA blob
  host; results merged into summary.json. Figure regenerated by
  `src/make_fig.py` from saved CSVs and visually checked.
- Outputs (local, ignored): outputs/ground_constructed.csv,
  outputs/matchups_landsat.csv, outputs/matchups_sentinel2.csv,
  outputs/summary.json, outputs/run.log;
  figures/fig1-fa-brazil-transfer.png.
