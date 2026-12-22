/** Experiment lab: registry-driven defaults, conditional design fields, SSE progress/cancel, manifest preview & rerun. */

import { api, streamJob } from "../api/client";
import type { Algorithm, ExperimentOutcome, JobRecord, ParameterDefinition } from "../api/types";
import { showToast, type ViewDispose } from "../app/shell";
import {
  consumeRerunPreset,
  removeActiveJob,
  upsertActiveJob,
} from "../app/state";
import {
  applySettingsPreset,
  getFreeParamIds,
  loadParams,
  renderFreeParamChips,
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
} from "../components/ui";
import { fa } from "../i18n/fa";
import "../styles/labs.css";

const ALL_ALGORITHMS: Algorithm[] = ["hybrid", "lut", "local", "de", "anneal"];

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

function parseNumberList(raw: string): number[] {
  return raw
    .split(",")
    .map((item) => Number(item.trim()))
    .filter((value) => Number.isFinite(value));
}

function defaultSweepValues(param: ParamState): string {
  const span = param.maximum - param.minimum;
  const a = param.minimum + 0.25 * span;
  const b = param.default;
  const c = param.minimum + 0.75 * span;
  const digits = span <= 1 ? 4 : span <= 20 ? 2 : 1;
  return [...new Set([a, b, c].map((v) => Number(v.toFixed(digits))))].join(",");
}

export async function renderExperiments(container: HTMLElement): Promise<ViewDispose> {
  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">AUTOMATED EXPERIMENTS</p>
        <h1>${fa.experiments.heading}</h1>
        <p class="subhead">${fa.experiments.description}</p>
      </div>
      <div class="view-actions">
        <button id="quick-rerun" type="button" class="secondary-button" hidden>${fa.experiments.rerun}</button>
      </div>
    </div>
    <div class="caution-banner" role="note" style="margin-bottom:12px;">
      <span aria-hidden="true">⚠</span>
      <span><strong>claim_level: <span class="ltr">synthetic-recovery-software-test</span></strong> — ${fa.science.inverseCrime}</span>
    </div>
    <div id="banner" class="notice info"></div>
    <div class="lab-grid">
      <aside class="panel">
        <div class="panel-heading"><h2>${fa.experiments.design}</h2></div>
        <div id="free-chips"></div>
        <div class="form-grid">
          <label>${fa.experiments.design}
            <select id="design">
              <option value="noise">${fa.experiments.designs.noise}</option>
              <option value="lhs">${fa.experiments.designs.lhs}</option>
              <option value="algorithms">${fa.experiments.designs.algorithms}</option>
              <option value="multistart">${fa.experiments.designs.multistart}</option>
              <option value="sweep">${fa.experiments.designs.sweep}</option>
            </select>
          </label>
          <label>${fa.common.seed}
            <input id="seed" type="number" value="11" min="0" step="1">
          </label>
          <label class="design-field" data-designs="noise algorithms multistart sweep">${fa.experiments.noiseLevels}
            <input id="noise" type="text" value="0,0.004" dir="ltr">
          </label>
          <label class="design-field" data-designs="noise algorithms multistart">${fa.experiments.repetitions}
            <input id="repetitions" type="number" value="1" min="1" max="20" step="1">
          </label>
          <label class="design-field" data-designs="lhs">${fa.experiments.nCases}
            <input id="cases" type="number" value="6" min="1" max="100" step="1">
          </label>
          <div class="design-field" data-designs="algorithms" style="grid-column:1 / -1;">
            <span style="font-size:0.78rem;color:var(--muted);">${fa.experiments.algorithms}</span>
            <div id="algo-chips" class="algo-chip-bar" role="group" aria-label="${fa.experiments.algorithms}"></div>
          </div>
          <label class="design-field" data-designs="multistart">${fa.experiments.nStarts}
            <input id="starts" type="number" value="6" min="2" max="40" step="1">
          </label>
          <label class="design-field" data-designs="noise lhs multistart sweep">${fa.common.algorithm}
            <select id="algorithm">
              ${ALL_ALGORITHMS.map((alg) => `<option value="${alg}">${alg}</option>`).join("")}
            </select>
          </label>
          <div id="sweep-fields" class="design-field sweep-grid" data-designs="sweep"></div>
          <label>LUT Samples
            <input id="lut-samples" type="number" value="40" min="10" max="2000" step="10">
          </label>
          <label>max_nfev
            <input id="max-nfev" type="number" value="100" min="20" max="2000" step="10">
          </label>
        </div>
        <div class="job-actions-row">
          <button id="submit" class="primary-button" style="flex:1;">${fa.experiments.submit}</button>
          <button id="cancel-job" type="button" class="btn-cancel" hidden>${fa.experiments.cancelJob}</button>
        </div>
        <div id="job-progress" class="job-progress" hidden>
          <div class="progress-track"><div id="progress-bar" class="progress-bar"></div></div>
          <div class="progress-meta">
            <span id="progress-text">—</span>
            <span id="job-state"></span>
          </div>
          <div class="job-status-line">
            <span id="stream-pill" class="stream-pill" hidden>${fa.common.liveStream}</span>
          </div>
        </div>
        <div id="logs" class="log-view" hidden></div>
      </aside>
      <div class="stack">
        <section class="panel">
          <div class="panel-heading">
            <h2>${fa.experiments.summary}</h2>
            <span id="export-links" class="export-links"></span>
          </div>
          <div id="summary">${fa.common.loading}</div>
        </section>
        <section class="panel">
          <div class="panel-heading">
            <h2>${fa.experiments.reproduction}</h2>
            <div class="section-actions">
              <button id="download-manifest" type="button" class="secondary-button" hidden>دانلود Manifest (JSON)</button>
            </div>
          </div>
          <div id="reproduction">—</div>
          <pre id="manifest-preview" class="manifest-preview" hidden></pre>
        </section>
      </div>
    </div>`;

  const banner = container.querySelector<HTMLElement>("#banner")!;
  const freeChipsBox = container.querySelector<HTMLElement>("#free-chips")!;
  const designSelect = container.querySelector<HTMLSelectElement>("#design")!;
  const algoChipsBox = container.querySelector<HTMLElement>("#algo-chips")!;
  const sweepFields = container.querySelector<HTMLElement>("#sweep-fields")!;
  const submitBtn = container.querySelector<HTMLButtonElement>("#submit")!;
  const cancelBtn = container.querySelector<HTMLButtonElement>("#cancel-job")!;
  const quickRerunBtn = container.querySelector<HTMLButtonElement>("#quick-rerun")!;
  const progressBox = container.querySelector<HTMLElement>("#job-progress")!;
  const bar = container.querySelector<HTMLElement>("#progress-bar")!;
  const progressText = container.querySelector<HTMLElement>("#progress-text")!;
  const jobState = container.querySelector<HTMLElement>("#job-state")!;
  const streamPill = container.querySelector<HTMLElement>("#stream-pill")!;
  const logsBox = container.querySelector<HTMLElement>("#logs")!;
  const manifestPreview = container.querySelector<HTMLElement>("#manifest-preview")!;
  const downloadManifestBtn = container.querySelector<HTMLButtonElement>("#download-manifest")!;

  let disposed = false;
  let params: ParamState[] = [];
  let activeJobId: string | null = null;
  let jobAbort: AbortController | null = null;
  let lastManifest: Record<string, unknown> | null = null;
  let lastRunId: string | null = null;
  const selectedAlgorithms = new Set<Algorithm>(["hybrid", "lut"]);
  const sweepInputs = new Map<string, string>();
  const viewAbort = new AbortController();

  const renderAlgoChips = (): void => {
    algoChipsBox.innerHTML = ALL_ALGORITHMS.map((alg) => {
      const active = selectedAlgorithms.has(alg);
      return `<button type="button" class="chip ${active ? "active" : ""}" data-algo="${alg}" aria-pressed="${active}">${alg}</button>`;
    }).join("");
    algoChipsBox.querySelectorAll<HTMLButtonElement>("[data-algo]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const alg = btn.dataset.algo as Algorithm;
        if (selectedAlgorithms.has(alg)) {
          if (selectedAlgorithms.size === 1) return;
          selectedAlgorithms.delete(alg);
        } else {
          selectedAlgorithms.add(alg);
        }
        renderAlgoChips();
      });
    });
  };

  const renderSweepInputs = (): void => {
    const freeIds = getFreeParamIds(params);
    if (freeIds.length === 0) {
      sweepFields.innerHTML = `<p class="muted">${fa.controls.noFreeParams}</p>`;
      return;
    }
    sweepFields.innerHTML = freeIds
      .map((id) => {
        const p = params.find((x) => x.id === id)!;
        const val = sweepInputs.get(id) ?? defaultSweepValues(p);
        sweepInputs.set(id, val);
        return `<div class="sweep-row">
          <span>${escapeHtml(p.symbol)}</span>
          <input type="text" data-sweep-id="${escapeHtml(id)}" value="${escapeHtml(val)}" placeholder="v1,v2,v3">
        </div>`;
      })
      .join("");
    sweepFields.querySelectorAll<HTMLInputElement>("[data-sweep-id]").forEach((input) => {
      input.addEventListener("change", () => {
        sweepInputs.set(input.dataset.sweepId!, input.value);
      });
    });
  };

  const updateConditionalFields = (): void => {
    const design = designSelect.value;
    container.querySelectorAll<HTMLElement>(".design-field").forEach((el) => {
      const allowed = (el.dataset.designs ?? "").split(/\s+/).filter(Boolean);
      el.hidden = allowed.length > 0 && !allowed.includes(design);
    });
    if (design === "sweep") renderSweepInputs();
  };

  const syncFreeChips = (): void => {
    renderFreeParamChips(freeChipsBox, params, {
      label: fa.synthetic.freeParams,
      syncLab: true,
      onChange: () => {
        if (designSelect.value === "sweep") renderSweepInputs();
      },
    });
  };

  const submit = async (): Promise<void> => {
    if (activeJobId) return;
    const freeIds = getFreeParamIds(params);
    if (freeIds.length === 0) {
      setBanner(banner, "warning", fa.controls.noFreeParams);
      showToast(fa.controls.noFreeParams, "warning");
      return;
    }

    submitBtn.disabled = true;
    cancelBtn.hidden = false;
    cancelBtn.disabled = false;
    progressBox.hidden = false;
    logsBox.hidden = false;
    streamPill.hidden = false;
    bar.style.width = "0%";
    progressText.textContent = "در صف انتظار…";
    jobState.innerHTML = stateBadge("queued");

    jobAbort = new AbortController();
    let submittedRunId: string | null = null;
    try {
      const design = designSelect.value;
      const seed = Number(container.querySelector<HTMLInputElement>("#seed")!.value);
      const noiseLevels = parseNumberList(container.querySelector<HTMLInputElement>("#noise")!.value);
      const repetitions = Number(container.querySelector<HTMLInputElement>("#repetitions")!.value);
      const nCases = Number(container.querySelector<HTMLInputElement>("#cases")!.value);
      const nStarts = Number(container.querySelector<HTMLInputElement>("#starts")!.value);
      const algorithm = container.querySelector<HTMLSelectElement>("#algorithm")!.value as Algorithm;
      const lutSamples = Number(container.querySelector<HTMLInputElement>("#lut-samples")!.value);
      const maxNfev = Number(container.querySelector<HTMLInputElement>("#max-nfev")!.value);

      const designPayload: Record<string, unknown> = { kind: design, seed, algorithm };
      if (design === "noise" || design === "algorithms") {
        designPayload.noise_levels = noiseLevels.length ? noiseLevels : [0];
        designPayload.repetitions = repetitions;
      }
      if (design === "lhs") {
        designPayload.n_cases = nCases;
      }
      if (design === "algorithms") {
        designPayload.algorithms = [...selectedAlgorithms];
      }
      if (design === "multistart") {
        designPayload.noise_levels = noiseLevels.length ? noiseLevels : [0];
        designPayload.repetitions = repetitions;
        designPayload.n_starts = nStarts;
      }
      if (design === "sweep") {
        const sweepMap: Record<string, number[]> = {};
        for (const id of freeIds) {
          const raw = sweepInputs.get(id) ?? "";
          const vals = parseNumberList(raw);
          if (vals.length > 0) sweepMap[id] = vals;
        }
        designPayload.sweep = sweepMap;
        designPayload.noise_levels = [noiseLevels[0] ?? 0];
      }

      const record = await api.experiment(
        {
          settings: toSettings(params),
          design: designPayload,
          optimizer: { algorithm, lut_samples: lutSamples, top_k: 1, max_nfev: maxNfev, seed },
          wait: false,
          title: `آزمایش ${fa.experiments.designs[design as keyof typeof fa.experiments.designs] ?? design}`,
        },
        { signal: jobAbort.signal },
      );
      submittedRunId = record.run_id;
      activeJobId = record.run_id;
      upsertActiveJob(record);
      setBanner(banner, "info", `کار ${record.run_id} ثبت شد.`);

      const done = await streamJob(
        record.run_id,
        (update) => {
          upsertActiveJob(update);
          if (disposed) return;
          bar.style.width = `${Math.round((update.progress ?? 0) * 100)}%`;
          progressText.textContent = update.message || "…";
          jobState.innerHTML = stateBadge(update.state);
          logsBox.innerHTML = renderLogLines(update.logs ?? []);
        },
        { signal: jobAbort.signal },
      );
      removeActiveJob(done.run_id);
      if (disposed) return;
      jobState.innerHTML = stateBadge(done.state);

      if (done.state === "cancelled") {
        setBanner(banner, "warning", "آزمایش لغو شد.");
        showToast("آزمایش لغو شد.", "warning");
        return;
      }
      if (done.state !== "succeeded" || !done.result) {
        throw new Error(done.error?.message ?? `اجرای کار ${done.state}`);
      }

      const outcome = done.result as unknown as ExperimentOutcome;
      lastManifest = outcome.manifest as Record<string, unknown>;
      lastRunId = done.run_id;
      quickRerunBtn.hidden = false;
      renderSummary(outcome, done);
      manifestPreview.hidden = false;
      manifestPreview.textContent = JSON.stringify(lastManifest, null, 2);
      downloadManifestBtn.hidden = false;
      await checkReproduction(lastManifest);

      setBanner(
        banner,
        "success",
        `آزمایش تمام شد: ${outcome.cases.length} حالت. ${outcome.labels.claim ?? ""}`,
      );
      showToast(`آزمایش با ${outcome.cases.length} حالت تکمیل شد.`, "success");
    } catch (error) {
      if (submittedRunId) removeActiveJob(submittedRunId);
      if (disposed || isAbort(error)) return;
      const msg = errorMessage(error);
      setBanner(banner, "error", msg);
      jobState.innerHTML = stateBadge("failed");
      showToast(msg, "error");
    } finally {
      activeJobId = null;
      jobAbort = null;
      if (!disposed) {
        submitBtn.disabled = false;
        cancelBtn.hidden = true;
        streamPill.hidden = true;
      }
    }
  };

  function renderSummary(outcome: ExperimentOutcome, record: JobRecord): void {
    const rows: (string | number)[][] = [];
    for (const group of outcome.summary.groups) {
      for (const [param, stats] of Object.entries(group.params)) {
        rows.push([
          group.algorithm,
          group.noise_sigma,
          group.n_cases,
          fmt(group.success_rate * 100, 0) + "٪",
          param,
          fmt(stats.bias, 4),
          fmt(stats.rmse, 4),
          fmt(group.median_nfev, 0),
        ]);
      }
    }
    container.querySelector("#summary")!.innerHTML = table(
      [
        fa.common.algorithm,
        fa.synthetic.noise,
        "تعداد",
        fa.experiments.successRate,
        "پارامتر",
        "bias",
        "rmse",
        "میانه nfev",
      ],
      rows,
    );
    container.querySelector("#export-links")!.innerHTML = record.artifacts
      .map(
        (name) =>
          `<a class="export-link" href="${api.exportUrl(record.run_id, name)}" download>${escapeHtml(
            name,
          )}</a>`,
      )
      .join("");
  }

  async function checkReproduction(manifest: Record<string, unknown>): Promise<void> {
    const box = container.querySelector<HTMLElement>("#reproduction")!;
    try {
      const check = await api.reconstruct(manifest, { signal: viewAbort.signal });
      if (disposed) return;
      if (check.reconstructable) {
        box.innerHTML = `<p class="ok-note">✓ ${fa.experiments.manifestOk}</p>`;
      } else {
        box.innerHTML = `<p class="warn-note">⚠ ${fa.experiments.manifestBad}</p>${table(
          ["وابستگی", "جزئیات"],
          check.missing.map((item) => [item.dependency, item.detail]),
        )}`;
      }
    } catch (error) {
      if (disposed || isAbort(error)) return;
      box.innerHTML = `<p class="warn-note">${escapeHtml(errorMessage(error))}</p>`;
    }
  }

  const downloadManifest = (): void => {
    if (!lastManifest) return;
    const blob = new Blob([JSON.stringify(lastManifest, null, 2)], {
      type: "application/json;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `manifest_${lastRunId ?? "experiment"}.json`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  designSelect.addEventListener("change", updateConditionalFields);
  submitBtn.addEventListener("click", () => void submit());
  quickRerunBtn.addEventListener("click", () => void submit());
  downloadManifestBtn.addEventListener("click", downloadManifest);
  cancelBtn.addEventListener("click", () => {
    cancelBtn.disabled = true;
    progressText.textContent = fa.common.cancelling;
    if (activeJobId) {
      void api.cancelJob(activeJobId).catch((err) => {
        if (!disposed) showToast(errorMessage(err), "error");
      });
    }
  });

  renderAlgoChips();

  try {
    const registry = await api.parameters({ signal: viewAbort.signal });
    if (disposed) return () => undefined;
    params = loadParams(registry.parameters as ParameterDefinition[]);

    const preset = consumeRerunPreset("experiments");
    if (preset) {
      if (preset.settings) applySettingsPreset(params, preset.settings);
      if (preset.config) {
        const designCfg = preset.config.design as Record<string, unknown> | undefined;
        if (designCfg) {
          if (typeof designCfg.kind === "string") designSelect.value = designCfg.kind;
          if (typeof designCfg.seed === "number") {
            container.querySelector<HTMLInputElement>("#seed")!.value = String(designCfg.seed);
          }
          if (Array.isArray(designCfg.noise_levels)) {
            container.querySelector<HTMLInputElement>("#noise")!.value = designCfg.noise_levels.join(",");
          }
          if (typeof designCfg.repetitions === "number") {
            container.querySelector<HTMLInputElement>("#repetitions")!.value = String(designCfg.repetitions);
          }
          if (typeof designCfg.n_cases === "number") {
            container.querySelector<HTMLInputElement>("#cases")!.value = String(designCfg.n_cases);
          }
          if (typeof designCfg.n_starts === "number") {
            container.querySelector<HTMLInputElement>("#starts")!.value = String(designCfg.n_starts);
          }
          if (typeof designCfg.algorithm === "string") {
            container.querySelector<HTMLSelectElement>("#algorithm")!.value = designCfg.algorithm;
          }
          if (Array.isArray(designCfg.algorithms)) {
            const valid = designCfg.algorithms.filter((a): a is Algorithm =>
              ALL_ALGORITHMS.includes(a as Algorithm),
            );
            if (valid.length > 0) {
              selectedAlgorithms.clear();
              for (const a of valid) selectedAlgorithms.add(a);
              renderAlgoChips();
            }
          }
          if (designCfg.sweep && typeof designCfg.sweep === "object") {
            for (const [k, v] of Object.entries(designCfg.sweep as Record<string, unknown>)) {
              if (Array.isArray(v)) sweepInputs.set(k, v.join(","));
            }
          }
        }
        const optCfg = preset.config.optimizer as Record<string, unknown> | undefined;
        if (optCfg) {
          if (typeof optCfg.lut_samples === "number") {
            container.querySelector<HTMLInputElement>("#lut-samples")!.value = String(optCfg.lut_samples);
          }
          if (typeof optCfg.max_nfev === "number") {
            container.querySelector<HTMLInputElement>("#max-nfev")!.value = String(optCfg.max_nfev);
          }
        }
      }
      syncSettingsToLab(params);
    } else if (!restoreSettingsFromLab(params)) {
      for (const item of params) {
        if (item.id === "cab" || item.id === "lai") item.mode = "free";
      }
    }

    syncFreeChips();
    updateConditionalFields();
    setBanner(banner, "info", fa.experiments.description);
    container.querySelector<HTMLElement>("#summary")!.innerHTML = `<p class="muted">${fa.common.noRuns}</p>`;
  } catch (error) {
    if (!disposed && !isAbort(error)) {
      setBanner(banner, "error", errorMessage(error));
    }
  }

  return () => {
    disposed = true;
    jobAbort?.abort();
    viewAbort.abort();
  };
}
