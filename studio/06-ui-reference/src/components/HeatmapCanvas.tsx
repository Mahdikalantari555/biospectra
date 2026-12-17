"use client";
import { useEffect, useRef, useState } from "react";

const STOPS: [number, number, number][] = [
  [15, 23, 42], [30, 58, 95], [14, 116, 144], [34, 197, 94], [163, 230, 53], [250, 204, 21], [239, 68, 68],
];

function colorAt(t: number): string {
  const x = Math.max(0, Math.min(1, t)) * (STOPS.length - 1);
  const i = Math.floor(x), f = x - i;
  const a = STOPS[i], b = STOPS[Math.min(STOPS.length - 1, i + 1)];
  const r = Math.round(a[0] + (b[0] - a[0]) * f);
  const g = Math.round(a[1] + (b[1] - a[1]) * f);
  const bl = Math.round(a[2] + (b[2] - a[2]) * f);
  return `rgb(${r},${g},${bl})`;
}

export default function HeatmapCanvas({
  data, title, unit, onPick, selected,
}: {
  data: number[][];
  title: string;
  unit?: string;
  onPick?: (x: number, y: number, v: number) => void;
  selected?: { x: number; y: number } | null;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [hover, setHover] = useState<{ x: number; y: number; v: number } | null>(null);
  const h = data.length, w = data[0]?.length ?? 0;
  let mn = Infinity, mx = -Infinity;
  for (const row of data) for (const v of row) { mn = Math.min(mn, v); mx = Math.max(mx, v); }
  const range = mx - mn || 1;

  useEffect(() => {
    const cv = ref.current;
    if (!cv || h === 0) return;
    const cell = 8;
    cv.width = w * cell; cv.height = h * cell;
    const ctx = cv.getContext("2d");
    if (!ctx) return;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      ctx.fillStyle = colorAt((data[y][x] - mn) / range);
      ctx.fillRect(x * cell, y * cell, cell, cell);
    }
    if (selected) {
      ctx.strokeStyle = "#fff"; ctx.lineWidth = 2;
      ctx.strokeRect(selected.x * cell + 1, selected.y * cell + 1, cell - 2, cell - 2);
    }
  }, [data, selected]);

  const handle = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const cell = 8;
    const x = Math.floor(((e.clientX - rect.left) / rect.width) * w);
    const y = Math.floor(((e.clientY - rect.top) / rect.height) * h);
    if (x >= 0 && x < w && y >= 0 && y < h) {
      setHover({ x, y, v: data[y][x] });
      onPick?.(x, y, data[y][x]);
    }
  };

  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <div className="text-xs font-bold text-slate-300">{title} {unit && <span className="text-slate-500 font-normal">[{unit}]</span>}</div>
        <div className="text-[10px] mono text-slate-500">{mn.toFixed(3)} → {mx.toFixed(3)}</div>
      </div>
      <div className="rounded-lg overflow-hidden border border-[#22314f] bg-black/40 inline-block max-w-full">
        <canvas ref={ref} onClick={handle} onMouseMove={handle} className="block cursor-crosshair max-w-full" style={{ imageRendering: "pixelated" }} />
      </div>
      <div className="mt-1.5 text-[11px] text-slate-400 h-4">
        {hover ? <span className="mono">x={hover.x} y={hover.y} • {hover.v.toFixed(4)}</span> : "برای انتخاب پیکسل کلیک کنید"}
      </div>
    </div>
  );
}
