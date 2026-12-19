// Sensitivity, identifiability, uncertainty (Jacobian / profile / ensemble / multi-start).
import { forwardBands } from "./srf";
import { jacobianAt, uncertaintyFromJacobian, invert, mulberry32 } from "./inversion";
import { SPEC_MAP, type ConstraintSet, type ParamKey, type ProsailParams } from "./types";

export interface SensitivityResult {
  param: ParamKey;
  label: string;
  unit: string;
  derivatives: number[]; // dR/dparam per band
  normalized: number[];  // normalized sensitivity
  meanAbs: number;
  maxAbs: number;
  bandOfMax: number;
}

export function spectralSensitivity(base: ProsailParams, keys: ParamKey[]): SensitivityResult[] {
  const pred0 = forwardBands(base);
  const results: SensitivityResult[] = [];
  for (const k of keys) {
    const spec = SPEC_MAP[k];
    const h = (spec.max - spec.min) * 0.01;
    const p2 = { ...base, [k]: Math.min(spec.max, base[k] + h) };
    const p1 = { ...base, [k]: Math.max(spec.min, base[k] - h) };
    const b2 = forwardBands(p2);
    const b1 = forwardBands(p1);
    const dh = p2[k] - p1[k] || h;
    const deriv = b2.map((v, i) => (v - b1[i]) / dh);
    // normalized: (dR/R) / (dp/p)
    const norm = deriv.map((d, i) => (d * base[k]) / Math.max(1e-6, pred0[i]));
    const meanAbs = deriv.reduce((s, v) => s + Math.abs(v), 0) / deriv.length;
    let maxAbs = 0, bandOfMax = 0;
    deriv.forEach((v, i) => { if (Math.abs(v) > maxAbs) { maxAbs = Math.abs(v); bandOfMax = i; } });
    results.push({ param: k, label: spec.label, unit: spec.unit, derivatives: deriv, normalized: norm, meanAbs, maxAbs, bandOfMax });
  }
  return results;
}

export interface IdentifiabilityResult {
  free: ParamKey[];
  corr: number[][];
  std: number[];
  condition: number;
  vif: number[];
  identifiable: boolean;
  notes: string[];
}

export function identifiability(base: ProsailParams, free: ParamKey[], rmse: number): IdentifiabilityResult {
  const { J } = jacobianAt(base, free);
  const { std, corr, cond } = uncertaintyFromJacobian(J, rmse);
  const vif = corr.map((row, i) => {
    const r2 = row.reduce((s, v, j) => (j === i ? s : s + v * v), 0);
    return 1 / Math.max(0.05, 1 - Math.min(0.95, r2));
  });
  const notes: string[] = [];
  if (cond > 100) notes.push(`شرطی‌بودن بالا (κ≈${cond.toFixed(1)}) — پارامترها همبسته‌اند`);
  if (cond <= 30) notes.push("ماتریس ژاکوبین خوش‌شرط است");
  free.forEach((k, i) => {
    if (std[i] > (SPEC_MAP[k].max - SPEC_MAP[k].min) * 0.35) notes.push(`${k}: عدم‌قطعیت بزرگ (${std[i].toFixed(4)} ${SPEC_MAP[k].unit})`);
  });
  // check strong correlations
  for (let a = 0; a < free.length; a++) for (let b = a + 1; b < free.length; b++) {
    if (Math.abs(corr[a][b]) > 0.85) notes.push(`همبستگی قوی ${free[a]}–${free[b]}: ${corr[a][b].toFixed(2)}`);
  }
  return { free, corr, std, condition: cond, vif, identifiable: cond < 100, notes };
}

export interface ProfilePoint { value: number; rmse: number }
export function profileLikelihood(
  base: ProsailParams,
  obs: number[],
  key: ParamKey,
  values: number[]
): ProfilePoint[] {
  return values.map((v) => {
    const p = { ...base, [key]: v };
    const pred = forwardBands(p);
    let s = 0;
    for (let i = 0; i < obs.length; i++) s += (pred[i] - obs[i]) ** 2;
    return { value: v, rmse: Math.sqrt(s / obs.length) };
  });
}

export interface EnsembleResult {
  param: ParamKey;
  mean: number;
  std: number;
  p5: number;
  p95: number;
  samples: number[];
}

export function ensembleUncertainty(
  obs: number[],
  base: ProsailParams,
  free: ParamKey[],
  cfg: { algorithm: "nlls"; maxIter: number; seed: number },
  nEnsemble = 12,
  noiseSigma = 0.005
): EnsembleResult[] {
  const rng = mulberry32(cfg.seed);
  const samples: Record<string, number[]> = {};
  free.forEach((k) => { samples[k] = []; });
  for (let e = 0; e < nEnsemble; e++) {
    // perturb obs with noise
    const noisy = obs.map((b) => {
      const u1 = Math.max(1e-9, rng()), u2 = rng();
      const g = Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
      return Math.max(0.001, b + g * noiseSigma);
    });
    const constraints = {} as ConstraintSet;
    for (const k of Object.keys(base) as ParamKey[]) {
      const spec = SPEC_MAP[k];
      constraints[k] = free.includes(k)
        ? { mode: "bounded", min: spec.min, max: spec.max, prior: base[k], priorWeight: 0 }
        : { mode: "fixed", min: spec.min, max: spec.max, prior: base[k], priorWeight: 0 };
    }
    const r = invert(noisy, {
      algorithm: "nlls",
      constraints,
      weighted: false, regularization: 0, maxIter: cfg.maxIter, seed: cfg.seed + e * 131, lutSize: 500,
    });
    free.forEach((k) => samples[k].push(r.params[k]));
  }
  return free.map((k) => {
    const s = samples[k].slice().sort((a, b) => a - b);
    const mean = s.reduce((a, b) => a + b, 0) / s.length;
    const std = Math.sqrt(s.reduce((a, b) => a + (b - mean) ** 2, 0) / s.length);
    return {
      param: k, mean, std,
      p5: s[Math.floor(0.05 * (s.length - 1))],
      p95: s[Math.floor(0.95 * (s.length - 1))],
      samples: s,
    };
  });
}

export function multiStart(
  obs: number[],
  base: ProsailParams,
  free: ParamKey[],
  nStarts: number,
  seed: number
): { params: ProsailParams; rmse: number }[] {
  const rng = mulberry32(seed);
  const results: { params: ProsailParams; rmse: number }[] = [];
  for (let s = 0; s < nStarts; s++) {
    const start = { ...base };
    for (const k of free) {
      const spec = SPEC_MAP[k];
      start[k] = spec.min + rng() * (spec.max - spec.min);
    }
    const constraints = {} as ConstraintSet;
    for (const k of Object.keys(base) as ParamKey[]) {
      const spec = SPEC_MAP[k];
      constraints[k] = free.includes(k)
        ? { mode: "bounded", min: spec.min, max: spec.max, prior: start[k], priorWeight: 0 }
        : { mode: "fixed", min: spec.min, max: spec.max, prior: base[k], priorWeight: 0 };
    }
    const r = invert(obs, {
      algorithm: "nlls",
      constraints,
      weighted: false, regularization: 0, maxIter: 200, seed: seed + s * 17, lutSize: 500,
    });
    results.push({ params: r.params, rmse: r.rmse });
  }
  return results.sort((a, b) => a.rmse - b.rmse);
}
