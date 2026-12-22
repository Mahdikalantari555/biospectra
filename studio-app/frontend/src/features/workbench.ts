/** Workbench: registry controls, SRF selection, CSV observation upload, live simulation, and direct async inversion. */

import { api, streamJob } from "../api/client";
import type {
  Algorithm,
  InversionResult,
  JobRecord,
  ObservationInput,
  ParameterDefinition,
  Spectrum,
  SrfSetInfo,
} from "../api/types";
import { showToast, type ViewDispose } from "../app/shell";
import {
  consumeRerunPreset,
  getLabState,
  removeActiveJob,
  setLabState,
  upsertActiveJob,
} from "../app/state";
import { InteractiveLineChart, type Series } from "../components/charts";
import {
  applySettingsPreset,
  getFreeParamIds,
  loadParams,
  renderControls,
  resetParams,
  restoreSettingsFromLab,
  syncSettingsToLab,
  toSettings,
  type ParamState,
} from "../components/controls";
import {
  errorMessage,
  escapeHtml,
  fmt,
  setBanner,
  stateBadge,
  table,
  warnList,
} from "../components/ui";
import { fa } from "../i18n/fa";
import "../styles/labs.css";
import { createSequencer } from "../utils/debounce";

interface Scenario {
  name: string;
  spectrum: Spectrum;
}

const DEBOUNCE_MS = 250;
const ALGORITHMS: Algorithm[] = ["hybrid", "lut", "local", "de", "anneal"];

function isAbort(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && error.name === "AbortError")
  );
}

function renderLogLines(logs: JobRecord["logs"]): string {
  return logs
    .slice(-14)
    .map(
      (entry) =>
        `<div class="log-line level-${escapeHtml(entry.level)}"><span class="log-ts" dir="ltr">[${escapeHtml(
          entry.ts.slice(11, 19),
        )}]</span> ${escapeHtml(entry.message)}</div>`,
    )
    .join("");
}

export async function renderWorkbench(container: HTMLElement): Promise<ViewDispose> {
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
    <div class="cw-cwc-strip" id="cw-cwc-strip"></div>
    <div class="srf-bar">
      <label for="srf-select">${fa.workbench.srfSelect}
        <select id="srf-select"><option value="">طیف پیوسته (بدون SRF)</option></select>
      </label>
      <span id="srf-authority" class="srf-authority-tag" hidden></span>
      <label id="exploratory-ack-wrap" class="exploratory-ack" hidden>
        <input id="exploratory-ack" type="checkbox">
        <span>اجرای وارون‌سازی با SRF اکتشافی را می‌پذیرم</span>
      </label>
    </div>
    <div id="srf-warning" class="caution-banner" hidden>
      <span aria-hidden="true">⚠</span>
      <span>${fa.science.exploratorySrf}</span>
    </div>
    <div class="workspace">
      <aside class="panel parameter-panel">
        <div class="panel-heading">
          <h2>${fa.workbench.heading}</h2>
          <button id="reset" class="text-button">${fa.common.reset}</button>
        </div>
        <div id="controls"></div>
      </aside>
      <div class="stack">
        <section class="panel spectrum-panel">
          <div class="panel-heading">
            <h2>${fa.workbench.spectrum}</h2>
            <span class="unit-tag">Reflectance</span>
          </div>
          <div class="upload-row">
            <label class="file-input-label">
              <span>${fa.workbench.uploadCsv}</span>
              <input id="csv-file" type="file" accept=".csv,.txt,text/csv,text/plain">
            </label>
            <span class="muted">${fa.workbench.csvHint}</span>
            <details class="csv-paste-details">
              <summary>چسباندن مستقیم متن CSV</summary>
              <textarea id="csv-text" class="csv-paste-box" placeholder="wavelength_nm,reflectance&#10;400,0.05&#10;550,0.12"></textarea>
              <div class="job-actions-row">
                <button id="parse-csv-text" type="button" class="secondary-button">بارگذاری متن CSV</button>
              </div>
            </details>
          </div>
          <div id="obs-summary" class="obs-summary-card" hidden>
            <div id="obs-meta"></div>
            <input id="obs-note" class="obs-note-input" type="text" placeholder="یادداشت / برچسب مشاهده…">
            <button id="clear-obs" type="button" class="text-button">${fa.common.delete}</button>
          </div>
          <div id="csv-warnings"></div>
          <div id="chart" class="chart-wrap"><div class="chart-placeholder">…</div></div>
          <div id="scenario-legend" class="scenario-legend"></div>
          <div class="panel-heading residual-heading">
            <h2>${fa.workbench.residual}</h2>
          </div>
          <div id="residual-chart" class="chart-wrap compact"></div>
        </section>

        <section class="panel">
          <div class="panel-heading">
            <h2>${fa.workbench.invert}</h2>
            <span id="stream-indicator" class="stream-pill" hidden>${fa.common.liveStream}</span>
          </div>
          <div class="inline-controls">
            <label>${fa.common.algorithm}
              <select id="inv-algorithm">
                ${ALGORITHMS.map((alg) => `<option value="${alg}">${alg}</option>`).join("")}
              </select>
            </label>
            <label>${fa.common.seed}
              <input id="inv-seed" type="number" min="0" step="1" value="42">
            </label>
            <label>LUT Samples
              <input id="inv-lut" type="number" min="10" max="5000" step="10" value="60">
            </label>
            <label>max_nfev
              <input id="inv-nfev" type="number" min="20" max="2000" step="10" value="150">
            </label>
            <button id="run-inversion" type="button" class="primary-button">${fa.workbench.invert}</button>
            <button id="cancel-inversion" type="button" class="btn-cancel" hidden>${fa.workbench.cancelJob}</button>
          </div>
          <div id="job-progress" class="job-progress" hidden>
            <div class="progress-track"><div id="progress-bar" class="progress-bar"></div></div>
            <div class="progress-meta">
              <span id="progress-text">—</span>
              <span id="job-state"></span>
            </div>
          </div>
          <div id="logs" class="log-view" hidden></div>

          <div id="inversion-results" class="invert-panel" hidden>
            <div class="panel-heading">
              <h3>نتیجه وارون‌سازی</h3>
              <span id="inv-exports" class="export-links"></span>
            </div>
            <div id="inv-metrics" class="metrics-row"></div>
            <div id="inv-estimates"></div>
            <div class="convergence-wrap">
              <div class="panel-heading">
                <h3>${fa.workbench.convergence}</h3>
              </div>
              <div id="convergence-chart" class="chart-wrap compact"></div>
            </div>
            <div id="inv-warnings"></div>
          </div>
        </section>
      </div>
    </div>`;

  const banner = container.querySelector<HTMLElement>("#banner")!;
  const cwStrip = container.querySelector<HTMLElement>("#cw-cwc-strip")!;
  const controlsBox = container.querySelector<HTMLElement>("#controls")!;
  const chartBox = container.querySelector<HTMLElement>("#chart")!;
  const residualBox = container.querySelector<HTMLElement>("#residual-chart")!;
  const legendBox = container.querySelector<HTMLElement>("#scenario-legend")!;
  const srfSelect = container.querySelector<HTMLSelectElement>("#srf-select")!;
  const srfAuthorityEl = container.querySelector<HTMLElement>("#srf-authority")!;
  const srfWarning = container.querySelector<HTMLElement>("#srf-warning")!;
  const exploratoryAckWrap = container.querySelector<HTMLElement>("#exploratory-ack-wrap")!;
  const exploratoryAck = container.querySelector<HTMLInputElement>("#exploratory-ack")!;
  const obsSummary = container.querySelector<HTMLElement>("#obs-summary")!;
  const obsMeta = container.querySelector<HTMLElement>("#obs-meta")!;
  const obsNote = container.querySelector<HTMLInputElement>("#obs-note")!;
  const csvWarnings = container.querySelector<HTMLElement>("#csv-warnings")!;
  const runInvBtn = container.querySelector<HTMLButtonElement>("#run-inversion")!;
  const cancelInvBtn = container.querySelector<HTMLButtonElement>("#cancel-inversion")!;
  const streamPill = container.querySelector<HTMLElement>("#stream-indicator")!;
  const progressBox = container.querySelector<HTMLElement>("#job-progress")!;
  const progressBar = container.querySelector<HTMLElement>("#progress-bar")!;
  const progressText = container.querySelector<HTMLElement>("#progress-text")!;
  const jobStateEl = container.querySelector<HTMLElement>("#job-state")!;
  const logsBox = container.querySelector<HTMLElement>("#logs")!;
  const invResults = container.querySelector<HTMLElement>("#inversion-results")!;
  const invMetrics = container.querySelector<HTMLElement>("#inv-metrics")!;
  const invEstimates = container.querySelector<HTMLElement>("#inv-estimates")!;
  const invExports = container.querySelector<HTMLElement>("#inv-exports")!;
  const invWarnings = container.querySelector<HTMLElement>("#inv-warnings")!;
  const convergenceBox = container.querySelector<HTMLElement>("#convergence-chart")!;

  let disposed = false;
  let params: ParamState[] = [];
  let srfSets: SrfSetInfo[] = [];
  let selectedSrfId = "";
  const scenarios: Scenario[] = [];
  let latest: Spectrum | null = null;
  let lastInversion: InversionResult | null = null;
  let activeJobId: string | null = null;
  let forwardAbort: AbortController | null = null;
  let jobAbort: AbortController | null = null;
  const viewAbort = new AbortController();

  const sequencer = createSequencer(DEBOUNCE_MS);

  const mainChart = new InteractiveLineChart(chartBox, {
    xLabel: "طول موج (nm)",
    yLabel: "بازتابندگی",
    yDomain: [0, 1],
    height: 340,
  });
  const residualChart = new InteractiveLineChart(residualBox, {
    xLabel: "طول موج (nm)",
    yLabel: "اختلاف بازتابندگی",
    horizontalLine: 0,
    height: 190,
  });
  residualChart.setSeries([], fa.workbench.noObservation);

  const convergenceChart = new InteractiveLineChart(convergenceBox, {
    xLabel: "شماره ارزیابی (eval)",
    yLabel: "مقدار تابع هدف",
    height: 220,
  });
  convergenceChart.setSeries([], fa.workbench.noConvergence);

  const selectedSrf = (): SrfSetInfo | null =>
    srfSets.find((item) => item.id === selectedSrfId) ?? null;

  const updateCwStrip = (): void => {
    const cw = params.find((p) => p.id === "cw")?.value;
    const lai = params.find((p) => p.id === "lai")?.value;
    if (cw === undefined || lai === undefined) return;
    const cwc = cw * lai;
    cwStrip.innerHTML = `
      <span>برگ <strong>Cw / EWT</strong>: <span class="ltr num">${fmt(cw, 4)}</span> <span class="ltr">g cm⁻² (cm)</span></span>
      <span aria-hidden="true">|</span>
      <span>آب تاج‌پوشش برگ <strong>CWC = Cw × LAI</strong>: <span class="ltr num">${fmt(cwc, 4)}</span> <span class="ltr">g cm⁻²</span> (<span class="ltr num">${fmt(cwc * 10, 3)}</span> <span class="ltr">kg m⁻²</span>)</span>
      <span class="muted">— بدون آب ساقه/غلاف</span>`;
  };

  const updateSrfUi = (): void => {
    const info = selectedSrf();
    if (!info) {
      srfAuthorityEl.hidden = true;
      srfWarning.hidden = true;
      exploratoryAckWrap.hidden = true;
      return;
    }
    const isExp = info.authority === "exploratory";
    srfAuthorityEl.hidden = false;
    srfAuthorityEl.className = `srf-authority-tag ${info.authority}`;
    srfAuthorityEl.textContent = isExp ? "exploratory" : "authoritative";
    srfWarning.hidden = !isExp;
    exploratoryAckWrap.hidden = !isExp;
  };

  const renderObsSummary = (): void => {
    const obs = getLabState().observation;
    if (!obs) {
      obsSummary.hidden = true;
      return;
    }
    obsSummary.hidden = false;
    if (obs.kind === "spectrum" && obs.wavelength_nm && obs.reflectance) {
      const n = obs.wavelength_nm.length;
      const wlMin = n > 0 ? Math.min(...obs.wavelength_nm) : NaN;
      const wlMax = n > 0 ? Math.max(...obs.wavelength_nm) : NaN;
      obsMeta.innerHTML = `<strong>مشاهده فعال:</strong> <span class="num">${n}</span> نقطه · <span class="ltr num">${fmt(wlMin, 0)}–${fmt(wlMax, 0)} nm</span>`;
    } else if (obs.kind === "bands" && obs.bands) {
      const n = Object.keys(obs.bands).length;
      obsMeta.innerHTML = `<strong>مشاهده باندی فعال:</strong> <span class="num">${n}</span> باند`;
    } else {
      obsMeta.innerHTML = `<strong>مشاهده فعال</strong>`;
    }
    obsNote.value = obs.label ?? "";
  };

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
    const obs = getLabState().observation;
    if (obs && obs.kind === "spectrum" && obs.wavelength_nm && obs.reflectance) {
      series.push({
        label: obs.label || "مشاهده",
        color: "#ff8b79",
        dashed: true,
        points: obs.wavelength_nm.map((x, i) => ({
          x,
          y: obs!.reflectance![i] ?? 0,
        })),
      });
    }
    if (lastInversion?.series && obs?.kind === "spectrum" && obs.wavelength_nm) {
      series.push({
        label: "برازش وارون‌سازی",
        color: "#7cc4ff",
        points: obs.wavelength_nm.map((x, i) => ({
          x,
          y: lastInversion!.series!.predicted[i] ?? 0,
        })),
      });
    }
    mainChart.setSeries(series);
    legendBox.innerHTML = scenarios
      .map((scenario) => `<span class="legend-chip">${escapeHtml(scenario.name)}</span>`)
      .join("");
  };

  const drawResidual = (): void => {
    const obs = getLabState().observation;
    if (
      !latest ||
      !obs ||
      obs.kind !== "spectrum" ||
      !obs.wavelength_nm ||
      !obs.reflectance
    ) {
      residualChart.setSeries([], fa.workbench.noObservation);
      return;
    }
    const series: Series[] = [
      {
        label: "شبیه‌سازی − مشاهده",
        color: "#f3c879",
        points: obs.wavelength_nm.map((x, i) => ({
          x,
          y: interpolate(latest!, x) - (obs.reflectance![i] ?? 0),
        })),
      },
    ];
    if (lastInversion?.series?.residual) {
      series.push({
        label: "باقی‌مانده وارون‌سازی",
        color: "#39d98a",
        dashed: true,
        points: obs.wavelength_nm.map((x, i) => ({
          x,
          y: lastInversion!.series!.residual[i] ?? 0,
        })),
      });
    }
    residualChart.setSeries(series);
  };

  const simulate = (): void => {
    sequencer.schedule(
      () => {
        forwardAbort?.abort();
        forwardAbort = new AbortController();
        return api.forward(toSettings(params), selectedSrfId || undefined, {
          signal: forwardAbort.signal,
        });
      },
      (spectrum) => {
        if (disposed) return;
        latest = spectrum;
        const srfWarn = spectrum.warnings?.length
          ? ` (${spectrum.warnings.length} هشدار SRF)`
          : "";
        setBanner(banner, spectrum.warnings?.length ? "warning" : "success", `شبیه‌سازی انجام شد.${srfWarn}`);
        drawMain();
        drawResidual();
      },
      (error) => {
        if (disposed || isAbort(error)) return;
        setBanner(banner, "error", errorMessage(error));
      },
    );
  };

  const settingsChanged = (): void => {
    updateCwStrip();
    setBanner(banner, "info", "در حال به‌روزرسانی…");
    simulate();
  };

  const renderInversionOutcome = (result: InversionResult, record: JobRecord): void => {
    lastInversion = result;
    invResults.hidden = false;

    const metricsHtml = `
      <span class="metric"><b>RMSE</b><span class="ltr num">${fmt(result.metrics.rmse, 5)}</span></span>
      <span class="metric"><b>MAE</b><span class="ltr num">${fmt(result.metrics.mae, 5)}</span></span>
      <span class="metric"><b>هدف طیفی</b><span class="ltr num">${fmt(result.objective_components.spectral, 5)}</span></span>
      <span class="metric"><b>هدف پیشین</b><span class="ltr num">${fmt(result.objective_components.prior, 5)}</span></span>
      <span class="metric"><b>ارزیابی‌ها</b><span class="num">${String(result.convergence.nfev ?? "—")}</span></span>
      <span class="metric"><b>${fa.common.algorithm}</b><span class="ltr">${escapeHtml(result.algorithm)} · seed ${result.seed}</span></span>`;
    invMetrics.innerHTML = metricsHtml;

    const rows = Object.entries(result.estimates).map(([id, value]) => {
      const def = params.find((p) => p.id === id);
      const unit = def?.unit ?? "";
      return [def?.symbol ?? id, fmt(value, 4), unit];
    });
    invEstimates.innerHTML = table(["پارامتر", fa.common.estimate, fa.common.units], rows);

    invExports.innerHTML = record.artifacts
      .map(
        (name) =>
          `<a class="export-link" href="${api.exportUrl(record.run_id, name)}" download>${escapeHtml(name)}</a>`,
      )
      .join("");

    const history = result.convergence.history;
    if (Array.isArray(history) && history.length > 0) {
      convergenceChart.setSeries([
        {
          label: "بهترین هدف (best)",
          color: "#39d98a",
          points: history.map((pt) => ({ x: pt.eval, y: pt.best })),
        },
        {
          label: "هدف کل (objective)",
          color: "#7cc4ff",
          dashed: true,
          points: history.map((pt) => ({ x: pt.eval, y: pt.objective })),
        },
      ]);
    } else {
      convergenceChart.setSeries([], fa.workbench.noConvergence);
    }

    const wHtml = warnList(result.warnings);
    invWarnings.innerHTML = wHtml || `<p class="muted">بدون هشدار.</p>`;
    drawMain();
    drawResidual();
  };

  const applyJobUi = (update: JobRecord): void => {
    if (disposed) return;
    progressBar.style.width = `${Math.round((update.progress ?? 0) * 100)}%`;
    progressText.textContent = update.message || "…";
    jobStateEl.innerHTML = stateBadge(update.state);
    logsBox.innerHTML = renderLogLines(update.logs ?? []);
  };

  const runInversion = async (): Promise<void> => {
    if (activeJobId) return;
    const obs = getLabState().observation;
    if (!obs) {
      setBanner(banner, "warning", fa.workbench.noObservation);
      showToast(fa.workbench.noObservation, "warning");
      return;
    }
    const freeIds = getFreeParamIds(params);
    if (freeIds.length === 0) {
      setBanner(banner, "warning", fa.controls.noFreeParams);
      showToast(fa.controls.noFreeParams, "warning");
      return;
    }
    const srfInfo = selectedSrf();
    if (obs.kind === "bands" && srfInfo?.authority === "exploratory" && !exploratoryAck.checked) {
      setBanner(banner, "warning", fa.science.exploratorySrf);
      showToast("برای SRF اکتشافی، تیک تأیید را فعال کنید.", "warning");
      return;
    }

    const algorithm = container.querySelector<HTMLSelectElement>("#inv-algorithm")!.value as Algorithm;
    const seed = Number(container.querySelector<HTMLInputElement>("#inv-seed")!.value);
    const lutSamples = Number(container.querySelector<HTMLInputElement>("#inv-lut")!.value);
    const maxNfev = Number(container.querySelector<HTMLInputElement>("#inv-nfev")!.value);

    runInvBtn.disabled = true;
    cancelInvBtn.hidden = false;
    cancelInvBtn.disabled = false;
    progressBox.hidden = false;
    logsBox.hidden = false;
    streamPill.hidden = false;
    progressBar.style.width = "0%";
    progressText.textContent = "در صف انتظار…";
    jobStateEl.innerHTML = stateBadge("queued");

    jobAbort = new AbortController();
    let submittedRunId: string | null = null;
    try {
      const record = await api.inversion(
        {
          observation: obs,
          settings: toSettings(params),
          srf_id: obs.kind === "bands" ? selectedSrfId || undefined : undefined,
          allow_exploratory: srfInfo?.authority === "exploratory" && exploratoryAck.checked,
          optimizer: {
            algorithm,
            seed: Number.isFinite(seed) ? seed : 42,
            lut_samples: Number.isFinite(lutSamples) ? lutSamples : 60,
            max_nfev: Number.isFinite(maxNfev) ? maxNfev : 150,
            top_k: 2,
          },
          wait: false,
          compute_diagnostics: true,
          title: `وارون‌سازی میزکار (${algorithm})`,
        },
        { signal: jobAbort.signal },
      );
      submittedRunId = record.run_id;
      activeJobId = record.run_id;
      upsertActiveJob(record);
      applyJobUi(record);

      const done = await streamJob(
        record.run_id,
        (update) => {
          upsertActiveJob(update);
          applyJobUi(update);
        },
        { signal: jobAbort.signal },
      );
      removeActiveJob(done.run_id);
      if (disposed) return;

      if (done.state === "cancelled") {
        setBanner(banner, "warning", "وارون‌سازی لغو شد.");
        showToast("وارون‌سازی لغو شد.", "warning");
        return;
      }
      if (done.state !== "succeeded" || !done.result) {
        throw new Error(done.error?.message ?? done.message ?? "وارون‌سازی ناموفق بود.");
      }
      const result = done.result as unknown as InversionResult;
      setLabState({ lastInversionRunId: done.run_id });
      renderInversionOutcome(result, done);
      setBanner(
        banner,
        result.warnings.length ? "warning" : "success",
        result.warnings.length
          ? `وارون‌سازی با ${result.warnings.length} هشدار انجام شد.`
          : "وارون‌سازی با موفقیت انجام شد.",
      );
      showToast("وارون‌سازی میزکار با موفقیت انجام شد.", "success");
    } catch (error) {
      if (submittedRunId) removeActiveJob(submittedRunId);
      if (disposed || isAbort(error)) return;
      const msg = errorMessage(error);
      setBanner(banner, "error", msg);
      jobStateEl.innerHTML = stateBadge("failed");
      showToast(msg, "error");
    } finally {
      activeJobId = null;
      jobAbort = null;
      if (!disposed) {
        runInvBtn.disabled = false;
        cancelInvBtn.hidden = true;
        streamPill.hidden = true;
      }
    }
  };

  const cancelInversion = async (): Promise<void> => {
    if (!activeJobId) return;
    cancelInvBtn.disabled = true;
    progressText.textContent = fa.common.cancelling;
    try {
      await api.cancelJob(activeJobId);
    } catch (error) {
      if (!disposed) showToast(errorMessage(error), "error");
    }
  };

  const applyParsedObservation = (obs: ObservationInput, warnings: string[]): void => {
    lastInversion = null;
    invResults.hidden = true;
    setLabState({ observation: obs, fingerprint: null, truth: null });
    renderObsSummary();
    csvWarnings.innerHTML = warnList(warnings);
    drawMain();
    drawResidual();
    setBanner(banner, warnings.length ? "warning" : "success", fa.workbench.csvLoaded);
    showToast(fa.workbench.csvLoaded, warnings.length ? "warning" : "success");
  };

  container.querySelector<HTMLInputElement>("#csv-file")?.addEventListener("change", (ev) => {
    const input = ev.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    void api
      .parseSpectrumCsv(file, { signal: viewAbort.signal })
      .then((res) => applyParsedObservation(res.observation, res.warnings))
      .catch((error) => {
        if (disposed || isAbort(error)) return;
        const msg = errorMessage(error);
        setBanner(banner, "error", msg);
        showToast(msg, "error");
      })
      .finally(() => {
        input.value = "";
      });
  });

  container.querySelector("#parse-csv-text")?.addEventListener("click", () => {
    const raw = container.querySelector<HTMLTextAreaElement>("#csv-text")?.value ?? "";
    if (!raw.trim()) return;
    void api
      .parseSpectrumCsv(raw, { signal: viewAbort.signal })
      .then((res) => applyParsedObservation(res.observation, res.warnings))
      .catch((error) => {
        if (disposed || isAbort(error)) return;
        const msg = errorMessage(error);
        setBanner(banner, "error", msg);
        showToast(msg, "error");
      });
  });

  obsNote.addEventListener("change", () => {
    const current = getLabState().observation;
    if (!current) return;
    setLabState({ observation: { ...current, label: obsNote.value.trim() || undefined } });
    drawMain();
  });

  container.querySelector("#clear-obs")?.addEventListener("click", () => {
    lastInversion = null;
    invResults.hidden = true;
    csvWarnings.innerHTML = "";
    setLabState({ observation: null, fingerprint: null, truth: null });
    renderObsSummary();
    drawMain();
    drawResidual();
  });

  srfSelect.addEventListener("change", () => {
    selectedSrfId = srfSelect.value;
    setLabState({ activeSrfId: selectedSrfId || null });
    updateSrfUi();
    simulate();
  });

  container.querySelector("#reset")?.addEventListener("click", () => {
    resetParams(params);
    syncSettingsToLab(params);
    renderControls(controlsBox, params, {
      showFreeChips: true,
      syncLab: true,
      on_change: settingsChanged,
    });
    updateCwStrip();
    simulate();
  });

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

  runInvBtn.addEventListener("click", () => void runInversion());
  cancelInvBtn.addEventListener("click", () => void cancelInversion());

  try {
    const [registry, srfResp] = await Promise.all([
      api.parameters({ signal: viewAbort.signal }),
      api.srfList({ signal: viewAbort.signal }).catch(() => ({ sets: [] as SrfSetInfo[] })),
    ]);
    if (disposed) {
      return () => undefined;
    }
    params = loadParams(registry.parameters as ParameterDefinition[]);
    srfSets = srfResp.sets ?? [];
    for (const srf of srfSets) {
      const opt = document.createElement("option");
      opt.value = srf.id;
      opt.textContent = `${srf.id} (${srf.authority})`;
      srfSelect.appendChild(opt);
    }

    const preset = consumeRerunPreset("workbench");
    if (preset) {
      if (preset.settings) applySettingsPreset(params, preset.settings);
      if (preset.observation) {
        setLabState({ observation: preset.observation, fingerprint: null });
      }
      if (preset.config) {
        if (typeof preset.config.srf_id === "string") selectedSrfId = preset.config.srf_id;
        const optCfg = preset.config.optimizer as Record<string, unknown> | undefined;
        if (optCfg) {
          if (typeof optCfg.algorithm === "string") {
            container.querySelector<HTMLSelectElement>("#inv-algorithm")!.value = optCfg.algorithm;
          }
          if (typeof optCfg.seed === "number") {
            container.querySelector<HTMLInputElement>("#inv-seed")!.value = String(optCfg.seed);
          }
          if (typeof optCfg.lut_samples === "number") {
            container.querySelector<HTMLInputElement>("#inv-lut")!.value = String(optCfg.lut_samples);
          }
          if (typeof optCfg.max_nfev === "number") {
            container.querySelector<HTMLInputElement>("#inv-nfev")!.value = String(optCfg.max_nfev);
          }
        }
      }
      syncSettingsToLab(params);
    } else {
      restoreSettingsFromLab(params);
      selectedSrfId = getLabState().activeSrfId ?? "";
    }

    if (selectedSrfId && srfSets.some((s) => s.id === selectedSrfId)) {
      srfSelect.value = selectedSrfId;
    } else {
      selectedSrfId = "";
    }

    updateSrfUi();
    renderObsSummary();
    updateCwStrip();
    renderControls(controlsBox, params, {
      showFreeChips: true,
      syncLab: true,
      on_change: settingsChanged,
    });
    setBanner(banner, "info", `${fa.workbench.simulate} — ${registry.registry_version}`);
    simulate();
  } catch (error) {
    if (!disposed && !isAbort(error)) {
      setBanner(banner, "error", errorMessage(error));
    }
  }

  return () => {
    disposed = true;
    sequencer.invalidate();
    forwardAbort?.abort();
    jobAbort?.abort();
    viewAbort.abort();
    mainChart.destroy();
    residualChart.destroy();
    convergenceChart.destroy();
  };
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
