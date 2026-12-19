import { PARAM_META, PARAM_KEYS, type ParamKey, apiJson } from "@/lib/science";

export type Sensor = "s2" | "hyper";

export interface LabConfig {
  params: Record<ParamKey, number>;
  geo: { tts: number; tto: number; psi: number };
  soil: { rsoil: number; psoil: number };
  sensor: Sensor;
  snr: number;
  seed: number;
  priors: Record<ParamKey, [number, number]>;
}

export const DEFAULT_PRIORS = Object.fromEntries(
  PARAM_KEYS.map((k) => [k, [PARAM_META[k].min, PARAM_META[k].max]]),
) as Record<ParamKey, [number, number]>;

export const DEFAULT_LAB: LabConfig = {
  params: Object.fromEntries(PARAM_KEYS.map((k) => [k, PARAM_META[k].default])) as Record<ParamKey, number>,
  geo: { tts: 30, tto: 5, psi: 20 },
  soil: { rsoil: 1.0, psoil: 0.5 },
  sensor: "s2",
  snr: 80,
  seed: 42,
  priors: { ...DEFAULT_PRIORS },
};

export interface SimResult {
  wl: number[];
  refl: number[];
  bands: string[];
  centres: number[];
  band_values: number[];
  sensor: string;
  params: Record<string, number>;
}

export interface SensResult {
  wl: number[];
  base: number[];
  range_effect: Record<ParamKey, number[]>;
  corr: number[][];
  keys: ParamKey[];
  labels: string[];
  singular_values: number[];
  condition_number: number;
  sensitivity_index: Record<ParamKey, number>;
  responses: Record<ParamKey, { x: number[]; y: Record<string, number[]> }>;
  sweep_bands: string[];
  bands: string[];
  base_band_values: number[];
}

export interface MetricEntry {
  label: string;
  unit: string;
  rmse: number;
  mae: number;
  bias: number;
  r2: number;
  nrmse: number;
}

export interface SynthResult {
  engine_version: string;
  sensor: string;
  bands: string[];
  centres: number[];
  keys: ParamKey[];
  labels: string[];
  units: string[];
  priors: [number, number][];
  truth: number[][];
  obs: number[][];
  snr: number;
  truth_wl: number[];
  truth_refl: number[];
  truth_band: number[];
  results: Record<
    string,
    {
      metrics: Record<ParamKey, MetricEntry> & { _mean_nrmse: number; _mean_r2: number };
      pred: number[][];
      time_s: number;
      time_per_sample_ms: number;
      unc: number[] | null;
    }
  >;
  fits: Record<string, { bands: number[]; params: number[] }>;
  learning: { sizes: number[]; knn: number[]; ridge: number[] };
  trace: TraceFrame[];
  timing: { lut_s: number; lut_cache_hit: boolean; total_s: number; n_lut: number; n_test: number };
}

export interface TraceFrame {
  iter: number;
  cost: number;
  params: number[];
  model: number[];
}

export interface OptResult {
  bands: string[];
  centres: number[];
  keys: ParamKey[];
  labels: string[];
  priors: [number, number][];
  obs: number[];
  clean: number[];
  truth: number[];
  start: number[];
  final: number[];
  final_cost: number;
  trace: TraceFrame[];
  time_s: number;
  rmse_final: number;
}

export async function saveExperiment(body: {
  kind: "synthetic" | "optimizer";
  name: string;
  notes?: string;
  config: unknown;
  result: unknown;
  seed?: number;
  durationMs?: number;
}) {
  return apiJson<{ experiment: { id: string } }>("/api/experiments", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** Label/value helpers for the sensitivity and metric tables. */
export const KEY_LABEL = Object.fromEntries(PARAM_KEYS.map((k) => [k, PARAM_META[k].label])) as Record<ParamKey, string>;
