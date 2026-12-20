# Note — Rodenbäck, Manß, Schneider & Stahl 2027 (full-text read)

## Citation

Rodenbäck, E., Manß, C., Schneider, J., & Stahl, F. (2027). Towards interpretable
satellite index formulas from multispectral data using feature relevance and
symbolic regression. In M. Bramer & F. Stahl (Eds.), *SGAI 2026* (Lecture Notes
in Artificial Intelligence, vol. 17245, pp. 146–159). Springer.
https://doi.org/10.1007/978-3-032-45236-8_11

## Type and evidence level

Conference paper, 14 pp., Springer LNAI 17245; © The Author(s), under exclusive
license to Springer Nature Switzerland AG 2027. Not open access. Full-text read
2026-12-20 from the locally supplied PDF
(`/home/mahdi/RS/Research/Papers/Thesis/2027 Rodenbäck et al. - Interpretable-Satellite-Index-Formulas-Feature-Relevance-Symbolic-Regression.pdf`).

Methodological/staged-workflow study with two controlled index-recovery
benchmarks and two small real-world aquatic-vegetation datasets. Pixel-level
random splits (64/16/20), seven RF/NN runs and five SR runs per experiment.
Evidence level: L0/L1 plus L2-relative comparisons on the paper's own data.
No L3 field validation; no sugarcane or Khuzestan data; no stress/anomaly
labels; no independent unseen-location/scene/date validation.

## Method in brief

Staged workflow:
1. **Pixel-level preparation.** Sentinel-2 bands and pixel-level targets are
   aligned to a 10 m S2 grid; an optional mask removes invalid/unannotated
   pixels. Valid samples from all scenes/dates are concatenated and split at the
   pixel level 64/16/20% (seed 42). Samples from the same scene/date may occur
   in multiple subsets.
2. **Predictive models and relevance.** RF (300 trees) and a feed-forward NN
   (two hidden layers of 64, LeakyReLU, Adam, early stopping) are trained on
   the training split. SHAP values (TreeExplainer/DeepExplainer; up to 5,000/
   1,000 test samples; 100 background samples for DeepExplainer) are averaged
   per model, normalized to sum to one, and averaged across the two model types.
   Bands are ranked by cumulative aggregated relevance; selection stops at
   τ = 0.95 with a minimum of 2 and maximum of 6 bands. These hyperparameters
   were not optimized.
3. **Symbolic regression.** PySR 1.5.9, five seeds (42–46), 300 iterations,
   operators +, −, ×, ÷ and unary `clip01`, maximum expression size 16, default
   population/complexity settings. The final candidate is the simplest
   expression within 1% of the best validation MSE; test performance is reported
   as R². Reduced-iteration runs were used only for a preliminary convergence
   comparison.

## Data sets

- **NDVI recovery:** target (B08 − B04)/(B08 + B04); 444 valid pixels from
  three S2 dates. Expected bands B04/B08.
- **Aquatic plant index recovery:** target `clip01(5.5·(B05 − B04)/(B05 + B04))`
  derived from the water-plant component of the Sentinel-2 APA custom script;
  10,296 valid pixels from six S2 dates. Expected bands B04/B05.
- **Harvester-based aquatic vegetation removal:** image-based detections of
  removed vegetation along harvesting trajectories; S2 imagery before harvesting
  as an indirect proxy for pre-harvest aquatic vegetation. 976 valid pixels,
  18 harvesting dates (July/August 2024 and 2025), six temporally associated
  S2 scenes; temporal offset 0–53 d, mostly within about three weeks.
- **UAV-derived aquatic vegetation:** UAV orthomosaic labels averaged during
  resampling to the 10 m S2 grid, giving fractional vegetation cover; Masch
  Lake; 535 valid pixels, one acquisition (17 June 2025), no temporal offset.

## Key results (Table 2, mean test R² ± SD)

| Experiment | RF | NN | SR selected bands | SR all bands | SR inputs (Sel/All) | Expression complexity (Sel/All) | Recurrent bands (Sel/All) |
|---|---|---|---|---|---|---|---|
| NDVI recovery | 0.845 ± 0.036 | 0.972 ± 0.009 | 1.000 ± 0.001 | 0.996 ± 0.004 | 6 / 11 | 8.6 / 7.8 | 2 / 2 |
| Aquatic plant recovery | 0.983 ± 0.007 | 0.990 ± 0.008 | 0.992 ± 0.008 | 0.991 ± 0.009 | 3 / 11 | 14.8 / 13.6 | 2 / 2 |
| Vegetation removal | 0.285 ± 0.074 | 0.206 ± 0.101 | 0.160 ± 0.068 | 0.145 ± 0.073 | 6 / 11 | 13.8 / 10.6 | 3 / 2 |
| UAV-derived vegetation | 0.740 ± 0.111 | 0.612 ± 0.185 | 0.468 ± 0.094 | 0.493 ± 0.102 | 6 / 11 | 13.2 / 11.6 | 3 / 1 |

- **Controlled benchmarks:** near-perfect mean performance. NDVI was recovered
  exactly as (B08 − B04)/(B04 + B08), with B04/B08 recurrent in all runs. The
  aquatic plant benchmark selected the expected B04/B05 bands and achieved low
  error (0.992 selected vs 0.991 all) but did not recover the original expression
  exactly.
- **Real-world targets:** substantially lower and more variable. The harvester
  target was weakly related to S2 bands (RF 0.285, NN 0.206, SR 0.160/0.145);
  the UAV target was better (RF 0.740, NN 0.612, SR 0.468/0.493). SR was below
  RF by 0.125 (removal) and 0.272 (UAV); SR-all was slightly higher than
  SR-selected for UAV (0.493 vs 0.468).
- **Band selection:** reduced SR inputs from 11 to 3–6 bands without a marked
  mean R² loss in the examined experiments. It did **not** consistently reduce
  expression complexity (selected was sometimes higher: 8.6 vs 7.8; 14.8 vs
  13.6; 13.8 vs 10.6; 13.2 vs 11.6) and showed no consistent runtime or
  run-to-run variability advantage. Recurrent band usage was 2–3 bands.
- **Diagnostics:** low RF/NN/SR performance together suggested weak target
  recoverability (harvester); a large model-vs-SR gap suggested a more expressive
  search space or less restrictive band selection might help. This is a secondary
  diagnostic, not evidence that feature selection improves SR.

## Selected expressions (Table 3)

The NDVI expression is unambiguous:
`I_SR,NDVI = (B08 − B04)/(B04 + B08)`.

The aquatic-plant, harvester-removal and UAV expressions are printed in a
two-column layout that pdftotext interleaved; the extraction is partially
garbled. I do not restate them as formulas here. Read Table 3 of the published
PDF. The aquatic-plant target itself is
`clip01(5.5·(B05 − B04)/(B05 + B04))`; SR recovered the expected B04/B05 bands
but not the exact expression. The selected real-world expressions combined
visible, red-edge and NIR bands (B03, B04, B05/B07, B08), which is spectrally
plausible.

## Limits / warnings

- **Random pixel-level splits leak spatial and temporal correlation.** Pixels
  from the same scene/date can appear in train and test, so reported R² may
  overestimate performance on unseen locations, scenes or dates. The authors
  explicitly call for spatial, temporal or scene-level splits. This is the
  most important limitation for any use as a benchmark.
- Real-world datasets are small and label-dependent: 976 pixels (harvester
  trajectories, indirect removal proxy, 0–53 d offsets) and 535 pixels (one UAV
  date). The harvester target is not a direct vegetation measurement; it carries
  incomplete coverage, variable harvesting intensity, geolocation and detection
  errors. UAV labels are fractional cover from a single date/area.
- Feature relevance is model-based and not causal; it reflects learned
  correlations and aggregation choices (equal weight per model type). Low model
  accuracy degrades relevance. Alternative single-model/correlation rankings were
  not evaluated; τ, min/max bands, seeds and PySR settings were not optimized.
- Expressions are compact empirical candidates, not physically unique
  relationships. Results depend on the operator set, expression-size limit,
  preprocessing and target scaling. `clip01` and the 1% selection rule are
  workflow choices.
- No complexity/runtime advantage from band selection was demonstrated; the
  five-run comparison is insufficient for general effects. No independent
  spatial/temporal validation, no transferability claim, no Sentinel Hub deployment
  test.

## Relevance to CropStress / biospectra

- **BioSpectra Experiment 06 (water-index discovery).** Directly relevant as a
  staged-workflow reference: predictability check → SHAP/model-based band
  relevance → reduced band subset → PySR → complexity-aware candidate selection
  → test evaluation. Its diagnostic (compare RF/NN/SR) is useful for judging
  whether a target is recoverable and whether SR is losing accuracy relative to
  a flexible model. However, the paper used random pixel splits and small real
  datasets; any local adoption must use spatial/temporal/scene splits, larger
  labels, and pre-registered metrics. The paper found no complexity or runtime
  advantage from band selection, so do not assume that filtering bands makes SR
  simpler or faster.
- **Relation to Chrysostomou et al. (2026).** Chrysostomou applies SR directly
  to a predefined band set with WorldCover thematic labels and JM separability;
  Rodenbäck adds a relevance-model pre-filter, continuous pixel-level targets,
  controlled recovery benchmarks and real-world aquatic vegetation. The former
  targets broadly transferable vegetation/water mapping; the latter targets
  application-specific aquatic-vegetation formulas. They are complementary, not
  competing, and neither validates CWC or stress.
- **CropStress framing.** Index-discovery/interpretability background only. It
  supports the distinction between candidate formulas, fitted proxies and
  validated indices, and warns that pixel-level random splits can inflate
  apparent performance. It is not evidence for stress/anomaly detection or for
  any Khuzestan sugarcane claim.

## Uptake / next candidate actions

Use as a methodological reference for staged index discovery and for the
predictability/relevance/SR diagnostic, not as a validated pipeline. If a local
experiment adopts the workflow, record it as a scoped change with spatial/temporal
or scene-level splits, a locked test, pre-registered complexity/runtime metrics,
and explicit label-proxy documentation. Do not promote the paper's R² values to
field or crop-specific accuracy claims.