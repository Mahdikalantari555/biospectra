# Experiment 07 — Finding

**Status: implemented; pending local tests and execution.** No Experiment 07 run is claimed.

Question: are selected sparse terms, coefficients, predictions and candidate-vs-NDMI performance stable across independent PROSAIL designs?

Panel A: independent training seeds with common validation and locked test. Panel B: independent train/validation/test triplets. Panel C: reference uniform domain plus synthetic support/correlation sensitivity scenarios. Each fit uses training-only scaling and validation-only alpha selection. Locked test is evaluated once per replicate after selection.

Target: green-leaf canopy CWC = 10 × Cw[cm] × one-sided green LAI, kg m⁻² ground. Excludes stem/sheath water. EWT/Cw is not CWC or physiological RWC.

Outputs: replicate metrics, term inclusion, coefficient records, prediction agreement, prior scenario metrics, summary with runtime/RSS and hashes.

Acceptance: interpret structural stability separately from prediction/performance stability. No crop-prior or field-accuracy claim. Full run requires local CPU profiling first.
