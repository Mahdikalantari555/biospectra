// Inversion algorithms: bounded NLS (LM), Differential Evolution, Dual Annealing, LUT, Hybrid LUT→NLS.
import { ForwardModel } from "./model";
import { KEY_INDEX, PARAM_KEYS, ParamConfigSet, ParamKey, ParamVector, SPEC, fromArray } from "./params";
import { Rng, solveLinear, symPinv } from "./util";

import { ALGORITHMS, Algorithm, DEFAULT_SETTINGS, InvSettings } from "./settings";
export { ALGORITHMS, DEFAULT_SETTINGS };
export type { Algorithm, InvSettings };

export interface InversionResult {
  algorithm: Algorithm;
  params: ParamVector;
  free: ParamKey[];
  cost: number;
  rmse: number;
  nEval: number;
  timeMs: number;
  history: number[];
  modelBands: number[];
  obs: number[];
  sigma?: Partial<Record<ParamKey, number>>;
}

// ------------------------------------------------------------------ objective
export class Objective {
  readonly model: ForwardModel;
  readonly settings: InvSettings;
  readonly freeKeys: ParamKey[] = [];
  readonly freeIdx: number[] = [];
  readonly nFree: number;
  readonly lo: Float64Array;
  readonly hi: Float64Array;
  readonly base: Float64Array;
  readonly u0: Float64Array;
  readonly prior: { f: number; mean: number; sd: number }[] = [];
  readonly nb: number;
  readonly nRes: number;
  readonly obs: Float64Array;
  readonly sigma: Float64Array;
  private sw: Float64Array; // sqrt(weight/nb)
  private v: Float64Array;
  private bandsBuf: Float64Array;
  evals = 0;

  constructor(model: ForwardModel, cfg: ParamConfigSet, obs: ArrayLike<number>, settings: InvSettings) {
    this.model = model;
    this.settings = settings;
    this.nb = model.nBands;
    this.obs = Float64Array.from(obs as ArrayLike<number>);
    this.base = new Float64Array(PARAM_KEYS.length);
    const lo: number[] = [];
    const hi: number[] = [];
    const u0: number[] = [];
    PARAM_KEYS.forEach((k, i) => {
      const c = cfg[k];
      this.base[i] = c.value;
      if (c.mode !== "fixed") {
        const l = Math.max(c.min, SPEC[k].min);
        const h = Math.min(c.max, SPEC[k].max);
        if (h - l > 1e-12) {
          this.freeKeys.push(k);
          this.freeIdx.push(i);
          lo.push(l);
          hi.push(h);
          const init = c.mode === "prior" && Number.isFinite(c.priorMean) ? c.priorMean : c.value;
          u0.push(Math.min(1, Math.max(0, (init - l) / (h - l))));
          if (c.mode === "prior") this.prior.push({ f: lo.length - 1, mean: c.priorMean, sd: Math.max(c.priorSd, 1e-12) });
        } else this.base[i] = l;
      }
    });
    this.nFree = lo.length;
    this.lo = Float64Array.from(lo);
    this.hi = Float64Array.from(hi);
    this.u0 = Float64Array.from(u0);
    this.nRes = this.nb + this.prior.length;
    this.sigma = new Float64Array(this.nb);
    this.sw = new Float64Array(this.nb);
    for (let i = 0; i < this.nb; i++) {
      const o = this.obs[i];
      if (!Number.isFinite(o)) {
        this.sigma[i] = 1;
        this.sw[i] = 0;
        this.obs[i] = 0;
        continue;
      }
      this.sigma[i] = settings.noiseAbs + settings.noiseRel * Math.abs(o);
      const w = settings.cost === "wls" ? 1 / (this.sigma[i] * this.sigma[i]) : 1;
      this.sw[i] = Math.sqrt(w / this.nb);
    }
    this.v = Float64Array.from(this.base);
    this.bandsBuf = new Float64Array(this.nb);
  }

  physical(u: ArrayLike<number>, out?: Float64Array): Float64Array {
    const v = out ?? this.v;
    for (let j = 0; j < this.nFree; j++) v[this.freeIdx[j]] = this.lo[j] + u[j] * (this.hi[j] - this.lo[j]);
    return v;
  }
  fullVector(u: ArrayLike<number>): Float64Array {
    const v = Float64Array.from(this.base);
    return this.physical(u, v);
  }

  residuals(u: ArrayLike<number>, out: Float64Array) {
    const v = this.physical(u);
    const b = this.model.bands(v, this.bandsBuf);
    this.evals++;
    for (let i = 0; i < this.nb; i++) out[i] = (b[i] - this.obs[i]) * this.sw[i];
    if (this.prior.length) {
      const scale = this.settings.cost === "wls" ? 1 : this.settings.noiseAbs;
      const c = Math.sqrt(this.settings.lambda / this.nb) * scale;
      for (let k = 0; k < this.prior.length; k++) {
        const p = this.prior[k];
        out[this.nb + k] = (c * (v[this.freeIdx[p.f]] - p.mean)) / p.sd;
      }
    }
  }
  private rbuf = new Float64Array(64);
  cost(u: ArrayLike<number>): number {
    if (this.rbuf.length < this.nRes) this.rbuf = new Float64Array(this.nRes);
    this.residuals(u, this.rbuf);
    let s = 0;
    for (let i = 0; i < this.nRes; i++) s += this.rbuf[i] * this.rbuf[i];
    return s;
  }
  bandsAt(u: ArrayLike<number>): Float64Array {
    return Float64Array.from(this.model.bands(this.physical(u), this.bandsBuf));
  }
  rmse(u: ArrayLike<number>): number {
    const b = this.bandsAt(u);
    let s = 0;
    let n = 0;
    for (let i = 0; i < this.nb; i++)
      if (this.sw[i] > 0) {
        s += (b[i] - this.obs[i]) ** 2;
        n++;
      }
    return Math.sqrt(s / Math.max(n, 1));
  }
}

// ------------------------------------------------------------------ Levenberg–Marquardt with bounds
export interface OptOut {
  u: Float64Array;
  cost: number;
  hist: number[];
}

export function lm(obj: Objective, u0: ArrayLike<number>, maxIter = 60, frozen?: boolean[]): OptOut {
  const n = obj.nFree;
  const m = obj.nRes;
  const u = Float64Array.from(u0 as ArrayLike<number>);
  const r = new Float64Array(m);
  const rp = new Float64Array(m);
  obj.residuals(u, r);
  let cost = 0;
  for (let i = 0; i < m; i++) cost += r[i] * r[i];
  const hist = [cost];
  const J = Array.from({ length: n }, () => new Float64Array(m));
  let lambda = 1e-2;
  const h = 2e-6;
  for (let it = 0; it < maxIter; it++) {
    for (let j = 0; j < n; j++) {
      if (frozen?.[j]) continue;
      const hj = u[j] + h <= 1 ? h : -h;
      u[j] += hj;
      obj.residuals(u, rp);
      u[j] -= hj;
      for (let i = 0; i < m; i++) J[j][i] = (rp[i] - r[i]) / hj;
    }
    const g = new Float64Array(n);
    const A: number[][] = Array.from({ length: n }, () => new Array(n).fill(0));
    for (let j = 0; j < n; j++) {
      if (frozen?.[j]) continue;
      let s = 0;
      for (let i = 0; i < m; i++) s += J[j][i] * r[i];
      g[j] = s;
      for (let k = j; k < n; k++) {
        if (frozen?.[k]) continue;
        let a = 0;
        for (let i = 0; i < m; i++) a += J[j][i] * J[k][i];
        A[j][k] = a;
        A[k][j] = a;
      }
    }
    const act: number[] = [];
    for (let j = 0; j < n; j++) {
      if (frozen?.[j]) continue;
      if (u[j] <= 1e-12 && g[j] > 0) continue;
      if (u[j] >= 1 - 1e-12 && g[j] < 0) continue;
      act.push(j);
    }
    if (!act.length) break;
    let accepted = false;
    for (let tries = 0; tries < 14; tries++) {
      const Aa = act.map((j) => act.map((k) => A[j][k] + (j === k ? lambda * Math.max(A[j][j], 1e-12) : 0)));
      const d = solveLinear(Aa, act.map((j) => -g[j]));
      if (!d) {
        lambda *= 10;
        continue;
      }
      const un = Float64Array.from(u);
      act.forEach((j, a) => (un[j] = Math.min(1, Math.max(0, u[j] + d[a]))));
      obj.residuals(un, rp);
      let cn = 0;
      for (let i = 0; i < m; i++) cn += rp[i] * rp[i];
      if (cn < cost) {
        let step = 0;
        for (let j = 0; j < n; j++) step = Math.max(step, Math.abs(un[j] - u[j]));
        const rel = (cost - cn) / Math.max(cost, 1e-300);
        u.set(un);
        r.set(rp);
        cost = cn;
        hist.push(cost);
        lambda = Math.max(lambda * 0.3, 1e-10);
        accepted = true;
        if (rel < 1e-10 || step < 1e-9) it = maxIter;
        break;
      }
      lambda *= 5;
    }
    if (!accepted) break;
  }
  return { u, cost, hist };
}

// ------------------------------------------------------------------ Differential Evolution (best/1/bin, dithered F)
export function differentialEvolution(obj: Objective, rng: Rng, maxIter: number, popMult: number): OptOut & { nGen: number } {
  const n = obj.nFree;
  const np = Math.max(12, popMult * n);
  const pop: Float64Array[] = [];
  const e: number[] = [];
  // Latin hypercube initial population
  const perms = Array.from({ length: n }, () => rng.shuffle(Array.from({ length: np }, (_, i) => i)));
  for (let i = 0; i < np; i++) {
    const x = new Float64Array(n);
    for (let j = 0; j < n; j++) x[j] = (perms[j][i] + rng.next()) / np;
    pop.push(x);
    e.push(obj.cost(x));
  }
  let bi = e.indexOf(Math.min(...e));
  const hist = [e[bi]];
  let gen = 0;
  for (; gen < maxIter; gen++) {
    const F = 0.5 + 0.5 * rng.next();
    for (let i = 0; i < np; i++) {
      let r1 = rng.int(np);
      while (r1 === i) r1 = rng.int(np);
      let r2 = rng.int(np);
      while (r2 === i || r2 === r1) r2 = rng.int(np);
      const trial = Float64Array.from(pop[i]);
      const jr = rng.int(n);
      for (let j = 0; j < n; j++) {
        if (rng.next() < 0.7 || j === jr) {
          let v = pop[bi][j] + F * (pop[r1][j] - pop[r2][j]);
          if (v < 0 || v > 1) v = rng.next();
          trial[j] = v;
        }
      }
      const c = obj.cost(trial);
      if (c <= e[i]) {
        pop[i] = trial;
        e[i] = c;
        if (c < e[bi]) bi = i;
      }
    }
    hist.push(e[bi]);
    const mu = e.reduce((a, b) => a + b, 0) / np;
    const sd = Math.sqrt(e.reduce((a, b) => a + (b - mu) ** 2, 0) / np);
    if (e[bi] < 1e-18 || sd <= 1e-4 * Math.abs(mu)) break;
  }
  return { u: pop[bi], cost: e[bi], hist, nGen: gen };
}

// ------------------------------------------------------------------ Dual annealing (generalised simulated annealing + local search)
export function dualAnnealing(obj: Objective, rng: Rng, maxIter: number, x0: ArrayLike<number>): OptOut {
  const n = obj.nFree;
  const qv = 2.62;
  const qa = -5;
  const T0 = 5230;
  let cur: Float64Array = Float64Array.from(x0 as ArrayLike<number>);
  let eCur = obj.cost(cur);
  const eScale = Math.max(eCur, 1e-30);
  let best: Float64Array = Float64Array.from(cur);
  let eBest = eCur;
  const hist = [eBest];
  let localRuns = 0;
  for (let t = 1; t <= maxIter; t++) {
    const T = (T0 * (Math.pow(2, qv - 1) - 1)) / (Math.pow(1 + t, qv - 1) - 1);
    const s = Math.pow(T / T0, 1 / (qv - 1));
    const Tacc = T / (t + 1) / T0;
    const cand = new Float64Array(n);
    for (let j = 0; j < n; j++) {
      // heavy-tailed (Tsallis-like) visiting distribution
      const g = rng.normal() / Math.sqrt(Math.abs(rng.normal()) + 1e-3);
      let x = cur[j] + s * 0.5 * g;
      x = x - Math.floor(x); // periodic wrap into [0,1)
      cand[j] = x;
    }
    const eC = obj.cost(cand);
    const dE = (eC - eCur) / eScale;
    let acc = dE < 0;
    if (!acc) {
      const base = 1 - (1 - qa) * (dE / Math.max(Tacc, 1e-12));
      const p = base > 0 ? Math.pow(base, 1 / (1 - qa)) : 0;
      acc = rng.next() < p;
    }
    if (acc) {
      cur = cand;
      eCur = eC;
    }
    if (eC < eBest) {
      best = Float64Array.from(cand);
      eBest = eC;
      if (localRuns < 12 && t % 3 === 0) {
        const loc = lm(obj, best, 12);
        localRuns++;
        if (loc.cost < eBest) {
          best = loc.u;
          eBest = loc.cost;
          cur = Float64Array.from(best);
          eCur = eBest;
        }
      }
    }
    hist.push(eBest);
    if (eBest < 1e-18) break;
  }
  const fin = lm(obj, best, 40);
  if (fin.cost < eBest) {
    best = fin.u;
    eBest = fin.cost;
    hist.push(eBest);
  }
  return { u: best, cost: eBest, hist };
}

// ------------------------------------------------------------------ LUT
export interface LutTable {
  key: string;
  size: number;
  nFree: number;
  U: Float64Array;
  B: Float64Array;
}
const lutCache = new Map<string, LutTable>();

export function getLut(obj: Objective, cfg: ParamConfigSet, size: number, seed: number): LutTable {
  const key = JSON.stringify({ f: obj.freeKeys, lo: Array.from(obj.lo), hi: Array.from(obj.hi), base: Array.from(obj.base), srf: obj.model.srf.id, bands: obj.model.srf.bands.map((b) => b.center.toFixed(1)), step: obj.model.step, size, seed });
  void cfg;
  const hit = lutCache.get(key);
  if (hit) return hit;
  const n = obj.nFree;
  const rng = new Rng(seed * 7919 + 13);
  const U = new Float64Array(size * n);
  const B = new Float64Array(size * obj.nb);
  const perms = Array.from({ length: n }, () => rng.shuffle(Array.from({ length: size }, (_, i) => i)));
  const tmp = new Float64Array(n);
  const v = Float64Array.from(obj.base);
  const bb = new Float64Array(obj.nb);
  for (let i = 0; i < size; i++) {
    for (let j = 0; j < n; j++) {
      tmp[j] = (perms[j][i] + rng.next()) / size;
      U[i * n + j] = tmp[j];
    }
    obj.physical(tmp, v);
    obj.model.bands(v, bb);
    B.set(bb, i * obj.nb);
  }
  const t: LutTable = { key, size, nFree: n, U, B };
  if (lutCache.size >= 6) lutCache.delete(lutCache.keys().next().value as string);
  lutCache.set(key, t);
  return t;
}

export function lutSearch(obj: Objective, lut: LutTable, k: number): { u: Float64Array; cost: number }[] {
  const n = obj.nFree;
  const nb = obj.nb;
  const best: { i: number; c: number }[] = [];
  const sw = (obj as unknown as { sw: Float64Array }).sw;
  const scale = obj.settings.cost === "wls" ? 1 : obj.settings.noiseAbs;
  const pc = Math.sqrt(obj.settings.lambda / nb) * scale;
  const obs = obj.obs;
  for (let i = 0; i < lut.size; i++) {
    let c = 0;
    const o = i * nb;
    for (let b = 0; b < nb; b++) {
      const d = (lut.B[o + b] - obs[b]) * sw[b];
      c += d * d;
    }
    for (const p of obj.prior) {
      const val = obj.lo[p.f] + lut.U[i * n + p.f] * (obj.hi[p.f] - obj.lo[p.f]);
      const d = (pc * (val - p.mean)) / p.sd;
      c += d * d;
    }
    if (best.length < k || c < best[best.length - 1].c) {
      let pos = best.length;
      while (pos > 0 && best[pos - 1].c > c) pos--;
      best.splice(pos, 0, { i, c });
      if (best.length > k) best.pop();
    }
  }
  return best.map((b) => ({ u: lut.U.slice(b.i * n, (b.i + 1) * n), cost: b.c }));
}

// ------------------------------------------------------------------ uncertainty from the Jacobian (independent of RMSE)
export interface JacobianUncertainty {
  keys: ParamKey[];
  sigma: number[]; // physical units
  relSigma: number[]; // sigma / (hi-lo)
  corr: number[][];
  eigen: number[];
  rank: number;
  cond: number;
  deficient: boolean[];
  /** column-normalised collinearity (variance inflation) per parameter */
  gamma: number[];
  J: number[][]; // [band][free] in unit space, noise-normalised
}

export function jacobianUncertainty(obj: Objective, u: ArrayLike<number>, modelNoise = true): JacobianUncertainty {
  const n = obj.nFree;
  const nb = obj.nb;
  const base = obj.bandsAt(u);
  const sig = new Float64Array(nb);
  for (let i = 0; i < nb; i++) {
    const ref = modelNoise ? Math.abs(base[i]) : Math.abs(obj.obs[i]);
    sig[i] = obj.settings.noiseAbs + obj.settings.noiseRel * ref;
  }
  const uu = Float64Array.from(u as ArrayLike<number>);
  const J: number[][] = Array.from({ length: nb }, () => new Array(n).fill(0));
  for (let j = 0; j < n; j++) {
    const h = 1e-4;
    const up = Math.min(1, uu[j] + h);
    const dn = Math.max(0, uu[j] - h);
    const a = uu[j];
    uu[j] = up;
    const bp = obj.bandsAt(uu);
    uu[j] = dn;
    const bm = obj.bandsAt(uu);
    uu[j] = a;
    for (let i = 0; i < nb; i++) J[i][j] = (bp[i] - bm[i]) / (up - dn) / sig[i];
  }
  const F: number[][] = Array.from({ length: n }, () => new Array(n).fill(0));
  for (let j = 0; j < n; j++) for (let k = 0; k < n; k++) for (let i = 0; i < nb; i++) F[j][k] += J[i][j] * J[i][k];
  const Fn = F.map((r) => [...r]);
  // MAP: add prior information
  for (const p of obj.prior) {
    const range = obj.hi[p.f] - obj.lo[p.f];
    Fn[p.f][p.f] += (obj.settings.lambda * (range / p.sd) ** 2) / 1; // prior precision in unit space
  }
  const pin = symPinv(Fn, 1e-10);
  const sigma = new Array(n);
  const relSigma = new Array(n);
  for (let j = 0; j < n; j++) {
    const var_u = pin.inv[j][j];
    const s = pin.deficient[j] ? Infinity : Math.sqrt(Math.max(var_u, 0));
    relSigma[j] = s;
    sigma[j] = s * (obj.hi[j] - obj.lo[j]);
  }
  const corr = Array.from({ length: n }, (_, a) => Array.from({ length: n }, (_, b) => pin.inv[a][b] / Math.sqrt(Math.max(pin.inv[a][a] * pin.inv[b][b], 1e-300))));
  // collinearity index per parameter: sqrt(F_jj * Finv_jj)
  const gamma = Array.from({ length: n }, (_, j) => Math.sqrt(Math.max(F[j][j] * pin.inv[j][j], 1)));
  const ev = pin.values;
  const cond = ev[n - 1] > 1e-300 ? Math.sqrt(ev[0] / ev[n - 1]) : Infinity;
  return { keys: obj.freeKeys, sigma, relSigma, corr, eigen: ev, rank: pin.rank, cond, deficient: pin.deficient, gamma, J };
}

// ------------------------------------------------------------------ top-level inversion
export function invert(model: ForwardModel, cfg: ParamConfigSet, obs: ArrayLike<number>, settings: InvSettings, opts: { withSigma?: boolean; seedOffset?: number } = {}): InversionResult {
  const t0 = performance.now();
  const obj = new Objective(model, cfg, obs, settings);
  const rng = new Rng(settings.seed + (opts.seedOffset ?? 0) * 104729);
  let hist: number[] = [];
  let u: Float64Array = obj.u0;
  let cost = obj.nFree ? obj.cost(u) : 0;
  if (obj.nFree > 0) {
    switch (settings.algorithm) {
      case "nls": {
        let bestRes: OptOut | null = null;
        const starts = Math.max(1, settings.multiStart);
        for (let s = 0; s < starts; s++) {
          const x0 = s === 0 ? obj.u0 : Float64Array.from({ length: obj.nFree }, () => rng.next());
          const r = lm(obj, x0, settings.maxIter);
          if (!bestRes || r.cost < bestRes.cost) bestRes = r;
          hist = hist.concat(r.hist);
        }
        u = bestRes!.u;
        cost = bestRes!.cost;
        break;
      }
      case "de": {
        const r = differentialEvolution(obj, rng, settings.maxIter * 2, settings.popMult);
        u = r.u;
        cost = r.cost;
        hist = r.hist;
        if (settings.polish) {
          const p = lm(obj, u, 40);
          if (p.cost < cost) {
            u = p.u;
            cost = p.cost;
            hist = hist.concat(p.hist);
          }
        }
        break;
      }
      case "da": {
        const r = dualAnnealing(obj, rng, settings.maxIter * 5, obj.u0);
        u = r.u;
        cost = r.cost;
        hist = r.hist;
        break;
      }
      case "lut": {
        const lut = getLut(obj, cfg, settings.lutSize, settings.seed);
        const top = lutSearch(obj, lut, Math.max(1, settings.lutTopK));
        u = new Float64Array(obj.nFree);
        for (const t of top) for (let j = 0; j < obj.nFree; j++) u[j] += t.u[j] / top.length;
        cost = obj.cost(u);
        if (cost > top[0].cost) {
          u = top[0].u;
          cost = top[0].cost;
        }
        hist = [top[0].cost, cost];
        break;
      }
      case "hybrid": {
        const lut = getLut(obj, cfg, settings.lutSize, settings.seed);
        const top = lutSearch(obj, lut, Math.max(3, Math.min(settings.lutTopK, 8)));
        let best: OptOut | null = null;
        hist = [top[0].cost];
        const starts = Math.max(1, Math.min(3, settings.multiStart, top.length));
        for (let s = 0; s < starts; s++) {
          const r = lm(obj, top[s].u, settings.maxIter);
          if (!best || r.cost < best.cost) {
            best = r;
            hist = [top[0].cost, ...r.hist];
          }
        }
        u = best!.u;
        cost = best!.cost;
        break;
      }
    }
  }
  const full = obj.fullVector(u);
  const bandsFit = obj.bandsAt(u);
  const res: InversionResult = {
    algorithm: settings.algorithm,
    params: fromArray(full),
    free: obj.freeKeys,
    cost,
    rmse: obj.nFree >= 0 ? obj.rmse(u) : 0,
    nEval: obj.evals,
    timeMs: performance.now() - t0,
    history: downsample(hist, 400),
    modelBands: Array.from(bandsFit),
    obs: Array.from(obj.obs),
  };
  if (opts.withSigma && obj.nFree > 0) {
    const ju = jacobianUncertainty(obj, u);
    res.sigma = {};
    ju.keys.forEach((k, j) => (res.sigma![k] = ju.sigma[j]));
  }
  return res;
}

function downsample(a: number[], max: number): number[] {
  if (a.length <= max) return a;
  const out: number[] = [];
  for (let i = 0; i < max; i++) out.push(a[Math.round((i * (a.length - 1)) / (max - 1))]);
  return out;
}

export { KEY_INDEX };
