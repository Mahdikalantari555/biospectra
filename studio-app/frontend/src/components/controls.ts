/** Registry-driven parameter controls with constraint modes, free-param tag chips, and lab state sync. */

import type {
  ParameterDefinition,
  ParameterMode,
  ParameterSetting,
} from "../api/types";
import { getLabState, setLabState, type SettingsMap } from "../app/state";
import { fa } from "../i18n/fa";
import "../styles/labs.css";
import { escapeHtml } from "./ui";

export interface ParamState extends ParameterDefinition {
  value: number;
  mode: ParameterMode;
  lower: number;
  upper: number;
  prior_mean: number;
  prior_std: number;
}

export type SettingsPayload = Record<string, ParameterSetting>;

export function loadParams(definitions: ParameterDefinition[]): ParamState[] {
  return definitions.map((item) => ({
    ...item,
    value: item.default,
    mode: "fixed",
    lower: item.minimum,
    upper: item.maximum,
    prior_mean: item.default,
    prior_std: Math.max((item.maximum - item.minimum) / 10, 1e-6),
  }));
}

export function toSettings(params: ParamState[]): SettingsPayload {
  const payload: SettingsPayload = {};
  for (const item of params) {
    const setting: ParameterSetting = { value: item.value, mode: item.mode };
    if (item.mode === "bounded") {
      setting.lower = item.lower;
      setting.upper = item.upper;
    }
    if (item.mode === "prior") {
      setting.prior_mean = item.prior_mean;
      setting.prior_std = item.prior_std;
    }
    payload[item.id] = setting;
  }
  return payload;
}

/** Apply a saved/rerun ParameterSetting preset onto `params` in place (clamped safely to bounds). */
export function applySettingsPreset(
  params: ParamState[],
  preset: SettingsMap | null | undefined,
): boolean {
  if (!preset || typeof preset !== "object") return false;
  let applied = false;
  for (const item of params) {
    const raw = preset[item.id];
    if (!raw || typeof raw !== "object") continue;
    if (typeof raw.value === "number" && Number.isFinite(raw.value)) {
      item.value = Math.min(item.maximum, Math.max(item.minimum, raw.value));
      applied = true;
    }
    if (
      raw.mode === "fixed" ||
      raw.mode === "free" ||
      raw.mode === "bounded" ||
      raw.mode === "prior"
    ) {
      item.mode = raw.mode;
      applied = true;
    }
    if (typeof raw.lower === "number" && Number.isFinite(raw.lower)) {
      item.lower = Math.min(item.maximum, Math.max(item.minimum, raw.lower));
    }
    if (typeof raw.upper === "number" && Number.isFinite(raw.upper)) {
      item.upper = Math.min(item.maximum, Math.max(item.minimum, raw.upper));
    }
    if (item.lower > item.upper) {
      item.lower = item.minimum;
      item.upper = item.maximum;
    }
    if (typeof raw.prior_mean === "number" && Number.isFinite(raw.prior_mean)) {
      item.prior_mean = Math.min(item.maximum, Math.max(item.minimum, raw.prior_mean));
    }
    if (typeof raw.prior_std === "number" && Number.isFinite(raw.prior_std) && raw.prior_std > 0) {
      item.prior_std = raw.prior_std;
    }
  }
  return applied;
}

/** Copy current parameter settings into shared app state for cross-view continuity. */
export function syncSettingsToLab(params: ParamState[]): void {
  setLabState({ settings: toSettings(params) });
}

/** Restore saved settings from shared app state when present. */
export function restoreSettingsFromLab(params: ParamState[]): boolean {
  return applySettingsPreset(params, getLabState().settings);
}

/** Reset every parameter back to its registry default and fixed mode. */
export function resetParams(params: ParamState[], freeIds: string[] = []): void {
  const freeSet = new Set(freeIds);
  for (const item of params) {
    item.value = item.default;
    item.mode = freeSet.has(item.id) ? "free" : "fixed";
    item.lower = item.minimum;
    item.upper = item.maximum;
    item.prior_mean = item.default;
    item.prior_std = Math.max((item.maximum - item.minimum) / 10, 1e-6);
  }
}

/** Return IDs of all non-fixed parameters (free, bounded, prior). */
export function getFreeParamIds(params: ParamState[]): string[] {
  return params.filter((item) => item.mode !== "fixed").map((item) => item.id);
}

export interface FreeChipBarOptions {
  label?: string;
  onChange: () => void;
  showCount?: boolean;
  syncLab?: boolean;
}

/** Render quick toggle tag chips for switching parameters between free and fixed. */
export function renderFreeParamChips(
  container: HTMLElement,
  params: ParamState[],
  options: FreeChipBarOptions,
): void {
  const freeCount = getFreeParamIds(params).length;
  const label = options.label ?? fa.controls.freeCount;
  const showCount = options.showCount !== false;

  container.classList.add("free-chip-bar");
  container.innerHTML = `
    <div class="free-chip-bar-head">
      <span>${escapeHtml(label)}</span>
      ${
        showCount
          ? `<span class="free-chip-meta"><span class="num">${freeCount}</span> ${escapeHtml(fa.controls.freeCount)}</span>`
          : ""
      }
    </div>
    <div class="chip-group" role="group" aria-label="${escapeHtml(label)}">
      ${params
        .map((item) => {
          const isFree = item.mode === "free";
          const isConstrained = item.mode === "bounded" || item.mode === "prior";
          const cls = isFree
            ? "chip active"
            : isConstrained
              ? "chip chip-constrained"
              : "chip";
          const badge = isConstrained
            ? `<span class="chip-badge">${escapeHtml(fa.modes[item.mode])}</span>`
            : "";
          return `<button type="button" class="${cls}" data-free-chip="${escapeHtml(item.id)}" aria-pressed="${item.mode !== "fixed"}" title="${escapeHtml(item.label_fa)} (${escapeHtml(item.unit)})">${escapeHtml(item.symbol)}${badge}</button>`;
        })
        .join("")}
    </div>`;

  container.querySelectorAll<HTMLButtonElement>("[data-free-chip]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.freeChip;
      const item = params.find((p) => p.id === id);
      if (!item) return;
      item.mode = item.mode === "fixed" ? "free" : "fixed";
      if (options.syncLab) syncSettingsToLab(params);
      renderFreeParamChips(container, params, options);
      options.onChange();
    });
  });
}

function stepFor(item: ParameterDefinition): number {
  const span = item.maximum - item.minimum;
  if (span <= 0.1) return 0.0001;
  if (span <= 1) return 0.001;
  if (span <= 20) return 0.01;
  return 0.1;
}

const GROUP_ORDER = ["leaf", "canopy", "geometry", "soil"];

/** Parameters hidden behind the "advanced" toggle by default.
 * Shown by default: n, cab, lai, lidfa, tts — the quick-start set. */
export const ADVANCED_IDS: ReadonlySet<string> = new Set([
  "car",
  "cbrown",
  "cw",
  "cm",
  "ant",
  "hspot",
  "tto",
  "psi",
  "rsoil",
  "psoil",
]);

export interface ControlsOptions {
  /** Show only these groups (default: all). */
  groups?: string[];
  /** Include the quick free-parameter tag chips bar above groups (default: false). */
  showFreeChips?: boolean;
  /** Sync edits back into shared app state (`lab.settings`) automatically (default: false). */
  syncLab?: boolean;
  on_change: () => void;
}

/** Render grouped controls into `container` and bind events. */
export function renderControls(
  container: HTMLElement,
  params: ParamState[],
  options: ControlsOptions,
): void {
  const allowed = options.groups ? new Set(options.groups) : null;
  const groups = new Map<string, ParamState[]>();
  for (const item of params) {
    if (allowed && !allowed.has(item.model_group)) continue;
    const list = groups.get(item.model_group) ?? [];
    list.push(item);
    groups.set(item.model_group, list);
  }
  const ordered = [...groups.entries()].sort(
    (a, b) =>
      (GROUP_ORDER.indexOf(a[0]) + 1 || 99) - (GROUP_ORDER.indexOf(b[0]) + 1 || 99),
  );

  const showAdvanced = container.dataset.showAdvanced === "true";
  const visibleParams = ordered.flatMap(([, items]) => items);

  container.innerHTML = `
    ${options.showFreeChips ? `<div data-controls-chips></div>` : ""}
    <button type="button" class="text-button advanced-toggle" data-advanced-toggle
            aria-expanded="${showAdvanced}">${
      showAdvanced ? fa.controls.hideAdvanced : fa.controls.showAdvanced
    }</button>
    ${ordered
      .map(
        ([group, items]) => `
      <section class="parameter-group">
        <h3>${fa.groups[group as keyof typeof fa.groups] ?? escapeHtml(group)}</h3>
        ${items.map((item) => controlHtml(item)).join("")}
      </section>`,
      )
      .join("")}`;

  const chipsBox = container.querySelector<HTMLElement>("[data-controls-chips]");

  const notifyChange = (): void => {
    if (options.syncLab) syncSettingsToLab(params);
    options.on_change();
  };

  const sync = (item: ParamState): void => {
    const slider = container.querySelector<HTMLInputElement>(`#r-${item.id}`);
    const number = container.querySelector<HTMLInputElement>(`#n-${item.id}`);
    const modeSelect = container.querySelector<HTMLSelectElement>(`#mode-${item.id}-select`);
    const paramBox = container.querySelector<HTMLElement>(`#param-${item.id}`);
    if (slider) slider.value = String(item.value);
    if (number) number.value = String(item.value);
    if (modeSelect) modeSelect.value = item.mode;
    if (paramBox) paramBox.dataset.active = item.mode !== "fixed" ? "1" : "0";
    refreshExtraFields(container, item);
  };

  const renderEmbeddedChips = (): void => {
    if (!chipsBox) return;
    renderFreeParamChips(chipsBox, visibleParams, {
      label: fa.controls.freeCount,
      syncLab: options.syncLab,
      onChange: () => {
        for (const item of visibleParams) sync(item);
        options.on_change();
      },
    });
  };
  renderEmbeddedChips();

  container
    .querySelector<HTMLButtonElement>("[data-advanced-toggle]")
    ?.addEventListener("click", (event) => {
      const button = event.currentTarget as HTMLButtonElement;
      const next = container.dataset.showAdvanced !== "true";
      container.dataset.showAdvanced = String(next);
      button.setAttribute("aria-expanded", String(next));
      button.textContent = next ? fa.controls.hideAdvanced : fa.controls.showAdvanced;
    });

  for (const item of visibleParams) {
    const slider = container.querySelector<HTMLInputElement>(`#r-${item.id}`);
    const number = container.querySelector<HTMLInputElement>(`#n-${item.id}`);
    const mode = container.querySelector<HTMLSelectElement>(`#mode-${item.id}-select`);
    const lower = container.querySelector<HTMLInputElement>(
      `#mode-${item.id} [data-role="lower"]`,
    );
    const upper = container.querySelector<HTMLInputElement>(
      `#mode-${item.id} [data-role="upper"]`,
    );
    const pmean = container.querySelector<HTMLInputElement>(
      `#mode-${item.id} [data-role="prior-mean"]`,
    );
    const pstd = container.querySelector<HTMLInputElement>(
      `#mode-${item.id} [data-role="prior-std"]`,
    );

    slider?.addEventListener("input", () => {
      item.value = Number(slider.value);
      if (number) number.value = String(item.value);
      notifyChange();
    });
    number?.addEventListener("change", () => {
      const raw = Number(number.value);
      item.value = Number.isFinite(raw)
        ? Math.min(item.maximum, Math.max(item.minimum, raw))
        : item.value;
      sync(item);
      notifyChange();
    });
    mode?.addEventListener("change", () => {
      item.mode = mode.value as ParameterMode;
      if (item.mode === "bounded") {
        item.lower = Math.max(item.minimum, Math.min(item.lower, item.value));
        item.upper = Math.min(item.maximum, Math.max(item.upper, item.value));
      }
      if (item.mode === "prior") {
        item.prior_mean = item.value;
      }
      // An advanced parameter the user actually touched stays visible.
      const paramBox = container.querySelector<HTMLElement>(`#param-${item.id}`);
      if (paramBox) paramBox.dataset.active = item.mode !== "fixed" ? "1" : "0";
      refreshExtraFields(container, item);
      renderEmbeddedChips();
      notifyChange();
    });
    lower?.addEventListener("change", () => {
      const raw = Number(lower.value);
      if (Number.isFinite(raw)) item.lower = Math.min(item.maximum, Math.max(item.minimum, raw));
      refreshExtraFields(container, item);
      notifyChange();
    });
    upper?.addEventListener("change", () => {
      const raw = Number(upper.value);
      if (Number.isFinite(raw)) item.upper = Math.min(item.maximum, Math.max(item.minimum, raw));
      refreshExtraFields(container, item);
      notifyChange();
    });
    pmean?.addEventListener("change", () => {
      const raw = Number(pmean.value);
      if (Number.isFinite(raw)) item.prior_mean = Math.min(item.maximum, Math.max(item.minimum, raw));
      notifyChange();
    });
    pstd?.addEventListener("change", () => {
      const raw = Number(pstd.value);
      if (Number.isFinite(raw) && raw > 0) item.prior_std = raw;
      notifyChange();
    });
  }
}

function refreshExtraFields(container: HTMLElement, item: ParamState): void {
  const box = container.querySelector<HTMLElement>(`#mode-${item.id}`);
  if (!box) return;
  box.dataset.mode = item.mode;
  const lower = box.querySelector<HTMLInputElement>(`input[data-role="lower"]`);
  const upper = box.querySelector<HTMLInputElement>(`input[data-role="upper"]`);
  const pmean = box.querySelector<HTMLInputElement>(`input[data-role="prior-mean"]`);
  const pstd = box.querySelector<HTMLInputElement>(`input[data-role="prior-std"]`);
  if (lower) lower.value = String(item.lower);
  if (upper) upper.value = String(item.upper);
  if (pmean) pmean.value = String(item.prior_mean);
  if (pstd) pstd.value = String(item.prior_std);
}

function controlHtml(item: ParamState): string {
  const step = stepFor(item);
  return `
    <div class="parameter" id="param-${item.id}"${
      ADVANCED_IDS.has(item.id) ? ' data-advanced="1"' : ""
    }${item.mode !== "fixed" ? ' data-active="1"' : ""}>
      <div class="parameter-label">
        <label for="r-${item.id}">
          <strong>${escapeHtml(item.symbol)}</strong>
          <span>${escapeHtml(item.label_fa)}</span>
        </label>
        <input class="number-input" id="n-${item.id}" type="number"
               min="${item.minimum}" max="${item.maximum}" step="${step}" value="${item.value}">
      </div>
      <input id="r-${item.id}" type="range" min="${item.minimum}" max="${item.maximum}"
             step="${step}" value="${item.value}">
      <div class="parameter-meta">
        <span class="ltr num">${item.minimum} – ${item.maximum}</span>
        <span class="ltr">${escapeHtml(item.unit)}</span>
      </div>
      <div class="parameter-constraints" id="mode-${item.id}" data-mode="${item.mode}">
        <select id="mode-${item.id}-select" class="mode-select" aria-label="${fa.common.mode}">
          <option value="fixed" ${item.mode === "fixed" ? "selected" : ""}>${fa.modes.fixed}</option>
          <option value="free" ${item.mode === "free" ? "selected" : ""}>${fa.modes.free}</option>
          <option value="bounded" ${item.mode === "bounded" ? "selected" : ""}>${fa.modes.bounded}</option>
          <option value="prior" ${item.mode === "prior" ? "selected" : ""}>${fa.modes.prior}</option>
        </select>
        <span class="constraint-fields" data-role="bounded">
          <input data-role="lower" type="number" step="${step}" value="${item.lower}" title="${fa.workbench.boundFields}">
          <span>…</span>
          <input data-role="upper" type="number" step="${step}" value="${item.upper}" title="${fa.workbench.boundFields}">
        </span>
        <span class="constraint-fields" data-role="prior">
          <input data-role="prior-mean" type="number" step="${step}" value="${item.prior_mean}" title="${fa.workbench.priorFields}">
          <span>±</span>
          <input data-role="prior-std" type="number" step="${step}" value="${item.prior_std}" title="${fa.workbench.priorFields}">
        </span>
      </div>
    </div>`;
}
