/** Shared lab state: bridges observation, parameter settings, active jobs and reruns across views. */

import type { JobRecord, ObservationInput, ParameterSetting } from "../api/types";

export type SettingsMap = Record<string, ParameterSetting>;

export type RerunTarget =
  | "workbench"
  | "synthetic"
  | "uncertainty"
  | "experiments"
  | "satellite";

export interface RerunPreset {
  target: RerunTarget;
  runId?: string;
  kind?: string | null;
  title?: string;
  config?: Record<string, unknown>;
  settings?: SettingsMap;
  observation?: ObservationInput | null;
}

export interface LabState {
  observation: ObservationInput | null;
  fingerprint: string | null;
  truth: Record<string, number> | null;
  lastInversionRunId: string | null;
  settings: SettingsMap | null;
  activeSrfId: string | null;
  activeJobs: Record<string, JobRecord>;
  rerunPreset: RerunPreset | null;
}

const STORAGE_KEY = "biospectra_studio_ui_v1";
const TERMINAL_STATES = new Set(["succeeded", "failed", "cancelled"]);

interface PersistedSlice {
  observation?: ObservationInput | null;
  fingerprint?: string | null;
  truth?: Record<string, number> | null;
  lastInversionRunId?: string | null;
  settings?: SettingsMap | null;
  activeSrfId?: string | null;
}

function loadPersisted(): PersistedSlice {
  try {
    if (typeof sessionStorage === "undefined") return {};
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== "object") return {};
    return parsed as PersistedSlice;
  } catch {
    return {};
  }
}

function savePersisted(next: LabState): void {
  try {
    if (typeof sessionStorage === "undefined") return;
    const slice: PersistedSlice = {
      observation: next.observation,
      fingerprint: next.fingerprint,
      truth: next.truth,
      lastInversionRunId: next.lastInversionRunId,
      settings: next.settings,
      activeSrfId: next.activeSrfId,
    };
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(slice));
  } catch {
    // Storage quota exceeded or disabled — keep in-memory state working.
  }
}

const persisted = loadPersisted();

let state: LabState = {
  observation: persisted.observation ?? null,
  fingerprint: persisted.fingerprint ?? null,
  truth: persisted.truth ?? null,
  lastInversionRunId: persisted.lastInversionRunId ?? null,
  settings: persisted.settings ?? null,
  activeSrfId: persisted.activeSrfId ?? null,
  activeJobs: {},
  rerunPreset: null,
};

const listeners = new Set<(state: LabState) => void>();

function notify(): void {
  for (const listener of listeners) listener(state);
}

export function getLabState(): LabState {
  return state;
}

export function setLabState(patch: Partial<LabState>): void {
  state = { ...state, ...patch };
  if (
    "observation" in patch ||
    "fingerprint" in patch ||
    "truth" in patch ||
    "lastInversionRunId" in patch ||
    "settings" in patch ||
    "activeSrfId" in patch
  ) {
    savePersisted(state);
  }
  notify();
}

export function upsertActiveJob(job: JobRecord): void {
  const next = { ...state.activeJobs };
  if (TERMINAL_STATES.has(job.state)) {
    delete next[job.run_id];
  } else {
    next[job.run_id] = job;
  }
  state = { ...state, activeJobs: next };
  notify();
}

export function removeActiveJob(runId: string): void {
  if (!(runId in state.activeJobs)) return;
  const next = { ...state.activeJobs };
  delete next[runId];
  state = { ...state, activeJobs: next };
  notify();
}

export function setRerunPreset(preset: RerunPreset | null): void {
  state = { ...state, rerunPreset: preset };
  notify();
}

export function consumeRerunPreset(target?: RerunTarget): RerunPreset | null {
  const current = state.rerunPreset;
  if (!current) return null;
  if (target && current.target !== target) return null;
  state = { ...state, rerunPreset: null };
  notify();
  return current;
}

export function resetLabState(): void {
  state = {
    observation: null,
    fingerprint: null,
    truth: null,
    lastInversionRunId: null,
    settings: null,
    activeSrfId: null,
    activeJobs: {},
    rerunPreset: null,
  };
  savePersisted(state);
  notify();
}

export function subscribeLab(listener: (state: LabState) => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
