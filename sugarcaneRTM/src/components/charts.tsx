/* Dependency-free SVG charts tuned for the dark scientific theme. */
import React, { useMemo, useRef, useState } from "react";

// ---------------------------------------------------------------------------
// helpers
// ---------------------------------------------------------------------------
const AXIS = "#31453a";
const GRID = "#1b281f";
const TXT = "#8ba394";

function niceMax(v: number): number {
  if (v <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  const n = v / p;
  const m = n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10;
  return m * p;
}

export interface Series {
  name: string;
  color: string;
  data: ArrayLike<number>;
  wl0?: number;   // wavelength of first sample
  step?: number;  // nm per sample
  dashed?: boolean;
  width?: number;
  fill?: boolean;
}

// ---------------------------------------------------------------------------
// SpectralChart — reflectance spectra (400-2500 nm) with hover crosshair
// ---------------------------------------------------------------------------
export function SpectralChart({
  series, height = 280, yMax, yMin = 0, marks, showBands = false, legend = true,
  xLabel = "طول‌موج (nm)", yLabel = "بازتاب", bandPositions,
}: {
  series: Series[];
  height?: number;
  yMax?: number;
  yMin?: number;
  marks?: { x: number; label?: string; color?: string }[];
  showBands?: boolean;
  legend?: boolean;
  xLabel?: string;
  yLabel?: string;
  bandPositions?: { lam: number; label: string; color: string }[];
}) {
  const W = 940, H = height;
  const padL = 52, padR = 14, padT = 12, padB = showBands ? 52 : 40;
  const x0 = 400, x1 = 2500;
  const dataMax = useMemo(() => {
    let m = 0;
    for (const s of series) for (let i = 0; i < s.data.length; i++) m = Math.max(m, s.data[i]);
    return m;
  }, [series]);
  const yTop = yMax ?? Math.min(1.05, niceMax(dataMax * 1.08) || 1);
  const px = (wl: number) => padL + ((wl - x0) / (x1 - x0)) * (W - padL - padR);
  const py = (v: number) => H - padB - ((v - yMin) / (yTop - yMin)) * (H - padT - padB);

  const paths = useMemo(() => {
    return series.map((s) => {
      const wl0 = s.wl0 ?? 400, st = s.step ?? 1;
      let d = "";
      const stride = Math.max(1, Math.floor(s.data.length / 700));
      for (let i = 0; i < s.data.length; i += stride) {
        const X = px(wl0 + i * st).toFixed(1);
        const Y = py(Math.max(yMin, Math.min(yTop, s.data[i]))).toFixed(1);
        d += (i === 0 ? "M" : "L") + X + "," + Y;
      }
      // ensure last point
      const li = s.data.length - 1;
      d += "L" + px(wl0 + li * st).toFixed(1) + "," + py(Math.max(yMin, Math.min(yTop, s.data[li]))).toFixed(1);
      return { ...s, d };
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [series, yTop, yMin, height]);

  const [hover, setHover] = useState<{ wl: number; x: number; vals: { name: string; color: string; v: number }[] } | null>(null);
  const ref = useRef<SVGSVGElement>(null);

  const onMove = (e: React.MouseEvent) => {
    const rect = ref.current?.getBoundingClientRect();
    if (!rect) return;
    const rx = ((e.clientX - rect.left) / rect.width) * W;
    if (rx < padL - 5 || rx > W - padR + 5) { setHover(null); return; }
    const wl = Math.round((x0 + ((rx - padL) / (W - padL - padR)) * (x1 - x0)) / 5) * 5;
    const vals: { name: string; color: string; v: number }[] = [];
    for (const s of series) {
      const wl0 = s.wl0 ?? 400, st = s.step ?? 1;
      const idx = Math.round((wl - wl0) / st);
      if (idx >= 0 && idx < s.data.length) vals.push({ name: s.name, color: s.color, v: s.data[idx] });
    }
    setHover({ wl, x: px(wl), vals });
  };

  const yticks: number[] = [];
  const ystep = yTop > 0.6 ? 0.2 : yTop > 0.25 ? 0.1 : 0.05;
  for (let v = yMin; v <= yTop + 1e-9; v += ystep) yticks.push(Math.round(v * 100) / 100);
  const xticks = [400, 600, 800, 1000, 1200, 1400, 1600, 1800, 2000, 2200, 2400];

  return (
    <div className="relative" dir="ltr">
      <svg ref={ref} viewBox={`0 0 ${W} ${H}`} className="w-full select-none" onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        {/* grid */}
        {yticks.map((t) => (
          <g key={t}>
            <line x1={padL} x2={W - padR} y1={py(t)} y2={py(t)} stroke={GRID} strokeWidth={1} />
            <text x={padL - 8} y={py(t) + 4} textAnchor="end" fontSize={11} fill={TXT} className="num">{t.toFixed(ystep < 0.1 ? 2 : 1)}</text>
          </g>
        ))}
        {xticks.map((t) => (
          <g key={t}>
            <line x1={px(t)} x2={px(t)} y1={padT} y2={H - padB} stroke={GRID} strokeWidth={1} />
            <text x={px(t)} y={H - padB + 16} textAnchor="middle" fontSize={11} fill={TXT} className="num">{t}</text>
          </g>
        ))}
        {/* marks */}
        {marks?.map((m, i) => (
          <g key={i}>
            <line x1={px(m.x)} x2={px(m.x)} y1={padT} y2={H - padB} stroke={m.color ?? "#475569"} strokeWidth={1} strokeDasharray="3 3" opacity={0.7} />
            {m.label && <text x={px(m.x) + 3} y={padT + 10} fontSize={10} fill={m.color ?? TXT}>{m.label}</text>}
          </g>
        ))}
        {/* series */}
        {paths.map((s, i) => (
          <g key={i}>
            {s.fill && <path d={s.d + `L${px(x1)},${py(yMin)}L${px(x0)},${py(yMin)}Z`} fill={s.color} opacity={0.08} />}
            <path d={s.d} fill="none" stroke={s.color} strokeWidth={s.width ?? 1.8} strokeDasharray={s.dashed ? "6 4" : undefined} strokeLinejoin="round" />
          </g>
        ))}
        {/* axes */}
        <line x1={padL} x2={W - padR} y1={H - padB} y2={H - padB} stroke={AXIS} strokeWidth={1.4} />
        <line x1={padL} x2={padL} y1={padT} y2={H - padB} stroke={AXIS} strokeWidth={1.4} />
        <text x={W / 2} y={H - (showBands ? 26 : 6)} textAnchor="middle" fontSize={11.5} fill={TXT}>{xLabel}</text>
        <text x={14} y={H / 2} textAnchor="middle" fontSize={11.5} fill={TXT} transform={`rotate(-90 14 ${H / 2})`}>{yLabel}</text>

        {/* spectrum strip */}
        {showBands && (
          <g>
            <defs>
              <linearGradient id="visgrad" x1="0" x2="1" y1="0" y2="0">
                <stop offset="0%" stopColor="#7c3aed" />
                <stop offset="12%" stopColor="#3b82f6" />
                <stop offset="25%" stopColor="#22d3ee" />
                <stop offset="38%" stopColor="#22c55e" />
                <stop offset="52%" stopColor="#eab308" />
                <stop offset="64%" stopColor="#f97316" />
                <stop offset="76%" stopColor="#ef4444" />
                <stop offset="86%" stopColor="#5b2126" />
                <stop offset="100%" stopColor="#2a2028" />
              </linearGradient>
            </defs>
            <rect x={padL} y={H - padB + 22} width={((700 - 400) / (x1 - x0)) * (W - padL - padR)} height={7} rx={3} fill="url(#visgrad)" opacity={0.9} />
            <rect x={px(700)} y={H - padB + 22} width={px(1300) - px(700)} height={7} rx={3} fill="#3a2a2a" opacity={0.8} />
            <rect x={px(1300)} y={H - padB + 22} width={px(2500) - px(1300)} height={7} rx={3} fill="#2a2434" opacity={0.8} />
            <text x={(px(400) + px(700)) / 2} y={H - padB + 42} textAnchor="middle" fontSize={9.5} fill={TXT}>VIS</text>
            <text x={(px(700) + px(1300)) / 2} y={H - padB + 42} textAnchor="middle" fontSize={9.5} fill={TXT}>NIR</text>
            <text x={(px(1300) + px(2500)) / 2} y={H - padB + 42} textAnchor="middle" fontSize={9.5} fill={TXT}>SWIR</text>
            {bandPositions?.map((b) => (
              <g key={b.label}>
                <line x1={px(b.lam)} x2={px(b.lam)} y1={H - padB + 18} y2={H - padB + 33} stroke={b.color} strokeWidth={2.5} opacity={0.95} />
                <text x={px(b.lam)} y={H - padB + 44} textAnchor="middle" fontSize={8.5} fill={b.color} className="num">{b.label}</text>
              </g>
            ))}
          </g>
        )}

        {/* crosshair */}
        {hover && (
          <g>
            <line x1={hover.x} x2={hover.x} y1={padT} y2={H - padB} stroke="#7dd3a8" strokeWidth={1} opacity={0.6} />
            {hover.vals.map((v, i) => {
              const y = py(Math.max(yMin, Math.min(yTop, v.v)));
              return <circle key={i} cx={hover.x} cy={y} r={3} fill={v.color} stroke="#0b130e" strokeWidth={1.2} />;
            })}
          </g>
        )}
      </svg>

      {hover && (
        <div className="pointer-events-none absolute z-10 min-w-[150px] rounded-lg border border-line2 bg-[#0b130ef2] px-3 py-2 text-[11px] shadow-xl"
          style={{ left: `min(calc(100% - 170px), max(0px, ${(hover.x / W) * 100}% ))`, top: 8 }} dir="ltr">
          <div className="num mb-1 font-bold text-ink">{hover.wl} nm</div>
          {hover.vals.map((v, i) => (
            <div key={i} className="flex items-center justify-between gap-3">
              <span className="flex items-center gap-1.5 text-muted">
                <span className="inline-block h-1.5 w-3 rounded" style={{ background: v.color }} />
                <span dir="rtl">{v.name}</span>
              </span>
              <span className="num text-ink">{v.v.toFixed(4)}</span>
            </div>
          ))}
        </div>
      )}

      {legend && (
        <div className="mt-1 flex flex-wrap items-center justify-center gap-x-4 gap-y-1" dir="rtl">
          {series.map((s, i) => (
            <span key={i} className="flex items-center gap-1.5 text-[11.5px] text-muted">
              <span className="inline-block h-[3px] w-5 rounded" style={{ background: s.color, borderTop: s.dashed ? `2px dashed ${s.color}` : undefined }} />
              {s.name}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// ScatterChart — 1:1 validation plot
// ---------------------------------------------------------------------------
export function ScatterChart({
  points, xLabel, yLabel, color = "#4ade80", stats, size = 220, domain,
}: {
  points: [number, number][];
  xLabel: string;
  yLabel: string;
  color?: string;
  stats?: { r2?: number; rmse?: number; bias?: number; n?: number };
  size?: number;
  domain?: [number, number];
}) {
  const W = size + 70, H = size + 46;
  const padL = 52, padB = 40, padT = 10, padR = 12;
  let lo = domain?.[0] ?? Infinity, hi = domain?.[1] ?? -Infinity;
  if (!domain) for (const [x, y] of points) { lo = Math.min(lo, x, y); hi = Math.max(hi, x, y); }
  const span = hi - lo || 1;
  lo -= span * 0.06; hi += span * 0.06;
  const px = (v: number) => padL + ((v - lo) / (hi - lo)) * (W - padL - padR);
  const py = (v: number) => H - padB - ((v - lo) / (hi - lo)) * (H - padT - padB);
  const ticks = [lo + (hi - lo) * 0.25, lo + (hi - lo) * 0.5, lo + (hi - lo) * 0.75];
  return (
    <div dir="ltr">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full select-none">
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={px(t)} x2={px(t)} y1={padT} y2={H - padB} stroke={GRID} />
            <line x1={padL} x2={W - padR} y1={py(t)} y2={py(t)} stroke={GRID} />
            <text x={px(t)} y={H - padB + 15} textAnchor="middle" fontSize={10} fill={TXT} className="num">{t.toPrecision(3)}</text>
            <text x={padL - 6} y={py(t) + 3.5} textAnchor="end" fontSize={10} fill={TXT} className="num">{t.toPrecision(3)}</text>
          </g>
        ))}
        <line x1={px(lo)} y1={py(lo)} x2={px(hi)} y2={py(hi)} stroke="#64748b" strokeDasharray="5 4" strokeWidth={1.2} />
        {points.map(([x, y], i) => (
          <circle key={i} cx={px(x)} cy={py(y)} r={4} fill={color} fillOpacity={0.75} stroke="#0b130e" strokeWidth={0.8} />
        ))}
        <line x1={padL} x2={W - padR} y1={H - padB} y2={H - padB} stroke={AXIS} />
        <line x1={padL} x2={padL} y1={padT} y2={H - padB} stroke={AXIS} />
        <text x={(padL + W - padR) / 2} y={H - 6} textAnchor="middle" fontSize={11} fill={TXT}>{xLabel}</text>
        <text x={13} y={(padT + H - padB) / 2} textAnchor="middle" fontSize={11} fill={TXT} transform={`rotate(-90 13 ${(padT + H - padB) / 2})`}>{yLabel}</text>
      </svg>
      {stats && (
        <div className="num mt-0.5 flex flex-wrap justify-center gap-x-3 gap-y-0.5 text-[10.5px] text-muted">
          {stats.r2 !== undefined && <span>R² = {stats.r2.toFixed(3)}</span>}
          {stats.rmse !== undefined && <span>RMSE = {stats.rmse.toPrecision(3)}</span>}
          {stats.bias !== undefined && <span>bias = {stats.bias.toPrecision(2)}</span>}
          {stats.n !== undefined && <span>n = {stats.n}</span>}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// HBarChart — horizontal labeled bars (can be positive/negative)
// ---------------------------------------------------------------------------
export function HBarChart({
  items, height = 26, showValue = true, fmt = (v: number) => v.toPrecision(3), zeroLine = true,
}: {
  items: { label: string; value: number; color?: string; sub?: string }[];
  height?: number;
  showValue?: boolean;
  fmt?: (v: number) => string;
  zeroLine?: boolean;
}) {
  const maxAbs = Math.max(...items.map((i) => Math.abs(i.value)), 1e-12);
  const hasNeg = items.some((i) => i.value < 0);
  return (
    <div className="flex flex-col gap-1.5">
      {items.map((it, i) => (
        <div key={i} className="flex items-center gap-2 text-[12px]">
          <div className="w-36 shrink-0 truncate text-left text-muted" dir="rtl" title={it.sub ?? it.label}>{it.label}</div>
          <div className="relative h-[14px] flex-1 rounded bg-panel2" style={{ minHeight: height / 2 }}>
            <div
              className="absolute top-0 h-full rounded"
              style={{
                background: it.color ?? "#4ade80",
                width: `${(Math.abs(it.value) / maxAbs) * (hasNeg ? 50 : 100)}%`,
                right: hasNeg ? (it.value >= 0 ? "50%" : undefined) : 0,
                left: hasNeg ? (it.value < 0 ? "50%" : undefined) : undefined,
                opacity: 0.85,
              }}
            />
            {hasNeg && zeroLine && <div className="absolute top-0 h-full w-px bg-line2" style={{ left: "50%" }} />}
          </div>
          {showValue && <div className="num w-20 shrink-0 text-left text-ink">{fmt(it.value)}</div>}
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// VBarChart — vertical bars (Sentinel-2 bands)
// ---------------------------------------------------------------------------
export function VBarChart({
  items, height = 170, yMax, fmt = (v: number) => v.toFixed(3),
}: {
  items: { label: string; value: number; color?: string; title?: string }[];
  height?: number;
  yMax?: number;
  fmt?: (v: number) => string;
}) {
  const top = yMax ?? niceMax(Math.max(...items.map((i) => i.value)) * 1.12);
  return (
    <div dir="ltr">
      <div className="flex items-end gap-1.5" style={{ height }}>
        {items.map((it, i) => (
          <div key={i} className="group relative flex h-full flex-1 flex-col justify-end">
            <div
              className="w-full rounded-t transition-all duration-200"
              style={{ height: `${Math.max(1.5, (it.value / top) * 100)}%`, background: it.color ?? "#4ade80", opacity: 0.88 }}
              title={it.title}
            />
            <div className="num pointer-events-none absolute -top-0.5 left-1/2 -translate-x-1/2 text-[9.5px] text-muted opacity-0 transition-opacity group-hover:opacity-100">
              {fmt(it.value)}
            </div>
          </div>
        ))}
      </div>
      <div className="mt-1 flex gap-1.5">
        {items.map((it, i) => (
          <div key={i} className="num flex-1 text-center text-[9.5px]" style={{ color: it.color ?? TXT }}>{it.label}</div>
        ))}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Heatmap — sensitivity matrix
// ---------------------------------------------------------------------------
export function Heatmap({
  rowLabels, colLabels, values, rowColors, fmt = (v: number) => v.toFixed(3), caption,
}: {
  rowLabels: string[];
  colLabels: string[];
  values: number[][]; // [row][col]
  rowColors?: string[];
  fmt?: (v: number) => string;
  caption?: string;
}) {
  const max = Math.max(...values.flat().map(Math.abs), 1e-9);
  const cell = (v: number) => {
    const t = Math.min(1, Math.abs(v) / max);
    // dark panel -> emerald -> amber
    const h = 150 - t * 110; // 150 (green) -> 40 (amber)
    const l = 12 + t * 38;
    const a = 0.25 + t * 0.75;
    return `hsla(${h}, 70%, ${l}%, ${a})`;
  };
  return (
    <div dir="rtl">
      <div className="overflow-x-auto">
        <table className="w-full border-separate" style={{ borderSpacing: 2 }}>
          <thead>
            <tr>
              <th className="w-12" />
              {colLabels.map((c, i) => (
                <th key={i} className="px-1 pb-1 text-center text-[10.5px] font-medium text-muted whitespace-nowrap">{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rowLabels.map((r, ri) => (
              <tr key={ri}>
                <td className="num pl-1 text-left text-[11px] font-semibold whitespace-nowrap" style={{ color: rowColors?.[ri] ?? TXT }}>{r}</td>
                {colLabels.map((_, ci) => (
                  <td key={ci} className="num h-7 rounded text-center text-[10px] text-ink/90" style={{ background: cell(values[ri][ci]) }} title={`${r} × ${colLabels[ci]} = ${fmt(values[ri][ci])}`}>
                    {values[ri][ci] >= 0.01 ? fmt(values[ri][ci]) : "·"}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {caption && <div className="mt-1 text-center text-[10.5px] text-faint">{caption}</div>}
    </div>
  );
}

// ---------------------------------------------------------------------------
// ProfileChart — identifiability profiles (normalized x, cost ratio y)
// ---------------------------------------------------------------------------
export function ProfileChart({
  profiles, height = 250,
}: {
  profiles: { name: string; color: string; xs: number[]; ys: number[]; trueValue?: number }[];
  height?: number;
}) {
  const W = 900, H = height;
  const padL = 50, padR = 12, padT = 12, padB = 34;
  const maxY = Math.max(3, niceMax(Math.max(...profiles.flatMap((p) => p.ys.filter((y) => y >= 0))) * 1.1));
  const px = (i: number, n: number) => padL + (i / (n - 1)) * (W - padL - padR);
  const py = (v: number) => H - padB - (v / maxY) * (H - padT - padB);
  return (
    <div dir="ltr">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full select-none">
        {[0, 1, 2, 3, 5, 8, 12, 20, 30, 50].filter((t) => t <= maxY).map((t) => (
          <g key={t}>
            <line x1={padL} x2={W - padR} y1={py(t)} y2={py(t)} stroke={t === 1 ? "#3c5544" : GRID} strokeDasharray={t === 1 ? "4 4" : undefined} />
            <text x={padL - 7} y={py(t) + 4} textAnchor="end" fontSize={10.5} fill={TXT} className="num">{t}×</text>
          </g>
        ))}
        {profiles.map((p, pi) => {
          let d = "";
          p.ys.forEach((y, i) => {
            if (y < 0) { d += ""; return; }
            d += (d === "" || d.endsWith("Z") ? "M" : "L") + px(i, p.xs.length).toFixed(1) + "," + py(Math.min(y, maxY)).toFixed(1);
          });
          return <g key={pi}>
            <path d={d} fill="none" stroke={p.color} strokeWidth={2} strokeLinejoin="round" />
            {p.ys.map((y, i) => y >= 0 ? <circle key={i} cx={px(i, p.xs.length)} cy={py(Math.min(y, maxY))} r={2.6} fill={p.color} /> : null)}
            {p.trueValue !== undefined && (() => {
              const xs = p.xs;
              // nearest bin index for true value
              let bi = 0, bd = Infinity;
              xs.forEach((x, i) => { const d2 = Math.abs(x - p.trueValue!); if (d2 < bd) { bd = d2; bi = i; } });
              return <line x1={px(bi, xs.length)} x2={px(bi, xs.length)} y1={padT} y2={H - padB} stroke={p.color} strokeWidth={1} strokeDasharray="2 3" opacity={0.6} />;
            })()}
          </g>;
        })}
        <line x1={padL} x2={W - padR} y1={H - padB} y2={H - padB} stroke={AXIS} />
        <text x={padL} y={H - 8} fontSize={10.5} fill={TXT}>min</text>
        <text x={W - padR} y={H - 8} fontSize={10.5} fill={TXT} textAnchor="end">max</text>
        <text x={(padL + W - padR) / 2} y={H - 8} fontSize={11} fill={TXT} textAnchor="middle">parameter value (each profile normalized to its own range)</text>
        <text x={12} y={H / 2} fontSize={11} fill={TXT} textAnchor="middle" transform={`rotate(-90 12 ${H / 2})`}>cost / min-cost</text>
      </svg>
      <div className="mt-1 flex flex-wrap justify-center gap-x-4 gap-y-1" dir="rtl">
        {profiles.map((p, i) => (
          <span key={i} className="flex items-center gap-1.5 text-[11.5px] text-muted">
            <span className="inline-block h-[3px] w-5 rounded" style={{ background: p.color }} />
            {p.name}
          </span>
        ))}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// HistogramChart — weighted posterior with truth/median/CI markers
// ---------------------------------------------------------------------------
export function HistogramChart({
  centers, counts, truth, median, p05, p95, color = "#4ade80", height = 190, labelFmt = (v: number) => v.toPrecision(3), unit,
}: {
  centers: number[]; counts: number[];
  truth?: number; median?: number; p05?: number; p95?: number;
  color?: string; height?: number; labelFmt?: (v: number) => string; unit?: string;
}) {
  const W = 640, H = height;
  const padL = 40, padR = 10, padT = 14, padB = 30;
  const lo = Math.min(...centers), hi = Math.max(...centers);
  const bw = (hi - lo) / centers.length;
  const maxC = Math.max(...counts, 1e-12);
  const px = (v: number) => padL + ((v - lo + bw / 2) / (hi - lo + bw)) * (W - padL - padR);
  const py = (c: number) => H - padB - (c / maxC) * (H - padT - padB);
  return (
    <div dir="ltr">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full select-none">
        {counts.map((c, i) => (
          <rect key={i} x={px(centers[i]) - (px(centers[i] + bw) - px(centers[i])) / 2 - 0.5} y={py(c)} width={Math.max(1, px(centers[i] + bw) - px(centers[i]) - 1)} height={H - padB - py(c)} fill={color} opacity={0.55} rx={1} />
        ))}
        {median !== undefined && <line x1={px(median)} x2={px(median)} y1={padT - 4} y2={H - padB} stroke="#e2e8f0" strokeWidth={1.6} />}
        {p05 !== undefined && p95 !== undefined && (
          <g>
            <line x1={px(p05)} x2={px(p95)} y1={padT - 8} y2={padT - 8} stroke="#e2e8f0" strokeWidth={2.5} opacity={0.55} strokeLinecap="round" />
            <line x1={px(p05)} x2={px(p05)} y1={padT - 12} y2={padT - 4} stroke="#e2e8f0" strokeWidth={1.4} opacity={0.7} />
            <line x1={px(p95)} x2={px(p95)} y1={padT - 12} y2={padT - 4} stroke="#e2e8f0" strokeWidth={1.4} opacity={0.7} />
          </g>
        )}
        {truth !== undefined && <line x1={px(truth)} x2={px(truth)} y1={padT} y2={H - padB} stroke="#fb7185" strokeWidth={1.8} strokeDasharray="5 3" />}
        <line x1={padL} x2={W - padR} y1={H - padB} y2={H - padB} stroke={AXIS} />
        {[lo, lo + (hi - lo) / 2, hi].map((t, i) => (
          <text key={i} x={px(t)} y={H - padB + 15} textAnchor="middle" fontSize={10.5} fill={TXT} className="num">{labelFmt(t)}</text>
        ))}
        <text x={W - padR} y={padT + 2} fontSize={10} fill={TXT} textAnchor="end" className="num">{unit ?? ""}</text>
      </svg>
      <div className="mt-0.5 flex flex-wrap justify-center gap-x-4 text-[10.5px]" dir="rtl">
        {truth !== undefined && <span className="flex items-center gap-1.5 text-muted"><span className="inline-block h-[2px] w-4" style={{ background: "#fb7185" }} />حقیقت شبیه‌سازی</span>}
        {median !== undefined && <span className="flex items-center gap-1.5 text-muted"><span className="inline-block h-[2px] w-4 bg-slate-200" />میانه پسین</span>}
        {p05 !== undefined && <span className="flex items-center gap-1.5 text-muted"><span className="inline-block h-[3px] w-4 bg-slate-200/60" />CI ۹۰٪</span>}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// CatLineChart — trajectories across categorical stages
// ---------------------------------------------------------------------------
export function CatLineChart({
  cats, series, height = 230, yFmt = (v: number) => v.toFixed(2),
}: {
  cats: string[];
  series: { name: string; color: string; values: number[]; dashed?: boolean }[];
  height?: number;
  yFmt?: (v: number) => string;
}) {
  const W = 900, H = height;
  const padL = 48, padR = 14, padT = 14, padB = 44;
  const all = series.flatMap((s) => s.values);
  const lo = Math.min(...all), hi = Math.max(...all);
  const span = hi - lo || 1;
  const y0 = Math.max(0, lo - span * 0.15), y1 = hi + span * 0.15;
  const px = (i: number) => padL + (cats.length === 1 ? 0.5 : i / (cats.length - 1)) * (W - padL - padR);
  const py = (v: number) => H - padB - ((v - y0) / (y1 - y0)) * (H - padT - padB);
  const yticks = [y0, y0 + (y1 - y0) / 2, y1];
  return (
    <div dir="ltr">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full select-none">
        {yticks.map((t, i) => (
          <g key={i}>
            <line x1={padL} x2={W - padR} y1={py(t)} y2={py(t)} stroke={GRID} />
            <text x={padL - 7} y={py(t) + 4} textAnchor="end" fontSize={10.5} fill={TXT} className="num">{yFmt(t)}</text>
          </g>
        ))}
        {series.map((s, si) => (
          <g key={si}>
            <path d={s.values.map((v, i) => (i === 0 ? "M" : "L") + px(i).toFixed(1) + "," + py(v).toFixed(1)).join("")} fill="none" stroke={s.color} strokeWidth={2.2} strokeDasharray={s.dashed ? "6 4" : undefined} strokeLinejoin="round" strokeLinecap="round" />
            {s.values.map((v, i) => (
              <circle key={i} cx={px(i)} cy={py(v)} r={3.4} fill="#0b130e" stroke={s.color} strokeWidth={2}>
                <title>{`${s.name}: ${v}`}</title>
              </circle>
            ))}
          </g>
        ))}
        {cats.map((c, i) => (
          <text key={i} x={px(i)} y={H - padB + 18} textAnchor="middle" fontSize={10.5} fill={TXT}>{c}</text>
        ))}
        <line x1={padL} x2={W - padR} y1={H - padB} y2={H - padB} stroke={AXIS} />
      </svg>
      <div className="mt-0.5 flex flex-wrap justify-center gap-x-4 gap-y-1" dir="rtl">
        {series.map((s, i) => (
          <span key={i} className="flex items-center gap-1.5 text-[11.5px] text-muted">
            <span className="inline-block h-[3px] w-5 rounded" style={{ background: s.color }} />
            {s.name}
          </span>
        ))}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// AzimuthChart — polar-ish line for directional sweep (0-360°)
// ---------------------------------------------------------------------------
export function AzimuthChart({
  azimuths, series, height = 240, yFmt = (v: number) => v.toFixed(2), yLabel = "",
}: {
  azimuths: number[];
  series: { name: string; color: string; values: number[]; dashed?: boolean }[];
  height?: number;
  yFmt?: (v: number) => string;
  yLabel?: string;
}) {
  const W = 900, H = height;
  const padL = 52, padR = 14, padT = 14, padB = 40;
  const all = series.flatMap((s) => s.values);
  const lo = Math.min(...all), hi = Math.max(...all);
  const span = hi - lo || 1;
  const y0 = lo - span * 0.2, y1 = hi + span * 0.2;
  const px = (az: number) => padL + (az / 360) * (W - padL - padR);
  const py = (v: number) => H - padB - ((v - y0) / (y1 - y0)) * (H - padT - padB);
  return (
    <div dir="ltr">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full select-none">
        {[y0, (y0 + y1) / 2, y1].map((t, i) => (
          <g key={i}>
            <line x1={padL} x2={W - padR} y1={py(t)} y2={py(t)} stroke={GRID} />
            <text x={padL - 7} y={py(t) + 4} textAnchor="end" fontSize={10.5} fill={TXT} className="num">{yFmt(t)}</text>
          </g>
        ))}
        {[0, 90, 180, 270, 360].map((az) => (
          <g key={az}>
            <line x1={px(az)} x2={px(az)} y1={padT} y2={H - padB} stroke={GRID} />
            <text x={px(az)} y={H - padB + 16} textAnchor="middle" fontSize={10.5} fill={TXT} className="num">{az}°</text>
          </g>
        ))}
        {[90, 270].map((az) => (
          <text key={az} x={px(az)} y={padT + 12} textAnchor="middle" fontSize={9.5} fill="#5d7465">
            {az === 90 ? "⊥ rows" : "∥ rows"}
          </text>
        ))}
        {series.map((s, si) => (
          <g key={si}>
            <path d={s.values.map((v, i) => (i === 0 ? "M" : "L") + px(azimuths[i]).toFixed(1) + "," + py(v).toFixed(1)).join("") + `L${px(360)},${py(s.values[s.values.length - 1])}`} fill="none" stroke={s.color} strokeWidth={2.2} strokeDasharray={s.dashed ? "6 4" : undefined} strokeLinejoin="round" />
            {s.values.map((v, i) => <circle key={i} cx={px(azimuths[i])} cy={py(v)} r={3} fill={s.color} opacity={0.9}><title>{`${s.name} @${azimuths[i]}°: ${v}`}</title></circle>)}
          </g>
        ))}
        <line x1={padL} x2={W - padR} y1={H - padB} y2={H - padB} stroke={AXIS} />
        <text x={(padL + W - padR) / 2} y={H - 6} textAnchor="middle" fontSize={11} fill={TXT}>view azimuth − row azimuth (°)</text>
        {yLabel && <text x={13} y={H / 2} textAnchor="middle" fontSize={11} fill={TXT} transform={`rotate(-90 13 ${H / 2})`}>{yLabel}</text>}
      </svg>
      <div className="mt-0.5 flex flex-wrap justify-center gap-x-4 gap-y-1" dir="rtl">
        {series.map((s, i) => (
          <span key={i} className="flex items-center gap-1.5 text-[11.5px] text-muted">
            <span className="inline-block h-[3px] w-5 rounded" style={{ background: s.color }} />
            {s.name}
          </span>
        ))}
      </div>
    </div>
  );
}
