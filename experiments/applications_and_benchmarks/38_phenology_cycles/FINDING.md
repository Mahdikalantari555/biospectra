# Exp38 — Phenology cycles per farm + phase-aware stress score

Status: executed 2026-12-29. Seed 20261229, priors-env Python 3.12.3, runtime ~23 s.
Command: `OMP_NUM_THREADS=2 ~/workspace/RS/Thesis/data/priors-env/bin/python experiments/applications_and_benchmarks/38_phenology_cycles/src/phenology_cycles.py`
Input: Exp37 Landsat farm series, 490 farms × 746 dates, 2013–2026.
Claim boundary: anomaly / field-visit priority only; no stress-type distinction.

## Cycle extraction (per farm, from NDVI/CWC series alone)
Harvest = smoothed NDVI falls ≥0.45 → ≤0.30 within 75 d. Phase per date from
smoothed NDVI level + 30-d derivative: bare / establishment / active / peak /
senescence. 4,857 complete cycles >180 d; median length 384 d (IQR 343–576),
median 10 cycles/farm over 13 yr. Harvest months concentrate Nov–Feb
(Nov 1131, Dec 1111, Jan 824, Feb 1024 of 4857), matching Khuzestan sugarcane
harvest calendar; almost none May–Sep. Phase shares: peak 42.5%, bare 23.9%,
establishment 18.5%, active 8.8%, senescence 6.3%. Ratoon vs plant-cane not
reliably separable from these parameters alone (cycle-length spread mixes
ratoon, fallow and missed detections) — reported as limitation, not claimed.
Exp23 archetypes (S2, population clusters) are superseded for this purpose by
per-farm phase: archetype baseline failed (AUC 0.562) because ratoon phase
shifts between years; per-farm cycle alignment fixes exactly that.

## Phase-aware score vs Exp37 ungated
Gate: alerts only establishment/active/peak with phase-specific 95th-percentile
thresholds; bare/senescence suppressed. Same injection protocol as Exp37:
- AUC 0.897 → **0.917**; first-observation detection 56.3% → 57.4%
- Real alert rate Dec–Apr: 23.4% → **5.8%** (harvest-transition false alarms removed)
- Real alert rate Jun–Sep: 3.9% → 2.4%
- AUC by injected phase: peak 0.914, active 0.863, senescence 0.810
Phase-specific thresholds show why: senescence 95th pct score 2.73 vs peak 0.76 —
one global threshold cannot work across phases.

## Recommendation
Phase-awareness is required, not optional: without it ~1 in 4 winter/spring
observations alerts, mostly harvest. With per-farm phase gating the method is
defensible as visit-priority screening. Remaining gaps: April alert rate still
~10% (establishment noise), ratoon/plant-cane separation, dust-day check.
