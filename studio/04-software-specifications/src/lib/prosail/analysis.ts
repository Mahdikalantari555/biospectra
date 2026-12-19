// Sensitivity, identifiability and uncertainty analysis.
import { ForwardModel } from "./model";
import { InvSettings, Objective, invert, jacobianUncertainty, lm } from "./inversion";
import { PARAM_KEYS, ParamConfigSet, ParamKey, SPEC } from "./params";
import { Rng, mean, quantile, std, symEigen } from "./util";
import { addNoise } from "./synthetic";

function pearson(a: number[], b: number[]): number {
  const ma = mean(a);
  const mb = mean(b);
  let sab = 0;
  let saa = 0;
  let sbb = 0;
  for (let i = 0; i < a.length; i++) {
    sab += (a[i] - ma) * (b[i] - mb);
    saa += (a[i] - ma) ** 2;
    sbb += (b[i] - mb) ** 2;
  }
  return sab / Math.sqrt(Math.max(saa * sbb, 1e-300));
}

export interface SensitivityResult {
  keys: ParamKey[];
  wl: number[];
  /** change of reflectance over the full parameter range, per wavelength (finite-difference × range) */
  spectral: Record<string, number[]>;
  /** elasticity (p/ρ)·dρ/dp */
  elasticity: Record<string, number[]>;
  bandIds: string[];
  band: Record<string, number[]>;
  bandElasticity: Record<string, number[]>;
  spectralCorr: number[][];
  bandCorr: number[][];
  /** wavelength of maximum |sensitivity| */
  peakWl: Record<string, number>;
}

export function sensitivityAnalysis(model: ForwardModel, vec: ArrayLike<number>, cfg: ParamConfigSet, keys: ParamKey[], stride = 5): SensitivityResult {
  const base = Float64Array.from(vec as ArrayLike<number>);
  const s0 = model.spectrum(base, stride);
  const b0 = model.bands(base);
  const spectral: Record<string, number[]> = {};
  const elasticity: Record<string, number[]> = {};
  const band: Record<string, number[]> = {};
  const bandElasticity: Record<string, number[]> = {};
  const peakWl: Record<string, number> = {};
  for (const k of keys) {
    const i = PARAM_KEYS.indexOf(k);
    const lo = Math.max(cfg[k].min, SPEC[k].min);
    const hi = Math.min(cfg[k].max, SPEC[k].max);
    const range = Math.max(hi - lo, 1e-12);
    const h = range * 1e-3;
    const up = Float64Array.from(base);
    const dn = Float64Array.from(base);
    up[i] = Math.min(SPEC[k].max, base[i] + h);
    dn[i] = Math.max(SPEC[k].min, base[i] - h);
    const dh = up[i] - dn[i];
    const su = model.spectrum(up, stride).rsot;
    const sd = model.spectrum(dn, stride).rsot;
    const bu = model.bands(up, new Float64Array(model.nBands));
    const bd = model.bands(dn, new Float64Array(model.nBands));
    spectral[k] = su.map((x, j) => ((x - sd[j]) / dh) * range);
    elasticity[k] = su.map((x, j) => ((x - sd[j]) / dh) * (base[i] / Math.max(s0.rsot[j], 1e-6)));
    band[k] = Array.from(bu, (x, j) => ((x - bd[j]) / dh) * range);
    bandElasticity[k] = Array.from(bu, (x, j) => ((x - bd[j]) / dh) * (base[i] / Math.max(b0[j], 1e-6)));
    let pk = 0;
    spectral[k].forEach((x, j) => {
      if (Math.abs(x) > Math.abs(spectral[k][pk])) pk = j;
    });
    peakWl[k] = s0.wl[pk];
  }
  const spectralCorr = keys.map((a) => keys.map((b) => pearson(spectral[a], spectral[b])));
  const bandCorr = keys.map((a) => keys.map((b) => pearson(band[a], band[b])));
  return { keys, wl: s0.wl, spectral, elasticity, bandIds: model.srf.bands.map((b) => b.id), band, bandElasticity, spectralCorr, bandCorr, peakWl };
}

export interface IdentifiabilityResult {
  keys: ParamKey[];
  sigma: number[];
  relSigma: number[]; // fraction of the allowed range
  gamma: number[];
  verdict: ("identifiable" | "weak" | "not identifiable")[];
  posteriorCorr: number[][];
  eigen: number[];
  cond: number;
  collinearityAll: number;
  rank: number;
  note: string;
}

export function identifiability(model: ForwardModel, vec: ArrayLike<number>, cfg: ParamConfigSet, settings: InvSettings): IdentifiabilityResult {
  const probeObs = model.bands(vec);
  const obj = new Objective(model, cfg, probeObs, settings);
  // u at the operating point
  const u = new Float64Array(obj.nFree);
  obj.freeIdx.forEach((gi, j) => (u[j] = Math.min(1, Math.max(0, (vec[gi] - obj.lo[j]) / (obj.hi[j] - obj.lo[j])))));
  const ju = jacobianUncertainty(obj, u, true);
  const n = obj.nFree;
  // Brun (1992) collinearity index of the full set: normalise columns, take 1/sqrt(lambda_min)
  const norms = Array.from({ length: n }, (_, j) => Math.sqrt(ju.J.reduce((s, r) => s + r[j] * r[j], 0)) || 1);
  const Fn = Array.from({ length: n }, (_, a) => Array.from({ length: n }, (_, b) => ju.J.reduce((s, r) => s + (r[a] / norms[a]) * (r[b] / norms[b]), 0)));
  const ev = n ? symEigen(Fn).values : [1];
  const collAll = ev[ev.length - 1] > 1e-14 ? 1 / Math.sqrt(ev[ev.length - 1]) : Infinity;
  const verdict = ju.relSigma.map((r, j) => (!Number.isFinite(r) || r > 0.4 || ju.gamma[j] > 30 ? "not identifiable" : r > 0.15 || ju.gamma[j] > 15 ? "weak" : "identifiable")) as IdentifiabilityResult["verdict"];
  return {
    keys: obj.freeKeys,
    sigma: ju.sigma,
    relSigma: ju.relSigma,
    gamma: ju.gamma,
    verdict,
    posteriorCorr: ju.corr,
    eigen: ju.eigen,
    cond: ju.cond,
    collinearityAll: collAll,
    rank: ju.rank,
    note: "σ derived from the noise-weighted Jacobian (Cramér–Rao style, local), independent of the residual RMSE. relσ = σ / allowed range; γ = collinearity index (>15 problematic).",
  };
}

export interface ProfileResult {
  key: ParamKey;
  grid: number[];
  chi2: number[]; // Δχ² relative to minimum
  best: number;
  ci95: [number, number];
  ciFraction: number; // CI width / range
  flat: boolean;
}

export function profileLikelihood(model: ForwardModel, cfg: ParamConfigSet, obs: ArrayLike<number>, settings: InvSettings, key: ParamKey, nGrid = 25): ProfileResult {
  const st: InvSettings = { ...settings, cost: "wls", algorithm: "hybrid" };
  const obj = new Objective(model, cfg, obs, st);
  const j = obj.freeKeys.indexOf(key);
  if (j < 0) throw new Error(`${key} is not a free parameter`);
  const best = invert(model, cfg, obs, st);
  const ub = new Float64Array(obj.nFree);
  obj.freeIdx.forEach((gi, a) => (ub[a] = Math.min(1, Math.max(0, (best.params[PARAM_KEYS[gi]] - obj.lo[a]) / (obj.hi[a] - obj.lo[a])))));
  const chi0 = obj.cost(ub) * obj.nb;
  const grid: number[] = [];
  const chi2: number[] = [];
  const frozen = obj.freeKeys.map((_, a) => a === j);
  let start = Float64Array.from(ub);
  for (let g = 0; g < nGrid; g++) {
    const t = g / (nGrid - 1);
    // sweep outward from the optimum for better warm starts: handled by running two passes below
    grid.push(obj.lo[j] + t * (obj.hi[j] - obj.lo[j]));
  }
  const order = grid.map((v, i) => i).sort((a, b) => Math.abs(grid[a] - best.params[key]) - Math.abs(grid[b] - best.params[key]));
  const prof = new Array(nGrid).fill(0);
  const warm: Record<number, Float64Array> = {};
  for (const gi of order) {
    const t = gi / (nGrid - 1);
    // nearest already-solved neighbour as warm start
    let nearest: Float64Array = start;
    let bd = Infinity;
    for (const k of Object.keys(warm)) {
      const d = Math.abs(Number(k) - gi);
      if (d < bd) {
        bd = d;
        nearest = warm[Number(k)];
      }
    }
    const u0 = Float64Array.from(nearest);
    u0[j] = t;
    const r = lm(obj, u0, 50, frozen);
    warm[gi] = r.u;
    prof[gi] = r.cost * obj.nb - chi0;
  }
  start = ub;
  for (let g = 0; g < nGrid; g++) chi2.push(Math.max(0, prof[g]));
  // 95 % interval (Δχ² = 3.84) by linear interpolation around the minimum
  const bestIdx = chi2.indexOf(Math.min(...chi2));
  let lo = grid[0];
  let hi = grid[nGrid - 1];
  for (let g = bestIdx; g > 0; g--) if (chi2[g - 1] > 3.84) {
    const f = (3.84 - chi2[g]) / (chi2[g - 1] - chi2[g]);
    lo = grid[g] + f * (grid[g - 1] - grid[g]);
    break;
  }
  for (let g = bestIdx; g < nGrid - 1; g++) if (chi2[g + 1] > 3.84) {
    const f = (3.84 - chi2[g]) / (chi2[g + 1] - chi2[g]);
    hi = grid[g] + f * (grid[g + 1] - grid[g]);
    break;
  }
  const frac = (hi - lo) / (obj.hi[j] - obj.lo[j]);
  return { key, grid, chi2, best: best.params[key], ci95: [lo, hi], ciFraction: frac, flat: frac > 0.5 };
}

export interface SpreadStats {
  key: ParamKey;
  mean: number;
  sd: number;
  p5: number;
  p50: number;
  p95: number;
  min: number;
  max: number;
}
function stats(key: ParamKey, v: number[]): SpreadStats {
  const s = [...v].sort((a, b) => a - b);
  return { key, mean: mean(v), sd: std(v), p5: quantile(s, 0.05), p50: quantile(s, 0.5), p95: quantile(s, 0.95), min: s[0], max: s[s.length - 1] };
}

export function multiStartAnalysis(model: ForwardModel, cfg: ParamConfigSet, obs: ArrayLike<number>, settings: InvSettings, nStarts = 30) {
  const st: InvSettings = { ...settings, cost: "wls" };
  const obj = new Objective(model, cfg, obs, st);
  const rng = new Rng(settings.seed + 99);
  const sols: { params: Record<string, number>; chi2: number; rmse: number }[] = [];
  for (let s = 0; s < nStarts; s++) {
    const x0 = Float64Array.from({ length: obj.nFree }, () => rng.next());
    const r = lm(obj, x0, 80);
    const full = obj.fullVector(r.u);
    sols.push({ params: Object.fromEntries(obj.freeKeys.map((k) => [k, full[PARAM_KEYS.indexOf(k)]])), chi2: r.cost * obj.nb, rmse: obj.rmse(r.u) });
  }
  sols.sort((a, b) => a.chi2 - b.chi2);
  const best = sols[0].chi2;
  const near = sols.filter((s) => s.chi2 <= best + 3.84);
  return {
    keys: obj.freeKeys,
    solutions: sols,
    nNear: near.length,
    nStarts,
    allStats: obj.freeKeys.map((k) => stats(k, sols.map((s) => s.params[k]))),
    nearStats: obj.freeKeys.map((k) => stats(k, near.map((s) => s.params[k]))),
  };
}

export function ensembleAnalysis(model: ForwardModel, cfg: ParamConfigSet, obs: ArrayLike<number>, settings: InvSettings, n = 40) {
  const rng = new Rng(settings.seed + 7);
  const members: Record<string, number>[] = [];
  let free: ParamKey[] = [];
  for (let i = 0; i < n; i++) {
    const noisy = addNoise(obs, { abs: settings.noiseAbs, rel: settings.noiseRel }, rng);
    const r = invert(model, cfg, noisy, { ...settings, algorithm: settings.algorithm === "lut" ? "lut" : "hybrid" }, { seedOffset: i });
    free = r.free;
    members.push(Object.fromEntries(r.free.map((k) => [k, r.params[k]])));
  }
  return { keys: free, members, stats: free.map((k) => stats(k, members.map((m) => m[k]))) };
}
