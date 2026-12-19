/** Experiment lab: designs, job progress, summary and reproducibility. */

import { api, waitForJob } from "../api/client";
import type { ExperimentOutcome, JobRecord } from "../api/types";
import { errorMessage, escapeHtml, fmt, setBanner, stateBadge, table } from "../components/ui";
import { fa } from "../i18n/fa";

export async function renderExperiments(container: HTMLElement): Promise<void> {
  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">AUTOMATED EXPERIMENTS</p>
        <h1>${fa.experiments.heading}</h1>
        <p class="subhead">${fa.experiments.description}</p>
      </div>
    </div>
    <div id="banner" class="notice info"></div>
    <div class="lab-grid">
      <aside class="panel">
        <div class="panel-heading"><h2>${fa.experiments.design}</h2></div>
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
          <label>${fa.experiments.noiseLevels}
            <input id="noise" type="text" value="0,0.004">
          </label>
          <label>${fa.experiments.repetitions}
            <input id="repetitions" type="number" value="1" min="1" max="20" step="1">
          </label>
          <label>${fa.experiments.nCases}
            <input id="cases" type="number" value="6" min="1" max="100" step="1">
          </label>
          <label>${fa.experiments.algorithms}
            <input id="algorithms" type="text" value="hybrid,lut">
          </label>
          <label>${fa.experiments.nStarts}
            <input id="starts" type="number" value="6" min="2" max="40" step="1">
          </label>
          <label>${fa.common.algorithm} (${fa.common.value})
            <select id="algorithm">
              <option value="hybrid">hybrid</option>
              <option value="lut">lut</option>
              <option value="local">local</option>
              <option value="de">de</option>
              <option value="anneal">anneal</option>
            </select>
          </label>
        </div>
        <button id="submit" class="primary-button full">${fa.experiments.submit}</button>
        <div id="job-progress" class="job-progress" hidden>
          <div class="progress-track"><div id="progress-bar" class="progress-bar"></div></div>
          <div class="progress-meta"><span id="progress-text">—</span><span id="job-state"></span></div>
        </div>
        <div id="logs" class="log-view" hidden></div>
      </aside>
      <div class="stack">
        <section class="panel">
          <div class="panel-heading"><h2>${fa.experiments.summary}</h2>
            <span id="export-links" class="export-links"></span>
          </div>
          <div id="summary">${fa.common.loading}</div>
        </section>
        <section class="panel">
          <div class="panel-heading"><h2>${fa.experiments.reproduction}</h2></div>
          <div id="reproduction">—</div>
        </section>
      </div>
    </div>`;

  const banner = container.querySelector<HTMLElement>("#banner")!;
  const progressBox = container.querySelector<HTMLElement>("#job-progress")!;
  const bar = container.querySelector<HTMLElement>("#progress-bar")!;
  const progressText = container.querySelector<HTMLElement>("#progress-text")!;
  const jobState = container.querySelector<HTMLElement>("#job-state")!;
  const logsBox = container.querySelector<HTMLElement>("#logs")!;

  const parseList = (raw: string): number[] =>
    raw
      .split(",")
      .map((item) => Number(item.trim()))
      .filter((value) => Number.isFinite(value));

  const submit = async (): Promise<void> => {
    const button = container.querySelector<HTMLButtonElement>("#submit");
    if (button) button.disabled = true;
    progressBox.hidden = false;
    logsBox.hidden = false;
    bar.style.width = "0%";
    progressText.textContent = "در صف انتظار…";
    try {
      const design = container.querySelector<HTMLSelectElement>("#design")!.value;
      const seed = Number(container.querySelector<HTMLInputElement>("#seed")!.value);
      const noiseLevels = parseList(container.querySelector<HTMLInputElement>("#noise")!.value);
      const repetitions = Number(container.querySelector<HTMLInputElement>("#repetitions")!.value);
      const nCases = Number(container.querySelector<HTMLInputElement>("#cases")!.value);
      const algorithms = container
        .querySelector<HTMLInputElement>("#algorithms")!.value.split(",").map((s) => s.trim()).filter(Boolean);
      const nStarts = Number(container.querySelector<HTMLInputElement>("#starts")!.value);
      const algorithm = container.querySelector<HTMLSelectElement>("#algorithm")!.value;

      const designPayload: Record<string, unknown> = { kind: design, seed, algorithm };
      if (design === "noise" || design === "algorithms") {
        designPayload.noise_levels = noiseLevels;
        designPayload.repetitions = repetitions;
      }
      if (design === "lhs") designPayload.n_cases = nCases;
      if (design === "algorithms") designPayload.algorithms = algorithms;
      if (design === "multistart") {
        designPayload.noise_levels = noiseLevels;
        designPayload.repetitions = repetitions;
        designPayload.n_starts = nStarts;
      }
      if (design === "sweep") {
        designPayload.sweep = { cab: [30, 45, 60], lai: [2, 4] };
        designPayload.noise_levels = [noiseLevels[0] ?? 0];
      }

      const record = await api.experiment({
        settings: defaultExperimentSettings(),
        design: designPayload,
        optimizer: { algorithm, lut_samples: 40, top_k: 1, max_nfev: 100, seed },
        wait: false,
        title: `آزمایش ${fa.experiments.designs[design as keyof typeof fa.experiments.designs] ?? design}`,
      });
      setBanner(banner, "info", `کار ${record.run_id} ثبت شد.`);
      const done = await waitForJob(
        record.run_id,
        (update) => {
          bar.style.width = `${Math.round(update.progress * 100)}%`;
          progressText.textContent = update.message || "…";
          jobState.innerHTML = stateBadge(update.state);
          logsBox.innerHTML = update.logs
            .slice(-12)
            .map(
              (entry) =>
                `<div class="log-line level-${escapeHtml(entry.level)}">[${escapeHtml(
                  entry.ts.slice(11, 19),
                )}] ${escapeHtml(entry.message)}</div>`,
            )
            .join("");
        },
      );
      jobState.innerHTML = stateBadge(done.state);
      if (done.state !== "succeeded" || !done.result) {
        throw new Error(done.error?.message ?? `اجرای کار ${done.state}`);
      }
      const outcome = done.result as unknown as ExperimentOutcome;
      renderSummary(outcome, done);
      await checkReproduction(outcome.manifest as Record<string, unknown>);
      setBanner(
        banner,
        "success",
        `آزمایش تمام شد: ${outcome.cases.length} حالت. ${outcome.labels.claim ?? ""}`,
      );
    } catch (error) {
      setBanner(banner, "error", errorMessage(error));
      jobState.innerHTML = stateBadge("failed");
    } finally {
      if (button) button.disabled = false;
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
      const check = await api.reconstruct(manifest);
      if (check.reconstructable) {
        box.innerHTML = `<p class="ok-note">✓ ${fa.experiments.manifestOk}</p>`;
      } else {
        box.innerHTML = `<p class="warn-note">⚠ ${fa.experiments.manifestBad}</p>${table(
          ["وابستگی", "جزئیات"],
          check.missing.map((item) => [item.dependency, item.detail]),
        )}`;
      }
    } catch (error) {
      box.innerHTML = `<p class="warn-note">${escapeHtml(errorMessage(error))}</p>`;
    }
  }

  container.querySelector("#submit")?.addEventListener("click", () => void submit());

  try {
    await api.health();
    setBanner(banner, "info", fa.experiments.description);
    container.querySelector<HTMLElement>("#summary")!.innerHTML = `<p class="muted">${fa.common.noRuns}</p>`;
  } catch (error) {
    setBanner(banner, "error", errorMessage(error));
  }
}

function defaultExperimentSettings(): Record<
  string,
  { value: number; mode: "free" | "fixed" }
> {
  // Built synchronously from known defaults; the backend validates against the
  // registry and fills anything missing with registry defaults.
  return {
    n: { value: 1.5, mode: "fixed" },
    cab: { value: 40, mode: "free" },
    car: { value: 8, mode: "fixed" },
    cbrown: { value: 0, mode: "fixed" },
    cw: { value: 0.015, mode: "fixed" },
    cm: { value: 0.009, mode: "fixed" },
    ant: { value: 0, mode: "fixed" },
    lai: { value: 3, mode: "free" },
    lidfa: { value: 50, mode: "fixed" },
    hspot: { value: 0.1, mode: "fixed" },
    tts: { value: 30, mode: "fixed" },
    tto: { value: 0, mode: "fixed" },
    psi: { value: 0, mode: "fixed" },
    rsoil: { value: 1, mode: "fixed" },
    psoil: { value: 1, mode: "fixed" },
  };
}
