/** Typed fetch client for the local BioSpectra Studio API. */

import type {
  Diagnostics,
  ExperimentOutcome,
  Health,
  InversionResult,
  JobRecord,
  MultistartResult,
  ObservationInput,
  OptimizerSettings,
  ParameterSetting,
  ProfileResult,
  RasterMetadata,
  RasterProcessOutcome,
  RegistryPayload,
  RunSummary,
  Spectrum,
  SrfSetInfo,
} from "./types";

export const API_BASE = (import.meta.env.VITE_API_BASE ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details: unknown;
  constructor(message: string, code: string, status: number, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/v1${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch (error) {
    throw new ApiError(
      "ارتباط با موتور Python برقرار نشد؛ سرور پشتیبان را اجرا کنید.",
      "network_error",
      0,
      error,
    );
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const payload = body as { error?: string; message?: unknown; detail?: unknown };
    throw new ApiError(
      extractMessage(payload, response.status),
      payload.error ?? "http_error",
      response.status,
      payload,
    );
  }
  return body as T;
}

/** Turn any error payload into a readable single-line message.
 * FastAPI validation failures carry `detail` as an array of issue objects —
 * never pass that through raw or the UI would render "[object Object]". */
function extractMessage(
  payload: { message?: unknown; detail?: unknown },
  status: number,
): string {
  if (typeof payload.message === "string" && payload.message.trim()) {
    return payload.message;
  }
  const detail = payload.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  const issues = Array.isArray(detail)
    ? detail
    : detail && typeof detail === "object" && Array.isArray((detail as { issues?: unknown }).issues)
      ? ((detail as { issues: unknown[] }).issues as unknown[])
      : [];
  const parts = issues.flatMap((issue) => {
    if (!issue || typeof issue !== "object") return [];
    const item = issue as { msg?: unknown; loc?: unknown };
    const msg = typeof item.msg === "string" ? item.msg : "";
    if (!msg) return [];
    const loc = Array.isArray(item.loc)
      ? item.loc.map((part) => String(part)).filter((part) => part !== "body").join(" › ")
      : "";
    return [loc ? `${loc}: ${msg}` : msg];
  });
  if (parts.length > 0) {
    return parts.length > 3 ? `${parts.slice(0, 3).join("؛ ")} …` : parts.join("؛ ");
  }
  return `HTTP ${status}`;
}

export type SettingsPayload = Record<string, ParameterSetting>;

export const api = {
  health: () => request<Health>("/health"),
  parameters: () => request<RegistryPayload>("/parameters"),

  forward: (settings: SettingsPayload) =>
    request<Spectrum & { model_version: string }>("/forward", {
      method: "POST",
      body: JSON.stringify({ settings }),
    }),

  srfList: () => request<{ sets: SrfSetInfo[] }>("/srf"),

  synthetic: (body: {
    settings: SettingsPayload;
    kind?: "spectrum" | "bands";
    srf_id?: string;
    noise_sigma?: number;
    seed?: number;
    label?: string;
  }) =>
    request<{
      kind: string;
      values: number[];
      wavelength_nm?: number[];
      bands?: Record<string, number>;
      fingerprint: string;
      meta: Record<string, unknown>;
    }>("/synthetic", { method: "POST", body: JSON.stringify(body) }),

  inversion: (body: {
    observation: ObservationInput;
    settings: SettingsPayload;
    srf_id?: string;
    allow_exploratory?: boolean;
    optimizer?: OptimizerSettings;
    wait?: boolean;
    compute_diagnostics?: boolean;
    title?: string;
  }) => request<JobRecord>("/inversions", { method: "POST", body: JSON.stringify(body) }),

  diagnostics: (body: {
    observation: ObservationInput;
    settings: SettingsPayload;
    srf_id?: string;
    allow_exploratory?: boolean;
    estimates?: Record<string, number>;
  }) =>
    request<{ diagnostics: Diagnostics }>("/diagnostics", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  uncertainty: (body: {
    observation: ObservationInput;
    settings: SettingsPayload;
    srf_id?: string;
    allow_exploratory?: boolean;
    estimates?: Record<string, number>;
    analyses?: ("multistart" | "profile")[];
    multistart?: { n_starts: number; seed: number };
    profile?: { parameter_ids: string[]; n_steps: number; threshold: number };
    optimizer?: OptimizerSettings;
    wait?: boolean;
  }) => request<JobRecord>("/uncertainty", { method: "POST", body: JSON.stringify(body) }),

  experiment: (body: Record<string, unknown>) =>
    request<JobRecord>("/experiments", { method: "POST", body: JSON.stringify(body) }),

  reconstruct: (manifest: Record<string, unknown>) =>
    request<{
      reconstructable: boolean;
      missing: { dependency: string; detail: string }[];
      config: Record<string, unknown> | null;
    }>("/experiments/reconstruct", { method: "POST", body: JSON.stringify({ manifest }) }),

  jobs: (kind?: string) =>
    request<{ jobs: JobRecord[] }>(kind ? `/jobs?kind=${kind}` : "/jobs"),
  job: (id: string) => request<JobRecord>(`/jobs/${encodeURIComponent(id)}`),
  cancelJob: (id: string) =>
    request<JobRecord>(`/jobs/${encodeURIComponent(id)}/cancel`, { method: "POST" }),

  runs: () => request<{ runs: RunSummary[] }>("/runs"),
  run: (id: string) => request<JobRecord>(`/runs/${encodeURIComponent(id)}`),
  exports: (id: string) =>
    request<{ artifacts: { name: string; size: number }[] }>(
      `/runs/${encodeURIComponent(id)}/exports`,
    ),

  rasterInspect: (path: string) =>
    request<{ metadata: RasterMetadata }>("/raster/inspect", {
      method: "POST",
      body: JSON.stringify({ path }),
    }),

  rasterUpload: async (file: File): Promise<{ path: string; metadata: RasterMetadata }> => {
    const form = new FormData();
    form.append("file", file);
    let response: Response;
    try {
      response = await fetch(`${API_BASE}/api/v1/raster/upload`, { method: "POST", body: form });
    } catch (error) {
      throw new ApiError("آپلود فایل شکست خورد.", "network_error", 0, error);
    }
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      const payload = body as { message?: unknown; detail?: unknown; error?: string };
      throw new ApiError(
        extractMessage(payload, response.status),
        payload.error ?? "http_error",
        response.status,
        payload,
      );
    }
    return body as { path: string; metadata: RasterMetadata };
  },

  rasterProcess: (body: Record<string, unknown>) =>
    request<JobRecord>("/raster/process", { method: "POST", body: JSON.stringify(body) }),

  exportUrl: (runId: string, name: string) =>
    `${API_BASE}/api/v1/runs/${encodeURIComponent(runId)}/exports/${name
      .split("/")
      .map(encodeURIComponent)
      .join("/")}`,
};

/** Poll a job until it reaches a terminal state (SSE-friendly alternative). */
export async function waitForJob(
  jobId: string,
  onUpdate?: (record: JobRecord) => void,
  intervalMs = 300,
  timeoutMs = 300_000,
): Promise<JobRecord> {
  const deadline = Date.now() + timeoutMs;
  for (;;) {
    const record = await api.job(jobId);
    onUpdate?.(record);
    if (["succeeded", "failed", "cancelled"].includes(record.state)) return record;
    if (Date.now() > deadline) throw new ApiError("مهلت اجرای کار تمام شد", "timeout", 0);
    await new Promise((resolve) => setTimeout(resolve, intervalMs));
  }
}

export type { ExperimentOutcome, InversionResult, MultistartResult, ProfileResult, RasterProcessOutcome };
