/** Synthetic lab: build a labelled synthetic observation, compare multiple algorithms, export truth+estimates CSV. */

import { api, streamJob, type SettingsPayload } from "../api/client";
import type { Algorithm, InversionResult, JobRecord, ParameterDefinition } from "../api/types";
import { showToast, type ViewDispose } from "../app/shell";
import {
  consumeRerunPreset,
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
  renderFreeParamChips,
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

const ALL_ALGORITHMS: Algorithm[] = ["hybrid", "lut", "local", "de", "anneal"];

interface AlgoRunOutcome {
  algorithm: Algorithm;
  record: JobRecord;
  result: InversionResult;
}

function isAbort(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && error.name === "AbortError")
  );
}

function csvCell(value: unknown): string {
  const s = value === null || value === undefined ? "" : String(value);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function renderLogLines(logs: JobRecord["logs"]): string {
  return logs
    .slice(-12)
    .map(
      (entry) =>
        `<div class="log-line level-${escapeHtml(entry.level)}"><span class="log-ts" dir="ltr">[${escapeHtml(
          entry.ts.slice(11, 19),
        )}]</span> ${escapeHtml(entry.message)}</div>`,
    )
    .join("");
}

function valueSignature(params: ParamState[]): string {
  return params.map((p) => `${p.id}:${p.value.toFixed(8)}`).join("|");
}

export async function renderSynthetic(container: HTMLElement): Promise<ViewDispose> {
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
        <button id="cancel-job" class="btn-cancel" hidden>${fa.synthetic.cancelJob}</button>
      </div>
    </div>
    <div class="caution-stack">
      <div class="caution-banner" role="note">
        <span aria-hidden="true">⚠</span>
        <span><strong>claim_level: <span class="ltr">synthetic-recovery-software-test</span></strong> — ${fa.science.inverseCrime}</span>
      </div>
      <div id="stale-banner" class="notice warning stale-banner" hidden>
        <span class="notice-icon" aria-hidden="true">⚠</span> ${fa.synthetic.staleWarning}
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
        <div class="inline-controls" style="margin: 8px 0 10px;">
          <label>LUT Samples
            <input id="lut-samples" type="number" min="10" max="5000" step="10" value="60">
          </label>
          <label>max_nfev
            <input id="max-nfev" type="number" min="20" max="2000" step="10" value="150">
          </label>
        </div>
        <div id="controls"></div>
      </aside>
      <div class="stack">
        <section class="panel">
          <div class="panel-heading">
            <h2>انتخاب پارامترهای آزاد و الگوریتم‌ها</h2>
            <span id="stream-pill" class="stream-pill" hidden>${fa.common.liveStream}</span>
          </div>
          <div id="free-chips"></div>
          <div class="free-chip-bar" style="margin-bottom:0;">
            <div class="free-chip-bar-head">
              <span>${fa.synthetic.algorithms}</span>
              <span class="free-chip-meta" id="algo-count">1</span>
            </div>
            <div id="algo-chips" class="algo-chip-bar" role="group" aria-label="${fa.synthetic.algorithms}"></div>
          </div>
          <div id="job-progress" class="job-progress" hidden>
            <div class="progress-track"><div id="progress-bar" class="progress-bar"></div></div>
            <div class="progress-meta">
              <span id="progress-text">—</span>
              <span id="job-state"></span>
            </div>
          </div>
          <div id="logs" class="log-view" hidden></div>
        </section>

        <section class="panel">
          <div class="panel-heading"><h2>مشاهده مصنوعی vs بازیابی</h2><span class="unit-tag">Reflectance</span></div>
          <div id="chart" class="chart-wrap"><div class="chart-placeholder">${fa.synthetic.noObservation}</div></div>
        </section>

        <section class="panel" id="result-panels" hidden>
          <div class="panel-heading">
            <h2>${fa.synthetic.compare}</h2>
            <button id="download-csv" type="button" class="secondary-button">${fa.synthetic.downloadCsv}</button>
          </div>
          <div id="algo-compare-wrap"></div>
          <div id="compare-table" style="margin-top:12px;"></div>
          <div class="metrics-row" id="metrics"></div>
          <div class="panel-heading"><h2>${fa.synthetic.identifiability}</h2></div>
          <div id="identifiability"></div>
          <div class="panel-heading"><h2>${fa.synthetic.warnings}</h2></div>
          <div id="warnings"></div>
        </section>
      </div>
    </div>`;

  const banner = container.querySelector<HTMLElement>("#banner")!;
  const staleBanner = container.querySelector<HTMLElement>("#stale-banner")!;
  const controlsBox = container.querySelector<HTMLElement>("#controls")!;
  const freeChipsBox = container.querySelector<HTMLElement>("#free-chips")!;
  const algoChipsBox = container.querySelector<HTMLElement>("#algo-chips")!;
  const algoCountEl = container.querySelector<HTMLElement>("#algo-count")!;
  const chartBox = container.querySelector<HTMLElement>("#chart")!;
  const resultPanels = container.querySelector<HTMLElement>("#result-panels")!;
  const buildBtn = container.querySelector<HTMLButtonElement>("#build")!;
  const invertBtn = container.querySelector<HTMLButtonElement>("#invert")!;
  const cancelBtn = container.querySelector<HTMLButtonElement>("#cancel-job")!;
  const streamPill = container.querySelector<HTMLElement>("#stream-pill")!;
  const progressBox = container.querySelector<HTMLElement>("#job-progress")!;
  const progressBar = container.querySelector<HTMLElement>("#progress-bar")!;
  const progressText = container.querySelector<HTMLElement>("#progress-text")!;
  const jobStateEl = container.querySelector<HTMLElement>("#job-state")!;
  const logsBox = container.querySelector<HTMLElement>("#logs")!;

  let disposed = false;
  let params: ParamState[] = [];
  let observation: { wavelength_nm: number[]; values: number[] } | null = null;
  let truth: Record<string, number> = {};
  let truthSignature: string | null = null;
  let lastOutcomes: AlgoRunOutcome[] = [];
  const selectedAlgorithms = new Set<Algorithm>(["hybrid"]);
  let busy = false;
  let activeJobId: string | null = null;
  let cancelRequested = false;
  let jobAbort: AbortController | null = null;
  const viewAbort = new AbortController();

  const settings = (): SettingsPayload => toSettings(params);

  const chart = new InteractiveLineChart(chartBox, {
    xLabel: "طول موج (nm)",
    yLabel: "بازتابندگی / باقی‌مانده",
    height: 330,
  });
  chart.setSeries([], fa.synthetic.noObservation);

  const checkStale = (): void => {
    if (!observation || truthSignature === null) {
      staleBanner.hidden = true;
      return;
    }
    staleBanner.hidden = valueSignature(params) === truthSignature;
  };

  const renderAlgoChips = (): void => {
    algoCountEl.textContent = `${selectedAlgorithms.size} الگوریتم`;
    algoChipsBox.innerHTML = ALL_ALGORITHMS.map((alg) => {
      const active = selectedAlgorithms.has(alg);
      return `<button type="button" class="chip ${active ? "active" : ""}" data-algo="${alg}" aria-pressed="${active}">${alg}</button>`;
    }).join("");
    algoChipsBox.querySelectorAll<HTMLButtonElement>("[data-algo]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const alg = btn.dataset.algo as Algorithm;
        if (selectedAlgorithms.has(alg)) {
          if (selectedAlgorithms.size === 1) return; // keep at least one selected
          selectedAlgorithms.delete(alg);
        } else {
          selectedAlgorithms.add(alg);
        }
        renderAlgoChips();
      });
    });
  };

  const syncFreeChips = (): void => {
    renderFreeParamChips(freeChipsBox, params, {
      label: fa.synthetic.freeParams,
      syncLab: true,
      onChange: () => {
        renderControls(controlsBox, params, {
          syncLab: true,
          on_change: () => {
            syncFreeChips();
            checkStale();
          },
        });
      },
    });
  };

  const draw = (bestOutcome?: AlgoRunOutcome): void => {
    const obs = observation;
    if (!obs) return;
    const series: Series[] = [
      {
        label: "مشاهده مصنوعی",
        color: "#7cc4ff",
        dashed: true,
        points: obs.wavelength_nm.map((x, i) => ({ x, y: obs.values[i] ?? 0 })),
      },
    ];
    const result = bestOutcome?.result;
    if (bestOutcome && result?.series) {
      series.push({
        label: `بازیابی (${bestOutcome.algorithm})`,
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
    buildBtn.disabled = true;
    try {
      const noise = Number(container.querySelector<HTMLInputElement>("#noise")?.value ?? 0);
      const seed = Number(container.querySelector<HTMLInputElement>("#seed")?.value ?? 0);
      const response = await api.synthetic(
        {
          settings: settings(),
          kind: "spectrum",
          noise_sigma: noise,
          seed,
          label: "synthetic-lab",
        },
        { signal: viewAbort.signal },
      );
      if (disposed) return;
      if (!response.wavelength_nm) throw new Error("unexpected synthetic payload");
      observation = { wavelength_nm: response.wavelength_nm, values: response.values };
      truth = Object.fromEntries(params.map((item) => [item.id, item.value]));
      truthSignature = valueSignature(params);
      lastOutcomes = [];
      checkStale();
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
        settings: settings(),
      });
      setBanner(
        banner,
        "success",
        `${fa.synthetic.built} ${response.meta.clipped_samples ? "(نویز برش‌خورده ثبت شد)" : ""}`,
      );
      draw();
      resultPanels.hidden = true;
    } catch (error) {
      if (!disposed && !isAbort(error)) {
        setBanner(banner, "error", errorMessage(error));
      }
    } finally {
      busy = false;
      if (!disposed) buildBtn.disabled = false;
    }
  };

  const runInversions = async (): Promise<void> => {
    if (busy) return;
    if (!observation) {
      setBanner(banner, "warning", fa.synthetic.noObservation);
      return;
    }
    const freeIds = getFreeParamIds(params);
    if (freeIds.length === 0) {
      setBanner(banner, "warning", fa.controls.noFreeParams);
      showToast(fa.controls.noFreeParams, "warning");
      return;
    }

    const algorithms = [...selectedAlgorithms];
    const seed = Number(container.querySelector<HTMLInputElement>("#seed")?.value ?? 42);
    const lutSamples = Number(container.querySelector<HTMLInputElement>("#lut-samples")?.value ?? 60);
    const maxNfev = Number(container.querySelector<HTMLInputElement>("#max-nfev")?.value ?? 150);

    busy = true;
    cancelRequested = false;
    invertBtn.disabled = true;
    buildBtn.disabled = true;
    cancelBtn.hidden = false;
    cancelBtn.disabled = false;
    progressBox.hidden = false;
    logsBox.hidden = false;
    streamPill.hidden = false;
    lastOutcomes = [];

    jobAbort = new AbortController();
    const collected: AlgoRunOutcome[] = [];

    try {
      for (let i = 0; i < algorithms.length; i++) {
        if (disposed || cancelRequested) break;
        const algorithm = algorithms[i];
        progressText.textContent = `اجرای ${algorithm} (${i + 1} از ${algorithms.length})…`;
        progressBar.style.width = `${Math.round((i / algorithms.length) * 100)}%`;
        jobStateEl.innerHTML = stateBadge("queued");

        let submittedRunId: string | null = null;
        try {
          const record = await api.inversion(
            {
              observation: {
                kind: "spectrum",
                wavelength_nm: observation.wavelength_nm,
                reflectance: observation.values,
                source: { synthetic: true, claim_level: "synthetic-recovery-software-test" },
              },
              settings: settings(),
              optimizer: {
                algorithm,
                seed,
                lut_samples: lutSamples,
                top_k: 2,
                max_nfev: maxNfev,
              },
              wait: false,
              compute_diagnostics: true,
              title: `بازیابی مصنوعی (${algorithm})`,
            },
            { signal: jobAbort.signal },
          );
          submittedRunId = record.run_id;
          activeJobId = record.run_id;
          upsertActiveJob(record);

          const done = await streamJob(
            record.run_id,
            (update) => {
              upsertActiveJob(update);
              if (disposed) return;
              const overall = ((i + (update.progress ?? 0)) / algorithms.length) * 100;
              progressBar.style.width = `${Math.round(overall)}%`;
              progressText.textContent = `[${algorithm}] ${update.message || "…"}`;
              jobStateEl.innerHTML = stateBadge(update.state);
              logsBox.innerHTML = renderLogLines(update.logs ?? []);
            },
            { signal: jobAbort.signal },
          );
          removeActiveJob(done.run_id);
          activeJobId = null;

          if (done.state === "cancelled") {
            cancelRequested = true;
            showToast(`اجرای ${algorithm} لغو شد.`, "warning");
            break;
          }
          if (done.state !== "succeeded" || !done.result) {
            throw new Error(done.error?.message ?? done.message ?? `${algorithm} failed`);
          }
          const result = done.result as unknown as InversionResult;
          collected.push({ algorithm, record: done, result });
          setLabState({ lastInversionRunId: done.run_id, truth });
        } catch (err) {
          if (submittedRunId) removeActiveJob(submittedRunId);
          activeJobId = null;
          if (disposed || isAbort(err) || cancelRequested) break;
          showToast(`${algorithm}: ${errorMessage(err)}`, "error");
        }
      }

      if (disposed) return;
      lastOutcomes = collected;

      if (collected.length === 0) {
        if (cancelRequested) {
          setBanner(banner, "warning", "اجرای مقایسه الگوریتم‌ها لغو شد.");
        } else {
          setBanner(banner, "error", "هیچ‌یک از الگوریتم‌ها به نتیجه موفق نرسید.");
        }
        return;
      }

      const best = [...collected].sort(
        (a, b) => (a.result.metrics.rmse ?? Infinity) - (b.result.metrics.rmse ?? Infinity),
      )[0];
      renderResults(collected, best, truth);
      draw(best);
      progressBar.style.width = "100%";
      const warningCount = best.result.warnings.length;
      setBanner(
        banner,
        warningCount || cancelRequested ? "warning" : "success",
        `مقایسه ${collected.length} الگوریتم انجام شد (بهترین RMSE: ${best.algorithm} = ${fmt(
          best.result.metrics.rmse,
          5,
        )}).`,
      );
      showToast(`${collected.length} اجرای مصنوعی با موفقیت تکمیل شد.`, "success");
    } finally {
      busy = false;
      activeJobId = null;
      jobAbort = null;
      if (!disposed) {
        invertBtn.disabled = false;
        buildBtn.disabled = false;
        cancelBtn.hidden = true;
        streamPill.hidden = true;
      }
    }
  };

  function renderResults(
    outcomes: AlgoRunOutcome[],
    best: AlgoRunOutcome,
    truthValues: Record<string, number>,
  ): void {
    resultPanels.hidden = false;

    const freeIds = Object.keys(best.result.estimates);
    const compareHeaders = [
      fa.common.algorithm,
      ...freeIds.flatMap((id) => {
        const sym = params.find((p) => p.id === id)?.symbol ?? id;
        return [`${sym} (برآورد)`, `${sym} (خطا)`];
      }),
      "RMSE",
      "nfev",
      "زمان (s)",
      fa.common.status,
    ];
    const compareRows = outcomes.map((item) => {
      const runtime =
        item.result.timings.total ??
        item.result.timings.total_seconds ??
        Object.values(item.result.timings).reduce((acc, v) => acc + (Number.isFinite(v) ? v : 0), 0);
      return [
        item.algorithm,
        ...freeIds.flatMap((id) => {
          const est = item.result.estimates[id];
          const tr = truthValues[id];
          const err = est !== undefined && tr !== undefined ? est - tr : NaN;
          return [fmt(est, 4), fmt(err, 4)];
        }),
        fmt(item.result.metrics.rmse, 5),
        String(item.result.convergence.nfev ?? "—"),
        fmt(runtime, 3),
        item.record.state,
      ];
    });

    container.querySelector("#algo-compare-wrap")!.innerHTML = `
      <div class="panel-heading"><h3>مقایسه کنارهم الگوریتم‌ها</h3><span class="tag tag-sm">claim_level: synthetic-recovery-software-test</span></div>
      ${table(compareHeaders, compareRows)}`;

    const result = best.result;
    const rows = Object.entries(result.estimates).map(([id, value]) => {
      const definition = params.find((item) => item.id === id);
      const trueValue = truthValues[id];
      const error = trueValue !== undefined ? value - trueValue : NaN;
      return [
        definition?.symbol ?? id,
        fmt(trueValue, 4),
        fmt(value, 4),
        fmt(error, 4),
        definition?.unit ?? "",
      ];
    });
    container.querySelector("#compare-table")!.innerHTML = `
      <div class="panel-heading"><h3>جزئیات بهترین اجرا (<span class="ltr">${escapeHtml(best.algorithm)}</span>)</h3></div>
      ${table(
        ["پارامتر", fa.common.truth, fa.common.estimate, fa.common.errorCol, fa.common.units],
        rows,
      )}`;

    container.querySelector("#metrics")!.innerHTML = `
      <span class="metric"><b>RMSE</b><span class="ltr num">${fmt(result.metrics.rmse, 5)}</span></span>
      <span class="metric"><b>MAE</b><span class="ltr num">${fmt(result.metrics.mae, 5)}</span></span>
      <span class="metric"><b>هدف طیفی</b><span class="ltr num">${fmt(result.objective_components.spectral, 5)}</span></span>
      <span class="metric"><b>هدف پیشین</b><span class="ltr num">${fmt(result.objective_components.prior, 5)}</span></span>
      <span class="metric"><b>ارزیابی‌ها</b><span class="num">${String(result.convergence.nfev ?? "—")}</span></span>
      <span class="metric"><b>${fa.common.algorithm}</b><span class="ltr">${escapeHtml(result.algorithm)} · seed ${result.seed}</span></span>`;

    const diagnostics = result.diagnostics;
    const ident = container.querySelector("#identifiability")!;
    if (diagnostics && diagnostics.n_free) {
      const diagWarnHtml = warnList([...diagnostics.warnings]);
      ident.innerHTML = `
        <div class="metrics-row">
          <span class="metric"><b>رتبه</b><span class="ltr num">${diagnostics.rank} / ${diagnostics.n_free}</span></span>
          <span class="metric"><b>شرط ماتریس</b><span class="ltr num">${
            diagnostics.condition_number_infinite ? "∞" : fmt(diagnostics.condition_number, 2)
          }</span></span>
        </div>
        ${table(
          ["پارامتر", "حساسیت نسبی", "ضعیف؟"],
          diagnostics.parameters.map((item) => [
            item.symbol,
            fmt(item.relative_sensitivity, 4),
            item.weak ? "بله" : "خیر",
          ]),
        )}
        ${diagWarnHtml}`;
    } else {
      ident.innerHTML = `<p class="muted">تشخیص شناسایی‌پذیری اجرا نشد.</p>`;
    }

    const warningHtml = warnList(result.warnings);
    container.querySelector("#warnings")!.innerHTML =
      warningHtml || `<p class="muted">بدون هشدار.</p>`;
  }

  const downloadCsv = (): void => {
    if (lastOutcomes.length === 0) {
      showToast("ابتدا وارون‌سازی را اجرا کنید.", "warning");
      return;
    }
    const header = [
      "claim_level",
      "run_id",
      "algorithm",
      "seed",
      "parameter_id",
      "symbol",
      "unit",
      "truth",
      "estimate",
      "error_est_minus_truth",
      "rmse",
      "mae",
      "nfev",
      "state",
    ];
    const lines = [header.join(",")];
    for (const outcome of lastOutcomes) {
      for (const [id, est] of Object.entries(outcome.result.estimates)) {
        const def = params.find((p) => p.id === id);
        const tr = truth[id];
        const err = tr !== undefined ? est - tr : "";
        lines.push(
          [
            "synthetic-recovery-software-test",
            outcome.record.run_id,
            outcome.algorithm,
            outcome.result.seed,
            id,
            def?.symbol ?? id,
            def?.unit ?? "",
            tr !== undefined ? tr : "",
            est,
            err,
            outcome.result.metrics.rmse ?? "",
            outcome.result.metrics.mae ?? "",
            outcome.result.convergence.nfev ?? "",
            outcome.record.state,
          ]
            .map(csvCell)
            .join(","),
        );
      }
    }
    const blob = new Blob(["\uFEFF" + lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `biospectra_synthetic_truth_and_estimates_${Date.now()}.csv`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    showToast("فایل CSV شامل مقادیر واقعی و بازیابی‌شده دانلود شد.", "success");
  };

  buildBtn.addEventListener("click", () => void buildObservation());
  invertBtn.addEventListener("click", () => void runInversions());
  cancelBtn.addEventListener("click", () => {
    cancelRequested = true;
    cancelBtn.disabled = true;
    progressText.textContent = fa.common.cancelling;
    if (activeJobId) {
      void api.cancelJob(activeJobId).catch((err) => {
        if (!disposed) showToast(errorMessage(err), "error");
      });
    }
  });
  container.querySelector("#download-csv")?.addEventListener("click", downloadCsv);
  container.querySelector("#reset")?.addEventListener("click", () => {
    resetParams(params, ["cab", "lai"]);
    syncSettingsToLab(params);
    renderControls(controlsBox, params, {
      syncLab: true,
      on_change: () => {
        syncFreeChips();
        checkStale();
      },
    });
    syncFreeChips();
    observation = null;
    truthSignature = null;
    lastOutcomes = [];
    staleBanner.hidden = true;
    resultPanels.hidden = true;
    chart.setSeries([], fa.synthetic.noObservation);
    setBanner(banner, "info", fa.synthetic.noObservation);
  });

  renderAlgoChips();

  try {
    const registry = await api.parameters({ signal: viewAbort.signal });
    if (disposed) return () => undefined;
    params = loadParams(registry.parameters as ParameterDefinition[]);

    const preset = consumeRerunPreset("synthetic");
    if (preset) {
      if (preset.settings) {
        applySettingsPreset(params, preset.settings);
      } else {
        for (const item of params) {
          if (item.id === "cab" || item.id === "lai") item.mode = "free";
        }
      }
      if (preset.observation?.kind === "spectrum" && preset.observation.wavelength_nm && preset.observation.reflectance) {
        observation = {
          wavelength_nm: preset.observation.wavelength_nm,
          values: preset.observation.reflectance,
        };
        truth = Object.fromEntries(params.map((item) => [item.id, item.value]));
        truthSignature = valueSignature(params);
        draw();
      }
      if (preset.config) {
        const opt = preset.config.optimizer as Record<string, unknown> | undefined;
        if (opt?.algorithm && ALL_ALGORITHMS.includes(opt.algorithm as Algorithm)) {
          selectedAlgorithms.clear();
          selectedAlgorithms.add(opt.algorithm as Algorithm);
          renderAlgoChips();
        }
        if (typeof opt?.seed === "number") {
          container.querySelector<HTMLInputElement>("#seed")!.value = String(opt.seed);
        }
        if (typeof opt?.lut_samples === "number") {
          container.querySelector<HTMLInputElement>("#lut-samples")!.value = String(opt.lut_samples);
        }
        if (typeof opt?.max_nfev === "number") {
          container.querySelector<HTMLInputElement>("#max-nfev")!.value = String(opt.max_nfev);
        }
      }
      syncSettingsToLab(params);
    } else if (!restoreSettingsFromLab(params)) {
      for (const item of params) {
        if (item.id === "cab" || item.id === "lai") item.mode = "free";
      }
    }

    syncFreeChips();
    renderControls(controlsBox, params, {
      syncLab: true,
      on_change: () => {
        syncFreeChips();
        checkStale();
      },
    });
    setBanner(banner, "info", fa.synthetic.description);
  } catch (error) {
    if (!disposed && !isAbort(error)) {
      setBanner(banner, "error", errorMessage(error));
    }
  }

  return () => {
    disposed = true;
    jobAbort?.abort();
    viewAbort.abort();
    chart.destroy();
  };
}
