"use client";

import { useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent, type ReactNode } from "react";

/* ------------------------------------------------------------------ */
/* Utilities                                                           */
/* ------------------------------------------------------------------ */
export function useWidth<T extends HTMLElement>(fallback = 600) {
  const ref = useRef<T | null>(null);
  const [w, setW] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      const cw = entries[0]?.contentRect.width;
      if (cw && cw > 0) setW(Math.floor(cw));
    });
    ro.observe(el);
    setW(Math.floor(el.getBoundingClientRect().width) || fallback);
    return () => ro.disconnect();
  }, [fallback]);
  return [ref, w] as const;
}

export function niceTicks(min: number, max: number, count = 5): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return [0, 1];
  if (max === min) {
    max = min + 1;
  }
  const span = max - min;
  const step0 = span / Math.max(1, count);
  const mag = Math.pow(10, Math.floor(Math.log10(step0)));
  const norm = step0 / mag;
  const step = (norm >= 5 ? 10 : norm >= 2 ? 5 : norm >= 1 ? 2 : 1) * mag;
  const start = Math.ceil(min / step) * step;
  const out: number[] = [];
  for (let v = start; v <= max + step * 0.5; v += step) out.push(Number(v.toFixed(12)));
  return out;
}

function fmtTick(v: number): string {
  const a = Math.abs(v);
  if (a === 0) return "0";
  if (a >= 1000) return v.toFixed(0);
  if (a >= 10) return v.toFixed(1);
  if (a >= 1) return v.toFixed(2);
  if (a >= 0.01) return v.toFixed(3);
  return v.toExponential(1);
}

const PAD = { t: 14, r: 16, b: 34, l: 52 };

/* ------------------------------------------------------------------ */
/* LineChart                                                           */
/* ------------------------------------------------------------------ */
export interface LineSeries {
  name: string;
  x: number[];
  y: (number | null)[];
  color: string;
  dashed?: boolean;
  width?: number;
  area?: boolean;
  dots?: boolean;
  noLine?: boolean;
  errors?: (number | null)[];
  opacity?: number;
}

export interface Marker {
  x: number;
  label?: string;
  color?: string;
}

export function LineChart({
  series,
  height = 280,
  xLabel,
  yLabel,
  xDomain,
  yDomain,
  logY = false,
  verticalMarkers = [],
  xTickLabels,
  yFormat,
  xFormat,
  legend = true,
  cursorLabel,
  emptyText = "No data",
  yTickCount = 5,
  xTickCount = 6,
}: {
  series: LineSeries[];
  height?: number;
  xLabel?: string;
  yLabel?: string;
  xDomain?: [number, number];
  yDomain?: [number, number];
  logY?: boolean;
  verticalMarkers?: Marker[];
  xTickLabels?: Record<number, string>;
  yFormat?: (v: number) => string;
  xFormat?: (v: number) => string;
  legend?: boolean;
  cursorLabel?: (x: number) => string;
  emptyText?: string;
  yTickCount?: number;
  xTickCount?: number;
}) {
  const [ref, width] = useWidth<HTMLDivElement>(640);
  const [hover, setHover] = useState<number | null>(null);

  const dataPoints = series.flatMap((s) => s.x.map((x, i) => ({ x, y: s.y[i] })));
  const xs = dataPoints.map((p) => p.x).filter(Number.isFinite);
  const ys = dataPoints
    .map((p) => p.y)
    .filter((v): v is number => v !== null && Number.isFinite(v) && (!logY || (v as number) > 0));
  const x0 = xDomain ? xDomain[0] : xs.length ? Math.min(...xs) : 0;
  const x1 = xDomain ? xDomain[1] : xs.length ? Math.max(...xs) : 1;
  let y0 = yDomain ? yDomain[0] : ys.length ? Math.min(...ys) : 0;
  let y1 = yDomain ? yDomain[1] : ys.length ? Math.max(...ys) : 1;
  if (logY) {
    y0 = Math.log10(Math.max(y0, 1e-12));
    y1 = Math.log10(Math.max(y1, 1e-12));
  }
  if (!yDomain && !logY) {
    const pad = (y1 - y0) * 0.06 || Math.abs(y1) * 0.06 || 0.1;
    y0 -= pad;
    y1 += pad;
  }
  if (y1 === y0) y1 = y0 + 1;
  const W = Math.max(200, width);
  const H = height;
  const iw = W - PAD.l - PAD.r;
  const ih = H - PAD.t - PAD.b;
  const sx = (v: number) => PAD.l + ((v - x0) / (x1 - x0 || 1)) * iw;
  const sy = (v: number) => {
    const t = logY ? Math.log10(Math.max(v, 1e-12)) : v;
    return PAD.t + ih - ((t - y0) / (y1 - y0)) * ih;
  };
  const yTicks = logY
    ? niceTicks(y0, y1, yTickCount).map((t) => ({ t, v: Math.pow(10, t) }))
    : niceTicks(y0, y1, yTickCount).map((t) => ({ t, v: t }));
  const xTicks = xTickLabels ? Object.keys(xTickLabels).map(Number) : niceTicks(x0, x1, xTickCount);

  const paths = series.map((s) => {
    let d = "";
    let pen = false;
    s.x.forEach((x, i) => {
      const y = s.y[i];
      if (y === null || y === undefined || !Number.isFinite(y) || (logY && y <= 0)) {
        pen = false;
        return;
      }
      d += `${pen ? "L" : "M"}${sx(x).toFixed(2)},${sy(y).toFixed(2)} `;
      pen = true;
    });
    let area = "";
    if (s.area && d) {
      const firstX = sx(s.x[0]).toFixed(2);
      const lastX = sx(s.x[s.x.length - 1]).toFixed(2);
      area = `${d}L${lastX},${(PAD.t + ih).toFixed(2)} L${firstX},${(PAD.t + ih).toFixed(2)} Z`;
    }
    return { d, area, s };
  });

  const onMove = (e: RPointerEvent<SVGRectElement>) => {
    const rect = (e.currentTarget as SVGRectElement).getBoundingClientRect();
    const px = e.clientX - rect.left + PAD.l;
    const xv = x0 + ((px - PAD.l) / iw) * (x1 - x0);
    setHover(xv);
  };

  const hoverX = hover === null ? null : hover;
  const nearest = (s: LineSeries, xv: number) => {
    let best = -1;
    let bd = Infinity;
    s.x.forEach((x, i) => {
      const d = Math.abs(x - xv);
      if (d < bd && s.y[i] !== null && s.y[i] !== undefined) {
        bd = d;
        best = i;
      }
    });
    return best;
  };

  return (
    <div ref={ref} className="relative w-full">
      {legend && series.length > 0 && (
        <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1">
          {series.map((s) => (
            <span key={s.name} className="flex items-center gap-1.5 text-[11.5px]" style={{ color: "var(--ink-2)" }}>
              <svg width="18" height="6" aria-hidden="true">
                <line x1="0" y1="3" x2="18" y2="3" stroke={s.color} strokeWidth="2" strokeDasharray={s.dashed ? "4 3" : undefined} />
              </svg>
              {s.name}
            </span>
          ))}
        </div>
      )}
      {series.length === 0 || dataPoints.length === 0 ? (
        <div className="grid place-items-center text-[12.5px]" style={{ height, color: "var(--ink-3)" }}>{emptyText}</div>
      ) : (
        <svg width={W} height={H} className="block select-none overflow-visible" role="img">
          <defs>
            {series.map((s, i) => (
              <linearGradient key={i} id={`area-${i}-${s.name.replace(/\W/g, "")}`} x1="0" x2="0" y1="0" y2="1">
                <stop offset="0" stopColor={s.color} stopOpacity="0.28" />
                <stop offset="1" stopColor={s.color} stopOpacity="0" />
              </linearGradient>
            ))}
          </defs>
          {yTicks.map((tk, i) => (
            <g key={`y${i}`}>
              <line x1={PAD.l} x2={W - PAD.r} y1={sy(tk.v)} y2={sy(tk.v)} stroke="var(--grid)" strokeWidth="1" />
              <text x={PAD.l - 8} y={sy(tk.v) + 3.5} textAnchor="end" className="chart-text">
                {yFormat ? yFormat(tk.v) : fmtTick(tk.v)}
              </text>
            </g>
          ))}
          {xTicks.map((t, i) => (
            <g key={`x${i}`}>
              <line x1={sx(t)} x2={sx(t)} y1={PAD.t} y2={PAD.t + ih} stroke="var(--grid)" strokeWidth="1" />
              <text x={sx(t)} y={PAD.t + ih + 16} textAnchor="middle" className="chart-text">
                {xTickLabels ? xTickLabels[t] : xFormat ? xFormat(t) : fmtTick(t)}
              </text>
            </g>
          ))}
          <rect x={PAD.l} y={PAD.t} width={iw} height={ih} fill="none" stroke="var(--line-2)" strokeWidth="1" />
          {verticalMarkers.map((m, i) => (
            <g key={`m${i}`}>
              <line x1={sx(m.x)} x2={sx(m.x)} y1={PAD.t} y2={PAD.t + ih} stroke={m.color || "var(--ink-3)"} strokeDasharray="3 4" strokeWidth="1" opacity="0.7" />
              {m.label && (
                <text x={sx(m.x) + 4} y={PAD.t + 11 + (i % 2) * 13} className="chart-text" style={{ fill: m.color || "var(--ink-3)" }}>
                  {m.label}
                </text>
              )}
            </g>
          ))}
          {paths.map(({ d, area, s }, i) => (
            <g key={`p${i}`} opacity={s.opacity ?? 1}>
              {s.area && area && <path d={area} fill={`url(#area-${i}-${s.name.replace(/\W/g, "")})`} />}
              {d && !s.noLine && (
                <path
                  d={d}
                  fill="none"
                  stroke={s.color}
                  strokeWidth={s.width ?? 2}
                  strokeDasharray={s.dashed ? "5 4" : undefined}
                  strokeLinejoin="round"
                  strokeLinecap="round"
                />
              )}
              {s.dots &&
                s.x.map((x, j) => {
                  const y = s.y[j];
                  if (y === null || y === undefined || !Number.isFinite(y)) return null;
                  return (
                    <g key={j}>
                      {s.errors && s.errors[j] !== null && s.errors[j] !== undefined && (
                        <line x1={sx(x)} x2={sx(x)} y1={sy((y as number) - (s.errors[j] as number))} y2={sy((y as number) + (s.errors[j] as number))} stroke={s.color} strokeWidth="1.2" opacity="0.8" />
                      )}
                      <circle cx={sx(x)} cy={sy(y)} r="3.6" fill="var(--panel)" stroke={s.color} strokeWidth="2" />
                    </g>
                  );
                })}
            </g>
          ))}
          {hoverX !== null && hoverX >= x0 && hoverX <= x1 && (
            <g pointerEvents="none">
              <line x1={sx(hoverX)} x2={sx(hoverX)} y1={PAD.t} y2={PAD.t + ih} stroke="var(--ink-2)" strokeWidth="1" strokeDasharray="2 3" />
              {series.map((s, i) => {
                const j = nearest(s, hoverX);
                if (j < 0) return null;
                const y = s.y[j] as number;
                return <circle key={i} cx={sx(s.x[j])} cy={sy(y)} r="4" fill={s.color} stroke="var(--panel)" strokeWidth="1.5" />;
              })}
            </g>
          )}
          <rect
            x={PAD.l}
            y={PAD.t}
            width={iw}
            height={ih}
            fill="transparent"
            onPointerMove={onMove}
            onPointerLeave={() => setHover(null)}
          />
          {xLabel && (
            <text x={PAD.l + iw / 2} y={H - 2} textAnchor="middle" className="chart-text" style={{ fontSize: 11 }}>
              {xLabel}
            </text>
          )}
          {yLabel && (
            <text x={12} y={PAD.t + ih / 2} textAnchor="middle" transform={`rotate(-90 12 ${PAD.t + ih / 2})`} className="chart-text" style={{ fontSize: 11 }}>
              {yLabel}
            </text>
          )}
        </svg>
      )}
      {hoverX !== null && series.length > 0 && (
        <Tooltip
          x={sx(Math.min(Math.max(hoverX, x0), x1))}
          maxX={W}
          rows={series.map((s) => {
            const j = nearest(s, hoverX);
            return { name: s.name, color: s.color, value: j < 0 ? null : (s.y[j] as number) };
          })}
          heading={cursorLabel ? cursorLabel(hoverX) : `${(xFormat ?? fmtTick)(hoverX)}${xLabel ? ` ${xLabel.split("(")[0].trim()}` : ""}`}
          fmt={yFormat ?? fmtTick}
        />
      )}
    </div>
  );
}

function Tooltip({
  x,
  maxX,
  rows,
  heading,
  fmt,
}: {
  x: number;
  maxX: number;
  rows: { name: string; color: string; value: number | null }[];
  heading: string;
  fmt: (v: number) => string;
}) {
  const left = x > maxX * 0.6 ? x - 170 : x + 12;
  return (
    <div
      className="pointer-events-none absolute z-10 rounded-lg px-3 py-2 text-[11.5px]"
      style={{
        left,
        top: 8,
        minWidth: 150,
        background: "color-mix(in oklab, var(--panel-3) 94%, transparent)",
        border: "1px solid var(--line-2)",
        boxShadow: "var(--shadow)",
        backdropFilter: "blur(6px)",
      }}
    >
      <div className="num mb-1" style={{ color: "var(--ink-3)" }}>{heading}</div>
      {rows.map((r) => (
        <div key={r.name} className="flex items-center justify-between gap-4">
          <span className="flex items-center gap-1.5" style={{ color: "var(--ink-2)" }}>
            <span className="inline-block h-2 w-2 rounded-full" style={{ background: r.color }} />
            {r.name}
          </span>
          <span className="num" style={{ color: "var(--ink)" }}>{r.value === null ? "—" : fmt(r.value)}</span>
        </div>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* ScatterChart (truth vs predicted)                                   */
/* ------------------------------------------------------------------ */
export function ScatterChart({
  series,
  height = 280,
  domain,
  xLabel = "Truth",
  yLabel = "Retrieved",
  unit,
}: {
  series: { name: string; x: number[]; y: number[]; color: string }[];
  height?: number;
  domain?: [number, number];
  xLabel?: string;
  yLabel?: string;
  unit?: string;
}) {
  const [ref, width] = useWidth<HTMLDivElement>(420);
  const all = series.flatMap((s) => [...s.x, ...s.y]).filter(Number.isFinite);
  const lo = domain ? domain[0] : all.length ? Math.min(...all) : 0;
  const hi = domain ? domain[1] : all.length ? Math.max(...all) : 1;
  const pad = (hi - lo) * 0.04 || 0.1;
  const a = lo - pad;
  const b = hi + pad;
  const W = Math.max(220, width);
  const H = height;
  const iw = W - PAD.l - PAD.r;
  const ih = H - PAD.t - PAD.b;
  const sx = (v: number) => PAD.l + ((v - a) / (b - a)) * iw;
  const sy = (v: number) => PAD.t + ih - ((v - a) / (b - a)) * ih;
  const ticks = niceTicks(a, b, 5);
  return (
    <div ref={ref} className="relative w-full">
      <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1">
        {series.map((s) => (
          <span key={s.name} className="flex items-center gap-1.5 text-[11.5px]" style={{ color: "var(--ink-2)" }}>
            <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: s.color }} />
            {s.name}
          </span>
        ))}
      </div>
      <svg width={W} height={H} className="block overflow-visible">
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={sx(t)} x2={sx(t)} y1={PAD.t} y2={PAD.t + ih} stroke="var(--grid)" />
            <line x1={PAD.l} x2={PAD.l + iw} y1={sy(t)} y2={sy(t)} stroke="var(--grid)" />
            <text x={sx(t)} y={PAD.t + ih + 15} textAnchor="middle" className="chart-text">{fmtTick(t)}</text>
            <text x={PAD.l - 7} y={sy(t) + 3.5} textAnchor="end" className="chart-text">{fmtTick(t)}</text>
          </g>
        ))}
        <rect x={PAD.l} y={PAD.t} width={iw} height={ih} fill="none" stroke="var(--line-2)" />
        <line x1={sx(a)} y1={sy(a)} x2={sx(b)} y2={sy(b)} stroke="var(--ink-3)" strokeDasharray="4 4" />
        {series.map((s, si) =>
          s.x.map((x, i) => (
            <circle
              key={`${si}-${i}`}
              cx={sx(x)}
              cy={sy(s.y[i])}
              r="3.6"
              fill={s.color}
              fillOpacity="0.55"
              stroke={s.color}
              strokeWidth="1"
            >
              <title>{`${s.name}: truth ${fmtTick(x)}${unit ? " " + unit : ""} → ${fmtTick(s.y[i])}${unit ? " " + unit : ""}`}</title>
            </circle>
          )),
        )}
        <text x={PAD.l + iw / 2} y={H - 2} textAnchor="middle" className="chart-text" style={{ fontSize: 11 }}>
          {xLabel}{unit ? ` (${unit})` : ""}
        </text>
        <text x={12} y={PAD.t + ih / 2} textAnchor="middle" transform={`rotate(-90 12 ${PAD.t + ih / 2})`} className="chart-text" style={{ fontSize: 11 }}>
          {yLabel}{unit ? ` (${unit})` : ""}
        </text>
      </svg>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* BarChart & Histogram                                                */
/* ------------------------------------------------------------------ */
export function BarChart({
  data,
  height = 220,
  yFormat = fmtTick,
  yLabel,
  logY = false,
}: {
  data: { label: string; value: number; err?: number; color: string }[];
  height?: number;
  yFormat?: (v: number) => string;
  yLabel?: string;
  logY?: boolean;
}) {
  const [ref, width] = useWidth<HTMLDivElement>(420);
  const [hi, setHi] = useState<number | null>(null);
  const W = Math.max(220, width);
  const H = height;
  const iw = W - PAD.l - PAD.r;
  const ih = H - PAD.t - PAD.b;
  const vals = data.map((d) => d.value + (d.err ?? 0));
  const maxV = Math.max(1e-12, ...vals.filter(Number.isFinite));
  const minV = logY ? Math.min(...data.map((d) => d.value).filter((v) => v > 0)) : 0;
  const toT = (v: number) => (logY ? Math.log10(Math.max(v, 1e-12)) : v);
  const top = toT(maxV);
  const bottom = logY ? toT(minV || 1e-6) - 0.2 : 0;
  const sy = (v: number) => PAD.t + ih - ((toT(v) - bottom) / (top - bottom || 1)) * ih;
  const bw = iw / Math.max(1, data.length);
  const ticks = logY
    ? niceTicks(bottom, top, 4).map((t) => Math.pow(10, t))
    : niceTicks(0, maxV, 4);
  return (
    <div ref={ref} className="w-full">
      <svg width={W} height={H} className="block overflow-visible">
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={PAD.l} x2={W - PAD.r} y1={sy(t)} y2={sy(t)} stroke="var(--grid)" />
            <text x={PAD.l - 8} y={sy(t) + 3.5} textAnchor="end" className="chart-text">{yFormat(t)}</text>
          </g>
        ))}
        {data.map((d, i) => {
          const x = PAD.l + i * bw + bw * 0.18;
          const w = bw * 0.64;
          const y = sy(d.value);
          const base = sy(logY ? Math.max(minV, 1e-12) : 0);
          return (
            <g key={d.label} onPointerEnter={() => setHi(i)} onPointerLeave={() => setHi(null)}>
              <rect
                x={x}
                y={Math.min(y, base)}
                width={w}
                height={Math.max(1, Math.abs(base - y))}
                rx="4"
                fill={d.color}
                fillOpacity={hi === null || hi === i ? 0.85 : 0.35}
                style={{ transition: "fill-opacity 0.2s" }}
              />
              {d.err !== undefined && (
                <line
                  x1={x + w / 2}
                  x2={x + w / 2}
                  y1={sy(d.value + d.err)}
                  y2={sy(Math.max(0, d.value - d.err))}
                  stroke="var(--ink-2)"
                  strokeWidth="1.2"
                />
              )}
              <text x={x + w / 2} y={PAD.t + ih + 15} textAnchor="middle" className="chart-text">{d.label}</text>
              <text x={x + w / 2} y={y - 6} textAnchor="middle" className="chart-text" style={{ fill: "var(--ink-2)" }}>
                {yFormat(d.value)}
              </text>
            </g>
          );
        })}
        {yLabel && (
          <text x={12} y={PAD.t + ih / 2} textAnchor="middle" transform={`rotate(-90 12 ${PAD.t + ih / 2})`} className="chart-text" style={{ fontSize: 11 }}>
            {yLabel}
          </text>
        )}
      </svg>
    </div>
  );
}

export function Histogram({
  edges,
  counts,
  color,
  height = 170,
  xFormat = fmtTick,
  label,
  marks = [],
}: {
  edges: number[];
  counts: number[];
  color: string;
  height?: number;
  xFormat?: (v: number) => string;
  label?: string;
  marks?: { x: number; color: string; label: string }[];
}) {
  const [ref, width] = useWidth<HTMLDivElement>(360);
  const W = Math.max(220, width);
  const H = height;
  const iw = W - PAD.l - PAD.r;
  const ih = H - PAD.t - PAD.b;
  const x0 = edges[0] ?? 0;
  const x1 = edges[edges.length - 1] ?? 1;
  const maxC = Math.max(1, ...counts);
  const sx = (v: number) => PAD.l + ((v - x0) / (x1 - x0 || 1)) * iw;
  const sy = (c: number) => PAD.t + ih - (c / maxC) * ih;
  return (
    <div ref={ref} className="w-full">
      {label && <div className="label-sm mb-1">{label}</div>}
      <svg width={W} height={H} className="block overflow-visible">
        {counts.map((c, i) => {
          const xa = sx(edges[i]);
          const xb = sx(edges[i + 1]);
          return (
            <rect key={i} x={xa + 0.5} width={Math.max(0, xb - xa - 1)} y={sy(c)} height={Math.max(0, PAD.t + ih - sy(c))} rx="2" fill={color} fillOpacity="0.72" />
          );
        })}
        {marks.map((m, i) => (
          <g key={i}>
            <line x1={sx(m.x)} x2={sx(m.x)} y1={PAD.t} y2={PAD.t + ih} stroke={m.color} strokeDasharray="3 3" />
            <text x={sx(m.x) + 4} y={PAD.t + 10 + i * 11} className="chart-text" style={{ fill: m.color }}>{m.label}</text>
          </g>
        ))}
        <line x1={PAD.l} x2={PAD.l + iw} y1={PAD.t + ih} y2={PAD.t + ih} stroke="var(--line-2)" />
        {[0, 0.5, 1].map((f) => (
          <text key={f} x={PAD.l + f * iw} y={PAD.t + ih + 15} textAnchor={f === 0 ? "start" : f === 1 ? "end" : "middle"} className="chart-text">
            {xFormat(x0 + f * (x1 - x0))}
          </text>
        ))}
      </svg>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Heatmap (correlation / confusion)                                   */
/* ------------------------------------------------------------------ */
export function Heatmap({
  matrix,
  labels,
  domain = [-1, 1],
  cellSize = 46,
  valueFormat = (v: number) => v.toFixed(2),
}: {
  matrix: number[][];
  labels: string[];
  domain?: [number, number];
  cellSize?: number;
  valueFormat?: (v: number) => string;
}) {
  const n = labels.length;
  const M = PAD.l + 46 + n * cellSize;
  const colorFor = (v: number) => {
    const t = (v - domain[0]) / (domain[1] - domain[0] || 1);
    // diverging: accent (negative) -> panel (zero) -> warm (positive)
    const neg = [53, 214, 194];
    const pos = [246, 185, 72];
    const mid = [30, 42, 54];
    const x = Math.max(0, Math.min(1, t));
    const c = x < 0.5 ? mix(neg, mid, x * 2) : mix(mid, pos, (x - 0.5) * 2);
    return `rgb(${c[0].toFixed(0)},${c[1].toFixed(0)},${c[2].toFixed(0)})`;
  };
  return (
    <div className="overflow-x-auto">
      <svg width={M} height={n * cellSize + 56} className="block">
        {labels.map((l, i) => (
          <text key={`r${i}`} x={44} y={56 + i * cellSize + cellSize / 2 + 4} textAnchor="end" className="chart-text" style={{ fontSize: 11.5, fill: "var(--ink-2)" }}>
            {l}
          </text>
        ))}
        {labels.map((l, j) => (
          <text key={`c${j}`} x={56 + j * cellSize + cellSize / 2} y={44} textAnchor="middle" className="chart-text" style={{ fontSize: 11.5, fill: "var(--ink-2)" }}>
            {l}
          </text>
        ))}
        {matrix.map((row, i) =>
          row.map((v, j) => (
            <g key={`${i}-${j}`}>
              <rect x={52 + j * cellSize} y={52 + i * cellSize} width={cellSize - 4} height={cellSize - 4} rx="6" fill={colorFor(v)} fillOpacity={i === j ? 0.45 : 0.9} />
              <text x={52 + j * cellSize + (cellSize - 4) / 2} y={52 + i * cellSize + (cellSize - 4) / 2 + 4} textAnchor="middle" className="num" style={{ fontSize: 11, fill: "#f2f6fa" }}>
                {valueFormat(v)}
              </text>
            </g>
          )),
        )}
      </svg>
    </div>
  );
}

function mix(a: number[], b: number[], t: number) {
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
}

/* ------------------------------------------------------------------ */
/* Legend helper                                                       */
/* ------------------------------------------------------------------ */
export function ChartCaption({ children }: { children: ReactNode }) {
  return <p className="mt-2 text-[11.5px] leading-relaxed" style={{ color: "var(--ink-3)" }}>{children}</p>;
}

export function useMemoSeries<T>(fn: () => T, deps: unknown[]): T {
  // eslint-disable-next-line react-hooks/exhaustive-deps
  return useMemo(fn, deps);
}
