"use client";
import { useEffect, useRef } from "react";

/** Small canvas line chart (convergence traces, time series). */
export function LineChart({ traces, height = 160, yLabel = "RMSE", logY = false }: {
  traces: { label: string; color: string; points: { x: number; y: number }[] }[];
  height?: number; yLabel?: string; logY?: boolean;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    const W = canvas.clientWidth, H = height;
    canvas.width = W * dpr; canvas.height = H * dpr;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.scale(dpr, dpr);
    const css = getComputedStyle(document.documentElement);
    const muted = css.getPropertyValue("--faint").trim() || "#5c7267";
    const border = css.getPropertyValue("--border-soft").trim() || "#1a2922";
    const padL = 40, padR = 8, padT = 10, padB = 22;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const xs = traces.flatMap((t) => t.points.map((p) => p.x));
    const ys = traces.flatMap((t) => t.points.map((p) => p.y));
    const x0 = Math.min(...xs, 0), x1 = Math.max(...xs, 1);
    let y0 = logY ? 1e-5 : 0;
    let y1 = Math.max(...ys) * 1.1 || 1;
    if (logY) y1 = Math.max(y1, 1e-3);
    const yOf = (v: number) => logY
      ? padT + plotH - ((Math.log10(Math.max(v, y0)) - Math.log10(y0)) / (Math.log10(y1) - Math.log10(y0))) * plotH
      : padT + plotH - ((v - y0) / (y1 - y0)) * plotH;
    const xOf = (v: number) => padL + ((v - x0) / (x1 - x0)) * plotW;
    ctx.strokeStyle = border; ctx.font = "9.5px 'IBM Plex Mono', monospace";
    for (let i = 0; i <= 3; i++) {
      const y = padT + (plotH * i) / 3;
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + plotW, y); ctx.stroke();
      const val = logY ? Math.pow(10, Math.log10(y1) - ((Math.log10(y1) - Math.log10(y0)) * i) / 3) : y1 - ((y1 - y0) * i) / 3;
      ctx.fillStyle = muted; ctx.textAlign = "right";
      ctx.fillText(val < 0.01 ? val.toExponential(0) : val.toFixed(3), padL - 5, y + 3);
    }
    ctx.fillStyle = muted; ctx.textAlign = "left";
    ctx.fillText(yLabel, 2, padT - 2);
    for (const t of traces) {
      ctx.strokeStyle = t.color; ctx.lineWidth = 1.8; ctx.beginPath();
      t.points.forEach((p, i) => {
        const x = xOf(p.x), y = yOf(p.y);
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
    }
    ctx.strokeStyle = border; ctx.strokeRect(padL, padT, plotW, plotH);
  }, [traces, height, yLabel, logY]);
  return (
    <div>
      <canvas ref={ref} className="chart" style={{ height }} />
      <div className="flex flex-wrap gap-x-4 gap-y-1 mt-1.5">
        {traces.map((t) => (
          <span key={t.label} className="flex items-center gap-1.5 text-[10.5px]" style={{ color: "var(--muted)" }}>
            <span className="inline-block w-4 h-[2px]" style={{ background: t.color }} />
            {t.label}
          </span>
        ))}
      </div>
    </div>
  );
}

/** Horizontal bar chart (sensitivity / parameter importance). */
export function BarChart({ items, height = 180 }: {
  items: { label: string; value: number; color?: string }[]; height?: number;
}) {
  const max = Math.max(...items.map((i) => i.value), 1e-9);
  return (
    <div className="space-y-1.5" style={{ minHeight: height }}>
      {items.map((it) => (
        <div key={it.label} className="flex items-center gap-2">
          <span className="mono text-[10.5px] w-16 text-right shrink-0" style={{ color: "var(--muted)" }}>{it.label}</span>
          <div className="flex-1 h-[14px] rounded-sm overflow-hidden" style={{ background: "var(--border-soft)" }}>
            <div
              className="h-full rounded-sm transition-all duration-300"
              style={{ width: `${(it.value / max) * 100}%`, background: it.color ?? "var(--accent)" }}
            />
          </div>
          <span className="mono text-[10.5px] w-16 shrink-0" style={{ color: "var(--text)" }}>{it.value.toFixed(4)}</span>
        </div>
      ))}
    </div>
  );
}

/** Histogram of a Float32Array. */
export function Histogram({ data, valid, bins = 40, height = 110, color }: {
  data: Float32Array; valid?: Uint8Array | null; bins?: number; height?: number; color?: string;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const dpr = window.devicePixelRatio || 1;
    const W = canvas.clientWidth, H = height;
    canvas.width = W * dpr; canvas.height = H * dpr;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.scale(dpr, dpr);
    const css = getComputedStyle(document.documentElement);
    const accent = color ?? css.getPropertyValue("--accent").trim() ?? "#34d399";
    const muted = css.getPropertyValue("--faint").trim() || "#5c7267";
    const vals: number[] = [];
    for (let i = 0; i < data.length; i++) { if (valid && !valid[i]) continue; vals.push(data[i]); }
    if (!vals.length) return;
    const min = Math.min(...vals), max = Math.max(...vals);
    const counts = new Array(bins).fill(0);
    for (const v of vals) {
      const b = Math.min(bins - 1, Math.floor(((v - min) / (max - min || 1)) * bins));
      counts[b]++;
    }
    const cmax = Math.max(...counts);
    const padL = 6, padR = 6, padT = 8, padB = 18;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const bw = plotW / bins;
    ctx.fillStyle = accent;
    counts.forEach((c, i) => {
      const h = (c / cmax) * plotH;
      ctx.globalAlpha = 0.85;
      ctx.fillRect(padL + i * bw + 0.5, padT + plotH - h, bw - 1, h);
    });
    ctx.globalAlpha = 1;
    ctx.fillStyle = muted; ctx.font = "9px 'IBM Plex Mono', monospace";
    ctx.textAlign = "left"; ctx.fillText(min.toFixed(2), padL, padT + plotH + 12);
    ctx.textAlign = "right"; ctx.fillText(max.toFixed(2), padL + plotW, padT + plotH + 12);
  }, [data, valid, bins, height, color]);
  return <canvas ref={ref} className="chart" style={{ height }} />;
}
