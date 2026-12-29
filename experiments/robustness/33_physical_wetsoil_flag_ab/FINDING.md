# Experiment 33 — Physical wet soil in calibration+training, dropout-flag A/B, band-dropout augmentation (wave 5, 2026-12-29)

Status: **Executed 2026-12-29** (wave 5). Command:
`~/workspace/RS/Thesis/data/priors-env/bin/python
experiments/robustness/33_physical_wetsoil_flag_ab/src/run_exp33.py`
(BLAS caps = 2, sequential), exit 0, priors-env Python 3.12.3
(numpy 2.5.5, pandas 3.1.2, scipy 1.18.1, sklearn 1.10.0,
matplotlib 3.11.2; `geo` unavailable), runtime 979.3 s including
retraining B (98.2/97.4/66.2/97.3 s) and C (102.9/84.4/75.8/88.1 s),
members cached per seed in `outputs/cache/`, tests 6 passed. Outputs:
`outputs/{summary.json,metrics.csv,calibration_metrics.csv,flag_ab.csv,
real_candidate_metrics.csv,run.log}`,
`figures/fig1-fa-physical-wetsoil-flag-ab.png` (checked visually;
Persian rendering correct, no reshaper/bidi; legend/title overlaps
fixed and figure regenerated from the saved CSVs, numbers unchanged).
Protocol verified: arm A clean CWC reproduces Exp32 exactly
(0.12743470514443), refitting the old (Exp32) calibration reproduces its
NNLS coefficients to 3e-15 and identical grid parameters, LUT cKDTree
equivalence < 1e-9, wet-strength recovery exact, flooded/senescence
training thirds identical between old/physical multicrop copies.

## Questions (from Exp32 verdict / wave-5 plan)
1. Exp32 audit: the old `saturated_wet_soil` coverage wall (~0.70) is
   predominantly a nonphysical-scenario artefact (whole-spectrum
   darkening incl. dense canopy); the physical soil-share scenario gave
   RMSE 0.172 / coverage 0.879 under a recalibration that still included
   the old scenario. What happens when the physical scenario **replaces**
   the old one in calibration + acceptance (old kept report-only as a
   labelled nonphysical bound), and when the Exp30 wet-soil training
   proxy (0.25 floor at zero soil visibility) is replaced by physical
   saturated copies (soil-share only, no floor)?
2. Exp32: real winter-cereal-candidate Aug over-flagging (uncertain
   44.6%) is 77% drop_b11-term driven. Does robustifying the dropout
   feature in calibration (cap z=3 vs 10, and/or excluding drop_b11 from
   rhat, keeping it only via the interval eps term on drop_max) reduce
   that conservatism at acceptable synthetic cost? No real labels exist,
   so this is a conservatism trade-off, NOT real-coverage optimisation.
3. Band-dropout augmentation copies in training for the B11-dropout
   point error (Exp32 guard-train 0.284 vs raw 0.248).

## Design (arms isolate effects; same 51k/5k/4k split, seeds 700–703)
- **A `exp32_physcal`** — Exp32 guard-train members from cache (no
  retraining; clean RMSE must reproduce Exp32 0.1274347) + physical
  calibration only.
- **B `physwet_train`** — retrained guard-train recipe (guarded
  build_features in training + guard at inference) on v3.3 data with the
  Exp30 wet proxy replaced by physical saturated copies
  (`s_eff = min(s*f_soil, 1)`, no 0.25 floor; same source rows, same rng
  draws, same n=68,850) + physical calibration.
- **C `physwet_dropout_aug`** — B training set + 2,975 band-dropout
  copies (2/3 B11, 1/3 B5; dropped band = neighbour average, exactly the
  edge-suite definition; Y unchanged; n=71,825, budget increase
  disclosed) + physical calibration.
- Known retained nonphysical element (isolation choice, disclosed): the
  v3.2-lite edge-augment copies still contain whole-spectrum
  `saturated_wet_soil` rows (~1/15 of 8,925) in all arms, unchanged from
  Exp30/32, so B−A isolates the Exp30-proxy replacement only.
- Calibration/test scenarios (identical for all arms): Exp27 core edges
  with `saturated_wet_soil` replaced by `wet_soil_physical`
  (`x*(1-s*f_soil*(1-wet))`, same per-row s recovered from the suite rng,
  verified exact) + flooded/senescence proxies + `wet_soil_physical_proxy`
  (Exp30 eval wet vector/strength, soil-share only, no floor). Old
  saturated scenario and old wet proxy: test report-only, labelled
  nonphysical bound, excluded from calibration, acceptance and pooled
  coverage. Strong spikes test-only as before. Pooled = 18 core+proxy
  scenarios, equal weight.
- Recalibration: Exp31/32 NNLS + interval grid, per arm on its own
  calibration predictions, own-training LUT layer per arm. Flag
  thresholds 0.12/0.18 unchanged. No tuning on test.
- Flag A/B variants (arm B, CWC): `base` cap z=10 + drop_b11 in rhat
  (Exp32 style); `cap3` cap z=3 in rhat features and interval term
  `min(drop_max,cap)/cap`; `nob11_rhat` drop_b11 excluded from rhat
  (drop_max remains in rhat + interval eps term); `cap3_nob11` both.
- Real candidates: Exp28/30 protocol (100 m blocks, phenology-candidate
  classes, 4 dates), Aug all groups + winter-cereal seasonality; flag
  variants applied to arm B real spectra. Candidate classes are
  phenology candidates, NO crop labels, rice-like values not quotable.
- Rules: no field-accuracy claim, SL2P not used, no pixel masking,
  Hajeb and Landsat untouched, no fake crop labels, no push; local
  commit only under the user's git identity. Sequential CPU, BLAS caps
  = 2, per-member cache (resumable). priors-env Python (geo unavailable).

## Acceptance (predeclared before running; arms B and C, A reported)
Clean CWC ≤ 0.1284 (+1% of raw 0.1272); noise_spikes < 0.25; all strong
spikes < 0.35; flooded proxy ≤ 1.05×0.1264 = 0.1327; pooled coverage
0.88–0.92; physical wet-soil coverage target ≥ 0.80; B11-dropout
coverage target ≥ 0.80 (both reported honestly if missed).
Flag A/B criterion (predeclared): a variant is acceptable iff synthetic
B11-dropout coverage loss vs base ≤ 0.01 AND pooled coverage in
0.88–0.92; among acceptable variants prefer the lowest real
winter-cereal-candidate Aug uncertain share, while reporting farms /
rice-like uncertain change (genuine lut_sd-driven flagging must not be
hidden). Band-dropout augmentation judged on B11 point RMSE C vs B
(stretch: ≤ raw 0.248) without breaking the acceptance above.

## Results (CWC RMSE kg/m² / 90% coverage, test; pooled = 18 scenarios)
Acceptance: **B 6/7** (B11 coverage target fails), **C 7/7**; A reported.
- Clean: A 0.1274, B **0.1271**, C 0.1281 — all ≤0.1284 PASS (C costs
  +0.8% vs B, still within +1% of raw 0.1272).
- Noise spikes 0.164/0.163/0.168 (<0.25 PASS); strong spikes max
  0.262/0.263/0.291 (<0.35 PASS, C worse but bounded); flooded proxy
  0.117/0.120/0.128 (≤0.1327 PASS, C gives back part of the gain).
- Pooled coverage 0.906/0.906/0.904 (0.88–0.92 PASS), median width
  0.374/0.373/0.376 (Exp32 old-calibration width 0.409: physical
  calibration is narrower at the same pooled coverage), pooled
  uncertain-flag share 25.9/25.1/25.7% (Exp32 35.3%).
- Physical wet soil: A 0.172/cov **0.852**, B 0.176/0.840, C 0.178/0.828
  — target ≥0.80 PASS in all arms (vs 0.879 in the Exp32 audit under the
  old, wider calibration; the drop is the narrower intervals, expected
  and now honestly measured). Physical wet proxy: 0.198/0.805,
  0.205/0.789, 0.207/0.775.
- **Physical wet training (B vs A) does not improve physical wet
  performance** (0.176 vs 0.172, coverage 0.840 vs 0.852; proxy likewise
  slightly worse) — honest negative; differences are within seed/training
  variance (same seeds, different data), and the retained whole-spectrum
  wet rows in edge-augment copies (disclosed) may dilute the contrast.
  B's clean is marginally best. No claim that physical training helps.
- Old nonphysical bounds (report-only): saturated whole-spectrum
  0.379/0.382/0.389, coverage 0.670/0.682/0.669; old wet proxy
  0.276/0.286/0.290, coverage 0.674/0.649/0.634. Excluded from
  calibration/acceptance as predeclared.
- Edge mean (pooled excl. clean): A 0.1552, B 0.1549, C **0.1537**.

## Results — band-dropout augmentation (C vs B)
B11-dropout point RMSE **0.283 → 0.232** (below raw 0.248 stretch, below
Exp32 guard-train 0.284), coverage **0.770 → 0.820** (target ≥0.80 PASS,
first time). B5 dropout 0.138 → 0.133. Costs, honestly: clean
0.1271 → 0.1281, flooded 0.120 → 0.128, strong spikes up (max
0.263 → 0.291), physical wet 0.176 → 0.178 / cov 0.840 → 0.828. All
predeclared acceptance still passes. Augmentation budget +2,975 rows
disclosed; part of the gain could be budget, but the B11-specific
improvement (−18%) vs clean cost (+0.8%) is not a generic budget effect.

## Results — flag A/B (arm B, predeclared criterion)
- `base_cap10_b11`: pooled 0.906, B11 cov 0.770, winter-cereal-candidate
  Aug uncertain **55.8%**, farms 42.5%, rice-like 64.4%, bare 0.7%.
  (Base winter uncertain is worse than Exp32's 44.6%: B's recalibration
  on the narrower physical suite puts more weight on drop_b11,
  coef 0.00256; arm A base is 55.0% too — physical calibration itself
  sharpened the flag, a real trade-off of retiring the old scenario.)
- `cap3`: pooled 0.904, B11 cov 0.771 (loss −0.001, acceptable) but
  winter Aug uncertain **68.0% — worse**. Mechanism: NNLS refit
  compensates the cap by inflating coefficients (drop_b11 0.00256 →
  0.00368, guard_amount 1.35 → 2.53), so capping z alone does not
  robustify a refit flag. Honest negative.
- `nob11_rhat`: winter Aug uncertain **24.7%**, farms 46.8%, rice-like
  68.7% (genuine lut_sd flagging retained/increased), pooled 0.908, but
  B11 coverage 0.753, loss **0.017 > 0.01 criterion → not acceptable**
  under the predeclared rule. `cap3_nob11` is identical (drop_max NNLS
  coefficient is 0, so the cap is inert once drop_b11 is out).
- Chosen by the predeclared rule: **base** (cap3 acceptable but worse on
  the real criterion; nob11 fails the synthetic criterion). The
  trade-off is now quantified, not resolved by calibration surgery.

## Results — real candidates (phenology candidates, no labels)
Aug uncertain share (farms / bare / winter-cereal / rice-like):
A 46.5/0.6/55.0/68.4%, B 42.5/0.7/55.8/64.4%, **C 46.4/0.2/6.1/65.4%**.
Band-dropout augmentation collapses the winter-cereal Aug over-flagging
(55.8% → 6.1%) under the unchanged base calibration — its drop_b11 NNLS
coefficient falls to 0.00109 (B 0.00256) because the model now actually
handles B11 anomalies, so synthetic B11 errors (and hence the learned
penalty) shrink — while farms/rice-like uncertain shares stay high
(genuine neighbour spread, not hidden). Winter-cereal seasonality C:
Mar 13.9% / Apr 4.3% / Aug 6.1% / Oct 0.4% (B: 11.0/3.5/55.8/11.3%).
Median CWC Aug: farms 0.828/0.834/0.847, bare 0.018/0.012/0.022,
winter-cereal 0.052/0.080/0.067, rice-like 0.576/0.596/0.604 (NOT
quotable as rice CWC); distances ~unchanged (farms 0.060, winter 0.100,
rice-like 0.142–0.143). Real coverage remains unknown (no ground data).

## Verdict and next wave
Arm **C is the best combined version so far**: all 7 predeclared
criteria pass including both coverage targets (physical wet 0.828,
B11 0.820), pooled 0.904 at narrower width than Exp32, and the real
winter-cereal over-flagging is largely repaired by augmentation rather
than calibration surgery. Physical wet *training* alone (B) showed no
benefit; physical *calibration* (A/B/C) is validated (narrower intervals,
same pooled coverage, physical wet coverage honestly ≥0.80). Cap-z
robustification fails under NNLS refit; excluding drop_b11 works on real
spectra but breaches the predeclared synthetic B11-coverage-loss bound.
Next wave (6) candidates, predeclare before running:
1. Confirm C as candidate version: flag A/B variants refit on arm C
   (does nob11 now pass the ≤0.01 loss bound given B11 cov 0.820?), and
   dropout-augmentation dose/B11-only ablation vs clean+flooded cost.
2. Remove/replace the retained whole-spectrum wet rows in edge-augment
   copies with physical ones (full physical consistency), same
   acceptance; check whether B-vs-A wet contrast appears.
3. Seed-variance check for the B-vs-A and C-vs-B contrasts (extra seeds
   or member-level spread) before locking the version for the morning
   report; flooded-proxy give-back under C (0.120 → 0.128) monitored.
