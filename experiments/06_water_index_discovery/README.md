# Experiment 06 — Sentinel-2 water-content index discovery

**Status:** designed; implementation and local execution pending.  
**Primary target:** green-canopy CWC (kg m-2 ground).  
**Method:** PROSAIL-controlled synthetic experiments + constrained symbolic regression.  
**Sensor:** Sentinel-2 MSI first; Landsat 8/9 is a later extension.  
**Full protocol:** [Research program](../../docs/water_content_index_research_program.md).

## Purpose

Discover and test compact Sentinel-2 spectral expressions for green-canopy water content. This is not a one-shot formula-fitting exercise. Experiment 06 is an umbrella experiment with sequential modules (06A–06H), each with an explicit decision gate. The first implementation milestone is 06A–06C; symbolic discovery must not start until the target, units, SRF operator and baseline calculations pass audit.

## Modules

| Module | Scope | Deliverable |
|---|---|---|
| 06A | Target/unit/SRF audit | Unit tests, SRF provenance and verified simulation contract |
| 06B | Baseline benchmark | NDMI/NDII, NDWI variants, MSI, GVMI, NMDI, NDVI and red-edge responses |
| 06C | Sensitivity and feature screening | Cw-selectivity and nuisance-confounding report |
| 06D | Constrained symbolic regression | Ranked equations and Pareto frontier |
| 06E | Robustness/falsification | Noise, SRF, geometry, soil, structure and domain-shift results |
| 06F | Target comparison | Separate EWT, CWC and normalized relative-target outcomes |
| 06G | Landsat 8/9 extension | Sensor-specific and cross-sensor transfer report |
| 06H | Real-image plausibility | Frozen-index time series/maps and negative controls |

## Implementation principles

- Use `micromamba run -n geo python ...` for all Python work. Do not create another environment.
- Use the existing pinned PROSAIL implementation only after verifying its exact Cw unit and LAI convention.
- Convolve simulated spectra with official Sentinel-2 MSI SRFs. The current Gaussian SRF approximation is not acceptable for final discovery claims.
- Use a deterministic space-filling design and preserve latent parameters, seeds and split identifiers.
- Use separate discovery, validation and locked test designs. No latent spectrum or its noisy variants may cross splits.
- Start with a small CPU pilot. Profile runtime and memory before increasing sample count or symbolic-search complexity.
- No GPU, heavyweight neural network or raw-data commit is required.
- Do not use true physiological RWC as a synthetic label: PROSAIL Cw does not encode the fresh/dry/turgid-mass definition.
- Do not call synthetic CWC accuracy field validation.

## Planned source layout

The implementation should remain modular and testable. Proposed layout (adjust only after inspecting current repository conventions):

```text
experiments/06_water_index_discovery/
  README.md
  FINDING.md
  config/
  src/
    targets.py
    srf_operator.py
    indices.py
    design.py
    sensitivity.py
    symbolic_search.py
    robustness.py
    reporting.py
  tests/
  outputs/                 # ignored; immutable run directories
```

Shared PROSAIL and SRF utilities should be reused where appropriate; do not copy existing retrieval code just to make the experiment self-contained. Keep experiment-specific target construction and discovery logic local and explicit.

## First implementation milestone

1. Inspect and reuse the pinned PROSAIL forward model, official SRF assets and existing CWC conversion only after unit verification.
2. Implement target and baseline-index unit tests.
3. Build the controlled synthetic design and official-SRF observation operator.
4. Run 06A/06B pilot, then 06C sensitivity screening.
5. Freeze the feature grammar and split manifest before 06D.
6. Only then implement symbolic regression and subsequent robustness arms.

## Execution

No execution command is declared yet because the implementation entry point and configuration are pending. Once implemented, this README and `FINDING.md` must be updated with exact commands and resource estimates. Never mark the experiment executed based on tests alone.

## Interpretation

The strongest permissible conclusion from synthetic modules is a candidate index with measured sensitivity and robustness within the tested PROSAIL/Sentinel-2 simulation domain. Module 06H can add evidence of real-scene plausibility and temporal coherence. Absolute CWC accuracy and physiological stress interpretation still require independent compatible field observations.
