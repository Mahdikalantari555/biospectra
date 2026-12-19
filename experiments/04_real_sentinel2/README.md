# Experiment 04 — Fast Sentinel-2 canopy water retrieval

## Purpose

Estimate **leaf-canopy water content (CWC, kg m-2)** from Sentinel-2 L2A
reflectance using a compact surrogate trained on synthetic PROSAIL-D spectra.
PROSAIL is used during one-time model training; it is **not** called for each
real image pixel. Real-image inference is vectorized by raster block.

This is a paper-inspired implementation of Ma et al. (2025), not an exact
reproduction. The reference study used a small one-hidden-layer ANN ensemble
and Sentinel-2 red, NIR, SWIR and NDII information. This implementation uses
B4, B8A, B11, NDII and scene-angle cosine features, with twelve five-neuron
MLPs by default. Synthetic parameter sampling currently uses the repository's
PROSAIL parameter bounds; it does not reproduce the paper's TRY/OSSL sampling.

**Interpretation:** CWC is foliage water content. It does not represent water
stored in sugarcane stalks or sheaths. The model's ensemble spread is a
between-network diagnostic, not a calibrated prediction interval.

Reference: Ma et al. (2025), *Satellite canopy water content from Sentinel-2,
Landsat-8 and MODIS: Principle, algorithm and assessment*,
Remote Sensing of Environment 326, 114801.
DOI: https://doi.org/10.1016/j.rse.2025.114801

## 1. Install

    python -m pip install -e ".[test]"

## 2. Prepare the real Sentinel-2 stack

Required band order and common grid:

    B2, B3, B4, B5, B6, B7, B8, B8A, B11, B12

The script divides by the product quantification value and applies
BOA_ADD_OFFSET only when supplied in an explicit JSON file. Do not apply
offsets twice. Check the scene processing baseline and product metadata first.

View zenith and PROSAIL relative azimuth are mandatory arguments. The script
never silently substitutes zero for missing view geometry.

    python prepare_stack.py /path/to/scene \
      data/scene_20m_boa.tif data/scene_geometry.json \
      --view-zenith 5.0 --relative-azimuth 120.0

If the product has non-zero per-band BOA offsets, provide their signed DN
values, for example:

    {
      "B2": -1000, "B3": -1000, "B4": -1000, "B5": -1000,
      "B6": -1000, "B7": -1000, "B8": -1000, "B8A": -1000,
      "B11": -1000, "B12": -1000
    }

    python prepare_stack.py /path/to/scene \
      data/scene_20m_boa.tif data/scene_geometry.json \
      --offsets-json /path/to/boa_offsets.json \
      --view-zenith 5.0 --relative-azimuth 120.0

The example values are illustrative only. Use actual product metadata.
SCL is not used as a hard mask; validity checks cover NoData, finite values and
reflectance range [-0.1, 1.2]. All bands must be co-registered to the B5 20 m grid.

## 3. Train the surrogate once

Training generates synthetic Sentinel-2 observations by convolving PROSAIL-D
spectra with the repository's Sentinel-2 MSI SRF. Default training follows the
reference paper's sample-count scale (80,460 simulations; 2/3 train, 1/3
synthetic holdout). The twelve small MLPs are saved as one reusable artifact.

    python src/train_surrogate.py \
      --srf ../../experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
      --out models/cwc_surrogate.joblib

Surrogate training is a one-time CPU step; retain the .joblib model and its
.training.json report for subsequent scenes. The optional LUT benchmark below
also calls PROSAIL to construct its own lookup table and independent holdout. Training metrics describe agreement with held-out synthetic
PROSAIL samples only. They are not real-scene accuracy metrics.

For a quick software-only model build, a smaller synthetic set can be used:

    python src/train_surrogate.py \
      --srf ../../experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
      --out models/cwc_smoke_model.joblib --samples 600 --ensemble-size 3

Do not use a reduced smoke model for scientific production maps.


## 3A. Optional CPU LUT benchmark

The LUT branch is a **benchmark**, not a replacement for the production MLP
path. It creates exactly 80,460 synthetic entries by default, using the same
PROSAIL-D forward model, Sentinel-2 SRF and seven input features as the
surrogate. Each entry stores its feature vector and leaf-canopy CWC target.
Retrieval uses standardized 1-nearest-neighbour search with SciPy's CPU
`cKDTree`; no GPU is required.

The benchmark then generates an independent 5,000-case synthetic PROSAIL-D
holdout and evaluates both the LUT and the already-trained Experiment 04 MLP
on that **same holdout**. It reports MAE, RMSE, R², index-build time, lookup
time/throughput, MLP prediction time/throughput, mean neighbour distance and
LUT array size. It saves `cwc_lut.npz` and `benchmark.json`.

```bash
python src/lut_benchmark.py \
  --srf ../../experiments/shared/sentinel2_srf_v5/srf_v5_s2a_msi.csv \
  --model models/cwc_surrogate.joblib \
  --out outputs/lut_vs_mlp
```

Optional controls: `--samples 80460`, `--test-samples 5000`, `--seed 42`.
The default LUT contains 80,460 entries; reducing this is useful only for
software smoke tests, not the agreed benchmark. LUT construction and holdout
generation require additional PROSAIL CPU time. The saved NPZ can be reused
for later analyses, although this first benchmark command rebuilds it.

**Fairness and interpretation:** both methods receive identical independent
holdout feature vectors and are scored against the same synthetic CWC truth.
The MLP artifact was trained separately, while the LUT has 80,460 entries.
This tests interpolation/retrieval behavior within the PROSAIL simulation
domain; it is not field validation or evidence of real Sentinel-2 accuracy.
The current LUT is 1-NN only; k-NN averaging, radius rejection and uncertainty
calibration are intentionally outside this first benchmark.

## 4. Run modes

There are exactly two image-processing modes. Smoke samples at most twelve
valid pixels and checks the end-to-end software/output contract. Full processes
every valid pixel using block-wise, vectorized inference; there is no 1,000-pixel
cap or hidden pilot mode.

### Smoke

    python src/experiment.py --mode smoke \
      --reflectance data/scene_20m_boa.tif \
      --model models/cwc_smoke_model.joblib \
      --geometry data/scene_geometry.json \
      --out outputs/scene_smoke

### Full

    python src/experiment.py --mode full \
      --reflectance data/scene_20m_boa.tif \
      --model models/cwc_surrogate.joblib \
      --geometry data/scene_geometry.json \
      --out outputs/scene_full

Output directory must not already exist. Full mode reads and predicts one
raster block at a time; it does not allocate the complete ten-band scene or
one optimizer object per pixel. Progress reports processed valid pixels and
throughput.

## 5. Outputs

cwc_retrieval.tif contains five bands:

1. CWC_kg_m2_leaf — surrogate estimate of foliage canopy water content.
2. CWC_ensemble_SD_kg_m2 — between-network spread; not calibrated uncertainty.
3. NDII — (B8A - B11) / (B8A + B11).
4. MSI — B11 / B8A.
5. NDVI — (B8A - B4) / (B8A + B4).

Five quick-look PNGs and run_metadata.json are also written. Unprocessed and
invalid pixels are NoData. Smoke outputs contain only the sampled pixels.

## 7. Scientific limits

- The surrogate approximates PROSAIL-D over the synthetic parameter ranges. It
  does not remove PROSAIL structural error or the ill-posedness of optical
  retrieval.
- The model is trained on generic parameter bounds, not a sugarcane-specific
  field-calibrated distribution. Regional/crop transfer must be evaluated.
- Scene-mean geometry is treated as constant across the raster. Detector-level
  and pixel-level angular effects are not represented.
- Optical CWC mainly represents green foliage water; it does not retrieve total
  plant water in sugarcane stalks/sheaths.
- Synthetic validation, spectral consistency and index maps are not independent
  field validation. Do not report synthetic RMSE as real satellite CWC RMSE.
- Independent leaf EWT/LAI or canopy CWC references are still required for
  quantitative accuracy claims.

## 8. Tests

    pytest -q tests
