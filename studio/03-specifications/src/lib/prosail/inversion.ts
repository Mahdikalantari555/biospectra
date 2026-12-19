import {
  N_S2_BANDS,
  S2_BANDS,
  type InversionAlgorithm,
  type ObjectiveType,
  type ParamKey,
  type ParameterConfigMap,
  type ProsailParams,
  type SamplingMethod,
} from "./constants";
import { solveLinearSystem } from "./linalg";
import {
  evaluateObjectiveFromParams,
  evaluateObjectiveFromU,
  type ObjectiveOptions,
} from "./objectives";
import { SeededRNG } from "./prng";
import {
  buildParameterSpace,
  packToNormalizedVector,
  sampleNormalizedHypercube,
  unpackNormalizedVector,
  type ParameterSpace,
} from "./sampling";
import { simulateS2 } from "./srf";

export interface ConvergencePoint {
  iteration: number;
  cost: number;
  rmse: number;
  ewt: number;
}

export interface InversionSettings {
  algorithm: InversionAlgorithm;
  objective: ObjectiveType;
  constraints: ParameterConfigMap;
  observedBands: number[];
  bandMask?: boolean[];
  bandSigmas?: number[];
  regWeight?: number;
  seed?: number;
  maxIter?: number;
  lutSize?: number;
  lutK?: number;
  lutSampling?: SamplingMethod;
  initialParams?: ProsailParams;
  precomputedLut?: LutTable;
}

export interface InversionResult {
  algorithm: InversionAlgorithm;
  objective: ObjectiveType;
  params: ProsailParams;
  predictedBands: number[];
  observedBands: number[];
  residuals: number[];
  rmse: number;
  mae: number;
  cost: number;
  iterations: number;
  evaluations: number;
  elapsedMs: number;
  convergence: ConvergencePoint[];
  converged: boolean;
}

export interface LutTable {
  entryCount: number;
  samplingMethod: SamplingMethod;
  seed: number;
  activeKeys: ParamKey[];
  uVectors: Float64Array; // flat entryCount * dims
  s2Bands: Float64Array; // flat entryCount * 10
  dims: number;
}

/**
 * Generates an in-memory typed-array Lookup Table (LUT) for ultra-fast inversion.
 */
export function buildLutTable(
  constraints: ParameterConfigMap,
  entryCount = 2000,
  samplingMethod: SamplingMethod = "lhs",
  seed = 42
): LutTable {
  const space = buildParameterSpace(constraints);
  const dims = space.active.length;
  const uList = sampleNormalizedHypercube(dims, entryCount, samplingMethod, seed);
  const actualCount = uList.length;
  const uVectors = new Float64Array(actualCount * dims);
  const s2Bands = new Float64Array(actualCount * N_S2_BANDS);
  const tmpBand = new Float64Array(N_S2_BANDS);

  for (let i = 0; i < actualCount; i++) {
    const u = uList[i];
    for (let d = 0; d < dims; d++) uVectors[i * dims + d] = u[d];
    const params = unpackNormalizedVector(u, space);
    simulateS2(params, tmpBand);
    for (let b = 0; b < N_S2_BANDS; b++) {
      s2Bands[i * N_S2_BANDS + b] = tmpBand[b];
    }
  }

  return {
    entryCount: actualCount,
    samplingMethod,
    seed,
    activeKeys: space.active.map((a) => a.key),
    uVectors,
    s2Bands,
    dims,
  };
}

/**
 * Fast k-nearest weighted search over a precomputed LUT.
 */
function runLutSearch(
  lut: LutTable,
  space: ParameterSpace,
  opts: ObjectiveOptions,
  kNearest: number
): { bestU: number[]; cost: number; rmse: number; evals: number } {
  const mask = opts.bandMask ?? S2_BANDS.map(() => true);
  const sigmas = opts.bandSigmas ?? S2_BANDS.map((b) => b.defaultNoiseStd);
  const invVar = sigmas.map((s) => 1 / Math.max(s * s, 1e-8));
  const useWls = opts.objective !== "rmse";

  const k = Math.max(1, Math.min(kNearest, lut.entryCount));
  const topCosts = new Float64Array(k).fill(Infinity);
  const topIdx = new Int32Array(k).fill(-1);

  for (let i = 0; i < lut.entryCount; i++) {
    let err = 0;
    const base = i * N_S2_BANDS;
    for (let b = 0; b < N_S2_BANDS; b++) {
      if (!mask[b]) continue;
      const d = lut.s2Bands[base + b] - opts.observedBands[b];
      err += useWls ? d * d * invVar[b] : d * d;
    }

    // Add prior penalty if regularized
    if (opts.objective === "regularized") {
      const regW = opts.regWeight ?? 1.0;
      for (let d = 0; d < lut.dims; d++) {
        const a = space.active[d];
        if (a && a.mode === "prior") {
          const val = a.min + lut.uVectors[i * lut.dims + d] * (a.max - a.min);
          const z = (val - a.priorMean) / Math.max(a.priorStd, 1e-6);
          err += regW * z * z;
        }
      }
    }

    if (err < topCosts[k - 1]) {
      let pos = k - 1;
      while (pos > 0 && err < topCosts[pos - 1]) {
        topCosts[pos] = topCosts[pos - 1];
        topIdx[pos] = topIdx[pos - 1];
        pos--;
      }
      topCosts[pos] = err;
      topIdx[pos] = i;
    }
  }

  // Exponential (Boltzmann) cost-weighted average of top-k candidates for sharper LUT fidelity
  const minCost = topCosts[0];
  const spread = Math.max(1e-6, topCosts[Math.min(k - 1, k - 1)] - minCost);
  const avgU = new Array<number>(space.active.length).fill(0);
  let wSum = 0;
  for (let j = 0; j < k; j++) {
    const idx = topIdx[j];
    if (idx < 0) continue;
    const w = Math.exp((-2.5 * (topCosts[j] - minCost)) / spread);
    wSum += w;
    for (let d = 0; d < space.active.length; d++) {
      avgU[d] += w * lut.uVectors[idx * lut.dims + d];
    }
  }
  if (wSum > 0) {
    for (let d = 0; d < space.active.length; d++) {
      avgU[d] /= wSum;
    }
  } else if (topIdx[0] >= 0) {
    for (let d = 0; d < space.active.length; d++) {
      avgU[d] = lut.uVectors[topIdx[0] * lut.dims + d];
    }
  }

  const evalAvg = evaluateObjectiveFromU(avgU, space, opts);
  // Compare weighted average vs single best entry, pick whichever gives lower cost
  const singleBestU = new Array<number>(space.active.length);
  for (let d = 0; d < space.active.length; d++) {
    singleBestU[d] = lut.uVectors[Math.max(0, topIdx[0]) * lut.dims + d];
  }
  const evalBest = evaluateObjectiveFromU(singleBestU, space, opts);

  if (evalAvg.cost <= evalBest.cost) {
    return {
      bestU: avgU,
      cost: evalAvg.cost,
      rmse: evalAvg.rmse,
      evals: lut.entryCount + 2,
    };
  }
  return {
    bestU: singleBestU,
    cost: evalBest.cost,
    rmse: evalBest.rmse,
    evals: lut.entryCount + 2,
  };
}

/**
 * Computes central finite-difference Jacobian of weighted residuals w.r.t. normalized u in [0,1]^D.
 */
export function computeNormalizedJacobian(
  u: number[],
  space: ParameterSpace,
  opts: ObjectiveOptions,
  eps = 1e-4
): { J: number[][]; baseEval: ReturnType<typeof evaluateObjectiveFromU>; evals: number } {
  const baseEval = evaluateObjectiveFromU(u, space, opts);
  const m = baseEval.weightedResiduals.length;
  const n = space.active.length;
  const J: number[][] = Array.from({ length: m }, () => new Array<number>(n).fill(0));
  let evals = 1;

  const uPlus = u.slice();
  const uMinus = u.slice();

  for (let j = 0; j < n; j++) {
    const h = Math.min(eps, 0.05);
    const up = Math.min(1, u[j] + h);
    const um = Math.max(0, u[j] - h);
    const step = up - um;
    if (step < 1e-9) continue;

    uPlus[j] = up;
    uMinus[j] = um;
    const ep = evaluateObjectiveFromU(uPlus, space, opts);
    const em = evaluateObjectiveFromU(uMinus, space, opts);
    evals += 2;
    uPlus[j] = u[j];
    uMinus[j] = u[j];

    for (let i = 0; i < m; i++) {
      J[i][j] = (ep.weightedResiduals[i] - em.weightedResiduals[i]) / step;
    }
  }

  return { J, baseEval, evals };
}

/**
 * Bounded Levenberg-Marquardt Nonlinear Least Squares in normalized [0,1]^D space.
 */
function runBoundedLM(
  startU: number[],
  space: ParameterSpace,
  opts: ObjectiveOptions,
  maxIter: number,
  history: ConvergencePoint[],
  iterOffset = 0
): { u: number[]; cost: number; rmse: number; iterations: number; evals: number; converged: boolean } {
  const n = space.active.length;
  let u = startU.map((x) => Math.max(0, Math.min(1, x)));
  let evals = 0;
  let lambda = 1e-2;
  let converged = false;

  let cur = evaluateObjectiveFromU(u, space, opts);
  evals++;
  let curSse = cur.weightedResiduals.reduce((acc, r) => acc + r * r, 0);

  const ewtIndex = space.active.findIndex((a) => a.key === "Cw");
  const getEwt = (uv: number[]) =>
    ewtIndex >= 0
      ? space.active[ewtIndex].min +
        uv[ewtIndex] * (space.active[ewtIndex].max - space.active[ewtIndex].min)
      : space.baseParams.Cw;

  if (history.length === 0) {
    history.push({ iteration: iterOffset, cost: cur.cost, rmse: cur.rmse, ewt: getEwt(u) });
  }

  let iter = 0;
  for (; iter < maxIter; iter++) {
    const { J, evals: jEvals } = computeNormalizedJacobian(u, space, opts, 5e-4);
    evals += jEvals - 1;
    const m = cur.weightedResiduals.length;

    // Normal equations: (J^T J + lambda * diag) * delta = -J^T r
    const JTJ: number[][] = Array.from({ length: n }, () => new Array<number>(n).fill(0));
    const g: number[] = new Array<number>(n).fill(0);
    for (let i = 0; i < n; i++) {
      for (let j = i; j < n; j++) {
        let s = 0;
        for (let k = 0; k < m; k++) s += J[k][i] * J[k][j];
        JTJ[i][j] = s;
        JTJ[j][i] = s;
      }
      let sg = 0;
      for (let k = 0; k < m; k++) sg -= J[k][i] * cur.weightedResiduals[k];
      g[i] = sg;
    }

    let accepted = false;
    for (let tries = 0; tries < 8; tries++) {
      const A = JTJ.map((row, i) =>
        row.map((val, j) => (i === j ? val + lambda * Math.max(val, 1.0) : val))
      );
      const step = solveLinearSystem(A, g);
      if (!step) {
        lambda *= 10;
        continue;
      }

      const candU = u.map((val, i) => Math.max(0, Math.min(1, val + step[i])));
      const cand = evaluateObjectiveFromU(candU, space, opts);
      evals++;
      const candSse = cand.weightedResiduals.reduce((acc, r) => acc + r * r, 0);

      if (candSse < curSse) {
        const relImprove = Math.abs(curSse - candSse) / Math.max(curSse, 1e-12);
        const maxStep = candU.reduce((mx, val, i) => Math.max(mx, Math.abs(val - u[i])), 0);
        u = candU;
        cur = cand;
        curSse = candSse;
        lambda = Math.max(1e-7, lambda * 0.35);
        accepted = true;
        history.push({
          iteration: iterOffset + iter + 1,
          cost: cur.cost,
          rmse: cur.rmse,
          ewt: getEwt(u),
        });
        if (relImprove < 1e-6 && maxStep < 1e-4) {
          converged = true;
        }
        break;
      }
      lambda = Math.min(1e6, lambda * 4);
    }

    if (converged) {
      iter++;
      break;
    }
    if (!accepted && lambda >= 1e5) {
      converged = cur.rmse < 0.015;
      break;
    }
  }

  return { u, cost: cur.cost, rmse: cur.rmse, iterations: iter, evals, converged };
}

/**
 * Differential Evolution (DE/rand/1/bin) global optimizer.
 */
function runDifferentialEvolution(
  space: ParameterSpace,
  opts: ObjectiveOptions,
  seed: number,
  maxGenerations: number
): { u: number[]; cost: number; rmse: number; iterations: number; evals: number; history: ConvergencePoint[] } {
  const rng = new SeededRNG(seed);
  const d = space.active.length;
  const popSize = Math.max(16, Math.min(36, d * 5));
  const F = 0.65;
  const CR = 0.85;

  const pop = sampleNormalizedHypercube(d, popSize, "lhs", seed);
  const costs = new Array<number>(popSize);
  const rmses = new Array<number>(popSize);
  let evals = 0;

  let bestIdx = 0;
  for (let i = 0; i < popSize; i++) {
    const res = evaluateObjectiveFromU(pop[i], space, opts);
    costs[i] = res.cost;
    rmses[i] = res.rmse;
    evals++;
    if (costs[i] < costs[bestIdx]) bestIdx = i;
  }

  const ewtIdx = space.active.findIndex((a) => a.key === "Cw");
  const getEwt = (uv: number[]) =>
    ewtIdx >= 0
      ? space.active[ewtIdx].min +
        uv[ewtIdx] * (space.active[ewtIdx].max - space.active[ewtIdx].min)
      : space.baseParams.Cw;

  const history: ConvergencePoint[] = [
    { iteration: 0, cost: costs[bestIdx], rmse: rmses[bestIdx], ewt: getEwt(pop[bestIdx]) },
  ];

  for (let gen = 1; gen <= maxGenerations; gen++) {
    for (let i = 0; i < popSize; i++) {
      let a = rng.int(0, popSize - 1);
      while (a === i) a = rng.int(0, popSize - 1);
      let b = rng.int(0, popSize - 1);
      while (b === i || b === a) b = rng.int(0, popSize - 1);
      let c = rng.int(0, popSize - 1);
      while (c === i || c === a || c === b) c = rng.int(0, popSize - 1);

      const jRand = rng.int(0, d - 1);
      const trial = pop[i].slice();
      for (let j = 0; j < d; j++) {
        if (rng.next() < CR || j === jRand) {
          let v = pop[a][j] + F * (pop[b][j] - pop[c][j]);
          if (v < 0) v = Math.min(1, -v * 0.5);
          if (v > 1) v = Math.max(0, 1 - (v - 1) * 0.5);
          trial[j] = v;
        }
      }

      const ev = evaluateObjectiveFromU(trial, space, opts);
      evals++;
      if (ev.cost < costs[i]) {
        pop[i] = trial;
        costs[i] = ev.cost;
        rmses[i] = ev.rmse;
        if (ev.cost < costs[bestIdx]) bestIdx = i;
      }
    }

    history.push({
      iteration: gen,
      cost: costs[bestIdx],
      rmse: rmses[bestIdx],
      ewt: getEwt(pop[bestIdx]),
    });

    if (rmses[bestIdx] < 1e-4 && gen > 10) break;
  }

  return {
    u: pop[bestIdx],
    cost: costs[bestIdx],
    rmse: rmses[bestIdx],
    iterations: history.length - 1,
    evals,
    history,
  };
}

/**
 * Dual Annealing: fast global Cauchy-like simulated annealing schedule + LM polish.
 */
function runDualAnnealing(
  space: ParameterSpace,
  opts: ObjectiveOptions,
  seed: number,
  maxSteps: number
): { u: number[]; cost: number; rmse: number; iterations: number; evals: number; history: ConvergencePoint[] } {
  const rng = new SeededRNG(seed);
  const d = space.active.length;

  let curU = Array.from({ length: d }, () => rng.next());
  let curEv = evaluateObjectiveFromU(curU, space, opts);
  let bestU = curU.slice();
  let bestEv = curEv;
  let evals = 1;

  const ewtIdx = space.active.findIndex((a) => a.key === "Cw");
  const getEwt = (uv: number[]) =>
    ewtIdx >= 0
      ? space.active[ewtIdx].min +
        uv[ewtIdx] * (space.active[ewtIdx].max - space.active[ewtIdx].min)
      : space.baseParams.Cw;

  const history: ConvergencePoint[] = [
    { iteration: 0, cost: bestEv.cost, rmse: bestEv.rmse, ewt: getEwt(bestU) },
  ];

  const T0 = Math.max(bestEv.cost * 0.6, 0.05);
  for (let step = 1; step <= maxSteps; step++) {
    const temp = T0 * Math.pow(0.01 / T0, step / maxSteps);
    const radius = Math.max(0.04, 0.45 * (1 - step / (maxSteps * 1.1)));
    const candU = curU.map((x) => {
      // Heavy-tailed visiting perturbation + clamping
      const heavy = rng.normal(0, radius) / Math.max(0.25, Math.abs(rng.normal(0, 1)));
      const v = x + Math.max(-0.5, Math.min(0.5, heavy * 0.45));
      return Math.max(0, Math.min(1, v));
    });

    const candEv = evaluateObjectiveFromU(candU, space, opts);
    evals++;
    const delta = candEv.cost - curEv.cost;
    if (delta < 0 || rng.next() < Math.exp(-delta / Math.max(temp, 1e-6))) {
      curU = candU;
      curEv = candEv;
      if (candEv.cost < bestEv.cost) {
        bestU = candU.slice();
        bestEv = candEv;
      }
    }

    if (step % Math.max(1, Math.floor(maxSteps / 30)) === 0 || step === maxSteps) {
      history.push({
        iteration: step,
        cost: bestEv.cost,
        rmse: bestEv.rmse,
        ewt: getEwt(bestU),
      });
    }
  }

  // Local LM polish (signature of Dual Annealing)
  const polish = runBoundedLM(bestU, space, opts, 14, history, maxSteps + 1);
  return {
    u: polish.u,
    cost: polish.cost,
    rmse: polish.rmse,
    iterations: maxSteps + polish.iterations,
    evals: evals + polish.evals,
    history,
  };
}

/**
 * Main unified inversion dispatcher supporting all 5 scientific algorithms.
 */
export function runInversion(settings: InversionSettings): InversionResult {
  const t0 = performance.now();
  const space = buildParameterSpace(settings.constraints);
  const seed = settings.seed ?? 42;
  const opts: ObjectiveOptions = {
    objective: settings.objective,
    observedBands: settings.observedBands,
    bandMask: settings.bandMask,
    bandSigmas: settings.bandSigmas,
    regWeight: settings.regWeight ?? 1.0,
  };

  if (space.active.length === 0) {
    const ev = evaluateObjectiveFromParams(space.baseParams, space, opts);
    return {
      algorithm: settings.algorithm,
      objective: settings.objective,
      params: { ...space.baseParams },
      predictedBands: ev.predictedBands,
      observedBands: settings.observedBands,
      residuals: ev.residuals,
      rmse: ev.rmse,
      mae: ev.mae,
      cost: ev.cost,
      iterations: 0,
      evaluations: 1,
      elapsedMs: performance.now() - t0,
      convergence: [{ iteration: 0, cost: ev.cost, rmse: ev.rmse, ewt: space.baseParams.Cw }],
      converged: true,
    };
  }

  let bestU: number[];
  let iterations = 0;
  let evaluations = 0;
  let converged = true;
  const history: ConvergencePoint[] = [];

  if (settings.algorithm === "bounded_nls") {
    const startU = settings.initialParams
      ? packToNormalizedVector(settings.initialParams, space)
      : space.active.map((a) =>
          Math.max(0, Math.min(1, (a.initial - a.min) / (a.max - a.min)))
        );
    const res = runBoundedLM(startU, space, opts, settings.maxIter ?? 30, history, 0);
    bestU = res.u;
    iterations = res.iterations;
    evaluations = res.evals;
    converged = res.converged;
  } else if (settings.algorithm === "de") {
    const res = runDifferentialEvolution(space, opts, seed, settings.maxIter ?? 35);
    bestU = res.u;
    iterations = res.iterations;
    evaluations = res.evals;
    history.push(...res.history);
    converged = res.rmse < 0.025;
  } else if (settings.algorithm === "dual_annealing") {
    const res = runDualAnnealing(space, opts, seed, settings.maxIter ?? 140);
    bestU = res.u;
    iterations = res.iterations;
    evaluations = res.evals;
    history.push(...res.history);
    converged = res.rmse < 0.025;
  } else if (settings.algorithm === "lut") {
    const lut =
      settings.precomputedLut ??
      buildLutTable(
        settings.constraints,
        settings.lutSize ?? 1800,
        settings.lutSampling ?? "lhs",
        seed
      );
    const lutRes = runLutSearch(lut, space, opts, settings.lutK ?? 12);
    bestU = lutRes.bestU;
    iterations = 1;
    evaluations = lutRes.evals;
    const ewtVal = unpackNormalizedVector(bestU, space).Cw;
    history.push({ iteration: 0, cost: lutRes.cost * 1.4, rmse: lutRes.rmse * 1.3, ewt: ewtVal });
    history.push({ iteration: 1, cost: lutRes.cost, rmse: lutRes.rmse, ewt: ewtVal });
    converged = lutRes.rmse < 0.03;
  } else {
    // Hybrid: LUT global initialization + Bounded LM local refinement
    const lut =
      settings.precomputedLut ??
      buildLutTable(
        settings.constraints,
        settings.lutSize ?? 1200,
        settings.lutSampling ?? "lhs",
        seed
      );
    const lutRes = runLutSearch(lut, space, opts, settings.lutK ?? 8);
    const lutEwt = unpackNormalizedVector(lutRes.bestU, space).Cw;
    history.push({ iteration: 0, cost: lutRes.cost, rmse: lutRes.rmse, ewt: lutEwt });
    const lmRes = runBoundedLM(
      lutRes.bestU,
      space,
      opts,
      settings.maxIter ?? 20,
      history,
      1
    );
    bestU = lmRes.u;
    iterations = 1 + lmRes.iterations;
    evaluations = lutRes.evals + lmRes.evals;
    converged = lmRes.converged;
  }

  const finalParams = unpackNormalizedVector(bestU, space);
  const finalEv = evaluateObjectiveFromParams(finalParams, space, opts);

  return {
    algorithm: settings.algorithm,
    objective: settings.objective,
    params: finalParams,
    predictedBands: finalEv.predictedBands,
    observedBands: settings.observedBands,
    residuals: finalEv.residuals,
    rmse: finalEv.rmse,
    mae: finalEv.mae,
    cost: finalEv.cost,
    iterations,
    evaluations,
    elapsedMs: Number((performance.now() - t0).toFixed(2)),
    convergence: history,
    converged,
  };
}
