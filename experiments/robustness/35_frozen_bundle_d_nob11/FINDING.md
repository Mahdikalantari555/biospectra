# Experiment 35 — Frozen inference bundle for locked D + nob11_rhat (wave 7, 2026-12-29)

Status: **Executed 2026-12-29** (wave 7; design/acceptance below
predeclared ~07:10 Asia/Tehran before running). Command:
`~/workspace/RS/Thesis/data/priors-env/bin/python
experiments/robustness/35_frozen_bundle_d_nob11/src/run_exp35.py`
(BLAS caps = 2, sequential), exit 0, runtime 24.0 s; tests 4 passed
(`-m pytest experiments/robustness/35_frozen_bundle_d_nob11/tests -q`).
Interpreter: priors-env Python 3.12.3 (numpy 2.5.5, pandas 3.1.2,
scipy 1.18.1, sklearn 1.10.0, matplotlib 3.11.2); `geo` verified
unavailable (`~/micromamba/envs` absent), as in Exp33/34. Bundle:
`outputs/bundle/pgml_d_nob11_bundle.npz`, 9,000,236 bytes (~8.6 MiB,
mostly the 71,825-row LUT reference), sha256
`0d589e547d804e55dd3f73f211e578bd5276a27efda070686f51b786dceed7b3`,
kept in `outputs/` and NOT committed; manifest committed at
`bundle_manifest.json` (identical copy in `outputs/bundle/`).
Outputs: `outputs/{summary.json,reproduction_metrics.csv,
smoke_by_group.csv,smoke_predictions_2020{0301,0405,0828,1017}.npz,
subprocess_sample.npz,run.log}`,
`figures/fig1-fa-frozen-bundle.png` (checked visually; Persian
correct, no reshaper/bidi; legend overlap fixed and figure
regenerated from saved outputs, numbers unchanged).

## Question
Exp34 locked, by its predeclared rule, arm D
`full_physical_dropout_aug` + flag variant `nob11_rhat` for the 08:00
morning report. Can that exact version be frozen into a single
self-contained inference bundle (members + guard + LUT uncertainty
layer + calibration) whose standalone loader — independent of the
Exp34 code — reproduces the Exp34 numbers, and passes a smoke test on
sample dates only (no 96-date product)?

## Locked version (exact chain, no retraining, no refitting)
- Members: Exp34 arm D, seeds 700–703, from
  `experiments/robustness/34_full_physical_dropout_dose/outputs/cache/member_cache.pkl`
  (W, b, fmu, fsd, ym, ys, ys_phys). PGML config as Exp31/33/34:
  hidden (192, 96), features `idx`, blend 0.25, transform `std`.
- Input guard: Exp29 guard fitted on the 51k train split
  (`fit_guard(x[fin])`), applied exactly as Exp34 `scenario_arrays`:
  dropout features from the raw spectrum; guarded spectrum `xg` for
  the LUT query and guard diagnostics; member features through the
  guarded build (guard applied again inside, guarded indices clipped
  to the train index range). This double-guard detail is replicated,
  not "cleaned up", so numbers reproduce.
- LUT uncertainty layer: own-training reference = arm D training set
  (71,825 rows: 51k train + 8,925 physical edge copies + 8,925
  physical multi-crop copies + 2,975 band-dropout copies), shape
  transform `x / mean(x)`, k=40 inverse-distance neighbours,
  `y_ref = Y[:, [3,4,0,1,2]]` ([Cw, Cab, CWC, CCC, LAI]).
- CWC uncertainty/flag: `nob11_rhat` variant refit on arm D, read from
  Exp34 `outputs/flag_ab.csv` (coef, alpha, beta, gamma, delta,
  eps_drop — read from file, not typed; note coef is stored rounded
  to 6 decimals there). `use_b11=False` drops the `drop_b11` column
  from the NNLS features; `drop_max` (which still includes the B11
  neighbour residual in its max) remains. Flag thresholds 0.12/0.18
  kg/m² on rhat (good/caution/uncertain), unchanged.
- CCC uncertainty: Exp34 arm D base calibration from
  `outputs/summary.json` (cap=10, use_b11=True), since the flag A/B
  refit only the CWC layer. Stated explicitly so the bundle is not
  misread as nob11 for CCC.
- Output per row: CWC, CCC, 90% intervals (lo clipped at 0, hi =
  pred + half; coverage judged with the unclipped half-width exactly
  as Exp34), rhat, three-level flag, LUT distance, guard diagnostics.
  No row is dropped or masked, ever; non-finite inputs are repaired
  by the guard layer 1 as in Exp29/34.

## Bundle format
- `outputs/bundle/pgml_d_nob11_bundle.npz` (arrays; in `outputs/`,
  not committed — size reported after the run) +
  `outputs/bundle/manifest.json`, with an identical manifest copy at
  `experiments/robustness/35_frozen_bundle_d_nob11/bundle_manifest.json` in the
  repo. Manifest: bundle sha256 + byte size, source files with
  sha256, seeds, config, uncertainty parameters, package versions,
  load command, provenance and honest gaps.
- Loader: `src/inference.py`, standalone (numpy + scipy only, no
  Exp25/29/31/33/34 imports). Loading verifies the bundle sha256
  against the manifest when present and refuses on mismatch.

## Design
1. Builder (`src/run_exp35.py`) reconstructs the D training set and
   guard deterministically with the Exp34 functions (same rng
   discipline), extracts D members from cache, reads the nob11 row
   from `flag_ab.csv` and CCC calibration from `summary.json`, saves
   bundle + manifest. No training, no calibration refit.
2. Separate-process check: a fresh interpreter loads the bundle via
   `src/inference.py` only, predicts a saved 128-row sample, and its
   output must match the in-process prediction.
3. Synthetic reproduction: Exp34 test scenarios rebuilt identically
   (same split, same scenario rng seeds; 18 pooled scenarios + strong
   spikes + report-only old nonphysical bounds), predicted **through
   the loaded bundle only**, compared with Exp34 recorded values
   (RMSE from `metrics.csv` arm D; nob11 coverage from `flag_ab.csv`).
4. Real-candidate smoke test, sample dates only: the same 4 dates as
   Exp28/34 (2020-03-01/04-05/08-28/10-17), 100 m blocks, all
   21,462 blocks per date through the bundle; per-date predictions
   saved to `outputs/` (npz); group summaries (farms / bare /
   winter-cereal candidate / rice-like candidate — phenology
   candidates, no crop labels) compared with Exp34 nob11 shares and
   D medians. The full 96-date product is explicitly NOT produced.
5. Persian figure (no reshaper/bidi, checked visually): reproduction
   coverage Exp34 vs bundle + August flag shares by group.
6. Tests (≥3, priors-env interpreter; `geo` checked and recorded):
   bundle save/load round-trip on a tiny fixture, no-mask/no-NaN on
   NaN/spike rows, guard bounds a spike, manifest hash mismatch
   refused / flag thresholds.

## Acceptance (predeclared before running)
- Bundle saved; manifest hashes verify; bundle loads in a separate
  process via `src/inference.py` alone; separate-process predictions
  match in-process to max abs diff ≤ 1e-12.
- Synthetic reproduction vs Exp34 D+nob11, tolerances predeclared:
  clean CWC RMSE diff ≤ 1e-6 kg/m² (ref 0.127439…); pooled (18
  scenarios) coverage diff ≤ 0.001 (ref 0.900756); B11-dropout
  coverage diff ≤ 0.001 (ref 0.8152); physical wet-soil coverage
  diff ≤ 0.001 (ref 0.819); clean coverage diff ≤ 0.001 (ref
  0.9336). (Coverage tolerance absorbs the 6-decimal coef rounding
  in `flag_ab.csv`; RMSE has no such excuse.)
- Real candidates vs Exp34: August uncertain shares (winter-cereal
  candidate ref 0.22%, farms 48.6%, rice-like 67.3%, bare 0.26%) and
  the other 3 dates' shares diff ≤ 0.002; August group CWC medians
  diff ≤ 1e-6 kg/m².
- Smoke: 4 sample dates × all blocks, every row returns
  CWC/CCC + 90% interval + flag; zero dropped/masked rows; zero
  NaN/inf in outputs; flag ∈ {0,1,2}; lo ≤ pred ≤ hi.
- ≥3 tests pass with the priors-env interpreter; bundle byte size
  reported and bundle file not committed.

## Rules / honest gaps carried into the morning report
No field-accuracy claim; SL2P not used and is not truth; no pixel
masking by default; Hajeb and Landsat untouched; phenology-candidate
classes only, no invented crop labels, rice-like values not quotable;
no push; local commit only under the user's git identity; only Exp35
files + `todo.md` committed (bundle/outputs/figure stay local).
Known gaps from Exp34, unchanged by freezing: physical wet-proxy
coverage 0.758 (base flag); no robustness claim against
whole-spectrum darkening (report-only nonphysical bound D
0.509 kg/m² / coverage 0.471, base flag); rice-like candidate median
shifted 0.604 → 0.719 between C and D (not quotable); winter-cereal
candidate August uncertain ≈ 0 under nob11 (0.22%) cannot be
distinguished from under-flagging without real labels — base flag
(3.2%) is the disclosed conservative alternative.

## Results — acceptance 9/9, reproduction exact (all diffs 0.0)
- Separate-process load via `src/inference.py` alone: max CWC/CCC
  diff 0.0 on the 128-row sample, flags identical.
- Synthetic (through the loaded bundle only): clean CWC RMSE
  0.12743936071802434 = Exp34 exactly; clean CCC RMSE
  0.26751895011646254 exact; pooled (18 scenarios) coverage
  0.900756 = Exp34 nob11 exactly; B11-dropout RMSE
  0.23271171294698909 exact, coverage 0.8152 exact; physical
  wet-soil RMSE 0.17936022483894384 exact, coverage 0.819 exact;
  clean coverage 0.9336 exact. The 6-decimal coef rounding in
  `flag_ab.csv` changed no coverage count.
- Report-only bounds through the bundle (nob11 flag): physical
  wet-proxy coverage 0.7482 (Exp34 base flag 0.758 — the nob11 flag
  is slightly less conservative here, disclosed); old nonphysical
  saturated wet soil RMSE 0.508872 exact, coverage 0.4644 (base
  0.471). No robustness claim against whole-spectrum darkening.
- Real-candidate smoke, sample dates only (2020-03-01/04-05/08-28/
  10-17, all 21,462 blocks/date, zero NaN/inf, zero masked, lo ≤
  pred ≤ hi): uncertain shares match Exp34 nob11 exactly on all
  16 group×date cells (diff 0.0), CWC medians exact. August:
  farms uncertain 48.62% (good 25.46 / caution 25.92), bare
  candidate 0.26%, winter-cereal candidate 0.22% (good 94.81 /
  caution 4.98), rice-like candidate 67.31%. Overall uncertain
  share by date: Mar 1.25%, Apr 2.69%, Aug 38.42%, Oct 16.75%.
  Full 96-date product NOT produced, as predeclared.
- Tests: 4 passed (round-trip finite/no-mask, NaN/inf/spike rows
  repaired and reported not dropped, hash mismatch refused, flag
  thresholds + nob11 coef contract).

## Verdict
The locked version **D + nob11_rhat** is frozen and usable standalone:
`src/inference.py` + `outputs/bundle/` (9.0 MB npz + manifest with
hashes, seeds, versions, load command, honest gaps). It reproduces
every Exp34 number exactly, so the 08:00 morning report can quote
the Exp34 D+nob11 figures as the frozen version's figures. Freezing
changes no scientific claim: synthetic + phenology-candidate
evidence only, no field accuracy, rice-like value not quotable,
winter flag ≈0 under nob11 vs base 3.2% conservative alternative,
wet-proxy coverage 0.758 (base) / 0.748 (nob11), no whole-spectrum
darkening robustness. Next step is the 08:00 integrated morning
report (not this wave).
