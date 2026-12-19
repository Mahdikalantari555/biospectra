/** Shared lab state: the synthetic observation bridges views. */

import type { ObservationInput } from "../api/types";

export interface LabState {
  observation: ObservationInput | null;
  fingerprint: string | null;
  truth: Record<string, number> | null;
  lastInversionRunId: string | null;
}

let state: LabState = {
  observation: null,
  fingerprint: null,
  truth: null,
  lastInversionRunId: null,
};

const listeners = new Set<(state: LabState) => void>();

export function getLabState(): LabState {
  return state;
}

export function setLabState(patch: Partial<LabState>): void {
  state = { ...state, ...patch };
  for (const listener of listeners) listener(state);
}

export function subscribeLab(listener: (state: LabState) => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
