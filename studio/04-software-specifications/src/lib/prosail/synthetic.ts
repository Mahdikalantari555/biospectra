// Synthetic Lab engine: sampling, noise, repeated inversion, evaluation metrics.
import { ForwardModel } from "./model";
import { DEFAULT_SETTINGS, Algorithm, InvSettings, invert } from "./inversion";
import { PARAM_KEYS, ParamConfigSet, ParamKey, SPEC, physicalConfig } from "./params";
import { SrfSet } from "./srf";
import { Rng, checksum, mean, std } from "./util";

export type Sampling = "random" | "grid" | "lhs";

export interface SyntheticConfig {
  cfg: ParamConfigSet;
  n: number;
  sampling: Sampling;
  seed: number;
  noise: { abs: number; rel: number };
  algorithms: Algorithm[];
  settings: Partial<InvSettings>;
  retrievalBounds: "same" | "physical";
  successTol: number; // fraction of the sampled range
  step: number;
}

export function defaultSyntheticConfig(cfg: ParamConfigSet): SyntheticConfig {
  return {
    cfg,
    n: 60,
    sampling: "lhs",
    seed: 42,
    noise: { abs: 0.005, rel: 0.02 },
    algorithms: ["nls", "hybrid"],
    settings: {},
    retrievalBounds: "same",
    successTol: 0.1,
    step: 5,
  };
}

// inverse normal CDF (Acklam)
export function normPpf(p: number): number {
  const a = [-3.969683028665376e1, 2.209460984245205e2, -2.759285104469687e2, 1.38357751867269e2, -3.066479806614716e1, 2.506628277459239];
  const b = [-5.447609879822406e1, 1.615858368580409e2, -1.556989798598866e2, 6.680131188771972e1, -1.328068155288572e1];
  const c = [-7.784894002430293e-3, -3.223964580411365e-1, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783];
  const d = [7.784695709041462e-3, 3.224671290700398e-1, 2.445134137142996, 3.754408661907416];
  p = Math.min(1 - 1e-9, Math.max(1e-9, p));
  if (p < 0.02425) {
    const q = Math.sqrt(-2 * Math.log(p));
    return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
  }
  if (p > 1 - 0.02425) {
    const q = Math.sqrt(-2 * Math.log(1 - p));
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
  }
  const q = p - 0.5;
  const r = q * q;
  return ((((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q) / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
}

/** Sample full parameter vectors. Free params: bounded→uniform, prior→truncated normal. */
export function sampleTruth(cfg: ParamConfigSet, n: number, method: Sampling, seed: number): { vectors: Float64Array[]; freeKeys: ParamKey[] } {
  const rng = new Rng(seed);
  const freeKeys = PARAM_KEYS.filter((k) => cfg[k].mode !== "fixed" && cfg[k].max - cfg[k].min > 1e-12);
  const d = freeKeys.length;
  let U: number[][] = [];
  if (method === "random") {
    U = Array.from({ length: n }, () => Array.from({ length: d }, () => rng.next()));
  } else if (method === "lhs") {
    const perms = Array.from({ length: d }, () => rng.shuffle(Array.from({ length: n }, (_, i) => i)));
    U = Array.from({ length: n }, (_, i) => Array.from({ length: d }, (_, j) => (perms[j][i] + rng.next()) / n));
  } else {
    const m = Math.max(2, Math.ceil(Math.pow(n, 1 / Math.max(d, 1))));
    const all: number[][] = [];
    const idx = new Array(d).fill(0);
    const total = Math.pow(m, d);
    for (let c = 0; c < total; c++) {
      let t = c;
      for (let j = 0; j < d; j++) {
        idx[j] = t % m;
        t = Math.floor(t / m);
      }
      all.push(idx.map((i) => i / (m - 1)));
    }
    rng.shuffle(all);
    U = all.slice(0, n);
  }
  const vectors = U.map((row) => {
    const v = Float64Array.from(PARAM_KEYS.map((k) => cfg[k].value));
    freeKeys.forEach((k, j) => {
      const c = cfg[k];
      const lo = Math.max(c.min, SPEC[k].min);
      const hi = Math.min(c.max, SPEC[k].max);
      let x: number;
      if (c.mode === "prior") x = Math.min(hi, Math.max(lo, c.priorMean + c.priorSd * normPpf(Math.min(0.999, Math.max(0.001, row[j])))));
      else x = lo + row[j] * (hi - lo);
      v[PARAM_KEYS.indexOf(k)] = x;
    });
    return v;
  });
  return { vectors, freeKeys };
}

export function addNoise(clean: ArrayLike<number>, noise: { abs: number; rel: number }, rng: Rng): Float64Array {
  const out = new Float64Array(clean.length);
  for (let i = 0; i < clean.length; i++) out[i] = Math.max(1e-4, clean[i] * (1 + noise.rel * rng.normal()) + noise.abs * rng.normal());
  return out;
}

export interface ParamMetrics {
  key: ParamKey;
  mae: number;
  rmse: number;
  bias: number;
  relErrPct: number;
  r2: number;
  successRate: number;
  n: number;
}

export function computeMetrics(key: ParamKey, truth: number[], est: number[], range: number, tol: number): ParamMetrics {
  const n = truth.length;
  let mae = 0;
  let se = 0;
  let bias = 0;
  let rel = 0;
  let ok = 0;
  for (let i = 0; i < n; i++) {
    const e = est[i] - truth[i];
    mae += Math.abs(e);
    se += e * e;
    bias += e;
    rel += Math.abs(e) / Math.max(Math.abs(truth[i]), 1e-12);
    if (Math.abs(e) <= tol * range) ok++;
  }
  const mt = mean(truth);
  let sst = 0;
  for (const t of truth) sst += (t - mt) ** 2;
  return { key, mae: mae / n, rmse: Math.sqrt(se / n), bias: bias / n, relErrPct: (100 * rel) / n, r2: sst > 0 ? 1 - se / sst : NaN, successRate: ok / n, n };
}

export interface SyntheticState {
  done: number;
  est: Record<string, number[][]>;
  rmse: Record<string, number[]>;
  cost: Record<string, number[]>;
  timeMs: Record<string, number>;
  nEval: Record<string, number>;
  examples: { truth: number[]; obs: number[]; fit: Record<string, number[]> }[];
}

export function emptyState(algos: Algorithm[]): SyntheticState {
  const mk = <T,>(f: () => T) => Object.fromEntries(algos.map((a) => [a, f()]));
  return { done: 0, est: mk(() => []), rmse: mk(() => []), cost: mk(() => []), timeMs: mk(() => 0), nEval: mk(() => 0), examples: [] };
}

export interface SyntheticResult {
  config: SyntheticConfig;
  freeKeys: ParamKey[];
  truth: number[][];
  bandIds: string[];
  perAlgo: Record<
    string,
    {
      est: number[][];
      rmseSpectral: number[];
      metrics: ParamMetrics[];
      timeMs: number;
      meanMsPerSample: number;
      meanEval: number;
      meanSpectralRmse: number;
    }
  >;
  examples: SyntheticState["examples"];
  checksum: string;
}

export interface RunHooks {
  onProgress?: (done: number, total: number) => void | Promise<void>;
  shouldCancel?: () => boolean | Promise<boolean>;
  checkpoint?: (state: SyntheticState) => void | Promise<void>;
  yieldFn?: () => Promise<void>;
}

export function buildSyntheticProblem(sc: SyntheticConfig, srf?: SrfSet) {
  const model = new ForwardModel({ srf, step: sc.step });
  const { vectors, freeKeys } = sampleTruth(sc.cfg, sc.n, sc.sampling, sc.seed);
  const retrCfg = sc.retrievalBounds === "physical" ? physicalConfig(sc.cfg) : sc.cfg;
  return { model, vectors, freeKeys, retrCfg };
}

export async function runSynthetic(sc: SyntheticConfig, srf: SrfSet | undefined, hooks: RunHooks = {}, resume?: SyntheticState): Promise<{ result?: SyntheticResult; cancelled: boolean; state: SyntheticState }> {
  const { model, vectors, freeKeys, retrCfg } = buildSyntheticProblem(sc, srf);
  const state = resume ?? emptyState(sc.algorithms);
  const total = vectors.length;
  let lastYield = Date.now();
  for (let i = state.done; i < total; i++) {
    if (hooks.shouldCancel && (await hooks.shouldCancel())) return { cancelled: true, state };
    const clean = model.bands(vectors[i]);
    const obs = addNoise(clean, sc.noise, new Rng(sc.seed * 31 + i * 17 + 5));
    const fits: Record<string, number[]> = {};
    for (const a of sc.algorithms) {
      const settings: InvSettings = { ...DEFAULT_SETTINGS, ...sc.settings, algorithm: a, noiseAbs: Math.max(sc.noise.abs, 1e-4), noiseRel: sc.noise.rel, seed: sc.seed };
      const r = invert(model, retrCfg, obs, settings, { seedOffset: i });
      state.est[a].push(freeKeys.map((k) => r.params[k]));
      state.rmse[a].push(r.rmse);
      state.cost[a].push(r.cost);
      state.timeMs[a] += r.timeMs;
      state.nEval[a] += r.nEval;
      fits[a] = r.modelBands;
    }
    if (state.examples.length < 4) state.examples.push({ truth: Array.from(vectors[i]), obs: Array.from(obs), fit: fits });
    state.done = i + 1;
    if (Date.now() - lastYield > 40) {
      lastYield = Date.now();
      await (hooks.yieldFn ?? (() => new Promise<void>((r) => setImmediate(r))))();
      await hooks.onProgress?.(state.done, total);
    }
    if (hooks.checkpoint && state.done % 10 === 0) await hooks.checkpoint(state);
  }
  await hooks.onProgress?.(total, total);
  const truth = vectors.map((v) => freeKeys.map((k) => v[PARAM_KEYS.indexOf(k)]));
  const perAlgo: SyntheticResult["perAlgo"] = {};
  const allNums: number[] = [];
  for (const a of sc.algorithms) {
    const metrics = freeKeys.map((k, j) => {
      const c = sc.cfg[k];
      const range = Math.max(Math.min(c.max, SPEC[k].max) - Math.max(c.min, SPEC[k].min), 1e-12);
      return computeMetrics(k, truth.map((t) => t[j]), state.est[a].map((e) => e[j]), range, sc.successTol);
    });
    perAlgo[a] = {
      est: state.est[a],
      rmseSpectral: state.rmse[a],
      metrics,
      timeMs: state.timeMs[a],
      meanMsPerSample: state.timeMs[a] / total,
      meanEval: state.nEval[a] / total,
      meanSpectralRmse: mean(state.rmse[a]),
    };
    for (const e of state.est[a]) allNums.push(...e);
  }
  const result: SyntheticResult = {
    config: sc,
    freeKeys,
    truth,
    bandIds: model.srf.bands.map((b) => b.id),
    perAlgo,
    examples: state.examples,
    checksum: checksum(allNums, 5),
  };
  void std;
  return { result, cancelled: false, state };
}
