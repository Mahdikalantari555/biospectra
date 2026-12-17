import {
  N_S2_BANDS,
  PARAM_KEYS,
  S2_BANDS,
  type ParamKey,
  type ParameterConfigMap,
  type ProsailParams,
  type SamplingMethod,
} from "./constants";
import { SeededRNG } from "./prng";
import { simulateS2 } from "./srf";

export interface ActiveParamMeta {
  key: ParamKey;
  mode: "bounded" | "prior";
  min: number;
  max: number;
  initial: number;
  priorMean: number;
  priorStd: number;
}

export interface ParameterSpace {
  active: ActiveParamMeta[];
  baseParams: ProsailParams;
}

export function buildParameterSpace(constraints: ParameterConfigMap): ParameterSpace {
  const active: ActiveParamMeta[] = [];
  const baseParams = {} as ProsailParams;

  for (const key of PARAM_KEYS) {
    const c = constraints[key];
    const min = Math.min(c.min, c.max);
    const max = Math.max(c.min, c.max);
    const clampedVal = Math.max(min, Math.min(max, c.value));
    baseParams[key] = clampedVal;

    if (c.mode !== "fixed" && max - min > 1e-12) {
      active.push({
        key,
        mode: c.mode,
        min,
        max,
        initial: clampedVal,
        priorMean: Math.max(min, Math.min(max, c.priorMean)),
        priorStd: Math.max(1e-6, c.priorStd),
      });
    }
  }

  return { active, baseParams };
}

export function unpackNormalizedVector(
  u: ArrayLike<number>,
  space: ParameterSpace
): ProsailParams {
  const p = { ...space.baseParams };
  for (let i = 0; i < space.active.length; i++) {
    const a = space.active[i];
    const ui = Math.max(0, Math.min(1, u[i]));
    p[a.key] = a.min + ui * (a.max - a.min);
  }
  return p;
}

export function packToNormalizedVector(
  params: ProsailParams,
  space: ParameterSpace
): number[] {
  return space.active.map((a) => {
    const span = a.max - a.min;
    if (span <= 1e-12) return 0.5;
    return Math.max(0, Math.min(1, (params[a.key] - a.min) / span));
  });
}

export interface SampledDatasetRecord {
  id: number;
  params: ProsailParams;
  cleanBands: number[];
  noisyBands: number[];
}

/**
 * Generates parameter samples in normalized [0,1]^D space using Random, Grid, or LHS.
 */
export function sampleNormalizedHypercube(
  dims: number,
  count: number,
  method: SamplingMethod,
  seed: number
): number[][] {
  const rng = new SeededRNG(seed);
  if (dims === 0 || count <= 0) return [];

  if (method === "random") {
    const out: number[][] = [];
    for (let i = 0; i < count; i++) {
      const v = new Array<number>(dims);
      for (let d = 0; d < dims; d++) v[d] = rng.next();
      out.push(v);
    }
    return out;
  }

  if (method === "lhs") {
    const cols: number[][] = [];
    for (let d = 0; d < dims; d++) {
      const col = new Array<number>(count);
      for (let i = 0; i < count; i++) {
        col[i] = (i + rng.next()) / count;
      }
      cols.push(rng.shuffle(col));
    }
    const out: number[][] = [];
    for (let i = 0; i < count; i++) {
      const v = new Array<number>(dims);
      for (let d = 0; d < dims; d++) v[d] = cols[d][i];
      out.push(v);
    }
    return out;
  }

  // Grid sampling: choose levels per dimension to approach requested count
  const levelsPerDim = Math.max(2, Math.floor(Math.pow(count, 1 / dims)));
  const maxTotal = Math.min(count, Math.pow(levelsPerDim, dims));
  const out: number[][] = [];
  const totalGrid = Math.pow(levelsPerDim, dims);

  for (let i = 0; i < maxTotal; i++) {
    // Stride across full Cartesian grid if totalGrid > count
    const idx = totalGrid > maxTotal ? Math.floor((i * totalGrid) / maxTotal) : i;
    let rem = idx;
    const v = new Array<number>(dims);
    for (let d = 0; d < dims; d++) {
      const g = rem % levelsPerDim;
      rem = Math.floor(rem / levelsPerDim);
      v[d] = levelsPerDim === 1 ? 0.5 : g / (levelsPerDim - 1);
    }
    out.push(v);
  }
  return out;
}

/**
 * Generates a full synthetic Sentinel-2 L2A dataset with known ground-truth parameters.
 */
export function generateSyntheticDataset(options: {
  constraints: ParameterConfigMap;
  samplingMethod: SamplingMethod;
  sampleCount: number;
  noiseStd: number;
  noiseMode: "additive" | "mixed";
  seed: number;
}): SampledDatasetRecord[] {
  const space = buildParameterSpace(options.constraints);
  const rng = new SeededRNG(options.seed + 7919);
  const uSamples = sampleNormalizedHypercube(
    space.active.length,
    options.sampleCount,
    options.samplingMethod,
    options.seed
  );

  const bandsBuf = new Float64Array(N_S2_BANDS);
  const records: SampledDatasetRecord[] = [];

  for (let i = 0; i < uSamples.length; i++) {
    const params = unpackNormalizedVector(uSamples[i], space);
    simulateS2(params, bandsBuf);
    const cleanBands = Array.from(bandsBuf, (x) => Number(x.toFixed(6)));
    const noisyBands = cleanBands.map((val, b) => {
      const bandScale = S2_BANDS[b].defaultNoiseStd / 0.006;
      const sigma =
        options.noiseMode === "mixed"
          ? Math.sqrt(
              (options.noiseStd * bandScale) ** 2 + (0.015 * val) ** 2
            )
          : options.noiseStd * bandScale;
      const noisy = val + rng.normal(0, sigma);
      return Number(Math.max(0.0005, Math.min(0.98, noisy)).toFixed(6));
    });
    records.push({
      id: i + 1,
      params,
      cleanBands,
      noisyBands,
    });
  }
  return records;
}

export interface RetrievalMetricSet {
  param: ParamKey;
  mae: number;
  rmse: number;
  bias: number;
  mrePct: number; // Mean Relative Error %
  r2: number;
  successRatePct: number; // % within relative tolerance (default 20%)
  tolerancePct: number;
}

export function computeRetrievalMetrics(
  param: ParamKey,
  truths: number[],
  retrieved: number[],
  tolerancePct = 20
): RetrievalMetricSet {
  const n = Math.min(truths.length, retrieved.length);
  if (n === 0) {
    return {
      param,
      mae: 0,
      rmse: 0,
      bias: 0,
      mrePct: 0,
      r2: 0,
      successRatePct: 0,
      tolerancePct,
    };
  }
  let sumAbs = 0;
  let sumSq = 0;
  let sumBias = 0;
  let sumRel = 0;
  let meanTruth = 0;
  let successCount = 0;

  for (let i = 0; i < n; i++) meanTruth += truths[i];
  meanTruth /= n;

  let ssTot = 0;
  for (let i = 0; i < n; i++) {
    const t = truths[i];
    const r = retrieved[i];
    const err = r - t;
    sumAbs += Math.abs(err);
    sumSq += err * err;
    sumBias += err;
    const rel = Math.abs(err) / Math.max(Math.abs(t), 1e-6);
    sumRel += rel;
    if (rel * 100 <= tolerancePct) successCount++;
    const dt = t - meanTruth;
    ssTot += dt * dt;
  }

  const r2 = ssTot > 1e-12 ? 1 - sumSq / ssTot : 0;

  return {
    param,
    mae: sumAbs / n,
    rmse: Math.sqrt(sumSq / n),
    bias: sumBias / n,
    mrePct: (sumRel / n) * 100,
    r2: Math.max(-1, Math.min(1, r2)),
    successRatePct: (successCount / n) * 100,
    tolerancePct,
  };
}
