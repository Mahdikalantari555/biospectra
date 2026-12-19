"use client";
import { useEffect, useRef, useState } from "react";
import { S2_BANDS } from "@/lib/prosail";

export interface Series {
  label: string;
  color: string;
  data: number[];
  dashed?: boolean;
  width?: number;
  fill?: boolean;
}

interface Props {
  wavelengths: number[];
  series: Series[];
  height?: number;
  yMax?: number;
  logY?: boolean;
  showBands?: boolean;
  xRange?: [number, number];
  yLabel?: string;
  residuals?: number[];
}

/** Canvas spectral chart with hover crosshair, S2 band markers, log scale. */
export function SpectralChart({ wavelengths, series, height = 280, yMax, logY = false, showBands = false, xRange, yLabel = "Reflectance", residuals }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [hover, setHover] = useState<number | null>(null);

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
    const accent = css.getPropertyValue("--accent").trim() || "#34d399";
    const text = css.getPropertyValue("--muted").trim() || "#8ba396";

    const padL = 44, padR = 10, padT = 12, padB = 26;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const [x0, x1] = xRange ?? [wavelengths[0], wavelengths[wavelengths.length - 1]];
    const allVals = series.flatMap((s) => s.data);
    let lo = logY ? 0.001 : 0;
    let hi = yMax ?? Math.max(...allVals) * 1.08;
    if (logY) hi = Math.max(hi, 0.01);
    const yOf = (v: number) => {
      if (logY) {
        const lv = Math.log10(Math.max(v, lo));
        return padT + plotH - ((lv - Math.log10(lo)) / (Math.log10(hi) - Math.log10(lo))) * plotH;
      }
      return padT + plotH - ((v - lo) / (hi - lo)) * plotH;
    };
    const xOf = (wl: number) => padL + ((wl - x0) / (x1 - x0)) * plotW;

    // grid
    ctx.strokeStyle = border; ctx.lineWidth = 1;
    ctx.font = "9.5px 'IBM Plex Mono', monospace";
    const yTicks = logY ? [0.001, 0.01, 0.1, 1] : [0, 0.1, 0.2, 0.3, 0.4, 0.5];
    for (const t of yTicks) {
      if (t > hi) continue;
      const y = yOf(t);
      ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(padL + plotW, y); ctx.stroke();
      ctx.fillStyle = muted; ctx.textAlign = "right";
      ctx.fillText(t.toFixed(logY ? 3 : 1), padL - 6, y + 3);
    }
    const xTicks = [400, 600, 800, 1000, 1300, 1600, 1900, 2200, 2500].filter((t) => t >= x0 && t <= x1);
    ctx.textAlign = "center";
    for (const t of xTicks) {
      const x = xOf(t);
      ctx.beginPath(); ctx.moveTo(x, padT + plotH); ctx.lineTo(x, padT + plotH + 4); ctx.stroke();
      ctx.fillStyle = muted;
      ctx.fillText(String(t), x, padT + plotH + 16);
    }
    // S2 band markers
    if (showBands) {
      for (const b of S2_BANDS) {
        if (b.center < x0 || b.center > x1) continue;
        const x = xOf(b.center);
        ctx.strokeStyle = accent; ctx.globalAlpha = 0.22;
        ctx.setLineDash([2, 3]);
        ctx.beginPath(); ctx.moveTo(x, padT); ctx.lineTo(x, padT + plotH); ctx.stroke();
        ctx.setLineDash([]); ctx.globalAlpha = 1;
        ctx.fillStyle = accent; ctx.textAlign = "center";
        ctx.fillText(b.name, x, padT + 8);
      }
    }
    // residual strip
    if (residuals) {
      const rMax = Math.max(...residuals.map(Math.abs)) || 0.01;
      const stripY = padT + plotH - 14;
      ctx.strokeStyle = "#f87171"; ctx.globalAlpha = 0.7; ctx.lineWidth = 1;
      ctx.beginPath();
      residuals.forEach((r, i) => {
        const x = xOf(wavelengths[i]);
        const y = stripY - (r / rMax) * 10;
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
      ctx.globalAlpha = 1;
      ctx.fillStyle = "#f87171"; ctx.textAlign = "left";
      ctx.fillText("resid", padL + 4, stripY - 14);
    }
    // series
    for (const s of series) {
      ctx.strokeStyle = s.color; ctx.lineWidth = s.width ?? 1.8;
      ctx.setLineDash(s.dashed ? [5, 4] : []);
      ctx.beginPath();
      let started = false;
      for (let i = 0; i < wavelengths.length; i++) {
        const wl = wavelengths[i];
        if (wl < x0 || wl > x1) continue;
        const x = xOf(wl), y = yOf(s.data[i]);
        if (!started) { ctx.moveTo(x, y); started = true; }
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
      ctx.setLineDash([]);
      if (s.fill) {
        ctx.globalAlpha = 0.12; ctx.fillStyle = s.color;
        ctx.lineTo(xOf(x1), padT + plotH); ctx.lineTo(xOf(x0), padT + plotH); ctx.closePath(); ctx.fill();
        ctx.globalAlpha = 1;
      }
    }
    // hover crosshair
    if (hover !== null && hover >= 0 && hover < wavelengths.length) {
      const wl = wavelengths[hover];
      if (wl >= x0 && wl <= x1) {
        const x = xOf(wl);
        ctx.strokeStyle = text; ctx.globalAlpha = 0.5; ctx.setLineDash([3, 3]);
        ctx.beginPath(); ctx.moveTo(x, padT); ctx.lineTo(x, padT + plotH); ctx.stroke();
        ctx.setLineDash([]); ctx.globalAlpha = 1;
        for (const s of series) {
          ctx.fillStyle = s.color;
          ctx.beginPath(); ctx.arc(x, yOf(s.data[hover]), 3, 0, Math.PI * 2); ctx.fill();
        }
      }
    }
    // axis labels
    ctx.fillStyle = muted; ctx.textAlign = "left";
    ctx.fillText(yLabel, 4, padT - 2);
    ctx.textAlign = "right";
    ctx.fillText("wavelength (nm)", padL + plotW, padT + plotH + 16);
    // border
    ctx.strokeStyle = border;
    ctx.strokeRect(padL, padT, plotW, plotH);
  }, [wavelengths, series, height, yMax, logY, showBands, xRange, yLabel, residuals, hover]);

  const onMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const rect = ref.current!.getBoundingClientRect();
    const padL = 44, plotW = rect.width - 54;
    const [x0, x1] = xRange ?? [wavelengths[0], wavelengths[wavelengths.length - 1]];
    const frac = (e.clientX - rect.left - padL) / plotW;
    const wl = x0 + frac * (x1 - x0);
    let best = 0, bd = Infinity;
    wavelengths.forEach((w, i) => { const d = Math.abs(w - wl); if (d < bd) { bd = d; best = i; } });
    setHover(best);
  };

  return (
    <div className="relative">
      <canvas ref={ref} className="chart" style={{ height }} onMouseMove={onMove} onMouseLeave={() => setHover(null)} />
      {hover !== null && (
        <div
          className="absolute pointer-events-none mono text-[10px] px-2 py-1 rounded panel-flat"
          style={{ left: 52, top: 4, color: "var(--text)" }}
        >
          {wavelengths[hover]} nm · {series.map((s) => `${s.label} ${s.data[hover].toFixed(4)}`).join(" · ")}
        </div>
      )}
      <div className="flex flex-wrap gap-x-4 gap-y-1 mt-1.5">
        {series.map((s) => (
          <span key={s.label} className="flex items-center gap-1.5 text-[10.5px]" style={{ color: "var(--muted)" }}>
            <span className="inline-block w-4 h-[2px]" style={{ background: s.color }} />
            {s.label}
          </span>
        ))}
      </div>
    </div>
  );
}
