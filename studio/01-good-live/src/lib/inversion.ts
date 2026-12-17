// ─────────────────────────────────────────────────────────────────────────────
// Inversion algorithms for PROSAIL parameter retrieval.
// LUT (look-up table), Levenberg–Marquardt, Adam, Random search, DE-lite.
// All algorithms operate on an arbitrary wavelength set with fixed parameters
// held constant, mirroring operational retrieval practice (e.g. Danner et al.).
// ─────────────────────────────────────────────────────────────────────────────
import { ProsailParams, prosail, rmse, clampParams, mulberry32, PARAM_DEFS } from "./prosail";

export type ParamKey = keyof ProsailParams;

export interface InversionRequest {
  observed: number[];
  wavelengths: number[];
  freeParams: ParamKey[];
  fixed: ProsailParams;
  init?: Partial<ProsailParams>;
  maxIter?: number;
  seed?: number;
}

export interface InversionResult {
  params: ProsailParams;
  modeled: number[];
  rmse: number;
  trace: { iter: number; rmse: number; params: Partial<ProsailParams> }[];
  nfev: number;
  algorithm: string;
  converged: boolean;
}

function forward(p: ProsailParams, wavelengths: number[]): number[] {
  return Array.from(prosail(p, wavelengths).rsot);
}

function cost(p: ProsailParams, obs: number[], wl: number[]): number {
  return rmse(forward(p, wl), obs);
}

function merge(fixed: ProsailParams, free: ParamKey[], vals: number[]): ProsailParams {
  const p = { ...fixed };
  free.forEach((k, i) => (p[k] = vals[i]));
  return clampParams(p);
}

// ── LUT ───────────────────────────────────────────────────────────────────────
export interface LutEntry { params: ProsailParams; spectrum: number[]; rmse: number }

export function buildLUT(
  wavelengths: number[], freeParams: ParamKey[], fixed: ProsailParams,
  grid: Record<string, number[]>,
): LutEntry[] {
  const axes = freeParams.map((k) => grid[k] ?? [fixed[k]]);
  const entries: LutEntry[] = [];
  const idx = new Array(axes.length).fill(0);
  const total = axes.reduce((a, b) => a * b.length, 1);
  for (let n = 0; n < total; n++) {
    const vals = axes.map((ax, i) => ax[idx[i]]);
    const p = merge(fixed, freeParams, vals);
    entries.push({ params: p, spectrum: forward(p, wavelengths), rmse: 0 });
    // increment odometer
    for (let i = axes.length - 1; i >= 0; i--) {
      idx[i]++;
      if (idx[i] < axes[i].length) break;
      idx[i] = 0;
    }
  }
  return entries;
}

export function invertLUT(req: InversionRequest, lut: LutEntry[]): InversionResult {
  let best: LutEntry | null = null;
  for (const e of lut) {
    e.rmse = rmse(e.spectrum, req.observed);
    if (!best || e.rmse < best.rmse) best = e;
  }
  const b = best!;
  return {
    params: b.params, modeled: b.spectrum, rmse: b.rmse,
    trace: [{ iter: 0, rmse: b.rmse, params: pick(b.params, req.freeParams) }],
    nfev: lut.length, algorithm: "LUT", converged: true,
  };
}

/** Bayesian LUT posterior: weighted mean/std per parameter (uncertainty). */
export function lutPosterior(lut: LutEntry[], obs: number[], freeParams: ParamKey[], sigma: number) {
  const weights = lut.map((e) => Math.exp(-(e.rmse * e.rmse) / (2 * sigma * sigma)));
  const wsum = weights.reduce((a, b) => a + b, 0) || 1;
  const mean: Partial<ProsailParams> = {};
  const std: Partial<ProsailParams> = {};
  for (const k of freeParams) {
    const m = lut.reduce((a, e, i) => a + weights[i] * e.params[k], 0) / wsum;
    const v = lut.reduce((a, e, i) => a + weights[i] * (e.params[k] - m) ** 2, 0) / wsum;
    mean[k] = m; std[k] = Math.sqrt(v);
  }
  return { mean, std };
}

function pick(p: ProsailParams, keys: ParamKey[]): Partial<ProsailParams> {
  const o: Partial<ProsailParams> = {};
  keys.forEach((k) => (o[k] = p[k]));
  return o;
}

// ── Levenberg–Marquardt (numerical Jacobian) ──────────────────────────────────
export function invertLM(req: InversionRequest): InversionResult {
  const { observed, wavelengths, freeParams, fixed } = req;
  const maxIter = req.maxIter ?? 60;
  const n = freeParams.length;
  let x = freeParams.map((k) => req.init?.[k] ?? fixed[k]);
  let p = merge(fixed, freeParams, x);
  let r = forward(p, wavelengths).map((v, i) => v - observed[i]);
  let costVal = r.reduce((a, b) => a + b * b, 0);
  let lambda = 1e-3;
  const trace: InversionResult["trace"] = [{ iter: 0, rmse: Math.sqrt(costVal / observed.length), params: pick(p, freeParams) }];
  let nfev = 1;
  let converged = false;
  for (let iter = 1; iter <= maxIter; iter++) {
    // Numerical Jacobian
    const J: number[][] = [];
    for (let j = 0; j < n; j++) {
      const h = Math.max(Math.abs(x[j]) * 1e-4, 1e-6);
      const xp = [...x]; xp[j] += h;
      const rp = forward(merge(fixed, freeParams, xp), wavelengths).map((v, i) => v - observed[i]);
      nfev++;
      J.push(rp.map((v, i) => (v - r[i]) / h));
    }
    // Normal equations (JᵀJ + λI) δ = -Jᵀr  — solve via Gaussian elimination
    const A: number[][] = Array.from({ length: n }, () => new Array(n).fill(0));
    const g: number[] = new Array(n).fill(0);
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        let s = 0;
        for (let k = 0; k < observed.length; k++) s += J[i][k] * J[j][k];
        A[i][j] = s + (i === j ? lambda * (s + 1e-12) : 0);
      }
      let s = 0;
      for (let k = 0; k < observed.length; k++) s += J[i][k] * r[k];
      g[i] = -s;
    }
    const delta = solveLinear(A, g);
    const xNew = x.map((v, i) => v + delta[i]);
    const pNew = merge(fixed, freeParams, xNew);
    const rNew = forward(pNew, wavelengths).map((v, i) => v - observed[i]);
    const costNew = rNew.reduce((a, b) => a + b * b, 0);
    nfev++;
    if (costNew < costVal) {
      const rel = (costVal - costNew) / (costVal + 1e-18);
      x = freeParams.map((k) => pNew[k]); r = rNew; costVal = costNew;
      lambda = Math.max(lambda * 0.3, 1e-9);
      trace.push({ iter, rmse: Math.sqrt(costVal / observed.length), params: pick(pNew, freeParams) });
      if (rel < 1e-8) { converged = true; break; }
    } else {
      lambda *= 10;
      if (lambda > 1e9) break;
    }
  }
  const pFinal = merge(fixed, freeParams, x);
  return {
    params: pFinal, modeled: forward(pFinal, wavelengths),
    rmse: Math.sqrt(costVal / observed.length), trace, nfev, algorithm: "LM", converged,
  };
}

function solveLinear(A: number[][], b: number[]): number[] {
  const n = b.length;
  const M = A.map((row, i) => [...row, b[i]]);
  for (let col = 0; col < n; col++) {
    let piv = col;
    for (let r = col + 1; r < n; r++) if (Math.abs(M[r][col]) > Math.abs(M[piv][col])) piv = r;
    [M[col], M[piv]] = [M[piv], M[col]];
    const d = M[col][col] || 1e-18;
    for (let r = 0; r < n; r++) {
      if (r === col) continue;
      const f = M[r][col] / d;
      for (let c = col; c <= n; c++) M[r][c] -= f * M[col][c];
    }
  }
  return M.map((row, i) => row[n] / (row[i] || 1e-18));
}

// ── Adam (numerical gradients) ────────────────────────────────────────────────
export function invertAdam(req: InversionRequest): InversionResult {
  const { observed, wavelengths, freeParams, fixed } = req;
  const maxIter = req.maxIter ?? 200;
  const lr = 0.05;
  const beta1 = 0.9, beta2 = 0.999, eps = 1e-8;
  let x = freeParams.map((k) => req.init?.[k] ?? fixed[k]);
  const m = new Array(x.length).fill(0);
  const v = new Array(x.length).fill(0);
  const trace: InversionResult["trace"] = [];
  let nfev = 0;
  let bestX = [...x];
  let bestC = cost(merge(fixed, freeParams, x), observed, wavelengths);
  nfev++;
  for (let iter = 1; iter <= maxIter; iter++) {
    const grad: number[] = [];
    for (let j = 0; j < x.length; j++) {
      const h = Math.max(Math.abs(x[j]) * 1e-4, 1e-6);
      const xp = [...x]; xp[j] += h;
      const xm = [...x]; xm[j] -= h;
      const cp = cost(merge(fixed, freeParams, xp), observed, wavelengths);
      const cm = cost(merge(fixed, freeParams, xm), observed, wavelengths);
      nfev += 2;
      grad[j] = (cp - cm) / (2 * h);
    }
    for (let j = 0; j < x.length; j++) {
      m[j] = beta1 * m[j] + (1 - beta1) * grad[j];
      v[j] = beta2 * v[j] + (1 - beta2) * grad[j] * grad[j];
      const mh = m[j] / (1 - Math.pow(beta1, iter));
      const vh = v[j] / (1 - Math.pow(beta2, iter));
      const scale = PARAM_DEFS[freeParams[j]].max - PARAM_DEFS[freeParams[j]].min;
      x[j] -= lr * scale * 0.01 * (mh / (Math.sqrt(vh) + eps));
    }
    const p = merge(fixed, freeParams, x);
    const c = cost(p, observed, wavelengths);
    nfev++;
    if (c < bestC) { bestC = c; bestX = [...x]; }
    if (iter % 5 === 0 || iter === 1) trace.push({ iter, rmse: Math.sqrt(bestC / observed.length), params: pick(merge(fixed, freeParams, bestX), freeParams) });
  }
  const pFinal = merge(fixed, freeParams, bestX);
  return {
    params: pFinal, modeled: forward(pFinal, wavelengths),
    rmse: Math.sqrt(bestC / observed.length), trace, nfev, algorithm: "Adam", converged: false,
  };
}

// ── Random search + local refine ──────────────────────────────────────────────
export function invertRandom(req: InversionRequest): InversionResult {
  const { observed, wavelengths, freeParams, fixed } = req;
  const rnd = mulberry32(req.seed ?? 42);
  const N = req.maxIter ?? 2000;
  let bestX = freeParams.map((k) => req.init?.[k] ?? fixed[k]);
  let bestC = cost(merge(fixed, freeParams, bestX), observed, wavelengths);
  const trace: InversionResult["trace"] = [{ iter: 0, rmse: Math.sqrt(bestC / observed.length), params: pick(merge(fixed, freeParams, bestX), freeParams) }];
  for (let i = 1; i <= N; i++) {
    const x = freeParams.map((k) => {
      const d = PARAM_DEFS[k];
      return d.min + rnd() * (d.max - d.min);
    });
    const c = cost(merge(fixed, freeParams, x), observed, wavelengths);
    if (c < bestC) {
      bestC = c; bestX = x;
      trace.push({ iter: i, rmse: Math.sqrt(bestC / observed.length), params: pick(merge(fixed, freeParams, bestX), freeParams) });
    }
  }
  const pFinal = merge(fixed, freeParams, bestX);
  return {
    params: pFinal, modeled: forward(pFinal, wavelengths),
    rmse: Math.sqrt(bestC / observed.length), trace, nfev: N + 1, algorithm: "Random", converged: false,
  };
}

// ── Differential evolution (lite) ─────────────────────────────────────────────
export function invertDE(req: InversionRequest): InversionResult {
  const { observed, wavelengths, freeParams, fixed } = req;
  const rnd = mulberry32(req.seed ?? 7);
  const NP = 24, F = 0.7, CR = 0.9;
  const gens = req.maxIter ?? 60;
  const dim = freeParams.length;
  const bounds = freeParams.map((k) => [PARAM_DEFS[k].min, PARAM_DEFS[k].max] as const);
  const pop: number[][] = [];
  for (let i = 0; i < NP; i++) pop.push(bounds.map(([lo, hi]) => lo + rnd() * (hi - lo)));
  const fit = pop.map((x) => cost(merge(fixed, freeParams, x), observed, wavelengths));
  let nfev = NP;
  const trace: InversionResult["trace"] = [];
  let bestIdx = fit.indexOf(Math.min(...fit));
  trace.push({ iter: 0, rmse: Math.sqrt(fit[bestIdx] / observed.length), params: pick(merge(fixed, freeParams, pop[bestIdx]), freeParams) });
  for (let g = 1; g <= gens; g++) {
    for (let i = 0; i < NP; i++) {
      const idxs = new Set<number>();
      while (idxs.size < 3) idxs.add(Math.floor(rnd() * NP));
      const [a, b, c] = [...idxs];
      const trial = pop[i].map((v, j) => {
        const mutant = pop[a][j] + F * (pop[b][j] - pop[c][j]);
        const use = rnd() < CR || j === 0;
        const val = use ? mutant : v;
        return Math.min(bounds[j][1], Math.max(bounds[j][0], val));
      });
      const fc = cost(merge(fixed, freeParams, trial), observed, wavelengths);
      nfev++;
      if (fc < fit[i]) { pop[i] = trial; fit[i] = fc; }
    }
    bestIdx = fit.indexOf(Math.min(...fit));
    trace.push({ iter: g, rmse: Math.sqrt(fit[bestIdx] / observed.length), params: pick(merge(fixed, freeParams, pop[bestIdx]), freeParams) });
  }
  const pFinal = merge(fixed, freeParams, pop[bestIdx]);
  return {
    params: pFinal, modeled: forward(pFinal, wavelengths),
    rmse: Math.sqrt(fit[bestIdx] / observed.length), trace, nfev, algorithm: "DE", converged: false,
  };
}

/** Hybrid: coarse LUT global search followed by LM local refinement. */
export function invertLutHybrid(req: InversionRequest): InversionResult {
  const lut = buildLUT(req.wavelengths, req.freeParams, req.fixed, defaultGrid(req.freeParams));
  const coarse = invertLUT(req, lut);
  const refined = invertLM({ ...req, init: coarse.params });
  return { ...refined, algorithm: "LUT+LM", nfev: coarse.nfev + refined.nfev };
}

export const ALGORITHMS: Record<string, { label: string; run: (r: InversionRequest) => InversionResult }> = {
  LUT: { label: "LUT (+LM refine)", run: invertLutHybrid },
  LM: { label: "Levenberg–Marquardt", run: invertLM },
  Adam: { label: "Adam gradient descent", run: invertAdam },
  Random: { label: "Random search", run: invertRandom },
  DE: { label: "Differential evolution", run: invertDE },
};

export function defaultGrid(freeParams: ParamKey[]): Record<string, number[]> {
  const g: Record<string, number[]> = {};
  for (const k of freeParams) {
    const d = PARAM_DEFS[k];
    const n = k === "LAI" ? 9 : k === "Cab" ? 9 : k === "Cw" ? 7 : k === "Cm" ? 7 : 5;
    g[k] = Array.from({ length: n }, (_, i) => d.min + ((d.max - d.min) * i) / (n - 1));
  }
  return g;
}

// ── Sensitivity (one-at-a-time) ───────────────────────────────────────────────
export interface SensitivityPoint { value: number; rmse: number; spectrum: number[] }

export function sensitivityOAT(
  base: ProsailParams, wavelengths: number[], param: ParamKey, values: number[],
): SensitivityPoint[] {
  const ref = forward(base, wavelengths);
  return values.map((v) => {
    const p = { ...base, [param]: v };
    const s = forward(p, wavelengths);
    return { value: v, rmse: rmse(s, ref), spectrum: s };
  });
}

/** Jacobian-based identifiability: relative sensitivity per parameter. */
export function jacobianSensitivity(base: ProsailParams, wavelengths: number[], freeParams: ParamKey[]) {
  const ref = forward(base, wavelengths);
  return freeParams.map((k) => {
    const d = PARAM_DEFS[k];
    const h = (d.max - d.min) * 0.01;
    const s = forward({ ...base, [k]: base[k] + h }, wavelengths);
    const sens = Math.sqrt(s.reduce((a, v, i) => a + ((v - ref[i]) / h) ** 2, 0) / s.length);
    return { param: k, sensitivity: sens, normalized: sens * (d.max - d.min) };
  });
}
