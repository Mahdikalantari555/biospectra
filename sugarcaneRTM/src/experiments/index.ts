/**
 * SugarcaneRTM experiment campaign (E1-E8).
 *
 * Maps directly onto the mandatory experiment list of the research design:
 *   E1 reference validation (implementation correctness)
 *   E2 leaf-level recovery
 *   E3 canopy forward simulation across growth stages (realism)
 *   E4 sugarcane structure vs generic PROSAIL assumptions (added value)
 *   E5 row-structure ablation
 *   E6 weed-layer ablation
 *   E7 Sentinel-2 identifiability (sensitivity + profile cost)
 *   E8 EWT / biophysical inversion with uncertainty (Bayesian-style LUT)
 *
 * All synthetic truths are labeled as such (rule #2: simulated data is never
 * presented as ground truth). All seeds are fixed => reproducible.
 */
import { prospectD } from "../model/prospect";
import { simulateSugarcane, SugarcaneRTMParams } from "../model/sugarcaneRTM";
import { computeIndices, RETRIEVAL_BANDS, toS2Bands } from "../model/sentinel2";
import { SunViewGeometry, WeedParams } from "../model/background";
import { buildLUTAsync, invertLUT, lutCosts, costProfile, bandSensitivity, rmse, r2, addNoise, FreeParam, LUT } from "../model/inversion";
import { latinHypercube, mulberry32 } from "../model/random";
import { GROWTH_STAGES, getStage } from "../model/growthStages";
import { runE1, E1Result } from "./referenceValidation";

export const RESULTS_VERSION = 1;

const NOMINAL_GEO: SunViewGeometry = {
  sunZenith: 35, sunAzimuth: 150, viewZenith: 7, viewAzimuth: 90, skyl: 0.15,
};

interface StructureConfig {
  rows: boolean;
  rowSpacing: number;
  rowWidth: number;
  rowAzimuth: number;
  understory: { enabled: boolean; trashCover: number; stalkShare: number };
  weed: { enabled: boolean; LAI: number };
  geo: SunViewGeometry;
  fixed: { N: number; Cm: number; MFIA: number; height: number; hotspot: number; soilBrightness: number; soilMoisture: number; CBrown: number };
}

const NOMINAL_STRUCTURE: StructureConfig = {
  rows: true, rowSpacing: 1.5, rowWidth: 1.05, rowAzimuth: 0,
  understory: { enabled: true, trashCover: 0.35, stalkShare: 0.4 },
  weed: { enabled: false, LAI: 0 },
  geo: NOMINAL_GEO,
  fixed: { N: 1.8, Cm: 0.008, MFIA: 57.3, height: 2.6, hotspot: 0.02, soilBrightness: 1.0, soilMoisture: 0.45, CBrown: 0.02 },
};

const GENERIC_STRUCTURE: StructureConfig = {
  ...NOMINAL_STRUCTURE,
  rows: false,
  understory: { enabled: false, trashCover: 0, stalkShare: 0 },
  weed: { enabled: false, LAI: 0 },
};

const WEED_DEFAULTS = { MFIA: 32, height: 0.35, Cab: 32, Cw: 0.012, Cm: 0.006, CBrown: 0.05 };

/** Model-discrepancy (structural error) term added in quadrature to the
 *  observation noise when weighting LUT posteriors [reflectance units]. */
export const MODEL_SIGMA = 0.011;

/** Public helpers for the interactive inversion page. */
export function makeNominalSim() { return s2Sim(NOMINAL_STRUCTURE); }
export function makeNominalScene(x: Record<string, number>) { return makeScene(x, NOMINAL_STRUCTURE); }
export { effSigma };

function makeScene(x: Record<string, number>, cfg: StructureConfig): SugarcaneRTMParams {
  const Cab = x.Cab;
  const weed: WeedParams = cfg.weed.enabled
    ? { enabled: true, LAI: x.weedLAI ?? cfg.weed.LAI, ...WEED_DEFAULTS }
    : { enabled: false, LAI: 0, ...WEED_DEFAULTS };
  return {
    leaf: {
      N: x.N ?? cfg.fixed.N,
      Cab,
      Car: Math.max(2, 0.2 * Cab),
      CBrown: x.CBrown ?? cfg.fixed.CBrown,
      Cw: x.Cw,
      Cm: x.Cm ?? cfg.fixed.Cm,
      ant: 0,
    },
    canopy: {
      LAI: x.LAI,
      MFIA: x.MFIA ?? cfg.fixed.MFIA,
      height: cfg.fixed.height,
      hotspot: x.hotspot ?? cfg.fixed.hotspot,
    },
    soil: {
      brightness: x.soilBrightness ?? cfg.fixed.soilBrightness,
      moisture: x.soilMoisture ?? cfg.fixed.soilMoisture,
    },
    understory: cfg.understory.enabled
      ? { enabled: true, trashCover: x.trashCover ?? cfg.understory.trashCover, stalkShare: cfg.understory.stalkShare }
      : { enabled: false, trashCover: 0, stalkShare: 0 },
    row: cfg.rows
      ? { enabled: true, spacing: cfg.rowSpacing, canopyWidth: Math.min(cfg.rowWidth, cfg.rowSpacing - 0.1), height: cfg.fixed.height, azimuth: cfg.rowAzimuth }
      : { enabled: false, spacing: cfg.rowSpacing, canopyWidth: cfg.rowWidth, height: cfg.fixed.height, azimuth: cfg.rowAzimuth },
    weed,
    geo: cfg.geo,
  };
}

function sceneBands(p: SugarcaneRTMParams) {
  const sim = simulateSugarcane(p);
  const bands = toS2Bands(sim.sdr);
  const indices = computeIndices(bands);
  return { sim, bands, indices };
}

function spec5(a: Float64Array): number[] {
  const out: number[] = [];
  for (let i = 0; i < a.length; i += 5) out.push(Math.round(a[i] * 1e6) / 1e6);
  return out;
}

// ---------------------------------------------------------------------------
// free-parameter sets
// ---------------------------------------------------------------------------
const fp = (key: string, labelFa: string, unit: string, min: number, max: number): FreeParam =>
  ({ key, labelFa, unit, range: { min, max } });

export const FREE_AWARE: FreeParam[] = [
  fp("LAI", "شاخص سطح برگ", "m²/m²", 0.2, 8),
  fp("MFIA", "زاویه برگ", "°", 22, 80),
  fp("Cab", "کلروفیل", "µg/cm²", 10, 70),
  fp("Cw", "آب برگ (EWT)", "cm", 0.004, 0.03),
  fp("CBrown", "pigment قهوه‌ای", "–", 0, 0.8),
  fp("soilBrightness", "روشنایی خاک", "–", 0.6, 1.6),
];
export const FREE_GENERIC: FreeParam[] = [
  fp("LAI", "شاخص سطح برگ", "m²/m²", 0.2, 8),
  fp("Cab", "کلروفیل", "µg/cm²", 10, 70),
  fp("Cw", "آب برگ (EWT)", "cm", 0.004, 0.03),
  fp("CBrown", "pigment قهوه‌ای", "–", 0, 0.8),
  fp("soilBrightness", "روشنایی خاک", "–", 0.6, 1.6),
];

function s2Sim(cfg: StructureConfig) {
  return (x: Record<string, number>) => toS2Bands(simulateSugarcane(makeScene(x, cfg)).sdr, RETRIEVAL_BANDS);
}

function leafSim(x: Record<string, number>) {
  const r = prospectD({
    N: x.N, Cab: x.Cab, Car: Math.max(2, 0.2 * x.Cab),
    CBrown: x.CBrown, Cw: x.Cw, Cm: x.Cm,
  });
  const o: Record<string, number> = {};
  for (let i = 0; i < 421; i++) o[String(i)] = r.refl[i * 5];
  return o;
}

const LEAF_KEYS = Array.from({ length: 421 }, (_, i) => String(i));

function obsSigma(bands: Record<string, number>, rel = 0.02, abs = 0.003): Float64Array {
  return Float64Array.from(RETRIEVAL_BANDS.map((b) => rel * bands[b] + abs));
}
function obsVector(bands: Record<string, number>): Float64Array {
  return Float64Array.from(RETRIEVAL_BANDS.map((b) => bands[b]));
}
/** Effective sigma for posterior weighting: obs noise (+) model discrepancy. */
function effSigma(sigmaObs: Float64Array): Float64Array {
  return Float64Array.from(sigmaObs.map((s) => Math.sqrt(s * s + MODEL_SIGMA * MODEL_SIGMA)));
}
/** Add band-wise Gaussian noise (deterministic from seed). */
export function gaussianNoisyObs(clean: Float64Array, sigma: Float64Array, seed: number): Float64Array {
  const g = boxMuller(mulberry32(seed));
  const out = new Float64Array(clean.length);
  for (let i = 0; i < clean.length; i++) out[i] = Math.max(0, clean[i] + sigma[i] * g());
  return out;
}

// ---------------------------------------------------------------------------
// Result types
// ---------------------------------------------------------------------------
export interface E2Result {
  nTruth: number; lutSize: number; noise: number;
  perParam: { key: string; labelFa: string; unit: string; rmse: number; r2: number; bias: number; relRmsePct: number }[];
  scatter: { key: string; points: [number, number][] }[];
  meanSpectralRMSE: number;
}
export interface E3Result {
  stages: {
    id: string; nameFa: string; months: string; LAI: number; MFIA: number;
    bands: Record<string, number>; indices: Record<string, number>;
    spectrum5: number[]; diag: { visibleSoil: number; sunlitShare: number; tss: number; too: number };
  }[];
  checks: { ndviRisesToPeak: boolean; nirPeakAtRapidElongation: boolean };
}
export interface E4Result {
  stages: {
    id: string; nameFa: string;
    truth: { LAI: number; Cw: number; Cab: number; CBrown: number };
    generic: { LAI: number; Cw: number; Cab: number; CBrown: number; fitRMSE: number; LAIci: [number, number] };
    aware: { LAI: number; Cw: number; Cab: number; CBrown: number; fitRMSE: number; LAIci: [number, number] };
  }[];
  summary: {
    rmseLAI: { generic: number; aware: number };
    rmseCw: { generic: number; aware: number };
    biasLAI: { generic: number; aware: number };
    improvementPctLAI: number;
    improvementPctCw: number;
    fitImprovementPct: number;
    fitRMSE: { generic: number; aware: number };
  };
}
export interface E5Result {
  sweep: {
    azimuths: number[]; vza: number;
    onB8: number[]; offB8: number[]; onB11: number[]; offB11: number[];
    onNDVI: number[]; offNDVI: number[]; visSoil: number[];
  };
  anisotropyPct: { on: number; off: number };
  inversion: { view: string; truthLAI: number; truthCw: number; genericLAI: number; awareLAI: number; genericBias: number; awareBias: number; genericCw: number; awareCw: number }[];
}
export interface E6Result {
  levels: { weedLAI: number; dB8Pct: number; dB11Pct: number; dNDVI: number; dNDMI: number }[];
  inversion: { weedLAI: number; truthLAI: number; estLAI: number; bias: number; truthCw: number; estCw: number }[];
}
export interface E7Result {
  bands: string[];
  sensParams: { key: string; labelFa: string }[];
  sensMatrix: number[][];
  profiles: { key: string; labelFa: string; unit: string; centers: number[]; costs: number[]; minCost: number; contrast: number; trueValue: number }[];
}
export interface E8Result {
  nTruth: number; lutSize: number; sigmaDesc: string; ess: number;
  perParam: { key: string; labelFa: string; unit: string; rmse: number; r2: number; bias: number; coverage90Pct: number; meanCIWidth: number }[];
  scatter: { key: string; points: [number, number][] }[];
  posterior: { key: string; labelFa: string; unit: string; centers: number[]; counts: number[]; truth: number; median: number; p05: number; p95: number }[];
}

export interface AllResults {
  version: number;
  dateUtc: string;
  lutSizes: { leaf: number; generic: number; canopy: number; e4Aware: number[]; e5: number[] };
  timingMs: number;
  e1: E1Result;
  e2: E2Result;
  e3: E3Result;
  e4: E4Result;
  e5: E5Result;
  e6: E6Result;
  e7: E7Result;
  e8: E8Result;
}

export interface PhaseEvent { id: string; labelFa: string; frac: number }

// ---------------------------------------------------------------------------
// Campaign
// ---------------------------------------------------------------------------
export async function runCampaign(on: (e: PhaseEvent) => void): Promise<AllResults> {
  const T0 = performance.now();
  const emit = (id: string, labelFa: string, frac: number) => on({ id, labelFa, frac });

  // ---- shared LUTs --------------------------------------------------------
  emit("lut-generic", "ساخت LUT پایه ژنریک (PROSAIL-style)…", 0);
  const lutGeneric = await buildLUTAsync(FREE_GENERIC, RETRIEVAL_BANDS as unknown as string[], 2500, 101, s2Sim(GENERIC_STRUCTURE), (d, t) => emit("lut-generic", "ساخت LUT پایه ژنریک…", d / t), 32);

  emit("lut-canopy", "ساخت LUT ساختار نیشکر…", 0);
  const lutCanopy = await buildLUTAsync(FREE_AWARE, RETRIEVAL_BANDS as unknown as string[], 3000, 202, s2Sim(NOMINAL_STRUCTURE), (d, t) => emit("lut-canopy", "ساخت LUT ساختار نیشکر…", d / t), 32);

  emit("lut-leaf", "ساخت LUT سطح برگ…", 0);
  const lutLeaf = await buildLUTAsync(
    [
      fp("N", "ساختار مزوفیل", "–", 1.2, 2.4),
      fp("Cab", "کلروفیل", "µg/cm²", 10, 70),
      fp("Cw", "آب برگ", "cm", 0.004, 0.03),
      fp("Cm", "ماده خشک", "g/cm²", 0.003, 0.015),
      fp("CBrown", "قهوه‌ای", "–", 0, 0.7),
    ],
    LEAF_KEYS, 2500, 303, leafSim, (d, t) => emit("lut-leaf", "ساخت LUT سطح برگ…", d / t), 48,
  );

  // ---- E1 -----------------------------------------------------------------
  emit("e1", "اعتبارسنجی در برابر مرجع Python…", 0.5);
  const e1 = runE1();
  emit("e1", "اعتبارسنجی در برابر مرجع Python…", 1);

  // ---- E2 leaf recovery ---------------------------------------------------
  emit("e2", "بازیابی پارامترهای برگ از طیف کامل…", 0);
  const e2 = await runE2(lutLeaf, emit);

  // ---- E3 growth stages ---------------------------------------------------
  emit("e3", "شبیه‌سازی مراحل رشد…", 0.5);
  const e3 = runE3();
  emit("e3", "شبیه‌سازی مراحل رشد…", 1);

  // ---- E4 structure vs generic ---------------------------------------------
  emit("e4", "آزمون ساختار نیشکر در برابر PROSAIL ژنریک…", 0);
  const e4 = await runE4(lutGeneric, emit);

  // ---- E5 rows -------------------------------------------------------------
  emit("e5", "آزمون فرسایشی هندسه ردیف…", 0);
  const e5 = await runE5(emit);

  // ---- E6 weeds -------------------------------------------------------------
  emit("e6", "آزمون فرسایشی لایه علف هرز…", 0);
  const e6 = runE6(lutCanopy);
  emit("e6", "آزمون فرسایشی لایه علف هرز…", 1);

  // ---- E8 inversion + uncertainty (before E7: shares LUT & reference obs) --
  emit("e8", "وارون‌سازی EWT و عدم‌قطعیت…", 0);
  const e8 = await runE8(lutCanopy, emit);

  // ---- E7 identifiability ----------------------------------------------------
  emit("e7", "تحلیل شناسایی‌پذیری Sentinel-2…", 0);
  const e7 = runE7(lutCanopy);
  emit("e7", "تحلیل شناسایی‌پذیری Sentinel-2…", 1);

  return {
    version: RESULTS_VERSION,
    dateUtc: new Date().toISOString().slice(0, 10),
    lutSizes: { leaf: lutLeaf.X.length, generic: lutGeneric.X.length, canopy: lutCanopy.X.length, e4Aware: e4AwareSizes, e5: e5Sizes },
    timingMs: performance.now() - T0,
    e1, e2, e3, e4, e5, e6, e7, e8,
  };
}

let e4AwareSizes: number[] = [];
let e5Sizes: number[] = [];

// ---------------------------------------------------------------------------
type Emit = (id: string, labelFa: string, frac: number) => void;

async function runE2(lutLeaf: LUT, emit: Emit): Promise<E2Result> {
  const nTruth = 40;
  const rng = mulberry32(7);
  const ranges = lutLeaf.params.map((p) => p.range);
  const units = latinHypercube(nTruth, ranges.length, rng);
  const keys = lutLeaf.params.map((p) => p.key);

  const truths: Record<string, number>[] = [];
  const perParamEst: Record<string, number[]> = {};
  const perParamTruth: Record<string, number[]> = {};
  keys.forEach((k) => { perParamEst[k] = []; perParamTruth[k] = []; });
  let spectralRmseSum = 0;

  for (let t = 0; t < nTruth; t++) {
    const x: Record<string, number> = {};
    keys.forEach((k, j) => (x[k] = ranges[j].min + units[t][j] * (ranges[j].max - ranges[j].min)));
    truths.push(x);
    const clean = leafSim(x);
    const obs = Float64Array.from(LEAF_KEYS.map((k) => clean[k]));
    const noisy = addNoise(obs, 0.002, 1000 + t);
    const sigma = new Float64Array(LEAF_KEYS.length).fill(0.002);
    const inv = invertLUT(lutLeaf, noisy, sigma, { topK: 20 });
    keys.forEach((k) => {
      perParamTruth[k].push(x[k]);
      perParamEst[k].push(inv.bestKMean[k]);
    });
    spectralRmseSum += Math.sqrt(inv.bestCost) * 0.002;
    if (t % 8 === 7) {
      emit("e2", "بازیابی پارامترهای برگ…", (t + 1) / nTruth);
      await new Promise((r) => setTimeout(r, 0));
    }
  }

  const perParam = keys.map((k) => {
    const p = lutLeaf.params.find((q) => q.key === k)!;
    const tt = perParamTruth[k], ee = perParamEst[k];
    const bias = ee.reduce((s, v, i) => s + (v - tt[i]), 0) / tt.length;
    const span = p.range.max - p.range.min;
    return {
      key: k, labelFa: p.labelFa, unit: p.unit,
      rmse: rmse(ee, tt), r2: r2(tt, ee), bias,
      relRmsePct: (rmse(ee, tt) / span) * 100,
    };
  });

  const scatter = keys.map((k) => ({
    key: k,
    points: perParamTruth[k].map((v, i) => [v, perParamEst[k][i]] as [number, number]),
  }));

  return { nTruth, lutSize: lutLeaf.X.length, noise: 0.002, perParam, scatter, meanSpectralRMSE: spectralRmseSum / nTruth };
}

// ---------------------------------------------------------------------------
function runE3(): E3Result {
  const stages = GROWTH_STAGES.map((st) => {
    const { sim, bands, indices } = sceneBands(st.params);
    return {
      id: st.id, nameFa: st.nameFa, months: st.months,
      LAI: st.params.canopy.LAI, MFIA: st.params.canopy.MFIA,
      bands: Object.fromEntries(Object.entries(bands).map(([k, v]) => [k, round6(v)])) as Record<string, number>,
      indices: Object.fromEntries(Object.entries(indices).map(([k, v]) => [k, round4(v)])) as Record<string, number>,
      spectrum5: spec5(sim.sdr),
      diag: {
        visibleSoil: round4(sim.row?.visibleSoil ?? 1),
        sunlitShare: round4(sim.row?.sunlitShare ?? 1),
        tss: round4(sim.sail.tss),
        too: round4(sim.sail.too),
      },
    };
  });
  const ndvi = stages.map((s) => s.indices.NDVI);
  const b8 = stages.map((s) => s.bands.B8);
  const peakIdx = b8.indexOf(Math.max(...b8));
  return {
    stages,
    checks: {
      ndviRisesToPeak: ndvi[3] > ndvi[0] + 0.15 && ndvi[3] >= Math.max(ndvi[1], ndvi[2]) - 0.01,
      nirPeakAtRapidElongation: stages[peakIdx].id === "rapid-elong",
    },
  };
}

// ---------------------------------------------------------------------------
async function runE4(lutGeneric: LUT, emit: Emit): Promise<E4Result> {
  const stageIds = ["tillering", "rapid-elong", "maturity"];
  const rows: E4Result["stages"] = [];
  e4AwareSizes = [];

  for (let si = 0; si < stageIds.length; si++) {
    const st = getStage(stageIds[si]);
    // truth: stage scene with known field geometry, weeds absent (clean field)
    const truthParams: SugarcaneRTMParams = JSON.parse(JSON.stringify(st.params));
    truthParams.weed.enabled = false;
    truthParams.geo = NOMINAL_GEO;
    const { bands: truthBands } = sceneBands(truthParams);
    const sigma = obsSigma(truthBands);
    const noisy = gaussianNoisyObs(obsVector(truthBands), sigma, 500 + si);

    // aware LUT: same free parameters as the generic arm (fair comparison);
    // the contrast is purely structural — measured stage MFIA (Luo 2013),
    // known row geometry and trash/stalk understory vs spherical-LIDF
    // default with bare soil (standard PROSAIL practice, cf. MDPI 2025).
    const cfgAware: StructureConfig = {
      ...NOMINAL_STRUCTURE,
      rows: truthParams.row.enabled,
      rowSpacing: truthParams.row.spacing,
      rowWidth: truthParams.row.canopyWidth,
      rowAzimuth: truthParams.row.azimuth,
      understory: { enabled: truthParams.understory.enabled, trashCover: truthParams.understory.trashCover, stalkShare: truthParams.understory.stalkShare },
      weed: { enabled: false, LAI: 0 },
      geo: NOMINAL_GEO,
      fixed: { ...NOMINAL_STRUCTURE.fixed, MFIA: truthParams.canopy.MFIA, height: truthParams.canopy.height, hotspot: truthParams.canopy.hotspot, N: truthParams.leaf.N, Cm: truthParams.leaf.Cm, soilMoisture: truthParams.soil.moisture },
    };
    const lutAware = await buildLUTAsync(FREE_GENERIC, RETRIEVAL_BANDS as unknown as string[], 1500, 600 + si, s2Sim(cfgAware), (d, t) => emit("e4", `LUT آگاه از ساختار — ${st.nameFa}…`, d / t), 32);
    e4AwareSizes.push(lutAware.X.length);

    const sigmaEff = effSigma(sigma);
    const invG = invertLUT(lutGeneric, noisy, sigmaEff, { topK: 30 });
    const invA = invertLUT(lutAware, noisy, sigmaEff, { topK: 30 });

    // spectral fit quality in reflectance units (cost = mean of z², z = Δ/σ)
    const fitG = Math.sqrt(invG.bestCost) * meanArr(sigma);
    const fitA = Math.sqrt(invA.bestCost) * meanArr(sigma);

    rows.push({
      id: st.id, nameFa: st.nameFa,
      truth: { LAI: truthParams.canopy.LAI, Cw: truthParams.leaf.Cw, Cab: truthParams.leaf.Cab, CBrown: truthParams.leaf.CBrown },
      generic: { LAI: invG.stats.LAI.mean, Cw: invG.stats.Cw.mean, Cab: invG.stats.Cab.mean, CBrown: invG.stats.CBrown.mean, fitRMSE: fitG, LAIci: [invG.stats.LAI.p05, invG.stats.LAI.p95] },
      aware: { LAI: invA.stats.LAI.mean, Cw: invA.stats.Cw.mean, Cab: invA.stats.Cab.mean, CBrown: invA.stats.CBrown.mean, fitRMSE: fitA, LAIci: [invA.stats.LAI.p05, invA.stats.LAI.p95] },
    });
    emit("e4", "آزمون ساختار نیشکر در برابر PROSAIL ژنریک…", (si + 1) / stageIds.length);
  }

  const rmseOf = (arm: "generic" | "aware", key: "LAI" | "Cw") =>
    Math.sqrt(rows.reduce((s, r) => s + (r[arm][key] - r.truth[key]) ** 2, 0) / rows.length);
  const biasOf = (arm: "generic" | "aware", key: "LAI" | "Cw") =>
    rows.reduce((s, r) => s + (r[arm][key] - r.truth[key]), 0) / rows.length;

  return {
    stages: rows.map((r) => ({
      ...r,
      truth: mapRound(r.truth, 4) as E4Result["stages"][number]["truth"],
      generic: mapRound(r.generic, 4) as E4Result["stages"][number]["generic"],
      aware: mapRound(r.aware, 4) as E4Result["stages"][number]["aware"],
    })),
    summary: {
      rmseLAI: { generic: rmseOf("generic", "LAI"), aware: rmseOf("aware", "LAI") },
      rmseCw: { generic: rmseOf("generic", "Cw"), aware: rmseOf("aware", "Cw") },
      biasLAI: { generic: biasOf("generic", "LAI"), aware: biasOf("aware", "LAI") },
      improvementPctLAI: (1 - rmseOf("aware", "LAI") / rmseOf("generic", "LAI")) * 100,
      improvementPctCw: (1 - rmseOf("aware", "Cw") / rmseOf("generic", "Cw")) * 100,
      fitRMSE: {
        generic: meanArr(rows.map((r) => r.generic.fitRMSE)),
        aware: meanArr(rows.map((r) => r.aware.fitRMSE)),
      },
      fitImprovementPct: (1 - meanArr(rows.map((r) => r.aware.fitRMSE)) / meanArr(rows.map((r) => r.generic.fitRMSE))) * 100,
    },
  };
}

// ---------------------------------------------------------------------------
async function runE5(emit: Emit): Promise<E5Result> {
  // scene: tillering, sparse canopy, rows visible
  const st = getStage("tillering");
  const base: SugarcaneRTMParams = JSON.parse(JSON.stringify(st.params));
  base.weed.enabled = false;
  base.geo = { ...NOMINAL_GEO, viewZenith: 30 };
  base.row.height = base.canopy.height;

  const azimuths: number[] = [];
  const onB8: number[] = [], offB8: number[] = [], onB11: number[] = [], offB11: number[] = [];
  const onNDVI: number[] = [], offNDVI: number[] = [], visSoil: number[] = [];
  for (let az = 0; az < 360; az += 30) {
    azimuths.push(az);
    base.geo.viewAzimuth = az;
    base.row.enabled = true;
    const A = sceneBands(base);
    base.row.enabled = false;
    const B = sceneBands(base);
    onB8.push(A.bands.B8); offB8.push(B.bands.B8);
    onB11.push(A.bands.B11); offB11.push(B.bands.B11);
    onNDVI.push(A.indices.NDVI); offNDVI.push(B.indices.NDVI);
    visSoil.push(A.sim.row?.visibleSoil ?? 0);
    emit("e5", "جاروب آزیموت دید…", az / 330);
    await new Promise((r) => setTimeout(r, 0));
  }
  const aniso = (v: number[]) => ((Math.max(...v) - Math.min(...v)) / meanArr(v)) * 100;

  // mini-inversions at parallel / perpendicular views
  const inversion: E5Result["inversion"] = [];
  const cases = [
    { view: "موازی ردیف‌ها (φ=0°)", viewAzimuth: 0 },
    { view: "عمود بر ردیف‌ها (φ=90°)", viewAzimuth: 90 },
  ];
  e5Sizes = [];
  for (let ci = 0; ci < cases.length; ci++) {
    const c = cases[ci];
    base.row.enabled = true;
    base.geo.viewAzimuth = c.viewAzimuth;
    const { bands: tb } = sceneBands(base);
    const sigma = obsSigma(tb);
    const noisy = gaussianNoisyObs(obsVector(tb), sigma, 900 + ci);

    const cfgAware: StructureConfig = {
      ...NOMINAL_STRUCTURE,
      rows: true, rowSpacing: base.row.spacing, rowWidth: base.row.canopyWidth, rowAzimuth: base.row.azimuth,
      understory: { enabled: base.understory.enabled, trashCover: base.understory.trashCover, stalkShare: base.understory.stalkShare },
      geo: base.geo,
      fixed: { ...NOMINAL_STRUCTURE.fixed, height: base.canopy.height, hotspot: base.canopy.hotspot, N: base.leaf.N, Cm: base.leaf.Cm, soilBrightness: base.soil.brightness, soilMoisture: base.soil.moisture },
    };
    const cfgGen: StructureConfig = { ...cfgAware, rows: false, understory: { enabled: false, trashCover: 0, stalkShare: 0 }, fixed: { ...cfgAware.fixed, MFIA: 57.3 } };

    const lutA = await buildLUTAsync(FREE_AWARE, RETRIEVAL_BANDS as unknown as string[], 1500, 910 + ci, s2Sim(cfgAware), undefined, 32);
    const lutG = await buildLUTAsync(FREE_GENERIC, RETRIEVAL_BANDS as unknown as string[], 1500, 920 + ci, s2Sim(cfgGen), undefined, 32);
    e5Sizes.push(lutA.X.length, lutG.X.length);
    const sigmaEff = effSigma(sigma);
    const invA = invertLUT(lutA, noisy, sigmaEff, { topK: 25 });
    const invG = invertLUT(lutG, noisy, sigmaEff, { topK: 25 });
    inversion.push({
      view: c.view, truthLAI: base.canopy.LAI, truthCw: base.leaf.Cw,
      genericLAI: invG.stats.LAI.mean, awareLAI: invA.stats.LAI.mean,
      genericBias: invG.stats.LAI.mean - base.canopy.LAI, awareBias: invA.stats.LAI.mean - base.canopy.LAI,
      genericCw: invG.stats.Cw.mean, awareCw: invA.stats.Cw.mean,
    });
    emit("e5", "وارون‌سازی مینی (ردیف خاموش/روشن)…", (ci + 1) / cases.length);
  }

  return {
    sweep: { azimuths, vza: 30, onB8, offB8, onB11, offB11, onNDVI, offNDVI, visSoil },
    anisotropyPct: { on: aniso(onB8), off: aniso(offB8) },
    inversion,
  };
}

// ---------------------------------------------------------------------------
function runE6(lutCanopy: LUT): E6Result {
  const base: SugarcaneRTMParams = JSON.parse(JSON.stringify(getStage("tillering").params));
  base.canopy.LAI = 2.2; // mid-tillering clean structure
  base.geo = NOMINAL_GEO;
  base.understory = { enabled: true, trashCover: 0.35, stalkShare: 0.4 };
  base.row = { enabled: true, spacing: 1.5, canopyWidth: 0.7, height: base.canopy.height, azimuth: 0 };

  const levels = [0, 0.5, 1.0, 1.5, 2.0];
  base.weed.enabled = false;
  const ref = sceneBands(base);
  const out = levels.map((wl) => {
    base.weed = { enabled: wl > 0, LAI: wl, ...WEED_DEFAULTS };
    const s = sceneBands(base);
    return {
      weedLAI: wl,
      dB8Pct: ((s.bands.B8 - ref.bands.B8) / ref.bands.B8) * 100,
      dB11Pct: ((s.bands.B11 - ref.bands.B11) / ref.bands.B11) * 100,
      dNDVI: s.indices.NDVI - ref.indices.NDVI,
      dNDMI: s.indices.NDMI - ref.indices.NDMI,
    };
  });

  // inversion with weed-blind LUT
  const inversion: E6Result["inversion"] = [];
  for (const wl of [0, 1.2]) {
    base.weed = { enabled: wl > 0, LAI: wl, ...WEED_DEFAULTS };
    const { bands: tb } = sceneBands(base);
    const sigma = obsSigma(tb);
    const noisy = gaussianNoisyObs(obsVector(tb), sigma, 1300 + Math.round(wl * 100));
    const inv = invertLUT(lutCanopy, noisy, effSigma(sigma), { topK: 25 });
    inversion.push({
      weedLAI: wl, truthLAI: base.canopy.LAI, estLAI: inv.stats.LAI.mean,
      bias: inv.stats.LAI.mean - base.canopy.LAI,
      truthCw: base.leaf.Cw, estCw: inv.stats.Cw.mean,
    });
  }
  return { levels: out.map((o) => ({ ...o, dB8Pct: round4(o.dB8Pct), dB11Pct: round4(o.dB11Pct), dNDVI: round4(o.dNDVI), dNDMI: round4(o.dNDMI) })), inversion };
}

// ---------------------------------------------------------------------------
function runE7(lutCanopy: LUT): E7Result {
  // reference truth scene (nominal structure, weed off); LAI mid-range so the
  // identifiability analysis is not dominated by NIR saturation at LAI>4
  const baseX: Record<string, number> = { LAI: 2.5, MFIA: 45, Cab: 45, Cw: 0.012, CBrown: 0.05, soilBrightness: 1.0 };
  const truthBands = s2Sim(NOMINAL_STRUCTURE)(baseX);
  const sigma = obsSigma(truthBands);
  const obs = obsVector(truthBands);

  // sensitivity over an extended parameter set
  const sensDefs: FreeParam[] = [
    fp("LAI", "شاخص سطح برگ", "", 0.2, 8),
    fp("MFIA", "زاویه برگ", "", 22, 80),
    fp("Cab", "کلروفیل", "", 10, 70),
    fp("Cw", "آب برگ EWT", "", 0.004, 0.03),
    fp("CBrown", "قهوه‌ای", "", 0, 0.8),
    fp("soilBrightness", "روشنایی خاک", "", 0.6, 1.6),
    fp("N", "ساختار مزوفیل", "", 1.2, 2.4),
    fp("Cm", "ماده خشک", "", 0.003, 0.015),
    fp("soilMoisture", "رطوبت خاک", "", 0, 1),
    fp("trashCover", "پوشش بقایا", "", 0, 0.8),
    fp("weedLAI", "LAI علف هرز", "", 0, 2.5),
    fp("hotspot", "هات‌اسپات", "", 0.005, 0.1),
  ];
  const cfgWeed: StructureConfig = { ...NOMINAL_STRUCTURE, weed: { enabled: true, LAI: 0.6 } };
  const baseRec = { ...baseX, N: 1.8, Cm: 0.008, soilMoisture: 0.45, trashCover: 0.35, weedLAI: 0.6, hotspot: 0.02 };
  const S = bandSensitivity(sensDefs, RETRIEVAL_BANDS as unknown as string[], baseRec, s2Sim(cfgWeed));

  // profile costs from LUT
  const costs = lutCosts(lutCanopy, obs, sigma);
  const profiles = lutCanopy.params.map((p, j) => {
    const pr = costProfile(lutCanopy, costs, j, 12);
    const valid = pr.minCost.filter((v) => !Number.isNaN(v));
    const minC = Math.min(...valid);
    const sorted = [...valid].sort((a, b) => a - b);
    const p90 = sorted[Math.floor(sorted.length * 0.9)] ?? minC;
    return {
      key: p.key, labelFa: p.labelFa, unit: p.unit,
      centers: pr.centers.map((v) => round4(v)),
      costs: pr.minCost.map((v) => (Number.isNaN(v) ? -1 : round6(v))),
      minCost: round6(minC),
      contrast: round4(minC > 1e-9 ? p90 / minC : p90 - minC),
      trueValue: baseX[p.key] ?? 0,
    };
  });

  return {
    bands: [...RETRIEVAL_BANDS],
    sensParams: sensDefs.map((p) => ({ key: p.key, labelFa: p.labelFa })),
    sensMatrix: S.map((row) => row.map((v) => round4(v))),
    profiles,
  };
}

// ---------------------------------------------------------------------------
async function runE8(lutCanopy: LUT, emit: Emit): Promise<E8Result> {
  const nTruth = 24;
  const rng = mulberry32(77);
  const truthRanges = [
    { min: 0.5, max: 7 },   // LAI
    { min: 25, max: 75 },   // MFIA
    { min: 20, max: 60 },   // Cab
    { min: 0.006, max: 0.022 }, // Cw
    { min: 0, max: 0.45 },  // CBrown
    { min: 0.7, max: 1.4 }, // soilBrightness
  ];
  const units = latinHypercube(nTruth, truthRanges.length, rng);
  const keys = lutCanopy.params.map((p) => p.key);

  const truthVals: Record<string, number[]> = {};
  const estVals: Record<string, number[]> = {};
  const covered: Record<string, number> = {};
  const ciWidth: Record<string, number> = {};
  keys.forEach((k) => { truthVals[k] = []; estVals[k] = []; covered[k] = 0; ciWidth[k] = 0; });

  let essSum = 0;
  let exampleInv: ReturnType<typeof invertLUT> | null = null;
  let exampleLut: LUT | null = null;
  let exampleTruth: Record<string, number> | null = null;

  for (let t = 0; t < nTruth; t++) {
    const x: Record<string, number> = {};
    keys.forEach((k, j) => (x[k] = truthRanges[j].min + units[t][j] * (truthRanges[j].max - truthRanges[j].min)));
    const truthBands = s2Sim(NOMINAL_STRUCTURE)(x);
    const sigmaObs = obsSigma(truthBands);
    const noisy = gaussianNoisyObs(obsVector(truthBands), sigmaObs, 2000 + t * 17);
    // effective sigma for weighting = observation noise ⊕ model-discrepancy term
    // (structural error of the 1-D RT approximation; prevents posterior collapse)
    const inv = invertLUT(lutCanopy, noisy, effSigma(sigmaObs), { topK: 25 });
    essSum += inv.ess;
    keys.forEach((k) => {
      truthVals[k].push(x[k]);
      estVals[k].push(inv.stats[k].mean);
      const s = inv.stats[k];
      if (x[k] >= s.p05 && x[k] <= s.p95) covered[k] += 1;
      ciWidth[k] += s.p95 - s.p05;
    });
    if (t === 5) { exampleInv = inv; exampleLut = lutCanopy; exampleTruth = x; }
    if (t % 4 === 3) {
      emit("e8", `وارون‌سازی سناریو ${t + 1}/${nTruth}…`, (t + 1) / nTruth);
      await new Promise((r) => setTimeout(r, 0));
    }
  }

  const perParam = keys.map((k) => {
    const p = lutCanopy.params.find((q) => q.key === k)!;
    const tt = truthVals[k], ee = estVals[k];
    return {
      key: k, labelFa: p.labelFa, unit: p.unit,
      rmse: round4e(rmse(ee, tt)), r2: round4(r2(tt, ee)),
      bias: round4e(ee.reduce((s, v, i) => s + (v - tt[i]), 0) / tt.length),
      coverage90Pct: round4((covered[k] / nTruth) * 100),
      meanCIWidth: round4e(ciWidth[k] / nTruth),
    };
  });

  const scatter = keys.map((k) => ({
    key: k,
    points: truthVals[k].map((v, i) => [v, estVals[k][i]] as [number, number]),
  }));

  // posterior histograms for the example truth (weights ∝ exp(-χ²/2))
  const posterior: E8Result["posterior"] = [];
  if (exampleInv && exampleLut && exampleTruth) {
    const nb = RETRIEVAL_BANDS.length;
    const costs = exampleInv.costs;
    const cmin = exampleInv.bestCost;
    keys.forEach((k, j) => {
      const p = exampleLut!.params[j];
      const nBins = 28;
      const centers: number[] = [];
      const counts: number[] = [];
      for (let b = 0; b < nBins; b++) {
        const lo = p.range.min + ((p.range.max - p.range.min) * b) / nBins;
        const hi = p.range.min + ((p.range.max - p.range.min) * (b + 1)) / nBins;
        centers.push((lo + hi) / 2);
        let w = 0;
        for (let i = 0; i < costs.length; i++) {
          const v = exampleLut!.X[i][j];
          if (v >= lo && v < hi) w += Math.exp(-0.5 * nb * (costs[i] - cmin));
        }
        counts.push(w);
      }
      const st = exampleInv!.stats[k];
      posterior.push({
        key: k, labelFa: p.labelFa, unit: p.unit,
        centers: centers.map((v) => round4e(v)), counts: counts.map((v) => round6(v)),
        truth: round4e(exampleTruth![k]), median: round4e(st.median), p05: round4e(st.p05), p95: round4e(st.p95),
      });
    });
  }

  return {
    nTruth, lutSize: lutCanopy.X.length,
    sigmaDesc: "σ_band = 2٪·R + 0.003 (مطلق)",
    ess: Math.round(essSum / nTruth),
    perParam, scatter, posterior,
  };
}

// ---------------------------------------------------------------------------
function boxMuller(rng: () => number): () => number {
  return () => {
    let u = 0, v = 0;
    while (u === 0) u = rng();
    while (v === 0) v = rng();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  };
}
function meanArr(a: ArrayLike<number>): number {
  let s = 0;
  for (let i = 0; i < a.length; i++) s += a[i];
  return s / a.length;
}
const round4 = (v: number) => Math.round(v * 1e4) / 1e4;
const round6 = (v: number) => Math.round(v * 1e6) / 1e6;
const round4e = (v: number) => Math.abs(v) < 0.001 ? Number(v.toPrecision(3)) : Math.round(v * 1e4) / 1e4;
function mapRound(o: Record<string, unknown>, nd: number): Record<string, unknown> {
  const f = nd === 4 ? round4 : round6;
  return Object.fromEntries(
    Object.entries(o).map(([k, v]) => [
      k,
      Array.isArray(v) ? v.map((q) => f(Number(q))) : f(Number(v)),
    ]),
  );
}
