/** Results explorer: search/filter, inline metadata edit, delete, quick rerun,
 * split-view multi-run comparison, formatted LTR logs, and rich artifact previews. */

import { api } from "../api/client";
import type { JobRecord, RunCompareResult, RunSummary, StatusLegendItem } from "../api/types";
import { navigate, showToast, type ViewDispose } from "../app/shell";
import { getLabState, setRerunPreset, type RerunTarget } from "../app/state";
import {
  normalizeStatusLegend,
  RasterCanvas,
  type RasterColormap,
} from "../components/raster-canvas";
import {
  confirmDialog,
  errorMessage,
  escapeHtml,
  fmtBytes,
  fmtLtr,
  formatLogLine,
  setBanner,
  stateBadge,
  warnList,
} from "../components/ui";
import { fa } from "../i18n/fa";
import "../styles/satellite.css";

const STATE_OPTIONS: { id: string; label: string }[] = [
  { id: "all", label: fa.common.all },
  { id: "succeeded", label: "موفق" },
  { id: "running", label: "در حال اجرا" },
  { id: "queued", label: "در صف" },
  { id: "failed", label: "ناموفق" },
  { id: "cancelled", label: "لغوشده" },
];

const KIND_LABELS: Record<string, string> = {
  inversion: "وارون‌سازی",
  uncertainty: "عدم‌قطعیت",
  experiment: "آزمایش",
  raster: "ماهواره",
  satellite: "ماهواره",
  synthetic: "مصنوعی",
};

function mapKindToTarget(kind: string | null | undefined): RerunTarget {
  switch (kind) {
    case "uncertainty":
      return "uncertainty";
    case "experiment":
      return "experiments";
    case "raster":
    case "satellite":
      return "satellite";
    case "synthetic":
      return "synthetic";
    default:
      return "workbench";
  }
}

function classifyArtifact(name: string): {
  ext: string;
  badge: string;
  cls: string;
  isImage: boolean;
  isTif: boolean;
} {
  const lower = name.toLowerCase();
  const ext = lower.includes(".") ? lower.slice(lower.lastIndexOf(".") + 1) : "";
  if (ext === "tif" || ext === "tiff") {
    return { ext, badge: "GeoTIFF", cls: "tif", isImage: false, isTif: true };
  }
  if (ext === "png" || ext === "svg" || ext === "jpg" || ext === "jpeg" || ext === "webp") {
    return { ext, badge: ext.toUpperCase(), cls: "img", isImage: true, isTif: false };
  }
  if (ext === "csv" || ext === "tsv") {
    return { ext, badge: ext.toUpperCase(), cls: "csv", isImage: false, isTif: false };
  }
  if (ext === "json") {
    return { ext, badge: "JSON", cls: "", isImage: false, isTif: false };
  }
  return { ext, badge: ext ? ext.toUpperCase() : "FILE", cls: "", isImage: false, isTif: false };
}

function formatCompareValue(value: number | null | undefined): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  const abs = Math.abs(value);
  if (abs === 0) return "0";
  if (abs < 0.001 || abs >= 10000) return value.toExponential(3);
  return value.toFixed(4);
}

function rowValuesDiffer(values: (number | null | undefined)[]): boolean {
  const valid = values.filter((v): v is number => typeof v === "number" && Number.isFinite(v));
  if (valid.length <= 1) return false;
  const first = valid[0];
  return valid.some((v) => Math.abs(v - first) > 1e-9);
}

export async function renderResults(container: HTMLElement): Promise<ViewDispose> {
  const abortController = new AbortController();
  const { signal } = abortController;
  let disposed = false;

  let allRuns: RunSummary[] = [];
  let searchQuery = "";
  let kindFilter = "all";
  let stateFilter = "all";
  let selectedRunId: string | null = null;
  let currentRecord: JobRecord | null = null;
  const compareIds = new Set<string>();
  let showFullJson = false;
  let showLogs = true;
  let statusLegend: StatusLegendItem[] = [];
  let artifactCanvas: RasterCanvas | null = null;

  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">RUNS &amp; EXPORTS</p>
        <h1>${fa.results.heading}</h1>
        <p class="subhead">جستجو، فیلتر، ویرایش فراداده، مقایسه کنارهم و دریافت پرونده‌های علمی</p>
      </div>
      <div class="view-actions">
        <button type="button" id="refresh" class="secondary-button">بازخوانی فهرست</button>
      </div>
    </div>
    <div id="banner" class="notice info"></div>
    <div class="lab-grid">
      <aside class="panel">
        <div class="panel-heading">
          <h2>فهرست اجراها</h2>
          <span id="runs-count" class="count">0</span>
        </div>
        <div class="results-filters">
          <div class="results-search-row">
            <input id="search-input" class="search-input" type="search" placeholder="${fa.results.searchPlaceholder}" aria-label="${fa.common.search}">
          </div>
          <div id="kind-chips" class="chip-group" role="group" aria-label="${fa.common.kind}"></div>
          <div id="state-chips" class="chip-group" role="group" aria-label="${fa.common.state}"></div>
        </div>
        <div id="compare-bar" class="results-compare-bar" hidden>
          <span id="compare-count"></span>
          <div class="toolbar">
            <button type="button" id="compare-btn" class="primary-button sat-small-btn">${fa.results.compareSelected}</button>
            <button type="button" id="clear-compare-btn" class="secondary-button sat-small-btn">${fa.results.clearSelection}</button>
          </div>
        </div>
        <div id="runs">${fa.common.loading}</div>
      </aside>
      <div class="stack">
        <section id="compare-panel" class="panel compare-panel" hidden>
          <div class="panel-heading">
            <h2>${fa.results.compareTitle}</h2>
            <button type="button" id="close-compare" class="secondary-button sat-small-btn">${fa.common.close}</button>
          </div>
          <div id="compare-body"></div>
        </section>

        <section class="panel">
          <div class="panel-heading">
            <h2>${fa.results.detail}</h2>
            <span id="detail-state"></span>
          </div>
          <div id="detail"><div class="chart-placeholder">یک اجرا را از فهرست انتخاب کنید.</div></div>
        </section>

        <section class="panel">
          <div class="panel-heading"><h2>${fa.common.artifacts}</h2></div>
          <div id="artifacts"><span class="muted">—</span></div>
          <div id="artifact-preview" class="artifact-preview-box" hidden></div>
        </section>
      </div>
    </div>`;

  const banner = container.querySelector<HTMLElement>("#banner")!;
  const searchInput = container.querySelector<HTMLInputElement>("#search-input")!;
  const kindChipsEl = container.querySelector<HTMLElement>("#kind-chips")!;
  const stateChipsEl = container.querySelector<HTMLElement>("#state-chips")!;
  const runsCountEl = container.querySelector<HTMLElement>("#runs-count")!;
  const runsBox = container.querySelector<HTMLElement>("#runs")!;
  const compareBar = container.querySelector<HTMLElement>("#compare-bar")!;
  const compareCountEl = container.querySelector<HTMLElement>("#compare-count")!;
  const compareBtn = container.querySelector<HTMLButtonElement>("#compare-btn")!;
  const clearCompareBtn = container.querySelector<HTMLButtonElement>("#clear-compare-btn")!;
  const comparePanel = container.querySelector<HTMLElement>("#compare-panel")!;
  const compareBody = container.querySelector<HTMLElement>("#compare-body")!;
  const closeCompareBtn = container.querySelector<HTMLButtonElement>("#close-compare")!;
  const detailBox = container.querySelector<HTMLElement>("#detail")!;
  const detailState = container.querySelector<HTMLElement>("#detail-state")!;
  const artifactsBox = container.querySelector<HTMLElement>("#artifacts")!;
  const artifactPreviewBox = container.querySelector<HTMLElement>("#artifact-preview")!;

  const updateCompareBar = (): void => {
    const n = compareIds.size;
    if (n === 0) {
      compareBar.hidden = true;
      return;
    }
    compareBar.hidden = false;
    compareCountEl.textContent = `${n} اجرا انتخاب شده (${fa.results.compareHint})`;
    compareBtn.disabled = n < 2 || n > 4;
  };

  const renderFilterChips = (): void => {
    const kinds = Array.from(
      new Set(allRuns.map((r) => r.kind).filter((k): k is string => Boolean(k))),
    ).sort();
    kindChipsEl.innerHTML = [
      `<button type="button" class="chip ${kindFilter === "all" ? "active" : ""}" data-kind="all">${fa.results.filterAll}</button>`,
      ...kinds.map(
        (k) =>
          `<button type="button" class="chip ${kindFilter === k ? "active" : ""}" data-kind="${escapeHtml(k)}">${escapeHtml(KIND_LABELS[k] ?? k)}</button>`,
      ),
    ].join("");
    kindChipsEl.querySelectorAll<HTMLButtonElement>("[data-kind]").forEach((btn) => {
      btn.addEventListener("click", () => {
        kindFilter = btn.dataset.kind ?? "all";
        renderFilterChips();
        renderRunList();
      });
    });

    stateChipsEl.innerHTML = STATE_OPTIONS.map(
      (opt) =>
        `<button type="button" class="chip ${stateFilter === opt.id ? "active" : ""}" data-state="${opt.id}">${opt.label}</button>`,
    ).join("");
    stateChipsEl.querySelectorAll<HTMLButtonElement>("[data-state]").forEach((btn) => {
      btn.addEventListener("click", () => {
        stateFilter = btn.dataset.state ?? "all";
        renderFilterChips();
        renderRunList();
      });
    });
  };

  const filteredRuns = (): RunSummary[] => {
    const q = searchQuery.trim().toLowerCase();
    return allRuns.filter((run) => {
      if (kindFilter !== "all" && run.kind !== kindFilter) return false;
      if (stateFilter !== "all" && run.state !== stateFilter) return false;
      if (!q) return true;
      const haystack = [
        run.run_id,
        run.title ?? "",
        run.notes ?? "",
        run.kind ?? "",
        ...(Array.isArray(run.tags) ? run.tags : []),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  };

  const renderRunList = (): void => {
    const items = filteredRuns();
    runsCountEl.textContent = String(items.length);
    if (items.length === 0) {
      runsBox.innerHTML = `<p class="muted">${allRuns.length === 0 ? fa.common.noRuns : fa.results.empty}</p>`;
      return;
    }

    runsBox.innerHTML = `<ul class="run-list">${items
      .map((item) => {
        const isSelected = item.run_id === selectedRunId;
        const isChecked = compareIds.has(item.run_id);
        const tagsHtml =
          Array.isArray(item.tags) && item.tags.length > 0
            ? `<div class="run-tags">${item.tags
                .map((tag) => `<span class="tag tag-sm">${escapeHtml(tag)}</span>`)
                .join("")}</div>`
            : "";
        return `
          <li class="run-row">
            <label class="run-check-wrap" title="${fa.results.compareSelected}">
              <input type="checkbox" data-compare="${escapeHtml(item.run_id)}" ${isChecked ? "checked" : ""}>
            </label>
            <button type="button" class="run-item ${isSelected ? "selected" : ""}" data-run="${escapeHtml(item.run_id)}" style="flex:1">
              <span class="run-title">${escapeHtml(item.title || item.run_id)}</span>
              <span class="run-meta">${escapeHtml(KIND_LABELS[item.kind ?? ""] ?? item.kind ?? "—")} · ${stateBadge(item.state ?? "queued")}</span>
              ${tagsHtml}
            </button>
          </li>`;
      })
      .join("")}</ul>`;

    runsBox.querySelectorAll<HTMLButtonElement>("[data-run]").forEach((btn) => {
      btn.addEventListener("click", () => void showDetail(btn.dataset.run!));
    });

    runsBox.querySelectorAll<HTMLInputElement>("[data-compare]").forEach((checkbox) => {
      checkbox.addEventListener("change", () => {
        const id = checkbox.dataset.compare!;
        if (checkbox.checked) {
          if (compareIds.size >= 4) {
            checkbox.checked = false;
            showToast("حداکثر ۴ اجرا را می‌توان هم‌زمان مقایسه کرد.", "warning");
            return;
          }
          compareIds.add(id);
        } else {
          compareIds.delete(id);
        }
        updateCompareBar();
      });
    });
  };

  const clearArtifactPreview = (): void => {
    artifactCanvas?.dispose();
    artifactCanvas = null;
    artifactPreviewBox.hidden = true;
    artifactPreviewBox.innerHTML = "";
  };

  const ensureStatusLegend = async (): Promise<StatusLegendItem[]> => {
    if (statusLegend.length > 0) return statusLegend;
    try {
      statusLegend = normalizeStatusLegend(await api.statusLegend({ signal }));
    } catch {
      // Leave empty if unavailable.
    }
    return statusLegend;
  };

  const previewTiffArtifact = async (runId: string, name: string): Promise<void> => {
    clearArtifactPreview();
    artifactPreviewBox.hidden = false;
    artifactPreviewBox.innerHTML = `
      <div class="panel-heading">
        <span style="font-size:12px">پیش‌نمایش GeoTIFF: <span class="ltr">${escapeHtml(name)}</span></span>
        <button type="button" id="close-art-preview" class="secondary-button sat-small-btn">${fa.common.close}</button>
      </div>
      <div id="art-canvas-host" style="margin-top:8px"><span class="muted">${fa.common.loading}</span></div>`;
    artifactPreviewBox.querySelector("#close-art-preview")?.addEventListener("click", clearArtifactPreview);

    const isStatus = /(?:^|[/_-])status(?:\.tif{1,2})?$/i.test(name);
    const host = artifactPreviewBox.querySelector<HTMLElement>("#art-canvas-host")!;
    try {
      const [prev, legend] = await Promise.all([
        api.rasterPreview({ run_id: runId, export_name: name, max_size: 256 }, { signal }),
        isStatus ? ensureStatusLegend() : Promise.resolve(statusLegend),
      ]);
      if (disposed) return;
      host.innerHTML = "";
      const colormap: RasterColormap = isStatus ? "categorical-status" : "ylgnbu";
      artifactCanvas = new RasterCanvas(host, {
        colormap,
        statusLegend: legend.length > 0 ? legend : prev.status_legend ?? [],
        enableRoi: false,
        showHistogram: !isStatus,
      });
      artifactCanvas.setData(prev, { colormap });
    } catch (error) {
      if (disposed || (error instanceof Error && error.name === "AbortError")) return;
      host.innerHTML = `<p class="warn-note">⚠ ${escapeHtml(errorMessage(error))}</p>`;
    }
  };

  const previewImageArtifact = (runId: string, name: string): void => {
    clearArtifactPreview();
    artifactPreviewBox.hidden = false;
    artifactPreviewBox.innerHTML = `
      <div class="panel-heading">
        <span style="font-size:12px">پیش‌نمایش تصویر: <span class="ltr">${escapeHtml(name)}</span></span>
        <button type="button" id="close-art-preview" class="secondary-button sat-small-btn">${fa.common.close}</button>
      </div>
      <img class="artifact-preview-img" src="${api.exportUrl(runId, name)}" alt="${escapeHtml(name)}">`;
    artifactPreviewBox.querySelector("#close-art-preview")?.addEventListener("click", clearArtifactPreview);
  };

  const renderDetail = (record: JobRecord): void => {
    detailState.innerHTML = stateBadge(record.state);
    const isExperiment = record.kind === "experiment" && record.result;
    const summaryObj = isExperiment
      ? (record.result as { summary?: unknown }).summary
      : record.result;
    const jsonText = JSON.stringify(showFullJson ? record.result ?? {} : summaryObj ?? {}, null, 2);
    const title = String(record.metadata?.title ?? "");
    const notes = String(record.metadata?.notes ?? "");
    const tags = Array.isArray(record.metadata?.tags) ? record.metadata.tags.map(String) : [];

    detailBox.innerHTML = `
      <div class="metrics-row">
        <span class="metric"><b>شناسه</b><span class="ltr">${escapeHtml(record.run_id)}</span></span>
        <span class="metric"><b>${fa.common.kind}</b>${escapeHtml(KIND_LABELS[record.kind] ?? record.kind)}</span>
        <span class="metric"><b>${fa.common.title}</b>${escapeHtml(title || "—")}</span>
        <span class="metric"><b>${fa.common.created}</b><span class="ltr">${escapeHtml(record.created_at ?? "—")}</span></span>
        <span class="metric"><b>${fa.common.finished}</b><span class="ltr">${escapeHtml(record.finished_at ?? "—")}</span></span>
      </div>
      ${tags.length ? `<div class="run-tags" style="margin:6px 0">${tags.map((t) => `<span class="tag tag-sm">${escapeHtml(t)}</span>`).join("")}</div>` : ""}
      ${notes ? `<p class="label-note">${escapeHtml(notes)}</p>` : ""}
      ${record.error ? `<p class="warn-note">⚠ ${fa.results.runFailed} ${escapeHtml(record.error.message)}</p>` : ""}

      <div class="run-action-bar">
        <button type="button" id="toggle-edit-btn" class="secondary-button sat-small-btn">${fa.results.editMeta}</button>
        <button type="button" id="rerun-btn" class="secondary-button sat-small-btn">${fa.results.rerun}</button>
        <button type="button" id="delete-run-btn" class="danger-button sat-small-btn">${fa.results.deleteRun}</button>
      </div>

      <form id="edit-meta-form" class="run-edit-form" hidden>
        <label class="block-label">${fa.common.title}
          <input id="edit-title" type="text" value="${escapeHtml(title)}" dir="auto">
        </label>
        <label class="block-label">${fa.common.notes}
          <textarea id="edit-notes" rows="2" dir="auto">${escapeHtml(notes)}</textarea>
        </label>
        <label class="block-label">${fa.common.tags} (جداکننده: کاما)
          <input id="edit-tags" type="text" value="${escapeHtml(tags.join(", "))}" dir="auto" placeholder="sentinel, test, cw">
        </label>
        <div class="run-edit-actions">
          <button type="button" id="cancel-edit-btn" class="secondary-button sat-small-btn">${fa.common.cancel}</button>
          <button type="submit" class="primary-button sat-small-btn">${fa.common.save}</button>
        </div>
      </form>

      <div class="panel-heading section-divider">
        <h2>${fa.common.logs}</h2>
        <button type="button" id="toggle-logs-btn" class="text-button">${showLogs ? fa.results.hideLogs : fa.results.viewLogs}</button>
      </div>
      <div class="log-view" ${showLogs ? "" : "hidden"}>
        ${record.logs
          .map(
            (entry) =>
              `<div class="log-line level-${escapeHtml(entry.level)}">${formatLogLine(
                `[${entry.ts.slice(11, 19)}] ${entry.message}`,
              )}</div>`,
          )
          .join("") || "<div class='muted'>—</div>"}
      </div>

      <div class="panel-heading section-divider">
        <h2>${showFullJson ? "JSON کامل نتیجه" : "خلاصه نتیجه (JSON)"}</h2>
        <div class="toolbar">
          <button type="button" id="toggle-json-btn" class="text-button">${showFullJson ? "نمایش خلاصه" : "نمایش کامل"}</button>
          <button type="button" id="copy-json-btn" class="text-button">کپی JSON</button>
        </div>
      </div>
      <pre class="json-preview">${escapeHtml(jsonText.slice(0, showFullJson ? 25000 : 4000))}${jsonText.length > (showFullJson ? 25000 : 4000) ? "\n… (truncated)" : ""}</pre>`;

    const editForm = detailBox.querySelector<HTMLFormElement>("#edit-meta-form")!;
    detailBox.querySelector("#toggle-edit-btn")?.addEventListener("click", () => {
      editForm.hidden = !editForm.hidden;
    });
    detailBox.querySelector("#cancel-edit-btn")?.addEventListener("click", () => {
      editForm.hidden = true;
    });
    editForm.addEventListener("submit", (event) => {
      event.preventDefault();
      const nextTitle = detailBox.querySelector<HTMLInputElement>("#edit-title")!.value.trim();
      const nextNotes = detailBox.querySelector<HTMLTextAreaElement>("#edit-notes")!.value.trim();
      const nextTags = detailBox
        .querySelector<HTMLInputElement>("#edit-tags")!
        .value.split(",")
        .map((t) => t.trim())
        .filter(Boolean);
      void api
        .patchRun(record.run_id, { title: nextTitle, notes: nextNotes, tags: nextTags }, { signal })
        .then((patched) => {
          if (disposed) return;
          record.metadata = {
            ...record.metadata,
            title: patched.title ?? nextTitle,
            notes: patched.notes ?? nextNotes,
            tags: patched.tags ?? nextTags,
          };
          const idx = allRuns.findIndex((r) => r.run_id === record.run_id);
          if (idx !== -1) {
            allRuns[idx] = {
              ...allRuns[idx],
              title: patched.title ?? nextTitle,
              notes: patched.notes ?? nextNotes,
              tags: patched.tags ?? nextTags,
            };
          }
          renderRunList();
          renderDetail(record);
          showToast(fa.results.saved, "success");
        })
        .catch((error) => {
          if (!disposed) setBanner(banner, "error", errorMessage(error));
        });
    });

    detailBox.querySelector("#rerun-btn")?.addEventListener("click", () => {
      const target = mapKindToTarget(record.kind);
      setRerunPreset({
        target,
        runId: record.run_id,
        kind: record.kind,
        title: title || record.run_id,
        config: (record.result ?? record.metadata ?? {}) as Record<string, unknown>,
      });
      showToast(`آماده اجرای مجدد در بخش ${target}`, "info");
      navigate(`/${target}`);
    });

    detailBox.querySelector("#delete-run-btn")?.addEventListener("click", () => {
      void (async () => {
        const ok = await confirmDialog({
          title: fa.results.deleteRun,
          message: `${fa.results.confirmDelete}\n(${title || record.run_id})`,
          confirmLabel: fa.common.delete,
          cancelLabel: fa.common.cancel,
          danger: true,
        });
        if (!ok || disposed) return;
        try {
          await api.deleteRun(record.run_id, { signal });
          if (disposed) return;
          allRuns = allRuns.filter((r) => r.run_id !== record.run_id);
          compareIds.delete(record.run_id);
          updateCompareBar();
          if (selectedRunId === record.run_id) {
            selectedRunId = null;
            currentRecord = null;
            detailState.innerHTML = "";
            detailBox.innerHTML = `<div class="chart-placeholder">یک اجرا را از فهرست انتخاب کنید.</div>`;
            artifactsBox.innerHTML = `<span class="muted">—</span>`;
            clearArtifactPreview();
          }
          renderFilterChips();
          renderRunList();
          showToast(fa.results.deleted, "success");
          setBanner(banner, "success", fa.results.deleted);
        } catch (error) {
          if (!disposed) setBanner(banner, "error", errorMessage(error));
        }
      })();
    });

    detailBox.querySelector("#toggle-logs-btn")?.addEventListener("click", () => {
      showLogs = !showLogs;
      renderDetail(record);
    });
    detailBox.querySelector("#toggle-json-btn")?.addEventListener("click", () => {
      showFullJson = !showFullJson;
      renderDetail(record);
    });
    detailBox.querySelector("#copy-json-btn")?.addEventListener("click", () => {
      void navigator.clipboard
        ?.writeText(jsonText)
        .then(() => showToast(fa.common.copied, "success"))
        .catch(() => showToast("کپی در حافظه ممکن نشد.", "warning"));
    });
  };

  const showDetail = async (runId: string): Promise<void> => {
    selectedRunId = runId;
    renderRunList();
    clearArtifactPreview();
    try {
      const record: JobRecord = await api.run(runId, { signal });
      if (disposed || selectedRunId !== runId) return;
      currentRecord = record;
      showFullJson = false;
      renderDetail(record);

      const exportsData = await api.exports(runId, { signal });
      if (disposed || selectedRunId !== runId) return;
      if (!exportsData.artifacts.length) {
        artifactsBox.innerHTML = `<span class="muted">${fa.results.noArtifacts}</span>`;
        return;
      }
      artifactsBox.innerHTML = `<div class="artifact-list">${exportsData.artifacts
        .map((item) => {
          const info = classifyArtifact(item.name);
          const previewBtn = info.isTif
            ? `<button type="button" class="secondary-button sat-small-btn" data-preview-tif="${escapeHtml(item.name)}">پیش‌نمایش نقشه</button>`
            : info.isImage
              ? `<button type="button" class="secondary-button sat-small-btn" data-preview-img="${escapeHtml(item.name)}">نمایش تصویر</button>`
              : "";
          return `
            <div class="artifact-card">
              <div class="artifact-main">
                <span class="artifact-type-badge ${info.cls}">${info.badge}</span>
                <div>
                  <div class="artifact-name ltr">${escapeHtml(item.name)}</div>
                  <div class="muted">${fmtBytes(item.size)}</div>
                </div>
              </div>
              <div class="artifact-actions">
                ${previewBtn}
                <a class="export-link" href="${api.exportUrl(runId, item.name)}" download>${fa.results.download}</a>
              </div>
            </div>`;
        })
        .join("")}</div>`;

      artifactsBox.querySelectorAll<HTMLButtonElement>("[data-preview-tif]").forEach((btn) => {
        btn.addEventListener("click", () => void previewTiffArtifact(runId, btn.dataset.previewTif!));
      });
      artifactsBox.querySelectorAll<HTMLButtonElement>("[data-preview-img]").forEach((btn) => {
        btn.addEventListener("click", () => previewImageArtifact(runId, btn.dataset.previewImg!));
      });
    } catch (error) {
      if (disposed || (error instanceof Error && error.name === "AbortError")) return;
      setBanner(banner, "error", errorMessage(error));
    }
  };

  const renderComparison = (result: RunCompareResult): void => {
    comparePanel.hidden = false;
    const cards = result.runs
      .map(
        (run) => `
        <div class="compare-card">
          <strong>${escapeHtml(run.title || run.run_id)}</strong>
          <span class="muted ltr">${escapeHtml(run.run_id)}</span>
          <div>${escapeHtml(KIND_LABELS[run.kind ?? ""] ?? run.kind ?? "—")} · ${stateBadge(run.state ?? "queued")}</div>
          <div class="muted">الگوریتم: <span class="ltr">${escapeHtml(run.algorithm ?? "—")}</span> · بذر: ${fmtLtr(run.seed)}</div>
          <div class="muted ltr">${escapeHtml(run.created_at ?? "—")}</div>
          ${warnList(run.warnings)}
        </div>`,
      )
      .join("");

    const makeDiffTable = (
      title: string,
      keys: string[],
      getter: (run: RunCompareResult["runs"][number], key: string) => number | null | undefined,
    ): string => {
      if (keys.length === 0) return "";
      const headers = [title, ...result.runs.map((r) => escapeHtml(r.title || r.run_id.slice(0, 12)))];
      const rows = keys
        .map((key) => {
          const vals = result.runs.map((r) => getter(r, key));
          const differs = rowValuesDiffer(vals);
          const cells = vals
            .map(
              (v) =>
                `<td class="${differs ? "compare-diff" : ""}">${fmtLtr(formatCompareValue(v))}</td>`,
            )
            .join("");
          return `<tr><th>${escapeHtml(key)}${differs ? ' <span class="compare-diff-badge">Δ</span>' : ""}</th>${cells}</tr>`;
        })
        .join("");
      return `
        <div class="panel-heading section-divider"><h2 style="font-size:13.5px">${escapeHtml(title)}</h2></div>
        <div class="table-wrap"><table>
          <thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead>
          <tbody>${rows}</tbody>
        </table></div>`;
    };

    compareBody.innerHTML = `
      <div class="compare-cards">${cards}</div>
      ${makeDiffTable("معیارهای برازش (Metrics)", result.metric_keys, (r, k) => r.metrics?.[k])}
      ${makeDiffTable("تخمین پارامترها (Estimates)", result.parameter_keys, (r, k) => r.estimates?.[k])}
      ${
        result.metric_keys.length === 0 && result.parameter_keys.length === 0
          ? `<p class="muted">معیار عددی مشترکی برای مقایسه ثبت نشده است.</p>`
          : ""
      }`;
  };

  const runCompare = async (): Promise<void> => {
    const ids = Array.from(compareIds);
    if (ids.length < 2 || ids.length > 4) {
      setBanner(banner, "warning", fa.results.compareHint);
      return;
    }
    compareBtn.disabled = true;
    try {
      const result = await api.compareRuns(ids, { signal });
      if (disposed) return;
      renderComparison(result);
    } catch (error) {
      if (disposed || (error instanceof Error && error.name === "AbortError")) return;
      setBanner(banner, "error", errorMessage(error));
    } finally {
      if (!disposed) updateCompareBar();
    }
  };

  const refresh = async (): Promise<void> => {
    try {
      const { runs } = await api.runs({ signal });
      if (disposed) return;
      allRuns = runs;
      // Drop stale compare selections that no longer exist.
      const existing = new Set(runs.map((r) => r.run_id));
      for (const id of Array.from(compareIds)) {
        if (!existing.has(id)) compareIds.delete(id);
      }
      renderFilterChips();
      renderRunList();
      updateCompareBar();
      if (selectedRunId && existing.has(selectedRunId) && currentRecord) {
        renderDetail(currentRecord);
      }
    } catch (error) {
      if (disposed || (error instanceof Error && error.name === "AbortError")) return;
      runsBox.innerHTML = `<p class="warn-note">${escapeHtml(errorMessage(error))}</p>`;
    }
  };

  searchInput.addEventListener("input", () => {
    searchQuery = searchInput.value;
    renderRunList();
  });
  compareBtn.addEventListener("click", () => void runCompare());
  clearCompareBtn.addEventListener("click", () => {
    compareIds.clear();
    comparePanel.hidden = true;
    updateCompareBar();
    renderRunList();
  });
  closeCompareBtn.addEventListener("click", () => {
    comparePanel.hidden = true;
  });
  container.querySelector("#refresh")?.addEventListener("click", () => void refresh());

  setBanner(banner, "info", "رکوردها شامل پیکربندی، زمان‌ها، گزارش‌ها، فراداده و ارجاع خروجی‌ها هستند.");
  await refresh();
  const initialRunId = getLabState().lastInversionRunId;
  if (!disposed && initialRunId && allRuns.some((r) => r.run_id === initialRunId)) {
    await showDetail(initialRunId);
  }

  return () => {
    disposed = true;
    abortController.abort();
    artifactCanvas?.dispose();
  };
}
