/** Types mirroring the local FastAPI contracts of BioSpectra Studio. */

export type ParameterMode = "free" | "fixed" | "bounded" | "prior";
export type JobState = "queued" | "running" | "succeeded" | "failed" | "cancelled";
export type Algorithm = "hybrid" | "lut" | "local" | "de" | "anneal";

export interface ParameterDefinition {
  id: string;
  symbol: string;
  label_fa: string;
  description_fa: string;
  unit: string;
  minimum: number;
  maximum: number;
  default: number;
  model_group: string;
  model_argument: string;
}

export interface ParameterSetting {
  value: number;
  mode: ParameterMode;
  lower?: number | null;
  upper?: number | null;
  prior_mean?: number | null;
  prior_std?: number | null;
}

export interface RegistryPayload {
  model_id: string;
  registry_version: string;
  parameters: ParameterDefinition[];
}

export interface Health {
  status: string;
  application_version: string;
  model_id: string;
  model_version: string;
  model_available: boolean;
  registry_version: string;
  data_dir: string;
  dependencies: Record<string, string | null>;
}

export interface Spectrum {
  wavelength_nm: number[];
  reflectance: number[];
}

export interface ObservationInput {
  kind: "spectrum" | "bands";
  wavelength_nm?: number[];
  reflectance?: number[];
  bands?: Record<string, number>;
  weights?: Record<string, number> | number[];
  label?: string;
  source?: Record<string, unknown>;
}

export interface OptimizerSettings {
  algorithm?: Algorithm;
  seed?: number;
  lut_samples?: number;
  top_k?: number;
  max_nfev?: number;
  de_popsize?: number;
  de_maxiter?: number;
  anneal_maxiter?: number;
  tolerance?: number;
}

export interface InversionResult {
  run_id: string;
  algorithm: string;
  seed: number;
  estimates: Record<string, number>;
  fixed: Record<string, number>;
  free: string[];
  metrics: Record<string, number>;
  objective_components: Record<string, number>;
  convergence: Record<string, unknown>;
  optimizer_settings: OptimizerSettings;
  warnings: string[];
  provenance: Record<string, unknown>;
  timings: Record<string, number>;
  diagnostics: Diagnostics;
  labels: Record<string, string>;
  series?: { observed: number[]; predicted: number[]; residual: number[] };
}

export interface DiagnosticsParameter {
  id: string;
  symbol: string;
  unit: string;
  scaled_sensitivity: number;
  relative_sensitivity: number;
  weak: boolean;
}

export interface Diagnostics {
  n_observations: number;
  n_free: number;
  parameters: DiagnosticsParameter[];
  singular_values?: number[];
  rank: number;
  condition_number: number | null;
  condition_number_infinite?: boolean;
  correlation: Record<string, Record<string, number | null>>;
  strong_correlations: { a: string; b: string; correlation: number }[];
  warnings: string[];
  method: Record<string, unknown>;
  labels: Record<string, string>;
}

export interface MultistartResult {
  kind: string;
  n_starts: number;
  n_successful: number;
  success_rate: number;
  dispersion: Record<
    string,
    { mean: number; std: number; min: number; max: number; range: number }
  >;
  best: { estimates: Record<string, number>; objective: number };
  warnings: string[];
  labels: Record<string, string>;
}

export interface ProfileResult {
  kind: string;
  parameter_id: string;
  grid: { value: number; objective: number; spectral: number; prior: number }[];
  delta: number[];
  threshold: number;
  threshold_ssr: number;
  interval: [number, number];
  interval_closed: boolean;
  sigma2_source?: string;
  best: { value: number; objective: number; estimates: Record<string, number> };
  labels: Record<string, string>;
  warnings: string[];
}

export interface ExperimentSummaryGroup {
  algorithm: string;
  noise_sigma: number;
  n_cases: number;
  n_successful: number;
  success_rate: number;
  params: Record<string, { bias: number; rmse: number; mae: number; max_abs_error: number }>;
  median_nfev: number;
  median_seconds: number;
  median_rmse: number;
}

export interface ExperimentOutcome {
  run_id: string;
  design_kind: string;
  manifest: Record<string, unknown> & {
    claim_level: string;
    design: { kind: string; seed: number; n_cases: number };
    model: { id: string; version: string };
  };
  summary: { groups: ExperimentSummaryGroup[] };
  cases: Record<string, unknown>[];
  labels: Record<string, string>;
}

export interface JobRecord {
  run_id: string;
  kind: string;
  state: JobState;
  created_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  progress: number;
  message: string;
  logs: { ts: string; level: string; message: string }[];
  error: { type: string; message: string; code: string } | null;
  result: Record<string, unknown> | null;
  artifacts: string[];
  metadata: { title?: string; [key: string]: unknown };
}

export interface RunSummary {
  run_id: string;
  kind: string | null;
  state: string | null;
  created_at: string | null;
  finished_at: string | null;
  message: string;
  error: { message: string } | null;
  title: string;
}

export interface SrfSetInfo {
  id: string;
  bands: string[];
  source: string;
  version: string;
  authority: "authoritative" | "exploratory";
  n_bands: number;
  provenance: Record<string, unknown>;
  curve_hashes: Record<string, string>;
}

export interface RasterMetadata {
  path: string;
  driver: string;
  width: number;
  height: number;
  count: number;
  dtypes: string[];
  crs: string | null;
  transform: number[];
  nodata: number | null;
  scales: number[];
  offsets: number[];
  band_descriptions: (string | null)[];
  warnings: string[];
}

export interface RasterProcessOutcome {
  counts: { processed: number; masked: number; failed: number; skipped: number };
  outputs: { params: Record<string, string>; rmse: string | null; status: string; manifest: string };
  warnings: string[];
  stride: number;
}
