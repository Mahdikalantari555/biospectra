/** Typed fetch client and SSE job streaming for the local BioSpectra Studio API. */

import type {
  Diagnostics,
  ExperimentOutcome,
  ForwardResponse,
  Health,
  InversionResult,
  JobRecord,
  MultistartResult,
  ObservationInput,
  OptimizerSettings,
  ParameterSetting,
  ParsedCsvObservation,
  ProfileResult,
  RasterMetadata,
  RasterPreviewRequest,
  RasterPreviewResponse,
  RasterProcessInput,
  RasterProcessOutcome,
  RegistryPayload,
  RunCompareResult,
  RunPatchInput,
  RunSummary,
  SpectralIndicesRequest,
  SpectralIndicesResponse,
  SrfDetail,
  SrfSetInfo,
  StatusLegendItem,
  TemporalDemoRequest,
  TemporalDemoResponse,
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

export interface RequestOptions {
  signal?: AbortSignal;
}

export interface StreamJobOptions extends RequestOptions {
  intervalMs?: number;
  timeoutMs?: number;
}

const TERMINAL_STATES = new Set(["succeeded", "failed", "cancelled"]);

function isAbortError(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && error.name === "AbortError")
  );
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/v1${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch (error) {
    if (isAbortError(error)) throw error;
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
  health: (options?: RequestOptions) => request<Health>("/health", { signal: options?.signal }),
  parameters: (options?: RequestOptions) =>
    request<RegistryPayload>("/parameters", { signal: options?.signal }),

  forward: (settings: SettingsPayload, srfId?: string, options?: RequestOptions) =>
    request<ForwardResponse>("/forward", {
      method: "POST",
      body: JSON.stringify(srfId ? { settings, srf_id: srfId } : { settings }),
      signal: options?.signal,
    }),

  forwardWithSrf: (settings: SettingsPayload, srfId: string, options?: RequestOptions) =>
    request<ForwardResponse>("/forward", {
      method: "POST",
      body: JSON.stringify({ settings, srf_id: srfId }),
      signal: options?.signal,
    }),

  srfList: (options?: RequestOptions) =>
    request<{ sets: SrfSetInfo[] }>("/srf", { signal: options?.signal }),

  srfDetail: (srfId: string, options?: RequestOptions) =>
    request<SrfDetail>(`/srf/${encodeURIComponent(srfId)}`, { signal: options?.signal }),

  spectralIndices: (body: SpectralIndicesRequest, options?: RequestOptions) =>
    request<SpectralIndicesResponse>("/spectra/indices", {
      method: "POST",
      body: JSON.stringify(body),
      signal: options?.signal,
    }),

  parseSpectrumCsv: async (
    input: string | File,
    options?: RequestOptions,
  ): Promise<ParsedCsvObservation> => {
    if (typeof input === "string") {
      return request<ParsedCsvObservation>("/spectra/parse-csv", {
        method: "POST",
        body: JSON.stringify({ csv_text: input }),
        signal: options?.signal,
      });
    }
    const form = new FormData();
    form.append("file", input);
    let response: Response;
    try {
      response = await fetch(`${API_BASE}/api/v1/spectra/parse-csv`, {
        method: "POST",
        body: form,
        signal: options?.signal,
      });
    } catch (error) {
      if (isAbortError(error)) throw error;
      throw new ApiError("آپلود فایل CSV شکست خورد.", "network_error", 0, error);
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
    return body as ParsedCsvObservation;
  },

  synthetic: (
    body: {
      settings: SettingsPayload;
      kind?: "spectrum" | "bands";
      srf_id?: string;
      noise_sigma?: number;
      seed?: number;
      label?: string;
    },
    options?: RequestOptions,
  ) =>
    request<{
      kind: string;
      values: number[];
      wavelength_nm?: number[];
      bands?: Record<string, number>;
      fingerprint: string;
      meta: Record<string, unknown>;
    }>("/synthetic", { method: "POST", body: JSON.stringify(body), signal: options?.signal }),

  inversion: (
    body: {
      observation: ObservationInput;
      settings: SettingsPayload;
      srf_id?: string;
      allow_exploratory?: boolean;
      optimizer?: OptimizerSettings;
      wait?: boolean;
      compute_diagnostics?: boolean;
      title?: string;
    },
    options?: RequestOptions,
  ) =>
    request<JobRecord>("/inversions", {
      method: "POST",
      body: JSON.stringify(body),
      signal: options?.signal,
    }),

  diagnostics: (
    body: {
      observation: ObservationInput;
      settings: SettingsPayload;
      srf_id?: string;
      allow_exploratory?: boolean;
      estimates?: Record<string, number>;
    },
    options?: RequestOptions,
  ) =>
    request<{ diagnostics: Diagnostics }>("/diagnostics", {
      method: "POST",
      body: JSON.stringify(body),
      signal: options?.signal,
    }),

  uncertainty: (
    body: {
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
    },
    options?: RequestOptions,
  ) =>
    request<JobRecord>("/uncertainty", {
      method: "POST",
      body: JSON.stringify(body),
      signal: options?.signal,
    }),

  experiment: (body: Record<string, unknown>, options?: RequestOptions) =>
    request<JobRecord>("/experiments", {
      method: "POST",
      body: JSON.stringify(body),
      signal: options?.signal,
    }),

  reconstruct: (manifest: Record<string, unknown>, options?: RequestOptions) =>
    request<{
      reconstructable: boolean;
      missing: { dependency: string; detail: string }[];
      config: Record<string, unknown> | null;
    }>("/experiments/reconstruct", {
      method: "POST",
      body: JSON.stringify({ manifest }),
      signal: options?.signal,
    }),

  jobs: (kind?: string, options?: RequestOptions) =>
    request<{ jobs: JobRecord[] }>(kind ? `/jobs?kind=${encodeURIComponent(kind)}` : "/jobs", {
      signal: options?.signal,
    }),
  job: (id: string, options?: RequestOptions) =>
    request<JobRecord>(`/jobs/${encodeURIComponent(id)}`, { signal: options?.signal }),
  cancelJob: (id: string, options?: RequestOptions) =>
    request<JobRecord>(`/jobs/${encodeURIComponent(id)}/cancel`, {
      method: "POST",
      signal: options?.signal,
    }),

  runs: (options?: RequestOptions) =>
    request<{ runs: RunSummary[] }>("/runs", { signal: options?.signal }),
  run: (id: string, options?: RequestOptions) =>
    request<JobRecord>(`/runs/${encodeURIComponent(id)}`, { signal: options?.signal }),
  patchRun: (id: string, patch: RunPatchInput, options?: RequestOptions) =>
    request<RunSummary>(`/runs/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
      signal: options?.signal,
    }),
  deleteRun: (id: string, options?: RequestOptions) =>
    request<{ deleted: boolean; run_id: string }>(`/runs/${encodeURIComponent(id)}`, {
      method: "DELETE",
      signal: options?.signal,
    }),
  compareRuns: (runIds: string[], options?: RequestOptions) =>
    request<RunCompareResult>("/runs/compare", {
      method: "POST",
      body: JSON.stringify({ run_ids: runIds }),
      signal: options?.signal,
    }),
  exports: (id: string, options?: RequestOptions) =>
    request<{ artifacts: { name: string; size: number }[] }>(
      `/runs/${encodeURIComponent(id)}/exports`,
      { signal: options?.signal },
    ),

  rasterInspect: (path: string, options?: RequestOptions) =>
    request<{ metadata: RasterMetadata }>("/raster/inspect", {
      method: "POST",
      body: JSON.stringify({ path }),
      signal: options?.signal,
    }),

  rasterUpload: async (
    file: File,
    options?: RequestOptions,
  ): Promise<{ path: string; metadata: RasterMetadata }> => {
    const form = new FormData();
    form.append("file", file);
    let response: Response;
    try {
      response = await fetch(`${API_BASE}/api/v1/raster/upload`, {
        method: "POST",
        body: form,
        signal: options?.signal,
      });
    } catch (error) {
      if (isAbortError(error)) throw error;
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

  rasterPreview: (body: RasterPreviewRequest, options?: RequestOptions) =>
    request<RasterPreviewResponse>("/raster/preview", {
      method: "POST",
      body: JSON.stringify(body),
      signal: options?.signal,
    }),

  rasterProcess: (body: RasterProcessInput, options?: RequestOptions) =>
    request<JobRecord>("/raster/process", {
      method: "POST",
      body: JSON.stringify(body),
      signal: options?.signal,
    }),

  statusLegend: (options?: RequestOptions) =>
    request<{ items?: StatusLegendItem[]; legend?: StatusLegendItem[] } | StatusLegendItem[]>(
      "/satellite/status-legend",
      { signal: options?.signal },
    ),

  temporalDemo: (body: TemporalDemoRequest = {}, options?: RequestOptions) =>
    request<TemporalDemoResponse>("/temporal/demo", {
      method: "POST",
      body: JSON.stringify(body),
      signal: options?.signal,
    }),

  exportUrl: (runId: string, name: string) =>
    `${API_BASE}/api/v1/runs/${encodeURIComponent(runId)}/exports/${name
      .split("/")
      .map(encodeURIComponent)
      .join("/")}`,
};

function abortableDelay(ms: number, signal?: AbortSignal): Promise<void> {
  if (!signal) return new Promise((resolve) => setTimeout(resolve, ms));
  if (signal.aborted) {
    return Promise.reject(signal.reason ?? new DOMException("Aborted", "AbortError"));
  }
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = (): void => {
      clearTimeout(timer);
      reject(signal.reason ?? new DOMException("Aborted", "AbortError"));
    };
    signal.addEventListener("abort", onAbort, { once: true });
  });
}

/** Poll a job until it reaches a terminal state (fallback when SSE is unavailable). */
export async function waitForJob(
  jobId: string,
  onUpdate?: (record: JobRecord) => void,
  intervalMs = 300,
  timeoutMs = 300_000,
  signal?: AbortSignal,
): Promise<JobRecord> {
  const deadline = Date.now() + timeoutMs;
  for (;;) {
    if (signal?.aborted) {
      throw signal.reason ?? new DOMException("Aborted", "AbortError");
    }
    const record = await api.job(jobId, { signal });
    onUpdate?.(record);
    if (TERMINAL_STATES.has(record.state)) return record;
    if (Date.now() > deadline) throw new ApiError("مهلت اجرای کار تمام شد", "timeout", 0);
    await abortableDelay(intervalMs, signal);
  }
}

function parseSseFrame(rawFrame: string): { event: string; data: string } | null {
  const lines = rawFrame.split(/\r?\n/);
  let event = "message";
  const dataLines: string[] = [];
  for (const line of lines) {
    if (!line || line.startsWith(":")) continue; // keepalive comment or blank
    const colon = line.indexOf(":");
    const field = colon === -1 ? line : line.slice(0, colon);
    const rawValue = colon === -1 ? "" : line.slice(colon + 1);
    const value = rawValue.startsWith(" ") ? rawValue.slice(1) : rawValue;
    if (field === "event") event = value.trim() || "message";
    else if (field === "data") dataLines.push(value);
  }
  if (dataLines.length === 0) return null;
  return { event, data: dataLines.join("\n") };
}

/** Stream live job updates via Server-Sent Events (`/jobs/{id}/events`),
 * falling back gracefully to polling (`waitForJob`) if SSE fails or ends early. */
export async function streamJob(
  jobId: string,
  onUpdate?: (record: JobRecord) => void,
  options: StreamJobOptions = {},
): Promise<JobRecord> {
  const { signal, intervalMs = 300, timeoutMs = 300_000 } = options;
  if (signal?.aborted) {
    throw signal.reason ?? new DOMException("Aborted", "AbortError");
  }

  let lastRecord: JobRecord | null = null;
  try {
    const response = await fetch(`${API_BASE}/api/v1/jobs/${encodeURIComponent(jobId)}/events`, {
      headers: { Accept: "text/event-stream" },
      signal,
    });
    if (!response.ok || !response.body) {
      throw new ApiError("SSE stream unavailable", "sse_unavailable", response.status);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    try {
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let boundary = buffer.search(/\r?\n\r?\n/);
        while (boundary !== -1) {
          const match = buffer.slice(boundary).match(/^\r?\n\r?\n/);
          const sepLen = match ? match[0].length : 2;
          const rawFrame = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + sepLen);
          boundary = buffer.search(/\r?\n\r?\n/);

          const frame = parseSseFrame(rawFrame);
          if (!frame) continue;
          if (frame.event === "update" || frame.event === "done" || frame.event === "message") {
            try {
              const record = JSON.parse(frame.data) as JobRecord;
              lastRecord = record;
              onUpdate?.(record);
              if (frame.event === "done" || TERMINAL_STATES.has(record.state)) {
                return record;
              }
            } catch {
              // Ignore malformed intermediate payload and keep streaming.
            }
          }
        }
      }
      if (buffer.trim()) {
        const frame = parseSseFrame(buffer);
        if (frame && (frame.event === "update" || frame.event === "done" || frame.event === "message")) {
          try {
            const record = JSON.parse(frame.data) as JobRecord;
            lastRecord = record;
            onUpdate?.(record);
            if (frame.event === "done" || TERMINAL_STATES.has(record.state)) return record;
          } catch {
            // Fall through to polling check.
          }
        }
      }
    } finally {
      reader.releaseLock();
    }

    if (lastRecord && TERMINAL_STATES.has(lastRecord.state)) return lastRecord;
  } catch (error) {
    if (isAbortError(error) || signal?.aborted) throw error;
    // Graceful fallback to polling when SSE is blocked, unsupported, or drops.
  }

  return waitForJob(jobId, onUpdate, intervalMs, timeoutMs, signal);
}

export type {
  ExperimentOutcome,
  InversionResult,
  MultistartResult,
  ProfileResult,
  RasterProcessOutcome,
};
