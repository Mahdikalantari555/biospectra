# Cycle 2 (2026-12-30 01:05) — pure-canopy surrogate + oracle latent dimension

Status: executed and reviewed. Synthetic only; no field claim; Hajeb
untouched; PGML D+nob11 remains the main architecture. State file:
`~/workspace/RS/Thesis/docs/closed-loop-hourly-2026-12-30-state-fa.md`.

## Question

Cycle 1 proved a recorded-state -> mixed-spectrum surrogate cannot go below
~0.021 (unrecorded endmember/shadow/haze draws). The proposed decomposed
decoder is: pure-canopy PROSAIL surrogate + analytic linear mixing with
endmember latent variables (PCA coefficients of soil/trash/stem, shadow,
haze) predicted by the encoder under a prior. Prerequisites tested here:
(1) pure surrogate spectral RMSE < 0.01 held out; (2) oracle reconstruction
RMSE vs latent dimension k per endmember; (3) latent observability preview
(ridge spectrum -> latent).

## Method

Pure canopy spectra simulated for the existing 60k v3.1 parameter rows
(PROSAIL + platform SRF, 73.7 s, 4-process pool). Observation redrawn with
recorded fractions/dust flag and fresh, recorded endmember/shadow/haze/noise
draws (same distribution as `synthetic_v31.observe31`; original draws were
never saved, so redrawn spectra differ from `lut_v31.npz`). Same split seed
20261230 (48k/6k/6k). Interpreter
`~/workspace/RS/Thesis/data/priors-env/bin/python` (Python 3.12.3, NumPy
2.5.5, pandas 3.1.2). Tests: 2 passed. Cache
`outputs/pure_and_recorded_obs.npz` (untracked bulk).

## Results

| Arm | Test spectral RMSE | Train | Infer 100k |
|---|---|---|---|
| pure 128x2, 35 ep | 0.0048 | 16.0 s | 0.21 s |
| pure 256x2, 80 ep | **0.0021** | 89.7 s | 0.62 s |

Both pass <0.01; the larger net is 12x better than cycle 1's full-state
mixed surrogate (0.0244) and still improving at epoch 80 (val 0.0073 ->
0.0021 monotonic), so surrogate fidelity is no longer the bottleneck.
Per-band RMSE 0.0010 (B2) to 0.0027 (B8A).

Oracle reconstruction (true fractions; surrogate canopy; RMSE vs observed,
noise floor 0.0038):

| k/endmember | latent dim | true shadow/haze | mean shadow/haze |
|---|---|---|---|
| 0 | 2 | 0.0254 | 0.0283 |
| 1 | 5 | 0.0090 | 0.0154 |
| 2 | 8 | **0.0048** | 0.0134 |
| 3 | 11 | 0.0044 | 0.0133 |
| 5 | 17 | 0.0041 | 0.0132 |

True-canopy oracle is nearly identical (k=2: 0.0046), so surrogate error
adds almost nothing. k=1 already passes <0.01; k=2 is near the noise floor.
Without shadow/haze latents the floor is 0.0132 at any k: those two latents
are mandatory, not optional. k=0 empirical 0.0251 (vs clean) also shows
cycle 1's analytic floor 0.0209 was a lower bound, as stated (wet-soil
redraw and stem clipping add the rest).

Latent observability (ridge from observed spectrum, held-out R2): haze amp
0.85, soil PC2 0.50, soil PC1 0.37, shadow 0.13, trash/stem PCs ~0.00-0.01.
Trash/stem latents are individually unobservable at their small fractions
(mean 0.07/0.06) — but their reconstruction contribution is equally small.
Shadow is the weak point: mandatory latent, poor linear observability.

## Interpretation / what is not proved

The decomposed decoder is feasible as a reconstruction device: 5-8 latent
dimensions + pure surrogate reach 0.0090-0.0048 oracle, vs 0.0244 for the
best mixed surrogate. Not proved: that an encoder can predict these latents
well enough (oracle uses true latents), and that latent freedom does not
absorb canopy signal and worsen parameters (the Exp26 wrong-parameter
failure could migrate into the latents). Prior strength on latents is the
control knob. Next cycle: train the full decomposed closed loop (k=1 and
k=2 arms, latent prior sweep) and judge on parameter error + CWC/CCC +
reconstruction jointly, against constraint-only and Exp26 numbers.
