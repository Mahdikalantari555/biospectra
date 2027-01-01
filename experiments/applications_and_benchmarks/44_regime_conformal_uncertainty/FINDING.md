# Exp44 — Regime-conditional (Mondrian) conformal uncertainty layer

Status: **Executed 2027-01-01** (design/acceptance predeclared before running; results at the end).

## Question
Frozen PGML D+nob11 pooled 90% interval coverage is 90.1%, but physical
wet soil (81.9%) and B11 dropout (81.5%) sit below target, and the flag
is blind to prior shift (Exp42: uncertain share 21.3% → 20.8% when the
LAI–Cab prior correlation is broken). Can a regime-conditional
(Mondrian) conformal recalibration of the interval width and expected
error — with prior-shift scenarios added to the calibration stress set,
and aleatoric/epistemic subscores reported beside the combined score —
fix the regime coverage gaps without touching the frozen point
estimate?

## Design
- Point estimate: frozen bundle D+nob11 exactly as Exp35; zero-diff
  verified. Only `half90` (interval half-width) and `rhat` (expected
  error, hence flag) are recalibrated. Flag thresholds 0.12/0.18 kg/m²
  unchanged. No pixel dropped/masked. No ground-accuracy claim.
- Calibration pool: Exp34 split (seed 20261227 permutation; cal 4,000 /
  test 5,000 base spectra) × 11 spectral-stress scenarios (clean,
  extreme dust, thin cloud, cloud shadow, physical wet soil,
  senescence-brown, geometry extreme, SRF shift, B11 dropout, B5
  dropout, noise spikes; transforms mirror Exp27/32/34) **plus**
  fresh-simulated prior-shift calibration arms (3 × 4,000):
  permute LAI+Cab, permute all leaf/canopy parameters, soil/stage
  prior shift (stage permuted, psoil/rsoil × 0.55). Fresh simulation
  uses the v3.1 sampler/observation model exactly as Exp42.
- Test pool: same 11 scenarios on the test split + fresh prior-shift
  test arms (baseline + 3 shifts, 5,000 each), disjoint seeds.
- Mondrian cells (observable only): flag level (3) × NDVI cover/
  phenology bin (4: <0.2, 0.2–0.4, 0.4–0.6, >0.6) × SWIR regime
  (SWIR-ratio residual vs NDVI-bin clean median: wet-proxy < −0.10,
  normal, dry/senescent-proxy > +0.15) × dropout suspected
  (drop_b11 > 1.5). Cell width multiplier = conformal
  90% quantile of score |err|/half90 in the cell, hierarchically
  shrunk toward flag×NDVI parent then global (weight n/(n+300)).
  Expected-error multiplier per cell = cell RMSE / cell RMS(rhat),
  log-shrunk the same way. Comparators: current layer, single global
  conformal multiplier, Mondrian calibrated without prior-shift arms.
- Subscores beside the combined score: aleatoric (spectral distance,
  dropout residual, guard repair amount) and epistemic (LUT neighbour
  SD, ensemble SD, MLP–LUT disagreement), robust-normalized on clean
  calibration rows, RMS-combined. Response checked per stress type
  (median shift vs clean/baseline, Spearman with |error|).

## Acceptance (predeclared)
Worst regime coverage ≥ 87–88% (reported both per Mondrian cell,
n ≥ 300, and per stress scenario/arm); pooled coverage 90 ± 1%;
median width increase ≤ ~15%; flag-class RMSE ordering preserved
(good < caution < uncertain); under prior shift, uncertain share /
expected error rises meaningfully vs the current layer. If not met:
honest negative result, current layer kept.

## Limitations stated up front
Synthetic only; scenario pool mix is a design choice, so pooled
coverage is mix-dependent; repeated transforms of the same base
spectra are correlated (effective n smaller than row count); regime
proxies are observable surrogates, not true stage/soil-share labels;
prior-shift arms are simulated shifts, not measured field shift.

## Results — executed 2027-01-01 (partial pass; do not adopt as-is)
Command: `priors-env/bin/python experiments/applications_and_benchmarks/44_regime_conformal_uncertainty/src/run_exp44.py`
(exit 0, 111 s, seed 20270101, priors-env Python 3.12.3 / numpy 2.5.5 /
pandas 3.1.2 / sklearn 1.10.0; geo env unavailable). Tests 3/3 passed.
Frozen point estimate zero-diff = 0.0. Calibration rows 56,000
(44k scenario + 12k prior-shift), test rows 75,000. Note: experiment
number 44 because 43 was already taken by the Brazil transfer folder.

Acceptance, both readings of "regime":
- Worst Mondrian cell (n ≥ 300) coverage: 78.7% → **87.7%** (pass ≥87).
- Pooled coverage: 90.1% → **90.3%** (pass 90±1; global conformal
  comparator 90.3% too, so Mondrian's value is redistribution).
- Median width ratio **1.075** (+7.5%, pass ≤15%); mean ratio 0.937.
- Flag-class RMSE ordering preserved: new 0.068 / 0.150 / 0.242
  kg/m² (good/caution/uncertain) vs old 0.069 / 0.156 / 0.246.
- Prior shift: uncertain share 20.4% → 23.8% averaged over the three
  shift arms — but the unshifted baseline rises the same amount
  (21.3% → 24.6%), and the no-prior-in-calibration ablation is
  indistinguishable (uncertain 23.9%, coverage slightly higher).
  **Adding prior-shift arms to calibration had no measurable
  prior-specific effect**; the rise is generic rhat inflation in
  mid/dense-cover cells, not prior-shift detection. Expected-error
  medians under shift rise only ~1–2%.
- Scenario-conditional coverage (the stricter reading) **fails**:
  wet soil 82.3% → 85.0% (improved, still <87), B11 dropout
  81.5% → 81.1% (flat), senescence-brown 84.7% → 81.0% (worse),
  thin cloud 86.9% → 86.5%. Mechanism: Mondrian correctly shrinks
  easy good-flag/low-NDVI cells (multiplier down to ~0.35), and hard
  stress rows landing in those cells lose coverage. Observable regime
  proxies do not identify the stress type well enough to fix
  scenario coverage while holding pooled 90% and width ≤ +15%
  (offline variants — finer cells, pred/dist/LUT bins, multiplier
  floors — all either keep worst-scenario ≈81–84% or push pooled
  coverage to ≥91.5%).
- Subscores: aleatoric responds to spectral corruption (median clean
  0.17 → dust 2.98, senescence 1.47, B5 dropout 1.42, thin cloud
  0.97; wet soil only 0.31), epistemic responds to unfamiliar spectra
  (clean 0.35 → dust 1.41, geometry 0.69, senescence 0.66, wet 0.57)
  and tracks |error| better within groups (Spearman ~0.4–0.56 vs
  aleatoric ~0.1–0.43, rhat ~0.57–0.66). Neither responds to prior
  shift (epistemic 0.350 baseline → 0.354–0.358 shifted; aleatoric
  0.177 → 0.246–0.260, weak). Subscores are a useful diagnostic
  decomposition, not a prior-shift detector.

## Verdict
**Keep the current frozen layer; do not adopt Mondrian as a
replacement yet.** It fixes regime-cell coverage (87.7% worst big
cell, pooled 90.3%, +7.5% median width, ordering preserved) and
improves wet-soil coverage, but it does not fix B11-dropout coverage,
worsens senescence-brown scenario coverage, and prior-shift
calibration arms add nothing measurable. The honest next step is a
stress-type-aware signal (e.g. diagnostic latents from Exp42, which
typed dust/out-of-domain but not wet soil) feeding the regime
definition, or accepting pooled-90% with disclosed scenario gaps.
Outputs: `outputs/{summary.json,coverage_by_group.csv,
coverage_by_cell.csv,prior_shift_response.csv,subscores.csv,
mondrian_calibration.csv,run.log}`; figure
`figures/fig1-fa-regime-conformal.png` (visually checked).
