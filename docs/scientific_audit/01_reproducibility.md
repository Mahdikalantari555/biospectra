# Phase A — reproducibility record

**Date:** 2026-12-17 UTC. **Decision: not yet reproducible.** This is an audit of the committed tree at `ca829fa2705a564dc0184fa42a5ad04bd9664329`; no model or historical result was changed. The plan's earlier baseline `1a3c0ca2d58aa92bd9a4d25a3b48a8ae4f6d0ac9` is not in the supplied shallow checkout (`git cat-file -t` failed); no equivalence is asserted. The original `docs/sugarcanertm_hybrid_audit.md` assessed a different uploaded archive, not this tree.

## Method and environment

We extracted committed HEAD using `git archive HEAD | tar -x -C /tmp/biospectra-audit` into an empty directory and used a fresh `/tmp/biospectra-audit-venv`. No untracked local project files were included. Linux x86_64, Python 3.11.2, pip 23.0.1, Node v22.22.3, npm 10.9.8. Python resolved packages are in [python-environment-2026-12-17.txt](python-environment-2026-12-17.txt); local project distributions were omitted. Combined installation succeeded in 39.2 s:

```sh
python -m venv /tmp/biospectra-audit-venv
cd /tmp/biospectra-audit
/tmp/biospectra-audit-venv/bin/pip install './backend[test,prosail-upstream]' \
  './experiments/01_parameter_identifiability[test,prosail]' \
  './experiments/02_constrained_inversion[test,prosail]' openpyxl
```

This shared installation itself exposes a top-level module collision (A05); Experiment 02 tests insert their own source path. On Linux commands below use the above venv's `python` and separate working directories. Times are indicative wall-clock, including Python startup; all exits explicitly noted.

## Reproducibility matrix

| Component and command (from respective directory) | Outcome |
|---|---|
| `backend`: `python -m pytest` | exit 1, 3.09 s: 14 passed, 1 failed. SRF convolution fails because the fallback `np.trapz` is evaluated even when `np.trapezoid` exists, and NumPy 2.4.6 removed `trapz` (A03). |
| `experiments/01_parameter_identifiability`: `PYTHONPATH=src python -m pytest` | exit 1, 1.24 s: 4 passed, 1 failed; Jacobian test uses a three-element input and only two steps (A04). Source was explicitly selected to rule out module collision. |
| Experiment 01: `python src/experiment.py run --demo-srf --samples 30 --seed 42 --out /tmp/audit-exp01` | exit 0, 2.58 s; Gaussian SRF software smoke test only, fixed nuisance synthetic truth. 30/30 retrieved. Cw RMSE 0.0002143 cm; not official SRF or independent validation. `retrieval_metrics.json` SHA-256 `24e946f3d389b30f1ebcc94682e7bf8049193aaa522ee9e6a2335c11225e62aa`. |
| `experiments/02_constrained_inversion`: `python -m pytest` | exit 0, 3.50 s: 18 passed. |
| Experiment 02: `python src/experiment.py run --demo-srf --case A --samples 8 --seed 42 --out /tmp/audit-exp02b` | exit 0, 2.25 s; 8/8 converged, Cw RMSE 0.00018 cm. Oracle LAI, Gaussian demo SRFs, synthetic only. A 3-sample attempt exited 1 (minimum is 8). |
| `frontend`: `npm install && npm run build` | exit 0; install 10.38 s, build 1.24 s; no committed lockfile. Browser use not tested. |
| `sugercaneRTM`: `npm ci` then `npm run build` | install exit 0, 5.12 s; build exit 1, 1.13 s: missing `index.html` (A01). |
| SugarcaneRTM: `./node_modules/.bin/esbuild tools/test_entry.ts --bundle --platform=node --format=esm --outfile=/tmp/biospectra-audit-test.mjs && node /tmp/biospectra-audit-test.mjs` | exit 0; 20 leaf and 14 canopy reference fixtures plus 9 invariants passed; worst RMSE 3.02e-7. Fixture provenance and shared model ancestry constrain independence. |
| SugarcaneRTM: `python tools/generate_data.py` | exit 1, 0.24 s: absolute `/usr/local/lib/python3.13/site-packages/prosail/prospect_d_spectra.txt` missing (A02). |
| SugarcaneRTM: bundle `tools/run_campaign.ts` with same esbuild flags, then `node /tmp/biospectra-campaign.mjs` | exit 1, 14.27 s: computations printed E1–E8, then write failed at `/home/user/tools/data/results.json` (A02). Printed E8 Cw RMSE 0.00290 cm, 83% coverage, consistent with rounded existing report; file was **not** regenerated. No claim of full artifact equivalence. |

The `sweep` command in Experiment 02 README is not present in `--help`; several commands use `/home/mahdi/...`. The linked converted official SRFs and original run outputs are not present. The root ignores converted experiment data and outputs; the tracked SRF template is not an official set. The `studio/` directories are separate archived snapshots and were not individually built or audited. npm reported vulnerabilities during installs; no security assessment is implied by this scientific audit.

Raw rerun output for the three Python suites, fixture checks, SRF probe, and failed-to-save campaign is retained in [`evidence/`](evidence/). The raw campaign output includes its final failure; timing lines and temporary paths are environment-specific.

## Input inventory and checksums

| Input | Availability / provenance | SHA-256 |
|---|---|---|
| `sugercaneRTM/tools/data/s2_srf_v4.xlsx` | Tracked workbook labeled ESA v4; original authoritative download chain not independently verified. S2A used in embedded operator. | `1a9edc27d692a570911a460d589f188da0fc3e27f0b0bd1ad322059c380519b0` |
| `sugercaneRTM/src/data/sentinel2Srf.ts` | generated, embedded S2A 1 nm curves | `e6c6bd5496e27979534ca56874401948926925fb618dcd866d3a257b36dfdb83` |
| `sugercaneRTM/src/data/validationFixtures.ts` | bundled expected reference values; generator requires prosail package and nonportable paths | `b99b464ec0f987cd6c988621528a4302ff589a91fee93b48ff94b4dba664dc78` |
| `sugercaneRTM/src/data/prospectSpectra.ts` | bundled absorption coefficients attributed to prosail 2.0.5 | `32abd4377c10442fa1bd86d68a6a6dc496e9c37b802a3f1871835eae65464e08` |
| Experiment 01/02 S2A/B/C converted CSVs and historical output | Not in committed tree; Experiment 01 RESULTS names a secondary mirror, not primary ESA. | unavailable |
| Public leaf spectra and local sugarcane field observations | Not supplied with audited experiments. | unavailable |

`package-lock.json` is tracked for SugarcaneRTM, not the frontend or Python projects. Wide dependency ranges mean the freeze records *this run*, not a lock or proof of the environment used in old reports. The independently authored SRF probe and its results are in [02_scientific_assessment.md](02_scientific_assessment.md). See [findings.csv](findings.csv) for evidence, impact, action and pass criteria. Finding statuses in the register reflect subsequent verified follow-up; this document records the original baseline outcomes.
