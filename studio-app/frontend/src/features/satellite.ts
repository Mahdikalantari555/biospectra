/** Satellite lab: drag-and-drop GeoTIFF upload, SRF selector, interactive preview & ROI,
 * SSE-streamed tiled processing, and output map viewer with categorical status legend. */

import { api, streamJob } from "../api/client";
import type {
  Algorithm,
  JobRecord,
  ParameterDefinition,
  ParameterSetting,
  RasterMetadata,
  RasterPreviewResponse,
  RasterProcessInput,
  RasterProcessOutcome,
  RasterRoi,
  SrfSetInfo,
  StatusLegendItem,
} from "../api/types";
import { consumeRerunPreset, getLabState, removeActiveJob, upsertActiveJob } from "../app/state";
import { showToast, type ViewDispose } from "../app/shell";
import {
  computeRoiPreviewStats,
  normalizeStatusLegend,
  RasterCanvas,
  type RasterColormap,
} from "../components/raster-canvas";
import {
  errorMessage,
  escapeHtml,
  fmtLtr,
  formatLogLine,
  setBanner,
  stateBadge,
  table,
  warnList,
} from "../components/ui";
import { fa } from "../i18n/fa";
import "../styles/satellite.css";

interface SelectedRaster {
  path: string;
  metadata: RasterMetadata;
}

const ACCEPTED_EXTENSIONS = new Set([".tif", ".tiff", ".jp2"]);
const PARAM_LABELS: Record<string, string> = {
  cab: "Cab (µg cm⁻²)",
  lai: "LAI (m² m⁻²)",
  cw: "Cw / EWT برگ (g cm⁻²)",
  cm: "Cm (g cm⁻²)",
  n: "N (ساختار برگ)",
};

const CONTINUOUS_COLORMAPS: { id: Exclude<RasterColormap, "categorical-status">; label: string }[] =
  [
    { id: "ylgnbu", label: "YlGnBu" },
    { id: "viridis", label: "Viridis" },
    { id: "plasma", label: "Plasma" },
    { id: "rdbu", label: "RdBu (واگرا)" },
    { id: "gray", label: "Grayscale" },
  ];

function formatTransform(transform: number[]): string {
  if (!Array.isArray(transform) || transform.length < 6) return "—";
  return `[${transform.slice(0, 6).map((v) => (Number.isFinite(v) ? v.toFixed(2) : "—")).join(", ")}]`;
}

function isSupportedRasterFile(file: File): boolean {
  const lower = file.name.toLowerCase();
  for (const ext of ACCEPTED_EXTENSIONS) {
    if (lower.endsWith(ext)) return true;
  }
  return file.type === "image/tiff";
}

function normalizeBandName(band: string): string {
  const upper = band.trim().toUpperCase();
  const match = /^B0?([1-9])(A?)$/.exec(upper);
  if (match) return `B${match[1]}${match[2]}`;
  return upper;
}

function autoMapBands(srf: SrfSetInfo, metadata?: RasterMetadata): Record<string, number> | null {
  if (!metadata) return null;
  const mapping: Record<string, number> = {};
  const byNorm = new Map<string, string>();
  for (const band of srf.bands) {
    byNorm.set(normalizeBandName(band), band);
  }
  const wanted = ["B02", "B04", "B08", "B11"]
    .map((alias) => byNorm.get(normalizeBandName(alias)))
    .filter((band): band is string => Boolean(band));
  if (wanted.length > 0 && metadata.count >= wanted.length) {
    wanted.forEach((band, index) => {
      mapping[band] = index + 1;
    });
    return mapping;
  }
  if (srf.bands.length > 0 && metadata.count >= srf.bands.length) {
    srf.bands.forEach((band, index) => {
      mapping[band] = index + 1;
    });
    return mapping;
  }
  return null;
}

function buildDefaultSettings(
  defs: ParameterDefinition[],
): Record<string, ParameterSetting> {
  const fromLab = getLabState().settings;
  if (fromLab && Object.keys(fromLab).length > 0) {
    const copy: Record<string, ParameterSetting> = {};
    for (const [key, item] of Object.entries(fromLab)) {
      copy[key] = { ...item };
    }
    return copy;
  }
  if (defs.length > 0) {
    const out: Record<string, ParameterSetting> = {};
    for (const def of defs) {
      out[def.id] = {
        value: def.default,
        mode: def.id === "cab" || def.id === "lai" ? "free" : "fixed",
      };
    }
    return out;
  }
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

function extractExportBasename(filePath: string): string {
  const parts = filePath.split(/[\\/]/);
  return parts[parts.length - 1] || filePath;
}

export async function renderSatellite(container: HTMLElement): Promise<ViewDispose> {
  const abortController = new AbortController();
  const { signal } = abortController;
  let disposed = false;

  let activeJobId: string | null = null;
  let srfCatalog: SrfSetInfo[] = [];
  let selectedSrf: SrfSetInfo | null = null;
  let selectedRaster: SelectedRaster | null = null;
  let inputPreview: RasterPreviewResponse | null = null;
  let currentRoi: RasterRoi | null = null;
  let statusLegend: StatusLegendItem[] = [];
  let registryDefs: ParameterDefinition[] = [];
  const bandMapping: Record<string, number> = {};

  let inputCanvas: RasterCanvas | null = null;
  let outputCanvas: RasterCanvas | null = null;

  container.innerHTML = `
    <div class="view-header">
      <div>
        <p class="eyebrow">SENTINEL / GEOTIFF PIPELINE</p>
        <h1>${fa.satellite.heading}</h1>
        <p class="subhead">${fa.satellite.description}</p>
      </div>
      <div class="view-actions">
        <button type="button" id="process" class="primary-button">${fa.satellite.run}</button>
        <button type="button" id="cancel-job" class="danger-button" hidden>${fa.satellite.cancelJob}</button>
      </div>
    </div>
    <div id="banner" class="notice info"></div>
    <div class="caution-banner" style="margin-bottom:16px">
      <strong>${fa.science.cautionTitle}:</strong> ${fa.science.cwVsCwc}
    </div>
    <div class="lab-grid">
      <aside class="panel">
        <div class="panel-heading"><h2>ورودی رستر و تنظیمات</h2></div>

        <div id="dropzone" class="dropzone sat-dropzone" role="button" tabindex="0" aria-label="${fa.satellite.upload}">
          <strong>${fa.satellite.upload}</strong>
          <span>${fa.satellite.dropHint}</span>
          <span class="muted" dir="ltr">.tif · .tiff · .jp2</span>
          <input id="file" type="file" accept=".tif,.tiff,.jp2,image/tiff" hidden>
        </div>

        <label class="block-label">${fa.satellite.rasterPath}
          <div class="toolbar" style="flex-wrap:nowrap">
            <input id="path" type="text" dir="ltr" placeholder="…/uploads/scene.tif" style="flex:1;min-width:0">
            <button type="button" id="inspect" class="secondary-button sat-small-btn">${fa.satellite.inspect}</button>
          </div>
        </label>

        <div class="sat-srf-box">
          <div class="sat-srf-header">
            <label for="srf-select" style="font-size:11.5px;color:#8fac9c">${fa.satellite.srfSelect}</label>
            <span id="srf-authority-badge"></span>
          </div>
          <select id="srf-select" aria-label="${fa.satellite.srfSelect}"></select>
          <div id="srf-warning" hidden>
            <p class="warn-note" style="margin:0 0 6px">⚠ ${fa.science.exploratorySrf}</p>
            <label class="sat-ack-label">
              <input id="ack-exploratory" type="checkbox">
              <span>آگاهم که این SRF تقریبی/اکتشافی است و خروجی فقط برای آزمایش است.</span>
            </label>
          </div>
          <div id="srf-meta" class="muted"></div>
        </div>

        <div class="panel-heading" style="margin-top:12px">
          <h2>${fa.satellite.bands}</h2>
          <button type="button" id="auto-map-btn" class="text-button">${fa.satellite.autoMap}</button>
        </div>
        <div id="band-map" class="form-grid"></div>

        <div style="margin-top:10px">
          <div class="muted" style="margin-bottom:4px">خروجی‌های رستر (علاوه بر status)</div>
          <div class="sat-outputs-check" id="outputs-check">
            ${["cab", "lai", "cw"]
              .map(
                (id) => `
              <label class="sat-output-chip">
                <input type="checkbox" value="${id}" ${id === "cab" || id === "lai" ? "checked" : ""}>
                <span>${escapeHtml(PARAM_LABELS[id] ?? id)}</span>
              </label>`,
              )
              .join("")}
          </div>
        </div>

        <div class="form-grid">
          <label>${fa.satellite.tile}
            <input id="tile" type="number" value="256" min="16" max="2048" step="16">
          </label>
          <label>${fa.satellite.previewMax}
            <input id="preview-max" type="number" min="0" step="1000" placeholder="—">
          </label>
          <label>${fa.common.seed}
            <input id="seed" type="number" value="1" min="0" step="1">
          </label>
          <label>${fa.common.algorithm}
            <select id="algorithm">
              <option value="lut" selected>LUT (سریع برای رستر)</option>
              <option value="hybrid">Hybrid (LUT + محلی)</option>
              <option value="local">Local</option>
            </select>
          </label>
        </div>

        <div id="job-progress" class="job-progress" hidden>
          <div class="progress-track"><div id="progress-bar" class="progress-bar"></div></div>
          <div class="progress-meta">
            <span id="progress-text">—</span>
            <span id="job-state"></span>
          </div>
          <div id="job-logs" class="log-view" hidden></div>
        </div>
      </aside>

      <div class="stack">
        <section class="panel">
          <div class="panel-heading">
            <h2>${fa.satellite.preview}</h2>
            <div class="toolbar">
              <label style="font-size:11px;color:var(--muted);display:flex;align-items:center;gap:5px">
                باند
                <select id="preview-band" class="mode-select" disabled><option value="1">1</option></select>
              </label>
              <label style="font-size:11px;color:var(--muted);display:flex;align-items:center;gap:5px">
                ${fa.satellite.colormap}
                <select id="preview-colormap" class="mode-select">
                  ${CONTINUOUS_COLORMAPS.map((c) => `<option value="${c.id}">${c.label}</option>`).join("")}
                </select>
              </label>
            </div>
          </div>
          <p class="muted" style="margin:6px 0 10px">${fa.satellite.roiHint}</p>
          <div id="preview-canvas-host">
            <div class="chart-placeholder">${fa.satellite.noObservation}</div>
          </div>
          <div id="roi-stats" class="metrics-row" hidden></div>
        </section>

        <section class="panel">
          <div class="panel-heading"><h2>متادیتای تصویر</h2></div>
          <div id="metadata"><div class="chart-placeholder">${fa.satellite.noObservation}</div></div>
        </section>

        <section class="panel" id="output-panel">
          <div class="panel-heading">
            <h2>نقشه‌های خروجی و ${fa.satellite.counts}</h2>
            <span id="export-links" class="export-links"></span>
          </div>
          <div id="counts"><div class="muted">پس از اتمام پردازش، آمار پیکسل‌ها و نقشه‌های خروجی اینجا نمایش داده می‌شوند.</div></div>
          <div id="output-viewer" hidden style="margin-top:14px">
            <div class="panel-heading" style="margin-bottom:8px">
              <h2 style="font-size:13.5px">${fa.satellite.outputBand}</h2>
              <select id="output-colormap" class="mode-select" aria-label="${fa.satellite.colormap}">
                ${CONTINUOUS_COLORMAPS.map((c) => `<option value="${c.id}">${c.label}</option>`).join("")}
              </select>
            </div>
            <div id="output-tabs" class="sat-output-tabs"></div>
            <div id="output-canvas-host"></div>
            <div id="output-meta" class="sat-meta-details"></div>
          </div>
        </section>
      </div>
    </div>`;

  const banner = container.querySelector<HTMLElement>("#banner")!;
  const dropzone = container.querySelector<HTMLElement>("#dropzone")!;
  const fileInput = container.querySelector<HTMLInputElement>("#file")!;
  const pathInput = container.querySelector<HTMLInputElement>("#path")!;
  const inspectBtn = container.querySelector<HTMLButtonElement>("#inspect")!;
  const processBtn = container.querySelector<HTMLButtonElement>("#process")!;
  const cancelBtn = container.querySelector<HTMLButtonElement>("#cancel-job")!;
  const srfSelect = container.querySelector<HTMLSelectElement>("#srf-select")!;
  const srfBadge = container.querySelector<HTMLElement>("#srf-authority-badge")!;
  const srfWarning = container.querySelector<HTMLElement>("#srf-warning")!;
  const ackExploratory = container.querySelector<HTMLInputElement>("#ack-exploratory")!;
  const srfMeta = container.querySelector<HTMLElement>("#srf-meta")!;
  const bandMapBox = container.querySelector<HTMLElement>("#band-map")!;
  const autoMapBtn = container.querySelector<HTMLButtonElement>("#auto-map-btn")!;
  const previewBandSelect = container.querySelector<HTMLSelectElement>("#preview-band")!;
  const previewColormapSelect = container.querySelector<HTMLSelectElement>("#preview-colormap")!;
  const previewHost = container.querySelector<HTMLElement>("#preview-canvas-host")!;
  const roiStatsBox = container.querySelector<HTMLElement>("#roi-stats")!;
  const metadataBox = container.querySelector<HTMLElement>("#metadata")!;
  const progressBox = container.querySelector<HTMLElement>("#job-progress")!;
  const progressBar = container.querySelector<HTMLElement>("#progress-bar")!;
  const progressText = container.querySelector<HTMLElement>("#progress-text")!;
  const jobStateEl = container.querySelector<HTMLElement>("#job-state")!;
  const jobLogsEl = container.querySelector<HTMLElement>("#job-logs")!;
  const countsBox = container.querySelector<HTMLElement>("#counts")!;
  const exportLinksEl = container.querySelector<HTMLElement>("#export-links")!;
  const outputViewer = container.querySelector<HTMLElement>("#output-viewer")!;
  const outputTabsEl = container.querySelector<HTMLElement>("#output-tabs")!;
  const outputColormapSelect = container.querySelector<HTMLSelectElement>("#output-colormap")!;
  const outputHost = container.querySelector<HTMLElement>("#output-canvas-host")!;
  const outputMeta = container.querySelector<HTMLElement>("#output-meta")!;

  const updateRoiStats = (roi: RasterRoi | null): void => {
    currentRoi = roi;
    if (!roi || !inputPreview) {
      roiStatsBox.hidden = true;
      roiStatsBox.innerHTML = "";
      return;
    }
    const stats = computeRoiPreviewStats(inputPreview, roi);
    const fullPixels =
      Math.max(0, roi.col_max - roi.col_min) * Math.max(0, roi.row_max - roi.row_min);
    roiStatsBox.hidden = false;
    roiStatsBox.innerHTML = `
      <span class="metric"><b>پیکسل در ابعاد اصلی</b>${fmtLtr(fullPixels)}</span>
      <span class="metric"><b>نمونه معتبر (شبکه پیش‌نمایش)</b>${fmtLtr(stats.n)}</span>
      <span class="metric"><b>میانگین پیش‌نمایش</b>${fmtLtr(stats.mean, 4)}</span>
      <span class="metric"><b>کمینه / بیشینه پیش‌نمایش</b>${fmtLtr(stats.min, 3)} / ${fmtLtr(stats.max, 3)}</span>`;
  };

  const renderSrfInfo = (): void => {
    if (!selectedSrf) {
      srfBadge.innerHTML = "";
      srfWarning.hidden = true;
      srfMeta.textContent = "هیچ SRF در دسترس نیست.";
      return;
    }
    const isAuth = selectedSrf.authority === "authoritative";
    srfBadge.innerHTML = isAuth
      ? `<span class="badge badge-success">${fa.science.authoritativeSrf}</span>`
      : `<span class="badge badge-warning">اکتشافی (exploratory)</span>`;
    srfWarning.hidden = isAuth;
    if (isAuth) ackExploratory.checked = false;
    srfMeta.innerHTML = `نسخه: <span class="ltr">${escapeHtml(selectedSrf.version)}</span> · باندها (${selectedSrf.n_bands}): <span class="ltr">${escapeHtml(selectedSrf.bands.join(", "))}</span>`;
  };

  const renderBandMap = (): void => {
    if (!selectedSrf) {
      bandMapBox.innerHTML = "";
      return;
    }
    const bandCount = selectedRaster?.metadata.count ?? 0;
    bandMapBox.innerHTML = selectedSrf.bands
      .map((band) => {
        const options = Array.from({ length: bandCount }, (_, index) => {
          const value = index + 1;
          const desc = selectedRaster?.metadata.band_descriptions[index];
          const label = desc ? `باند ${value} (${desc})` : `باند ${value}`;
          const selectedAttr = bandMapping[band] === value ? "selected" : "";
          return `<option value="${value}" ${selectedAttr}>${escapeHtml(label)}</option>`;
        }).join("");
        return `<label>${escapeHtml(band)}
          <select data-srf-band="${escapeHtml(band)}">
            <option value="">—</option>${options}
          </select></label>`;
      })
      .join("");
    bandMapBox.querySelectorAll<HTMLSelectElement>("select[data-srf-band]").forEach((select) => {
      select.addEventListener("change", () => {
        const band = select.dataset.srfBand!;
        if (select.value) bandMapping[band] = Number(select.value);
        else delete bandMapping[band];
      });
    });
  };

  const populatePreviewBandSelect = (metadata: RasterMetadata): void => {
    previewBandSelect.disabled = metadata.count <= 0;
    previewBandSelect.innerHTML = Array.from({ length: metadata.count }, (_, idx) => {
      const value = idx + 1;
      const desc = metadata.band_descriptions[idx];
      return `<option value="${value}">${escapeHtml(desc ? `${value} — ${desc}` : `باند ${value}`)}</option>`;
    }).join("");
  };

  const renderMetadata = (metadata: RasterMetadata): void => {
    metadataBox.innerHTML = `
      <div class="metrics-row">
        <span class="metric"><b>${fa.satellite.crs}</b><span class="ltr">${escapeHtml(metadata.crs ?? "—")}</span></span>
        <span class="metric"><b>${fa.satellite.size}</b>${fmtLtr(`${metadata.width} × ${metadata.height}`)}</span>
        <span class="metric"><b>${fa.satellite.bandCount}</b>${fmtLtr(metadata.count)}</span>
        <span class="metric"><b>${fa.satellite.nodata}</b>${fmtLtr(metadata.nodata)}</span>
        <span class="metric"><b>Transform</b><span class="ltr">${escapeHtml(formatTransform(metadata.transform))}</span></span>
      </div>
      ${table(
        ["باند", "نوع", "مقیاس", "جابه‌جایی", "توضیح"],
        metadata.dtypes.map((dtype, index) => [
          index + 1,
          dtype,
          metadata.scales[index] ?? 1,
          metadata.offsets[index] ?? 0,
          metadata.band_descriptions[index] ?? "—",
        ]),
      )}
      ${warnList(metadata.warnings)}`;
  };

  const loadInputPreview = async (band: number): Promise<void> => {
    if (!selectedRaster) return;
    try {
      const prev = await api.rasterPreview(
        { raster_id: selectedRaster.path, band, max_size: 256 },
        { signal },
      );
      if (disposed) return;
      inputPreview = prev;
      if (!inputCanvas) {
        previewHost.innerHTML = "";
        inputCanvas = new RasterCanvas(previewHost, {
          colormap: previewColormapSelect.value as RasterColormap,
          enableRoi: true,
          showHistogram: true,
          onRoiChange: updateRoiStats,
        });
      }
      inputCanvas.setData(prev, {
        colormap: previewColormapSelect.value as RasterColormap,
        keepRoi: Boolean(currentRoi),
      });
      if (currentRoi) {
        inputCanvas.setRoi(currentRoi, false);
        updateRoiStats(currentRoi);
      }
    } catch (error) {
      if (disposed || (error instanceof Error && error.name === "AbortError")) return;
      previewHost.innerHTML = `<div class="chart-placeholder">⚠ پیش‌نمایش در دسترس نیست: ${escapeHtml(
        errorMessage(error),
      )}</div>`;
    }
  };

  const onRasterReady = async (path: string, metadata: RasterMetadata, label: string): Promise<void> => {
    selectedRaster = { path, metadata };
    currentRoi = null;
    roiStatsBox.hidden = true;
    pathInput.value = path;
    renderMetadata(metadata);
    populatePreviewBandSelect(metadata);
    if (selectedSrf) {
      const auto = autoMapBands(selectedSrf, metadata);
      if (auto && Object.keys(bandMapping).length === 0) {
        Object.assign(bandMapping, auto);
      }
    }
    renderBandMap();
    setBanner(banner, "success", `${label}: ${path}`);
    await loadInputPreview(1);
  };

  const inspect = async (path: string): Promise<void> => {
    setBanner(banner, "info", "در حال بازبینی متادیتا…");
    try {
      const response = await api.rasterInspect(path, { signal });
      if (disposed) return;
      await onRasterReady(path, response.metadata, "تصویر بازبینی شد");
    } catch (error) {
      if (disposed || (error instanceof Error && error.name === "AbortError")) return;
      setBanner(banner, "error", errorMessage(error));
    }
  };

  const onFile = async (file: File): Promise<void> => {
    if (!isSupportedRasterFile(file)) {
      setBanner(banner, "error", "فرمت فایل پشتیبانی نمی‌شود؛ فایل GeoTIFF (.tif/.tiff) یا .jp2 انتخاب کنید.");
      return;
    }
    if (file.size === 0) {
      setBanner(banner, "error", "فایل انتخاب‌شده خالی است.");
      return;
    }
    setBanner(banner, "info", `در حال بارگذاری ${file.name}…`);
    try {
      const upload = await api.rasterUpload(file, { signal });
      if (disposed) return;
      showToast(`بارگذاری انجام شد: ${file.name}`, "success");
      await onRasterReady(upload.path, upload.metadata, "بارگذاری انجام شد");
    } catch (error) {
      if (disposed || (error instanceof Error && error.name === "AbortError")) return;
      setBanner(banner, "error", errorMessage(error));
      showToast(errorMessage(error), "error");
    }
  };

  const renderJobLogs = (record: JobRecord): void => {
    if (!record.logs || record.logs.length === 0) {
      jobLogsEl.hidden = true;
      return;
    }
    jobLogsEl.hidden = false;
    jobLogsEl.innerHTML = record.logs
      .map(
        (entry) =>
          `<div class="log-line level-${escapeHtml(entry.level)}">${formatLogLine(
            `[${entry.ts.slice(11, 19)}] ${entry.message}`,
          )}</div>`,
      )
      .join("");
    jobLogsEl.scrollTop = jobLogsEl.scrollHeight;
  };

  const ensureStatusLegend = async (): Promise<StatusLegendItem[]> => {
    if (statusLegend.length > 0) return statusLegend;
    try {
      const raw = await api.statusLegend({ signal });
      statusLegend = normalizeStatusLegend(raw);
    } catch {
      // Keep empty; RasterCanvas falls back to observed codes gracefully.
    }
    return statusLegend;
  };

  const showOutputLayer = async (
    runId: string,
    exportName: string,
    isStatus: boolean,
  ): Promise<void> => {
    outputHost.innerHTML = `<div class="muted">${fa.common.loading}</div>`;
    outputCanvas?.dispose();
    outputCanvas = null;
    outputColormapSelect.hidden = isStatus;
    try {
      const [prev, legend] = await Promise.all([
        api.rasterPreview({ run_id: runId, export_name: exportName, max_size: 256 }, { signal }),
        isStatus ? ensureStatusLegend() : Promise.resolve(statusLegend),
      ]);
      if (disposed) return;
      outputHost.innerHTML = "";
      const colormap: RasterColormap = isStatus
        ? "categorical-status"
        : (outputColormapSelect.value as RasterColormap);
      outputCanvas = new RasterCanvas(outputHost, {
        colormap,
        statusLegend: legend.length > 0 ? legend : prev.status_legend ?? [],
        enableRoi: false,
        showHistogram: !isStatus,
      });
      outputCanvas.setData(prev, { colormap });
      outputMeta.innerHTML = `
        <span>فایل: <span class="ltr">${escapeHtml(exportName)}</span></span>
        <span>ابعاد اصلی: ${fmtLtr(`${prev.full_width} × ${prev.full_height}`)}</span>
        <span>CRS: <span class="ltr">${escapeHtml(selectedRaster?.metadata.crs ?? "—")}</span></span>
        <span>NoData: ${fmtLtr(prev.nodata)}</span>`;
    } catch (error) {
      if (disposed || (error instanceof Error && error.name === "AbortError")) return;
      outputHost.innerHTML = `<p class="warn-note">⚠ پیش‌نمایش لایه خروجی ممکن نشد: ${escapeHtml(
        errorMessage(error),
      )}</p>`;
    }
  };

  const renderOutcome = async (record: JobRecord, outcome: RasterProcessOutcome): Promise<void> => {
    countsBox.innerHTML = `
      <div class="metrics-row">
        <span class="metric"><b>${fa.satellite.processed}</b>${fmtLtr(outcome.counts.processed)}</span>
        <span class="metric"><b>${fa.satellite.masked}</b>${fmtLtr(outcome.counts.masked)}</span>
        <span class="metric"><b>${fa.satellite.failed}</b>${fmtLtr(outcome.counts.failed)}</span>
        <span class="metric"><b>${fa.satellite.skipped}</b>${fmtLtr(outcome.counts.skipped)}</span>
      </div>
      ${warnList(outcome.warnings)}`;

    exportLinksEl.innerHTML = record.artifacts
      .map(
        (name) =>
          `<a class="export-link" href="${api.exportUrl(record.run_id, name)}" download>${escapeHtml(
            extractExportBasename(name),
          )}</a>`,
      )
      .join("");

    // Match output files against actual exported artifact names so run_id preview works accurately.
    const resolveArtifact = (file: string): string => {
      const base = extractExportBasename(file);
      return (
        record.artifacts.find((a) => a === file || a === base || a.endsWith(`/${base}`)) ?? base
      );
    };

    const tabs: { key: string; label: string; artifact: string; isStatus: boolean }[] = [];
    for (const [param, file] of Object.entries(outcome.outputs.params)) {
      tabs.push({
        key: `param:${param}`,
        label: PARAM_LABELS[param] ?? param,
        artifact: resolveArtifact(file),
        isStatus: false,
      });
    }
    if (outcome.outputs.rmse) {
      tabs.push({
        key: "rmse",
        label: "RMSE",
        artifact: resolveArtifact(outcome.outputs.rmse),
        isStatus: false,
      });
    }
    if (outcome.outputs.status) {
      tabs.push({
        key: "status",
        label: `${fa.common.status} (Status)`,
        artifact: resolveArtifact(outcome.outputs.status),
        isStatus: true,
      });
    }

    if (tabs.length === 0) {
      outputViewer.hidden = true;
      return;
    }

    outputViewer.hidden = false;
    outputTabsEl.innerHTML = tabs
      .map(
        (tab, i) =>
          `<button type="button" class="chip ${i === 0 ? "active" : ""}" data-tab-idx="${i}">${escapeHtml(
            tab.label,
          )}</button>`,
      )
      .join("");

    const activate = (idx: number): void => {
      const tab = tabs[idx];
      if (!tab) return;
      outputTabsEl.querySelectorAll<HTMLButtonElement>("[data-tab-idx]").forEach((btn, bIdx) => {
        btn.classList.toggle("active", bIdx === idx);
      });
      void showOutputLayer(record.run_id, tab.artifact, tab.isStatus);
    };

    outputTabsEl.querySelectorAll<HTMLButtonElement>("[data-tab-idx]").forEach((btn) => {
      btn.addEventListener("click", () => activate(Number(btn.dataset.tabIdx)));
    });

    // Automatically display first output map after processing.
    activate(0);
  };

  const process = async (): Promise<void> => {
    const path = selectedRaster?.path ?? pathInput.value.trim();
    if (!path) {
      setBanner(banner, "warning", fa.satellite.noObservation);
      return;
    }
    if (!selectedSrf) {
      setBanner(banner, "error", "SRF بارگذاری نشده است.");
      return;
    }
    if (selectedSrf.authority === "exploratory" && !ackExploratory.checked) {
      setBanner(
        banner,
        "warning",
        "برای اجرای پردازش با SRF اکتشافی، ابتدا تیک تأیید هشدار را فعال کنید.",
      );
      return;
    }
    const mapping =
      Object.keys(bandMapping).length > 0
        ? { ...bandMapping }
        : autoMapBands(selectedSrf, selectedRaster?.metadata);
    if (!mapping || Object.keys(mapping).length === 0) {
      setBanner(banner, "warning", fa.satellite.needsMapping);
      return;
    }

    const outputs = Array.from(
      container.querySelectorAll<HTMLInputElement>("#outputs-check input:checked"),
    ).map((el) => el.value);
    if (outputs.length === 0) {
      setBanner(banner, "warning", "حداقل یک پارامتر خروجی را انتخاب کنید.");
      return;
    }

    const settings = buildDefaultSettings(registryDefs);
    // Ensure selected output parameters are free for retrieval if they were fixed.
    for (const paramId of outputs) {
      if (settings[paramId] && settings[paramId].mode === "fixed") {
        settings[paramId] = { ...settings[paramId], mode: "free" };
      }
    }

    const algorithm = (container.querySelector<HTMLSelectElement>("#algorithm")?.value ?? "lut") as Algorithm;
    const seed = Number(container.querySelector<HTMLInputElement>("#seed")?.value ?? 1);
    const tileSize = Number(container.querySelector<HTMLInputElement>("#tile")?.value ?? 256);
    const previewRaw = container.querySelector<HTMLInputElement>("#preview-max")?.value ?? "";
    const previewMax = previewRaw ? Number(previewRaw) : null;

    processBtn.disabled = true;
    cancelBtn.hidden = false;
    cancelBtn.disabled = false;
    progressBox.hidden = false;
    progressBar.style.width = "0%";
    progressText.textContent = "در حال ثبت کار…";
    jobLogsEl.hidden = true;

    try {
      const payload: RasterProcessInput = {
        raster_path: path,
        srf_id: selectedSrf.id,
        allow_exploratory: selectedSrf.authority === "exploratory",
        bands: mapping,
        settings,
        optimizer: { algorithm, lut_samples: 25, max_nfev: 40, seed },
        tile_size: tileSize,
        preview: previewMax ? { max_pixels: previewMax } : {},
        outputs,
        wait: false,
        title: `پردازش ${extractExportBasename(path)}`,
      };
      if (currentRoi) {
        payload.roi = currentRoi;
      }

      const record = await api.rasterProcess(payload, { signal });
      activeJobId = record.run_id;
      upsertActiveJob(record);

      const done = await streamJob(
        record.run_id,
        (update) => {
          if (disposed) return;
          upsertActiveJob(update);
          progressBar.style.width = `${Math.round(update.progress * 100)}%`;
          progressText.textContent = update.message || "…";
          jobStateEl.innerHTML = stateBadge(update.state);
          renderJobLogs(update);
        },
        { signal },
      );

      if (disposed) return;
      removeActiveJob(done.run_id);
      activeJobId = null;
      jobStateEl.innerHTML = stateBadge(done.state);
      renderJobLogs(done);

      if (done.state === "cancelled") {
        setBanner(banner, "warning", "پردازش لغو شد.");
        showToast("پردازش ماهواره‌ای لغو شد.", "warning");
        return;
      }
      if (done.state !== "succeeded" || !done.result) {
        throw new Error(done.error?.message ?? `کار ${done.state}`);
      }

      const outcome = done.result as unknown as RasterProcessOutcome;
      await renderOutcome(done, outcome);
      const hasFailures = outcome.counts.failed > 0;
      setBanner(
        banner,
        hasFailures ? "warning" : "success",
        hasFailures
          ? `پردازش با ${outcome.counts.failed} پیکسل ناموفق تمام شد؛ کدها در لایه status ثبت شد.`
          : "پردازش با موفقیت تمام شد و نقشه خروجی بارگذاری شد.",
      );
      showToast(
        hasFailures
          ? `پردازش تمام شد (${outcome.counts.failed} پیکسل ناموفق)`
          : "پردازش ماهواره‌ای با موفقیت تمام شد.",
        hasFailures ? "warning" : "success",
      );
    } catch (error) {
      if (activeJobId) {
        removeActiveJob(activeJobId);
        activeJobId = null;
      }
      if (disposed || (error instanceof Error && error.name === "AbortError")) return;
      setBanner(banner, "error", errorMessage(error));
      showToast(errorMessage(error), "error");
    } finally {
      if (!disposed) {
        processBtn.disabled = false;
        cancelBtn.hidden = true;
      }
    }
  };

  // Drag-and-drop wiring
  const openFilePicker = (): void => fileInput.click();
  dropzone.addEventListener("click", openFilePicker);
  dropzone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openFilePicker();
    }
  });
  ["dragenter", "dragover"].forEach((evName) => {
    dropzone.addEventListener(evName, (event) => {
      event.preventDefault();
      event.stopPropagation();
      dropzone.classList.add("dragover");
    });
  });
  ["dragleave", "drop"].forEach((evName) => {
    dropzone.addEventListener(evName, (event) => {
      event.preventDefault();
      event.stopPropagation();
      dropzone.classList.remove("dragover");
    });
  });
  dropzone.addEventListener("drop", (event) => {
    const file = event.dataTransfer?.files?.[0];
    if (file) void onFile(file);
  });
  fileInput.addEventListener("change", () => {
    const file = fileInput.files?.[0];
    if (file) void onFile(file);
    fileInput.value = "";
  });

  inspectBtn.addEventListener("click", () => {
    const path = pathInput.value.trim();
    if (path) void inspect(path);
    else setBanner(banner, "warning", fa.satellite.noObservation);
  });

  srfSelect.addEventListener("change", () => {
    selectedSrf = srfCatalog.find((item) => item.id === srfSelect.value) ?? null;
    for (const key of Object.keys(bandMapping)) delete bandMapping[key];
    renderSrfInfo();
    renderBandMap();
  });

  autoMapBtn.addEventListener("click", () => {
    if (!selectedSrf || !selectedRaster) {
      setBanner(banner, "warning", fa.satellite.noObservation);
      return;
    }
    const mapped = autoMapBands(selectedSrf, selectedRaster.metadata);
    if (!mapped) {
      setBanner(banner, "warning", "نگاشت خودکار ممکن نشد؛ تعداد باند رستر کافی نیست.");
      return;
    }
    for (const key of Object.keys(bandMapping)) delete bandMapping[key];
    Object.assign(bandMapping, mapped);
    renderBandMap();
    showToast("نگاشت خودکار باندها اعمال شد.", "info");
  });

  previewBandSelect.addEventListener("change", () => {
    void loadInputPreview(Number(previewBandSelect.value) || 1);
  });
  previewColormapSelect.addEventListener("change", () => {
    inputCanvas?.setColormap(previewColormapSelect.value as RasterColormap);
  });
  outputColormapSelect.addEventListener("change", () => {
    outputCanvas?.setColormap(outputColormapSelect.value as RasterColormap);
  });

  processBtn.addEventListener("click", () => void process());
  cancelBtn.addEventListener("click", () => {
    if (!activeJobId) return;
    cancelBtn.disabled = true;
    progressText.textContent = fa.common.cancelling;
    void api
      .cancelJob(activeJobId)
      .then((updated) => {
        if (!disposed) jobStateEl.innerHTML = stateBadge(updated.state);
      })
      .catch((error) => {
        if (!disposed) showToast(errorMessage(error), "error");
      });
  });

  const dispose: ViewDispose = () => {
    disposed = true;
    abortController.abort();
    inputCanvas?.dispose();
    outputCanvas?.dispose();
  };

  // Initial load of SRF catalog, registry defaults, and optional rerun preset.
  try {
    const [catalog, registry] = await Promise.all([
      api.srfList({ signal }),
      api.parameters({ signal }).catch(() => null),
    ]);
    if (disposed) return dispose;
    if (registry) registryDefs = registry.parameters;
    srfCatalog = catalog.sets;
    selectedSrf =
      srfCatalog.find((item) => item.authority === "authoritative" && item.id !== "") ??
      srfCatalog[0] ??
      null;

    srfSelect.innerHTML = srfCatalog
      .map((item) => {
        const tag = item.authority === "authoritative" ? "رسمی" : "اکتشافی";
        return `<option value="${escapeHtml(item.id)}" ${item.id === selectedSrf?.id ? "selected" : ""}>${escapeHtml(
          item.id,
        )} (${tag})</option>`;
      })
      .join("");
    renderSrfInfo();
    renderBandMap();

    const preset = consumeRerunPreset("satellite");
    if (preset?.config && typeof preset.config.raster_path === "string") {
      pathInput.value = preset.config.raster_path;
      showToast("تنظیمات اجرا از تاریخچه بارگذاری شد.", "info");
    }
    setBanner(banner, "info", fa.satellite.description);
  } catch (error) {
    if (!disposed && !(error instanceof Error && error.name === "AbortError")) {
      setBanner(banner, "error", errorMessage(error));
    }
  }

  return dispose;
}
