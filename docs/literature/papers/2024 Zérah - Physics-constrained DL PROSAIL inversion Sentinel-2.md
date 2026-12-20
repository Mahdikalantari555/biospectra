# Note — Zérah, Valero & Inglada 2024 (full-text read)

## Citation

Zérah, Y., Valero, S., & Inglada, J. (2024). Physics-constrained deep learning for
biophysical parameter retrieval from Sentinel-2 images: Inversion of the PROSAIL
model. *Remote Sensing of Environment*, 312, 114309.
https://doi.org/10.1016/j.rse.2024.114309

## Type and evidence level

Peer-reviewed article, 27 pp., open access (CC BY). Full-text read 2026-12-20 from
`/home/mahdi/RS/Research/Papers/Thesis/2024 Zérah - Physics-Constrained-DL-Biophysical-Parameter-Retrieval-PROSAIL-Inversion-Sentinel-2.pdf`.

Methodological study with in-situ validation over four field campaigns at three
European sites: 211 LAI and 121 canopy chlorophyll content (CCC) measurements
(FRM4Veg Barrax and Wytham, BelSAR Gembloux maize/wheat). Evidence level:
L1 (implementation/in-model) plus L2-relative comparison against the SNAP
Biophysical Processor on in-situ data. No L3 field validation; no sugarcane or
Khuzestan data; no anomaly detection or stress inference.

## Method in brief

- **Forward model.** PROSAIL = PROSPECT-5 + 4SAIL, implemented in PyTorch with
  automatic differentiation. Soil is a linear mixture of dry and wet reference
  spectra (brightness rS and wetness ρS); Cw is derived from relative water content
  and Cm; the leaf inclination distribution is Campbell's ellipsoidal function
  controlled by mean leaf angle α; Sentinel-2 bands are convolved with sensor SRFs.
- **PROSAIL-VAE.** The encoder maps Sentinel-2 reflectances and observation angles
  to the parameters of marginal truncated-normal distributions for all 11 PROSAIL
  inputs. The decoder is the differentiable PROSAIL model. Training is
  self-supervised on unlabeled S2 patches: latent BV samples are passed through
  PROSAIL, converted to S2 bands, and reconstructed by the encoder. The loss is
  reconstruction + βKL × KL to uniform priors; sampling is constrained to the BV
  definition ranges by truncated-normal reparameterization. At inference only the
  encoder is used.
- **Architectures / priors.** Pixel-wise MLP versus spatial CNN; 32 neurons per
  layer, three residual blocks, 3×3 first convolution (1×1 elsewhere). Prior
  configurations: no prior (NP), LAI (L), LAI+Cab (LC), all variables (AV);
  βKL ∈ {0, 1, 2}. Ten seeds per configuration; two-phase training (10 epochs at
  lr 1e-3, then 300 epochs with a cyclical scheduler from 5e-4 to 1e-8, plateau
  reduction after five epochs).
- **Supervised reference.** MPSR uses the same pixel-wise encoder, trained on
  3 × 10⁵ PROSAIL simulations (PROSPECT-5 + 4SAIL, co-distribution type 2) with a
  truncated-Gaussian negative log-likelihood. The pre-trained SNAP Biophysical
  Processor (BVNET, PROSPECT-3 + SAILH) is the operational baseline.
- **Data.** 14 Sentinel-2 MGRS tiles, 1–3 regions of interest (5120 × 5120 m),
  acquisitions January 2016–December 2019, cloud coverage < 3%. Each 512 × 512
  patch is split into 16 disjoint 128 × 128 patches (14 training, 1 validation,
  1 testing). Totals: 23,984 training / 1,728 validation / 108 testing patches
  (24,559,616 / 1,769,472 / 1,769,472 pixels).
- **In-situ.** FRM4Veg Barrax (Spain) and Wytham (UK), BelSAR Gembloux (Belgium).
  Elementary sampling units of 20 × 20 m; digital hemispherical photography, SPAD-502
  measurements converted to leaf chlorophyll content and combined with LAI to give
  CCC = LCC × LAI; BelSAR plant area index / green area index interpreted as LAI;
  alfalfa discarded; predictions linearly interpolated between the two closest S2
  dates; uncertainty intervals interpolated the same way.
- **Simulation studies.** BVNET trained under LAI distribution mismatch (KLD
  between training and test LAI distributions), PROSPECT-5 versus PROSPECT-D, and
  co-distribution type 1 versus type 2; 40,000 simulations per data set, 10–20
  models per configuration.

## Main results

Best PROSAIL-VAE configuration (Pix-B2-L: spatial encoder, βKL = 2, LAI prior)
versus SNAP (Table 6):

| Variable | Site | SNAP RMSE | PROSAIL-VAE RMSE |
|---|---|---|---|
| LAI | BelSAR | 1.22 | 1.30 |
| LAI | Barrax 2018 | 1.43 | 1.42 |
| LAI | Barrax 2021 | 0.48 | 0.72 |
| LAI | Wytham | 1.77 | 1.21 |
| LAI | All | 1.24 | 1.16 |
| CCC | Barrax 2018 | 83.92 | 27.60 |
| CCC | Barrax 2021 | 84.53 | 20.51 |
| CCC | Wytham | 101.35 | 80.78 |
| CCC | All | 88.08 | 42.33 |

Overall LAI MPIW 4.04 and CCC MPIW 138.18 μg cm⁻²; overall PICP 0.95 (LAI) and
0.94 (CCC). The VAE beats SNAP on CCC at every site and on overall LAI, but is
worse on BelSAR LAI and Barrax 2021 LAI. The result is mixed, not a uniform
win.

Uncertainty behavior: most configurations reach the 0.95 PICP target, except
PROSAIL-VAE-NP, which underestimates uncertainty (narrower intervals), and
PROSAIL-VAE-LC/AV, which reach PICP ≈ 1 with intervals too wide (uncertainty
overestimated). Barrax 2018 LAI PICP was 0.88 (under-coverage). Adding KLD
regularization (βKL > 0) widens intervals and generally lowers accuracy slightly.
The all-variable (AV) prior was worst; LC was best on BelSAR and L was best on
Barrax 2018. Spatial versus pixel encoder made no notable difference as
configured: only the first convolutional layer spans more than one pixel, and the
reconstruction loss does not inject spatial context.

Diagnostics and discovered structure: N is poorly estimated (mass concentrated at
the lower bound 1.2, monocot-like); Cab is low partly because CCC saturates at
250 μg cm⁻² and SNAP overpredicts CCC; Cm saturates at its upper bound 0.011;
Cw saturates at its lower bound 0.0075 but predictions remain below 0.03; the
hotspot parameter correlates with LAI (h ∝ 1/LAI), matching SAIL theory; Cc is
negatively correlated with Cab, contrary to expectation, and has little S2
spectral leverage (B2/B3 only). The co-distributions inferred from S2 differ from
the simulation priors, suggesting that the arbitrary co-distributions used in
simulation training may not reflect real relationships. The paper also reports
that BVNET performance degrades as train/test LAI distribution mismatch (KLD)
increases, for both simulated and in-situ data; the best BVNET configuration is
case-dependent.

Code: https://src.koda.cnrs.fr/smrxmlbw/prosailvae

## Relevance to CropStress

- Demonstrates a physics-guided, self-supervised route to probabilistic
  multi-parameter retrieval that does not require engineering simulation input
  distributions. This is relevant to the thesis's "physics-constrained" framing
  and to uncertainty reporting.
- Reinforces the thesis rule that retrieval outputs are model-derived, not
  measurements: the paper itself reports ill-posedness, weak identification of
  several PROSAIL parameters, and a model-selection procedure that used in-situ/
  test data (an acknowledged overfitting risk).
- Supports using probabilistic/ensemble outputs and reporting PICP/MPIW rather
  than point RMSE alone.
- Does not support any claim about water stress, anomaly detection, or sugarcane
  in Khuzestan.

## Limits / warnings

- Not a sugarcane or Khuzestan study; no field data for water stress; no
  anomaly-detection evidence.
- Model selection used the in-situ/test data; the authors note that this can
  overfit operationally and that reconstruction loss does not predict retrieval
  accuracy. Treat the best-model comparison as one selection, not a validated
  deployment.
- The differentiable PROSAIL + VAE pipeline is computationally heavier than a LUT;
  the paper used an NVIDIA Tesla V100-SXM2-32GB and 64 GB RAM. CPU-only
  feasibility was not demonstrated.
- N, Cc, Cb and Cm are weakly identified; do not present their predictions as
  physical measurements. CCC is derived as LCC × LAI, accumulating both errors.
- The spatial encoder did not help as configured; spatial context is not a
  general cure for equifinality.
- Only Europe; no cross-sensor or global transfer claim.

## Uptake / next candidate actions

Use as a conceptual reference for probabilistic physics-guided inversion,
priors and uncertainty diagnostics — not as a template to copy. If an uncertainty
or self-supervised extension is ever pursued, it needs its own scope record,
CPU smoke test and pre-registered metrics; the project's current recommended path
remains deterministic LUT/constrained inversion first.