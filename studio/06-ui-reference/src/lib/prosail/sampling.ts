// Sampling strategies: Random, Grid, Latin Hypercube + noise + metrics.
import { forwardBands } from "./srf";
import { mulberry32 } from "./inversion";
import type { ParamKey, ProsailParams } from "./types";

export type SamplingMethod = "random" | "grid" | "lhs";

export function sampleParams(
  free: ParamKey[],
  ranges: Record<string, { min: number; max: number }>,
  base: ProsailParams,
  n: number,
  method: SamplingMethod,
  seed: number
): ProsailParams[] {
  const rng = mulberry32(seed);
  const out: ProsailParams[] = [];
  if (method === "grid") {
    // grid over free params (cap total)
    const per = Math.max(2, Math.floor(Math.pow(n, 1 / Math.max(1, free.length))));
    const axes: number[][] = free.map((k) => {
      const { min, max } = ranges[k];
      const arr: number[] = [];
      for (let i = 0; i < per; i++) arr.push(min + (i / (per - 1)) * (max - min));
      return arr;
    });
    const combos: number[][] = [[]];
    for (const ax of axes) {
      const next: number[][] = [];
      for (const c of combos) for (const v of ax) next.push([...c, v]);
      combos.splice(0, combos.length, ...next);
      if (combos.length > n * 2) break;
    }
    for (const c of combos.slice(0, n)) {
      const p = { ...base };
      free.forEach((k, j) => { p[k] = c[j]; });
      out.push(p);
    }
    return out;
  }
  if (method === "lhs") {
    // LHS per dimension
    const cols: number[][] = free.map((k) => {
      const { min, max } = ranges[k];
      const perm = Array.from({ length: n }, (_, i) => i);
      for (let i = n - 1; i > 0; i--) {
        const j = Math.floor(rng() * (i + 1));
        [perm[i], perm[j]] = [perm[j], perm[i]];
      }
      return perm.map((idx) => min + ((idx + rng()) / n) * (max - min));
    });
    for (let i = 0; i < n; i++) {
      const p = { ...base };
      free.forEach((k, j) => { p[k] = cols[j][i]; });
      out.push(p);
    }
    return out;
  }
  // random
  for (let i = 0; i < n; i++) {
    const p = { ...base };
    for (const k of free) {
      const { min, max } = ranges[k];
      p[k] = min + rng() * (max - min);
    }
    out.push(p);
  }
  return out;
}

export function addNoise(bands: number[], sigma: number, seed: number): number[] {
  const rng = mulberry32(seed);
  return bands.map((b) => {
    // gaussian via Box-Muller
    const u1 = Math.max(1e-9, rng()), u2 = rng();
    const g = Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
    return Math.max(0.001, b + g * sigma);
  });
}

export interface MetricSet { mae: number; rmse: number; bias: number; relErr: number; successRate: number }

export function computeMetrics(trueVals: number[], estVals: number[], tolRel = 0.2): MetricSet {
  const n = trueVals.length;
  if (n === 0) return { mae: 0, rmse: 0, bias: 0, relErr: 0, successRate: 0 };
  let mae = 0, se = 0, bias = 0, rel = 0, succ = 0;
  for (let i = 0; i < n; i++) {
    const e = estVals[i] - trueVals[i];
    mae += Math.abs(e); se += e * e; bias += e;
    rel += Math.abs(e) / Math.max(1e-9, Math.abs(trueVals[i]));
    if (Math.abs(e) / Math.max(1e-9, Math.abs(trueVals[i])) <= tolRel) succ++;
  }
  return { mae: mae / n, rmse: Math.sqrt(se / n), bias: bias / n, relErr: rel / n, successRate: succ / n };
}

export function generateSynthetic(
  paramsList: ProsailParams[],
  noiseSigma: number,
  seed: number
): { truth: ProsailParams[]; bands: number[][]; noisy: number[][] } {
  const bands = paramsList.map((p) => forwardBands(p));
  const noisy = bands.map((b, i) => addNoise(b, noiseSigma, seed + i * 7919));
  return { truth: paramsList, bands, noisy };
}
