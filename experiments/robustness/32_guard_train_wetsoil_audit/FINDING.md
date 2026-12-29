# Experiment 32 — Guard at training level + wet-soil physics audit + real flag gap (wave 4, 2026-12-29)

Status: **Executed 2026-12-29** (wave 4). Command:
`~/workspace/RS/Thesis/data/priors-env/bin/python
experiments/robustness/32_guard_train_wetsoil_audit/src/run_exp32.py`
(BLAS caps = 2, sequential), exit 0, priors-env Python 3.12.3
(numpy 2.5.5, pandas 3.1.2, scipy 1.18.1, sklearn 1.10.0; `geo` env
unavailable), runtime 305.4 s including retraining 4 members
(53.5/66.1/43.7/39.5 s, cached per member in `outputs/cache/`),
tests 6 passed. Outputs: `outputs/{summary.json,metrics.csv,
calibration_metrics.csv,wetsoil_audit.csv,real_candidate_metrics.csv,
run.log}`, `figures/fig1-fa-guard-train-wetsoil-audit.png` (checked
visually; Persian rendering correct, no reshaper/bidi; legend/label
overlap fixed and figure regenerated from the saved CSVs, numbers
unchanged). Protocol verified: the recomputed Exp31 arm
(`v33_guard_inference`) reproduces Exp31 exactly (clean 0.1286, noise
spikes 0.1678, recalibration coefficients identical), LUT cKDTree
equivalence max diff < 1e-9, recovered wet-soil strengths reproduce the
Exp27 scenario spectrum to < 1e-12.

## Questions
1. Exp31: guard at inference only cost clean +1.15% (criterion +1%
   narrowly missed), dust 0.138→0.181, B11-dropout point 0.248→0.290.
   Does retraining v3.3 with the guard at training-feature level
   (Exp29 arm B recipe) remove those costs while keeping spike
   boundedness, the flooded-proxy gain and ~90% pooled coverage?
2. Is the saturated-wet-soil coverage wall (~0.70 in Exp29/31) a model
   weakness or an artefact of a nonphysical scenario? Exp27
   `saturated_wet_soil` darkens the WHOLE spectrum
   `x*(1-s*(1-wet))`, s~U(0.5,1), wet SWIR 0.55/0.45 — including dense
   canopy where no soil is visible. Synthetic v3.1 (`observe31`)
   darkens only the soil component (share `f_soil`). The Exp30 wet-soil
   proxy scales by `(0.25+0.75*f_soil)`, still a 0.25 floor at zero
   soil visibility.
3. Where exactly does the recalibrated flag over-flag real spectra
   (Exp31: winter-cereal candidate Aug uncertain 47.2%)? Distribution
   check only, no fix applied, no real-coverage claim.

## Design
Same split/protocol as Exp27/29/30/31: 51k train / 5k test / 4k
calibration, model seeds 700–703, v3.3 training set (68,850 rows)
rebuilt deterministically exactly as Exp30/31.
- `v33_raw`: Exp30 cache members, raw (anchor).
- `v33_guard_inference`: same members + guard at inference only
  (Exp31 arm, recomputed with its recalibration refit identically).
- `v33_guard_train`: NEW — retrained on v3.3 data with guarded
  `build_features` inside `PGML.fit` (incl. augmented rows, Exp29 B
  recipe; training spectra themselves are not guard-repaired) +
  guarded spectra/features at inference. Per-member cache in
  `outputs/cache/member_cache.pkl`, resumable.
- `v32_guardB`: Exp29 cache reference.
- Recalibration for `v33_guard_train` exactly as Exp31 (NNLS
  expected-RMSE with band-dropout features + interval grid; 4k
  calibration, clean + core edges + 3 proxies, equal scenario weight;
  flag thresholds 0.12/0.18 unchanged). No tuning on test.
- Wet-soil audit (test split): (a) old scenario error/bias/coverage by
  `f_soil` and LAI terciles (par columns; cuts f_soil 0.214/0.464,
  LAI 1.98/3.77); (b) first-order physical scenario
  `x' = x*(1 - s*f_soil*(1-wet))` with the SAME per-row s (recovered
  by replaying the `edge_suite` rng draws, verified exact) and wet
  vector; (c) dense-canopy subset (f_soil<0.10, LAI>3, n=636).
  Audit-only: not in acceptance, not trained on. Note the physical
  formula is a first-order approximation (soil share of area, not of
  reflected flux per band).
- Real flag gap: Exp28/30 candidate protocol (100 m blocks,
  phenology-candidate classes, 4 dates); drop_max/rhat quantiles and
  uncertain share vs synthetic calibration reference (pooled scenarios
  and clean only); median decomposition of rhat² into NNLS terms.
  Candidate classes are phenology candidates, NO crop labels, values
  not quotable as rice/wheat CWC.
- Rules: no field-accuracy claim, SL2P not used, no pixel masking,
  Hajeb and Landsat untouched, no fake crop labels, no push.

## Acceptance (predeclared, same as Exp31)
Clean CWC ≤ 0.1284 (+1% over v33_raw 0.1272); noise_spikes < 0.25;
all strong spikes < 0.35; flooded proxy within +5% of 0.1264; pooled
equal-scenario 90% coverage 0.88–0.92; wet-soil and B11-dropout
coverage reported honestly (target ≥ 0.80 each).

## Results 1 — guard at training level (CWC RMSE kg/m², test)
Acceptance: **5 of 5 pass**; both coverage targets still fail honestly.
- Clean: **PASS** — `v33_guard_train` 0.1274 vs raw 0.1272 (+0.22%)
  and vs guard-inference 0.1286 (+1.15%). CCC 0.2667 vs raw 0.2650,
  guard-inference 0.2673. Training-level guard removes the clean cost.
- Noise spikes: **PASS** — 0.1641 (guard-inference 0.1678, raw 0.7191).
- Strong spikes: **PASS** — 0.203/0.262/0.171/0.241 (guard-inference
  0.219/0.277/0.177/0.262; raw 7623–16122). All bounded, all better
  than inference-only.
- Flooded proxy: **PASS** — 0.1174 vs raw/guard-inference 0.1264
  (−7.1%). Senescence proxy 0.1192 (0.1198). The flooded gain beyond
  raw is noted, not over-claimed: same seeds, but guarded features
  change the optimisation path, so part may be training variance.
- Pooled coverage (18 core+proxy scenarios): **PASS** — 0.901
  (guard-inference 0.900), median width 0.409 (0.413), CCC coverage
  0.900, uncertain-flag share 35.3%.
- Extreme dust: 0.1482 vs guard-inference 0.1814 (raw 0.1377) — most
  of the inference-only dust cost is repaired, not all.
- B11 dropout point: 0.2838 vs guard-inference 0.2903, still worse
  than raw 0.2482; B5 dropout 0.1404 (raw 0.1413). Coverage B11
  **0.778 < 0.80 target FAIL** (guard-inference 0.767).
- Wet-soil (old scenario) coverage **0.696 < 0.80 target FAIL**
  (RMSE 0.3788) — see audit below before interpreting this as model
  weakness.
- Edge mean (core+proxy, excl. clean): guard-train 0.1719 <
  v32_guardB 0.1736 < guard-inference 0.1751 << raw 0.2017.
  `v33_guard_train` is the best combined version so far on synthetic
  criteria.

## Results 2 — wet-soil physics audit (guard-train, test)
The old scenario's error is **inversely** related to soil visibility —
the smoking gun of a nonphysical scenario. By `f_soil` tercile
(RMSE / bias / coverage; clean in brackets):
- low f_soil (median 0.116, LAI 4.11): old 0.543 / +0.410 / 0.484
  [clean 0.168 / −0.018 / 0.932]; physical 0.184 / +0.047 / 0.929.
- mid f_soil (0.322): old 0.350 / +0.223 / 0.670 [clean 0.129];
  physical 0.205 / +0.126 / 0.810.
- high f_soil (0.658): old 0.116 / +0.039 / 0.935 [clean 0.061];
  physical 0.114 / +0.048 / 0.897.
By LAI tercile the same inversion: old RMSE 0.178 (low LAI) →
0.423/0.469 (mid/high LAI); physical 0.102/0.198/0.198.
Dense canopy (f_soil<0.10, LAI>3, n=636, soil essentially invisible):
old 0.583, bias +0.445, coverage 0.472; physical 0.184, bias −0.008,
coverage 0.942; clean 0.186, coverage 0.928. Wet soil cannot darken a
canopy that hides it, and under the physical scenario it does not hurt.
Overall: old 0.379 / +0.224 / 0.696; physical 0.172 / +0.074 / 0.879;
clean 0.127 / 0.946. Mean imposed darkening B11/B12: old −33.9%/−41.4%
vs physical −12.4%/−15.2%. Exp30 wet proxy (0.25 floor): 0.276 /
+0.174 / 0.707 — also over-darkens dense canopy.

**Verdict:** the ~0.70 coverage wall is predominantly a scenario
artefact, not a model weakness. The old `saturated_wet_soil` (and the
Exp30 proxy's 0.25 floor) should be retired from acceptance and from
the calibration suite, kept only as a labelled nonphysical worst-case
bound, and the model should NOT be trained on it. A genuine residual
weakness remains where soil is partly visible: mid-f_soil physical
RMSE 0.205 vs clean 0.129, bias +0.126, coverage 0.810 (saturated
wetting is stronger than the v3.1 training wet factor SWIR 0.72/0.62
vs scenario 0.55/0.45). That residual is the legitimate target for a
physical (soil-share-only) saturated-wet augmentation/calibration
scenario. Caveat: physical coverage 0.879 is under a recalibration
that included the old scenario in calibration (intervals already
widened); replacing the scenario in calibration will change widths
and must be re-measured, not assumed.

## Results 3 — real flag domain gap (no fix applied)
Calibration reference (guard-train recalibration): pooled scenarios
drop_max p50/p90 = 1.94/4.80, rhat p50 0.143, uncertain 35.6%;
clean only drop_max 1.53/2.68, rhat p50 0.129, uncertain 28.8%.
Real groups 2020-08-28 (guard-train; guard-inference uncertain in
brackets): farms CWC median 0.828, dist 0.060, drop_max 2.16,
rhat 0.205, uncertain 62.4% [63.4%]; bare candidate 0.018, dist
0.062, drop_max 3.13, rhat 0.085, uncertain 0.4% [1.0%];
winter-cereal candidate 0.052, dist 0.100, drop_max 4.14 (above
calibration-clean p90, near pooled p90), rhat 0.172, uncertain 44.6%
[47.2%]; rice-like candidate 0.576 (NOT quotable as rice CWC), dist
0.142, drop_max 2.60, rhat 0.228, uncertain 76.1% [82.2%].
Median rhat² term shares locate the over-conservatism precisely:
winter-cereal Aug is driven by the **drop_b11 term (77.1%)**, lut_sd
only 1.9% — senesced real spectra are B11 neighbour-residual outliers
(drop_b11 median 3.02 vs synthetic clean 0.66). Farms and rice-like
are driven by lut_sd (88.5% / 84.7%), i.e. genuine neighbour spread at
high CWC, not the dropout feature. Bare: drop_b11 45.2% + const
38.2%, but rhat stays low. Seasonality confirms it: winter-cereal
uncertain Apr 8.9% (drop_max 1.68) → Aug 44.6% (4.14) → Oct 5.8%
(2.59); farms uncertain Mar/Apr 2.1%/4.2% → Aug 62.4% → Oct 42.3%
(rhat scales with CWC magnitude under absolute 0.12/0.18 thresholds).
Real coverage remains unknown (no ground data); nothing here licenses
a coverage claim on real spectra.

## Verdict and next wave
`v33_guard_train` supersedes the Exp31 inference-only combination:
all 5 predeclared criteria pass, clean cost +0.22% (was +1.15%),
dust/spikes/flooded all improve, pooled coverage 0.901. Remaining
honest failures: B11-dropout coverage 0.778 and point error above raw;
wet-soil coverage target fails only under the nonphysical scenario.
Next wave (5) candidates, predeclare before running:
1. Replace `saturated_wet_soil` in calibration + acceptance with the
   physical soil-share scenario (old kept as labelled nonphysical
   bound, report-only); optionally replace the Exp30 wet proxy in
   training with physical saturated copies (no 0.25 floor). Acceptance
   on physical wet coverage/RMSE and unchanged clean/spike criteria.
2. Dropout-feature robustification A/B on calibration: cap z at 3
   (vs 10) and/or exclude drop_b11 from rhat (interval term only).
   Trade-off criterion predeclared: synthetic B11 coverage loss
   ≤0.01 and pooled coverage in 0.88–0.92, against reduced real
   winter-cereal-Aug uncertain share. No real labels, so this is a
   conservatism trade-off, not a real-coverage optimisation.
3. Band-dropout augmentation copies in training for the B11 point
   error (0.284 vs raw 0.248), same acceptance.
