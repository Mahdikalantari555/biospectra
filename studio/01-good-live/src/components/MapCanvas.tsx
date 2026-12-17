"use client";
import { useEffect, useRef, useState } from "react";
import { colormapColor, type ColormapName } from "@/lib/scene";

export interface RoiRect { x0: number; y0: number; x1: number; y1: number }

interface Props {
  size: number;
  mode: "rgb" | "scalar";
  rgb?: Float32Array[]; // [R,G,B]
  scalar?: Float32Array;
  valid?: Uint8Array | null;
  mask?: Uint8Array | null;
  colormap?: ColormapName;
  vmin?: number; vmax?: number;
  roi?: RoiRect | null;
  onRoiChange?: (r: RoiRect) => void;
  onInspect?: (x: number, y: number) => void;
  inspect?: { x: number; y: number } | null;
  height?: number;
}

export function MapCanvas({
  size, mode, rgb, scalar, valid, mask, colormap = "viridis",
  vmin, vmax, roi, onRoiChange, onInspect, inspect, height = 420,
}: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [drag, setDrag] = useState<{ x0: number; y0: number } | null>(null);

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
    const accent = css.getPropertyValue("--accent").trim() || "#34d399";
    const muted = css.getPropertyValue("--faint").trim() || "#5c7267";
    const border = css.getPropertyValue("--border-soft").trim() || "#1a2922";

    // fit square map into canvas
    const side = Math.min(W - 56, H - 30);
    const ox = (W - side) / 2 + 8, oy = (H - side) / 2;
    const img = ctx.createImageData(size, size);
    const px = img.data;

    if (mode === "rgb" && rgb) {
      const [R, G, B] = rgb;
      for (let i = 0; i < size * size; i++) {
        const r = Math.min(1, Math.max(0, R[i] * 2.2));
        const g = Math.min(1, Math.max(0, G[i] * 2.2));
        const b = Math.min(1, Math.max(0, B[i] * 2.2));
        px[i * 4] = r * 255; px[i * 4 + 1] = g * 255; px[i * 4 + 2] = b * 255; px[i * 4 + 3] = 255;
      }
    } else if (mode === "scalar" && scalar) {
      let lo = vmin ?? Infinity, hi = vmax ?? -Infinity;
      if (vmin === undefined || vmax === undefined) {
        for (let i = 0; i < size * size; i++) {
          if (valid && !valid[i]) continue;
          if (scalar[i] < lo) lo = scalar[i];
          if (scalar[i] > hi) hi = scalar[i];
        }
        if (!Number.isFinite(lo)) { lo = 0; hi = 1; }
      }
      for (let i = 0; i < size * size; i++) {
        if (valid && !valid[i]) {
          px[i * 4] = 24; px[i * 4 + 1] = 28; px[i * 4 + 2] = 26; px[i * 4 + 3] = 255;
          continue;
        }
        const t = (scalar[i] - lo) / (hi - lo || 1);
        const [r, g, b] = colormapColor(colormap, t);
        px[i * 4] = r; px[i * 4 + 1] = g; px[i * 4 + 2] = b; px[i * 4 + 3] = 255;
      }
    }
    // draw to offscreen then scale
    const off = document.createElement("canvas");
    off.width = size; off.height = size;
    off.getContext("2d")!.putImageData(img, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(off, ox, oy, side, side);
    ctx.strokeStyle = border; ctx.strokeRect(ox, oy, side, side);

    // mask overlay (hatched red tint on invalid)
    if (mask) {
      ctx.fillStyle = "rgba(248,113,113,0.28)";
      for (let y = 0; y < size; y += 2) {
        for (let x = 0; x < size; x += 2) {
          if (!mask[y * size + x]) ctx.fillRect(ox + (x / size) * side, oy + (y / size) * side, side / size * 2, side / size * 2);
        }
      }
    }
    // ROI
    if (roi) {
      ctx.strokeStyle = accent; ctx.lineWidth = 1.6;
      ctx.strokeRect(ox + roi.x0 * side, oy + roi.y0 * side, (roi.x1 - roi.x0) * side, (roi.y1 - roi.y0) * side);
      ctx.fillStyle = "rgba(52,211,153,0.08)";
      ctx.fillRect(ox + roi.x0 * side, oy + roi.y0 * side, (roi.x1 - roi.x0) * side, (roi.y1 - roi.y0) * side);
    }
    // inspect crosshair
    if (inspect) {
      const x = ox + ((inspect.x + 0.5) / size) * side;
      const y = oy + ((inspect.y + 0.5) / size) * side;
      ctx.strokeStyle = "#fbbf24"; ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(x - 7, y); ctx.lineTo(x + 7, y);
      ctx.moveTo(x, y - 7); ctx.lineTo(x, y + 7);
      ctx.stroke();
    }
    // scale bar (10 px = 100 m)
    const barW = (10 / size) * side;
    ctx.fillStyle = muted; ctx.font = "9px 'IBM Plex Mono', monospace";
    ctx.fillRect(ox + 6, oy + side - 14, barW, 3);
    ctx.fillText("100 m", ox + 6, oy + side - 18);
    ctx.fillText("N ↑", ox + side - 22, oy + 12);
  }, [size, mode, rgb, scalar, valid, mask, colormap, vmin, vmax, roi, inspect, height]);

  const toNorm = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const rect = ref.current!.getBoundingClientRect();
    const side = Math.min(rect.width - 56, height - 30);
    const ox = (rect.width - side) / 2 + 8, oy = (height - side) / 2;
    return {
      nx: (e.clientX - rect.left - ox) / side,
      ny: (e.clientY - rect.top - oy) / side,
    };
  };

  return (
    <canvas
      ref={ref}
      className="chart cursor-crosshair"
      style={{ height }}
      onMouseDown={(e) => {
        const { nx, ny } = toNorm(e);
        if (nx >= 0 && nx <= 1 && ny >= 0 && ny <= 1) setDrag({ x0: nx, y0: ny });
      }}
      onMouseMove={(e) => {
        const { nx, ny } = toNorm(e);
        if (drag && onRoiChange) {
          onRoiChange({
            x0: Math.min(drag.x0, nx), y0: Math.min(drag.y0, ny),
            x1: Math.max(drag.x0, nx), y1: Math.max(drag.y0, ny),
          });
        }
      }}
      onMouseUp={(e) => {
        const { nx, ny } = toNorm(e);
        if (drag && onInspect && Math.abs(nx - drag.x0) < 0.01 && Math.abs(ny - drag.y0) < 0.01) {
          onInspect(Math.floor(nx * size), Math.floor(ny * size));
        }
        setDrag(null);
      }}
    />
  );
}
