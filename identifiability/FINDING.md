# Finding — Sentinel-2 CWC identifiability under soil and weed confounding

**Status: Pending execution.** Implementation has been committed; no experiment run or scientific result is claimed by this document.

## Research question

Can green leaf-canopy CWC of sugarcane be identified and retrieved from Sentinel-2 MSI reflectance when leaf/canopy nuisance parameters, soil background and weed contamination vary? Under which synthetic conditions should retrieval be treated as unreliable?

## Hypotheses

- H1: S2 MSI bands exhibit measurable local sensitivity to Cw/LAI-derived CWC.
- H2: allowing LAI and other nuisance parameters to vary reduces local CWC identifiability relative to a controlled reference.
- H3: soil-background variation degrades CWC retrieval, especially at lower LAI.
- H4: weed mixture degrades CWC retrieval as the imposed weed fraction increases.
- H5: combined soil and weed stress produces the largest degradation or uncertainty.
- H6: local identifiability diagnostics can help flag high-error synthetic subsets. This remains exploratory until independently calibrated.

## Design

Four seeded Latin-hypercube scenarios: clean reference, soil variation, weed mixture and combined stress. Forward simulations use PROSAIL-D and the committed S2A MSI v5 average SRF CSV. Weed contamination is represented by linear areal mixing of a generic PROSAIL-D weed endmember with the sugarcane spectrum. Soil variation uses PROSAIL `psoil` and `rsoil` controls.

The primary target is green leaf-canopy CWC:
`CWC_kg_m2 = 10 * Cw_cm * LAI`.
Stem/sheath water is excluded. No local field labels are assumed.

## Metrics

Per-band sensitivity; scaled-Jacobian SVD rank and condition number; Fisher information; delta-method local CWC standard error; held-out synthetic RMSE, MAE, bias, R² and Spearman rho, overall and by scenario.

## Acceptance criteria

Software acceptance requires focused tests, a PROSAIL-enabled smoke run, reproducible metadata and complete scenario outputs. Scientific acceptance is intentionally not pre-decided: compare all scenarios and report negative results. No threshold is called reliable until calibrated on independent observations.

## Evidence classification and limitations

All generated evidence is synthetic PROSAIL-D / synthetic mixture evidence. Same-model synthetic retrieval is not independent validation. The generic weed spectrum is not measured locally; linear mixing omits canopy layering and multiple scattering. Soil parameters are not measured soil spectra. Local Jacobian uncertainty is not calibrated prediction uncertainty. Real Sentinel-2 imagery is not used by the first-stage run. No crop-specific or geographic accuracy claim is supported.

## Execution record

- **Execution status:** Pending execution.
- **Exact command:** to be recorded after local run.
- **Environment / package versions:** to be recorded after local run.
- **Seed / runtime / exit status:** to be recorded after local run.
- **Artifacts:** expected under `identifiability/outputs/<run_name>/`; no outputs committed.
- **Review:** pending actual execution and scientific inspection.
