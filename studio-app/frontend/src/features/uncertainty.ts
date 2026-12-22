/** Uncertainty view: local sensitivity, collinearity, conditioning, multi-start,
 * and interactive profile likelihood — strictly labelled as local, method-specific diagnostics (NEVER posteriors). */

import { api, streamJob } from "../api/client";
import type {
  Diagnostics,
  JobRecord,
  MultistartResult,
  ObservationInput,
  ParameterDefinition,
  ProfileResult,
} from "../api/types";
import { showToast, type ViewDispose } from "../app/shell";
import {
  consumeRerunPreset,
  getLabState,
  removeActiveJob,
  setLabState,
  upsertActiveJob,
} from "../app/state";
import { barChart, heatmap, InteractiveLineChart } from "../components/charts";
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
  warnList,
} from "../components/ui";
import { fa } from "../i18n/fa";
import "../styles/labs.css";

interface ExtendedDispersion {
  mean: number;
  std: number;
  min: number;
  max: number;
  range: number;
  p5?: number;
  p50?: number;
  p95?: number;
  n_near_boundary?: number;
}

function isAbort(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && error.name === "AbortError")
  );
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

function quantile(sorted: number[], q: number): number | null {
  if (sorted.length === 0) return null;
  if (sorted.length === 1) return sorted[0];
  const pos = (sorted.length - 1) * q;
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  if (lo === hi) return sorted[lo];
  const frac = pos - lo;
  return sorted[lo] * (1 - frac) + sorted[hi] * frac;
}

function computeCollinearity(diagnostics: Diagnostics): { maxAbsR: number | null; gamma: number | null } {
  const ids = diagnostics.parameters.map((p) => p.id);
  let maxAbsR: number | null = null;
  for (let i = 0; i < ids.length; i++) {
    for (let j = i + 1; j < ids.length; j++) {
      const r = diagnostics.correlation[ids[i]]?.[ids[j]];
      if (typeof r === "number" && Number.isFinite(r)) {
        const abs = Math.abs(r);
        if (maxAbsR === null || abs > maxAbsR) maxAbsR = abs;
      }
    }
  }
  if (maxAbsR === null) return { maxAbsR: null, gamma: null };
  if (maxAbsR >= 0.999999) return { maxAbsR, gamma: Infinity };
  return { maxAbsR, gamma: 1 / Math.sqrt(1 - maxAbsR * maxAbsR) };
}

function identifiabilityVerdict(diagnostics: Diagnostics): {
  cls: string;
  text: string;
} {
  if (
    diagnostics.rank < diagnostics.n_free ||
    diagnostics.condition_number_infinite ||
    (diagnostics.condition_number !== null && diagnostics.condition_number > 1e6)
  ) {
    return { cls: "verdict-unidentifiable", text: fa.uncertainty.verdictUnidentifiable };
  }
  const hasWeak = diagnostics.parameters.some((p) => p.weak);
  const highCond = diagnostics.condition_number !== null && diagnostics.condition_number > 100;
  if (hasWeak || highCond) {
    return { cls: "verdict-weak", text: fa.uncertainty.verdictWeak };
  }
  return { cls: "verdict-identifiable", text: fa.uncertainty.verdictIdentifiable };
}

export async function renderUncertainty(container: HTMLElement): Promise<ViewDispose> {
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
          <select id="profile-param"></select>
        </label>
        <button id="analyze" class="primary-button">${fa.uncertainty.analyze}</button>
        <button id="cancel-job" class="btn-cancel" hidden>${fa.uncertainty.cancelJob}</button>
      </div>
    </div>
    <div class="caution-banner" role="note" style="margin-bottom:12px;">
      <span aria-hidden="true">⚠</span>
      <span>${fa.science.localDiagnosticOnly}</span>
    </div>
    <div id="banner" class="notice info"></div>
    <section class="panel" style="margin-bottom:14px;">
      <div class="panel-heading">
        <h2>پارامترهای فعال (آزاد / مقید / پیشین)</h2>
        <span id="stream-pill" class="stream-pill" hidden>${fa.common.liveStream}</span>
      </div>
      <div id="free-chips"></div>
      <div id="param-mode-summary" class="muted" style="font-size:0.8rem;"></div>
      <div id="job-progress" class="job-progress" hidden>
        <div class="progress-track"><div id="progress-bar" class="progress-bar"></div></div>
        <div class="progress-meta">
          <span id="progress-text">—</span>
          <span id="job-state"></span>
        </div>
      </div>
      <div id="logs" class="log-view" hidden></div>
    </section>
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
          <div id="strong-corrs"></div>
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
  const freeChipsBox = container.querySelector<HTMLElement>("#free-chips")!;
  const modeSummary = container.querySelector<HTMLElement>("#param-mode-summary")!;
  const profileSelect = container.querySelector<HTMLSelectElement>("#profile-param")!;
  const analyzeBtn = container.querySelector<HTMLButtonElement>("#analyze")!;
  const cancelBtn = container.querySelector<HTMLButtonElement>("#cancel-job")!;
  const streamPill = container.querySelector<HTMLElement>("#stream-pill")!;
  const progressBox = container.querySelector<HTMLElement>("#job-progress")!;
  const progressBar = container.querySelector<HTMLElement>("#progress-bar")!;
  const progressText = container.querySelector<HTMLElement>("#progress-text")!;
  const jobStateEl = container.querySelector<HTMLElement>("#job-state")!;
  const logsBox = container.querySelector<HTMLElement>("#logs")!;
  const profileBox = container.querySelector<HTMLElement>("#profile")!;

  let disposed = false;
  let params: ParamState[] = [];
  let activeJobId: string | null = null;
  let jobAbort: AbortController | null = null;
  const viewAbort = new AbortController();
  let profileChart: InteractiveLineChart | null = null;

  const refreshParamAwareness = (): void => {
    const freeIds = getFreeParamIds(params);
    const currentSel = profileSelect.value;
    profileSelect.innerHTML = freeIds.length
      ? freeIds
          .map((id) => {
            const p = params.find((x) => x.id === id);
            return `<option value="${escapeHtml(id)}">${escapeHtml(p?.symbol ?? id)}</option>`;
          })
          .join("")
      : `<option value="">—</option>`;
    if (freeIds.includes(currentSel)) {
      profileSelect.value = currentSel;
    }

    const freeList = params.filter((p) => p.mode === "free").map((p) => p.symbol);
    const boundedList = params.filter((p) => p.mode === "bounded").map((p) => p.symbol);
    const priorList = params.filter((p) => p.mode === "prior").map((p) => p.symbol);
    const fixedCount = params.filter((p) => p.mode === "fixed").length;
    const parts = [
      `آزاد: ${freeList.length ? freeList.join(", ") : "—"}`,
      boundedList.length ? `مقید: ${boundedList.join(", ")}` : "",
      priorList.length ? `پیشین: ${priorList.join(", ")}` : "",
      `ثابت: ${fixedCount}`,
    ].filter(Boolean);
    modeSummary.textContent = parts.join(" · ");

    renderFreeParamChips(freeChipsBox, params, {
      label: fa.synthetic.freeParams,
      syncLab: true,
      onChange: () => refreshParamAwareness(),
    });
  };

  const ensureObservation = async (signal: AbortSignal): Promise<{ observation: ObservationInput }> => {
    const lab = getLabState();
    if (lab.observation && lab.observation.kind === "spectrum") {
      return { observation: lab.observation };
    }
    const noise = Number(container.querySelector<HTMLInputElement>("#noise")?.value ?? 0);
    const seed = Number(container.querySelector<HTMLInputElement>("#seed")?.value ?? 0);
    const response = await api.synthetic(
      {
        settings: toSettings(params),
        kind: "spectrum",
        noise_sigma: noise,
        seed,
        label: "uncertainty-baseline",
      },
      { signal },
    );
    const observation: ObservationInput = {
      kind: "spectrum",
      wavelength_nm: response.wavelength_nm,
      reflectance: response.values,
      label: "uncertainty-baseline",
      source: response.meta,
    };
    setLabState({ observation, fingerprint: response.fingerprint, truth: null });
    return { observation };
  };

  const analyze = async (): Promise<void> => {
    if (activeJobId) return;
    const freeIds = getFreeParamIds(params);
    if (freeIds.length === 0) {
      setBanner(banner, "warning", fa.controls.noFreeParams);
      showToast(fa.controls.noFreeParams, "warning");
      return;
    }

    const settings = toSettings(params);
    const paramId = profileSelect.value || freeIds[0];
    const nStarts = Number(container.querySelector<HTMLInputElement>("#starts")?.value ?? 8);
    const seed = Number(container.querySelector<HTMLInputElement>("#seed")?.value ?? 7);

    analyzeBtn.disabled = true;
    cancelBtn.hidden = false;
    cancelBtn.disabled = false;
    progressBox.hidden = false;
    logsBox.hidden = false;
    streamPill.hidden = false;
    progressBar.style.width = "0%";
    progressText.textContent = "در حال محاسبه تشخیص یاکوبین…";
    jobStateEl.innerHTML = stateBadge("running");
    setBanner(banner, "info", "در حال تحلیل حساسیت و عدم‌قطعیت (تشخیص‌های موضعی)…");

    jobAbort = new AbortController();
    let submittedRunId: string | null = null;
    try {
      const { observation } = await ensureObservation(jobAbort.signal);
      if (disposed) return;

      const truth = getLabState().truth;
      const estimates = truth
        ? Object.fromEntries(
            Object.entries(truth).filter(
              ([id]) => settings[id] && settings[id].mode !== "fixed",
            ),
          )
        : undefined;

      const diagResp = await api.diagnostics(
        {
          observation,
          settings,
          estimates: estimates && Object.keys(estimates).length ? estimates : undefined,
        },
        { signal: jobAbort.signal },
      );
      if (disposed) return;
      renderDiagnostics(diagResp.diagnostics);

      const record = await api.uncertainty(
        {
          observation,
          settings,
          estimates: estimates && Object.keys(estimates).length ? estimates : undefined,
          analyses: ["multistart", "profile"],
          multistart: { n_starts: nStarts, seed },
          profile: { parameter_ids: [paramId], n_steps: 11, threshold: 1.0 },
          optimizer: { algorithm: "local", max_nfev: 100 },
          wait: false,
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
          progressBar.style.width = `${Math.round((update.progress ?? 0) * 100)}%`;
          progressText.textContent = update.message || "…";
          jobStateEl.innerHTML = stateBadge(update.state);
          logsBox.innerHTML = renderLogLines(update.logs ?? []);
        },
        { signal: jobAbort.signal },
      );
      removeActiveJob(done.run_id);
      if (disposed) return;

      if (done.state === "cancelled") {
        setBanner(banner, "warning", "تحلیل عدم‌قطعیت لغو شد.");
        showToast("تحلیل عدم‌قطعیت لغو شد.", "warning");
        return;
      }
      if (done.state !== "succeeded" || !done.result) {
        throw new Error(done.error?.message ?? done.message ?? "تحلیل ناموفق بود.");
      }

      const result = done.result as {
        multistart?: MultistartResult;
        profiles?: Record<string, ProfileResult>;
      };
      if (result.multistart) renderMultistart(result.multistart);
      const profile = result.profiles?.[paramId];
      if (profile) renderProfile(profile);

      progressBar.style.width = "100%";
      setBanner(banner, "success", `تحلیل انجام شد. ${fa.uncertainty.honestNote}`);
      showToast("تحلیل حساسیت و عدم‌قطعیت انجام شد.", "success");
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
        analyzeBtn.disabled = false;
        cancelBtn.hidden = true;
        streamPill.hidden = true;
      }
    }
  };

  function renderDiagnostics(diagnostics: Diagnostics): void {
    const verdict = identifiabilityVerdict(diagnostics);
    const collin = computeCollinearity(diagnostics);
    container.querySelector("#conditioning")!.innerHTML = `
      <div style="margin-bottom:8px;">
        <span class="verdict-badge ${verdict.cls}">${escapeHtml(verdict.text)}</span>
      </div>
      <div class="metrics-row">
        <span class="metric"><b>رتبه</b><span class="ltr num">${diagnostics.rank} / ${diagnostics.n_free}</span></span>
        <span class="metric"><b>شرط ماتریس</b><span class="ltr num">${
          diagnostics.condition_number_infinite ? "∞" : fmt(diagnostics.condition_number, 2)
        }</span></span>
        <span class="metric"><b>${fa.uncertainty.collinearity}</b><span class="ltr num">${
          collin.gamma === null ? "—" : collin.gamma === Infinity ? "∞" : fmt(collin.gamma, 2)
        }</span></span>
        <span class="metric"><b>مشاهده‌ها</b><span class="num">${diagnostics.n_observations}</span></span>
      </div>
      <p class="label-note">${escapeHtml(String(diagnostics.labels.identifiability ?? fa.science.localDiagnosticOnly))}</p>`;

    container.querySelector("#sensitivity")!.innerHTML = barChart(
      diagnostics.parameters.map((item) => ({
        label: item.symbol,
        value: item.relative_sensitivity,
        highlight: item.weak,
      })),
    );

    const ids = diagnostics.parameters.map((item) => item.id);
    const labels = diagnostics.parameters.map((item) => item.symbol);
    const matrix = ids.map((row) =>
      ids.map((col) => diagnostics.correlation[row]?.[col] ?? null),
    );
    container.querySelector("#correlation")!.innerHTML = heatmap(labels, matrix);

    const strongBox = container.querySelector("#strong-corrs")!;
    if (diagnostics.strong_correlations?.length) {
      strongBox.innerHTML = table(
        ["پارامتر A", "پارامتر B", "هم‌بستگی (r)"],
        diagnostics.strong_correlations.map((c) => [c.a, c.b, fmt(c.correlation, 3)]),
      );
    } else {
      strongBox.innerHTML = "";
    }

    const diagWarnHtml = warnList(diagnostics.warnings);
    container.querySelector("#diag-warnings")!.innerHTML =
      diagWarnHtml || `<p class="muted" style="margin-top:8px;">بدون هشدار تشخیصی.</p>`;
  }

  function renderMultistart(payload: MultistartResult): void {
    const rawRuns = (payload as unknown as { runs?: { success?: boolean; estimates?: Record<string, number> }[] }).runs;
    const rows = Object.entries(payload.dispersion).map(([id, rawStats]) => {
      const stats = rawStats as ExtendedDispersion;
      const pDef = params.find((p) => p.id === id);
      let p5 = typeof stats.p5 === "number" ? stats.p5 : null;
      let p50 = typeof stats.p50 === "number" ? stats.p50 : null;
      let p95 = typeof stats.p95 === "number" ? stats.p95 : null;
      let nearCount: number | null =
        typeof stats.n_near_boundary === "number" ? stats.n_near_boundary : null;

      // Compute percentiles/boundary hits only if real per-start estimates exist in payload.
      if (Array.isArray(rawRuns)) {
        const vals = rawRuns
          .filter((r) => r.success !== false && typeof r.estimates?.[id] === "number")
          .map((r) => r.estimates![id])
          .sort((a, b) => a - b);
        if (vals.length > 0) {
          if (p5 === null) p5 = quantile(vals, 0.05);
          if (p50 === null) p50 = quantile(vals, 0.5);
          if (p95 === null) p95 = quantile(vals, 0.95);
          if (nearCount === null && pDef) {
            const span = pDef.maximum - pDef.minimum || 1;
            const eps = 0.01 * span;
            nearCount = vals.filter(
              (v) => v <= pDef.minimum + eps || v >= pDef.maximum - eps,
            ).length;
          }
        }
      }

      return [
        pDef?.symbol ?? id,
        p5 === null ? "—" : fmt(p5, 4),
        p50 === null ? "—" : fmt(p50, 4),
        p95 === null ? "—" : fmt(p95, 4),
        fmt(stats.std, 4),
        fmt(stats.min, 4),
        fmt(stats.max, 4),
        nearCount === null ? "—" : `${nearCount}/${payload.n_successful}`,
      ];
    });

    container.querySelector("#multistart")!.innerHTML = `
      <div class="metrics-row">
        <span class="metric"><b>موفقیت</b><span class="ltr num">${payload.n_successful} / ${payload.n_starts}</span></span>
        <span class="metric"><b>نرخ</b><span class="num">${fmt(payload.success_rate * 100, 0)}٪</span></span>
      </div>
      ${table(["پارامتر", "p5", "p50", "p95", "sd", "کف", "سقف", "نزدیک مرز"], rows)}
      <p class="label-note lab-local-note">${escapeHtml(
        payload.labels.uncertainty || fa.uncertainty.honestNote,
      )}</p>
      ${warnList(payload.warnings)}`;
  }

  function renderProfile(payload: ProfileResult): void {
    const series = payload.grid.map((point, index) => ({
      x: point.value,
      y: payload.delta[index] ?? 0,
    }));
    const pDef = params.find((p) => p.id === payload.parameter_id);
    const label = pDef?.symbol ?? payload.parameter_id;
    profileChart?.destroy();
    profileChart = new InteractiveLineChart(profileBox, {
      xLabel: `${label}${pDef?.unit ? ` (${pDef.unit})` : ""}`,
      yLabel: "Δobjective",
      horizontalLine: payload.threshold_ssr,
      height: 260,
    });
    profileChart.setSeries([{ label: `Δهدف ${label}`, points: series, color: "#39d98a" }]);

    container.querySelector("#profile-info")!.innerHTML = `
      <div class="metrics-row">
        <span class="metric"><b>${fa.uncertainty.interval}</b><span class="ltr num">[${fmt(
          payload.interval[0],
          4,
        )}, ${fmt(payload.interval[1], 4)}]</span></span>
        <span class="metric"><b>${fa.uncertainty.closed}</b>${
          payload.interval_closed ? "✓" : fa.uncertainty.open
        }</span>
        <span class="metric"><b>σ² منبع</b><span class="ltr">${escapeHtml(
          payload.sigma2_source ?? "—",
        )}</span></span>
      </div>
      <p class="label-note lab-local-note">${escapeHtml(
        payload.labels.interval || fa.uncertainty.honestNote,
      )}</p>
      ${warnList(payload.warnings)}`;
  }

  analyzeBtn.addEventListener("click", () => void analyze());
  cancelBtn.addEventListener("click", () => {
    cancelBtn.disabled = true;
    progressText.textContent = fa.common.cancelling;
    if (activeJobId) {
      void api.cancelJob(activeJobId).catch((err) => {
        if (!disposed) showToast(errorMessage(err), "error");
      });
    }
  });

  try {
    const registry = await api.parameters({ signal: viewAbort.signal });
    if (disposed) return () => undefined;
    params = loadParams(registry.parameters as ParameterDefinition[]);

    const preset = consumeRerunPreset("uncertainty");
    if (preset) {
      if (preset.settings) applySettingsPreset(params, preset.settings);
      if (preset.observation) setLabState({ observation: preset.observation, fingerprint: null });
      syncSettingsToLab(params);
    } else if (!restoreSettingsFromLab(params)) {
      for (const item of params) {
        if (item.id === "cab" || item.id === "lai") item.mode = "free";
      }
    }

    refreshParamAwareness();
    await api.health({ signal: viewAbort.signal }).catch(() => undefined);
    setBanner(banner, "info", fa.uncertainty.description);
  } catch (error) {
    if (!disposed && !isAbort(error)) {
      setBanner(banner, "error", errorMessage(error));
    }
  }

  return () => {
    disposed = true;
    jobAbort?.abort();
    viewAbort.abort();
    profileChart?.destroy();
    profileChart = null;
  };
}
