/** Dependency-free SVG charts for scientific visualization. */

export interface Series {
  label: string;
  points: { x: number; y: number }[];
  color?: string;
  dashed?: boolean;
}

const PALETTE = ["#39d98a", "#7cc4ff", "#f3c879", "#ff8b79", "#c792ea"];

function esc(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function ticks(min: number, max: number, count = 5): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max) || min === max) return [min];
  const step = (max - min) / count;
  return Array.from({ length: count + 1 }, (_, i) => min + i * step);
}

function nice(value: number): string {
  if (!Number.isFinite(value)) return "—";
  const abs = Math.abs(value);
  if (abs === 0) return "0";
  if (abs >= 1000 || abs < 0.001) return value.toExponential(1);
  if (abs >= 10) return value.toFixed(1);
  if (abs >= 1) return value.toFixed(2);
  return value.toFixed(4);
}

export interface LineChartOptions {
  xLabel?: string;
  yLabel?: string;
  width?: number;
  height?: number;
  xDomain?: [number, number];
  yDomain?: [number, number];
  horizontalLine?: number;
  band?: [number, number];
  bandLabel?: string;
}

/** Plot padding shared by lineChart and the interactive tools. */
export const CHART_PAD = { top: 18, right: 18, bottom: 44, left: 64 };

/** Multi-series line chart (spectra, profiles, residuals). */
export function lineChart(series: Series[], options: LineChartOptions = {}): string {
  const width = options.width ?? 900;
  const height = options.height ?? 320;
  const pad = CHART_PAD;
  const all = series.flatMap((item) => item.points);
  if (all.length === 0) {
    return `<div class="chart-empty">داده‌ای برای نمایش نیست.</div>`;
  }
  const xs = all.map((p) => p.x);
  const ys = all.map((p) => p.y);
  const xMin = options.xDomain?.[0] ?? Math.min(...xs);
  const xMax = options.xDomain?.[1] ?? Math.max(...xs);
  let yMin: number;
  let yMax: number;
  if (options.yDomain) {
    // Explicit domain wins — guide lines must not stretch it back.
    [yMin, yMax] = options.yDomain;
  } else {
    yMin = Math.min(...ys);
    yMax = Math.max(...ys);
    if (options.band) {
      yMin = Math.min(yMin, options.band[0]);
      yMax = Math.max(yMax, options.band[1]);
    }
    if (options.horizontalLine !== undefined) {
      yMin = Math.min(yMin, options.horizontalLine);
      yMax = Math.max(yMax, options.horizontalLine);
    }
  }
  if (yMin === yMax) {
    yMin -= 0.05;
    yMax += 0.05;
  }
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;
  const sx = (x: number) => pad.left + ((x - xMin) / (xMax - xMin || 1)) * innerW;
  const sy = (y: number) => pad.top + (1 - (y - yMin) / (yMax - yMin)) * innerH;

  const parts: string[] = [];
  // grid + axes
  for (const t of ticks(yMin, yMax, 4)) {
    const y = sy(t);
    parts.push(
      `<line x1="${pad.left}" y1="${y}" x2="${width - pad.right}" y2="${y}" class="grid-line"/>`,
      `<text x="${pad.left - 8}" y="${y + 4}" class="axis-label" text-anchor="end">${nice(t)}</text>`,
    );
  }
  for (const t of ticks(xMin, xMax, 6)) {
    const x = sx(t);
    parts.push(
      `<text x="${x}" y="${height - pad.bottom + 18}" class="axis-label" text-anchor="middle">${nice(
        t,
      )}</text>`,
    );
  }
  if (options.horizontalLine !== undefined) {
    const y = sy(options.horizontalLine);
    parts.push(
      `<line x1="${pad.left}" y1="${y}" x2="${width - pad.right}" y2="${y}" class="zero-line"/>`,
    );
  }
  if (options.band) {
    const y1 = sy(options.band[1]);
    const y2 = sy(options.band[0]);
    parts.push(
      `<rect x="${pad.left}" y="${y1}" width="${innerW}" height="${Math.max(1, y2 - y1)}" class="band-rect"/>`,
    );
  }
  // series
  series.forEach((item, index) => {
    const color = item.color ?? PALETTE[index % PALETTE.length];
    const path = item.points
      .map((p, i) => `${i === 0 ? "M" : "L"}${sx(p.x).toFixed(2)},${sy(p.y).toFixed(2)}`)
      .join(" ");
    parts.push(
      `<path d="${path}" fill="none" stroke="${color}" stroke-width="2"${
        item.dashed ? ' stroke-dasharray="7 5"' : ""
      }/>`,
    );
  });
  // legend
  let legendX = pad.left;
  series.forEach((item, index) => {
    const color = item.color ?? PALETTE[index % PALETTE.length];
    parts.push(
      `<rect x="${legendX}" y="${2}" width="14" height="10" rx="3" fill="${color}"/>`,
      `<text x="${legendX + 20}" y="${12}" class="legend-label">${esc(item.label)}</text>`,
    );
    legendX += 26 + item.label.length * 7.5;
  });
  if (options.xLabel) {
    parts.push(
      `<text x="${pad.left + innerW / 2}" y="${height - 6}" class="axis-title" text-anchor="middle">${esc(
        options.xLabel,
      )}</text>`,
    );
  }
  if (options.yLabel) {
    parts.push(
      `<text x="16" y="${pad.top + innerH / 2}" class="axis-title" text-anchor="middle" transform="rotate(-90 16 ${
        pad.top + innerH / 2
      })">${esc(options.yLabel)}</text>`,
    );
  }

  return `<svg viewBox="0 0 ${width} ${height}" role="img" class="chart">${parts.join("")}</svg>`;
}

/** Horizontal bar chart for sensitivities (RTL labels outside the SVG). */
export function barChart(
  items: { label: string; value: number; highlight?: boolean }[],
  unit = "",
): string {
  if (items.length === 0) return `<div class="chart-empty">داده‌ای نیست.</div>`;
  const width = 900;
  const rowH = 30;
  const height = items.length * rowH + 24;
  const labelW = 110;
  const max = Math.max(...items.map((item) => Math.abs(item.value)), 1e-12);
  const parts: string[] = [];
  items.forEach((item, index) => {
    const y = index * rowH + 8;
    const barW = (Math.abs(item.value) / max) * (width - labelW - 90);
    const color = item.highlight ? "#f3c879" : "#39d98a";
    parts.push(
      `<text x="${labelW - 10}" y="${y + 16}" class="axis-label" text-anchor="end">${esc(
        item.label,
      )}</text>`,
      `<rect x="${labelW}" y="${y + 4}" width="${Math.max(1, barW)}" height="16" rx="4" fill="${color}"/>`,
      `<text x="${labelW + barW + 8}" y="${y + 17}" class="bar-value">${nice(item.value)}${esc(
        unit,
      )}</text>`,
    );
  });
  return `<svg viewBox="0 0 ${width} ${height}" role="img" class="chart">${parts.join("")}</svg>`;
}

/** Correlation heatmap (diverging: negative → orange, positive → green). */
export function heatmap(labels: string[], matrix: (number | null)[][]): string {
  if (labels.length === 0) return `<div class="chart-empty">داده‌ای نیست.</div>`;
  const cell = 54;
  const padLeft = 90;
  const padTop = 70;
  const width = padLeft + labels.length * cell + 20;
  const height = padTop + labels.length * cell + 20;
  const parts: string[] = [];
  labels.forEach((label, i) => {
    parts.push(
      `<text x="${padLeft - 8}" y="${padTop + i * cell + cell / 2 + 4}" class="axis-label" text-anchor="end">${esc(
        label,
      )}</text>`,
      `<text x="${padLeft + i * cell + cell / 2}" y="${padTop - 10}" class="axis-label" text-anchor="middle">${esc(
        label,
      )}</text>`,
    );
  });
  labels.forEach((_, row) => {
    labels.forEach((__, col) => {
      const value = matrix[row]?.[col] ?? null;
      const x = padLeft + col * cell;
      const y = padTop + row * cell;
      let fill = "#12261d";
      let text = "—";
      if (value !== null && Number.isFinite(value)) {
        const magnitude = Math.min(1, Math.abs(value));
        const hue = value >= 0 ? 152 : 24;
        fill = `hsl(${hue} 70% ${Math.round(64 - magnitude * 26)}%)`;
        text = value.toFixed(2);
        if (row === col) fill = `hsl(152 60% ${Math.round(58 - magnitude * 20)}%)`;
      }
      parts.push(
        `<rect x="${x}" y="${y}" width="${cell - 3}" height="${cell - 3}" rx="6" fill="${fill}"/>`,
        `<text x="${x + (cell - 3) / 2}" y="${y + (cell - 3) / 2 + 5}" class="cell-label" text-anchor="middle">${text}</text>`,
      );
    });
  });
  return `<svg viewBox="0 0 ${width} ${height}" role="img" class="chart heatmap">${parts.join("")}</svg>`;
}

/* ===================== Interactive tools ===================== */

function clampDomain(domain: [number, number], full: [number, number]): [number, number] {
  const span = domain[1] - domain[0];
  const fullSpan = full[1] - full[0];
  if (!Number.isFinite(span) || span <= 0 || fullSpan <= 0) return [full[0], full[1]];
  if (span >= fullSpan) return [full[0], full[1]];
  let [a, b] = domain;
  if (a < full[0]) {
    a = full[0];
    b = a + span;
  }
  if (b > full[1]) {
    b = full[1];
    a = b - span;
  }
  return [a, b];
}

function nearestValue(points: { x: number; y: number }[], x: number): number | null {
  if (points.length === 0) return null;
  let lo = 0;
  let hi = points.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (points[mid].x <= x) lo = mid;
    else hi = mid;
  }
  return Math.abs(points[lo].x - x) <= Math.abs(points[hi].x - x)
    ? points[lo].y
    : points[hi].y;
}

const TOOLBAR_HTML = `<div class="chart-tools" role="toolbar" aria-label="ابزارهای نمودار">
  <button type="button" class="chart-tool" data-tool="zoom-in" title="بزرگ‌نمایی">＋</button>
  <button type="button" class="chart-tool" data-tool="zoom-out" title="کوچک‌نمایی">－</button>
  <button type="button" class="chart-tool" data-tool="reset" title="بازنشانی نمودار">⟲</button>
</div>`;

/** Line chart with zoom (wheel/buttons), pan (drag), double-click reset,
 * crosshair + value tooltip — the Plotly-modebar essentials, dependency-free. */
export class InteractiveLineChart {
  private series: Series[] = [];
  private emptyText: string | null = null;
  private xDomain: [number, number] | null = null;
  private yDomain: [number, number] | null = null;
  private fullX: [number, number] = [0, 1];
  private fullY: [number, number] = [0, 1];
  private plot: HTMLElement;
  private tooltip: HTMLElement;
  private svg: SVGSVGElement | null = null;
  private crosshair: SVGLineElement | null = null;
  private drag: { x: number; y: number; xd: [number, number]; yd: [number, number] } | null =
    null;
  private width: number;
  private height: number;

  constructor(
    private box: HTMLElement,
    private options: LineChartOptions,
  ) {
    this.width = options.width ?? 900;
    this.height = options.height ?? 320;
    box.classList.add("interactive");
    box.innerHTML = `${TOOLBAR_HTML}<div class="chart-plot"></div><div class="chart-tooltip" hidden></div>`;
    this.plot = box.querySelector<HTMLElement>(".chart-plot")!;
    this.tooltip = box.querySelector<HTMLElement>(".chart-tooltip")!;
    box.querySelectorAll<HTMLButtonElement>(".chart-tool").forEach((button) => {
      button.addEventListener("click", () => {
        const tool = button.dataset.tool;
        if (tool === "reset") this.reset();
        else if (tool === "zoom-in") this.zoomAtCenter(0.7);
        else if (tool === "zoom-out") this.zoomAtCenter(1 / 0.7);
      });
    });
    this.render();
  }

  setSeries(series: Series[], emptyText?: string): void {
    this.series = series;
    this.emptyText = emptyText ?? null;
    this.render();
  }

  reset(): void {
    this.xDomain = null;
    this.yDomain = null;
    this.render();
  }

  private render(): void {
    const all = this.series.flatMap((item) => item.points);
    if (all.length > 0) {
      const xs = all.map((p) => p.x);
      const ys = all.map((p) => p.y);
      this.fullX = [Math.min(...xs), Math.max(...xs)];
      if (this.options.yDomain) {
        this.fullY = [this.options.yDomain[0], this.options.yDomain[1]];
      } else {
        let yMin = Math.min(...ys);
        let yMax = Math.max(...ys);
        if (this.options.band) {
          yMin = Math.min(yMin, this.options.band[0]);
          yMax = Math.max(yMax, this.options.band[1]);
        }
        if (this.options.horizontalLine !== undefined) {
          yMin = Math.min(yMin, this.options.horizontalLine);
          yMax = Math.max(yMax, this.options.horizontalLine);
        }
        this.fullY = [yMin, yMax];
      }
    } else {
      this.fullX = [0, 1];
      this.fullY = this.options.yDomain ?? [0, 1];
    }
    if (this.xDomain) this.xDomain = clampDomain(this.xDomain, this.fullX);
    if (this.yDomain) this.yDomain = clampDomain(this.yDomain, this.fullY);

    const html = lineChart(this.series, {
      ...this.options,
      xDomain: this.xDomain ?? undefined,
      yDomain: this.yDomain ?? undefined,
    });
    this.plot.innerHTML =
      all.length === 0 && this.emptyText
        ? `<div class="chart-empty">${esc(this.emptyText)}</div>`
        : html;
    this.svg = this.plot.querySelector<SVGSVGElement>("svg");
    this.crosshair = null;
    if (this.svg) this.bindSvg();
    this.tooltip.hidden = true;
  }

  private currentDomains(): { xd: [number, number]; yd: [number, number] } {
    return {
      xd: this.xDomain ?? [this.fullX[0], this.fullX[1]],
      yd: this.yDomain ?? [this.fullY[0], this.fullY[1]],
    };
  }

  /** ViewBox coordinates → data coordinates. */
  private toData(clientX: number, clientY: number): { x: number; y: number } | null {
    if (!this.svg) return null;
    const rect = this.svg.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return null;
    const vx = ((clientX - rect.left) / rect.width) * this.width;
    const vy = ((clientY - rect.top) / rect.height) * this.height;
    const { xd, yd } = this.currentDomains();
    const innerW = this.width - CHART_PAD.left - CHART_PAD.right;
    const innerH = this.height - CHART_PAD.top - CHART_PAD.bottom;
    const x = xd[0] + ((vx - CHART_PAD.left) / innerW) * (xd[1] - xd[0]);
    const y = yd[1] - ((vy - CHART_PAD.top) / innerH) * (yd[1] - yd[0]);
    return { x, y };
  }

  private applyDomains(xd: [number, number], yd: [number, number]): void {
    this.xDomain = clampDomain(xd, this.fullX);
    this.yDomain = clampDomain(yd, this.fullY);
    this.render();
  }

  private zoomAtCenter(factor: number): void {
    const { xd, yd } = this.currentDomains();
    const cx = (xd[0] + xd[1]) / 2;
    const cy = (yd[0] + yd[1]) / 2;
    this.applyDomains(
      [cx + (xd[0] - cx) * factor, cx + (xd[1] - cx) * factor],
      [cy + (yd[0] - cy) * factor, cy + (yd[1] - cy) * factor],
    );
  }

  private bindSvg(): void {
    const svg = this.svg!;
    const ns = "http://www.w3.org/2000/svg";
    const crosshair = document.createElementNS(ns, "line");
    crosshair.setAttribute("class", "crosshair");
    crosshair.style.display = "none";
    svg.appendChild(crosshair);
    this.crosshair = crosshair;

    svg.addEventListener(
      "wheel",
      (event) => {
        event.preventDefault();
        const anchor = this.toData(event.clientX, event.clientY);
        if (!anchor) return;
        const { xd, yd } = this.currentDomains();
        const factor = event.deltaY > 0 ? 1.25 : 0.8;
        this.applyDomains(
          [anchor.x + (xd[0] - anchor.x) * factor, anchor.x + (xd[1] - anchor.x) * factor],
          [anchor.y + (yd[0] - anchor.y) * factor, anchor.y + (yd[1] - anchor.y) * factor],
        );
      },
      { passive: false },
    );

    svg.addEventListener("dblclick", () => this.reset());

    svg.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      const { xd, yd } = this.currentDomains();
      this.drag = { x: event.clientX, y: event.clientY, xd, yd };
      svg.setPointerCapture(event.pointerId);
      this.box.classList.add("dragging");
    });
    svg.addEventListener("pointermove", (event) => {
      this.moveCrosshair(event);
      if (!this.drag || !this.svg) return;
      const rect = this.svg.getBoundingClientRect();
      if (rect.width === 0) return;
      const dataPerPxX = (this.drag.xd[1] - this.drag.xd[0]) / rect.width;
      const dataPerPxY = (this.drag.yd[1] - this.drag.yd[0]) / rect.height;
      const dx = (this.drag.x - event.clientX) * dataPerPxX;
      const dy = (event.clientY - this.drag.y) * dataPerPxY;
      this.applyDomains(
        [this.drag.xd[0] + dx, this.drag.xd[1] + dx],
        [this.drag.yd[0] + dy, this.drag.yd[1] + dy],
      );
    });
    const endDrag = (event: PointerEvent): void => {
      if (!this.drag) return;
      this.drag = null;
      this.box.classList.remove("dragging");
      if (this.svg?.hasPointerCapture(event.pointerId)) {
        this.svg.releasePointerCapture(event.pointerId);
      }
    };
    svg.addEventListener("pointerup", endDrag);
    svg.addEventListener("pointercancel", endDrag);
    svg.addEventListener("pointerleave", () => {
      if (!this.drag) {
        if (this.crosshair) this.crosshair.style.display = "none";
        this.tooltip.hidden = true;
      }
    });
  }

  private moveCrosshair(event: PointerEvent): void {
    if (!this.svg || !this.crosshair) return;
    const rect = this.svg.getBoundingClientRect();
    if (rect.width === 0) return;
    const vx = ((event.clientX - rect.left) / rect.width) * this.width;
    const innerW = this.width - CHART_PAD.left - CHART_PAD.right;
    const innerH = this.height - CHART_PAD.top - CHART_PAD.bottom;
    const plotRight = this.width - CHART_PAD.right;
    if (vx < CHART_PAD.left || vx > plotRight) {
      this.crosshair.style.display = "none";
      this.tooltip.hidden = true;
      return;
    }
    const { xd } = this.currentDomains();
    const dataX = xd[0] + ((vx - CHART_PAD.left) / innerW) * (xd[1] - xd[0]);
    this.crosshair.setAttribute("x1", String(vx));
    this.crosshair.setAttribute("x2", String(vx));
    this.crosshair.setAttribute("y1", String(CHART_PAD.top));
    this.crosshair.setAttribute("y2", String(CHART_PAD.top + innerH));
    this.crosshair.style.display = "";

    const rows = this.series
      .map((item) => {
        const value = nearestValue(item.points, dataX);
        if (value === null) return "";
        const color = item.color ?? PALETTE[0];
        return `<div class="tip-row"><span class="tip-dot" style="background:${color}"></span>${esc(
          item.label,
        )}: <b>${nice(value)}</b></div>`;
      })
      .join("");
    this.tooltip.innerHTML = `<div class="tip-x">${nice(dataX)}</div>${rows}`;
    this.tooltip.hidden = rows === "";
    if (this.tooltip.hidden) return;
    const boxRect = this.box.getBoundingClientRect();
    let left = event.clientX - boxRect.left + 14;
    let top = event.clientY - boxRect.top + 14;
    if (left + 190 > boxRect.width) left = event.clientX - boxRect.left - 190;
    if (top + 90 > boxRect.height) top = event.clientY - boxRect.top - 90;
    this.tooltip.style.left = `${Math.max(4, left)}px`;
    this.tooltip.style.top = `${Math.max(4, top)}px`;
  }
}
