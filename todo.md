# BioSpectra — TODO

## Current priority: Scientific Audit

The active plan and acceptance criteria are documented in
[`docs/scientific_audit/00_audit_plan.md`](docs/scientific_audit/00_audit_plan.md).

- [ ] **A — Reproducibility:** record baseline environment and dependencies; inspect clean-checkout execution; run existing tests and documented small experiments; inventory data inputs and machine-specific paths.
- [ ] **B — Forward physics:** verify the implemented PROSPECT variant and FourSAIL equations against independent references; test units, domains, physical bounds, limiting cases, and sugarcane-specific modules.
- [ ] **C — Sentinel-2 operator:** obtain traceable official SRFs for the platforms used; verify normalization, wavelength integration, units, and band simulation.
- [ ] **D — Inversion/statistics:** audit objective functions, priors, bounds, Jacobian/Fisher diagnostics, Profile Likelihood, optimizer convergence, identifiability, and uncertainty coverage.
- [ ] **E — Independent experiments:** run cross-model validation, fair PROSAIL comparison, structural ablations, noise/SRF sensitivity, and appropriately scoped public-data validation.
- [ ] **F — Final assessment:** classify scientific claims as verified, conditional, preliminary, or unsupported; publish the final audit report.

## Rules

- Preserve the current baseline and existing results.
- Do not equate leaf EWT, sheath moisture (LSM), and canopy water content (CWC).
- Do not treat same-model synthetic recovery as independent validation.
- Do not claim local sugarcane accuracy without independent local reference data.
- Record every finding with evidence and a verification criterion; mark it fixed only after the criterion passes.

**Baseline at plan creation:** `1a3c0ca2d58aa92bd9a4d25a3b48a8ae4f6d0ac9` (`main`).
