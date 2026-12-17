/** Shared client-side scientific metadata, formatting and API helpers. */

export const PARAM_KEYS = ["n", "cab", "cw", "cm", "lai", "ala"] as const;
export type ParamKey = (typeof PARAM_KEYS)[number];

export const PARAM_META: Record<
  ParamKey,
  { label: string; name: string; unit: string; min: number; max: number; step: number; default: number; decimals: number; desc: string }
> = {
  n: { label: "N", name: "Leaf structure", unit: "–", min: 1.0, max: 2.5, step: 0.01, default: 1.5, decimals: 2, desc: "PROSPECT mesophyll structure parameter" },
  cab: { label: "Cab", name: "Chlorophyll a+b", unit: "µg cm⁻²", min: 0, max: 100, step: 0.5, default: 40, decimals: 1, desc: "Leaf chlorophyll content" },
  cw: { label: "EWT", name: "Equivalent water thickness", unit: "g cm⁻²", min: 0.001, max: 0.06, step: 0.0005, default: 0.012, decimals: 4, desc: "Leaf water thickness (Cw)" },
  cm: { label: "Cm", name: "Leaf dry matter", unit: "g cm⁻²", min: 0.001, max: 0.03, step: 0.0005, default: 0.009, decimals: 4, desc: "Leaf mass per area (LMA)" },
  lai: { label: "LAI", name: "Leaf area index", unit: "m² m⁻²", min: 0, max: 8, step: 0.05, default: 3, decimals: 2, desc: "One-sided green leaf area per ground area" },
  ala: { label: "ALA", name: "Average leaf angle", unit: "°", min: 10, max: 80, step: 1, default: 50, decimals: 0, desc: "Average leaf inclination (SAIL LIDF)" },
};

export const SERIES_COLORS = ["var(--c1)", "var(--c2)", "var(--c3)", "var(--c4)", "var(--c5)", "var(--c6)"];

export const ALGO_META: Record<string, { label: string; short: string; color: string; family: string; desc: string }> = {
  knn: {
    label: "LUT k-NN",
    short: "k-NN",
    color: "var(--c2)",
    family: "Look-up table",
    desc: "Distance-weighted nearest neighbours in the LUT; uncertainty = ensemble spread.",
  },
  ridge: {
    label: "PCA-quadratic ridge",
    short: "Ridge",
    color: "var(--c1)",
    family: "Emulator (ML)",
    desc: "PCA(12) + quadratic regression trained on noise-augmented LUT spectra.",
  },
  lmhyb: {
    label: "Levenberg–Marquardt",
    short: "LM",
    color: "var(--c3)",
    family: "Physics-based optimisation",
    desc: "Bounded LM on the full PROSAIL forward model, initialised from the emulator.",
  },
};

export function fmt(v: number | null | undefined, digits = 3): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  const a = Math.abs(v);
  if (a !== 0 && (a < 1e-3 || a >= 1e5)) return v.toExponential(2);
  return v.toFixed(digits);
}

export function fmtParam(key: ParamKey, v: number | null | undefined): string {
  return fmt(v, PARAM_META[key].decimals);
}

export function fmtTime(s: number | null | undefined): string {
  if (s === null || s === undefined || !Number.isFinite(s)) return "—";
  if (s < 1) return `${(s * 1000).toFixed(0)} ms`;
  if (s < 60) return `${s.toFixed(2)} s`;
  return `${Math.floor(s / 60)} m ${(s % 60).toFixed(0)} s`;
}

export async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error((data as { error?: string }).error || `Request failed (${res.status})`);
  return data as T;
}

export async function engine<T>(cmd: string, payload: unknown, signal?: AbortSignal): Promise<T> {
  return apiJson<T>("/api/engine", { method: "POST", body: JSON.stringify({ cmd, payload }), signal });
}

export function hashString(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}
