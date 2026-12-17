/**
 * Inversion & Uncertainty module (F).
 *
 * Methods:
 *  - LUT construction via Latin Hypercube Sampling over documented ranges.
 *  - Cost function: mean squared error of band reflectances normalized by
 *    per-band noise sigma (chi²/n when sigma is the true noise).
 *  - Retrieval: best match + best-K mean (classic LUT inversion).
 *  - Uncertainty: Bayesian-style weighting of LUT entries,
 *    w ∝ exp(-χ²/2), then weighted quantiles (median, 5-95% credible
 *    interval) per parameter — a particle/posterior approximation of
 *    Bayesian inversion using the LUT as prior × likelihood grid.
 *  - Identifiability: (a) normalized spectral sensitivity of each band to
 *    each parameter, (b) profile cost curves from the LUT (marginalized
 *    misfit vs parameter value).
 */
import { gaussianNoise, latinHypercube, mulberry32, Range } from "./random";

export interface FreeParam {
  key: string;
  labelFa: string;
  unit: string;
  range: Range;
}

export interface LUT {
  params: FreeParam[];
  bandKeys: string[];
  X: Float64Array[];      // parameter vectors
  Y: Float64Array[];      // band reflectances
  seed: number;
}

export async function buildLUTAsync(
  params: FreeParam[],
  bandKeys: string[],
  n: number,
  seed: number,
  simulate: (x: Record<string, number>) => Record<string, number>,
  onProgress?: (done: number, total: number) => void,
  chunk = 24,
): Promise<LUT> {
  const rng = mulberry32(seed);
  const units = latinHypercube(n, params.length, rng);
  const X: Float64Array[] = [];
  const Y: Float64Array[] = [];
  for (let i = 0; i < n; i++) {
    const x = new Float64Array(params.length);
    for (let j = 0; j < params.length; j++) {
      x[j] = params[j].range.min + units[i][j] * (params[j].range.max - params[j].range.min);
    }
    X.push(x);
    const rec: Record<string, number> = {};
    params.forEach((p, j) => (rec[p.key] = x[j]));
    const b = simulate(rec);
    const y = new Float64Array(bandKeys.length);
    bandKeys.forEach((bk, j) => (y[j] = b[bk] ?? 0));
    Y.push(y);
    if (i % chunk === chunk - 1) {
      onProgress?.(i + 1, n);
      await new Promise((r) => setTimeout(r, 0));
    }
  }
  onProgress?.(n, n);
  return { params, bandKeys, X, Y, seed };
}

export function lutCosts(lut: LUT, obs: Float64Array, sigma: Float64Array): Float64Array {
  const n = lut.X.length;
  const nb = lut.bandKeys.length;
  const cost = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    let s = 0;
    const y = lut.Y[i];
    for (let j = 0; j < nb; j++) {
      const d = (y[j] - obs[j]) / sigma[j];
      s += d * d;
    }
    cost[i] = s / nb;
  }
  return cost;
}

export interface InversionResult {
  bestIndex: number;
  bestCost: number;
  bestParams: Record<string, number>;
  bestKMean: Record<string, number>;
  /** posterior statistics per parameter */
  stats: Record<string, { mean: number; median: number; p05: number; p95: number; std: number }>;
  /** effective posterior sample size */
  ess: number;
  costs: Float64Array;
}

export function invertLUT(
  lut: LUT,
  obs: Float64Array,
  sigma: Float64Array,
  opts: { topK?: number } = {},
): InversionResult {
  const topK = opts.topK ?? 30;
  const costs = lutCosts(lut, obs, sigma);
  const n = costs.length;
  const order = Array.from({ length: n }, (_, i) => i).sort((a, b) => costs[a] - costs[b]);
  const bestIndex = order[0];
  const nb = lut.bandKeys.length;

  const bestParams: Record<string, number> = {};
  lut.params.forEach((p, j) => (bestParams[p.key] = lut.X[bestIndex][j]));

  const bestKMean: Record<string, number> = {};
  for (const p of lut.params) bestKMean[p.key] = 0;
  const K = Math.min(topK, n);
  for (let k = 0; k < K; k++) {
    const idx = order[k];
    lut.params.forEach((p, j) => (bestKMean[p.key] += lut.X[idx][j] / K));
  }

  // Bayesian-style weights: chi2 = cost * nb ; w ∝ exp(-chi2/2)
  const weights = new Float64Array(n);
  let wsum = 0, wmax = 0;
  for (let i = 0; i < n; i++) {
    const w = Math.exp(-0.5 * nb * (costs[i] - costs[bestIndex]));
    weights[i] = w;
    wsum += w;
    if (w > wmax) wmax = w;
  }
  let ess = 0;
  {
    let s1 = 0, s2 = 0;
    for (let i = 0; i < n; i++) { s1 += weights[i]; s2 += weights[i] * weights[i]; }
    ess = s2 > 0 ? (s1 * s1) / s2 : 0;
  }

  const stats: InversionResult["stats"] = {};
  for (let j = 0; j < lut.params.length; j++) {
    const p = lut.params[j];
    const pairs: { v: number; w: number }[] = new Array(n);
    for (let i = 0; i < n; i++) pairs[i] = { v: lut.X[i][j], w: weights[i] };
    pairs.sort((a, b) => a.v - b.v);
    let mean = 0, m2 = 0;
    for (const q of pairs) mean += q.v * q.w;
    mean /= wsum;
    for (const q of pairs) m2 += q.w * (q.v - mean) ** 2;
    const std = Math.sqrt(m2 / wsum);
    const quantile = (t: number) => {
      let acc = 0;
      const target = t * wsum;
      for (const q of pairs) {
        acc += q.w;
        if (acc >= target) return q.v;
      }
      return pairs[pairs.length - 1].v;
    };
    stats[p.key] = { mean, median: quantile(0.5), p05: quantile(0.05), p95: quantile(0.95), std };
  }

  return {
    bestIndex,
    bestCost: costs[bestIndex],
    bestParams,
    bestKMean,
    stats,
    ess,
    costs,
  };
}

/** Add Gaussian observation noise (absolute sigma on reflectance). */
export function addNoise(obs: Float64Array, sigma: number, seed: number): Float64Array {
  const rng = mulberry32(seed);
  const g = gaussianNoise(rng);
  const out = new Float64Array(obs.length);
  for (let i = 0; i < obs.length; i++) out[i] = Math.max(0, obs[i] + sigma * g());
  return out;
}

/**
 * Normalized band sensitivity: S[b][j] = |dR_b/dp_j| * (range_j/4) / R_b(base).
 * Central differences at ±(range/8) around the base point.
 */
export function bandSensitivity(
  params: FreeParam[],
  bandKeys: string[],
  base: Record<string, number>,
  simulate: (x: Record<string, number>) => Record<string, number>,
): number[][] {
  const nb = bandKeys.length;
  const S: number[][] = bandKeys.map(() => params.map(() => 0));
  const baseBands = simulate(base);
  for (let j = 0; j < params.length; j++) {
    const p = params[j];
    const h = (p.range.max - p.range.min) / 8;
    const xp = { ...base, [p.key]: Math.min(p.range.max, (base[p.key] ?? p.range.min) + h) };
    const xm = { ...base, [p.key]: Math.max(p.range.min, (base[p.key] ?? p.range.min) - h) };
    const bp = simulate(xp);
    const bm = simulate(xm);
    for (let b = 0; b < nb; b++) {
      const dR = Math.abs(bp[bandKeys[b]] - bm[bandKeys[b]]);
      const denom = Math.max(1e-4, baseBands[bandKeys[b]]);
      S[b][j] = (dR / denom) * 0.5;
    }
  }
  return S;
}

/**
 * Profile cost curve for parameter j from a LUT: bin the LUT by parameter
 * value and take the minimum cost in each bin (poor-man's marginalization).
 * A deep, narrow profile => identifiable; a flat profile => unidentifiable.
 */
export function costProfile(
  lut: LUT,
  costs: Float64Array,
  paramIndex: number,
  nBins = 12,
): { centers: number[]; minCost: number[]; count: number[] } {
  const p = lut.params[paramIndex];
  const centers: number[] = [];
  const minCost: number[] = [];
  const count: number[] = [];
  for (let b = 0; b < nBins; b++) {
    const lo = p.range.min + ((p.range.max - p.range.min) * b) / nBins;
    const hi = p.range.min + ((p.range.max - p.range.min) * (b + 1)) / nBins;
    centers.push((lo + hi) / 2);
    let m = Infinity, c = 0;
    for (let i = 0; i < lut.X.length; i++) {
      const v = lut.X[i][paramIndex];
      if (v >= lo && (v < hi || (b === nBins - 1 && v <= hi))) {
        c++;
        if (costs[i] < m) m = costs[i];
      }
    }
    minCost.push(m === Infinity ? NaN : m);
    count.push(c);
  }
  return { centers, minCost, count };
}

export function rmse(a: Float64Array | number[], b: Float64Array | number[]): number {
  let s = 0;
  for (let i = 0; i < a.length; i++) s += (a[i] - b[i]) ** 2;
  return Math.sqrt(s / a.length);
}

export function r2(obs: number[], pred: number[]): number {
  const n = obs.length;
  const mean = obs.reduce((x, y) => x + y, 0) / n;
  let ssTot = 0, ssRes = 0;
  for (let i = 0; i < n; i++) {
    ssTot += (obs[i] - mean) ** 2;
    ssRes += (obs[i] - pred[i]) ** 2;
  }
  return ssTot > 0 ? 1 - ssRes / ssTot : NaN;
}
