/** Workbench: registry controls, debounced live simulation, scenarios. */

import { api } from "../api/client";
import type { ParameterDefinition, Spectrum } from "../api/types";
import { InteractiveLineChart, type Series } from "../components/charts";
import {
  loadParams,
  renderControls,
  toSettings,
  type ParamState,
} from "../components/controls";
import { errorMessage, escapeHtml, setBanner } from "../components/ui";
import { fa } from "../i18n/fa";
import { createSequencer } from "../utils/debounce";
import { getLabState } from "../app/state";

interface Scenario {
  name: string;
  spectrum: Spectrum;
}

const DEBOUNCE_MS = 250;

export async function renderWorkbench(container: HTMLElement): Promise<void> {
  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">PHYSICS-BASED RETRIEVAL</p>
        <h1>${fa.workbench.heading}</h1>
        <p class="subhead">${fa.workbench.debounceHint}</p>
      </div>
      <div class="view-actions">
        <button id="add-scenario" class="secondary-button">${fa.workbench.addScenario}</button>
        <button id="clear-scenarios" class="text-button">${fa.workbench.clearScenarios}</button>
      </div>
    </div>
    <div id="banner" class="notice info"></div>
    <div class="workspace">
      <aside class="panel parameter-panel">
        <div class="panel-heading">
          <h2>${fa.workbench.heading}</h2>
          <button id="reset" class="text-button">${fa.common.reset}</button>
        </div>
        <div id="controls"></div>
      </aside>
      <section class="panel spectrum-panel">
        <div class="panel-heading">
          <h2>${fa.workbench.spectrum}</h2>
          <span class="unit-tag">Reflectance</span>
        </div>
        <div id="chart" class="chart-wrap"><div class="chart-placeholder">…</div></div>
        <div id="scenario-legend" class="scenario-legend"></div>
        <div class="panel-heading residual-heading">
          <h2>${fa.workbench.residual}</h2>
        </div>
        <div id="residual-chart" class="chart-wrap compact"></div>
      </section>
    </div>`;

  const banner = container.querySelector<HTMLElement>("#banner")!;
  const controlsBox = container.querySelector<HTMLElement>("#controls")!;
  const chartBox = container.querySelector<HTMLElement>("#chart")!;
  const residualBox = container.querySelector<HTMLElement>("#residual-chart")!;
  const legendBox = container.querySelector<HTMLElement>("#scenario-legend")!;

  let params: ParamState[] = [];
  const scenarios: Scenario[] = [];
  let latest: Spectrum | null = null;

  const sequencer = createSequencer(DEBOUNCE_MS);

  // Zoom / pan / crosshair tools (mouse wheel, drag, double-click, toolbar).
  const mainChart = new InteractiveLineChart(chartBox, {
    xLabel: "طول موج (nm)",
    yLabel: "بازتابندگی",
    yDomain: [0, 1],
    height: 340,
  });
  const residualChart = new InteractiveLineChart(residualBox, {
    xLabel: "طول موج (nm)",
    horizontalLine: 0,
    height: 190,
  });
  residualChart.setSeries([], fa.workbench.noObservation);

  const drawMain = (): void => {
    const series: Series[] = [];
    scenarios.forEach((scenario, index) => {
      series.push({
        label: scenario.name,
        color: ["#7cc4ff", "#f3c879", "#c792ea"][index % 3],
        points: scenario.spectrum.wavelength_nm.map((x, i) => ({
          x,
          y: scenario.spectrum.reflectance[i] ?? 0,
        })),
      });
    });
    if (latest) {
      series.push({
        label: "شبیه‌سازی فعلی",
        color: "#39d98a",
        points: latest.wavelength_nm.map((x, i) => ({
          x,
          y: latest!.reflectance[i] ?? 0,
        })),
      });
    }
    mainChart.setSeries(series);
    legendBox.innerHTML = scenarios
      .map((scenario) => `<span class="legend-chip">${escapeHtml(scenario.name)}</span>`)
      .join("");
  };

  const drawResidual = (): void => {
    const lab = getLabState();
    if (!latest || !lab.observation || lab.observation.kind !== "spectrum" || !lab.observation.wavelength_nm) {
      residualChart.setSeries([], fa.workbench.noObservation);
      return;
    }
    const observedX = lab.observation.wavelength_nm;
    const observedY = lab.observation.reflectance ?? [];
    const residual = observedX.map((x, i) => {
      const simulated = interpolate(latest!, x);
      return { x, y: simulated - (observedY[i] ?? 0) };
    });
    residualChart.setSeries([{ label: "باقی‌مانده", points: residual, color: "#f3c879" }]);
  };

  const simulate = (): void => {
    sequencer.schedule(
      () => api.forward(toSettings(params)),
      (spectrum) => {
        latest = spectrum;
        setBanner(banner, "success", "شبیه‌سازی با موفقیت انجام شد.");
        drawMain();
        drawResidual();
      },
      (error) => setBanner(banner, "error", errorMessage(error)),
    );
  };

  const settingsChanged = (): void => {
    setBanner(banner, "info", "در حال به‌روزرسانی…");
    simulate();
  };

  const reset = (): void => {
    for (const item of params) {
      item.value = item.default;
      item.mode = "fixed";
      item.lower = item.minimum;
      item.upper = item.maximum;
      item.prior_mean = item.default;
    }
    renderControls(controlsBox, params, { on_change: settingsChanged });
    simulate();
  };

  container.querySelector("#reset")?.addEventListener("click", reset);
  container.querySelector("#add-scenario")?.addEventListener("click", () => {
    if (!latest) return;
    scenarios.push({ name: `سناریو ${scenarios.length + 1}`, spectrum: latest });
    if (scenarios.length > 3) scenarios.shift();
    drawMain();
  });
  container.querySelector("#clear-scenarios")?.addEventListener("click", () => {
    scenarios.length = 0;
    drawMain();
  });

  try {
    const registry = await api.parameters();
    params = loadParams(registry.parameters as ParameterDefinition[]);
    renderControls(controlsBox, params, { on_change: settingsChanged });
    setBanner(banner, "info", `${fa.workbench.simulate} — ${registry.registry_version}`);
    simulate();
  } catch (error) {
    setBanner(banner, "error", errorMessage(error));
  }
}

function interpolate(spectrum: Spectrum, x: number): number {
  const xs = spectrum.wavelength_nm;
  const ys = spectrum.reflectance;
  if (xs.length === 0) return 0;
  if (x <= xs[0]) return ys[0] ?? 0;
  if (x >= xs[xs.length - 1]) return ys[xs.length - 1] ?? 0;
  let lo = 0;
  let hi = xs.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (xs[mid] <= x) lo = mid;
    else hi = mid;
  }
  const t = (x - xs[lo]) / ((xs[hi] ?? xs[lo]) - xs[lo] || 1);
  return (ys[lo] ?? 0) + t * ((ys[hi] ?? ys[lo]) - (ys[lo] ?? 0));
}
