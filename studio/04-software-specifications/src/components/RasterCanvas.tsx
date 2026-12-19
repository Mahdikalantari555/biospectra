"use client";
import React, { useEffect, useMemo, useRef, useState } from "react";

export type RoiT = { type: "none" } | { type: "rect"; rect: [number, number, number, number] } | { type: "polygon"; polygon: [number, number][] };

export function viridis(t: number): [number, number, number] {
  const c = [
    [68, 1, 84],
    [59, 82, 139],
    [33, 145, 140],
    [94, 201, 98],
    [253, 231, 37],
  ];
  const x = Math.min(1, Math.max(0, t)) * 4;
  const i = Math.min(3, Math.floor(x));
  const f = x - i;
  return [0, 1, 2].map((k) => c[i][k] + (c[i + 1][k] - c[i][k]) * f) as [number, number, number];
}
export function diverging(t: number): [number, number, number] {
  // blue (negative) – white – red (positive)
  const x = Math.min(1, Math.max(0, t)) * 2 - 1;
  return x < 0 ? [255 + x * 190, 255 + x * 150, 255 - x * 0 - 0 * x] : [255 - x * 40, 255 - x * 200, 255 - x * 200];
}

interface Props {
  width: number;
  height: number;
  /** native-pixel size / grid size */
  factor?: number;
  rgb?: Uint8Array;
  scalar?: Float32Array;
  vmin?: number;
  vmax?: number;
  cmap?: "viridis" | "diverging";
  nodata?: number;
  status?: Uint8Array;
  overlay?: boolean;
  roi?: RoiT;
  tool?: "pixel" | "rect" | "polygon";
  onPixel?: (x: number, y: number) => void;
  onRoi?: (r: RoiT) => void;
  marker?: { x: number; y: number } | null;
  maxWidth?: number;
}

export function RasterCanvas(p: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const f = p.factor ?? 1;
  const [drag, setDrag] = useState<[number, number, number, number] | null>(null);
  const [poly, setPoly] = useState<[number, number][]>([]);
  const [hover, setHover] = useState<[number, number] | null>(null);

  const image = useMemo(() => {
    const n = p.width * p.height;
    const d = new Uint8ClampedArray(n * 4);
    for (let i = 0; i < n; i++) {
      let r = 40;
      let g = 40;
      let b = 40;
      const ok = p.scalar ? p.scalar[i] !== p.nodata && Number.isFinite(p.scalar[i]) : true;
      if (p.rgb) {
        r = p.rgb[i * 3];
        g = p.rgb[i * 3 + 1];
        b = p.rgb[i * 3 + 2];
      } else if (p.scalar && ok) {
        const t = (p.scalar[i] - (p.vmin ?? 0)) / Math.max((p.vmax ?? 1) - (p.vmin ?? 0), 1e-12);
        [r, g, b] = p.cmap === "diverging" ? diverging(t) : viridis(t);
      }
      if (p.status && p.overlay !== false) {
        const s = p.status[i];
        if (s === 0) [r, g, b] = [30, 30, 30];
        else if (s === 1) [r, g, b] = [r * 0.3 + 255 * 0.7, g * 0.3, b * 0.3 + 200 * 0.7];
        else if (s === 2) [r, g, b] = [r * 0.3 + 255 * 0.7, g * 0.3 + 140 * 0.7, b * 0.3];
        else if (s === 3) [r, g, b] = [r * 0.35, g * 0.35, b * 0.35];
      } else if (p.scalar && !ok) [r, g, b] = [230, 230, 230];
      d[i * 4] = r;
      d[i * 4 + 1] = g;
      d[i * 4 + 2] = b;
      d[i * 4 + 3] = 255;
    }
    return new ImageData(d, p.width, p.height);
  }, [p.width, p.height, p.rgb, p.scalar, p.vmin, p.vmax, p.cmap, p.nodata, p.status, p.overlay]);

  const scale = Math.max(1, Math.floor((p.maxWidth ?? 620) / p.width));
  const cw = p.width * scale;
  const ch = p.height * scale;

  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const off = document.createElement("canvas");
    off.width = p.width;
    off.height = p.height;
    off.getContext("2d")!.putImageData(image, 0, 0);
    const ctx = c.getContext("2d")!;
    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, cw, ch);
    ctx.drawImage(off, 0, 0, cw, ch);
    const s = scale / f;
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = "#22d3ee";
    ctx.fillStyle = "rgba(34,211,238,0.12)";
    const roi = p.roi;
    if (roi?.type === "rect") {
      const [x0, y0, x1, y1] = roi.rect;
      ctx.strokeRect(Math.min(x0, x1) * s, Math.min(y0, y1) * s, Math.abs(x1 - x0) * s, Math.abs(y1 - y0) * s);
    } else if (roi?.type === "polygon") {
      ctx.beginPath();
      roi.polygon.forEach(([x, y], i) => (i ? ctx.lineTo(x * s, y * s) : ctx.moveTo(x * s, y * s)));
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    }
    if (drag) {
      ctx.strokeStyle = "#facc15";
      ctx.strokeRect(Math.min(drag[0], drag[2]) * scale, Math.min(drag[1], drag[3]) * scale, Math.abs(drag[2] - drag[0]) * scale, Math.abs(drag[3] - drag[1]) * scale);
    }
    if (poly.length) {
      ctx.strokeStyle = "#facc15";
      ctx.beginPath();
      poly.forEach(([x, y], i) => (i ? ctx.lineTo(x * scale, y * scale) : ctx.moveTo(x * scale, y * scale)));
      ctx.stroke();
    }
    if (p.marker) {
      const mx = (p.marker.x / f) * scale + scale / 2;
      const my = (p.marker.y / f) * scale + scale / 2;
      ctx.strokeStyle = "#fff";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(mx, my, 7, 0, Math.PI * 2);
      ctx.stroke();
      ctx.strokeStyle = "#e11d48";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.arc(mx, my, 7, 0, Math.PI * 2);
      ctx.moveTo(mx - 11, my);
      ctx.lineTo(mx + 11, my);
      ctx.moveTo(mx, my - 11);
      ctx.lineTo(mx, my + 11);
      ctx.stroke();
    }
  }, [image, p.roi, p.marker, drag, poly, scale, cw, ch, f, p.width, p.height]);

  const pos = (e: React.MouseEvent) => {
    const r = ref.current!.getBoundingClientRect();
    return [((e.clientX - r.left) / r.width) * p.width, ((e.clientY - r.top) / r.height) * p.height] as [number, number];
  };
  const tool = p.tool ?? "pixel";

  return (
    <div className="inline-block max-w-full">
      <canvas
        ref={ref}
        width={cw}
        height={ch}
        className="max-w-full cursor-crosshair rounded border border-slate-400 bg-slate-200"
        style={{ imageRendering: "pixelated" }}
        onMouseMove={(e) => {
          const [x, y] = pos(e);
          setHover([Math.floor(x * f), Math.floor(y * f)]);
          if (drag) setDrag([drag[0], drag[1], x, y]);
        }}
        onMouseLeave={() => setHover(null)}
        onMouseDown={(e) => {
          if (tool === "rect") {
            const [x, y] = pos(e);
            setDrag([x, y, x, y]);
          }
        }}
        onMouseUp={(e) => {
          if (tool === "rect" && drag) {
            const [x, y] = pos(e);
            if (Math.abs(x - drag[0]) > 0.5 && Math.abs(y - drag[1]) > 0.5) p.onRoi?.({ type: "rect", rect: [Math.round(drag[0] * f), Math.round(drag[1] * f), Math.round(x * f), Math.round(y * f)] });
            setDrag(null);
          }
        }}
        onClick={(e) => {
          const [x, y] = pos(e);
          if (tool === "pixel") p.onPixel?.(Math.min(Math.floor(x * f), Math.floor(p.width * f) - 1), Math.min(Math.floor(y * f), Math.floor(p.height * f) - 1));
          else if (tool === "polygon") setPoly((q) => [...q, [x, y]]);
        }}
        onDoubleClick={() => {
          if (tool === "polygon" && poly.length >= 3) {
            p.onRoi?.({ type: "polygon", polygon: poly.map(([x, y]) => [Math.round(x * f), Math.round(y * f)] as [number, number]) });
          }
          setPoly([]);
        }}
      />
      <div className="mt-0.5 flex justify-between font-mono text-[10.5px] text-slate-500">
        <span>{hover ? `col ${hover[0]}, row ${hover[1]}` : "hover for pixel coordinates"}</span>
        <span>{tool === "polygon" ? "click = vertex · double-click = close" : tool === "rect" ? "drag = rectangle" : "click = select pixel"}</span>
      </div>
    </div>
  );
}

export function b64ToU8(s: string): Uint8Array {
  const bin = atob(s);
  const u = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  return u;
}
