/** Synthetic lab: build a labelled synthetic observation and invert it. */

import { api, type SettingsPayload } from "../api/client";
import type { InversionResult, ParameterDefinition } from "../api/types";
import { InteractiveLineChart, type Series } from "../components/charts";
import {
  loadParams,
  renderControls,
  toSettings,
  type ParamState,
} from "../components/controls";
import {
  errorMessage,
  escapeHtml,
  fmt,
  setBanner,
  table,
  warnList,
} from "../components/ui";
import { fa } from "../i18n/fa";
import { setLabState } from "../app/state";

export async function renderSynthetic(container: HTMLElement): Promise<void> {
  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">SYNTHETIC RECOVERY</p>
        <h1>${fa.synthetic.heading}</h1>
        <p class="subhead">${fa.synthetic.description}</p>
      </div>
      <div class="view-actions">
        <button id="build" class="secondary-button">${fa.synthetic.build}</button>
        <button id="invert" class="primary-button">${fa.synthetic.invert}</button>
      </div>
    </div>
    <div id="banner" class="notice info"></div>
    <div class="lab-grid">
      <aside class="panel parameter-panel">
        <div class="panel-heading">
          <h2>${fa.synthetic.compare}</h2>
          <button id="reset" class="text-button">${fa.common.reset}</button>
        </div>
        <div class="noise-row">
          <label>${fa.synthetic.noise}
            <input id="noise" type="number" min="0" max="0.2" step="0.001" value="0.004">
          </label>
          <label>${fa.common.seed}
            <input id="seed" type="number" min="0" step="1" value="7">
          </label>
        </div>
        <div id="controls"></div>
      </aside>
      <div class="stack">
        <section class="panel">
          <div class="panel-heading"><h2>مشاهده مصنوعی vs بازیابی</h2><span class="unit-tag">Reflectance</span></div>
          <div id="chart" class="chart-wrap"><div class="chart-placeholder">${fa.synthetic.noObservation}</div></div>
        </section>
        <section class="panel" id="result-panels" hidden>
          <div class="panel-heading"><h2>${fa.synthetic.compare}</h2></div>
          <div id="compare-table"></div>
          <div class="metrics-row" id="metrics"></div>
          <div class="panel-heading"><h2>${fa.synthetic.identifiability}</h2></div>
          <div id="identifiability"></div>
          <div class="panel-heading"><h2>${fa.synthetic.warnings}</h2></div>
          <div id="warnings"></div>
        </section>
      </div>
    </div>`;

  const banner = container.querySelector<HTMLElement>("#banner")!;
  const controlsBox = container.querySelector<HTMLElement>("#controls")!;
  const chartBox = container.querySelector<HTMLElement>("#chart")!;
  const resultPanels = container.querySelector<HTMLElement>("#result-panels")!;

  let params: ParamState[] = [];
  let observation: { wavelength_nm: number[]; values: number[] } | null = null;
  let truth: Record<string, number> = {};
  let busy = false;

  const settings = (): SettingsPayload => toSettings(params);

  // Zoom / pan / crosshair tools on the signature plot.
  const chart = new InteractiveLineChart(chartBox, {
    xLabel: "طول موج (nm)",
    yLabel: "بازتابندگی / باقی‌مانده",
    height: 330,
  });
  chart.setSeries([], fa.synthetic.noObservation);

  const draw = (result?: InversionResult): void => {
    const obs = observation;
    if (!obs) return;
    const series: Series[] = [
      {
        label: "مشاهده مصنوعی",
        color: "#7cc4ff",
        dashed: true,
        points: obs.wavelength_nm.map((x, i) => ({
          x,
          y: obs.values[i] ?? 0,
        })),
      },
    ];
    if (result?.series) {
      series.push({
        label: "بازیابی‌شده",
        color: "#39d98a",
        points: obs.wavelength_nm.map((x, i) => ({
          x,
          y: result.series!.predicted[i] ?? 0,
        })),
      });
      series.push({
        label: "باقی‌مانده",
        color: "#f3c879",
        points: obs.wavelength_nm.map((x, i) => ({
          x,
          y: result.series!.residual[i] ?? 0,
        })),
      });
    }
    chart.setSeries(series);
  };

  const buildObservation = async (): Promise<void> => {
    if (busy) return;
    busy = true;
    try {
      const noise = Number(container.querySelector<HTMLInputElement>("#noise")?.value ?? 0);
      const seed = Number(container.querySelector<HTMLInputElement>("#seed")?.value ?? 0);
      const response = await api.synthetic({
        settings: settings(),
        kind: "spectrum",
        noise_sigma: noise,
        seed,
        label: "synthetic-lab",
      });
      if (!response.wavelength_nm) throw new Error("unexpected synthetic payload");
      observation = { wavelength_nm: response.wavelength_nm, values: response.values };
      truth = Object.fromEntries(params.map((item) => [item.id, item.value]));
      setLabState({
        observation: {
          kind: "spectrum",
          wavelength_nm: response.wavelength_nm,
          reflectance: response.values,
          label: "synthetic-lab",
          source: response.meta,
        },
        fingerprint: response.fingerprint,
        truth,
      });
      setBanner(
        banner,
        "success",
        `${fa.synthetic.built} ${response.meta.clipped_samples ? "(نویز برش‌خورده ثبت شد)" : ""}`,
      );
      draw();
      resultPanels.hidden = true;
    } catch (error) {
      setBanner(banner, "error", errorMessage(error));
    } finally {
      busy = false;
    }
  };

  const runInversion = async (): Promise<void> => {
    if (busy) return;
    if (!observation) {
      setBanner(banner, "warning", fa.synthetic.noObservation);
      return;
    }
    busy = true;
    const button = container.querySelector<HTMLButtonElement>("#invert");
    if (button) button.disabled = true;
    setBanner(banner, "info", "در حال اجرای وارون‌سازی…");
    try {
      const record = await api.inversion({
        observation: {
          kind: "spectrum",
          wavelength_nm: observation.wavelength_nm,
          reflectance: observation.values,
          source: { synthetic: true },
        },
        settings: settings(),
        optimizer: { algorithm: "hybrid", seed: 42, lut_samples: 60, top_k: 2, max_nfev: 150 },
        wait: true,
        compute_diagnostics: true,
        title: "بازیابی مصنوعی",
      });
      if (record.state !== "succeeded" || !record.result) {
        throw new Error(record.error?.message ?? record.message);
      }
      const result = record.result as unknown as InversionResult;
      setLabState({ lastInversionRunId: record.run_id, truth });
      renderResult(result, truth);
      draw(result);
      const warningCount = result.warnings.length;
      setBanner(
        banner,
        warningCount ? "warning" : "success",
        warningCount
          ? `وارون‌سازی با ${warningCount} هشدار انجام شد.`
          : "وارون‌سازی با موفقیت انجام شد.",
      );
    } catch (error) {
      setBanner(banner, "error", errorMessage(error));
    } finally {
      busy = false;
      if (button) button.disabled = false;
    }
  };

  function renderResult(result: InversionResult, truthValues: Record<string, number>): void {
    resultPanels.hidden = false;
    const rows = Object.entries(result.estimates).map(([id, value]) => {
      const definition = params.find((item) => item.id === id);
      const trueValue = truthValues[id];
      const error = trueValue !== undefined ? value - trueValue : NaN;
      return [
        definition?.symbol ?? id,
        fmt(trueValue, 3),
        fmt(value, 3),
        fmt(error, 3),
        definition?.unit ?? "",
      ];
    });
    container.querySelector("#compare-table")!.innerHTML = table(
      ["پارامتر", fa.common.truth, fa.common.estimate, fa.common.errorCol, fa.common.units],
      rows,
    );
    container.querySelector("#metrics")!.innerHTML = `
      <span class="metric"><b>RMSE</b>${fmt(result.metrics.rmse, 5)}</span>
      <span class="metric"><b>MAE</b>${fmt(result.metrics.mae, 5)}</span>
      <span class="metric"><b>هدف طیفی</b>${fmt(result.objective_components.spectral, 5)}</span>
      <span class="metric"><b>هدف پیشین</b>${fmt(result.objective_components.prior, 5)}</span>
      <span class="metric"><b>ارزیابی‌ها</b>${String(result.convergence.nfev ?? "—")}</span>
      <span class="metric"><b>${fa.common.algorithm}</b>${escapeHtml(result.algorithm)} · seed ${result.seed}</span>`;

    const diagnostics = result.diagnostics;
    const ident = container.querySelector("#identifiability")!;
    if (diagnostics && diagnostics.n_free) {
      ident.innerHTML = `
        <div class="metrics-row">
          <span class="metric"><b>رتبه</b>${diagnostics.rank} / ${diagnostics.n_free}</span>
          <span class="metric"><b>شرط ماتریس</b>${
            diagnostics.condition_number_infinite ? "∞" : fmt(diagnostics.condition_number, 2)
          }</span>
        </div>
        ${table(
          ["پارامتر", "حساسیت نسبی", "ضعیف؟"],
          diagnostics.parameters.map((item) => [
            item.symbol,
            fmt(item.relative_sensitivity, 4),
            item.weak ? "بله" : "خیر",
          ]),
        )}
        ${warnList([...diagnostics.warnings])}`;
    } else {
      ident.innerHTML = `<p class="muted">تشخیص شناسایی‌پذیری اجرا نشد.</p>`;
    }
    container.querySelector("#warnings")!.innerHTML =
      warnList(result.warnings) ?? `<p class="muted">بدون هشدار.</p>`;
  }

  container.querySelector("#build")?.addEventListener("click", () => void buildObservation());
  container.querySelector("#invert")?.addEventListener("click", () => void runInversion());
  container.querySelector("#reset")?.addEventListener("click", () => {
    for (const item of params) {
      item.value = item.default;
      item.mode = "fixed";
    }
    renderControls(controlsBox, params, { on_change: () => undefined });
    observation = null;
    resultPanels.hidden = true;
    chart.setSeries([], fa.synthetic.noObservation);
    setBanner(banner, "info", fa.synthetic.noObservation);
  });

  try {
    const registry = await api.parameters();
    params = loadParams(registry.parameters as ParameterDefinition[]);
    // Sensible starting point: cab/lai free so the scenario is identifiable.
    for (const item of params) {
      if (item.id === "cab" || item.id === "lai") item.mode = "free";
    }
    renderControls(controlsBox, params, { on_change: () => undefined });
    setBanner(banner, "info", fa.synthetic.description);
  } catch (error) {
    setBanner(banner, "error", errorMessage(error));
  }
}
