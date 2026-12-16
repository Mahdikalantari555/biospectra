# Physics-guided retrieval: non-neural methods versus deep-learning comparators

This addendum separates papers that explicitly embed physics into a learned architecture from papers that improve a physical inversion using priors, constraints or numerical optimization.

## A. Explicit physics-guided neural architectures (benchmark only)

### Zérah, Valero & Inglada (2023) — Physics-Constrained Deep Learning for Biophysical Parameter Retrieval from Sentinel-2

The preprint proposes a physics-guided, data-driven inversion of PROSAIL. The radiative-transfer model is incorporated into the neural architecture, and unlabeled Sentinel-2 imagery is used for self-supervised probabilistic inversion of PROSAIL parameters. The study assesses LAI and canopy chlorophyll against in-situ observations from four campaigns at three European sites and compares with SL2P.

**Relevance:** this is a close conceptual reference for physics-guided parameter retrieval and provides a useful benchmark for the idea of using the forward model inside the learning process.

**Why not implement first:** it is still a neural architecture. The proposed thesis experiment can test the same physical consistency principle more transparently through bounded inversion, priors, and an explicit observation residual without adding neural architecture complexity.

Author manuscript: https://hal.science/hal-04345612/document  
SciSpace record: https://scispace.com/papers/physics-constrained-deep-learning-for-biophysical-parameter-3e5w6rcnxh

### Mensah et al. (2025) — Physics-informed Transformer-VAE for PROSAIL inversion

This arXiv preprint uses a Transformer-VAE with a differentiable PROSAIL decoder to infer physically plausible leaf and canopy parameters from Sentinel-2-related simulated data, with evaluation against field datasets.

**Relevance:** contemporary example of a differentiable physical forward model embedded in a deep architecture.

**Why not implement first:** Transformer-VAE complexity is not justified for the current small synthetic identifiability experiment, and the target variables / evaluation focus reported in the abstract are LAI and CCC rather than the Cw–Cab separation that is central here.

Full text: https://arxiv.org/abs/2511.10387  
SciSpace record: https://scispace.com/papers/physics-informed-transformer-vae-for-biophysical-parameter-70j4o4gx7duy

## B. Lightweight physics-constrained alternatives

### EO-LDAS (Chernetskiy et al., 2017)

EO-LDAS combines a canopy RTM with variational data assimilation. Its regularization options include:
- prior constraints on unknown parameter ranges;
- temporal regularization through a dynamic vegetation model;
- spatial regularization;
- multi-sensor observation constraints.

The work reports that these constraints can reduce uncertainty in retrieved LAI and chlorophyll. It is not a neural network, but the complete multi-sensor assimilation system is broader than the first project experiment.

**Project use:** cite as conceptual precedent for physical priors and temporal regularization. Do not reproduce the full EO-LDAS system in the first version.

Chapter record: https://doi.org/10.1002/9781118793787.CH7  
SciSpace record: https://scispace.com/papers/earth-observation-land-data-assimilation-system-eo-ldas-2ccp8a112x

### Active learning for kernel-based hybrid retrieval (Muñoz-Marí et al., 2022)

This work evaluates six active-learning methods to select informative RTM-simulated samples for kernel-based regression of LAI and chlorophyll. The reported active-learning strategies outperform random sampling and reduce the number of training samples needed.

**Project use:** only relevant if a small GPR / kernel regressor is retained after physical inversion has been evaluated. It does not replace physical inversion and should not be part of the initial implementation.

Record: https://doi.org/10.48550/arXiv.2012.04468  
SciSpace record: https://scispace.com/papers/active-learning-methods-for-efficient-hybrid-biophysical-x2c2fqxs0zy2

## C. Recommended method ranking for this project

| Rank | Method | Neural network? | CPU suitability | Initial decision |
|---|---|---:|---|---|
| 1 | Constrained LUT + top-k aggregation | No | High | Implement first |
| 2 | Robust spectral cost function / M-estimator | No | High | Implement as LUT ablation |
| 3 | Bounded nonlinear least squares | No | High for few free parameters | Baseline / local refinement |
| 4 | MAP / Bayesian prior regularization | No | High to medium | Implement after prior distributions are justified |
| 5 | Jacobian / optimal-estimation uncertainty | No | High for a small parameter set | Add to identifiability diagnostics |
| 6 | Multi-scale variational inversion | No | Medium | Optional if local minima are observed |
| 7 | GPR / KRR with active learning | No deep network, but learned model | Medium; depends on sample count | Optional benchmark only |
| 8 | Physics-constrained deep learning | Yes | Not preferred | Literature comparator only |
| 9 | Transformer-VAE | Yes, heavy | Low relative to current need | Exclude from initial scope |

The strongest scientific contribution is not to rename a regularized LUT as “physics-guided”. It is to define an explicit physically meaningful inverse objective, show which constraints reduce Cw/Cab ambiguity, quantify uncertainty, and test the result under nuisance-parameter variation and realistic sensor response.
