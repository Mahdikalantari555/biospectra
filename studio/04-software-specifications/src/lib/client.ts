"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { DEFAULT_SETTINGS, InvSettings } from "@/lib/prosail/settings";
import { ParamConfigSet, ParamVector, defaultConfig, defaultVector } from "@/lib/prosail/params";

export async function api<T = any>(url: string, body?: unknown, method?: string): Promise<T> {
  const res = await fetch(url, {
    method: method ?? (body === undefined ? "GET" : "POST"),
    headers: body instanceof FormData || body === undefined ? undefined : { "content-type": "application/json" },
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  });
  const json = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(json.error ?? `HTTP ${res.status}`);
  return json as T;
}

export interface RasterSetup {
  rasterId: number | null;
  bandMap: number[];
  scale: number;
  offset: number;
  mask: { sclBand: number | null; sclInvalid: number[]; maskBand: number | null; nodata: number | null; reflMin: number; reflMax: number };
  roi: { type: "none" } | { type: "rect"; rect: [number, number, number, number] } | { type: "polygon"; polygon: [number, number][] };
  aggregate: number;
  geometry: { tts: number; tto: number; psi: number };
}

export interface Workspace {
  cfg: ParamConfigSet;
  settings: InvSettings;
  srfId: string;
  step: number;
  point: ParamVector; // operating / "true" parameter set
  noise: { abs: number; rel: number };
  raster: RasterSetup;
}

export const defaultRasterSetup = (): RasterSetup => ({
  rasterId: null,
  bandMap: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
  scale: 0.0001,
  offset: 0,
  mask: { sclBand: null, sclInvalid: [0, 1, 3, 8, 9, 10, 11], maskBand: null, nodata: 0, reflMin: 0.0001, reflMax: 1 },
  roi: { type: "none" },
  aggregate: 1,
  geometry: { tts: 32, tto: 0, psi: 0 },
});

export const defaultWorkspace = (): Workspace => ({
  cfg: defaultConfig(),
  settings: { ...DEFAULT_SETTINGS },
  srfId: "builtin-approx",
  step: 5,
  point: { ...defaultVector(), N: 1.6, Cab: 45, Cw: 0.015, Cm: 0.006, LAI: 3.5 },
  noise: { abs: 0.005, rel: 0.02 },
  raster: defaultRasterSetup(),
});

const KEY = "prosail-studio.workspace.v1";

export function useWorkspace(): [Workspace, (u: Partial<Workspace> | ((w: Workspace) => Partial<Workspace>)) => void, boolean] {
  const [ws, setWs] = useState<Workspace>(defaultWorkspace);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    try {
      const raw = localStorage.getItem(KEY);
      if (raw) setWs((w) => ({ ...w, ...JSON.parse(raw) }));
    } catch {}
    setReady(true);
  }, []);
  const update = useCallback((u: Partial<Workspace> | ((w: Workspace) => Partial<Workspace>)) => {
    setWs((w) => {
      const next = { ...w, ...(typeof u === "function" ? u(w) : u) };
      try {
        localStorage.setItem(KEY, JSON.stringify(next));
      } catch {}
      return next;
    });
  }, []);
  return [ws, update, ready];
}

/** poll an async function while `active` */
export function usePoll(fn: () => Promise<void>, ms: number, active: boolean) {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    if (!active) return;
    let stop = false;
    const tick = async () => {
      try {
        await ref.current();
      } catch {}
      if (!stop) t = setTimeout(tick, ms);
    };
    let t = setTimeout(tick, ms);
    return () => {
      stop = true;
      clearTimeout(t);
    };
  }, [ms, active]);
}

export const fmt = (x: number | null | undefined, d = 4) => (x === null || x === undefined || !Number.isFinite(x) ? "–" : Math.abs(x) !== 0 && (Math.abs(x) < 1e-3 || Math.abs(x) >= 1e5) ? x.toExponential(2) : x.toFixed(d));
