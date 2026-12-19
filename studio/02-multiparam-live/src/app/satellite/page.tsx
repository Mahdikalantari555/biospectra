"use client";

import React, { useEffect, useMemo, useRef, useState, useCallback } from "react";
import {
  Upload,
  Play,
  Pause,
  Download,
  RefreshCw,
  Map as MapIcon,
  Info,
  Eye,
  Layers,
  Square,
  MousePointer2,
  Target,
} from "lucide-react";
import { cn, fmt } from "@/lib/utils";
import { S2_BANDS, S2_BAND_ORDER, PARAM_COLORS, PARAM_RANGES } from "@/lib/constants";

type MapProduct =
  | "false_color"
  | "true_color"
  | "NDVI"
  | "Cab"
  | "Cw"
  | "Cm"
  | "LAI"
  | "ALA"
  | "N"
  | "RMSE"
  | "uncertainty";

const PRODUCTS: { key: MapProduct; label: string; unit?: string; cmap?: string; diverging?: boolean }[] = [
  { key: "false_color", label: "False color (NIR-R-G)" },
  { key: "true_color", label: "True color (R-G-B)" },
  { key: "NDVI", label: "NDVI" },
  { key: "Cab", label: "Chlorophyll (Cab)", unit: "µg/cm²" },
  { key: "Cw", label: "Water content (Cw)", unit: "g/cm²" },
  { key: "Cm", label: "Dry matter (Cm)", unit: "g/cm²" },
  { key: "LAI", label: "LAI", unit: "m²/m²" },
  { key: "ALA", label: "Avg. leaf angle", unit: "°" },
  { key: "N", label: "Leaf structure N" },
  { key: "RMSE", label: "Inversion RMSE" },
  { key: "uncertainty", label: "Uncertainty (σ)" },
];

// Synthetic scene for demo
function generateSyntheticScene(width = 180, height = 140) {
  const c = document.createElement("canvas");
  c.width = width; c.height = height;
  const ctx = c.getContext("2d")!;
  // Create structured landscape: forest block, agricultural fields, water, bare
  const bands: number[][][] = [];
  for (let b = 0; b < S2_BAND_ORDER.length; b++) bands.push(Array.from({ length: height }, () => new Array(width).fill(0)));
  // Generate multiple classes with smooth gradient
  const cx = width / 2;
  const cy = height / 2;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      // Per-pixel parameters
      const nx = x / width;
      const ny = y / height;
      // Some spatial structure
      const dx = (x - cx) / width;
      const dy = (y - cy) / height;
      const radial = Math.sqrt(dx*dx + dy*dy);
      const field = Math.sin(nx * 12) * Math.cos(ny * 10) > 0 ? 1 : 0;
      // Classes
      let Cab, Cw, Cm, LAI, ALA, N;
      if (radial < 0.25) {
        // Water body
        Cab = 2; Cw = 0.045; Cm = 0.002; LAI = 0.05; ALA = 55; N = 1.4;
      } else if (ny < 0.3) {
        // Dense forest top
        Cab = 55 + (Math.random() - 0.5) * 8;
        Cw = 0.022 + (Math.random() - 0.5) * 0.003;
        Cm = 0.011 + (Math.random() - 0.5) * 0.002;
        LAI = 4.5 + (Math.random() - 0.5) * 1.2;
        ALA = 52 + (Math.random() - 0.5) * 6;
        N = 1.8 + (Math.random() - 0.5) * 0.3;
      } else if (ny > 0.7) {
        // Bare/sparse bottom
        Cab = 8 + (Math.random() - 0.5) * 4;
        Cw = 0.006 + (Math.random() - 0.5) * 0.002;
        Cm = 0.006 + (Math.random() - 0.5) * 0.002;
        LAI = 0.4 + (Math.random() - 0.5) * 0.2;
        ALA = 60 + (Math.random() - 0.5) * 8;
        N = 1.4;
      } else {
        // Agricultural fields middle
        const f = field;
        Cab = (f ? 45 : 25) + (Math.random() - 0.5) * 6;
        Cw = (f ? 0.02 : 0.012) + (Math.random() - 0.5) * 0.002;
        Cm = 0.009 + (Math.random() - 0.5) * 0.002;
        LAI = (f ? 3.2 : 1.6) + (Math.random() - 0.5) * 0.6;
        ALA = 57 + (Math.random() - 0.5) * 6;
        N = 1.6 + (Math.random() - 0.5) * 0.2;
      }
      // Generate Sentinel-like reflectance using simple vegetation index proxies
      // Very rough but plausible (using LUT-style values for each parameter combination)
      // Red (B4): decreases with LAI and Cab
      const B2 = 0.03 + 0.06 * Math.exp(-0.4 * LAI) + 0.0001 * Cab;
      const B3 = 0.05 + 0.07 * Math.exp(-0.35 * LAI) - 0.0004 * Cab + 0.04 * Math.exp(-120 * Cw);
      const B4 = 0.22 * Math.exp(-0.06 * Cab) + 0.02 * Math.exp(-0.5 * LAI) + 0.03;
      const B5 = 0.08 + 0.15 * Math.exp(-0.5 * LAI) + 0.0003 * Cab;
      const B6 = 0.10 + 0.20 * LAI / (LAI + 1) - 0.05 * (Cw - 0.015) * 20;
      const B7 = 0.12 + 0.26 * LAI / (LAI + 1) - 0.07 * (Cw - 0.015) * 20;
      const B8 = 0.12 + 0.38 * (1 - Math.exp(-0.5 * LAI)) - 0.1 * Cw * 20;
      const B8a = 0.12 + 0.40 * (1 - Math.exp(-0.45 * LAI)) - 0.09 * Cw * 20;
      const B11 = 0.35 - 0.30 * Math.exp(-0.35 * LAI) - 2 * Cw + 0.02 * N;
      const B12 = 0.20 - 0.15 * Math.exp(-0.3 * LAI) - 1.5 * Cw;
      const all = [B2, B3, B4, B5, B6, B7, B8, B8a, B11, B12].map(v => Math.max(0, Math.min(0.6, v + (Math.random() - 0.5) * 0.008)));
      for (let i = 0; i < S2_BAND_ORDER.length; i++) bands[i][y][x] = all[i];
    }
  }
  return { width, height, bands };
}

type Scene = {
  width: number;
  height: number;
  bands: number[][][]; // [band][y][x]
  // Inversion results: [y][x]
  products: Partial<Record<MapProduct, number[][]>>;
  params?: Partial<Record<string, number[][]>>;
  inverted?: boolean;
  roi?: { x0: number; y0: number; x1: number; y1: number } | null;
};

function colormap(v: number, vmin: number, vmax: number, cmap: "viridis" | "rdbu" | "greys" | "reds" | "blues" | "custom"): [number, number, number] {
  const t = Math.max(0, Math.min(1, (v - vmin) / (vmax - vmin)));
  if (cmap === "greys") {
    const g = Math.round(255 * (0.05 + 0.9 * t));
    return [g, g, g];
  }
  if (cmap === "reds") {
    return [Math.round(80 + 175 * t), Math.round(40 + 60 * (1 - t)), Math.round(50 + 40 * (1 - t))];
  }
  if (cmap === "blues") {
    return [Math.round(30 + 50 * (1 - t)), Math.round(80 + 100 * (1 - t)), Math.round(120 + 135 * t)];
  }
  if (cmap === "rdbu") {
    // diverging red-white-blue
    if (t < 0.5) {
      const s = t * 2;
      return [Math.round(220 - 40 * s), Math.round(60 + 160 * s), Math.round(60 + 180 * s)];
    } else {
      const s = (t - 0.5) * 2;
      return [Math.round(180 - 150 * s), Math.round(220 - 130 * s), Math.round(240 - 40 * s)];
    }
  }
  // "viridis"-like perceptual
  const stops: [number, [number, number, number]][] = [
    [0.0, [68, 1, 84]],
    [0.25, [59, 82, 139]],
    [0.5, [33, 145, 140]],
    [0.75, [94, 201, 98]],
    [1.0, [253, 231, 37]],
  ];
  for (let i = 0; i < stops.length - 1; i++) {
    const [t0, c0] = stops[i];
    const [t1, c1] = stops[i + 1];
    if (t >= t0 && t <= t1) {
      const f = (t - t0) / (t1 - t0);
      return [
        Math.round(c0[0] + (c1[0] - c0[0]) * f),
        Math.round(c0[1] + (c1[1] - c0[1]) * f),
        Math.round(c0[2] + (c1[2] - c0[2]) * f),
      ];
    }
  }
  return [255, 255, 255];
}

function renderScene(scene: Scene, product: MapProduct, maskNDVI: number | null): ImageData | null {
  const { width, height, bands, products, params } = scene;
  const canvas = document.createElement("canvas");
  canvas.width = width; canvas.height = height;
  const ctx = canvas.getContext("2d")!;
  const img = ctx.createImageData(width, height);
  const idx = (name: typeof S2_BAND_ORDER[number]) => S2_BAND_ORDER.indexOf(name);
  const B4 = bands[idx("B4")], B8 = bands[idx("B8")], B2 = bands[idx("B2")], B3 = bands[idx("B3")];
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const idx = (y * width + x) * 4;
      const ndvi = (B8[y][x] - B4[y][x]) / (B8[y][x] + B4[y][x] + 1e-9);
      const masked = maskNDVI !== null && ndvi < maskNDVI;
      let r = 0, g = 0, bl = 0, alpha = 255;
      if (product === "false_color") {
        r = Math.round(255 * Math.min(1, B8[y][x] * 2.2));
        g = Math.round(255 * Math.min(1, B4[y][x] * 3.0));
        bl = Math.round(255 * Math.min(1, B3[y][x] * 3.2));
      } else if (product === "true_color") {
        r = Math.round(255 * Math.min(1, B4[y][x] * 3.5));
        g = Math.round(255 * Math.min(1, B3[y][x] * 3.8));
        bl = Math.round(255 * Math.min(1, B2[y][x] * 4.2));
      } else if (product === "NDVI") {
        [r, g, bl] = colormap(ndvi, -0.2, 1.0, "viridis");
      } else {
        // Param map
        let v: number | undefined;
        let vmin = 0, vmax = 1;
        let cmap: any = "viridis";
        if (product === "Cab") {
          v = params?.Cab?.[y]?.[x] ?? products?.Cab?.[y]?.[x];
          vmin = 0; vmax = 80;
        } else if (product === "Cw") {
          v = params?.Cw?.[y]?.[x] ?? products?.Cw?.[y]?.[x];
          vmin = 0.005; vmax = 0.04;
        } else if (product === "Cm") {
          v = params?.Cm?.[y]?.[x] ?? products?.Cm?.[y]?.[x];
          vmin = 0.002; vmax = 0.02;
        } else if (product === "LAI") {
          v = params?.LAI?.[y]?.[x] ?? products?.LAI?.[y]?.[x];
          vmin = 0; vmax = 6;
        } else if (product === "ALA") {
          v = params?.ALA?.[y]?.[x] ?? products?.ALA?.[y]?.[x];
          vmin = 20; vmax = 80;
        } else if (product === "N") {
          v = params?.N?.[y]?.[x] ?? products?.N?.[y]?.[x];
          vmin = 1; vmax = 3;
        } else if (product === "RMSE") {
          v = products?.RMSE?.[y]?.[x];
          vmin = 0; vmax = 0.05; cmap = "reds";
        } else if (product === "uncertainty") {
          v = products?.uncertainty?.[y]?.[x];
          vmin = 0; vmax = 0.5; cmap = "reds";
        }
        if (v !== undefined && isFinite(v)) [r, g, bl] = colormap(v, vmin, vmax, cmap);
        else { r = 30; g = 30; bl = 40; }
      }
      if (masked) {
        // mask non-vegetation with crosshatch / dark
        r = Math.round(r * 0.25);
        g = Math.round(g * 0.25);
        bl = Math.round(bl * 0.25);
      }
      img.data[idx] = r;
      img.data[idx + 1] = g;
      img.data[idx + 2] = bl;
      img.data[idx + 3] = alpha;
    }
  }
  return img;
}

export default function SatelliteLab() {
  const [scene, setScene] = useState<Scene | null>(null);
  const [product, setProduct] = useState<MapProduct>("false_color");
  const [method, setMethod] = useState<"lut" | "rf">("rf");
  const [maskNDVI, setMaskNDVI] = useState<number | null>(0.2);
  const [inverting, setInverting] = useState(false);
  const [progress, setProgress] = useState(0);
  const [hoverInfo, setHoverInfo] = useState<{ x: number; y: number; values: Record<string, number> } | null>(null);
  const [roiActive, setRoiActive] = useState(false);
  const [roi, setRoi] = useState<{ x0: number; y0: number; x1: number; y1: number } | null>(null);
  const [dragStart, setDragStart] = useState<{ x: number; y: number } | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const overlayRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);

  // Generate demo scene on mount
  useEffect(() => {
    const s = generateSyntheticScene(220, 160);
    setScene({ width: s.width, height: s.height, bands: s.bands, products: {}, params: {} });
  }, []);

  // Render current product
  useEffect(() => {
    if (!scene || !canvasRef.current) return;
    const img = renderScene(scene, product, maskNDVI);
    if (!img) return;
    const ctx = canvasRef.current.getContext("2d")!;
    canvasRef.current.width = img.width;
    canvasRef.current.height = img.height;
    ctx.putImageData(img, 0, 0);
  }, [scene, product, maskNDVI]);

  // Draw ROI overlay
  useEffect(() => {
    const canvas = overlayRef.current;
    if (!canvas || !scene) return;
    canvas.width = scene.width;
    canvas.height = scene.height;
    const ctx = canvas.getContext("2d")!;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const r = roi ?? (dragStart ? { x0: dragStart.x, y0: dragStart.y, x1: dragStart.x, y1: dragStart.y } : null);
    if (r) {
      const x0 = Math.min(r.x0, r.x1);
      const x1 = Math.max(r.x0, r.x1);
      const y0 = Math.min(r.y0, r.y1);
      const y1 = Math.max(r.y0, r.y1);
      ctx.strokeStyle = "#22d3ee";
      ctx.lineWidth = 1.5;
      ctx.setLineDash([4, 3]);
      ctx.strokeRect(x0 + 0.5, y0 + 0.5, x1 - x0, y1 - y0);
      ctx.fillStyle = "rgba(34, 211, 238, 0.08)";
      ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
      ctx.setLineDash([]);
      // Handles
      ctx.fillStyle = "#22d3ee";
      [[x0, y0], [x1, y0], [x0, y1], [x1, y1]].forEach(([hx, hy]) => {
        ctx.beginPath(); ctx.arc(hx, hy, 3, 0, Math.PI * 2); ctx.fill();
      });
    }
  }, [roi, dragStart, scene]);

  const generateScene = () => {
    const s = generateSyntheticScene(220, 160);
    setScene({ width: s.width, height: s.height, bands: s.bands, products: {}, params: {} });
    setRoi(null);
  };

  const getPixelFromEvent = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current!;
    const rect = canvas.getBoundingClientRect();
    const x = Math.floor(((e.clientX - rect.left) / rect.width) * canvas.width);
    const y = Math.floor(((e.clientY - rect.top) / rect.height) * canvas.height);
    return {
      x: Math.max(0, Math.min(canvas.width - 1, x)),
      y: Math.max(0, Math.min(canvas.height - 1, y)),
    };
  };

  const handleMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!scene) return;
    const { x, y } = getPixelFromEvent(e);
    if (x < 0 || y < 0 || x >= scene.width || y >= scene.height) {
      setHoverInfo(null);
      return;
    }
    if (roiActive && dragStart) {
      setRoi({ x0: dragStart.x, y0: dragStart.y, x1: x, y1: y });
    }
    const bIdx = S2_BAND_ORDER.map((_, i) => i);
    const vals: Record<string, number> = {};
    S2_BAND_ORDER.forEach((bn, i) => {
      vals[bn] = scene.bands[i][y][x];
    });
    const b8 = vals.B8, b4 = vals.B4;
    vals.NDVI = (b8 - b4) / (b8 + b4 + 1e-9);
    // Include retrieved params if available
    for (const p of ["Cab", "Cw", "Cm", "LAI", "ALA", "N", "RMSE"]) {
      const arr = (scene.params as any)?.[p] ?? (scene.products as any)?.[p];
      if (arr && arr[y]?.[x] !== undefined) vals[p] = arr[y][x];
    }
    setHoverInfo({ x, y, values: vals });
  };

  const handleDown = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!roiActive) return;
    const { x, y } = getPixelFromEvent(e);
    setDragStart({ x, y });
    setRoi({ x0: x, y0: y, x1: x, y1: y });
  };

  const handleUp = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!roiActive) return;
    setDragStart(null);
    if (roi) {
      const w = Math.abs(roi.x1 - roi.x0);
      const h = Math.abs(roi.y1 - roi.y0);
      if (w < 4 || h < 4) setRoi(null);
    }
    setRoiActive(false);
  };

  const runInversion = useCallback(async () => {
    if (!scene) return;
    setInverting(true);
    setProgress(0);
    try {
      // Build pixel array: if ROI, only those; else full scene (subsample)
      let pixels: { x: number; y: number; spectrum: number[] }[] = [];
      let x0 = 0, y0 = 0, x1 = scene.width, y1 = scene.height;
      if (roi) {
        x0 = Math.max(0, Math.min(roi.x0, roi.x1));
        y0 = Math.max(0, Math.min(roi.y0, roi.y1));
        x1 = Math.min(scene.width, Math.max(roi.x0, roi.x1));
        y1 = Math.min(scene.height, Math.max(roi.y0, roi.y1));
      }
      for (let y = y0; y < y1; y++) {
        for (let x = x0; x < x1; x++) {
          // Skip masked
          const ndvi = (scene.bands[6][y][x] - scene.bands[2][y][x]) / (scene.bands[6][y][x] + scene.bands[2][y][x] + 1e-9);
          if (maskNDVI !== null && ndvi < maskNDVI) continue;
          const spectrum = scene.bands.map((B) => B[y][x]);
          pixels.push({ x, y, spectrum });
        }
      }
      // Chunk into batches of 512
      const chunkSize = 512;
      const results: Record<string, number[][]> = {
        Cab: Array.from({ length: scene.height }, () => new Array(scene.width).fill(NaN)),
        Cw: Array.from({ length: scene.height }, () => new Array(scene.width).fill(NaN)),
        Cm: Array.from({ length: scene.height }, () => new Array(scene.width).fill(NaN)),
        LAI: Array.from({ length: scene.height }, () => new Array(scene.width).fill(NaN)),
        ALA: Array.from({ length: scene.height }, () => new Array(scene.width).fill(NaN)),
        N: Array.from({ length: scene.height }, () => new Array(scene.width).fill(NaN)),
        RMSE: Array.from({ length: scene.height }, () => new Array(scene.width).fill(NaN)),
        uncertainty: Array.from({ length: scene.height }, () => new Array(scene.width).fill(NaN)),
      };
      const total = pixels.length;
      for (let i = 0; i < pixels.length; i += chunkSize) {
        const chunk = pixels.slice(i, i + chunkSize);
        const spectra = chunk.map((p) => p.spectrum);
        const r = await fetch("/api/prosail/batch-invert", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ pixels: spectra, method, kwargs: method === "lut" ? { k: 20 } : {} }),
        });
        const data = await r.json();
        const res = data.result;
        for (let j = 0; j < chunk.length; j++) {
          const { x, y } = chunk[j];
          results.Cab[y][x] = res.Cab[j];
          results.Cw[y][x] = res.Cw[j];
          results.Cm[y][x] = res.Cm[j];
          results.LAI[y][x] = res.LAI[j];
          results.ALA[y][x] = res.ALA[j];
          results.N[y][x] = res.N[j];
          if (res.rmse) results.RMSE[y][x] = res.rmse[j];
          if (res.uncertainty) results.uncertainty[y][x] = res.uncertainty[j];
        }
        setProgress(Math.min(100, Math.round(((i + chunk.length) / total) * 100)));
        // Yield to UI
        await new Promise((r) => setTimeout(r, 0));
      }
      setScene((s) => s ? { ...s, products: results as any, params: results as any, inverted: true, roi } : s);
    } finally {
      setInverting(false);
    }
  }, [scene, method, maskNDVI, roi]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    alert(
      "GeoTIFF upload is enabled in the UI, but this demo uses a synthetic scene. " +
      "For production use, GeoTIFF parsing would use geotiff.js to read individual " +
      "Sentinel-2 bands, resample to common grid, and stack them for inversion. " +
      `(Selected: ${files[0].name})`
    );
  };

  // Stats for current ROI / whole image
  const stats = useMemo(() => {
    if (!scene?.inverted) return null;
    const px: number[][] = [];
    for (let y = 0; y < scene.height; y++) {
      for (let x = 0; x < scene.width; x++) {
        if (roi) {
          if (x < Math.min(roi.x0, roi.x1) || x > Math.max(roi.x0, roi.x1)) continue;
          if (y < Math.min(roi.y0, roi.y1) || y > Math.max(roi.y0, roi.y1)) continue;
        }
        const lai = (scene.params as any)?.LAI?.[y]?.[x];
        if (lai !== undefined && isFinite(lai)) px.push([x, y]);
      }
    }
    if (!px.length) return null;
    const out: Record<string, { mean: number; std: number; min: number; max: number }> = {};
    for (const p of ["Cab", "Cw", "Cm", "LAI", "ALA", "N"]) {
      const vals = px.map(([x, y]) => (scene.params as any)[p][y][x]).filter((v) => isFinite(v));
      if (!vals.length) continue;
      const mean = vals.reduce((a, b) => a + b, 0) / vals.length;
      const std = Math.sqrt(vals.reduce((a, b) => a + (b - mean) ** 2, 0) / vals.length);
      out[p] = { mean, std, min: Math.min(...vals), max: Math.max(...vals) };
    }
    return out;
  }, [scene, roi]);

  return (
    <div className="p-5 grid grid-cols-12 gap-4">
      {/* Left tool panel */}
      <div className="col-span-3 flex flex-col gap-3">
        <div className="panel p-4">
          <div className="text-[13px] font-bold flex items-center gap-2 mb-2">
            <MapIcon size={15} className="text-cyan-400" />
            Scene
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button className="btn text-xs justify-center" onClick={generateScene}>
              <RefreshCw size={13} /> Synthetic scene
            </button>
            <label className="btn text-xs justify-center cursor-pointer">
              <Upload size={13} /> GeoTIFF
              <input type="file" accept=".tif,.tiff" className="hidden" onChange={handleUpload} />
            </label>
          </div>
          {scene && (
            <div className="mt-3 text-[11px] text-[var(--text-faint)]">
              Scene: {scene.width}×{scene.height} px
              {roi && <div>ROI: {Math.abs(roi.x1 - roi.x0)}×{Math.abs(roi.y1 - roi.y0)} px</div>}
            </div>
          )}
        </div>

        <div className="panel p-4">
          <div className="text-[13px] font-bold flex items-center gap-2 mb-2">
            <Layers size={15} className="text-cyan-400" />
            Visualization
          </div>
          <div className="space-y-1.5">
            {PRODUCTS.map((p) => (
              <button
                key={p.key}
                onClick={() => setProduct(p.key)}
                className={cn(
                  "w-full text-left px-2.5 py-1.5 rounded text-[12px] flex items-center justify-between transition-colors",
                  product === p.key
                    ? "bg-cyan-500/20 text-cyan-200 border border-cyan-500/40"
                    : "hover:bg-white/5 text-[var(--text-muted)] border border-transparent"
                )}
              >
                <span>{p.label}</span>
                {p.unit && <span className="text-[10px] text-[var(--text-faint)]">{p.unit}</span>}
              </button>
            ))}
          </div>
        </div>

        <div className="panel p-4">
          <div className="text-[13px] font-bold flex items-center gap-2 mb-2">
            <Target size={15} className="text-cyan-400" />
            Inversion
          </div>
          <div className="space-y-2">
            <div>
              <div className="label mb-1">Algorithm</div>
              <div className="grid grid-cols-2 gap-1.5">
                {[
                  { k: "lut", label: "LUT (fast)" },
                  { k: "rf", label: "RF (instant)" },
                ].map((m) => (
                  <button
                    key={m.k}
                    onClick={() => setMethod(m.k as any)}
                    className={cn(
                      "btn text-[11px] py-1.5 justify-center",
                      method === m.k && "btn-primary"
                    )}
                  >
                    {m.label}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between">
                <div className="label">Vegetation mask (NDVI)</div>
                <label className="flex items-center gap-1 text-[10px] text-[var(--text-muted)]">
                  <input
                    type="checkbox"
                    checked={maskNDVI !== null}
                    onChange={(e) => setMaskNDVI(e.target.checked ? 0.2 : null)}
                    className="accent-cyan-500"
                  />
                  enabled
                </label>
              </div>
              {maskNDVI !== null && (
                <input
                  type="range"
                  min={-0.2}
                  max={0.8}
                  step={0.05}
                  value={maskNDVI}
                  onChange={(e) => setMaskNDVI(parseFloat(e.target.value))}
                  className="slider w-full"
                />
              )}
              {maskNDVI !== null && (
                <div className="mono text-[10px] text-right text-[var(--text-faint)]">
                  threshold = {maskNDVI.toFixed(2)}
                </div>
              )}
            </div>

            <button
              className="btn btn-primary w-full justify-center"
              onClick={runInversion}
              disabled={inverting || !scene}
            >
              {inverting ? <Pause size={13} /> : <Play size={13} />}
              {inverting ? `Inverting ${progress}%` : "Run pixel inversion"}
            </button>
            {inverting && (
              <div className="progress-bar">
                <div style={{ width: `${progress}%` }} />
              </div>
            )}

            <button
              className={cn(
                "btn w-full justify-center text-[11px]",
                roiActive && "btn-primary"
              )}
              onClick={() => {
                setRoiActive(!roiActive);
                setRoi(null);
              }}
            >
              <Square size={12} />
              {roiActive ? "Drawing ROI..." : "Select ROI"}
            </button>

            {roi && (
              <button
                className="btn btn-ghost w-full justify-center text-[11px]"
                onClick={() => setRoi(null)}
              >
                Clear ROI
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Main viewer */}
      <div className="col-span-6 flex flex-col gap-3">
        <div ref={containerRef} className="panel p-3 relative overflow-hidden">
          <div className="flex items-center justify-between mb-2 px-1">
            <div className="flex items-center gap-2">
              <Eye size={14} className="text-cyan-400" />
              <div className="text-[13px] font-semibold">
                {PRODUCTS.find((p) => p.key === product)?.label}
              </div>
              {scene?.inverted && (
                <span className="chip">
                  {Object.keys(scene.products ?? {}).length > 0 ? "inverted" : ""}
                </span>
              )}
            </div>
            <div className="text-[11px] text-[var(--text-faint)] mono">
              {roiActive ? "Click and drag to draw ROI" : "Hover for pixel info"}
            </div>
          </div>
          <div className="relative bg-black/20 rounded flex items-center justify-center p-2" style={{ minHeight: 480 }}>
            <div className="relative inline-block">
              <canvas
                ref={canvasRef}
                onMouseMove={handleMove}
                onMouseDown={handleDown}
                onMouseUp={handleUp}
                onMouseLeave={() => { setHoverInfo(null); setDragStart(null); }}
                className="pixel block border border-[var(--border)] rounded cursor-crosshair"
                style={{ imageRendering: "pixelated", width: 640, height: "auto" }}
              />
              <canvas
                ref={overlayRef}
                className="absolute inset-0 pointer-events-none"
                style={{ width: "100%", height: "100%" }}
              />
            </div>
          </div>
          {product !== "false_color" && product !== "true_color" && (
            <div className="mt-3 px-1">
              <ColorBar product={product} />
            </div>
          )}
        </div>
      </div>

      {/* Right info panel */}
      <div className="col-span-3 flex flex-col gap-3">
        <div className="panel p-4">
          <div className="text-[13px] font-bold mb-2 flex items-center gap-2">
            <Info size={14} className="text-cyan-400" />
            Pixel inspector
          </div>
          {hoverInfo ? (
            <div className="space-y-2">
              <div className="mono text-[11px] text-[var(--text-faint)]">
                x={hoverInfo.x}, y={hoverInfo.y}
              </div>
              <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                {S2_BAND_ORDER.map((bn) => (
                  <div key={bn} className="flex items-center justify-between">
                    <span className="flex items-center gap-1">
                      <span className="w-2 h-2 rounded-sm" style={{ background: S2_BANDS[bn].color }} />
                      <span className="text-[var(--text-muted)]">{bn}</span>
                    </span>
                    <span className="mono">{hoverInfo.values[bn].toFixed(3)}</span>
                  </div>
                ))}
              </div>
              <div className="border-t pt-2 mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                {["NDVI", "Cab", "Cw", "Cm", "LAI", "ALA", "N", "RMSE"].map((k) => {
                  const v = hoverInfo.values[k];
                  if (v === undefined) return null;
                  return (
                    <div key={k} className="flex items-center justify-between">
                      <span className="text-[var(--text-muted)]">{k}</span>
                      <span className="mono font-semibold" style={{ color: (PARAM_COLORS as any)[k] ?? "var(--accent)" }}>
                        {v > 1 ? v.toFixed(2) : v.toFixed(3)}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <div className="text-[11px] text-[var(--text-faint)] italic">
              Move cursor over the scene to inspect pixel values.
            </div>
          )}
        </div>

        <div className="panel p-4">
          <div className="text-[13px] font-bold mb-2">Statistics {roi ? "(ROI)" : scene?.inverted ? "(full scene)" : ""}</div>
          {stats ? (
            <div className="space-y-2">
              {Object.entries(stats).map(([p, s]) => {
                const unit =
                  p === "Cab" ? "µg/cm²" :
                  p === "Cw" || p === "Cm" ? "g/cm²" :
                  p === "LAI" ? "m²/m²" :
                  p === "ALA" ? "°" : "";
                return (
                  <div key={p}>
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="font-semibold" style={{ color: (PARAM_COLORS as any)[p] }}>{p}</span>
                      <span className="mono">{s.mean.toFixed(3)} ± {s.std.toFixed(3)} {unit}</span>
                    </div>
                    <div className="h-1.5 bg-[var(--border)] rounded mt-0.5 relative">
                      {(() => {
                        const [lo, hi] = (PARAM_RANGES as any)[p] ?? [s.min, s.max];
                        const pct = ((v: number) => ((v - lo) / (hi - lo)) * 100);
                        return (
                          <>
                            <div className="absolute h-full rounded opacity-40" style={{ left: `${pct(s.min)}%`, width: `${pct(s.max) - pct(s.min)}%`, background: (PARAM_COLORS as any)[p] }} />
                            <div className="absolute top-[-2px] w-0.5 h-3" style={{ left: `${pct(s.mean)}%`, background: (PARAM_COLORS as any)[p] }} />
                          </>
                        );
                      })()}
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="text-[11px] text-[var(--text-faint)] italic">
              Run inversion to view statistics.
            </div>
          )}
        </div>

        <div className="panel p-4 text-[11px] text-[var(--text-faint)] leading-relaxed">
          <div className="font-semibold text-[var(--text)] mb-1">About Sentinel-2</div>
          Sentinel-2 provides 10 m and 20 m multispectral imagery. This lab
          demonstrates pixel-wise PROSAIL inversion on a synthetic scene
          for Cab (chlorophyll), Cw (canopy water / EWT), Cm (dry matter),
          LAI, ALA, and N. The LUT method is robust to noise; RF is instant
          but constrained to LUT variability.
        </div>
      </div>
    </div>
  );
}

function ColorBar({ product }: { product: MapProduct }) {
  // Draw a simple colorbar in a canvas
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    c.width = 400; c.height = 18;
    const ctx = c.getContext("2d")!;
    let vmin = 0, vmax = 1, unit = "";
    let cmap: any = "viridis";
    switch (product) {
      case "NDVI": vmin = -0.2; vmax = 1; break;
      case "Cab": vmin = 0; vmax = 80; unit = "µg/cm²"; break;
      case "Cw": vmin = 0.005; vmax = 0.04; unit = "g/cm²"; break;
      case "Cm": vmin = 0.002; vmax = 0.02; unit = "g/cm²"; break;
      case "LAI": vmin = 0; vmax = 6; unit = "m²/m²"; break;
      case "ALA": vmin = 20; vmax = 80; unit = "°"; break;
      case "N": vmin = 1; vmax = 3; break;
      case "RMSE": vmin = 0; vmax = 0.05; cmap = "reds"; break;
      case "uncertainty": vmin = 0; vmax = 0.5; cmap = "reds"; break;
    }
    for (let i = 0; i < c.width; i++) {
      const v = vmin + (i / c.width) * (vmax - vmin);
      const [r, g, b] = colormap(v, vmin, vmax, cmap);
      ctx.fillStyle = `rgb(${r},${g},${b})`;
      ctx.fillRect(i, 0, 1, 10);
    }
    ctx.fillStyle = "var(--text-faint)";
    ctx.font = "10px monospace";
    ctx.fillText(vmin.toFixed(2), 0, 17);
    ctx.textAlign = "center";
    ctx.fillText(((vmin + vmax) / 2).toFixed(2), c.width / 2, 17);
    ctx.textAlign = "right";
    ctx.fillText(vmax.toFixed(2), c.width, 17);
  }, [product]);
  return (
    <div className="flex flex-col items-center">
      <canvas ref={ref} style={{ width: 360, maxWidth: "100%", imageRendering: "auto", height: 22 }} />
    </div>
  );
}
