#!/usr/bin/env python3
"""Cycle 8 (2026-12-30 07:05): parameter identifiability / band sensitivity
of the decomposed decoder + synthesis input for the 08:00 report.

Cycle 7 verdict: the frozen layer's real value is the latent state as a
domain-shift diagnostic (haze x4 on dust); residual and recon flag add
nothing unique; flag-weighted adaptation is gentler drift, not correction.
Last untested axis: identifiability / parameter intelligence -- which
parameter is read from which band, how identifiable each state variable is
from 10 bands, and whether nuisance latents can absorb target-parameter
signal (wrong-parameter-good-spectrum, in Jacobian form).

Method (no retraining; frozen pure surrogate + analytic mixing, true test
state, same split seed 20261230, 6000 test rows):
  state z (23 dims, standardised by train SD): 11 PROSAIL params,
  4 fractions, 6 endmember latents (k=2), shadow, haze.
  Jacobian J = d spectrum / d z by central finite differences (h=0.1 SD)
  through the exact decoder of cycles 3-7 at the TRUE state.
  - band-sensitivity shares |J| per variable (which band reads what);
  - signal size ||J_col|| = spectral move per +1 SD of the variable,
    vs recon residual 0.0058 and noise floor 0.0038;
  - linear-Gaussian posterior SD per variable: diag inv(J'J/sigma^2 + I)
    in SD units (unit prior), sigma=0.0058 (and 0.0038 sensitivity);
    posterior correlations among Cab/LAI/Cw/Cm/N/Cbrown;
  - nuisance absorption: ridge projection of each parameter column onto
    nuisance columns (fractions+latents+shadow+haze) with prior-cost
    lambda=sigma^2 -- residual ratio = signal fraction nuisance cannot
    mimic within prior cost (unregularised projection is trivial: 12
    nuisance dims span the 10-band space);
  - singular values of J/sigma (effective rank of the 10-band readout);
  - posterior SD of derived CWC/CCC via delta method vs encoder RMSE
    (0.1290/0.2649, cycles 3-7) -- is the encoder at the information limit?
  - strata: LAI tertiles (dense-canopy saturation).
Synthetic only; no field claim; Hajeb untouched; no masking; PGML main.
"""
import importlib.util, json, resource, sys, time
from pathlib import Path
import numpy as np, pandas as pd

HOME = Path.home(); REPO = HOME / "workspace/RS/Thesis/biospectra"
EXP = REPO / "experiments/26_closed_loop"
CYC = EXP / "cycles/cycle8_identifiability"
CYC7 = EXP / "cycles/cycle7_real_domain_shift"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod; spec.loader.exec_module(mod)
    return mod


rc7 = _load("run_cycle7", CYC7 / "src/run_cycle7.py")
rc3, rc2, cl, v31, v3 = rc7.rc3, rc7.rc2, rc7.cl, rc7.v31, rc7.v3
from common20 import BANDS, load_real  # noqa: E402

SEED, K = 20261230, 2
SIGMA_RECON, SIGMA_NOISE = 0.0058, 0.0038
PAR_NAMES = [q[0] for q in rc3.PARAMS]
FR_NAMES = ["f_green", "f_soil", "f_trash", "f_stem"]
LAT_NAMES = ["soil_pc1", "soil_pc2", "trash_pc1", "trash_pc2",
             "stem_pc1", "stem_pc2"]
STATE_NAMES = PAR_NAMES + FR_NAMES + LAT_NAMES + ["shadow", "haze"]
NUISANCE = list(range(11, 23))  # fractions + latents + shadow + haze


def build_ctx():
    """Exact ctx construction of cycle 7 (no training)."""
    p = pd.read_csv(REPO / "experiments/25_pgml/outputs/lut_v31_parameters.csv")
    z = np.load(rc7.rc6.CYC2 / "outputs/pure_and_recorded_obs.npz")
    x_pure, x_obs = z["x_pure"].astype(float), z["x_obs"].astype(float)
    draws = {k_: z[k_] for k_ in ("soil", "trash", "stem", "shadow", "haze_amp")}
    rng = np.random.default_rng(SEED); idx = rng.permutation(len(p))
    te, va, tr = idx[:6000], idx[6000:12000], idx[12000:]
    m = load_real(); Xr = m[BANDS].to_numpy(float)
    soil_pool, trash_pool = v31.pools(Xr, m)
    stem_pool = np.clip(trash_pool * v31.STEM_LIFT, None, 0.85)
    bases = {}
    for name, pool in [("soil", soil_pool), ("trash", trash_pool),
                       ("stem", stem_pool)]:
        mu, comps, _ = rc2.pca_basis(pool)
        bases[name] = (mu, comps)
    lat_scale = []
    for name in rc3.ENDMEMBERS:
        mu, comps = bases[name]
        _, coef = rc2.project(draws[name].astype(float), mu, comps, 2)
        lat_scale.extend(coef[tr].std(0).tolist())
    lat_scale = np.array(lat_scale)
    par_t = p[PAR_NAMES].to_numpy(float)
    fr_t = p[FR_NAMES].to_numpy(float)
    geom_plat = np.column_stack([p[["tts", "tto", "psi"]].to_numpy(float),
                                 (p.platform == "Sentinel-2B").astype(float)])
    F, _ = rc2.pure_features(p)
    zw = np.load(rc7.rc6.CYC3 / "outputs/pure_surrogate_weights.npz")
    sur = cl.MLP([15, 256, 256, 10], np.random.default_rng(0))
    sur.W = [zw[f"W{i}"] for i in range(3)]
    sur.b = [zw[f"b{i}"] for i in range(3)]
    ctx = dict(sur=sur, f_mu=F[tr].mean(0), f_sd=F[tr].std(0) + 1e-9,
               y_mu=x_pure[tr].mean(0), y_sd=x_pure[tr].std(0),
               bases=bases, lat_scale=lat_scale,
               shadow_stats=(float(draws["shadow"][tr].mean()),
                             float(draws["shadow"][tr].std())),
               haze_stats=(float(draws["haze_amp"][tr].mean()),
                           float(draws["haze_amp"][tr].std())))
    # true standardised latents for every row
    lat_true = []
    for i, name in enumerate(rc3.ENDMEMBERS):
        mu, comps = bases[name]
        _, coef = rc2.project(draws[name].astype(float), mu, comps, 2)
        lat_true.append(coef / lat_scale[i * 2:(i + 1) * 2])
    lat_true = np.hstack(lat_true)
    return dict(p=p, x_obs=x_obs, draws=draws, te=te, va=va, tr=tr, ctx=ctx,
                par_t=par_t, fr_t=fr_t, geom_plat=geom_plat,
                lat_true=lat_true)


def state_scales(d):
    tr, ctx = d["tr"], d["ctx"]
    sd = np.concatenate([d["par_t"][tr].std(0), d["fr_t"][tr].std(0),
                         np.ones(6),
                         [ctx["shadow_stats"][1], ctx["haze_stats"][1]]])
    return sd


def pack_state(d, rows):
    """Physical state matrix (n,23): par, fr, lat(std), shadow, haze."""
    return np.hstack([d["par_t"][rows], d["fr_t"][rows], d["lat_true"][rows],
                      d["draws"]["shadow"][rows][:, None],
                      d["draws"]["haze_amp"][rows][:, None]])


def decode_state(S, geom_plat, ctx):
    """Exact decomposed decoder from physical state (cycles 3-7)."""
    par, fr, lat = S[:, :11], S[:, 11:15], S[:, 15:21]
    shadow, haze = S[:, 21], S[:, 22]
    ends = {}
    for i, name in enumerate(rc3.ENDMEMBERS):
        mu, comps = ctx["bases"][name]
        coef = lat[:, i * K:(i + 1) * K] * ctx["lat_scale"][i * 2:i * 2 + K]
        ends[name] = mu + coef @ comps[:K]
    F = np.column_stack([par, geom_plat])
    canopy = ctx["sur"].forward((F - ctx["f_mu"]) / ctx["f_sd"]) \
        * ctx["y_sd"] + ctx["y_mu"]
    mix = (fr[:, [0]] * canopy + fr[:, [1]] * ends["soil"]
           + fr[:, [2]] * ends["trash"] + fr[:, [3]] * ends["stem"])
    return mix * shadow[:, None] + haze[:, None] * v3.HAZE_DECAY[None, :]


def jacobian(S, geom_plat, ctx, sd, h=0.1):
    """J[n, band, state] = d spectrum / d standardised state, central FD."""
    n = len(S); J = np.empty((n, 10, 23))
    for j in range(23):
        Sp, Sm = S.copy(), S.copy()
        Sp[:, j] += h * sd[j]; Sm[:, j] -= h * sd[j]
        J[:, :, j] = (decode_state(Sp, geom_plat, ctx)
                      - decode_state(Sm, geom_plat, ctx)) / (2 * h)
    return J


def posterior(J, sigma):
    """Linear-Gaussian posterior cov in SD units, unit prior. Batched."""
    A = np.einsum("nbi,nbj->nij", J, J) / sigma ** 2 + np.eye(23)[None]
    return np.linalg.inv(A)


def absorption(J, sigma):
    """Residual ratio of each param column after ridge projection onto
    nuisance columns (prior-cost lambda=sigma^2). 1 = cannot be mimicked,
    0 = fully absorbable within prior cost."""
    Jn = J[:, :, NUISANCE]                       # (n,10,12)
    A = np.einsum("nbi,nbj->nij", Jn, Jn) + sigma ** 2 * np.eye(12)[None]
    out = np.empty((len(J), 11))
    for j in range(11):
        jp = J[:, :, j]
        coef = np.linalg.solve(A, np.einsum("nbi,nb->ni", Jn, jp)[..., None])[..., 0]
        resid = jp - np.einsum("nbi,ni->nb", Jn, coef)
        out[:, j] = np.linalg.norm(resid, axis=1) / np.maximum(
            np.linalg.norm(jp, axis=1), 1e-12)
    return out


def derived_grad(S, sd):
    """d(CWC,CCC)/d standardised state at true state (delta method)."""
    par, fr = S[:, :11], S[:, 11:15]
    g = np.zeros((len(S), 2, 23))
    # CWC = 10*Cw*LAI*f_green ; CCC = 0.01*Cab*LAI*f_green
    g[:, 0, 4] = 10 * par[:, 6] * fr[:, 0] * sd[4]
    g[:, 0, 6] = 10 * par[:, 4] * fr[:, 0] * sd[6]
    g[:, 0, 11] = 10 * par[:, 4] * par[:, 6] * sd[11]
    g[:, 1, 1] = 0.01 * par[:, 6] * fr[:, 0] * sd[1]
    g[:, 1, 6] = 0.01 * par[:, 1] * fr[:, 0] * sd[6]
    g[:, 1, 11] = 0.01 * par[:, 1] * par[:, 6] * sd[11]
    return g


def main():
    t0 = time.time()
    d = build_ctx(); ctx, te = d["ctx"], d["te"]
    sd = state_scales(d)
    S = pack_state(d, te); geom = d["geom_plat"][te]
    rec = decode_state(S, geom, ctx)
    recon_true = float(np.sqrt(((rec - d["x_obs"][te]) ** 2).mean()))
    print(f"test {len(te)} recon at true state {recon_true:.4f} "
          f"(oracle k=2 was 0.0048)", flush=True)

    J = jacobian(S, geom, ctx, sd)
    print(f"jacobian {J.shape} {time.time()-t0:.0f}s", flush=True)
    signal = np.linalg.norm(J, axis=1)                    # (n,23) per +1SD
    shares = np.abs(J) / np.maximum(np.abs(J).sum(1, keepdims=True), 1e-12)
    cov_r, cov_n = posterior(J, SIGMA_RECON), posterior(J, SIGMA_NOISE)
    post_sd_r = np.sqrt(np.einsum("nii->ni", cov_r))
    post_sd_n = np.sqrt(np.einsum("nii->ni", cov_n))
    absorb = absorption(J, SIGMA_RECON)
    sv = np.linalg.svd(J / SIGMA_RECON, compute_uv=False)  # (n,10)
    g = derived_grad(S, sd)
    der_sd = np.sqrt(np.einsum("nti,nij,ntj->nt", g, cov_r, g))
    der_sd_n = np.sqrt(np.einsum("nti,nij,ntj->nt", g, cov_n, g))

    lai = S[:, 6]
    tert = np.quantile(lai, [1 / 3, 2 / 3])
    strata = dict(lai_low=lai <= tert[0], lai_mid=(lai > tert[0]) & (lai <= tert[1]),
                  lai_high=lai > tert[1], all=np.ones(len(S), bool))

    rows = []
    for j, name in enumerate(STATE_NAMES):
        row = dict(variable=name, kind=("param" if j < 11 else
                                       "fraction" if j < 15 else "nuisance"),
                   signal_per_sd_median=float(np.median(signal[:, j])),
                   signal_per_sd_mean=float(signal[:, j].mean()),
                   post_sd_recon_median=float(np.median(post_sd_r[:, j])),
                   post_sd_noise_median=float(np.median(post_sd_n[:, j])),
                   absorb_resid_median=(float(np.median(absorb[:, j]))
                                        if j < 11 else None))
        for b, band in enumerate(BANDS):
            row[f"share_{band}"] = float(np.median(shares[:, b, j]))
        for sname, mask in strata.items():
            row[f"signal_{sname}"] = float(np.median(signal[mask, j]))
            row[f"post_sd_{sname}"] = float(np.median(post_sd_r[mask, j]))
        rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(CYC / "outputs/identifiability.csv", index=False)

    # posterior correlations among key params (median over test)
    key = ["Cab", "Cw", "Cm", "LAI", "N", "Cbrown", "Car"]
    ki = [PAR_NAMES.index(k) for k in key]
    corr = np.empty((len(S), len(key), len(key)))
    for a in range(len(key)):
        for b in range(len(key)):
            corr[:, a, b] = cov_r[:, ki[a], ki[b]] / np.sqrt(
                cov_r[:, ki[a], ki[a]] * cov_r[:, ki[b], ki[b]])
    corr_med = np.median(corr, axis=0)
    pd.DataFrame(corr_med, index=key, columns=key).round(3).to_csv(
        CYC / "outputs/posterior_corr.csv")

    summary = dict(
        cycle=8, date="2026-12-30", seed=SEED, n_test=int(len(te)),
        env=dict(python=sys.version.split()[0], numpy=np.__version__,
                 pandas=pd.__version__, interpreter=sys.executable),
        recon_true_state=recon_true,
        sigma_recon=SIGMA_RECON, sigma_noise=SIGMA_NOISE,
        singular_values_median=np.median(sv, axis=0).round(2).tolist(),
        n_sv_above_1_median=float(np.median((sv > 1).sum(1))),
        derived_post_sd=dict(
            cwc_recon_median=float(np.median(der_sd[:, 0])),
            cwc_recon_rms=float(np.sqrt((der_sd[:, 0] ** 2).mean())),
            ccc_recon_median=float(np.median(der_sd[:, 1])),
            ccc_recon_rms=float(np.sqrt((der_sd[:, 1] ** 2).mean())),
            cwc_noise_rms=float(np.sqrt((der_sd_n[:, 0] ** 2).mean())),
            ccc_noise_rms=float(np.sqrt((der_sd_n[:, 2 - 1] ** 2).mean())),
            encoder_rmse_cwc=0.1290, encoder_rmse_ccc=0.2649),
        variables=rows,
        posterior_corr_key=key,
        posterior_corr_median=corr_med.round(3).tolist(),
        lai_tertiles=tert.tolist(),
        peak_rss_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        total_s=time.time() - t0,
        note=("Jacobian at true test state through frozen decomposed decoder; "
              "linear-Gaussian posterior, unit prior, sigma=recon residual; "
              "synthetic only, no field claim."))
    json.dump(summary, open(CYC / "outputs/summary.json", "w"), indent=1)
    pd.set_option("display.width", 200)
    print(df[["variable", "signal_per_sd_median", "post_sd_recon_median",
              "absorb_resid_median", "signal_lai_low", "signal_lai_high",
              "post_sd_lai_high"]].round(3).to_string(index=False))
    print("band shares (median) key vars:")
    print(df.set_index("variable").loc[
        ["Cw", "Cab", "LAI", "Cm", "N", "Cbrown", "soil_pc1", "haze",
         "shadow", "f_soil"]][[f"share_{b}" for b in BANDS]].round(2).to_string())
    print("singular values median", summary["singular_values_median"],
          "n>1", summary["n_sv_above_1_median"])
    print("derived post SD", {k: round(v, 4) if isinstance(v, float) else v
                              for k, v in summary["derived_post_sd"].items()})
    print("posterior corr\n", pd.DataFrame(corr_med, index=key,
                                           columns=key).round(2).to_string())
    print("total", round(summary["total_s"], 1),
          "rss_mb", round(summary["peak_rss_mb"]))


if __name__ == "__main__":
    main()
