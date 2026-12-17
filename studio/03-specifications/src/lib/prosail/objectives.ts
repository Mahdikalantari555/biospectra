import {
  N_S2_BANDS,
  S2_BANDS,
  type ObjectiveType,
  type ProsailParams,
} from "./constants";
import { type ParameterSpace, unpackNormalizedVector } from "./sampling";
import { simulateS2 } from "./srf";

export interface ObjectiveOptions {
  objective: ObjectiveType;
  observedBands: number[];
  bandMask?: boolean[]; // length 10, true = active
  bandSigmas?: number[]; // length 10 noise std for WLS / regularized
  regWeight?: number; // multiplier on prior regularization term
}

export interface ResidualEval {
  cost: number; // scalar objective value to minimize
  rmse: number; // pure unweighted spectral RMSE over active bands
  mae: number;
  residuals: number[]; // unweighted (pred - obs) for active bands
  weightedResiduals: number[]; // used for LM/Jacobian
  predictedBands: number[];
}

const simScratch = new Float64Array(N_S2_BANDS);

export function evaluateObjectiveFromParams(
  params: ProsailParams,
  space: ParameterSpace,
  opts: ObjectiveOptions
): ResidualEval {
  simulateS2(params, simScratch);
  const predictedBands = Array.from(simScratch);

  const mask = opts.bandMask ?? S2_BANDS.map(() => true);
  const sigmas = opts.bandSigmas ?? S2_BANDS.map((b) => b.defaultNoiseStd);
  const regWeight = opts.regWeight ?? 1.0;

  let sumSq = 0;
  let sumAbs = 0;
  let sumWsq = 0;
  let activeBands = 0;

  const residuals: number[] = [];
  const weightedResiduals: number[] = [];

  for (let b = 0; b < N_S2_BANDS; b++) {
    if (!mask[b]) {
      residuals.push(0);
      continue;
    }
    const r = predictedBands[b] - opts.observedBands[b];
    residuals.push(r);
    sumSq += r * r;
    sumAbs += Math.abs(r);
    activeBands++;

    if (opts.objective === "rmse") {
      weightedResiduals.push(r);
      sumWsq += r * r;
    } else {
      const w = 1 / Math.max(sigmas[b], 1e-4);
      const wr = r * w;
      weightedResiduals.push(wr);
      sumWsq += wr * wr;
    }
  }

  // Prior / Regularization penalty for Prior-constrained parameters
  if (opts.objective === "regularized" || space.active.some((a) => a.mode === "prior")) {
    const usePrior = opts.objective === "regularized" || regWeight > 0;
    if (usePrior) {
      for (const a of space.active) {
        if (a.mode === "prior") {
          const z =
            ((params[a.key] - a.priorMean) / Math.max(a.priorStd, 1e-6)) *
            Math.sqrt(Math.max(0.05, regWeight));
          weightedResiduals.push(opts.objective === "rmse" ? z * 0.008 : z);
          sumWsq += opts.objective === "rmse" ? (z * 0.008) ** 2 : z * z;
        }
      }
    }
  }

  const rmse = activeBands > 0 ? Math.sqrt(sumSq / activeBands) : 0;
  const mae = activeBands > 0 ? sumAbs / activeBands : 0;
  const cost =
    opts.objective === "rmse"
      ? rmse
      : Math.sqrt(sumWsq / Math.max(1, activeBands));

  return {
    cost,
    rmse,
    mae,
    residuals,
    weightedResiduals,
    predictedBands,
  };
}

export function evaluateObjectiveFromU(
  u: ArrayLike<number>,
  space: ParameterSpace,
  opts: ObjectiveOptions
): ResidualEval {
  const params = unpackNormalizedVector(u, space);
  return evaluateObjectiveFromParams(params, space, opts);
}
