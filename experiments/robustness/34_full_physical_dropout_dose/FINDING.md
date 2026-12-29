# Experiment 34 — Full physical consistency, dropout dose, flag A/B on arm C (wave 6, 2026-12-29)

Status: **Executed 2026-12-29** (wave 6; design/acceptance/lock rule
below predeclared ~06:10 Asia/Tehran before running). Command:
`~/workspace/RS/Thesis/data/priors-env/bin/python
experiments/robustness/34_full_physical_dropout_dose/src/run_exp34.py`
(BLAS caps = 2, sequential, per-member cache), exit 0, runtime 839.8 s
(D members 70.1/66.3/68.8/62.7 s, E 37.6/67.5/48.7/69.5 s; B/C from
Exp33 cache), tests 3 passed. Outputs: `outputs/{summary.json,
metrics.csv,calibration_metrics.csv,flag_ab.csv,member_metrics.csv,
real_candidate_metrics.csv,run.log}`,
`figures/fig1-fa-full-physical-dose.png` (checked visually; Persian
correct, no reshaper/bidi; label overlaps fixed and figure regenerated
from saved CSVs, numbers unchanged). Protocol verified: arm C clean
reproduces Exp33 exactly (0.12813983385544025), arm B likewise
(0.12710782170525353); edge copies: 677 of 8,925 rows were
whole-spectrum wet rows and exactly those 677 changed, Y identical,
f_soil table = Y[:,5] exactly. Interpreter: priors-env
Python 3.12.3 (numpy 2.5.5, pandas 3.1.2, scipy 1.18.1, sklearn 1.10.0,
matplotlib 3.11.2); `geo` verified unavailable (`~/micromamba/envs`
absent), as in Exp33.

## Questions (from Exp33 verdict / wave-6 plan)
1. Exp33 arm C (physical wet calibration+training + 2,975 band-dropout
   augmentation copies, guard at training level) passed 7/7 predeclared
   criteria (clean CWC 0.1281, pooled coverage 0.904, physical wet cov
   0.828, B11-dropout RMSE 0.232/cov 0.820, winter-cereal-candidate Aug
   uncertain 6.1%). Flag A/B was run on arm B only, where `nob11_rhat`
   failed the predeclared B11-coverage-loss bound (0.017 > 0.01). Does it
   pass now on arm C, where B11 coverage is 0.820 and winter Aug uncertain
   is already 6.1% under base?
2. Retained nonphysical element in all Exp33 arms: v3.2-lite edge-augment
   copies still contain whole-spectrum `saturated_wet_soil` rows (~1/15
   of 8,925). Does replacing exactly those rows with physical soil-share
   wet copies (full physical consistency) keep 7/7, and does a B-vs-A-style
   wet contrast appear?
3. Dropout-augmentation dose: does half dose (~1,488 copies) keep the
   B11 RMSE/coverage gains with less clean (+0.8% at full dose) and
   flooded-proxy (0.120→0.128) cost?
4. Seed/member variance of the C-vs-B and D/E contrasts (member-level,
   paired by seed; members share training data/split/scenarios, so this
   bounds only the seed/init part of variance — stated, not hidden).

## Design (same 51k/5k/4k split, seeds 700–703, guard at training level)
- **B `physwet_train`** and **C `physwet_dropout_aug`** — Exp33 members
  from `experiments/robustness/33_.../outputs/cache/member_cache.pkl`, NOT retrained.
  Protocol check before trusting cache: arm C clean CWC must reproduce
  Exp33 `summary.json` value 0.12813983385544025 (assert |diff| < 1e-9);
  B clean likewise vs Exp33 summary.
- **D `full_physical_dropout_aug`** — C recipe, but edge-augment copies
  rebuilt with identical rng discipline (same sampled rows, same suite
  draws, same per-row transform choice; verified: non-wet rows identical
  to Exp33 edge copies, wet-row count reported) and the rows whose chosen
  transform was whole-spectrum `saturated_wet_soil` replaced by physical
  copies `x*(1-s*f_soil*(1-wet))` with the same per-row strength `s`
  recovered by replaying the suite rng draws (verified: rebuilt
  whole-spectrum rows equal the originals exactly) and `f_soil` from the
  parameter table (same source as Exp33 scenario construction; checked
  against Y[:,5]). Same row count (71,825). Retrained, per-member cache.
- **E `full_physical_half_dose`** — D recipe with half the dropout copies:
  1,488 = first 992 B11 + first 496 B5 rows of the same 2,975 copies
  (exact subset, same 2/3–1/3 mix; n=70,338). Base = D, predeclared
  justification: E-vs-D then isolates dose on the fully physical recipe
  that is the lock candidate, so the morning-report version itself gets
  the dose answer; E-vs-C is disclosed as a combined (physical+dose)
  contrast, not a pure dose effect. Retrained, per-member cache.
- Calibration/test scenarios, physical wet replacement, old scenario
  report-only nonphysical bound, pooled = 18 scenarios, NNLS+grid
  recalibration per arm on own calibration predictions, own-training LUT
  layer, flag thresholds 0.12/0.18: all identical to Exp33. No tuning
  on test.
- Flag A/B variants (same definitions as Exp33: `base_cap10_b11`, `cap3`,
  `nob11_rhat`, `cap3_nob11`) refit on arm C (primary), and secondarily
  on D and E so the lock candidate's flag choice uses the same rule.
  Acceptability rule identical to Exp33 (predeclared): B11 coverage loss
  vs base ≤ 0.01 AND pooled coverage 0.88–0.92; among acceptable, lowest
  real winter-cereal-candidate Aug uncertain share; farms/rice-like
  uncertain change reported (genuine lut_sd flagging not hidden).
- Real candidates: Exp28/30/33 protocol (100 m blocks, phenology-candidate
  classes, 4 dates). Candidate classes are phenology candidates, NO crop
  labels, rice-like values not quotable. Real coverage unknown.
- Member variance: per-member (single-member, not ensemble) CWC RMSE on
  clean / wet_soil_physical / band_dropout_b11 / flooded_proxy for B/C/D/E;
  paired-by-seed differences C−B, D−C, E−D with mean, sd, sign count.
  No extra-seed retraining (runtime guard; drop E before D if overrunning
  — decision recorded honestly if taken).
- Rules: no field-accuracy claim, SL2P not used, no pixel masking,
  Hajeb and Landsat untouched, no fake crop labels, no push; local
  commit only under the user's git identity. Sequential CPU, BLAS = 2.

## Acceptance (predeclared before running; arms D and E, B/C reported)
Same 7 criteria as Exp33: clean CWC ≤ 0.1284; noise_spikes < 0.25; all
strong spikes < 0.35; flooded proxy ≤ 0.1327; pooled coverage 0.88–0.92;
physical wet-soil coverage ≥ 0.80; B11-dropout coverage ≥ 0.80.

## Lock-candidate rule for the 08:00 morning report (predeclared)
Among C (already 7/7 in Exp33, re-verified here), D, E passing all 7:
prefer a fully physical arm (D/E) over C; between D and E prefer E only
if E passes 7/7 AND its B11 coverage loss vs D ≤ 0.01 AND its clean CWC
≤ D's clean (dose-cost reduction actually realised); otherwise D. If
neither D nor E passes 7/7, lock candidate stays C. Flag variant for the
lock arm chosen by the Exp33 acceptability rule above, applied to that
arm. Decision based only on these predeclared criteria.

## Results (CWC RMSE kg/m² / 90% coverage, test; pooled = 18 scenarios)
Acceptance: **D 7/7, E 7/7** (C re-verified 7/7, B 6/7 as in Exp33).
- Clean: B 0.1271, C 0.1281, D **0.1274**, E **0.1268** (all ≤0.1284).
  Noise spikes 0.163/0.168/0.167/0.164 (<0.25); strong spikes max
  0.263/0.291/0.292/0.278 (<0.35); flooded proxy 0.120/0.128/0.128/0.126
  (≤0.1327); pooled coverage 0.906/0.904/0.903/0.902, width
  0.373/0.376/0.377/0.377, pooled uncertain 25.1/25.7/25.5/25.9%;
  edge mean 0.1549/0.1537/**0.1531**/0.1546.
- Physical wet soil: 0.176/0.840, 0.178/0.828, 0.179/0.828, 0.177/0.826
  (≥0.80 PASS all). Physical wet proxy cov 0.789/0.775/0.758/0.757 —
  D/E slightly worse, honest negative. B11 dropout: 0.283/0.770,
  0.232/0.820, 0.233/0.823, 0.260/0.801 (≥0.80 PASS, E barely).
- **Full physical consistency (D vs C)**: clean improves 0.1281→0.1274
  (paired member diff −0.0009 ± 0.0004, 4/4 seeds same sign — the
  cleanest small effect here), edge mean best, B11 unchanged, but
  physical wet does NOT improve (0.179 vs 0.178; member diff
  +0.0011 ± 0.0018, 2/4 sign = noise). No wet-training contrast appears
  even with the last nonphysical rows removed: physical wet *training*
  remains without demonstrated benefit; physical *calibration* is the
  validated part. Costs, honestly: the report-only nonphysical bounds
  degrade sharply once nothing trains on them (old saturated
  0.389/0.669 → D 0.509/0.471; old wet proxy 0.290/0.634 → 0.318/0.562)
  — expected, excluded from acceptance as predeclared, but it means D
  has no robustness claim against whole-spectrum SWIR darkening if such
  a corruption ever occurred in real data.
- **Half dose (E vs D)**: clean 0.1274→0.1268 and flooded 0.128→0.126
  recover part of the full-dose cost, BUT B11 point RMSE 0.233→0.260
  (member diff +0.0253 ± 0.0045, 4/4 sign) and B11 coverage 0.823→0.801
  (loss 0.021 vs D), and — decisively — the real winter-cereal-candidate
  Aug uncertain share returns to **46.3%** (D base 3.2%, C base 6.1%):
  half dose does not keep the real-flag repair. The dose response is
  steep between 1,488 and 2,975 copies; E's synthetic 7/7 alone would
  have been misleading. Full dose is justified.

## Results — flag A/B (predeclared rule; primary arm C, secondary D/E)
- Arm C: base pooled 0.904, B11 cov 0.820, winter Aug uncertain 6.1%,
  farms 46.4%, rice-like 65.4%. `cap3`: B11 cov 0.822 (loss −0.002),
  winter 2.8% — acceptable, and unlike on arm B it now helps.
  `nob11_rhat` (= `cap3_nob11`, drop_max coef 0): B11 cov 0.813, loss
  **0.007 ≤ 0.01 → acceptable now** (failed on B at 0.017), pooled
  0.904, winter **1.3%**, farms 48.4%, rice-like 67.4% (genuine lut_sd
  flagging retained). Chosen by rule on C: **nob11_rhat**.
- Arm D: base winter already 3.2% (farms 46.6%, rice-like 65.1%);
  `cap3` winter 0.43%, B11 loss 0.001; `nob11_rhat` winter **0.22%**,
  B11 cov 0.815, loss 0.007, pooled 0.901, farms 48.6%, rice-like
  67.3%. Chosen by rule on D: **nob11_rhat**. Caution, stated plainly:
  winter-candidate uncertain ≈ 0 is the rule's optimum, but with no
  real labels we cannot distinguish "correctly unflagged" from
  under-flagging senesced spectra; the synthetic guardrail is B11
  coverage 0.815 retained. Base (3.2%) is the conservative alternative
  if the morning report prefers it — that is a judgement call beyond
  the predeclared rule, flagged here.
- Arm E: base winter 46.3%; `nob11_rhat` winter 1.3% but B11 loss
  0.0102 > 0.01 → not acceptable (barely); chosen `cap3` (winter
  45.2%) — flag surgery cannot substitute for dose.

## Results — member/seed variance (paired by seed, single-member RMSE)
Members share training data/split/scenarios: this bounds seed/init
variance only, not data or scenario variance. C−B: B11 −0.0495 ± 0.0047
(4/4), flooded +0.0080 ± 0.0055 (4/4), clean +0.0012 ± 0.0008 (3/4),
wet +0.0025 ± 0.0024 (3/4). D−C: clean −0.0009 ± 0.0004 (4/4), wet
+0.0011 ± 0.0018 (2/4, noise), B11 +0.0009 ± 0.0036 (3/4), flooded
−0.0001 ± 0.0047 (3/4). E−D: B11 +0.0253 ± 0.0045 (4/4), flooded
−0.0027 ± 0.0029 (4/4), clean −0.0005 ± 0.0006 (3/4), wet
−0.0025 ± 0.0037 (3/4). The headline contrasts (dropout-aug B11 gain,
flooded cost, half-dose B11 loss) are consistent across seeds; the
wet-soil contrasts are not.

## Results — real candidates (phenology candidates, no labels)
Aug uncertain (farms / bare / winter-cereal / rice-like), base flag:
B 42.5/0.7/55.8/64.4%, C 46.4/0.2/6.1/65.4%, **D 46.6/0.3/3.2/65.1%**,
E 45.3/0.8/46.3/65.4%. Winter seasonality D: Mar 13.2 / Apr 4.8 /
Aug 3.2 / Oct 0.4%. Median CWC Aug: farms 0.834/0.847/0.840/0.838,
bare 0.012/0.022/0.021/0.027, winter 0.080/0.067/0.049/0.065,
rice-like 0.596/0.604/**0.719**/0.709 (NOT quotable as rice CWC;
distance unchanged 0.143–0.144, uncertain unchanged ~65% — removing
whole-spectrum wet training rows shifted the out-of-domain candidate's
median value materially while its flag/distance did not move; another
reason the value must not be quoted). Real coverage unknown.

## Verdict — lock candidate for the 08:00 morning report
By the predeclared rule: **arm D `full_physical_dropout_aug`** (7/7,
fully physical training+calibration, clean 0.1274, pooled cov 0.903,
physical wet cov 0.828, B11 0.233/cov 0.823, winter-candidate Aug
uncertain 3.2% base) with flag variant **nob11_rhat** chosen by the
predeclared flag rule on D (winter 0.22%, B11 cov 0.815, pooled 0.901;
base flag disclosed as conservative alternative). E is rejected despite
synthetic 7/7: B11 coverage loss vs D 0.021 > 0.01 predeclared bound,
and real winter uncertain 46.3%. C remains the fallback (7/7, nob11
flag now acceptable). Next wave (7) candidates, predeclare before
running: confirm D+nob11 as the single locked version in a frozen
inference bundle (members+calibration+guard) with a smoke test on
sample dates only; dose between 1,488–2,975 is NOT worth another wave
unless morning report asks; remaining honest gaps for the report:
physical wet-proxy coverage 0.758, no robustness to whole-spectrum
darkening, rice-like value shift, winter flag ≈0 under nob11.
