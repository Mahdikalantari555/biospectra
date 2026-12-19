# Experiment SRF follow-up — 2026-12-17

Scope is the two PROSAIL experiments, not the side project SugarcaneRTM. The two SRF source files are kept locally and excluded from Git by user request; obtain them separately before reproducing the conversion. This supplements rather than rewrites the historical baseline audit.

## Data and integrity

The two SRF files found in Dropbox are recorded in [`data/sentinel2_srf/README.md`](../../data/sentinel2_srf/README.md), with SHA-256, Dropbox hashes and limitations. Both local Dropbox content hashes matched metadata; the detector archive passed `unzip -t` and contains exactly the S2A, S2B and S2C XML files. No PDF was copied. The exact bytes have not been independently checked against an official download. Historical Experiment 01/02 results used different SRFs and were not reproduced or modified.

## Conversion and verification

On Linux with Python 3.11.2, NumPy 2.4.6, pandas 3.1.2, SciPy 1.17.1, openpyxl 3.1.5, prosail 2.0.5, and pytest 9.2.0:

```bash
python experiments/01_parameter_identifiability/tools/convert_srf_v5.py --out-dir /tmp/biospectra-srf-v5
(cd experiments/01_parameter_identifiability && PYTHONPATH=src python -m pytest -q)
(cd experiments/02_constrained_inversion && PYTHONPATH=src python -m pytest -q)
```

Conversion exited 0. S2A/B/C generated CSV SHA-256 were respectively `ab0b7dc38d3a3d13675e31376a4117ce14add205d5099920d0cb18a651a33ebe`, `550ead638e55a1d4ba40d662c7c14b2bf19c88ea154d2a5fe2aee492cde537cf`, and `0016294ef0ff1180151839c28855d63812d93931db3c507295a9c2ed925c75cc`. Each has ten bands and every 1 nm sample from 400–2500 nm. The converter rejects missing/invalid cells, nonzero band response outside the simulated range, incomplete grids and overwriting. The automated test compared every converted response against the supplied workbook and the actual experiment's integration for constant and linear spectra, separately for all three platforms, using a weighted-sum check (absolute tolerance 1e-12). This is a numerical/input consistency check, **not** official provenance or real-data validation.

Experiment 01: 6 passed, including the new test; the old malformed finite-difference test now tests all three Jacobian columns and rejects a mismatched step vector (A04 fixed). Experiment 02: 18 passed. Openpyxl issued an unsupported-extension warning when opening the workbook; its response cells were read and compared, but workbook graphics/unsupported extensions were not evaluated.

## Small end-to-end runs

Experiment 01 ran separately for S2A, S2B, S2C with `--srf /tmp/biospectra-srf-v5/srf_s2[a|b|c]_msi_v5.csv --samples 8 --seed 42` and distinct `/tmp/biospectra-v5-smoke-*` outputs: each exited 0 and retrieved 8/8 cases. Experiment 02 ran:

```bash
cd experiments/02_constrained_inversion
python src/experiment.py --srf /tmp/biospectra-srf-v5/srf_s2a_msi_v5.csv \
  run --case A --samples 8 --seed 42 --out /tmp/biospectra-v5-exp02-ok
```

It exited 0, converged 8/8 and printed Cw RMSE 0.00013 cm. `--srf` after `run` is rejected by the existing parser; the tested command puts it before `run`. These are same-model, fixed-nuisance/oracle-LAI software smoke tests, not comparative science, field accuracy, uncertainty validation or a replacement for the historical 300-case experiments. The converter does not process detector XMLs. Reproducibility and scientific gates remain open.
