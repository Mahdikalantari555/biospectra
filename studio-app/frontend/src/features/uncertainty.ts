/** Uncertainty view: sensitivity, conditioning, correlations, multi-start,
 * profile likelihood — all labelled as method-specific local diagnostics. */

import { api, type SettingsPayload } from "../api/client";
import type {
  Diagnostics,
  MultistartResult,
  ObservationInput,
  ProfileResult,
} from "../api/types";
import { barChart, heatmap, lineChart } from "../components/charts";
import { errorMessage, fmt, setBanner, table, warnList } from "../components/ui";
import { fa } from "../i18n/fa";
import { getLabState, setLabState } from "../app/state";

export async function renderUncertainty(container: HTMLElement): Promise<void> {
  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">SENSITIVITY &amp; IDENTIFIABILITY</p>
        <h1>${fa.uncertainty.heading}</h1>
        <p class="subhead">${fa.uncertainty.description}</p>
      </div>
      <div class="view-actions uncertainty-form">
        <label>${fa.synthetic.noise}
          <input id="noise" type="number" min="0" max="0.2" step="0.001" value="0.004">
        </label>
        <label>${fa.common.seed}
          <input id="seed" type="number" min="0" step="1" value="7">
        </label>
        <label>${fa.uncertainty.nStarts}
          <input id="starts" type="number" min="2" max="60" step="1" value="8">
        </label>
        <label>${fa.uncertainty.profileParam}
          <select id="profile-param"><option value="cab">Cab</option><option value="lai">LAI</option></select>
        </label>
        <button id="analyze" class="primary-button">${fa.uncertainty.analyze}</button>
      </div>
    </div>
    <div id="banner" class="notice info"></div>
    <div class="lab-grid">
      <aside class="panel">
        <div class="panel-heading"><h2>${fa.uncertainty.conditioning}</h2></div>
        <div id="conditioning" class="chart-wrap"><div class="chart-placeholder">—</div></div>
        <div class="panel-heading"><h2>${fa.uncertainty.sensitivity}</h2></div>
        <div id="sensitivity" class="chart-wrap"><div class="chart-placeholder">—</div></div>
      </aside>
      <div class="stack">
        <section class="panel">
          <div class="panel-heading"><h2>${fa.uncertainty.correlations}</h2></div>
          <div id="correlation" class="chart-wrap"><div class="chart-placeholder">—</div></div>
          <div id="diag-warnings"></div>
        </section>
        <section class="panel">
          <div class="panel-heading"><h2>${fa.uncertainty.multistart}</h2></div>
          <div id="multistart">—</div>
        </section>
        <section class="panel">
          <div class="panel-heading"><h2>${fa.uncertainty.profile}</h2></div>
          <div id="profile" class="chart-wrap"><div class="chart-placeholder">—</div></div>
          <div id="profile-info"></div>
        </section>
      </div>
    </div>`;

  const banner = container.querySelector<HTMLElement>("#banner")!;

  const ensureObservation = async (): Promise<{ observation: ObservationInput; settings: SettingsPayload }> => {
    const settings = await defaultSettings();
    const lab = getLabState();
    if (lab.observation && lab.observation.kind === "spectrum") {
      return { observation: lab.observation, settings };
    }
    const noise = Number(container.querySelector<HTMLInputElement>("#noise")?.value ?? 0);
    const seed = Number(container.querySelector<HTMLInputElement>("#seed")?.value ?? 0);
    const response = await api.synthetic({
      settings,
      kind: "spectrum",
      noise_sigma: noise,
      seed,
      label: "uncertainty-baseline",
    });
    const observation: ObservationInput = {
      kind: "spectrum",
      wavelength_nm: response.wavelength_nm,
      reflectance: response.values,
      label: "uncertainty-baseline",
      source: response.meta,
    };
    setLabState({ observation, fingerprint: response.fingerprint, truth: null });
    return { observation, settings };
  };

  const analyze = async (): Promise<void> => {
    const button = container.querySelector<HTMLButtonElement>("#analyze");
    if (button) button.disabled = true;
    setBanner(banner, "info", "در حال تحلیل حساسیت و عدم‌قطعیت…");
    try {
      const { observation, settings } = await ensureObservation();
      const truth = getLabState().truth;
      const estimates = truth
        ? Object.fromEntries(
            Object.entries(truth).filter(
              ([id]) => settings[id] && settings[id].mode !== "fixed",
            ),
          )
        : undefined;

      const diagnostics = (
        await api.diagnostics({
          observation,
          settings,
          estimates: estimates as Record<string, number> | undefined,
        })
      ).diagnostics;
      renderDiagnostics(diagnostics);

      const nStarts = Number(container.querySelector<HTMLInputElement>("#starts")?.value ?? 8);
      const paramId = container.querySelector<HTMLSelectElement>("#profile-param")?.value ?? "cab";
      const record = await api.uncertainty({
        observation,
        settings,
        analyses: ["multistart", "profile"],
        multistart: { n_starts: nStarts, seed: 3 },
        profile: { parameter_ids: [paramId], n_steps: 11, threshold: 1.0 },
        optimizer: { algorithm: "local", max_nfev: 100 },
        wait: true,
      });
      if (record.state !== "succeeded" || !record.result) {
        throw new Error(record.error?.message ?? record.message);
      }
      const result = record.result as {
        multistart: MultistartResult;
        profiles: Record<string, ProfileResult>;
      };
      renderMultistart(result.multistart);
      const profile = result.profiles[paramId];
      if (profile) renderProfile(profile);
      setBanner(
        banner,
        "success",
        "تحلیل انجام شد. تمام بازه‌ها روش‌محورند و توزیع پسین محسوب نشده است.",
      );
    } catch (error) {
      setBanner(banner, "error", errorMessage(error));
    } finally {
      if (button) button.disabled = false;
    }
  };

  function renderDiagnostics(diagnostics: Diagnostics): void {
    container.querySelector("#conditioning")!.innerHTML = `
      <div class="metrics-row">
        <span class="metric"><b>رتبه</b>${diagnostics.rank} / ${diagnostics.n_free}</span>
        <span class="metric"><b>شرط</b>${
          diagnostics.condition_number_infinite ? "∞" : fmt(diagnostics.condition_number, 2)
        }</span>
        <span class="metric"><b>مشاهده‌ها</b>${diagnostics.n_observations}</span>
      </div>
      <p class="muted">${String(diagnostics.labels.identifiability ?? "")}</p>`;
    container.querySelector("#sensitivity")!.innerHTML = barChart(
      diagnostics.parameters.map((item) => ({
        label: item.symbol,
        value: item.relative_sensitivity,
        highlight: item.weak,
      })),
    );
    const labels = diagnostics.parameters.map((item) => item.symbol);
    const matrix = labels.map((row) =>
      labels.map((col) => diagnostics.correlation[row]?.[col] ?? null),
    );
    container.querySelector("#correlation")!.innerHTML = heatmap(labels, matrix);
    container.querySelector("#diag-warnings")!.innerHTML =
      warnList(diagnostics.warnings) ?? "";
  }

  function renderMultistart(payload: MultistartResult): void {
    const rows = Object.entries(payload.dispersion).map(([id, stats]) => [
      id,
      fmt(stats.mean, 4),
      fmt(stats.std, 4),
      fmt(stats.min, 4),
      fmt(stats.max, 4),
    ]);
    container.querySelector("#multistart")!.innerHTML = `
      <div class="metrics-row">
        <span class="metric"><b>موفقیت</b>${payload.n_successful} / ${payload.n_starts}</span>
        <span class="metric"><b>نرخ</b>${fmt(payload.success_rate * 100, 0)}٪</span>
      </div>
      ${table(["پارامتر", "میانگین", "انحراف معیار", "کف", "سقف"], rows)}
      <p class="label-note">${escape(payload.labels.uncertainty ?? "")}</p>
      ${warnList(payload.warnings)}`;
  }

  function renderProfile(payload: ProfileResult): void {
    const series = payload.grid.map((point, index) => ({
      x: point.value,
      y: payload.delta[index] ?? 0,
    }));
    container.querySelector("#profile")!.innerHTML = lineChart(
      [{ label: `Δهدف ${payload.parameter_id}`, points: series, color: "#39d98a" }],
      {
        xLabel: payload.parameter_id,
        yLabel: "Δobjective",
        horizontalLine: payload.threshold_ssr,
        height: 260,
      },
    );
    container.querySelector("#profile-info")!.innerHTML = `
      <div class="metrics-row">
        <span class="metric"><b>${fa.uncertainty.interval}</b>[${fmt(payload.interval[0], 3)}, ${fmt(
          payload.interval[1],
          3,
        )}]</span>
        <span class="metric"><b>${fa.uncertainty.closed}</b>${payload.interval_closed ? "✓" : fa.uncertainty.open}</span>
        <span class="metric"><b>σ² منبع</b>${escape(payload.sigma2_source ?? "—")}</span>
      </div>
      <p class="label-note">${escape(payload.labels.interval ?? "")}</p>
      ${warnList(payload.warnings)}`;
  }

  container.querySelector("#analyze")?.addEventListener("click", () => void analyze());

  try {
    await api.health();
    setBanner(banner, "info", fa.uncertainty.description);
  } catch (error) {
    setBanner(banner, "error", errorMessage(error));
  }
}

let cachedSettings: SettingsPayload | null = null;

/** cab + LAI free, everything else fixed — a small identifiable scenario. */
async function defaultSettings(): Promise<SettingsPayload> {
  if (cachedSettings) return cachedSettings;
  const registry = await api.parameters();
  const payload: SettingsPayload = {};
  for (const definition of registry.parameters) {
    payload[definition.id] = {
      value: definition.default,
      mode: definition.id === "cab" || definition.id === "lai" ? "free" : "fixed",
    };
  }
  cachedSettings = payload;
  return payload;
}

function escape(text: string): string {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
