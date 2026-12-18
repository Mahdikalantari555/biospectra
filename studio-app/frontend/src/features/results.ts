/** Results explorer: run catalogue, logs and artifact downloads. */

import { api } from "../api/client";
import type { JobRecord, RunSummary } from "../api/types";
import { errorMessage, escapeHtml, setBanner, stateBadge } from "../components/ui";
import { fa } from "../i18n/fa";

export async function renderResults(container: HTMLElement): Promise<void> {
  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">RUNS &amp; EXPORTS</p>
        <h1>${fa.results.heading}</h1>
        <p class="subhead">رکوردهای اجرا، گزارش‌ها و پرونده‌های علمی</p>
      </div>
      <div class="view-actions">
        <button id="refresh" class="secondary-button">بازخوانی فهرست</button>
      </div>
    </div>
    <div id="banner" class="notice info"></div>
    <div class="lab-grid">
      <aside class="panel">
        <div class="panel-heading"><h2>فهرست اجراها</h2></div>
        <div id="runs">${fa.common.loading}</div>
      </aside>
      <div class="stack">
        <section class="panel">
          <div class="panel-heading"><h2>${fa.results.detail}</h2><span id="detail-state"></span></div>
          <div id="detail"><div class="chart-placeholder">یک اجرا را انتخاب کنید.</div></div>
        </section>
        <section class="panel">
          <div class="panel-heading"><h2>${fa.common.artifacts}</h2></div>
          <div id="artifacts">—</div>
        </section>
      </div>
    </div>`;

  const banner = container.querySelector<HTMLElement>("#banner")!;
  const runsBox = container.querySelector<HTMLElement>("#runs")!;
  const detailBox = container.querySelector<HTMLElement>("#detail")!;
  const detailState = container.querySelector<HTMLElement>("#detail-state")!;
  const artifactsBox = container.querySelector<HTMLElement>("#artifacts")!;

  const showDetail = async (runId: string): Promise<void> => {
    try {
      const record: JobRecord = await api.run(runId);
      detailState.innerHTML = stateBadge(record.state);
      const isExperiment = record.kind === "experiment" && record.result;
      const resultPreview = isExperiment
        ? (record.result as { summary?: unknown }).summary
        : record.result;
      detailBox.innerHTML = `
        <div class="metrics-row">
          <span class="metric"><b>شناسه</b><span dir="ltr">${escapeHtml(record.run_id)}</span></span>
          <span class="metric"><b>${fa.common.kind}</b>${escapeHtml(record.kind)}</span>
          <span class="metric"><b>${fa.common.title}</b>${escapeHtml(
            String(record.metadata?.title ?? "—"),
          )}</span>
          <span class="metric"><b>${fa.common.created}</b>${escapeHtml(
            record.created_at ?? "—",
          )}</span>
        </div>
        ${record.error ? `<p class="warn-note">⚠ ${fa.results.runFailed} ${escapeHtml(record.error.message)}</p>` : ""}
        <div class="panel-heading"><h2>${fa.results.viewLogs}</h2></div>
        <div class="log-view">
          ${record.logs
            .map(
              (entry) =>
                `<div class="log-line level-${escapeHtml(entry.level)}">[${escapeHtml(
                  entry.ts.slice(11, 19),
                )}] ${escapeHtml(entry.message)}</div>`,
            )
            .join("") || "<div class='muted'>—</div>"}
        </div>
        <div class="panel-heading"><h2>خلاصه نتیجه</h2></div>
        <pre class="json-preview">${escapeHtml(
          JSON.stringify(resultPreview ?? {}, null, 2).slice(0, 4000),
        )}</pre>`;

      const exports = await api.exports(runId);
      artifactsBox.innerHTML = exports.artifacts.length
        ? exports.artifacts
            .map(
              (item) =>
                `<a class="export-link" href="${api.exportUrl(runId, item.name)}" download>${escapeHtml(
                  item.name,
                )}</a><span class="muted">(${item.size} B)</span>`,
            )
            .join(" ")
        : `<span class="muted">—</span>`;
    } catch (error) {
      setBanner(banner, "error", errorMessage(error));
    }
  };

  const refresh = async (): Promise<void> => {
    try {
      const { runs } = await api.runs();
      runsBox.innerHTML = runs.length
        ? `<ul class="run-list">${runs
            .map(
              (item: RunSummary) => `
            <li>
              <button class="run-item" data-run="${escapeHtml(item.run_id)}">
                <span class="run-title">${escapeHtml(item.title || item.run_id)}</span>
                <span class="run-meta">${escapeHtml(item.kind ?? "—")} · ${stateBadge(
                  item.state ?? "queued",
                )}</span>
              </button>
            </li>`,
            )
            .join("")}</ul>`
        : `<p class="muted">${fa.common.noRuns}</p>`;
      runsBox.querySelectorAll<HTMLButtonElement>("[data-run]").forEach((button) => {
        button.addEventListener("click", () => void showDetail(button.dataset.run!));
      });
    } catch (error) {
      runsBox.innerHTML = `<p class="warn-note">${escapeHtml(errorMessage(error))}</p>`;
    }
  };

  container.querySelector("#refresh")?.addEventListener("click", () => void refresh());
  setBanner(banner, "info", "رکوردها شامل پیکربندی، زمان‌ها، گزارش‌ها و ارجاع خروجی‌ها هستند.");
  await refresh();
}
