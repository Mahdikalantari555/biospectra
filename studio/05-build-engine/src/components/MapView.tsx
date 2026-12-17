"use client";

import { useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent, type ReactNode } from "react";
import { colormapCss, mapColor } from "@/lib/colormap";

export interface Origin {
  x0: number;
  y0: number;
  sx: number;
  sy: number;
}

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

interface MapViewProps {
  w: number;
  h: number;
  data: (number | null)[];
  rgb?: boolean;
  colormap?: string;
  vmin?: number;
  vmax?: number;
  label?: string;
  units?: string;
  /** Real (full-resolution) pixels per displayed pixel. */
  pixelScale?: number;
  origin?: Origin | null;
  /** ROI in full-resolution pixel coordinates. */
  roi?: Rect | null;
  onRoi?: (r: Rect | null) => void;
  maxHeight?: number;
  format?: (v: number) => string;
  footer?: ReactNode;
}

export function rasterRange(data: (number | null)[], pct = [2, 98]): [number, number] {
  const vals: number[] = [];
  for (const v of data) if (v !== null && Number.isFinite(v)) vals.push(v);
  if (!vals.length) return [0, 1];
  vals.sort((a, b) => a - b);
  const lo = vals[Math.floor((pct[0] / 100) * (vals.length - 1))];
  const hi = vals[Math.floor((pct[1] / 100) * (vals.length - 1))];
  return hi > lo ? [lo, hi] : [lo, lo + 1e-6];
}

export function MapView({
  w,
  h,
  data,
  rgb = false,
  colormap = "viridis",
  vmin,
  vmax,
  label,
  units,
  pixelScale = 1,
  origin,
  roi,
  onRoi,
  maxHeight = 520,
  format,
  footer,
}: MapViewProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const [hoverPix, setHoverPix] = useState<{ c: number; r: number; px: number; py: number } | null>(null);
  const [drag, setDrag] = useState<{ x0: number; y0: number; x1: number; y1: number } | null>(null);
  const [cssW, setCssW] = useState(600);

  const [lo, hi] = useMemo(() => {
    if (rgb) return [0, 255];
    if (vmin !== undefined && vmax !== undefined) return [vmin, vmax];
    return rasterRange(data);
  }, [data, rgb, vmin, vmax]);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver((e) => setCssW(Math.floor(e[0].contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    const cv = canvasRef.current;
    if (!cv || w <= 0 || h <= 0) return;
    cv.width = w;
    cv.height = h;
    const ctx = cv.getContext("2d");
    if (!ctx) return;
    const img = ctx.createImageData(w, h);
    const px = img.data;
    const span = hi - lo || 1;
    for (let i = 0; i < w * h; i++) {
      const o = i * 4;
      if (rgb) {
        px[o] = Number(data[i * 3]);
        px[o + 1] = Number(data[i * 3 + 1]);
        px[o + 2] = Number(data[i * 3 + 2]);
        px[o + 3] = 255;
        continue;
      }
      const v = data[i];
      if (v === null || v === undefined || !Number.isFinite(v)) {
        px[o + 3] = 0;
        continue;
      }
      const t = (v - lo) / span;
      const c = mapColor(colormap, t);
      px[o] = c[0];
      px[o + 1] = c[1];
      px[o + 2] = c[2];
      px[o + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
  }, [data, w, h, rgb, lo, hi, colormap]);

  const dispH = Math.min(maxHeight, Math.max(120, Math.round((cssW * h) / Math.max(1, w))));
  const dispW = Math.round((dispH * w) / Math.max(1, h));
  const scaleX = cssW / Math.max(1, w);
  const scaleY = dispH / Math.max(1, h);

  const toCell = (e: RPointerEvent<HTMLDivElement>) => {
    const rect = (e.currentTarget as HTMLDivElement).getBoundingClientRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;
    const c = Math.min(w - 1, Math.max(0, Math.floor(px / scaleX)));
    const r = Math.min(h - 1, Math.max(0, Math.floor(py / scaleY)));
    return { c, r, px, py };
  };

  const onDown = (e: RPointerEvent<HTMLDivElement>) => {
    if (!onRoi) return;
    const { c, r } = toCell(e);
    (e.currentTarget as HTMLDivElement).setPointerCapture(e.pointerId);
    setDrag({ x0: c, y0: r, x1: c, y1: r });
  };
  const onMove = (e: RPointerEvent<HTMLDivElement>) => {
    const { c, r, px, py } = toCell(e);
    setHoverPix({ c, r, px, py });
    if (drag) setDrag({ ...drag, x1: c, y1: r });
  };
  const onUp = () => {
    if (!drag || !onRoi) return;
    const x = Math.min(drag.x0, drag.x1);
    const y = Math.min(drag.y0, drag.y1);
    const rw = Math.abs(drag.x1 - drag.x0) + 1;
    const rh = Math.abs(drag.y1 - drag.y0) + 1;
    setDrag(null);
    if (rw < 3 || rh < 3) {
      onRoi(null);
      return;
    }
    onRoi({
      x: Math.round(x * pixelScale),
      y: Math.round(y * pixelScale),
      w: Math.round(rw * pixelScale),
      h: Math.round(rh * pixelScale),
    });
  };

  const activeRect = drag
    ? { x: Math.min(drag.x0, drag.x1), y: Math.min(drag.y0, drag.y1), w: Math.abs(drag.x1 - drag.x0) + 1, h: Math.abs(drag.y1 - drag.y0) + 1 }
    : roi
      ? { x: roi.x / pixelScale, y: roi.y / pixelScale, w: roi.w / pixelScale, h: roi.h / pixelScale }
      : null;

  const hoverVal = (() => {
    if (!hoverPix) return null;
    const i = hoverPix.r * w + hoverPix.c;
    if (rgb) return null;
    const v = data[i];
    return v === null || v === undefined ? null : v;
  })();

  const fullC = hoverPix ? Math.floor(hoverPix.c * pixelScale) : 0;
  const fullR = hoverPix ? Math.floor(hoverPix.r * pixelScale) : 0;
  const easting = origin && hoverPix ? origin.x0 + (fullC + 0.5) * origin.sx : null;
  const northing = origin && hoverPix ? origin.y0 - (fullR + 0.5) * origin.sy : null;

  const fmtV = format ?? ((v: number) => (Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 1 ? v.toFixed(2) : v.toFixed(4)));

  return (
    <div className="w-full">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-baseline gap-2">
          {label && <span className="text-[13px] font-semibold">{label}</span>}
          {units && <span className="num text-[11px]" style={{ color: "var(--ink-3)" }}>{units}</span>}
        </div>
        <span className="num text-[10.5px]" style={{ color: "var(--ink-3)" }}>
          {w}×{h} px{pixelScale > 1 ? ` · ${(pixelScale).toFixed(1)}× decimated` : ""}
        </span>
      </div>
      <div
        ref={wrapRef}
        className="relative mx-auto select-none overflow-hidden rounded-xl"
        style={{
          width: dispW,
          height: dispH,
          background:
            "repeating-conic-gradient(color-mix(in oklab, var(--line) 70%, transparent) 0% 25%, transparent 0% 50%) 50% / 14px 14px",
          border: "1px solid var(--line-2)",
          cursor: onRoi ? "crosshair" : "default",
          touchAction: "none",
        }}
        onDoubleClick={() => onRoi?.(null)}
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerLeave={() => {
          setHoverPix(null);
          if (drag) onUp();
        }}
      >
        <canvas
          ref={canvasRef}
          className="map-canvas absolute inset-0 h-full w-full"
          style={{ imageRendering: "pixelated" }}
          aria-label={label ? `${label} map` : "raster map"}
        />
        {activeRect && (
          <div
            className="pointer-events-none absolute"
            style={{
              left: activeRect.x * (dispW / w),
              top: activeRect.y * (dispH / h),
              width: activeRect.w * (dispW / w),
              height: activeRect.h * (dispH / h),
              border: "1.5px solid var(--accent-2)",
              boxShadow: "0 0 0 9999px color-mix(in oklab, #000 28%, transparent)",
              borderRadius: 3,
            }}
          />
        )}
        {hoverPix && !drag && (
          <div className="pointer-events-none absolute h-px w-full" style={{ top: hoverPix.py, background: "color-mix(in oklab, var(--ink) 35%, transparent)" }} />
        )}
        {hoverPix && !drag && (
          <div className="pointer-events-none absolute h-full w-px" style={{ left: hoverPix.px, background: "color-mix(in oklab, var(--ink) 35%, transparent)" }} />
        )}
        {hoverPix && (
          <div
            className="num pointer-events-none absolute z-10 rounded-md px-2 py-1 text-[10.5px]"
            style={{
              left: hoverPix.px > dispW * 0.6 ? hoverPix.px - 164 : hoverPix.px + 12,
              top: hoverPix.py > dispH * 0.7 ? hoverPix.py - 58 : hoverPix.py + 12,
              background: "color-mix(in oklab, var(--panel-3) 92%, transparent)",
              border: "1px solid var(--line-2)",
              color: "var(--ink)",
              backdropFilter: "blur(4px)",
              minWidth: 150,
            }}
          >
            {rgb ? (
              <div style={{ color: "var(--ink-2)" }}>px {hoverPix.c}, {hoverPix.r}</div>
            ) : (
              <div className="flex justify-between gap-3">
                <span style={{ color: "var(--ink-3)" }}>{label ?? "value"}</span>
                <span>{hoverVal === null ? "masked" : fmtV(hoverVal)}</span>
              </div>
            )}
            <div className="flex justify-between gap-3" style={{ color: "var(--ink-3)" }}>
              <span>col,row</span>
              <span>{fullC}, {fullR}</span>
            </div>
            {easting !== null && northing !== null && (
              <div className="flex justify-between gap-3" style={{ color: "var(--ink-3)" }}>
                <span>E, N (m)</span>
                <span>{easting.toFixed(0)}, {northing.toFixed(0)}</span>
              </div>
            )}
          </div>
        )}
      </div>
      {!rgb && (
        <div className="mt-3 flex items-center gap-3">
          <span className="num text-[10.5px]" style={{ color: "var(--ink-3)" }}>{fmtV(lo)}</span>
          <div className="h-2 flex-1 rounded-full" style={{ background: colormapCss(colormap), border: "1px solid var(--line)" }} />
          <span className="num text-[10.5px]" style={{ color: "var(--ink-3)" }}>{fmtV(hi)}</span>
        </div>
      )}
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
        <span className="text-[11px]" style={{ color: "var(--ink-3)" }}>
          {onRoi ? "Drag on the map to draw a region of interest · double-click to clear" : " "}
        </span>
        {footer}
      </div>
    </div>
  );
}
