/** Registry-driven parameter controls with constraint modes. */

import type {
  ParameterDefinition,
  ParameterMode,
  ParameterSetting,
} from "../api/types";
import { fa } from "../i18n/fa";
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
  container.innerHTML = `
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

  container
    .querySelector<HTMLButtonElement>("[data-advanced-toggle]")
    ?.addEventListener("click", (event) => {
      const button = event.currentTarget as HTMLButtonElement;
      const next = container.dataset.showAdvanced !== "true";
      container.dataset.showAdvanced = String(next);
      button.setAttribute("aria-expanded", String(next));
      button.textContent = next ? fa.controls.hideAdvanced : fa.controls.showAdvanced;
    });

  const sync = (item: ParamState): void => {
    const slider = container.querySelector<HTMLInputElement>(`#r-${item.id}`);
    const number = container.querySelector<HTMLInputElement>(`#n-${item.id}`);
    if (slider) slider.value = String(item.value);
    if (number) number.value = String(item.value);
    const modeBox = container.querySelector<HTMLElement>(`#mode-${item.id}`);
    if (modeBox) modeBox.dataset.mode = item.mode;
  };

  for (const item of params) {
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
      options.on_change();
    });
    number?.addEventListener("change", () => {
      const raw = Number(number.value);
      item.value = Number.isFinite(raw)
        ? Math.min(item.maximum, Math.max(item.minimum, raw))
        : item.value;
      sync(item);
      options.on_change();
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
      options.on_change();
    });
    lower?.addEventListener("change", () => {
      const raw = Number(lower.value);
      if (Number.isFinite(raw)) item.lower = raw;
      refreshExtraFields(container, item);
      options.on_change();
    });
    upper?.addEventListener("change", () => {
      const raw = Number(upper.value);
      if (Number.isFinite(raw)) item.upper = raw;
      refreshExtraFields(container, item);
      options.on_change();
    });
    pmean?.addEventListener("change", () => {
      const raw = Number(pmean.value);
      if (Number.isFinite(raw)) item.prior_mean = raw;
      options.on_change();
    });
    pstd?.addEventListener("change", () => {
      const raw = Number(pstd.value);
      if (Number.isFinite(raw) && raw > 0) item.prior_std = raw;
      options.on_change();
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
        <span>${item.minimum} – ${item.maximum}</span>
        <span>${escapeHtml(item.unit)}</span>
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


