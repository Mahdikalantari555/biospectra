# Experiment 07 — Finding

**Status: implementation and GitHub Actions CPU smoke pilot pass; confirmatory runs pending.**

Question: are selected sparse terms, coefficients, predictions and candidate-vs-NDMI performance stable across independent PROSAIL designs?

Panel A: independent training seeds with shared independent validation and locked test sets. Panel B: independent train/validation/test triplets. Panel C: broad reference design, alternative Cw/LAI support, weak/moderate positive rank dependence and dense-canopy stress. All alternatives are explicitly synthetic sensitivities, not empirical crop priors.

Every panel compares against the frozen Experiment 06 NDMI affine calibration; neither baseline nor candidate is recalibrated. Training-only scaling and validation-only alpha selection are retained. Failed replicates and convergence sweeps are recorded.

Outputs include term inclusion denominators, coefficient sign/magnitude summaries, per-replicate standardized and original-unit coefficients, alpha sweeps, expression complexity, performance distributions and paired bootstrap CIs, common-reference per-sample predictions/agreement/spread, and recurrent-term collinearity.

**Software smoke evidence only:** GitHub Actions (Ubuntu 26.04, Python 3.11.18), seed 7007, 1 replicate for A/B, n=32 training and n=16 validation/test/reference: A=1 success, B=1 success, 0 failures; wall 9.20 s, peak RSS 365,732 KB. This is not a confirmatory result and is not the user's Fedora micromamba geo environment.

Target: green-leaf canopy CWC = 10 × Cw[cm] × one-sided green LAI, kg m⁻² ground. Excludes stem/sheath water. EWT/Cw is not CWC or physiological RWC.

**No full 20-replicate experiment has been executed.** No scientific stability finding or field-accuracy claim is made.
