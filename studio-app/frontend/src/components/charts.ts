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
  yDomain?: [number, number];
  horizontalLine?: number;
  band?: [number, number];
  bandLabel?: string;
}

/** Multi-series line chart (spectra, profiles, residuals). */
export function lineChart(series: Series[], options: LineChartOptions = {}): string {
  const width = options.width ?? 900;
  const height = options.height ?? 320;
  const pad = { top: 18, right: 18, bottom: 44, left: 64 };
  const all = series.flatMap((item) => item.points);
  if (all.length === 0) {
    return `<div class="chart-empty">داده‌ای برای نمایش نیست.</div>`;
  }
  const xs = all.map((p) => p.x);
  const ys = all.map((p) => p.y);
  const xMin = Math.min(...xs);
  const xMax = Math.max(...xs);
  let yMin = options.yDomain?.[0] ?? Math.min(...ys);
  let yMax = options.yDomain?.[1] ?? Math.max(...ys);
  if (options.band) {
    yMin = Math.min(yMin, options.band[0]);
    yMax = Math.max(yMax, options.band[1]);
  }
  if (options.horizontalLine !== undefined) {
    yMin = Math.min(yMin, options.horizontalLine);
    yMax = Math.max(yMax, options.horizontalLine);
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
