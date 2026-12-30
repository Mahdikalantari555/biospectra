# Cycle 5 — Architectural isolation of reconstruction (2026-12-30 04:05)

Status: executed and reviewed. 6 arms × 2 seeds, 1136 s total, peak RSS
518 MB, interpreter `~/workspace/RS/Thesis/data/priors-env/bin/python`
(Python 3.12.3, NumPy 2.5.5, pandas 3.1.2; geo env absent on this machine,
same interpreter as cycles 1–4). Tests: 2 passed (selective-mask head
isolation; frozen-encoder weights unchanged and par/fr/derived exactly
equal after latent-net training). Figure checked visually:
`figures/fig_cycle5_architectural_isolation_fa.png`.

## Question
Cycle 4: head-level stop-gradient did not isolate parameters (shared-trunk
leakage), low dose w=0.05 nearly free except Cab +0.21%. Does architectural
isolation (frozen constraint encoder + separate latent net) give
reconstruction < 0.01 with parameters exactly unchanged? Does selective
per-parameter routing (recon grad only to N/Cw/Cm/LAI at w=0.15) protect
Cab while keeping the stress-CWC gain? Finer dose w=0.02?

## Design
Same data/split/seeds/init/batch order/frozen pure surrogate as cycles 3–4
(cycle-2 redrawn observation, 48k/6k/6k, 50 ep, k=2, w_lat=0.05).
Frozen arms reuse this run's constraint-only encoders; latent net
(192×128) trained on reconstruction (w=0.5) + prior only, input spectrum
(spec) or spectrum + frozen par/fr (cond).

## Results (seed means, test 6k)

| arm | recon | CWC | CCC | Cab | LAI | stress CWC |
|---|---|---|---|---|---|---|
| constraint_only | 0.0271 | 0.1290 | 0.2649 | 9.563 | 0.885 | 0.1582 |
| w0.02_full | 0.0102 | 0.1288 | 0.2644 | 9.555 | 0.888 | 0.1579 |
| w0.15_full_ref | 0.0065 | 0.1288 | 0.2647 | 9.594 | 0.894 | 0.1573 |
| w0.15_selective | 0.0067 | 0.1290 | 0.2646 | 9.632 | 0.893 | 0.1574 |
| frozen_latnet_spec | **0.0062** | 0.1290 | 0.2649 | 9.563 | 0.885 | 0.1582 |
| frozen_latnet_cond | **0.0058** | 0.1290 | 0.2649 | 9.563 | 0.885 | 0.1582 |

- **Architectural isolation works and acceptance is met exactly:** frozen
  arms reconstruct at 0.0062 (spec) / 0.0058 (cond) — better than the joint
  w=0.15 loop (0.0065) and essentially matching joint w=0.5 cycle 3
  (0.0057) — with parameter/target differences identically zero (bootstrap
  diff 0.0, CI [0,0] by construction). Conditioning on frozen par/fr helps
  recon by 7%. Latent recovery is the best so far without supervision
  (lat_std_rmse 0.945 spec / 0.952 cond vs 0.955 joint w0.15); haze RMSE
  0.0074 (prior sd 0.018), shadow still worse than its mean (0.0346 vs
  0.0332) — shadow remains the unobservable latent. Cost: latent-net
  training 104–113 s on top of the encoder, inference 100k 1.5–1.7 s vs
  1.0 s encoder-only. No stress gain, by construction: isolation buys a
  safe reconstruction/uncertainty layer over any frozen encoder, not a
  better retrieval.
- **Selective routing is rejected:** blocking Cab/Car/Cbrown (and
  lidfa/hspot/psoil/rsoil) at the head made Cab *worse* (+0.73%, CI
  [+0.050,+0.090]) than full routing (+0.33%), erased the CWC gain
  (−0.01% vs −0.14%), kept most of the stress gain (−0.55%). Head-level
  masks cannot protect a parameter whose trunk is shared; the pull
  re-enters through the trunk and fractions (f_soil +5.3%).
- **w=0.02 is below the reconstruction threshold:** recon 0.0102 (just
  above 0.01), Cab −0.08% (CI incl. 0), CWC −0.17% (CI incl. 0), LAI
  +0.27% (CI positive). Dose threshold for recon < 0.01 lies between
  0.02 and 0.05.
- Anchor replicated: w0.15_full_ref matches cycle 4 exactly
  (recon 0.0065, Cab 9.594).

## Interpretation / limits
Synthetic only (redrawn observation, recorded draws); no field claim;
Hajeb untouched; PGML D+nob11 stays main. The frozen design converts the
closed loop from a retrieval method into a *diagnostic layer*: per-pixel
reconstruction residual + latent state over a frozen retrieval, with zero
risk to the retrieval itself. Its scientific value now depends on whether
that residual/latent signal predicts retrieval error (calibrated
uncertainty) and detects domain shift on real spectra — not on synthetic
parameter RMSE, which it cannot change. Joint low-dose (w=0.05) remains
the only variant with a (small, 2-seed) target/stress gain, at a small
Cab cost.

Next (cycle 6): uncertainty layer on the frozen architecture — does
per-pixel recon residual / latent magnitude / haze predict CWC/CCC error
on held-out synthetic clean + spectral stress, calibrated expected-RMSE
and 3-level flag class-wise RMSE, no masking; compare against a
spectrum-only error predictor baseline.
