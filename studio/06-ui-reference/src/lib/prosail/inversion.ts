// Inversion algorithms: LUT, Bounded NLLS (Nelder-Mead), Differential Evolution,
// Dual Annealing (annealing + local polish), Hybrid (LUT + NLLS).
import { forwardBands } from "./srf";
import {
  SPEC_MAP,
  type ConstraintSet,
  type InversionConfig,
  type InversionResult,
  type ParamKey,
  type ProsailParams,
} from "./types";

// deterministic RNG (mulberry32)
export function mulberry32(seed: number) {
  let a = seed >>> 0;
  return function () {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function freeParamsOf(c: ConstraintSet): ParamKey[] {
  return (Object.keys(c) as ParamKey[]).filter((k) => c[k].mode !== "fixed");
}

export function baseParams(c: ConstraintSet): ProsailParams {
  const p = {} as ProsailParams;
  for (const k of Object.keys(c) as ParamKey[]) {
    p[k] = c[k].mode === "fixed" ? c[k].prior : c[k].prior;
  }
  return p;
}

export function costOf(
  obs: number[],
  pred: number[],
  weights: number[],
  priorPenalty: number
): number {
  let s = 0;
  for (let i = 0; i < obs.length; i++) {
    const d = (pred[i] - obs[i]) * weights[i];
    s += d * d;
  }
  return s / obs.length + priorPenalty;
}

export function rmseOf(obs: number[], pred: number[]): number {
  let s = 0;
  for (let i = 0; i < obs.length; i++) s += (pred[i] - obs[i]) ** 2;
  return Math.sqrt(s / obs.length);
}

function bandWeights(weighted: boolean): number[] {
  // emphasize water-sensitive SWIR + red edge when weighted
  if (!weighted) return new Array(10).fill(1);
  return [0.7, 0.7, 1.0, 1.2, 1.2, 1.2, 1.0, 1.0, 1.6, 1.6];
}

interface EvalCtx {
  obs: number[];
  base: ProsailParams;
  free: ParamKey[];
  c: ConstraintSet;
  weights: number[];
  reg: number;
  nfev: number;
}

function makeEvaluator(ctx: EvalCtx) {
  return (x: number[]): { cost: number; pred: number[] } => {
    const p = { ...ctx.base };
    let priorPenalty = 0;
    for (let j = 0; j < ctx.free.length; j++) {
      const k = ctx.free[j];
      const con = ctx.c[k];
      let v = x[j];
      // bound handling: clip
      if (v < con.min) v = con.min;
      if (v > con.max) v = con.max;
      p[k] = v;
      if (con.mode === "prior") {
        const range = Math.max(1e-9, con.max - con.min);
        const z = (v - con.prior) / range;
        priorPenalty += con.priorWeight * z * z * 0.01;
      }
    }
    priorPenalty += ctx.reg * 0; // global reg applied via prior weights; keep hook
    const pred = forwardBands(p);
    ctx.nfev++;
    const cost = costOf(ctx.obs, pred, ctx.weights, priorPenalty);
    return { cost, pred };
  };
}

// ---------- Nelder-Mead ----------
function nelderMead(
  evalFn: (x: number[]) => { cost: number; pred: number[] },
  x0: number[],
  bounds: { min: number; max: number }[],
  maxIter: number,
  history: { iter: number; cost: number }[]
): { x: number[]; cost: number; pred: number[] } {
  const n = x0.length;
  if (n === 0) {
    const r = evalFn([]);
    return { x: [], cost: r.cost, pred: r.pred };
  }
  const alpha = 1, gamma = 2, rho = 0.5, sigma = 0.5;
  // simplex
  const simplex: number[][] = [x0.slice()];
  for (let i = 0; i < n; i++) {
    const x = x0.slice();
    const step = 0.12 * (bounds[i].max - bounds[i].min);
    x[i] = Math.min(bounds[i].max, Math.max(bounds[i].min, x[i] + step));
    if (x[i] === x0[i]) x[i] = Math.max(bounds[i].min, x[i] - step);
    simplex.push(x);
  }
  const f = simplex.map((x) => evalFn(x).cost);
  const clip = (x: number[]) => x.map((v, i) => Math.min(bounds[i].max, Math.max(bounds[i].min, v)));

  for (let iter = 0; iter < maxIter; iter++) {
    // sort
    const idx = f.map((v, i) => i).sort((a, b) => f[a] - f[b]);
    const sorted = idx.map((i) => simplex[i]);
    const sortedF = idx.map((i) => f[i]);
    for (let i = 0; i < simplex.length; i++) { simplex[i] = sorted[i]; f[i] = sortedF[i]; }
    history.push({ iter, cost: f[0] });
    if (iter % 25 === 0 && Math.abs(f[f.length - 1] - f[0]) < 1e-10) break;

    // centroid of best n
    const centroid = new Array(n).fill(0);
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) centroid[j] += simplex[i][j] / n;

    const xr = clip(centroid.map((c, j) => c + alpha * (c - simplex[n][j])));
    const fr = evalFn(xr).cost;
    if (fr < f[0]) {
      const xe = clip(centroid.map((c, j) => c + gamma * (xr[j] - c)));
      const fe = evalFn(xe).cost;
      if (fe < fr) { simplex[n] = xe; f[n] = fe; } else { simplex[n] = xr; f[n] = fr; }
    } else if (fr < f[n - 1]) {
      simplex[n] = xr; f[n] = fr;
    } else {
      // contraction
      const xc = clip(centroid.map((c, j) => c + rho * (simplex[n][j] - c)));
      const fc = evalFn(xc).cost;
      if (fc < f[n]) { simplex[n] = xc; f[n] = fc; }
      else {
        // shrink
        for (let i = 1; i <= n; i++) {
          simplex[i] = clip(simplex[i].map((v, j) => simplex[0][j] + sigma * (v - simplex[0][j])));
          f[i] = evalFn(simplex[i]).cost;
        }
      }
    }
  }
  const best = f.indexOf(Math.min(...f));
  const pred = evalFn(simplex[best]).pred;
  return { x: simplex[best], cost: f[best], pred };
}

// ---------- Differential Evolution ----------
function differentialEvolution(
  evalFn: (x: number[]) => { cost: number; pred: number[] },
  bounds: { min: number; max: number }[],
  maxIter: number,
  rng: () => number,
  history: { iter: number; cost: number }[]
): { x: number[]; cost: number; pred: number[] } {
  const n = bounds.length;
  if (n === 0) { const r = evalFn([]); return { x: [], cost: r.cost, pred: r.pred }; }
  const NP = Math.max(10, 6 * n);
  const F = 0.7, CR = 0.9;
  const pop: number[][] = [];
  for (let i = 0; i < NP; i++) {
    pop.push(bounds.map((b) => b.min + rng() * (b.max - b.min)));
  }
  const fit = pop.map((x) => evalFn(x).cost);
  for (let gen = 0; gen < maxIter; gen++) {
    for (let i = 0; i < NP; i++) {
      let a = i, b = i, c = i;
      while (a === i) a = Math.floor(rng() * NP);
      while (b === i || b === a) b = Math.floor(rng() * NP);
      while (c === i || c === a || c === b) c = Math.floor(rng() * NP);
      const trial = pop[i].slice();
      const jRand = Math.floor(rng() * n);
      for (let j = 0; j < n; j++) {
        if (rng() < CR || j === jRand) {
          let v = pop[a][j] + F * (pop[b][j] - pop[c][j]);
          v = Math.min(bounds[j].max, Math.max(bounds[j].min, v));
          trial[j] = v;
        }
      }
      const ft = evalFn(trial).cost;
      if (ft < fit[i]) { pop[i] = trial; fit[i] = ft; }
    }
    history.push({ iter: gen, cost: Math.min(...fit) });
  }
  const best = fit.indexOf(Math.min(...fit));
  const pred = evalFn(pop[best]).pred;
  return { x: pop[best], cost: fit[best], pred };
}

// ---------- Dual Annealing (annealing + NM polish) ----------
function dualAnnealing(
  evalFn: (x: number[]) => { cost: number; pred: number[] },
  bounds: { min: number; max: number }[],
  maxIter: number,
  rng: () => number,
  history: { iter: number; cost: number }[]
): { x: number[]; cost: number; pred: number[] } {
  const n = bounds.length;
  if (n === 0) { const r = evalFn([]); return { x: [], cost: r.cost, pred: r.pred }; }
  let x = bounds.map((b) => b.min + rng() * (b.max - b.min));
  let fx = evalFn(x).cost;
  let bestX = x.slice(), bestF = fx;
  const T0 = 0.02, Tmin = 1e-6;
  for (let it = 0; it < maxIter; it++) {
    const T = T0 * Math.pow(Tmin / T0, it / Math.max(1, maxIter));
    const y = x.map((v, j) => {
      const range = bounds[j].max - bounds[j].min;
      let nv = v + (rng() - 0.5) * 2 * range * Math.sqrt(T / T0) * 0.35;
      return Math.min(bounds[j].max, Math.max(bounds[j].min, nv));
    });
    const fy = evalFn(y).cost;
    const accept = fy < fx || rng() < Math.exp(-(fy - fx) / Math.max(T, 1e-9));
    if (accept) { x = y; fx = fy; }
    if (fy < bestF) { bestF = fy; bestX = y.slice(); }
    if (it % 10 === 0) history.push({ iter: it, cost: bestF });
  }
  // local polish
  const polish = nelderMead(evalFn, bestX, bounds, Math.max(60, Math.floor(maxIter / 3)), history);
  return polish.cost < bestF ? polish : { x: bestX, cost: bestF, pred: evalFn(bestX).pred };
}

// ---------- LUT ----------
export interface LutEntry { params: ProsailParams; bands: number[]; rmse: number }
export interface LutResult { entries: LutEntry[]; free: ParamKey[] }

export function buildLUT(c: ConstraintSet, targetSize: number, seed: number): LutResult {
  const free = freeParamsOf(c);
  const base = baseParams(c);
  const rng = mulberry32(seed);
  const entries: LutEntry[] = [];
  const n = Math.max(50, targetSize);
  for (let i = 0; i < n; i++) {
    const p = { ...base };
    for (const k of free) {
      const con = c[k];
      p[k] = con.min + rng() * (con.max - con.min);
    }
    entries.push({ params: p, bands: forwardBands(p), rmse: 0 });
  }
  return { entries, free };
}

export function lutSearch(lut: LutResult, obs: number[]): { params: ProsailParams; rmse: number; index: number } {
  let best = 0, bestR = Infinity;
  for (let i = 0; i < lut.entries.length; i++) {
    const r = rmseOf(obs, lut.entries[i].bands);
    if (r < bestR) { bestR = r; best = i; }
  }
  return { params: lut.entries[best].params, rmse: bestR, index: best };
}

// ---------- Main invert ----------
export function invert(obs: number[], cfg: InversionConfig): InversionResult {
  const free = freeParamsOf(cfg.constraints);
  const base = baseParams(cfg.constraints);
  const ctx: EvalCtx = {
    obs, base, free, c: cfg.constraints,
    weights: bandWeights(cfg.weighted), reg: cfg.regularization, nfev: 0,
  };
  const evalFn = makeEvaluator(ctx);
  const bounds = free.map((k) => ({ min: cfg.constraints[k].min, max: cfg.constraints[k].max }));
  const rng = mulberry32(cfg.seed);
  const history: { iter: number; cost: number }[] = [];
  let x: number[] = [];
  let cost = 0;
  let pred: number[] = obs.slice();

  if (cfg.algorithm === "lut") {
    const lut = buildLUT(cfg.constraints, cfg.lutSize, cfg.seed);
    const r = lutSearch(lut, obs);
    x = free.map((k) => r.params[k]);
    pred = forwardBands(r.params);
    cost = costOf(obs, pred, ctx.weights, 0);
    ctx.nfev = lut.entries.length;
    history.push({ iter: 0, cost });
  } else if (cfg.algorithm === "nlls") {
    const x0 = free.map((k) => cfg.constraints[k].prior);
    const r = nelderMead(evalFn, x0, bounds, cfg.maxIter, history);
    x = r.x; cost = r.cost; pred = r.pred;
  } else if (cfg.algorithm === "de") {
    const r = differentialEvolution(evalFn, bounds, Math.min(cfg.maxIter, 120), rng, history);
    x = r.x; cost = r.cost; pred = r.pred;
  } else if (cfg.algorithm === "da") {
    const r = dualAnnealing(evalFn, bounds, Math.min(cfg.maxIter * 2, 400), rng, history);
    x = r.x; cost = r.cost; pred = r.pred;
  } else {
    // hybrid: LUT coarse + NLLS polish
    const lut = buildLUT(cfg.constraints, cfg.lutSize, cfg.seed);
    const r0 = lutSearch(lut, obs);
    ctx.nfev += lut.entries.length;
    const x0 = free.map((k) => r0.params[k]);
    const r = nelderMead(evalFn, x0, bounds, Math.max(80, Math.floor(cfg.maxIter / 2)), history);
    x = r.x; cost = r.cost; pred = r.pred;
  }

  const params = { ...base };
  free.forEach((k, j) => { params[k] = x[j]; });
  const rmse = rmseOf(obs, pred);
  return {
    params, rmse, cost, nfev: ctx.nfev, success: true,
    message: `Completed with ${cfg.algorithm.toUpperCase()} (${ctx.nfev} forward runs)`,
    history, freeParams: free,
  };
}

// Jacobian + uncertainty at solution
export function jacobianAt(params: ProsailParams, free: ParamKey[]): { J: number[][]; pred: number[] } {
  const pred0 = forwardBands(params);
  const J: number[][] = [];
  for (let i = 0; i < pred0.length; i++) J.push(new Array(free.length).fill(0));
  free.forEach((k, j) => {
    const spec = SPEC_MAP[k];
    const h = Math.max(1e-6, (spec.max - spec.min) * 0.005);
    const p2 = { ...params, [k]: Math.min(spec.max, params[k] + h) };
    const pred2 = forwardBands(p2);
    const dh = p2[k] - params[k] || h;
    for (let i = 0; i < pred0.length; i++) J[i][j] = (pred2[i] - pred0[i]) / dh;
  });
  return { J, pred: pred0 };
}

export function uncertaintyFromJacobian(J: number[][], rmse: number): { std: number[]; corr: number[][]; cond: number } {
  const m = J.length, n = J[0]?.length ?? 0;
  if (n === 0) return { std: [], corr: [], cond: 0 };
  // JTJ
  const JTJ: number[][] = Array.from({ length: n }, () => new Array(n).fill(0));
  for (let i = 0; i < m; i++) for (let a = 0; a < n; a++) for (let b = 0; b < n; b++) JTJ[a][b] += J[i][a] * J[i][b];
  // invert JTJ via Gauss-Jordan with ridge
  const ridge = 1e-9;
  const A = JTJ.map((row, i) => row.map((v, j) => (i === j ? v + ridge : v)));
  const inv = invertMatrix(A);
  const s2 = rmse * rmse;
  const std = inv.map((row, i) => Math.sqrt(Math.max(0, s2 * row[i])));
  const corr: number[][] = Array.from({ length: n }, () => new Array(n).fill(0));
  for (let a = 0; a < n; a++) for (let b = 0; b < n; b++) {
    const d = std[a] * std[b];
    corr[a][b] = d > 0 ? inv[a][b] / d : 0;
  }
  // condition number approx via eigenvalue ratio (power iteration on JTJ)
  const cond = conditionApprox(JTJ);
  return { std, corr, cond };
}

function invertMatrix(Ain: number[][]): number[][] {
  const n = Ain.length;
  const A = Ain.map((r) => r.slice());
  const I: number[][] = Array.from({ length: n }, (_, i) => Array.from({ length: n }, (_, j) => (i === j ? 1 : 0)));
  for (let col = 0; col < n; col++) {
    // pivot
    let piv = col;
    for (let r = col + 1; r < n; r++) if (Math.abs(A[r][col]) > Math.abs(A[piv][col])) piv = r;
    [A[col], A[piv]] = [A[piv], A[col]];
    [I[col], I[piv]] = [I[piv], I[col]];
    const d = A[col][col] || 1e-12;
    for (let j = 0; j < n; j++) { A[col][j] /= d; I[col][j] /= d; }
    for (let r = 0; r < n; r++) {
      if (r === col) continue;
      const f = A[r][col];
      for (let j = 0; j < n; j++) { A[r][j] -= f * A[col][j]; I[r][j] -= f * I[col][j]; }
    }
  }
  return I;
}

function conditionApprox(M: number[][]): number {
  // Frobenius-based proxy: ||M||_F * ||M^-1||_F
  const n = M.length;
  if (n === 0) return 0;
  let fro = 0;
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) fro += M[i][j] ** 2;
  fro = Math.sqrt(fro);
  const inv = invertMatrix(M.map((r, i) => r.map((v, j) => (i === j ? v + 1e-9 : v))));
  let froI = 0;
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) froI += inv[i][j] ** 2;
  return fro * Math.sqrt(froI);
}
