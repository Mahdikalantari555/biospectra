# Experiment 09 — Sentinel-2 L2A transfer

Input is an explicit JSON mapping of the ten source band rasters to files, a product metadata JSON, optional SCL raster, frozen Experiment 06 candidate/baseline and Experiment 08 detector bundle. The B11 raster defines the native 20 m analysis grid. Other bands are warped once to that grid (bilinear; SCL nearest). BOA reflectance is calculated exactly once as (DN + BOA_ADD_OFFSET) / QUANTIFICATION_VALUE.

Example:
```bash
micromamba run -n geo python experiments/09_real_sentinel2/src/experiment.py --bands-json bands.json --metadata product_metadata.json --scl SCL_20m.jp2 --detector detector_bundle.npz --out experiments/09_real_sentinel2/outputs/scene_<id>
```
Metadata must include product_id, sensing_time, platform (S2A/B/C), processing_baseline, quantification_value and offsets for every band. Outputs: accepted CWC, domain score, NDMI and reason rasters plus run metadata. A local inventory can be printed with `--inventory /path/to/data` (still requires other CLI arguments at present). Outputs are exploratory only; no CWC ground truth is assumed.
