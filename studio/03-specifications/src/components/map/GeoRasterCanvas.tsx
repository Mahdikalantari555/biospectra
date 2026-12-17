"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import type { RoiSpec } from "@/lib/prosail/geotiff";

export type ColorMapName = "ylgnbu" | "viridis" | "plasma" | "rdbu" | "gray";

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

function sampleStops(stops: [number, number, number][], t: number): [number, number, number] {
  const c = Math.max(0, Math.min(1, t));
  const scaled = c * (stops.length - 1);
  const idx = Math.floor(scaled);
  const next = Math.min(stops.length - 1, idx + 1);
  const f = scaled - idx;
  return [
    Math.round(lerp(stops[idx][0], stops[next][0], f)),
    Math.round(lerp(stops[idx][1], stops[next][1], f)),
    Math.round(lerp(stops[idx][2], stops[next][2], f)),
  ];
}

const COLORMAPS: Record<ColorMapName, [number, number, number][]> = {
  ylgnbu: [
    [255, 255, 217],
    [199, 233, 180],
    [127, 205, 187],
    [65, 182, 196],
    [29, 145, 192],
    [34, 94, 168],
    [12, 44, 132],
  ],
  viridis: [
    [68, 1, 84],
    [65, 68, 135],
    [42, 120, 142],
    [34, 168, 132],
    [122, 209, 81],
    [253, 231, 37],
  ],
  plasma: [
    [13, 8, 135],
    [106, 0, 168],
    [177, 42, 144],
    [225, 100, 98],
    [252, 166, 54],
    [240, 249, 33],
  ],
  rdbu: [
    [178, 24, 43],
    [239, 138, 98],
    [247, 247, 247],
    [103, 169, 207],
    [33, 102, 172],
  ],
  gray: [
    [20, 20, 24],
    [130, 135, 142],
    [245, 247, 250],
  ],
};

export interface GeoRasterCanvasProps {
  width: number;
  height: number;
  crs?: string;
  affineTransform?: number[];
  rgb?: { r: (number | null)[]; g: (number | null)[]; b: (number | null)[] };
  scalar?: (number | null)[];
  mask?: number[];
  showMask?: boolean;
  maskOpacity?: number;
  colormap?: ColorMapName;
  divergingZero?: boolean;
  unit?: string;
  label?: string;
  selectedPixel?: { x: number; y: number } | null;
  onPixelClick?: (x: number, y: number) => void;
  roiMode?: "none" | "rect" | "polygon";
  roi?: RoiSpec | null;
  onRoiChange?: (roi: RoiSpec | null) => void;
  maxHeightPx?: number;
}

export function GeoRasterCanvas({
  width,
  height,
  crs = "EPSG:32639",
  affineTransform = [20, 0, 562400, 0, -20, 3614800],
  rgb,
  scalar,
  mask,
  showMask = true,
  maskOpacity = 0.65,
  colormap = "ylgnbu",
  divergingZero = false,
  unit = "",
  label = "",
  selectedPixel,
  onPixelClick,
  roiMode = "none",
  roi,
  onRoiChange,
  maxHeightPx = 380,
}: GeoRasterCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [hoverInfo, setHoverInfo] = useState<{
    x: number;
    y: number;
    geoX: number;
    geoY: number;
    val: number | null;
    maskCode: number;
  } | null>(null);
  const [dragStart, setDragStart] = useState<{ x: number; y: number } | null>(null);
  const [polyDraft, setPolyDraft] = useState<{ x: number; y: number }[]>([]);

  const { minVal, maxVal } = useMemo(() => {
    if (!scalar) return { minVal: 0, maxVal: 1 };
    let mn = Infinity;
    let mx = -Infinity;
    for (let i = 0; i < scalar.length; i++) {
      const v = scalar[i];
      if (v === null || !Number.isFinite(v)) continue;
      if (v < mn) mn = v;
      if (v > mx) mx = v;
    }
    if (!Number.isFinite(mn) || !Number.isFinite(mx)) return { minVal: 0, maxVal: 1 };
    if (divergingZero) {
      const absMax = Math.max(Math.abs(mn), Math.abs(mx), 1e-4);
      return { minVal: -absMax, maxVal: absMax };
    }
    if (Math.abs(mx - mn) < 1e-9) return { minVal: mn - 0.01, maxVal: mx + 0.01 };
    return { minVal: mn, maxVal: mx };
  }, [scalar, divergingZero]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || width <= 0 || height <= 0) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const img = ctx.createImageData(width, height);
    const data = img.data;
    const stops = COLORMAPS[colormap];

    for (let i = 0; i < width * height; i++) {
      let r = 226;
      let g = 232;
      let b = 240;
      const mCode = mask?.[i] ?? 0;

      if (rgb) {
        const rv = rgb.r[i];
        const gv = rgb.g[i];
        const bv = rgb.b[i];
        if (rv === null || gv === null || bv === null) {
          r = 215;
          g = 222;
          b = 230;
        } else {
          // Sentinel-2 surface reflectance stretch (gain ~2.4 + slight gamma)
          r = Math.min(255, Math.max(0, Math.round(Math.pow(rv * 2.1, 0.85) * 255)));
          g = Math.min(255, Math.max(0, Math.round(Math.pow(gv * 2.1, 0.85) * 255)));
          b = Math.min(255, Math.max(0, Math.round(Math.pow(bv * 2.1, 0.85) * 255)));
        }
      } else if (scalar) {
        const v = scalar[i];
        if (v === null || !Number.isFinite(v)) {
          r = 226;
          g = 232;
          b = 240;
        } else {
          const t = (v - minVal) / (maxVal - minVal);
          [r, g, b] = sampleStops(stops, t);
        }
      }

      if (showMask && mCode !== 0) {
        let mr = 248, mg = 250, mb = 252;
        if (mCode === 1) {
          // Cloud: crisp amber-white overlay
          mr = 245; mg = 158; mb = 11;
        } else if (mCode === 2) {
          // Shadow: slate-purple overlay
          mr = 99; mg = 102; mb = 241;
        } else if (mCode === 3) {
          // NoData / Canal: muted steel
          mr = 100; mg = 116; mb = 139;
        }
        r = Math.round(lerp(r, mr, maskOpacity));
        g = Math.round(lerp(g, mg, maskOpacity));
        b = Math.round(lerp(b, mb, maskOpacity));
      }

      const p = i * 4;
      data[p] = r;
      data[p + 1] = g;
      data[p + 2] = b;
      data[p + 3] = 255;
    }

    ctx.putImageData(img, 0, 0);
  }, [width, height, rgb, scalar, mask, showMask, maskOpacity, colormap, minVal, maxVal]);

  function getPixelFromEvent(e: React.MouseEvent<HTMLDivElement>): { x: number; y: number } {
    const rect = e.currentTarget.getBoundingClientRect();
    const fx = (e.clientX - rect.left) / rect.width;
    const fy = (e.clientY - rect.top) / rect.height;
    return {
      x: Math.max(0, Math.min(width - 1, Math.floor(fx * width))),
      y: Math.max(0, Math.min(height - 1, Math.floor(fy * height))),
    };
  }

  function handleMouseMove(e: React.MouseEvent<HTMLDivElement>) {
    const { x, y } = getPixelFromEvent(e);
    const idx = y * width + x;
    const geoX = affineTransform[2] + (x + 0.5) * affineTransform[0];
    const geoY = affineTransform[5] + (y + 0.5) * affineTransform[4];
    setHoverInfo({
      x,
      y,
      geoX,
      geoY,
      val: scalar ? scalar[idx] : null,
      maskCode: mask?.[idx] ?? 0,
    });

    if (roiMode === "rect" && dragStart && onRoiChange) {
      onRoiChange({
        type: "rect",
        rect: { x0: dragStart.x, y0: dragStart.y, x1: x, y1: y },
      });
    }
  }

  function handleMouseDown(e: React.MouseEvent<HTMLDivElement>) {
    const pt = getPixelFromEvent(e);
    if (roiMode === "rect") {
      setDragStart(pt);
      onRoiChange?.({
        type: "rect",
        rect: { x0: pt.x, y0: pt.y, x1: pt.x, y1: pt.y },
      });
    } else if (roiMode === "polygon") {
      const next = [...polyDraft, pt];
      setPolyDraft(next);
      if (next.length >= 3) {
        onRoiChange?.({ type: "polygon", polygon: next });
      }
    } else {
      onPixelClick?.(pt.x, pt.y);
    }
  }

  function handleMouseUp() {
    if (roiMode === "rect") setDragStart(null);
  }

  const gradCss = COLORMAPS[colormap]
    .map(
      (c, i, arr) =>
        `rgb(${c[0]},${c[1]},${c[2]}) ${Math.round((i / (arr.length - 1)) * 100)}%`
    )
    .join(", ");

  const aspect = width > 0 && height > 0 ? `${width} / ${height}` : "4 / 3";

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-2 text-[11px] text-slate-600" dir="ltr">
        <span className="font-mono font-medium text-slate-700">
          {crs} · {width}×{height} px ({Math.abs(affineTransform[0]).toFixed(0)}m)
        </span>
        {label && <span className="font-medium text-teal-800">{label}</span>}
      </div>

      <div
        className="relative mx-auto w-full select-none overflow-hidden rounded-md border border-slate-300 bg-slate-100 shadow-inner"
        style={{ aspectRatio: aspect, maxHeight: maxHeightPx }}
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setHoverInfo(null)}
        onMouseDown={handleMouseDown}
        onMouseUp={handleMouseUp}
        onDoubleClick={() => {
          if (roiMode === "polygon" && polyDraft.length >= 3) {
            onRoiChange?.({ type: "polygon", polygon: polyDraft });
            setPolyDraft([]);
          }
        }}
      >
        <canvas
          ref={canvasRef}
          width={width}
          height={height}
          className="h-full w-full cursor-crosshair"
          style={{ imageRendering: "pixelated" }}
        />

        {/* Crisp SVG overlay for ROI & selected pixel */}
        <svg
          className="pointer-events-none absolute inset-0 h-full w-full"
          viewBox={`0 0 ${width} ${height}`}
          preserveAspectRatio="none"
        >
          {/* Subtle UTM coordinate gridlines */}
          {[0.25, 0.5, 0.75].map((f) => (
            <React.Fragment key={f}>
              <line
                x1={width * f}
                y1={0}
                x2={width * f}
                y2={height}
                stroke="rgba(255,255,255,0.22)"
                strokeWidth={0.12}
              />
              <line
                x1={0}
                y1={height * f}
                x2={width}
                y2={height * f}
                stroke="rgba(255,255,255,0.22)"
                strokeWidth={0.12}
              />
            </React.Fragment>
          ))}

          {/* ROI rectangle */}
          {roi?.type === "rect" && roi.rect && (
            <rect
              x={Math.min(roi.rect.x0, roi.rect.x1)}
              y={Math.min(roi.rect.y0, roi.rect.y1)}
              width={Math.abs(roi.rect.x1 - roi.rect.x0) + 1}
              height={Math.abs(roi.rect.y1 - roi.rect.y0) + 1}
              fill="rgba(15, 118, 110, 0.16)"
              stroke="#0f766e"
              strokeWidth={0.45}
              strokeDasharray="0.9 0.5"
            />
          )}

          {/* ROI polygon */}
          {(polyDraft.length > 0 || (roi?.type === "polygon" && roi.polygon)) && (
            <polygon
              points={(polyDraft.length > 0 ? polyDraft : roi?.polygon ?? [])
                .map((p) => `${p.x + 0.5},${p.y + 0.5}`)
                .join(" ")}
              fill="rgba(29, 78, 216, 0.16)"
              stroke="#1d4ed8"
              strokeWidth={0.42}
            />
          )}

          {/* Selected pixel probe crosshair */}
          {selectedPixel && (
            <g>
              <rect
                x={selectedPixel.x}
                y={selectedPixel.y}
                width={1}
                height={1}
                fill="none"
                stroke="#facc15"
                strokeWidth={0.35}
              />
              <circle
                cx={selectedPixel.x + 0.5}
                cy={selectedPixel.y + 0.5}
                r={0.85}
                fill="none"
                stroke="#0f172a"
                strokeWidth={0.18}
              />
            </g>
          )}
        </svg>
      </div>

      {/* Colorbar legend for scalar maps */}
      {scalar && (
        <div className="flex flex-col gap-1" dir="ltr">
          <div
            className="h-2.5 w-full rounded border border-slate-300"
            style={{ background: `linear-gradient(to right, ${gradCss})` }}
          />
          <div className="flex justify-between font-mono text-[10px] text-slate-600 tabular-nums">
            <span>
              {minVal.toFixed(4)} {unit}
            </span>
            <span>
              {((minVal + maxVal) / 2).toFixed(4)} {unit}
            </span>
            <span>
              {maxVal.toFixed(4)} {unit}
            </span>
          </div>
        </div>
      )}

      {/* Live coordinate readout bar */}
      <div
        className="flex min-h-[24px] flex-wrap items-center justify-between gap-2 rounded border border-slate-200 bg-slate-50 px-2.5 py-1 font-mono text-[10px] text-slate-600"
        dir="ltr"
      >
        {hoverInfo ? (
          <>
            <span>
              px({hoverInfo.x}, {hoverInfo.y}) · E {hoverInfo.geoX.toFixed(0)}m, N{" "}
              {hoverInfo.geoY.toFixed(0)}m
            </span>
            <span className="font-semibold text-teal-800">
              {hoverInfo.val !== null ? `val: ${hoverInfo.val.toFixed(5)} ${unit}` : ""}{" "}
              {hoverInfo.maskCode === 1
                ? "[CLOUD]"
                : hoverInfo.maskCode === 2
                ? "[SHADOW]"
                : hoverInfo.maskCode === 3
                ? "[NODATA]"
                : "[VALID]"}
            </span>
          </>
        ) : (
          <span className="text-slate-400">
            Hover for UTM coordinates · Click pixel to inspect spectrum & invert
          </span>
        )}
      </div>
    </div>
  );
}
