/** Dependency-free interactive SVG charts for scientific visualization. */

import "../styles/charts.css";
import { fa } from "../i18n/fa";

export interface Series {
  label: string;
  points: { x: number; y: number }[];
  color?: string;
  dashed?: boolean;
  /** Fill area beneath the curve (e.g., SRF bandpass responses). */
  fill?: boolean;
  fillOpacity?: number;
  /** Optional shaded envelope around the series (e.g., ±1σ local diagnostic band). */
  envelope?: { lower: { x: number; y: number }[]; upper: { x: number; y: number }[] };
  /** Rendering style: line (default), markers, or line+markers. */
  mode?: "line" | "markers" | "line+markers";
  markerRadius?: number;
  strokeWidth?: number;
  /** Assign series to left (primary) or right (secondary) y-axis. */
  yAxis?: "left" | "right";
}

export interface ChartVerticalMarker {
  x: number;
  label?: string;
  color?: string;
  dashed?: boolean;
}

export interface LineChartOptions {
  xLabel?: string;
  yLabel?: string;
  y2Label?: string;
  width?: number;
  height?: number;
  xDomain?: [number, number];
  yDomain?: [number, number];
  y2Domain?: [number, number];
  horizontalLine?: number;
  band?: [number, number];
  bandLabel?: string;
  /** Optional secondary y-axis series (renders right axis automatically). */
  secondarySeries?: Series[];
  /** Enable logarithmic y-axis (primary axis). Non-positive values are safely skipped. */
  logY?: boolean;
  /** Show toolbar toggles (all optional, sensible defaults). */
  showLogToggle?: boolean;
  showBrushToggle?: boolean;
  showTableToggle?: boolean;
  showExport?: boolean;
  showHint?: boolean;
  title?: string;
  exportFilename?: string;
  verticalMarkers?: ChartVerticalMarker[];
  xUnit?: string;
  yUnit?: string;
  y2Unit?: string;
}

export interface BarChartItem {
  label: string;
  value: number;
  highlight?: boolean;
  color?: string;
}

export interface BarChartOptions {
  /** Center zero line when negative values exist (auto-enabled if any value < 0). */
  centered?: boolean;
  width?: number;
  rowHeight?: number;
}

export interface HeatmapOptions {
  cellSize?: number;
  padLeft?: number;
  padTop?: number;
  title?: string;
  /** Show symmetric diverging scale around 0 (default true). */
  diverging?: boolean;
  min?: number;
  max?: number;
}

export interface ScatterPoint {
  x: number;
  y: number;
  label?: string;
  meta?: string;
  color?: string;
}

export interface ScatterSeries {
  label: string;
  points: ScatterPoint[];
  color?: string;
  markerRadius?: number;
}

export interface ScatterChartOptions {
  xLabel?: string;
  yLabel?: string;
  width?: number;
  height?: number;
  xDomain?: [number, number];
  yDomain?: [number, number];
  logX?: boolean;
  logY?: boolean;
  /** Draw 1:1 identity reference line (for truth-vs-estimate plots). */
  identityLine?: boolean;
  xUnit?: string;
  yUnit?: string;
  emptyText?: string;
}

export interface HistogramData {
  edges: number[];
  counts: number[];
}

export interface HistogramChartOptions {
  xLabel?: string;
  yLabel?: string;
  width?: number;
  height?: number;
  color?: string;
  mean?: number | null;
  p2?: number | null;
  p98?: number | null;
  unit?: string;
  emptyText?: string;
}

const PALETTE = [
  "#39d98a",
  "#7cc4ff",
  "#f3c879",
  "#ff8b79",
  "#c792ea",
  "#52e0d4",
  "#f080b8",
  "#a8e063",
];

let clipSeq = 1;

function nextClipId(prefix = "bs-clip"): string {
  return `${prefix}-${clipSeq++}`;
}

function esc(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function niceNumber(value: number, round: boolean): number {
  if (!Number.isFinite(value) || value === 0) return 0;
  const abs = Math.abs(value);
  const exp = Math.floor(Math.log10(abs));
  const frac = abs / Math.pow(10, exp);
  let niceFrac: number;
  if (round) {
    if (frac < 1.5) niceFrac = 1;
    else if (frac < 3) niceFrac = 2;
    else if (frac < 7) niceFrac = 5;
    else niceFrac = 10;
  } else {
    if (frac <= 1) niceFrac = 1;
    else if (frac <= 2) niceFrac = 2;
    else if (frac <= 5) niceFrac = 5;
    else niceFrac = 10;
  }
  return Math.sign(value) * niceFrac * Math.pow(10, exp);
}

/** Generate human-readable linear axis ticks. */
export function niceTicks(min: number, max: number, targetCount = 5): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return [0];
  if (min === max) return [min];
  const lo = Math.min(min, max);
  const hi = Math.max(min, max);
  const range = niceNumber(hi - lo, false);
  const step = niceNumber(range / Math.max(2, targetCount), true);
  if (!Number.isFinite(step) || step <= 0) return [lo, hi];
  const start = Math.ceil(lo / step - 1e-9) * step;
  const ticks: number[] = [];
  for (let v = start; v <= hi + step * 1e-9 && ticks.length < 24; v += step) {
    const cleaned = Math.abs(v) < step * 1e-9 ? 0 : Number(v.toPrecision(12));
    ticks.push(cleaned);
  }
  if (ticks.length < 2) {
    const fallbackStep = (hi - lo) / Math.max(2, targetCount);
    return Array.from({ length: targetCount + 1 }, (_, i) => lo + i * fallbackStep);
  }
  return ticks;
}

/** Generate clean logarithmic ticks (powers of 10 with 2x/5x hints on narrow spans). */
function logTicks(minVal: number, maxVal: number): number[] {
  if (minVal <= 0 || maxVal <= 0 || minVal >= maxVal) return [Math.max(minVal, 1e-12)];
  const loExp = Math.floor(Math.log10(minVal));
  const hiExp = Math.ceil(Math.log10(maxVal));
  const decades = hiExp - loExp;
  const mults = decades <= 2 ? [1, 2, 5] : decades <= 4 ? [1, 5] : [1];
  const out: number[] = [];
  for (let e = loExp; e <= hiExp && out.length < 20; e++) {
    const base = Math.pow(10, e);
    for (const m of mults) {
      const v = m * base;
      if (v >= minVal * 0.999 && v <= maxVal * 1.001) out.push(v);
    }
  }
  return out.length >= 2 ? out : [minVal, maxVal];
}

function nice(value: number): string {
  if (!Number.isFinite(value)) return "—";
  const abs = Math.abs(value);
  if (abs === 0) return "0";
  if (abs >= 10000 || abs < 0.001) return value.toExponential(1);
  if (abs >= 100) return value.toFixed(0);
  if (abs >= 10) return value.toFixed(1);
  if (abs >= 1) return value.toFixed(2);
  if (abs >= 0.1) return value.toFixed(3);
  return value.toFixed(4);
}

function formatTableNum(value: number | null | undefined): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  const abs = Math.abs(value);
  if (abs === 0) return "0";
  if (abs >= 1e5 || abs < 1e-4) return value.toExponential(4);
  return Number(value.toPrecision(6)).toString();
}

function normalizeSeriesList(
  series: Series[],
  secondarySeries?: Series[],
): { primary: Series[]; secondary: Series[] } {
  const primary: Series[] = [];
  const secondary: Series[] = [];
  for (const s of series) {
    if (s.yAxis === "right") secondary.push(s);
    else primary.push(s);
  }
  if (secondarySeries) {
    for (const s of secondarySeries) {
      secondary.push({ ...s, yAxis: "right" });
    }
  }
  return { primary, secondary };
}

function computePad(hasRightAxis: boolean, hasLegendInSvg: boolean): typeof CHART_PAD {
  return {
    top: hasLegendInSvg ? 28 : 18,
    right: hasRightAxis ? 68 : 20,
    bottom: 46,
    left: 66,
  };
}

/** Plot padding shared by lineChart and the interactive tools. */
export const CHART_PAD = { top: 28, right: 20, bottom: 46, left: 66 };

function computeDomain(
  series: Series[],
  explicit: [number, number] | undefined,
  opts: {
    logY?: boolean;
    band?: [number, number];
    horizontalLine?: number;
    includeZeroForFill?: boolean;
  } = {},
): { domain: [number, number]; skipped: number } {
  let skipped = 0;
  const values: number[] = [];
  for (const s of series) {
    for (const p of s.points) {
      if (!Number.isFinite(p.y)) continue;
      if (opts.logY && p.y <= 0) {
        skipped += 1;
        continue;
      }
      values.push(p.y);
    }
    if (s.envelope) {
      for (const p of s.envelope.lower) {
        if (!Number.isFinite(p.y)) continue;
        if (opts.logY && p.y <= 0) continue;
        values.push(p.y);
      }
      for (const p of s.envelope.upper) {
        if (!Number.isFinite(p.y)) continue;
        if (opts.logY && p.y <= 0) continue;
        values.push(p.y);
      }
    }
  }

  if (explicit) {
    let [lo, hi] = explicit;
    if (opts.logY) {
      lo = Math.max(lo, values.length ? Math.min(...values) * 0.8 : 1e-6);
      if (hi <= lo) hi = lo * 10;
    } else if (hi === lo) {
      lo -= 0.05;
      hi += 0.05;
    }
    return { domain: [lo, hi], skipped };
  }

  if (values.length === 0) {
    return { domain: opts.logY ? [1e-4, 1] : [0, 1], skipped };
  }

  let yMin = Math.min(...values);
  let yMax = Math.max(...values);

  if (!opts.logY) {
    if (opts.includeZeroForFill && series.some((s) => s.fill)) {
      yMin = Math.min(yMin, 0);
    }
    if (opts.band) {
      yMin = Math.min(yMin, opts.band[0]);
      yMax = Math.max(yMax, opts.band[1]);
    }
    if (opts.horizontalLine !== undefined) {
      yMin = Math.min(yMin, opts.horizontalLine);
      yMax = Math.max(yMax, opts.horizontalLine);
    }
    if (yMin === yMax) {
      const pad = Math.abs(yMin) * 0.1 || 0.05;
      yMin -= pad;
      yMax += pad;
    } else {
      const margin = (yMax - yMin) * 0.06;
      yMax += margin;
      if (yMin > 0 && yMin - margin < 0) yMin = 0;
      else if (yMin !== 0) yMin -= margin;
    }
  } else {
    if (yMin === yMax) {
      yMin *= 0.5;
      yMax *= 2;
    } else {
      yMin *= 0.85;
      yMax *= 1.15;
    }
  }

  return { domain: [yMin, yMax], skipped };
}

function renderLegendSvg(
  allSeries: Series[],
  padLeft: number,
  maxWidth: number,
): string {
  let x = padLeft;
  let y = 13;
  const parts: string[] = [];
  allSeries.forEach((item, index) => {
    const color = item.color ?? PALETTE[index % PALETTE.length];
    const labelWidth = 24 + Math.max(item.label.length * 6.8, 36);
    if (x + labelWidth > maxWidth && x > padLeft) {
      // Keep single clean row; truncate gracefully if overflowing.
      return;
    }
    if (item.mode === "markers") {
      parts.push(
        `<circle cx="${x + 6}" cy="${y - 3.5}" r="3.8" fill="${color}"/>`,
      );
    } else if (item.fill) {
      parts.push(
        `<rect x="${x}" y="${y - 8}" width="14" height="9" rx="2" fill="${color}" fill-opacity="0.45" stroke="${color}" stroke-width="1.2"/>`,
      );
    } else {
      parts.push(
        `<line x1="${x}" y1="${y - 3.5}" x2="${x + 14}" y2="${y - 3.5}" stroke="${color}" stroke-width="2.2"${
          item.dashed ? ' stroke-dasharray="4 3"' : ""
        }/>`,
      );
    }
    parts.push(
      `<text x="${x + 19}" y="${y}" class="legend-label" direction="ltr" text-anchor="start">${esc(item.label)}</text>`,
    );
    x += labelWidth + 6;
  });
  return `<g class="chart-legend" direction="ltr">${parts.join("")}</g>`;
}

/** Multi-series line/area/marker chart (spectra, profiles, residuals, SRF, dual-y temporal). */
export function lineChart(series: Series[], options: LineChartOptions = {}): string {
  const { primary, secondary } = normalizeSeriesList(series, options.secondarySeries);
  const allSeries = [...primary, ...secondary];
  const width = options.width ?? 900;
  const height = options.height ?? 320;
  const hasRight = secondary.length > 0;
  const showSvgLegend = allSeries.length > 0 && allSeries.length <= 7;
  const pad = computePad(hasRight, showSvgLegend);

  const allPoints = allSeries.flatMap((item) => item.points).filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y));
  if (allPoints.length === 0) {
    return `<div class="chart-empty">${fa.chart.noData}</div>`;
  }

  const xs = allPoints.map((p) => p.x);
  let xMin = options.xDomain?.[0] ?? Math.min(...xs);
  let xMax = options.xDomain?.[1] ?? Math.max(...xs);
  if (xMin === xMax) {
    xMin -= 1;
    xMax += 1;
  }

  const logYRequested = Boolean(options.logY);
  const primaryStats = computeDomain(primary.length > 0 ? primary : allSeries, options.yDomain, {
    logY: logYRequested,
    band: options.band,
    horizontalLine: options.horizontalLine,
    includeZeroForFill: true,
  });
  const effectiveLogY =
    logYRequested && primaryStats.domain[0] > 0 && primaryStats.domain[1] > primaryStats.domain[0];
  const [yMin, yMax] = primaryStats.domain;

  const secondaryStats = hasRight
    ? computeDomain(secondary, options.y2Domain, { logY: false, includeZeroForFill: false })
    : null;

  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;

  const sx = (x: number) => pad.left + ((x - xMin) / (xMax - xMin || 1)) * innerW;
  const sy = (y: number): number => {
    if (effectiveLogY) {
      const lMin = Math.log10(yMin);
      const lMax = Math.log10(yMax);
      return pad.top + (1 - (Math.log10(Math.max(y, 1e-30)) - lMin) / (lMax - lMin || 1)) * innerH;
    }
    return pad.top + (1 - (y - yMin) / (yMax - yMin || 1)) * innerH;
  };
  const sy2 = (y: number): number => {
    if (!secondaryStats) return sy(y);
    const [a, b] = secondaryStats.domain;
    return pad.top + (1 - (y - a) / (b - a || 1)) * innerH;
  };

  const clipId = nextClipId("bs-line");
  const parts: string[] = [];

  parts.push(
    `<defs><clipPath id="${clipId}"><rect x="${pad.left}" y="${pad.top}" width="${innerW}" height="${innerH}"/></clipPath></defs>`,
  );

  // Grid + primary Y ticks
  const yTickList = effectiveLogY ? logTicks(yMin, yMax) : niceTicks(yMin, yMax, 4);
  for (const t of yTickList) {
    const y = sy(t);
    if (y < pad.top - 1 || y > pad.top + innerH + 1) continue;
    parts.push(
      `<line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${width - pad.right}" y2="${y.toFixed(1)}" class="grid-line"/>`,
      `<text x="${pad.left - 8}" y="${(y + 3.5).toFixed(1)}" class="axis-label" text-anchor="end">${nice(t)}</text>`,
    );
  }

  // Secondary Y ticks
  if (hasRight && secondaryStats) {
    const y2TickList = niceTicks(secondaryStats.domain[0], secondaryStats.domain[1], 4);
    for (const t of y2TickList) {
      const y = sy2(t);
      if (y < pad.top - 1 || y > pad.top + innerH + 1) continue;
      parts.push(
        `<text x="${width - pad.right + 8}" y="${(y + 3.5).toFixed(1)}" class="axis-label-y2" text-anchor="start">${nice(t)}</text>`,
      );
    }
  }

  // X ticks
  for (const t of niceTicks(xMin, xMax, 6)) {
    const x = sx(t);
    if (x < pad.left - 1 || x > width - pad.right + 1) continue;
    parts.push(
      `<line x1="${x.toFixed(1)}" y1="${pad.top + innerH}" x2="${x.toFixed(1)}" y2="${pad.top + innerH + 4}" class="axis-line"/>`,
      `<text x="${x.toFixed(1)}" y="${height - pad.bottom + 18}" class="axis-label" text-anchor="middle">${nice(t)}</text>`,
    );
  }

  // Axes frame
  parts.push(
    `<line x1="${pad.left}" y1="${pad.top}" x2="${pad.left}" y2="${pad.top + innerH}" class="axis-line"/>`,
    `<line x1="${pad.left}" y1="${pad.top + innerH}" x2="${width - pad.right}" y2="${pad.top + innerH}" class="axis-line"/>`,
  );
  if (hasRight) {
    parts.push(
      `<line x1="${width - pad.right}" y1="${pad.top}" x2="${width - pad.right}" y2="${pad.top + innerH}" class="axis-line"/>`,
    );
  }

  // Clipped plot data group
  const clipped: string[] = [];

  if (options.band) {
    const y1 = sy(options.band[1]);
    const y2 = sy(options.band[0]);
    clipped.push(
      `<rect x="${pad.left}" y="${Math.min(y1, y2).toFixed(1)}" width="${innerW}" height="${Math.max(1, Math.abs(y2 - y1)).toFixed(1)}" class="band-rect"/>`,
    );
  }

  if (options.horizontalLine !== undefined) {
    if (!effectiveLogY || options.horizontalLine > 0) {
      const y = sy(options.horizontalLine);
      clipped.push(
        `<line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${width - pad.right}" y2="${y.toFixed(1)}" class="zero-line"/>`,
      );
    }
  }

  if (options.verticalMarkers) {
    for (const marker of options.verticalMarkers) {
      const mx = sx(marker.x);
      const color = marker.color ?? "#7cc4ff";
      clipped.push(
        `<line x1="${mx.toFixed(1)}" y1="${pad.top}" x2="${mx.toFixed(1)}" y2="${pad.top + innerH}" class="vertical-marker-line" stroke="${color}"${
          marker.dashed === false ? ' stroke-dasharray="none"' : ""
        }/>`,
      );
      if (marker.label) {
        clipped.push(
          `<text x="${(mx + 4).toFixed(1)}" y="${pad.top + 13}" class="vertical-marker-label" fill="${color}">${esc(marker.label)}</text>`,
        );
      }
    }
  }

  // Envelopes & area fills first so lines stay crisp on top
  allSeries.forEach((item, index) => {
    const color = item.color ?? PALETTE[index % PALETTE.length];
    const yScale = item.yAxis === "right" ? sy2 : sy;
    const isLog = item.yAxis !== "right" && effectiveLogY;

    if (item.envelope && item.envelope.upper.length > 1 && item.envelope.lower.length > 1) {
      const upperPts = item.envelope.upper.filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y) && (!isLog || p.y > 0));
      const lowerPts = [...item.envelope.lower]
        .reverse()
        .filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y) && (!isLog || p.y > 0));
      if (upperPts.length > 1 && lowerPts.length > 1) {
        const envPath =
          upperPts.map((p, i) => `${i === 0 ? "M" : "L"}${sx(p.x).toFixed(2)},${yScale(p.y).toFixed(2)}`).join(" ") +
          " " +
          lowerPts.map((p) => `L${sx(p.x).toFixed(2)},${yScale(p.y).toFixed(2)}`).join(" ") +
          " Z";
        clipped.push(`<path d="${envPath}" fill="${color}" fill-opacity="${item.fillOpacity ?? 0.18}" stroke="none"/>`);
      }
    }

    if (item.fill) {
      const pts = item.points.filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y) && (!isLog || p.y > 0));
      if (pts.length > 1) {
        const baseVal = isLog ? yMin : Math.max(yMin, 0);
        const baseY = yScale(baseVal);
        const areaPath =
          `M${sx(pts[0].x).toFixed(2)},${baseY.toFixed(2)} ` +
          pts.map((p) => `L${sx(p.x).toFixed(2)},${yScale(p.y).toFixed(2)}`).join(" ") +
          ` L${sx(pts[pts.length - 1].x).toFixed(2)},${baseY.toFixed(2)} Z`;
        clipped.push(`<path d="${areaPath}" fill="${color}" fill-opacity="${item.fillOpacity ?? 0.22}" stroke="none"/>`);
      }
    }
  });

  // Lines & markers
  allSeries.forEach((item, index) => {
    const color = item.color ?? PALETTE[index % PALETTE.length];
    const yScale = item.yAxis === "right" ? sy2 : sy;
    const isLog = item.yAxis !== "right" && effectiveLogY;
    const mode = item.mode ?? "line";
    const strokeW = item.strokeWidth ?? 2;
    const radius = item.markerRadius ?? 3.6;

    const validPts = item.points.filter(
      (p) => Number.isFinite(p.x) && Number.isFinite(p.y) && (!isLog || p.y > 0),
    );
    if (validPts.length === 0) return;

    if (mode === "line" || mode === "line+markers") {
      const path = validPts
        .map((p, i) => `${i === 0 ? "M" : "L"}${sx(p.x).toFixed(2)},${yScale(p.y).toFixed(2)}`)
        .join(" ");
      clipped.push(
        `<path d="${path}" fill="none" stroke="${color}" stroke-width="${strokeW}" stroke-linejoin="round" stroke-linecap="round"${
          item.dashed ? ' stroke-dasharray="6 4"' : ""
        }/>`,
      );
    }
    if (mode === "markers" || mode === "line+markers") {
      for (const p of validPts) {
        clipped.push(
          `<circle cx="${sx(p.x).toFixed(2)}" cy="${yScale(p.y).toFixed(2)}" r="${radius}" fill="${color}" stroke="#08140e" stroke-width="0.9"/>`,
        );
      }
    }
  });

  parts.push(`<g clip-path="url(#${clipId})">${clipped.join("")}</g>`);

  if (showSvgLegend) {
    parts.push(renderLegendSvg(allSeries, pad.left, width - pad.right));
  }

  if (options.xLabel) {
    parts.push(
      `<text x="${(pad.left + innerW / 2).toFixed(1)}" y="${height - 8}" class="axis-title" text-anchor="middle">${esc(
        options.xLabel,
      )}</text>`,
    );
  }
  if (options.yLabel) {
    const cy = pad.top + innerH / 2;
    parts.push(
      `<text x="16" y="${cy.toFixed(1)}" class="axis-title" text-anchor="middle" transform="rotate(-90 16 ${cy.toFixed(
        1,
      )})">${esc(options.yLabel)}</text>`,
    );
  }
  if (hasRight && options.y2Label) {
    const cy = pad.top + innerH / 2;
    const rx = width - 14;
    parts.push(
      `<text x="${rx}" y="${cy.toFixed(1)}" class="axis-title-y2" text-anchor="middle" transform="rotate(90 ${rx} ${cy.toFixed(
        1,
      )})">${esc(options.y2Label)}</text>`,
    );
  }

  return `<svg viewBox="0 0 ${width} ${height}" role="img" class="chart" data-has-right="${
    hasRight ? "1" : "0"
  }" data-log-y="${effectiveLogY ? "1" : "0"}">${parts.join("")}</svg>`;
}

/** Horizontal bar chart for sensitivities with optional diverging centering and tooltip metadata. */
export function barChart(
  items: BarChartItem[],
  unit = "",
  options: BarChartOptions = {},
): string {
  if (items.length === 0) return `<div class="chart-empty">${fa.chart.noData}</div>`;
  const width = options.width ?? 900;
  const rowH = options.rowHeight ?? 32;
  const height = items.length * rowH + 28;
  const labelW = 126;
  const valuePad = 88;
  const plotW = Math.max(120, width - labelW - valuePad);
  const hasNegative = items.some((item) => item.value < 0);
  const centered = options.centered ?? hasNegative;
  const maxAbs = Math.max(...items.map((item) => Math.abs(item.value)), 1e-12);
  const zeroX = centered ? labelW + plotW / 2 : labelW;
  const parts: string[] = [];

  if (centered) {
    parts.push(
      `<line x1="${zeroX.toFixed(1)}" y1="6" x2="${zeroX.toFixed(1)}" y2="${height - 10}" class="bar-zero-line"/>`,
    );
  }

  items.forEach((item, index) => {
    const y = index * rowH + 10;
    const frac = Math.abs(item.value) / maxAbs;
    const barW = Math.max(1.5, frac * (centered ? plotW / 2 : plotW));
    const barX = centered && item.value < 0 ? zeroX - barW : zeroX;
    const defaultColor =
      item.color ?? (item.highlight ? "#f3c879" : item.value < 0 ? "#ff8b79" : "#39d98a");
    const textX =
      centered && item.value < 0 ? Math.max(labelW + 4, barX - 6) : barX + barW + 8;
    const anchor = centered && item.value < 0 ? "end" : "start";
    const valStr = `${nice(item.value)}${unit}`;
    parts.push(
      `<text x="${labelW - 10}" y="${y + 15}" class="axis-label" text-anchor="end">${esc(item.label)}</text>`,
      `<rect class="bar-rect" x="${barX.toFixed(1)}" y="${y + 3}" width="${barW.toFixed(1)}" height="17" rx="4" fill="${defaultColor}" data-label="${esc(item.label)}" data-value="${item.value}" data-unit="${esc(unit)}"><title>${esc(item.label)}: ${esc(valStr)}</title></rect>`,
      `<text x="${textX.toFixed(1)}" y="${y + 16}" class="bar-value" text-anchor="${anchor}">${esc(valStr)}</text>`,
    );
  });
  return `<svg viewBox="0 0 ${width} ${height}" role="img" class="chart bar-chart">${parts.join("")}</svg>`;
}

/** Attach dynamic hover tooltips to any container holding a `barChart()`. */
export function attachBarTooltip(container: HTMLElement): () => void {
  const tooltip = ensureFloatingTooltip(container);
  const onMove = (event: PointerEvent): void => {
    const target = event.target as Element | null;
    const rect = target?.closest<SVGRectElement>("rect.bar-rect");
    if (!rect) {
      tooltip.hidden = true;
      return;
    }
    const label = rect.dataset.label ?? "";
    const value = Number(rect.dataset.value);
    const unit = rect.dataset.unit ?? "";
    tooltip.innerHTML = `<div class="tip-x">${esc(label)}</div><div class="tip-row"><span class="tip-dot" style="background:${
      rect.getAttribute("fill") ?? "#39d98a"
    }"></span><b>${nice(value)}${esc(unit)}</b></div>`;
    positionTooltip(container, tooltip, event.clientX, event.clientY);
  };
  const onLeave = (): void => {
    tooltip.hidden = true;
  };
  container.addEventListener("pointermove", onMove);
  container.addEventListener("pointerleave", onLeave);
  return () => {
    container.removeEventListener("pointermove", onMove);
    container.removeEventListener("pointerleave", onLeave);
  };
}

/** Diverging correlation heatmap (negative → orange, 0 → dark slate, positive → emerald)
 * with WCAG-readable contrast labels and hover metadata. */
export function heatmap(
  labels: string[],
  matrix: (number | null)[][],
  options: HeatmapOptions = {},
): string {
  if (labels.length === 0) return `<div class="chart-empty">${fa.chart.noData}</div>`;
  const cell = options.cellSize ?? Math.max(40, Math.min(62, Math.floor(480 / labels.length)));
  const padLeft = options.padLeft ?? 96;
  const padTop = options.padTop ?? 72;
  const width = padLeft + labels.length * cell + 24;
  const height = padTop + labels.length * cell + 28;
  const parts: string[] = [];
  const diverging = options.diverging ?? true;

  labels.forEach((label, i) => {
    const cy = padTop + i * cell + cell / 2 + 4;
    const cx = padLeft + i * cell + cell / 2;
    parts.push(
      `<text x="${padLeft - 9}" y="${cy.toFixed(1)}" class="axis-label" text-anchor="end">${esc(label)}</text>`,
      `<text x="${cx.toFixed(1)}" y="${padTop - 12}" class="axis-label" text-anchor="end" transform="rotate(-32 ${cx.toFixed(1)} ${padTop - 12})">${esc(label)}</text>`,
    );
  });

  labels.forEach((rowLabel, row) => {
    labels.forEach((colLabel, col) => {
      const value = matrix[row]?.[col] ?? null;
      const x = padLeft + col * cell;
      const y = padTop + row * cell;
      let fill = "#12241b";
      let text = "—";
      let inkClass = "light-ink";
      if (value !== null && Number.isFinite(value)) {
        const mag = Math.min(1, Math.abs(value));
        if (diverging) {
          if (value >= 0) {
            const lightness = Math.round(16 + mag * 46);
            fill = `hsl(152 ${Math.round(28 + mag * 44)}% ${lightness}%)`;
            inkClass = lightness >= 46 ? "dark-ink" : "light-ink";
          } else {
            const lightness = Math.round(16 + mag * 48);
            fill = `hsl(20 ${Math.round(30 + mag * 50)}% ${lightness}%)`;
            inkClass = lightness >= 46 ? "dark-ink" : "light-ink";
          }
          if (row === col) {
            fill = "hsl(152 55% 44%)";
            inkClass = "dark-ink";
          }
        } else {
          const lo = options.min ?? 0;
          const hi = options.max ?? 1;
          const norm = Math.max(0, Math.min(1, (value - lo) / (hi - lo || 1)));
          const lightness = Math.round(14 + norm * 52);
          fill = `hsl(152 ${Math.round(30 + norm * 42)}% ${lightness}%)`;
          inkClass = lightness >= 46 ? "dark-ink" : "light-ink";
        }
        text = value.toFixed(2);
      }
      const title = `${rowLabel} × ${colLabel}: ${value !== null && Number.isFinite(value) ? value.toFixed(4) : "—"}`;
      parts.push(
        `<rect class="hm-cell" x="${x}" y="${y}" width="${cell - 3}" height="${cell - 3}" rx="6" fill="${fill}" data-row="${row}" data-col="${col}" data-row-label="${esc(rowLabel)}" data-col-label="${esc(colLabel)}" data-val="${value ?? ""}"><title>${esc(title)}</title></rect>`,
        `<text x="${(x + (cell - 3) / 2).toFixed(1)}" y="${(y + (cell - 3) / 2 + 4).toFixed(1)}" class="cell-label ${inkClass}" text-anchor="middle" pointer-events="none">${text}</text>`,
      );
    });
  });

  return `<svg viewBox="0 0 ${width} ${height}" role="img" class="chart heatmap">${parts.join("")}</svg>`;
}

/** Attach interactive crosshair + tooltip to any container holding a `heatmap()`. */
export function attachHeatmapTooltip(container: HTMLElement): () => void {
  const tooltip = ensureFloatingTooltip(container);
  let active: SVGRectElement | null = null;
  const onMove = (event: PointerEvent): void => {
    const target = event.target as Element | null;
    const cell = target?.closest<SVGRectElement>("rect.hm-cell");
    if (active && active !== cell) active.classList.remove("hm-active");
    if (!cell) {
      active = null;
      tooltip.hidden = true;
      return;
    }
    active = cell;
    cell.classList.add("hm-active");
    const rLabel = cell.dataset.rowLabel ?? "";
    const cLabel = cell.dataset.colLabel ?? "";
    const raw = cell.dataset.val ?? "";
    const val = raw !== "" ? Number(raw) : NaN;
    tooltip.innerHTML = `<div class="tip-x">${esc(rLabel)} × ${esc(cLabel)}</div><div class="tip-row"><span class="tip-dot" style="background:${
      cell.getAttribute("fill") ?? "#39d98a"
    }"></span><b>${Number.isFinite(val) ? val.toFixed(4) : "—"}</b></div>`;
    positionTooltip(container, tooltip, event.clientX, event.clientY);
  };
  const onLeave = (): void => {
    if (active) active.classList.remove("hm-active");
    active = null;
    tooltip.hidden = true;
  };
  container.addEventListener("pointermove", onMove);
  container.addEventListener("pointerleave", onLeave);
  return () => {
    if (active) active.classList.remove("hm-active");
    container.removeEventListener("pointermove", onMove);
    container.removeEventListener("pointerleave", onLeave);
  };
}

/** Reusable scatter chart (supports 1:1 identity line and log-log equifinality decoupling). */
export function scatterChart(
  seriesList: ScatterSeries[],
  options: ScatterChartOptions = {},
): string {
  const width = options.width ?? 640;
  const height = options.height ?? 320;
  const logX = Boolean(options.logX);
  const logY = Boolean(options.logY);
  const validAll = seriesList.flatMap((s) =>
    s.points.filter(
      (p) =>
        Number.isFinite(p.x) &&
        Number.isFinite(p.y) &&
        (!logX || p.x > 0) &&
        (!logY || p.y > 0),
    ),
  );
  if (validAll.length === 0) {
    return `<div class="chart-empty">${esc(options.emptyText ?? fa.chart.noData)}</div>`;
  }

  const pad = { top: seriesList.length > 1 ? 28 : 18, right: 22, bottom: 46, left: 68 };
  const xs = validAll.map((p) => p.x);
  const ys = validAll.map((p) => p.y);

  let xMin = options.xDomain?.[0] ?? Math.min(...xs);
  let xMax = options.xDomain?.[1] ?? Math.max(...xs);
  let yMin = options.yDomain?.[0] ?? Math.min(...ys);
  let yMax = options.yDomain?.[1] ?? Math.max(...ys);

  if (options.identityLine && !options.xDomain && !options.yDomain) {
    const lo = Math.min(xMin, yMin);
    const hi = Math.max(xMax, yMax);
    xMin = lo;
    xMax = hi;
    yMin = lo;
    yMax = hi;
  }

  if (logX) {
    xMin = Math.max(xMin, 1e-12) * 0.8;
    xMax = Math.max(xMax, xMin * 2) * 1.2;
  } else if (xMin === xMax) {
    xMin -= 0.1;
    xMax += 0.1;
  } else {
    const mx = (xMax - xMin) * 0.06;
    xMin -= mx;
    xMax += mx;
  }
  if (logY) {
    yMin = Math.max(yMin, 1e-12) * 0.8;
    yMax = Math.max(yMax, yMin * 2) * 1.2;
  } else if (yMin === yMax) {
    yMin -= 0.1;
    yMax += 0.1;
  } else {
    const my = (yMax - yMin) * 0.06;
    yMin -= my;
    yMax += my;
  }

  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;

  const sx = (x: number) => {
    if (logX) {
      const a = Math.log10(xMin);
      const b = Math.log10(xMax);
      return pad.left + ((Math.log10(Math.max(x, 1e-30)) - a) / (b - a || 1)) * innerW;
    }
    return pad.left + ((x - xMin) / (xMax - xMin || 1)) * innerW;
  };
  const sy = (y: number) => {
    if (logY) {
      const a = Math.log10(yMin);
      const b = Math.log10(yMax);
      return pad.top + (1 - (Math.log10(Math.max(y, 1e-30)) - a) / (b - a || 1)) * innerH;
    }
    return pad.top + (1 - (y - yMin) / (yMax - yMin || 1)) * innerH;
  };

  const clipId = nextClipId("bs-scat");
  const parts: string[] = [
    `<defs><clipPath id="${clipId}"><rect x="${pad.left}" y="${pad.top}" width="${innerW}" height="${innerH}"/></clipPath></defs>`,
  ];

  const xTickList = logX ? logTicks(xMin, xMax) : niceTicks(xMin, xMax, 5);
  const yTickList = logY ? logTicks(yMin, yMax) : niceTicks(yMin, yMax, 5);
  for (const t of yTickList) {
    const y = sy(t);
    parts.push(
      `<line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${width - pad.right}" y2="${y.toFixed(1)}" class="grid-line"/>`,
      `<text x="${pad.left - 8}" y="${(y + 3.5).toFixed(1)}" class="axis-label" text-anchor="end">${nice(t)}</text>`,
    );
  }
  for (const t of xTickList) {
    const x = sx(t);
    parts.push(
      `<line x1="${x.toFixed(1)}" y1="${pad.top}" x2="${x.toFixed(1)}" y2="${pad.top + innerH}" class="grid-line"/>`,
      `<text x="${x.toFixed(1)}" y="${height - pad.bottom + 18}" class="axis-label" text-anchor="middle">${nice(t)}</text>`,
    );
  }

  parts.push(
    `<line x1="${pad.left}" y1="${pad.top}" x2="${pad.left}" y2="${pad.top + innerH}" class="axis-line"/>`,
    `<line x1="${pad.left}" y1="${pad.top + innerH}" x2="${width - pad.right}" y2="${pad.top + innerH}" class="axis-line"/>`,
  );

  const clipped: string[] = [];
  if (options.identityLine) {
    const dLo = Math.max(xMin, yMin);
    const dHi = Math.min(xMax, yMax);
    if (dHi > dLo) {
      clipped.push(
        `<line x1="${sx(dLo).toFixed(1)}" y1="${sy(dLo).toFixed(1)}" x2="${sx(dHi).toFixed(1)}" y2="${sy(dHi).toFixed(1)}" class="zero-line"/>`,
      );
    }
  }

  seriesList.forEach((s, si) => {
    const color = s.color ?? PALETTE[si % PALETTE.length];
    const r = s.markerRadius ?? 4.5;
    for (const p of s.points) {
      if (!Number.isFinite(p.x) || !Number.isFinite(p.y)) continue;
      if ((logX && p.x <= 0) || (logY && p.y <= 0)) continue;
      const dotColor = p.color ?? color;
      const title = `${p.label ? `${p.label}: ` : ""}(${nice(p.x)}${options.xUnit ?? ""}, ${nice(p.y)}${options.yUnit ?? ""})${
        p.meta ? ` · ${p.meta}` : ""
      }`;
      clipped.push(
        `<circle class="scatter-dot" cx="${sx(p.x).toFixed(2)}" cy="${sy(p.y).toFixed(2)}" r="${r}" fill="${dotColor}" fill-opacity="0.86" stroke="#06120c" stroke-width="0.9" data-label="${esc(p.label ?? s.label)}" data-x="${p.x}" data-y="${p.y}" data-xunit="${esc(options.xUnit ?? "")}" data-yunit="${esc(options.yUnit ?? "")}" data-meta="${esc(p.meta ?? "")}"><title>${esc(title)}</title></circle>`,
      );
    }
  });
  parts.push(`<g clip-path="url(#${clipId})">${clipped.join("")}</g>`);

  if (seriesList.length > 1) {
    parts.push(
      renderLegendSvg(
        seriesList.map((s) => ({ label: s.label, points: [], color: s.color, mode: "markers" })),
        pad.left,
        width - pad.right,
      ),
    );
  }
  if (options.xLabel) {
    parts.push(
      `<text x="${(pad.left + innerW / 2).toFixed(1)}" y="${height - 8}" class="axis-title" text-anchor="middle">${esc(options.xLabel)}</text>`,
    );
  }
  if (options.yLabel) {
    const cy = pad.top + innerH / 2;
    parts.push(
      `<text x="16" y="${cy.toFixed(1)}" class="axis-title" text-anchor="middle" transform="rotate(-90 16 ${cy.toFixed(1)})">${esc(options.yLabel)}</text>`,
    );
  }
  return `<svg viewBox="0 0 ${width} ${height}" role="img" class="chart scatter-chart">${parts.join("")}</svg>`;
}

/** Attach hover tooltip to any container holding a `scatterChart()`. */
export function attachScatterTooltip(container: HTMLElement): () => void {
  const tooltip = ensureFloatingTooltip(container);
  const onMove = (event: PointerEvent): void => {
    const dot = (event.target as Element | null)?.closest<SVGCircleElement>("circle.scatter-dot");
    if (!dot) {
      tooltip.hidden = true;
      return;
    }
    const label = dot.dataset.label ?? "";
    const x = Number(dot.dataset.x);
    const y = Number(dot.dataset.y);
    const xu = dot.dataset.xunit ?? "";
    const yu = dot.dataset.yunit ?? "";
    const meta = dot.dataset.meta ?? "";
    tooltip.innerHTML = `<div class="tip-x">${esc(label)}</div><div class="tip-row"><span>X:</span><b>${nice(x)}${esc(xu)}</b></div><div class="tip-row"><span>Y:</span><b>${nice(y)}${esc(yu)}</b></div>${
      meta ? `<div class="tip-meta">${esc(meta)}</div>` : ""
    }`;
    positionTooltip(container, tooltip, event.clientX, event.clientY);
  };
  const onLeave = (): void => {
    tooltip.hidden = true;
  };
  container.addEventListener("pointermove", onMove);
  container.addEventListener("pointerleave", onLeave);
  return () => {
    container.removeEventListener("pointermove", onMove);
    container.removeEventListener("pointerleave", onLeave);
  };
}

/** Histogram chart for raster pixel distributions (edges.length = counts.length + 1). */
export function histogramChart(
  data: HistogramData,
  options: HistogramChartOptions = {},
): string {
  const { edges, counts } = data;
  if (!counts.length || edges.length < counts.length + 1) {
    return `<div class="chart-empty">${esc(options.emptyText ?? fa.chart.noData)}</div>`;
  }
  const width = options.width ?? 640;
  const height = options.height ?? 240;
  const pad = { top: 20, right: 20, bottom: 44, left: 58 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;

  const xMin = edges[0];
  const xMax = edges[counts.length];
  const yMax = Math.max(...counts, 1);
  const color = options.color ?? "#39d98a";

  const sx = (x: number) => pad.left + ((x - xMin) / (xMax - xMin || 1)) * innerW;
  const sy = (c: number) => pad.top + (1 - c / yMax) * innerH;

  const parts: string[] = [];
  for (const t of niceTicks(0, yMax, 4)) {
    const y = sy(t);
    parts.push(
      `<line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${width - pad.right}" y2="${y.toFixed(1)}" class="grid-line"/>`,
      `<text x="${pad.left - 8}" y="${(y + 3.5).toFixed(1)}" class="axis-label" text-anchor="end">${nice(t)}</text>`,
    );
  }
  for (const t of niceTicks(xMin, xMax, 5)) {
    const x = sx(t);
    parts.push(
      `<text x="${x.toFixed(1)}" y="${height - pad.bottom + 18}" class="axis-label" text-anchor="middle">${nice(t)}</text>`,
    );
  }

  for (let i = 0; i < counts.length; i++) {
    const x0 = sx(edges[i]);
    const x1 = sx(edges[i + 1]);
    const y = sy(counts[i]);
    const w = Math.max(1, x1 - x0 - 1);
    const h = Math.max(0, pad.top + innerH - y);
    const title = `[${nice(edges[i])}, ${nice(edges[i + 1])}${options.unit ? ` ${options.unit}` : ""}] : ${counts[i]}`;
    parts.push(
      `<rect class="hist-bar" x="${x0.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="2" fill="${color}" fill-opacity="0.78"><title>${esc(title)}</title></rect>`,
    );
  }

  const refLines: { val: number | null | undefined; color: string; label: string }[] = [
    { val: options.p2, color: "#7cc4ff", label: "P2" },
    { val: options.mean, color: "#f3c879", label: "μ" },
    { val: options.p98, color: "#7cc4ff", label: "P98" },
  ];
  for (const ref of refLines) {
    if (typeof ref.val !== "number" || !Number.isFinite(ref.val)) continue;
    const x = sx(ref.val);
    if (x < pad.left || x > width - pad.right) continue;
    parts.push(
      `<line x1="${x.toFixed(1)}" y1="${pad.top}" x2="${x.toFixed(1)}" y2="${pad.top + innerH}" stroke="${ref.color}" stroke-width="1.3" stroke-dasharray="4 3"/>`,
      `<text x="${(x + 3).toFixed(1)}" y="${pad.top + 11}" class="vertical-marker-label" fill="${ref.color}">${ref.label}</text>`,
    );
  }

  parts.push(
    `<line x1="${pad.left}" y1="${pad.top + innerH}" x2="${width - pad.right}" y2="${pad.top + innerH}" class="axis-line"/>`,
    `<line x1="${pad.left}" y1="${pad.top}" x2="${pad.left}" y2="${pad.top + innerH}" class="axis-line"/>`,
  );

  if (options.xLabel) {
    parts.push(
      `<text x="${(pad.left + innerW / 2).toFixed(1)}" y="${height - 8}" class="axis-title" text-anchor="middle">${esc(options.xLabel)}</text>`,
    );
  }
  if (options.yLabel) {
    const cy = pad.top + innerH / 2;
    parts.push(
      `<text x="15" y="${cy.toFixed(1)}" class="axis-title" text-anchor="middle" transform="rotate(-90 15 ${cy.toFixed(1)})">${esc(options.yLabel)}</text>`,
    );
  }
  return `<svg viewBox="0 0 ${width} ${height}" role="img" class="chart histogram-chart">${parts.join("")}</svg>`;
}

/* ===================== Tooltip & Export Helpers ===================== */

function ensureFloatingTooltip(container: HTMLElement): HTMLElement {
  container.classList.add("interactive-svg-box");
  let tip = container.querySelector<HTMLElement>(":scope > .chart-tooltip");
  if (!tip) {
    tip = document.createElement("div");
    tip.className = "chart-tooltip";
    tip.hidden = true;
    container.appendChild(tip);
  }
  return tip;
}

function positionTooltip(
  container: HTMLElement,
  tooltip: HTMLElement,
  clientX: number,
  clientY: number,
): void {
  tooltip.hidden = false;
  const rect = container.getBoundingClientRect();
  let left = clientX - rect.left + 12;
  let top = clientY - rect.top + 12;
  if (left + 185 > rect.width) left = clientX - rect.left - 185;
  if (top + 80 > rect.height) top = clientY - rect.top - 80;
  tooltip.style.left = `${Math.max(4, left)}px`;
  tooltip.style.top = `${Math.max(4, top)}px`;
}

const STANDALONE_SVG_CSS = `
  text { font-family: Vazirmatn, system-ui, -apple-system, sans-serif; }
  .grid-line { stroke: #203a2b; stroke-width: 1; stroke-dasharray: 3 5; }
  .axis-line { stroke: #2c4f3d; stroke-width: 1.1; }
  .axis-label { fill: #8aa898; font-size: 11px; }
  .axis-label-y2 { fill: #7cc4ff; font-size: 10.5px; }
  .axis-title { fill: #8aa898; font-size: 11px; }
  .axis-title-y2 { fill: #7cc4ff; font-size: 10.5px; }
  .legend-label { fill: #c6ded0; font-size: 11px; direction: ltr; }
  .zero-line { stroke: #f3c879; stroke-width: 1.2; stroke-dasharray: 6 4; }
  .band-rect { fill: rgba(57, 217, 138, 0.14); }
  .vertical-marker-line { stroke-width: 1.25; stroke-dasharray: 5 4; opacity: 0.85; }
  .vertical-marker-label { font-size: 10px; font-weight: 600; }
`;

function serializeStandaloneSvg(svg: SVGSVGElement, width: number, height: number): string {
  const clone = svg.cloneNode(true) as SVGSVGElement;
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  clone.setAttribute("width", String(width));
  clone.setAttribute("height", String(height));
  clone.querySelectorAll(".crosshair, .brush-rect").forEach((el) => el.remove());

  const bg = document.createElementNS("http://www.w3.org/2000/svg", "rect");
  bg.setAttribute("x", "0");
  bg.setAttribute("y", "0");
  bg.setAttribute("width", String(width));
  bg.setAttribute("height", String(height));
  bg.setAttribute("fill", "#0a1711");
  clone.insertBefore(bg, clone.firstChild);

  const styleEl = document.createElementNS("http://www.w3.org/2000/svg", "style");
  styleEl.textContent = STANDALONE_SVG_CSS;
  clone.insertBefore(styleEl, bg.nextSibling);

  return new XMLSerializer().serializeToString(clone);
}

function triggerDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function exportSvgFile(svg: SVGSVGElement, width: number, height: number, name: string): void {
  const markup = serializeStandaloneSvg(svg, width, height);
  triggerDownload(new Blob([markup], { type: "image/svg+xml;charset=utf-8" }), `${name}.svg`);
}

function exportPngFile(svg: SVGSVGElement, width: number, height: number, name: string): void {
  const markup = serializeStandaloneSvg(svg, width, height);
  const svgBlob = new Blob([markup], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(svgBlob);
  const img = new Image();
  img.onload = () => {
    const scale = 2;
    const canvas = document.createElement("canvas");
    canvas.width = width * scale;
    canvas.height = height * scale;
    const ctx = canvas.getContext("2d");
    if (ctx) {
      ctx.fillStyle = "#0a1711";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      canvas.toBlob((pngBlob) => {
        if (pngBlob) triggerDownload(pngBlob, `${name}.png`);
        URL.revokeObjectURL(url);
      }, "image/png");
    } else {
      URL.revokeObjectURL(url);
    }
  };
  img.onerror = () => {
    URL.revokeObjectURL(url);
  };
  img.src = url;
}

/* ===================== InteractiveLineChart ===================== */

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

function nearestPoint(points: { x: number; y: number }[], x: number): { x: number; y: number } | null {
  if (points.length === 0) return null;
  let best = points[0];
  let bestDist = Math.abs(points[0].x - x);
  for (let i = 1; i < points.length; i++) {
    const d = Math.abs(points[i].x - x);
    if (d < bestDist) {
      best = points[i];
      bestDist = d;
    }
  }
  return best;
}

function buildToolbarHtml(options: LineChartOptions): string {
  const showBrush = options.showBrushToggle !== false;
  const showLog = options.showLogToggle !== false;
  const showTable = options.showTableToggle !== false;
  const showExport = options.showExport !== false;

  return `<div class="chart-tools" role="toolbar" aria-label="ابزارهای نمودار">
    <button type="button" class="chart-tool" data-tool="zoom-in" title="${fa.chart.zoomIn}" aria-label="${fa.chart.zoomIn}">＋</button>
    <button type="button" class="chart-tool" data-tool="zoom-out" title="${fa.chart.zoomOut}" aria-label="${fa.chart.zoomOut}">－</button>
    ${
      showBrush
        ? `<button type="button" class="chart-tool" data-tool="brush" title="${fa.chart.boxSelect}" aria-label="${fa.chart.boxSelect}" aria-pressed="false">▢</button>`
        : ""
    }
    <button type="button" class="chart-tool" data-tool="reset" title="${fa.chart.reset}" aria-label="${fa.chart.reset}">⟲</button>
    ${
      showLog || showTable || showExport
        ? `<span class="chart-tool-sep" aria-hidden="true"></span>`
        : ""
    }
    ${
      showLog
        ? `<button type="button" class="chart-tool" data-tool="log-y" title="${fa.chart.logY}" aria-label="${fa.chart.logY}" aria-pressed="${Boolean(options.logY)}">log</button>`
        : ""
    }
    ${
      showTable
        ? `<button type="button" class="chart-tool" data-tool="table" title="${fa.chart.tableView}" aria-label="${fa.chart.tableView}" aria-pressed="false">⊞</button>`
        : ""
    }
    ${
      showExport
        ? `<button type="button" class="chart-tool" data-tool="export-png" title="${fa.chart.exportPng}" aria-label="${fa.chart.exportPng}">PNG</button>
           <button type="button" class="chart-tool" data-tool="export-svg" title="${fa.chart.exportSvg}" aria-label="${fa.chart.exportSvg}">SVG</button>`
        : ""
    }
  </div>`;
}

/** Interactive SVG line chart with clipPath, brush zoom, pan, pinch-zoom,
 * log-y toggle, dual y-axis, accessible table view, PNG/SVG export, and keyboard shortcuts. */
export class InteractiveLineChart {
  private series: Series[] = [];
  private secondarySeries: Series[] = [];
  private emptyText: string | null = null;
  private xDomain: [number, number] | null = null;
  private yDomain: [number, number] | null = null;
  private y2Domain: [number, number] | null = null;
  private fullX: [number, number] = [0, 1];
  private fullY: [number, number] = [0, 1];
  private fullY2: [number, number] = [0, 1];
  private logY: boolean;
  private brushMode = false;
  private tableMode = false;
  private plot: HTMLElement;
  private tableBox: HTMLElement;
  private noteBox: HTMLElement;
  private tooltip: HTMLElement;
  private svg: SVGSVGElement | null = null;
  private crosshair: SVGLineElement | null = null;
  private brushRect: SVGRectElement | null = null;
  private pad = CHART_PAD;
  private drag: {
    kind: "pan" | "brush";
    x: number;
    y: number;
    xd: [number, number];
    yd: [number, number];
    y2d: [number, number];
    startVx: number;
    startVy: number;
  } | null = null;
  private activePointers = new Map<number, { x: number; y: number }>();
  private lastPinchDist: number | null = null;
  private width: number;
  private height: number;
  private onKeyDownBound: (event: KeyboardEvent) => void;

  constructor(
    private box: HTMLElement,
    private options: LineChartOptions = {},
  ) {
    this.width = options.width ?? 900;
    this.height = options.height ?? 320;
    this.logY = Boolean(options.logY);
    this.secondarySeries = options.secondarySeries ?? [];

    box.classList.add("interactive");
    if (!box.hasAttribute("tabindex")) box.setAttribute("tabindex", "0");

    const titleHtml = options.title
      ? `<span class="chart-title">${esc(options.title)}</span>`
      : `<span></span>`;
    const hintHtml =
      options.showHint === false
        ? ""
        : `<div class="chart-hint">${fa.chart.hint}</div>`;

    box.innerHTML = `<div class="chart-head">${titleHtml}${buildToolbarHtml(options)}</div>
      <div class="chart-note" hidden></div>
      <div class="chart-plot"></div>
      <div class="chart-table-wrap" hidden></div>
      ${hintHtml}
      <div class="chart-tooltip" hidden></div>`;

    this.noteBox = box.querySelector<HTMLElement>(".chart-note")!;
    this.plot = box.querySelector<HTMLElement>(".chart-plot")!;
    this.tableBox = box.querySelector<HTMLElement>(".chart-table-wrap")!;
    this.tooltip = box.querySelector<HTMLElement>(".chart-tooltip")!;

    box.querySelectorAll<HTMLButtonElement>(".chart-tool").forEach((button) => {
      button.addEventListener("click", () => {
        const tool = button.dataset.tool;
        if (tool === "reset") this.reset();
        else if (tool === "zoom-in") this.zoomAtCenter(0.7);
        else if (tool === "zoom-out") this.zoomAtCenter(1 / 0.7);
        else if (tool === "brush") this.setBrushMode(!this.brushMode);
        else if (tool === "log-y") this.toggleLogY();
        else if (tool === "table") this.setTableMode(!this.tableMode);
        else if (tool === "export-png" && this.svg) {
          exportPngFile(this.svg, this.width, this.height, this.options.exportFilename ?? "biospectra-chart");
        } else if (tool === "export-svg" && this.svg) {
          exportSvgFile(this.svg, this.width, this.height, this.options.exportFilename ?? "biospectra-chart");
        }
      });
    });

    this.onKeyDownBound = (event: KeyboardEvent) => this.handleKeyDown(event);
    box.addEventListener("keydown", this.onKeyDownBound);

    this.bindPlotEvents();
    this.syncToolButtons();
    this.render();
  }

  /** Optional cleanup when removing the chart from the DOM. */
  destroy(): void {
    this.box.removeEventListener("keydown", this.onKeyDownBound);
  }

  setSeries(series: Series[], emptyText?: string): void {
    this.series = series;
    this.emptyText = emptyText ?? null;
    this.render();
  }

  setSecondarySeries(secondarySeries: Series[]): void {
    this.secondarySeries = secondarySeries;
    this.render();
  }

  setOptions(patch: Partial<LineChartOptions>): void {
    this.options = { ...this.options, ...patch };
    if (patch.secondarySeries !== undefined) this.secondarySeries = patch.secondarySeries;
    if (patch.width !== undefined) this.width = patch.width;
    if (patch.height !== undefined) this.height = patch.height;
    if (patch.logY !== undefined) this.logY = patch.logY;
    this.syncToolButtons();
    this.render();
  }

  reset(): void {
    this.xDomain = null;
    this.yDomain = null;
    this.y2Domain = null;
    this.setBrushMode(false);
    this.render();
  }

  private setBrushMode(on: boolean): void {
    this.brushMode = on;
    this.box.classList.toggle("brush-mode", on);
    this.syncToolButtons();
  }

  private setTableMode(on: boolean): void {
    this.tableMode = on;
    this.tableBox.hidden = !on;
    this.plot.style.display = on ? "none" : "";
    this.syncToolButtons();
    if (on) this.renderTable();
  }

  private toggleLogY(): void {
    this.logY = !this.logY;
    this.yDomain = null;
    this.syncToolButtons();
    this.render();
  }

  private syncToolButtons(): void {
    const brushBtn = this.box.querySelector<HTMLButtonElement>('[data-tool="brush"]');
    if (brushBtn) {
      brushBtn.classList.toggle("active", this.brushMode);
      brushBtn.setAttribute("aria-pressed", String(this.brushMode));
    }
    const logBtn = this.box.querySelector<HTMLButtonElement>('[data-tool="log-y"]');
    if (logBtn) {
      logBtn.classList.toggle("active", this.logY);
      logBtn.setAttribute("aria-pressed", String(this.logY));
    }
    const tableBtn = this.box.querySelector<HTMLButtonElement>('[data-tool="table"]');
    if (tableBtn) {
      tableBtn.classList.toggle("active", this.tableMode);
      tableBtn.setAttribute("aria-pressed", String(this.tableMode));
      tableBtn.title = this.tableMode ? fa.chart.chartView : fa.chart.tableView;
    }
  }

  private handleKeyDown(event: KeyboardEvent): void {
    const tag = (event.target as HTMLElement | null)?.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (event.key === "+" || event.key === "=") {
      event.preventDefault();
      this.zoomAtCenter(0.75);
    } else if (event.key === "-" || event.key === "_") {
      event.preventDefault();
      this.zoomAtCenter(1 / 0.75);
    } else if (event.key === "0" || event.key === "r" || event.key === "R") {
      event.preventDefault();
      this.reset();
    } else if (event.key === "Escape") {
      this.setBrushMode(false);
      this.tooltip.hidden = true;
      if (this.tableMode) this.setTableMode(false);
    } else if (event.key === "b" || event.key === "B") {
      if (this.options.showBrushToggle !== false) {
        event.preventDefault();
        this.setBrushMode(!this.brushMode);
      }
    } else if (event.key === "l" || event.key === "L") {
      if (this.options.showLogToggle !== false) {
        event.preventDefault();
        this.toggleLogY();
      }
    }
  }

  private allNormalized(): { primary: Series[]; secondary: Series[]; all: Series[] } {
    const { primary, secondary } = normalizeSeriesList(this.series, this.secondarySeries);
    return { primary, secondary, all: [...primary, ...secondary] };
  }

  private render(): void {
    const { primary, secondary, all } = this.allNormalized();
    const hasRight = secondary.length > 0;
    this.pad = computePad(hasRight, all.length > 0 && all.length <= 7);

    const allPoints = all.flatMap((s) => s.points).filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y));
    let skippedLogCount = 0;

    if (allPoints.length > 0) {
      const xs = allPoints.map((p) => p.x);
      this.fullX = [Math.min(...xs), Math.max(...xs)];
      const pStats = computeDomain(primary.length ? primary : all, this.options.yDomain, {
        logY: this.logY,
        band: this.options.band,
        horizontalLine: this.options.horizontalLine,
        includeZeroForFill: true,
      });
      this.fullY = pStats.domain;
      skippedLogCount = pStats.skipped;
      if (hasRight) {
        const sStats = computeDomain(secondary, this.options.y2Domain, { logY: false });
        this.fullY2 = sStats.domain;
      }
    } else {
      this.fullX = [0, 1];
      this.fullY = this.options.yDomain ?? (this.logY ? [1e-4, 1] : [0, 1]);
      this.fullY2 = this.options.y2Domain ?? [0, 1];
    }

    if (this.xDomain) this.xDomain = clampDomain(this.xDomain, this.fullX);
    if (this.yDomain && !this.logY) this.yDomain = clampDomain(this.yDomain, this.fullY);
    if (this.y2Domain && hasRight) this.y2Domain = clampDomain(this.y2Domain, this.fullY2);

    if (this.logY && skippedLogCount > 0) {
      this.noteBox.textContent = `${skippedLogCount} مقدار غیرمثبت (≤ 0) در مقیاس لگاریتمی نادیده گرفته شد.`;
      this.noteBox.hidden = false;
    } else {
      this.noteBox.hidden = true;
    }

    const html = lineChart(primary, {
      ...this.options,
      secondarySeries: secondary,
      logY: this.logY,
      xDomain: this.xDomain ?? undefined,
      yDomain: this.yDomain ?? undefined,
      y2Domain: hasRight ? (this.y2Domain ?? undefined) : undefined,
    });
    this.plot.innerHTML =
      allPoints.length === 0 && this.emptyText
        ? `<div class="chart-empty">${esc(this.emptyText)}</div>`
        : html;
    this.svg = this.plot.querySelector<SVGSVGElement>("svg");
    this.crosshair = null;
    this.brushRect = null;
    if (this.svg) this.bindSvg();
    if (this.tableMode) this.renderTable();
    this.tooltip.hidden = true;
  }

  private renderTable(): void {
    const { all } = this.allNormalized();
    const xSet = new Set<number>();
    const maps = all.map((s) => {
      const m = new Map<number, number>();
      for (const p of s.points) {
        if (Number.isFinite(p.x) && Number.isFinite(p.y)) {
          xSet.add(p.x);
          m.set(p.x, p.y);
        }
      }
      return m;
    });
    const xs = [...xSet].sort((a, b) => a - b);
    const xHead = this.options.xLabel ?? "X";
    const headCols = [
      `<th>${esc(xHead)}</th>`,
      ...all.map(
        (s) => `<th>${esc(s.label)}${s.yAxis === "right" ? " (Y2)" : ""}</th>`,
      ),
    ].join("");
    const bodyRows = xs
      .slice(0, 600)
      .map(
        (x) =>
          `<tr><td class="num">${formatTableNum(x)}</td>${maps
            .map((m) => `<td class="num">${formatTableNum(m.get(x))}</td>`)
            .join("")}</tr>`,
      )
      .join("");
    const truncated = xs.length > 600 ? ` (نمایش ۶۰۰ از ${xs.length} ردیف)` : "";
    this.tableBox.innerHTML = `
      <div class="chart-table-bar">
        <span>${xs.length} نقطه داده${truncated}</span>
        <button type="button" class="text-button" data-table-csv>${fa.common.downloadCsv}</button>
      </div>
      <table><thead><tr>${headCols}</tr></thead><tbody>${
        bodyRows || `<tr><td colspan="${all.length + 1}" class="muted">${fa.chart.noData}</td></tr>`
      }</tbody></table>`;
    this.tableBox.querySelector<HTMLButtonElement>("[data-table-csv]")?.addEventListener("click", () => {
      const header = [xHead, ...all.map((s) => s.label)].map(csvCell).join(",");
      const rows = xs.map((x) => [x, ...maps.map((m) => m.get(x) ?? "")].map(csvCell).join(","));
      const blob = new Blob([[header, ...rows].join("\n")], { type: "text/csv;charset=utf-8" });
      triggerDownload(blob, `${this.options.exportFilename ?? "biospectra-chart"}.csv`);
    });
  }

  private currentDomains(): {
    xd: [number, number];
    yd: [number, number];
    y2d: [number, number];
  } {
    return {
      xd: this.xDomain ?? [this.fullX[0], this.fullX[1]],
      yd: this.yDomain ?? [this.fullY[0], this.fullY[1]],
      y2d: this.y2Domain ?? [this.fullY2[0], this.fullY2[1]],
    };
  }

  private toViewBox(clientX: number, clientY: number): { vx: number; vy: number } | null {
    if (!this.svg) return null;
    const rect = this.svg.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return null;
    return {
      vx: ((clientX - rect.left) / rect.width) * this.width,
      vy: ((clientY - rect.top) / rect.height) * this.height,
    };
  }

  private vxToX(vx: number, xd: [number, number]): number {
    const innerW = this.width - this.pad.left - this.pad.right;
    return xd[0] + ((vx - this.pad.left) / (innerW || 1)) * (xd[1] - xd[0]);
  }

  private vyToY(vy: number, yd: [number, number]): number {
    const innerH = this.height - this.pad.top - this.pad.bottom;
    const frac = 1 - (vy - this.pad.top) / (innerH || 1);
    if (this.logY && yd[0] > 0 && yd[1] > yd[0]) {
      const lMin = Math.log10(yd[0]);
      const lMax = Math.log10(yd[1]);
      return Math.pow(10, lMin + frac * (lMax - lMin));
    }
    return yd[0] + frac * (yd[1] - yd[0]);
  }

  private applyDomains(
    xd: [number, number],
    yd: [number, number],
    y2d?: [number, number],
  ): void {
    this.xDomain = clampDomain(xd, this.fullX);
    if (this.logY && yd[0] > 0 && yd[1] > yd[0]) {
      this.yDomain = [Math.max(yd[0], this.fullY[0] * 0.5), Math.min(yd[1], this.fullY[1] * 2)];
    } else {
      this.yDomain = clampDomain(yd, this.fullY);
    }
    if (y2d && this.secondarySeries.length > 0) {
      this.y2Domain = clampDomain(y2d, this.fullY2);
    }
    this.render();
  }

  private zoomAtCenter(factor: number, anchorX?: number, anchorY?: number): void {
    const { xd, yd, y2d } = this.currentDomains();
    const cx = anchorX ?? (xd[0] + xd[1]) / 2;
    const nx: [number, number] = [cx + (xd[0] - cx) * factor, cx + (xd[1] - cx) * factor];

    let ny: [number, number];
    if (this.logY && yd[0] > 0 && yd[1] > yd[0]) {
      const lLo = Math.log10(yd[0]);
      const lHi = Math.log10(yd[1]);
      const lC = anchorY && anchorY > 0 ? Math.log10(anchorY) : (lLo + lHi) / 2;
      ny = [Math.pow(10, lC + (lLo - lC) * factor), Math.pow(10, lC + (lHi - lC) * factor)];
    } else {
      const cy = anchorY ?? (yd[0] + yd[1]) / 2;
      ny = [cy + (yd[0] - cy) * factor, cy + (yd[1] - cy) * factor];
    }

    const cy2 = (y2d[0] + y2d[1]) / 2;
    const ny2: [number, number] = [
      cy2 + (y2d[0] - cy2) * factor,
      cy2 + (y2d[1] - cy2) * factor,
    ];
    this.applyDomains(nx, ny, ny2);
  }

  private bindSvg(): void {
    const svg = this.svg!;
    const ns = "http://www.w3.org/2000/svg";

    const crosshair = document.createElementNS(ns, "line");
    crosshair.setAttribute("class", "crosshair");
    crosshair.style.display = "none";
    svg.appendChild(crosshair);
    this.crosshair = crosshair;

    const brushRect = document.createElementNS(ns, "rect");
    brushRect.setAttribute("class", "brush-rect");
    brushRect.style.display = "none";
    svg.appendChild(brushRect);
    this.brushRect = brushRect;
  }

  /** Bind interaction handlers once on the persistent plot container so SVG re-renders
   * during drag/pan/pinch never drop pointer capture. */
  private bindPlotEvents(): void {
    const plot = this.plot;

    plot.addEventListener(
      "wheel",
      (event) => {
        if (!this.svg || this.tableMode) return;
        event.preventDefault();
        const vb = this.toViewBox(event.clientX, event.clientY);
        if (!vb) return;
        const { xd, yd } = this.currentDomains();
        const ax = this.vxToX(vb.vx, xd);
        const ay = this.vyToY(vb.vy, yd);
        const factor = event.deltaY > 0 ? 1.25 : 0.8;
        this.zoomAtCenter(factor, ax, ay);
      },
      { passive: false },
    );

    plot.addEventListener("dblclick", () => {
      if (this.svg && !this.tableMode) this.reset();
    });

    plot.addEventListener("pointerdown", (event) => {
      if (!this.svg || this.tableMode || event.button !== 0) return;
      this.activePointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
      plot.setPointerCapture(event.pointerId);

      if (this.activePointers.size === 2) {
        const pts = [...this.activePointers.values()];
        this.lastPinchDist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
        this.drag = null;
        return;
      }

      const vb = this.toViewBox(event.clientX, event.clientY);
      if (!vb) return;
      const { xd, yd, y2d } = this.currentDomains();
      const useBrush = this.brushMode || event.shiftKey;
      this.drag = {
        kind: useBrush ? "brush" : "pan",
        x: event.clientX,
        y: event.clientY,
        xd,
        yd,
        y2d,
        startVx: Math.max(this.pad.left, Math.min(this.width - this.pad.right, vb.vx)),
        startVy: Math.max(this.pad.top, Math.min(this.height - this.pad.bottom, vb.vy)),
      };
      if (!useBrush) this.box.classList.add("dragging");
    });

    plot.addEventListener("pointermove", (event) => {
      if (!this.svg || this.tableMode) return;
      if (this.activePointers.has(event.pointerId)) {
        this.activePointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
      }

      // Touch pinch-zoom
      if (this.activePointers.size === 2 && this.lastPinchDist) {
        const pts = [...this.activePointers.values()];
        const dist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
        if (dist > 4 && Math.abs(dist - this.lastPinchDist) > 2) {
          const factor = this.lastPinchDist / dist;
          this.lastPinchDist = dist;
          const midVb = this.toViewBox((pts[0].x + pts[1].x) / 2, (pts[0].y + pts[1].y) / 2);
          const { xd, yd } = this.currentDomains();
          const ax = midVb ? this.vxToX(midVb.vx, xd) : undefined;
          const ay = midVb ? this.vyToY(midVb.vy, yd) : undefined;
          this.zoomAtCenter(factor, ax, ay);
        }
        return;
      }

      this.moveCrosshair(event);
      if (!this.drag || !this.svg) return;

      if (this.drag.kind === "brush") {
        const vb = this.toViewBox(event.clientX, event.clientY);
        if (!vb || !this.brushRect) return;
        const cx = Math.max(this.pad.left, Math.min(this.width - this.pad.right, vb.vx));
        const cy = Math.max(this.pad.top, Math.min(this.height - this.pad.bottom, vb.vy));
        const x0 = Math.min(this.drag.startVx, cx);
        const y0 = Math.min(this.drag.startVy, cy);
        this.brushRect.setAttribute("x", String(x0));
        this.brushRect.setAttribute("y", String(y0));
        this.brushRect.setAttribute("width", String(Math.abs(cx - this.drag.startVx)));
        this.brushRect.setAttribute("height", String(Math.abs(cy - this.drag.startVy)));
        this.brushRect.style.display = "";
        return;
      }

      // Pan mode
      const rect = this.svg.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) return;
      const innerW = this.width - this.pad.left - this.pad.right;
      const innerH = this.height - this.pad.top - this.pad.bottom;
      const dxFrac = ((this.drag.x - event.clientX) / rect.width) * (this.width / innerW);
      const dx = dxFrac * (this.drag.xd[1] - this.drag.xd[0]);
      const dyFrac = ((event.clientY - this.drag.y) / rect.height) * (this.height / innerH);
      let ny: [number, number];
      if (this.logY && this.drag.yd[0] > 0 && this.drag.yd[1] > this.drag.yd[0]) {
        const l0 = Math.log10(this.drag.yd[0]);
        const l1 = Math.log10(this.drag.yd[1]);
        const dl = dyFrac * (l1 - l0);
        ny = [Math.pow(10, l0 + dl), Math.pow(10, l1 + dl)];
      } else {
        const dy = dyFrac * (this.drag.yd[1] - this.drag.yd[0]);
        ny = [this.drag.yd[0] + dy, this.drag.yd[1] + dy];
      }
      const dy2 = dyFrac * (this.drag.y2d[1] - this.drag.y2d[0]);
      this.applyDomains(
        [this.drag.xd[0] + dx, this.drag.xd[1] + dx],
        ny,
        [this.drag.y2d[0] + dy2, this.drag.y2d[1] + dy2],
      );
    });

    const endDrag = (event: PointerEvent): void => {
      this.activePointers.delete(event.pointerId);
      if (this.activePointers.size < 2) this.lastPinchDist = null;
      if (plot.hasPointerCapture(event.pointerId)) {
        plot.releasePointerCapture(event.pointerId);
      }
      if (!this.drag) return;

      const drag = this.drag;
      this.drag = null;
      this.box.classList.remove("dragging");

      if (drag.kind === "brush") {
        if (this.brushRect) this.brushRect.style.display = "none";
        const vb = this.toViewBox(event.clientX, event.clientY);
        if (vb) {
          const cx = Math.max(this.pad.left, Math.min(this.width - this.pad.right, vb.vx));
          const cy = Math.max(this.pad.top, Math.min(this.height - this.pad.bottom, vb.vy));
          if (Math.abs(cx - drag.startVx) > 8 && Math.abs(cy - drag.startVy) > 8) {
            const x0 = this.vxToX(Math.min(drag.startVx, cx), drag.xd);
            const x1 = this.vxToX(Math.max(drag.startVx, cx), drag.xd);
            const y0 = this.vyToY(Math.max(drag.startVy, cy), drag.yd);
            const y1 = this.vyToY(Math.min(drag.startVy, cy), drag.yd);
            const innerH = this.height - this.pad.top - this.pad.bottom;
            const fTop = 1 - (Math.min(drag.startVy, cy) - this.pad.top) / (innerH || 1);
            const fBot = 1 - (Math.max(drag.startVy, cy) - this.pad.top) / (innerH || 1);
            const y20 = drag.y2d[0] + fBot * (drag.y2d[1] - drag.y2d[0]);
            const y21 = drag.y2d[0] + fTop * (drag.y2d[1] - drag.y2d[0]);
            this.setBrushMode(false);
            this.applyDomains([x0, x1], [y0, y1], [y20, y21]);
          }
        }
      }
    };

    plot.addEventListener("pointerup", endDrag);
    plot.addEventListener("pointercancel", endDrag);
    plot.addEventListener("pointerleave", () => {
      if (!this.drag) {
        if (this.crosshair) this.crosshair.style.display = "none";
        this.tooltip.hidden = true;
      }
    });
  }

  private moveCrosshair(event: PointerEvent): void {
    if (!this.svg || !this.crosshair || this.tableMode) return;
    const vb = this.toViewBox(event.clientX, event.clientY);
    if (!vb) return;
    const innerH = this.height - this.pad.top - this.pad.bottom;
    const plotRight = this.width - this.pad.right;
    if (vb.vx < this.pad.left || vb.vx > plotRight) {
      this.crosshair.style.display = "none";
      this.tooltip.hidden = true;
      return;
    }
    const { xd } = this.currentDomains();
    const dataX = this.vxToX(vb.vx, xd);
    this.crosshair.setAttribute("x1", String(vb.vx));
    this.crosshair.setAttribute("x2", String(vb.vx));
    this.crosshair.setAttribute("y1", String(this.pad.top));
    this.crosshair.setAttribute("y2", String(this.pad.top + innerH));
    this.crosshair.style.display = "";

    const { all } = this.allNormalized();
    const rows = all
      .map((item, idx) => {
        const pt = nearestPoint(item.points, dataX);
        if (!pt || !Number.isFinite(pt.y)) return "";
        const color = item.color ?? PALETTE[idx % PALETTE.length];
        const unit = item.yAxis === "right" ? (this.options.y2Unit ?? "") : (this.options.yUnit ?? "");
        return `<div class="tip-row"><span class="tip-dot" style="background:${color}"></span><span class="tip-label">${esc(
          item.label,
        )}</span><b>${nice(pt.y)}${unit ? ` ${esc(unit)}` : ""}</b></div>`;
      })
      .join("");
    const xu = this.options.xUnit ? ` ${esc(this.options.xUnit)}` : "";
    this.tooltip.innerHTML = `<div class="tip-x">${nice(dataX)}${xu}</div>${rows}`;
    this.tooltip.hidden = rows === "";
    if (this.tooltip.hidden) return;
    positionTooltip(this.box, this.tooltip, event.clientX, event.clientY);
  }
}

function csvCell(value: unknown): string {
  const s = value === null || value === undefined ? "" : String(value);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}
