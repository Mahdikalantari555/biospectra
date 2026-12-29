# Experiment 35 — Frozen inference bundle for locked D + nob11_rhat (wave 7, 2026-12-29)

Freezes the Exp34 locked version (arm D `full_physical_dropout_aug` +
flag variant `nob11_rhat`) into a standalone inference bundle and
verifies it reproduces the Exp34 numbers exactly. No retraining, no
calibration refit.

- **Bundle**: `outputs/bundle/pgml_d_nob11_bundle.npz` (9,000,236
  bytes, sha256 in manifest; kept in `outputs/`, not committed) +
  `outputs/bundle/manifest.json`; identical manifest committed at
  `bundle_manifest.json` (hashes, seeds, versions, load command,
  honest gaps).
- **Loader**: `src/inference.py` — standalone (numpy + scipy only),
  verifies the bundle sha256, never drops/masks a row.
- **Chain**: Exp29 input guard → 4 PGML members (seeds 700–703,
  blend 0.25) → LUT layer (71,825-row own-training reference, shape
  transform, k=40) → CWC uncertainty `nob11_rhat` (from Exp34
  `flag_ab.csv`), CCC base calibration (Exp34 `summary.json`; flag
  A/B refit only CWC) → flag thresholds 0.12/0.18 kg/m².
- **Verification**: separate-process load (max diff 0.0), synthetic
  reproduction exact (clean RMSE 0.127439…, pooled coverage
  0.900756, B11 coverage 0.8152, physical wet coverage 0.819),
  smoke test on the 4 sample dates only (21,462 blocks/date, zero
  NaN, zero masked; August uncertain: farms 48.62%, bare 0.26%,
  winter-cereal candidate 0.22%, rice-like candidate 67.31%).
  Acceptance 9/9 predeclared in `FINDING.md`; 4 tests passed.

Rules: no field/crop accuracy claim; SL2P not used; no masking;
Hajeb/Landsat untouched; phenology candidates only, rice-like values
not quotable; no push; full 96-date product not produced.

## Use

```python
import sys
sys.path.insert(0, "experiments/robustness/35_frozen_bundle_d_nob11/src")
from inference import load_bundle
model = load_bundle("experiments/robustness/35_frozen_bundle_d_nob11/outputs/bundle")
out = model.predict(x)   # x (n,10): B2,B3,B4,B5,B6,B7,B8,B8A,B11,B12
# out["cwc"], out["ccc"], out["cwc_lo"], out["cwc_hi"], out["flag"], ...
```

## Rebuild / verify

```bash
~/workspace/RS/Thesis/data/priors-env/bin/python \
  experiments/robustness/35_frozen_bundle_d_nob11/src/run_exp35.py
~/workspace/RS/Thesis/data/priors-env/bin/python -m pytest \
  experiments/robustness/35_frozen_bundle_d_nob11/tests -q
```

Sequential CPU only; BLAS thread caps = 2. Runtime 24.0 s.

## Outputs

- `outputs/bundle/` — frozen bundle npz + manifest (local only).
- `outputs/summary.json` — reproduction, acceptance, smoke diffs.
- `outputs/reproduction_metrics.csv` — per-scenario bundle metrics.
- `outputs/smoke_by_group.csv` — sample-date group summaries.
- `outputs/smoke_predictions_*.npz` — per-date block predictions.
- `figures/fig1-fa-frozen-bundle.png` — Persian reproduction + flag
  shares figure.
- `FINDING.md` — question, predeclared design/acceptance, results.
