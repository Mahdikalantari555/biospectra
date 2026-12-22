/** Dependency-free Canvas raster viewer with colormaps, 2-98% stretch, nodata mask,
 * pixel hover inspector, rectangle ROI drag selection, histogram, and categorical status legend. */

import type { RasterPreviewResponse, RasterRoi, StatusLegendItem } from "../api/types";
import { fa } from "../i18n/fa";
import "../styles/satellite.css";
import { escapeHtml, fmtLtr } from "./ui";

export type RasterColormap =
  | "ylgnbu"
  | "viridis"
  | "plasma"
  | "rdbu"
  | "gray"
  | "categorical-status";

export interface PixelEvent {
  col: number;
  row: number;
  fullCol: number;
  fullRow: number;
  value: number | null;
  status?: StatusLegendItem;
}

export interface RasterCanvasOptions {
  colormap?: RasterColormap;
  statusLegend?: StatusLegendItem[];
  enableRoi?: boolean;
  showHistogram?: boolean;
  showSidePanel?: boolean;
  onRoiChange?: (roi: RasterRoi | null) => void;
  onPixelClick?: (pixel: PixelEvent) => void;
}

type RGB = [number, number, number];

const COLOR_STOPS: Record<Exclude<RasterColormap, "categorical-status">, RGB[]> = {
  ylgnbu: [
    [255, 255, 217],
    [199, 233, 180],
    [127, 205, 187],
    [65, 182, 196],
    [29, 145, 192],
    [34, 94, 168],
    [12, 44, 132],
  ],
  viridis: [
    [68, 1, 84],
    [59, 82, 139],
    [33, 145, 140],
    [94, 201, 98],
    [253, 231, 37],
  ],
  plasma: [
    [13, 8, 135],
    [126, 3, 168],
    [204, 71, 120],
    [248, 149, 64],
    [240, 249, 33],
  ],
  rdbu: [
    [178, 24, 43],
    [239, 138, 98],
    [247, 247, 247],
    [103, 169, 207],
    [33, 102, 172],
  ],
  gray: [
    [16, 16, 16],
    [242, 242, 242],
  ],
};

function interpolateRamp(stops: RGB[], t: number): RGB {
  const clamped = Math.max(0, Math.min(1, t));
  if (stops.length === 1) return stops[0];
  const scaled = clamped * (stops.length - 1);
  const idx = Math.min(stops.length - 2, Math.floor(scaled));
  const frac = scaled - idx;
  const a = stops[idx];
  const b = stops[idx + 1];
  return [
    Math.round(a[0] + (b[0] - a[0]) * frac),
    Math.round(a[1] + (b[1] - a[1]) * frac),
    Math.round(a[2] + (b[2] - a[2]) * frac),
  ];
}

function parseHexColor(color: string): RGB {
  const cleaned = color.trim().replace(/^#/, "");
  if (cleaned.length === 3) {
    return [
      parseInt(cleaned[0] + cleaned[0], 16) || 0,
      parseInt(cleaned[1] + cleaned[1], 16) || 0,
      parseInt(cleaned[2] + cleaned[2], 16) || 0,
    ];
  }
  if (cleaned.length >= 6) {
    return [
      parseInt(cleaned.slice(0, 2), 16) || 0,
      parseInt(cleaned.slice(2, 4), 16) || 0,
      parseInt(cleaned.slice(4, 6), 16) || 0,
    ];
  }
  return [140, 160, 150];
}

function gradientCss(colormap: Exclude<RasterColormap, "categorical-status">): string {
  const stops = COLOR_STOPS[colormap].map(([r, g, b]) => `rgb(${r}, ${g}, ${b})`);
  return `linear-gradient(90deg, ${stops.join(", ")})`;
}

function formatStat(value: number | null | undefined): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  const abs = Math.abs(value);
  if (abs === 0) return "0";
  if (abs < 0.001 || abs >= 10000) return value.toExponential(2);
  if (abs < 1) return value.toFixed(4);
  if (abs < 100) return value.toFixed(2);
  return value.toFixed(1);
}

function computeStatsFromGrid(data: (number | null)[][]): {
  min: number | null;
  max: number | null;
  p2: number | null;
  p98: number | null;
  mean: number | null;
  count: number;
} {
  const values: number[] = [];
  for (const row of data) {
    for (const v of row) {
      if (typeof v === "number" && Number.isFinite(v)) values.push(v);
    }
  }
  if (values.length === 0) {
    return { min: null, max: null, p2: null, p98: null, mean: null, count: 0 };
  }
  values.sort((a, b) => a - b);
  const sum = values.reduce((acc, v) => acc + v, 0);
  const q = (p: number): number => {
    const pos = Math.max(0, Math.min(values.length - 1, Math.floor(p * (values.length - 1))));
    return values[pos];
  };
  return {
    min: values[0],
    max: values[values.length - 1],
    p2: q(0.02),
    p98: q(0.98),
    mean: sum / values.length,
    count: values.length,
  };
}

function computeHistogram(
  data: (number | null)[][],
  bins = 24,
): { edges: number[]; counts: number[] } {
  const values: number[] = [];
  for (const row of data) {
    for (const v of row) {
      if (typeof v === "number" && Number.isFinite(v)) values.push(v);
    }
  }
  if (values.length === 0) return { edges: [], counts: [] };
  let min = values[0];
  let max = values[0];
  for (const v of values) {
    if (v < min) min = v;
    if (v > max) max = v;
  }
  if (min === max) {
    return { edges: [min, max + 1], counts: [values.length] };
  }
  const edges = Array.from({ length: bins + 1 }, (_, i) => min + ((max - min) * i) / bins);
  const counts = new Array<number>(bins).fill(0);
  for (const v of values) {
    const idx = Math.min(bins - 1, Math.floor(((v - min) / (max - min)) * bins));
    counts[idx] += 1;
  }
  return { edges, counts };
}

function renderHistogramSvg(hist: { edges: number[]; counts: number[] }): string {
  const { edges, counts } = hist;
  if (!counts.length) return `<div class="muted">${fa.chart.noData}</div>`;
  const maxCount = Math.max(...counts, 1);
  const width = 196;
  const height = 74;
  const padX = 4;
  const padTop = 6;
  const padBottom = 16;
  const innerW = width - padX * 2;
  const innerH = height - padTop - padBottom;
  const barW = innerW / counts.length;
  const bars = counts
    .map((count, i) => {
      const h = (count / maxCount) * innerH;
      const x = padX + i * barW;
      const y = padTop + innerH - h;
      const lo = edges[i] !== undefined ? formatStat(edges[i]) : "";
      const hi = edges[i + 1] !== undefined ? formatStat(edges[i + 1]) : "";
      return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${Math.max(1, barW - 1).toFixed(1)}" height="${h.toFixed(1)}" fill="rgba(57, 217, 138, 0.72)"><title>${escapeHtml(lo)} – ${escapeHtml(hi)}: ${count}</title></rect>`;
    })
    .join("");
  const minLabel = edges.length ? formatStat(edges[0]) : "";
  const maxLabel = edges.length ? formatStat(edges[edges.length - 1]) : "";
  return `<svg class="raster-histogram" viewBox="0 0 ${width} ${height}" role="img" aria-label="${fa.satellite.histogram}">
    <line x1="${padX}" y1="${padTop + innerH}" x2="${width - padX}" y2="${padTop + innerH}" stroke="#284b38" stroke-width="1"/>
    ${bars}
    <text x="${padX}" y="${height - 3}" fill="#789383" font-size="9" font-family="system-ui">${escapeHtml(minLabel)}</text>
    <text x="${width - padX}" y="${height - 3}" fill="#789383" font-size="9" font-family="system-ui" text-anchor="end">${escapeHtml(maxLabel)}</text>
  </svg>`;
}

/** Normalize status legend responses from various endpoint shapes. */
export function normalizeStatusLegend(
  raw: { items?: StatusLegendItem[]; legend?: StatusLegendItem[] } | StatusLegendItem[] | undefined | null,
): StatusLegendItem[] {
  if (!raw) return [];
  if (Array.isArray(raw)) return raw;
  if (Array.isArray(raw.items)) return raw.items;
  if (Array.isArray(raw.legend)) return raw.legend;
  return [];
}

/** Compute simple preview-grid summary statistics within a full-resolution ROI. */
export function computeRoiPreviewStats(
  preview: RasterPreviewResponse,
  roi: RasterRoi,
): { n: number; mean: number | null; min: number | null; max: number | null } {
  const scaleX = preview.full_width / Math.max(1, preview.width);
  const scaleY = preview.full_height / Math.max(1, preview.height);
  if (roi.col_max <= roi.col_min || roi.row_max <= roi.row_min) {
    return { n: 0, mean: null, min: null, max: null };
  }
  const c0 = Math.max(0, Math.floor(roi.col_min / scaleX));
  const c1 = Math.min(preview.width - 1, Math.max(c0, Math.floor((roi.col_max - 1) / scaleX)));
  const r0 = Math.max(0, Math.floor(roi.row_min / scaleY));
  const r1 = Math.min(preview.height - 1, Math.max(r0, Math.floor((roi.row_max - 1) / scaleY)));

  let n = 0;
  let sum = 0;
  let min = Infinity;
  let max = -Infinity;
  for (let r = r0; r <= r1; r += 1) {
    const row = preview.data[r];
    if (!row) continue;
    for (let c = c0; c <= c1; c += 1) {
      const v = row[c];
      if (typeof v === "number" && Number.isFinite(v)) {
        n += 1;
        sum += v;
        if (v < min) min = v;
        if (v > max) max = v;
      }
    }
  }
  if (n === 0) return { n: 0, mean: null, min: null, max: null };
  return { n, mean: sum / n, min, max };
}

export class RasterCanvas {
  private readonly host: HTMLElement;
  private preview: RasterPreviewResponse | null = null;
  private colormap: RasterColormap;
  private statusLegend: StatusLegendItem[];
  private readonly enableRoi: boolean;
  private readonly showHistogram: boolean;
  private readonly showSidePanel: boolean;
  private readonly onRoiChange?: (roi: RasterRoi | null) => void;
  private readonly onPixelClick?: (pixel: PixelEvent) => void;

  private canvas: HTMLCanvasElement;
  private overlay: HTMLDivElement;
  private sidePanel: HTMLDivElement;
  private inspector: HTMLDivElement;
  private roiSummary: HTMLDivElement;

  private roi: RasterRoi | null = null;
  private dragStart: { col: number; row: number } | null = null;
  private dragCurrent: { col: number; row: number } | null = null;
  private statusCounts = new Map<number, number>();
  private cleanupFns: (() => void)[] = [];

  constructor(host: HTMLElement, options: RasterCanvasOptions = {}) {
    this.host = host;
    this.colormap = options.colormap ?? "ylgnbu";
    this.statusLegend = options.statusLegend ?? [];
    this.enableRoi = options.enableRoi ?? false;
    this.showHistogram = options.showHistogram ?? true;
    this.showSidePanel = options.showSidePanel ?? true;
    this.onRoiChange = options.onRoiChange;
    this.onPixelClick = options.onPixelClick;

    this.host.innerHTML = `
      <div class="raster-widget">
        <div class="raster-layout ${this.showSidePanel ? "" : "no-side"}">
          <div class="raster-canvas-wrap">
            <div class="raster-canvas-inner">
              <canvas class="raster-canvas" role="img" aria-label="${fa.satellite.preview}"></canvas>
              <div class="roi-overlay" hidden></div>
            </div>
          </div>
          ${this.showSidePanel ? '<div class="raster-side"></div>' : ""}
        </div>
        <div class="roi-summary" hidden></div>
        <div class="raster-inspector">
          <span class="muted">${fa.satellite.pixelInspector}: روی تصویر حرکت کنید.</span>
        </div>
      </div>`;

    this.canvas = this.host.querySelector<HTMLCanvasElement>("canvas.raster-canvas")!;
    this.overlay = this.host.querySelector<HTMLDivElement>(".roi-overlay")!;
    this.sidePanel =
      this.host.querySelector<HTMLDivElement>(".raster-side") ?? document.createElement("div");
    this.inspector = this.host.querySelector<HTMLDivElement>(".raster-inspector")!;
    this.roiSummary = this.host.querySelector<HTMLDivElement>(".roi-summary")!;

    this.bindEvents();
  }

  private statusLookup(): Map<number, StatusLegendItem> {
    const map = new Map<number, StatusLegendItem>();
    for (const item of this.statusLegend) {
      map.set(item.code, item);
    }
    return map;
  }

  private bindEvents(): void {
    const toPreviewCoords = (event: PointerEvent): { col: number; row: number } | null => {
      if (!this.preview) return null;
      const rect = this.canvas.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return null;
      const nx = (event.clientX - rect.left) / rect.width;
      const ny = (event.clientY - rect.top) / rect.height;
      const col = Math.max(0, Math.min(this.preview.width - 1, Math.floor(nx * this.preview.width)));
      const row = Math.max(0, Math.min(this.preview.height - 1, Math.floor(ny * this.preview.height)));
      return { col, row };
    };

    const toFullCoords = (col: number, row: number): { fullCol: number; fullRow: number } => {
      if (!this.preview) return { fullCol: col, fullRow: row };
      const scaleX = this.preview.full_width / Math.max(1, this.preview.width);
      const scaleY = this.preview.full_height / Math.max(1, this.preview.height);
      return {
        fullCol: Math.min(this.preview.full_width - 1, Math.round(col * scaleX)),
        fullRow: Math.min(this.preview.full_height - 1, Math.round(row * scaleY)),
      };
    };

    const onPointerMove = (event: PointerEvent): void => {
      if (!this.preview) return;
      const pt = toPreviewCoords(event);
      if (!pt) return;
      this.updateInspector(pt.col, pt.row);
      if (this.enableRoi && this.dragStart) {
        this.dragCurrent = pt;
        this.drawPreviewBox(this.dragStart, pt);
      }
    };

    const onPointerDown = (event: PointerEvent): void => {
      if (!this.preview || event.button !== 0) return;
      const pt = toPreviewCoords(event);
      if (!pt) return;
      if (this.enableRoi) {
        this.dragStart = pt;
        this.dragCurrent = pt;
        this.canvas.setPointerCapture(event.pointerId);
        this.drawPreviewBox(pt, pt);
      }
    };

    const onPointerUp = (event: PointerEvent): void => {
      if (!this.preview) return;
      const pt = toPreviewCoords(event);
      if (this.enableRoi && this.dragStart && this.dragCurrent) {
        const start = this.dragStart;
        const end = pt ?? this.dragCurrent;
        this.dragStart = null;
        this.dragCurrent = null;
        try {
          if (this.canvas.hasPointerCapture(event.pointerId)) {
            this.canvas.releasePointerCapture(event.pointerId);
          }
        } catch {
          // Ignore if already released.
        }
        const dc = Math.abs(end.col - start.col);
        const dr = Math.abs(end.row - start.row);
        if (dc >= 1 || dr >= 1) {
          const minCol = Math.min(start.col, end.col);
          const maxCol = Math.max(start.col, end.col);
          const minRow = Math.min(start.row, end.row);
          const maxRow = Math.max(start.row, end.row);
          const scaleX = this.preview.full_width / Math.max(1, this.preview.width);
          const scaleY = this.preview.full_height / Math.max(1, this.preview.height);
          const colMin = Math.max(0, Math.floor(minCol * scaleX));
          const rowMin = Math.max(0, Math.floor(minRow * scaleY));
          const roi: RasterRoi = {
            col_min: colMin,
            row_min: rowMin,
            col_max: Math.min(
              this.preview.full_width,
              Math.max(colMin + 1, Math.ceil((maxCol + 1) * scaleX)),
            ),
            row_max: Math.min(
              this.preview.full_height,
              Math.max(rowMin + 1, Math.ceil((maxRow + 1) * scaleY)),
            ),
          };
          this.setRoi(roi, true);
          return;
        }
        this.renderRoiOverlay();
      }
      if (pt && this.onPixelClick) {
        const value = this.preview.data[pt.row]?.[pt.col] ?? null;
        const { fullCol, fullRow } = toFullCoords(pt.col, pt.row);
        const status =
          this.colormap === "categorical-status" && value !== null
            ? this.statusLookup().get(Math.round(value))
            : undefined;
        this.onPixelClick({ col: pt.col, row: pt.row, fullCol, fullRow, value, status });
      }
    };

    const onPointerLeave = (): void => {
      if (!this.dragStart) {
        this.inspector.innerHTML = `<span class="muted">${fa.satellite.pixelInspector}: روی تصویر حرکت کنید.</span>`;
      }
    };

    this.canvas.addEventListener("pointermove", onPointerMove);
    this.canvas.addEventListener("pointerdown", onPointerDown);
    this.canvas.addEventListener("pointerup", onPointerUp);
    this.canvas.addEventListener("pointerleave", onPointerLeave);

    this.cleanupFns.push(() => {
      this.canvas.removeEventListener("pointermove", onPointerMove);
      this.canvas.removeEventListener("pointerdown", onPointerDown);
      this.canvas.removeEventListener("pointerup", onPointerUp);
      this.canvas.removeEventListener("pointerleave", onPointerLeave);
    });
  }

  private drawPreviewBox(
    a: { col: number; row: number },
    b: { col: number; row: number },
  ): void {
    if (!this.preview) return;
    const minC = Math.min(a.col, b.col);
    const maxC = Math.max(a.col, b.col);
    const minR = Math.min(a.row, b.row);
    const maxR = Math.max(a.row, b.row);
    const leftPct = (minC / Math.max(1, this.preview.width)) * 100;
    const topPct = (minR / Math.max(1, this.preview.height)) * 100;
    const widthPct = ((maxC - minC + 1) / Math.max(1, this.preview.width)) * 100;
    const heightPct = ((maxR - minR + 1) / Math.max(1, this.preview.height)) * 100;
    this.overlay.hidden = false;
    this.overlay.style.left = `${leftPct}%`;
    this.overlay.style.top = `${topPct}%`;
    this.overlay.style.width = `${widthPct}%`;
    this.overlay.style.height = `${heightPct}%`;
  }

  private renderRoiOverlay(): void {
    if (!this.preview || !this.roi) {
      this.overlay.hidden = true;
      this.roiSummary.hidden = true;
      return;
    }
    const leftPct = (this.roi.col_min / Math.max(1, this.preview.full_width)) * 100;
    const topPct = (this.roi.row_min / Math.max(1, this.preview.full_height)) * 100;
    const w = Math.max(0, this.roi.col_max - this.roi.col_min);
    const h = Math.max(0, this.roi.row_max - this.roi.row_min);
    const widthPct = (w / Math.max(1, this.preview.full_width)) * 100;
    const heightPct = (h / Math.max(1, this.preview.full_height)) * 100;
    this.overlay.hidden = false;
    this.overlay.style.left = `${leftPct}%`;
    this.overlay.style.top = `${topPct}%`;
    this.overlay.style.width = `${widthPct}%`;
    this.overlay.style.height = `${heightPct}%`;

    this.roiSummary.hidden = false;
    this.roiSummary.innerHTML = `
      <span>
        <strong>${fa.satellite.roi}:</strong>
        <span class="num" dir="ltr">col [${this.roi.col_min}..${this.roi.col_max}), row [${this.roi.row_min}..${this.roi.row_max})</span>
        · <span class="num" dir="ltr">${w} × ${h}</span> px
      </span>
      <button type="button" class="secondary-button sat-small-btn" data-clear-roi>${fa.satellite.clearRoi}</button>`;
    this.roiSummary.querySelector<HTMLButtonElement>("[data-clear-roi]")?.addEventListener("click", () => {
      this.setRoi(null, true);
    });
  }

  private updateInspector(col: number, row: number): void {
    if (!this.preview) return;
    const value = this.preview.data[row]?.[col] ?? null;
    const scaleX = this.preview.full_width / Math.max(1, this.preview.width);
    const scaleY = this.preview.full_height / Math.max(1, this.preview.height);
    const fullCol = Math.min(this.preview.full_width - 1, Math.round(col * scaleX));
    const fullRow = Math.min(this.preview.full_height - 1, Math.round(row * scaleY));

    const coordHtml = `<span class="raster-inspector-item"><b>(row, col)</b>${fmtLtr(`(${fullRow}, ${fullCol})`)}</span>`;
    let valHtml: string;
    if (value === null || !Number.isFinite(value)) {
      valHtml = `<span class="raster-inspector-item"><b>${fa.common.value}</b><span class="muted">NoData / ماسک</span></span>`;
    } else if (this.colormap === "categorical-status") {
      const code = Math.round(value);
      const item = this.statusLookup().get(code);
      const swatch = item
        ? `<span class="raster-swatch" style="background:${escapeHtml(item.color)}"></span>`
        : "";
      const label = item ? `${item.label_fa ?? item.label} (${item.key})` : `کد ${code}`;
      valHtml = `<span class="raster-inspector-item"><b>${fa.common.status}</b>${swatch}${fmtLtr(code)} · ${escapeHtml(label)}</span>`;
    } else {
      valHtml = `<span class="raster-inspector-item"><b>${escapeHtml(this.preview.band_label)}</b>${fmtLtr(formatStat(value))}</span>`;
    }
    this.inspector.innerHTML = `${coordHtml}${valHtml}`;
  }

  public getRoi(): RasterRoi | null {
    return this.roi ? { ...this.roi } : null;
  }

  public setRoi(roi: RasterRoi | null, emit = false): void {
    this.roi = roi ? { ...roi } : null;
    this.renderRoiOverlay();
    if (emit) this.onRoiChange?.(this.getRoi());
  }

  public setColormap(colormap: RasterColormap): void {
    this.colormap = colormap;
    this.render();
  }

  public setStatusLegend(legend: StatusLegendItem[]): void {
    this.statusLegend = legend;
    if (this.colormap === "categorical-status") this.render();
  }

  public setData(
    preview: RasterPreviewResponse,
    options?: { colormap?: RasterColormap; statusLegend?: StatusLegendItem[]; keepRoi?: boolean },
  ): void {
    this.preview = preview;
    if (options?.colormap) this.colormap = options.colormap;
    if (options?.statusLegend) {
      this.statusLegend = options.statusLegend;
    } else if (Array.isArray(preview.status_legend) && preview.status_legend.length > 0) {
      this.statusLegend = preview.status_legend;
    }
    if (!options?.keepRoi) this.roi = null;
    this.render();
  }

  private render(): void {
    if (!this.preview) return;
    const { width, height, data } = this.preview;
    this.canvas.width = Math.max(1, width);
    this.canvas.height = Math.max(1, height);
    const ctx = this.canvas.getContext("2d");
    if (!ctx) return;
    ctx.imageSmoothingEnabled = false;
    const image = ctx.createImageData(Math.max(1, width), Math.max(1, height));
    const pixels = image.data;

    this.statusCounts.clear();

    const fallbackStats = computeStatsFromGrid(data);
    const lo = this.preview.p2 ?? fallbackStats.p2 ?? this.preview.min ?? fallbackStats.min ?? 0;
    const hi = this.preview.p98 ?? fallbackStats.p98 ?? this.preview.max ?? fallbackStats.max ?? 1;
    const span = hi - lo;

    const statusMap = this.statusLookup();
    const statusRgb = new Map<number, RGB>();
    for (const [code, item] of statusMap.entries()) {
      statusRgb.set(code, parseHexColor(item.color));
    }

    const isCategorical = this.colormap === "categorical-status";
    const stops = this.colormap === "categorical-status" ? null : COLOR_STOPS[this.colormap];

    for (let r = 0; r < height; r += 1) {
      const row = data[r] ?? [];
      for (let c = 0; c < width; c += 1) {
        const idx = (r * width + c) * 4;
        const val = row[c];
        if (val === null || val === undefined || !Number.isFinite(val)) {
          pixels[idx + 3] = 0; // Transparent over checkerboard.
          continue;
        }
        if (isCategorical) {
          const code = Math.round(val);
          this.statusCounts.set(code, (this.statusCounts.get(code) ?? 0) + 1);
          const rgb = statusRgb.get(code);
          if (!rgb) {
            pixels[idx] = 110;
            pixels[idx + 1] = 120;
            pixels[idx + 2] = 125;
            pixels[idx + 3] = 220;
          } else {
            pixels[idx] = rgb[0];
            pixels[idx + 1] = rgb[1];
            pixels[idx + 2] = rgb[2];
            pixels[idx + 3] = 255;
          }
        } else if (stops) {
          let t: number;
          if (this.colormap === "rdbu") {
            const absMax = Math.max(Math.abs(lo), Math.abs(hi), 1e-12);
            t = 0.5 + 0.5 * (val / absMax);
          } else {
            t = span > 1e-12 ? (val - lo) / span : 0.5;
          }
          const [cr, cg, cb] = interpolateRamp(stops, t);
          pixels[idx] = cr;
          pixels[idx + 1] = cg;
          pixels[idx + 2] = cb;
          pixels[idx + 3] = 255;
        }
      }
    }

    ctx.putImageData(image, 0, 0);
    this.renderRoiOverlay();

    if (this.showSidePanel) {
      this.renderSidePanel(fallbackStats, lo, hi, isCategorical);
    }
  }

  private renderSidePanel(
    fallbackStats: ReturnType<typeof computeStatsFromGrid>,
    p2: number,
    p98: number,
    isCategorical: boolean,
  ): void {
    if (!this.preview) return;
    if (isCategorical) {
      const items: StatusLegendItem[] =
        this.statusLegend.length > 0
          ? this.statusLegend
          : Array.from(this.statusCounts.keys())
              .sort((a, b) => a - b)
              .map((code) => ({
                code,
                key: `code_${code}`,
                label: `Status ${code}`,
                color: "#7f8c8d",
              }));

      const rows = items
        .map((item) => {
          const count = this.statusCounts.get(item.code) ?? 0;
          const label = item.label_fa ?? item.label;
          return `<li class="raster-status-item" title="${escapeHtml(item.description ?? item.key)}">
            <span class="raster-status-item-main">
              <span class="raster-swatch" style="background:${escapeHtml(item.color)}"></span>
              <span>${escapeHtml(label)}</span>
            </span>
            <span class="num" dir="ltr">${item.code} · ${count}</span>
          </li>`;
        })
        .join("");

      this.sidePanel.innerHTML = `
        <h3>${fa.satellite.statusLegend}</h3>
        <ul class="raster-status-legend">${rows}</ul>
        <div class="raster-nodata-row">
          <span class="raster-checker-swatch" aria-hidden="true"></span>
          <span>NoData / بدون مقدار</span>
        </div>`;
      return;
    }

    const minVal = this.preview.min ?? fallbackStats.min;
    const maxVal = this.preview.max ?? fallbackStats.max;
    const meanVal = this.preview.mean ?? fallbackStats.mean;
    const hist =
      this.preview.histogram?.counts?.length > 0
        ? this.preview.histogram
        : computeHistogram(this.preview.data);

    const colormap = this.colormap === "categorical-status" ? "ylgnbu" : this.colormap;
    this.sidePanel.innerHTML = `
      <h3>${escapeHtml(this.preview.band_label)} · ${fa.satellite.stretch}</h3>
      <div class="raster-gradient-wrap">
        <div class="raster-gradient" style="background:${gradientCss(colormap)}"></div>
        <div class="raster-legend-labels">
          <span>p2: ${escapeHtml(formatStat(p2))}</span>
          <span>p98: ${escapeHtml(formatStat(p98))}</span>
        </div>
        <div class="raster-legend-minmax">
          <span>min: ${escapeHtml(formatStat(minVal))}</span>
          <span>max: ${escapeHtml(formatStat(maxVal))}</span>
        </div>
      </div>
      <div class="muted">میانگین: ${fmtLtr(formatStat(meanVal))}</div>
      <div class="raster-nodata-row">
        <span class="raster-checker-swatch" aria-hidden="true"></span>
        <span>NoData / ماسک</span>
      </div>
      ${
        this.showHistogram
          ? `<h3>${fa.satellite.histogram}</h3>${renderHistogramSvg(hist)}`
          : ""
      }`;
  }

  public dispose(): void {
    for (const fn of this.cleanupFns) fn();
    this.cleanupFns = [];
  }
}
