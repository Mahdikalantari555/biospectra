# Next-agent handoff — Proposal CWC v0.3 implementation

**Repository:** `Mahdikalantari555/biospectra`  
**Current baseline:** `main` (see current remote HEAD; this handoff is committed alongside the code state)  
**Scientific authority:** `docs/proposal/PROPOSAL_CWC_v0.3.md`  
**Execution order and gates:** `docs/proposal/LOCAL_AGENT_RUNBOOK_CWC_v0.3.md`

## Copy/paste agent prompt

You are the autonomous scientific software engineering agent continuing implementation of the complete code scope in `docs/proposal/PROPOSAL_CWC_v0.3.md`. The proposal is the scientific source of truth. Read it fully, then read this handoff, the Runbook, `AGENTS.md` if present, all experiment FINDING/README files, and recent Git history before editing.

### Non-negotiable project constraints

1. Preserve the proposal's scientific objective and gates H1–H7. Do not silently change the target definition, data split, evidence level, or claims.
2. Owner-selected operational sources (2026-12-21):
   - Sentinel-2 MSI L2A from Microsoft Planetary Computer, via the existing interactive downloader in `Mahdikalantari555/thesis_implementation/scripts/download_sentinel2_interactive.py` and GeoDataEngine. Reuse it; do not build a parallel MPC downloader.
   - Open-Meteo Archive as the primary daily weather forcing source: mean/min/max temperature, precipitation, FAO-56 ET0 and shortwave radiation. ERA5-Land is optional comparison/fallback, not the primary dependency.
   - These are owner-selected input-source changes to the proposal's HLS/ERA5 wording; they do not change the scientific hypotheses or model architecture.
3. Keep CPU/laptop compatibility. Use the existing `micromamba geo` environment and Python 3.11 for local runs. Do not start expensive full experiments without checking resource/time requirements and existing output paths.
4. Never invent view geometry, ground truth, data availability, metrics, or citations. If required metadata is absent, fail closed and record the blocker.
5. Keep synthetic, CI, mock, and real-data evidence explicitly separate. A green CI run does not pass a scientific gate.
6. Do not commit raw/private datasets, credentials, Earthdata tokens, or large generated model/data artifacts unless the repository policy explicitly permits them.
7. Follow repository Git policy: main-first for routine changes; meaningful atomic commits; inspect full diff; run relevant tests; push and verify the remote SHA. No force-push or history rewrite.

### Current implemented foundation

- F0: `experiments/10_data_feasibility/` contains public-source inventory/download and point-level S2 matchup candidate logic. F0 has **not** been executed against the user's credentials/local data and has **not** passed its scientific gate.
- F1: `experiments/11_retrieval_mlp/` and `biospectra.retrieval.MLPEnsemble` implement the compact 12-member, 5-hidden-neuron LAI/Cw MLP, trained on PROSAIL-D synthetic samples with train/validation/locked-test split. Existing smoke is intentionally underpowered; it is not Ma et al. reproduction or field validation.
- F2: `experiments/12_twin_identifiability/` and `biospectra.temporal.identifiability` implement local sensitivity/rank diagnostics. Current runner is a simplified process-model twin, not the proposal's PROSAIL-rendered observation twin.
- F3: `biospectra.temporal.state_space` and `kalman.ekf_rts_smoother` implement the three-state process and EKF/RTS. Synthetic gaps and partial observation channels are tested. Process parameters remain illustrative; no real parameter fitting or H2–H5 validation is complete.
- Irrigation: `experiments/15_unknown_irrigation/` tests local sensitivity to one hidden pulse with all other process inputs fixed. It is not a field irrigation detector. Do not overwrite or rename this legacy experiment.
- F4: `biospectra.temporal.abstention` and `experiments/14_abstention/` implement validation-only empirical risk thresholding and synthetic diagnostics. It is not conformal prediction and does not guarantee risk control.
- F5: `studio-app/backend/src/biospectra/satellite/sentinel2.py`, `temporal/meteorology.py`, and `experiments/15_khuzestan_deploy/prepare_inputs.py` provide Sentinel-2 L2A + Open-Meteo input preparation. The adapter harmonizes 10 bands plus SCL on a 20 m union grid, bilinear-resamples reflectance, nearest-neighbour-resamples SCL, stores QA and separate satellite/weather time axes, and preserves CRS/affine/grid metadata and geometry missingness.
- F5 CI: workflow `.github/workflows/f5-input-adapters.yml`; run [50743529376](https://github.com/Mahdikalantari555/biospectra/actions/runs/50743529376) passed **9 tests** on Python 3.11.18. Synthetic fixtures only.
- F5 blockers: adapter has not been run on the user's three real downloaded scenes; live Open-Meteo not tested; view zenith/azimuth may be absent from retained MPC STAC properties; same-day multiple tiles are rejected and require explicit mosaic; no retrieval/assimilation/map-export pipeline exists yet.

### Required continuation, in strict order

**A. Reconnaissance and baseline**
- Inspect latest `main`, full recent diffs, status, workflows, package extras, tests, and all FINDING files.
- Run the full existing backend test suite and experiment smoke runners where feasible; report actual results.
- Do not overwrite the user's local three-scene downloads or any existing experiment output.

**B. Complete F0 software and local execution readiness**
- Audit every dataset and variable against the exact proposal references and source metadata. Preserve source URL/DOI/license/version/checksum/units/spatiotemporal support.
- Complete pixel/support-level S2 SCL QA for the ±2-day SMAPVEX16 matchups; footprint presence alone is insufficient.
- Verify GROUNDED EO CRO/GRA repeated-site/date selection, SMAPVEX16 variable semantics and VWC-vs-leaf-CWC target mismatch, and AmeriFlux Ne1/Ne2/Ne3 access/data availability.
- Add Open-Meteo forcing inventory for relevant sites; keep ET tower data as functional evidence only.
- Produce numeric match counts and a transparent F0 Gate decision only after real execution. If direct CWC reference is absent/incompatible, state H1 is untestable rather than relabel VWC as leaf CWC.

**C. Complete F1**
- Audit PROSAIL-D forward model, SRF mapping, units and priors against the full Ma et al. paper and official SRFs. Reproduction claims require matching preprocessing, band selection, priors and split; otherwise call it a reconstruction inspired by Ma.
- Add locked real-data evaluation only after F0 PASS: same samples/masks/splits for MLP, NDMI and SNAP; site/date-aware bootstrap; LAI/Cw/CWC metrics and explicit target mismatch.
- Keep synthetic model artifacts and real evaluation artifacts separate. Do not touch locked test during tuning.

**D. Complete F2 PROSAIL-rendered twins**
- Render daily [LAI,Cw,S,I] truth through PROSAIL-D and the correct Sentinel-2 observation operator/SRF.
- Add independent sensor noise, clouds, missing dates, forcing errors and process-parameter misspecification.
- Include dry-down, wet/rain, irrigation pulses and negative controls; assess local and broader identifiability with scaled singular values/profile diagnostics.
- Determine whether Cw, S and irrigation are separable. Apply the proposal's kill criterion honestly.

**E. Complete F3 temporal assimilation**
- Freeze explicit process equations/parameters and units from the proposal.
- Build a reusable daily forcing/observation join that maps irregular S2 retrievals to daily forcing without interpolating reflectance.
- Support per-observation covariance (retrieval ensemble dispersion is not calibrated uncertainty), partial missing channels, state constraints, PSD checks, innovation diagnostics and RTS smoothing.
- Fit static parameters only on train/validation with identifiability checks. Implement harvest/cut reset only with a defensible rule.
- Benchmark vectorized/chunked execution on CPU; do not implement an unbenchmarked slow per-pixel Python loop for 32 farms.
- Evaluate H2/H3 on their specified references and H4/H5 only as functional consistency, not CWC ground truth.

**F. Complete F4 abstention**
- Implement independent reason codes for cloud/shadow/water, OOD, innovation anomaly and bare soil.
- Calibrate all thresholds on validation only; report held-out coverage-risk curves and site/time dependence.
- Do not claim conformal or 90% coverage unless the exact preconditions and proposal's sample-size gate are satisfied.

**G. Complete F5 deployment**
- First inspect the three existing local Sentinel-2 scenes from the thesis downloader; verify actual filenames, MTL fields, scale, CRS, transforms, SCL values and acquisition dates.
- Resolve view geometry from official metadata/angle grids. If view azimuth is unavailable, do not impute it; determine whether a validated observation-operator alternative exists.
- Add deterministic same-day tile mosaicking if needed. Validate union-grid behavior, crop to farm boundaries, and preserve CRS/transform/nodata.
- Integrate the frozen retrieval artifact, OOD/reason codes, daily EKF/RTS, CWC/uncertainty outputs and irrigation flags only if F2 supports them.
- Produce GeoTIFFs with CRS, affine, nodata, units, timestamps and provenance; CSV/Parquet farm/time summaries; run metadata with commit/config/data hashes, versions, seed, runtime and peak RSS.
- Run the frozen model on the 32 KSC farms only after F1–F4 gates and artifact/config freeze. H7 is plausibility/transfer evidence only; no local truth means no accuracy claim. Apply the <30% acceptance kill criterion unchanged.

**H. Final integration**
- Add end-to-end synthetic integration tests and a CPU smoke command that runs from an input bundle to output products.
- Update each experiment's README/FINDING with status: implemented, tested, executed, reviewed, gate decision; never conflate these states.
- Update `docs/proposal/LOCAL_AGENT_RUNBOOK_CWC_v0.3.md` if command paths or contracts change.
- Run tests, static checks, full diff review, commit, push to GitHub and verify remote HEAD. Do not stop after creating files without committing/pushing.

### Immediate next action

Start by running the local baseline tests in the owner's `micromamba geo` environment, then inspect the three existing Sentinel-2 downloads and resolve view geometry. Do not start the full 80,460-sample training or any real F5 deployment until F0/F1–F4 gates allow it.
