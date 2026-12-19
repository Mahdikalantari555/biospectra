// Synthetic Sentinel-2 scene generation + tile-based LUT inversion (CPU-only).
import { forwardBands } from "./srf";
import { buildLUT, lutSearch } from "./inversion";
import { mulberry32 } from "./inversion";
import type { ConstraintSet, ProsailParams } from "./types";

export interface Scene {
  width: number;
  height: number;
  bands: number[][][]; // [band][row][col]
  truth: { Cw: number[][]; LAI: number[][]; Cab: number[][]; Cm: number[][] };
  crs: string;
  transform: [number, number, number, number, number, number];
  bounds: [number, number, number, number];
}

export function generateScene(width = 64, height = 64, seed = 42): Scene {
  const rng = mulberry32(seed);
  const Cw: number[][] = [], LAI: number[][] = [], Cab: number[][] = [], Cm: number[][] = [];
  const bands: number[][][] = Array.from({ length: 10 }, () =>
    Array.from({ length: height }, () => new Array(width).fill(0))
  );
  // smooth fields via sum of gaussians + noise
  const blobs: { cx: number; cy: number; r: number; amp: number }[] = [];
  for (let i = 0; i < 8; i++) blobs.push({ cx: rng() * width, cy: rng() * height, r: 8 + rng() * 18, amp: rng() });
  for (let y = 0; y < height; y++) {
    Cw.push([]); LAI.push([]); Cab.push([]); Cm.push([]);
    for (let x = 0; x < width; x++) {
      let f = 0;
      for (const b of blobs) {
        const d2 = ((x - b.cx) ** 2 + (y - b.cy) ** 2) / (b.r * b.r);
        f += b.amp * Math.exp(-d2);
      }
      f /= 4;
      const cw = 0.008 + 0.035 * Math.min(1, f + rng() * 0.12);
      const lai = 1.2 + 4.2 * Math.min(1, f * 0.9 + rng() * 0.1);
      const cab = 18 + 55 * Math.min(1, f + rng() * 0.15);
      const cm = 0.004 + 0.012 * Math.min(1, f * 0.7 + rng() * 0.2);
      Cw[y].push(cw); LAI[y].push(lai); Cab[y].push(cab); Cm[y].push(cm);
      const p: ProsailParams = {
        N: 1.5, Cab: cab, Car: 8, Cw: cw, Cm: cm, LAI: lai, ALA: 45,
        hotspot: 0.1, tts: 35, tto: 10, psi: 0, Rsoil: 1.0,
      };
      const b = forwardBands(p);
      for (let bi = 0; bi < 10; bi++) bands[bi][y][x] = b[bi];
    }
  }
  return {
    width, height, bands, truth: { Cw, LAI, Cab, Cm },
    crs: "EPSG:32639 (UTM 39N)",
    transform: [10, 0, 500000, 0, -10, 4100000],
    bounds: [500000, 4100000 - height * 10, 500000 + width * 10, 4100000],
  };
}

export interface RasterResult {
  ewt: number[][];
  lai: number[][];
  cab: number[][];
  cm: number[][];
  rmse: number[][];
  processed: number;
  total: number;
}

export function invertSceneLUT(scene: Scene, constraints: ConstraintSet, lutSize = 3000, seed = 7): RasterResult {
  const lut = buildLUT(constraints, lutSize, seed);
  const ewt: number[][] = [], lai: number[][] = [], cab: number[][] = [], cm: number[][] = [], rmse: number[][] = [];
  let processed = 0;
  const total = scene.width * scene.height;
  for (let y = 0; y < scene.height; y++) {
    ewt.push([]); lai.push([]); cab.push([]); cm.push([]); rmse.push([]);
    for (let x = 0; x < scene.width; x++) {
      const obs = scene.bands.map((b) => b[y][x]);
      const r = lutSearch(lut, obs);
      ewt[y].push(r.params.Cw); lai[y].push(r.params.LAI); cab[y].push(r.params.Cab); cm[y].push(r.params.Cm);
      rmse[y].push(r.rmse);
      processed++;
    }
  }
  return { ewt, lai, cab, cm, rmse, processed, total };
}

export function downsample2D(a: number[][], maxSize = 64): number[][] {
  const h = a.length, w = a[0]?.length ?? 0;
  if (h <= maxSize && w <= maxSize) return a;
  const fy = Math.ceil(h / maxSize), fx = Math.ceil(w / maxSize);
  const out: number[][] = [];
  for (let y = 0; y < h; y += fy) {
    const row: number[] = [];
    for (let x = 0; x < w; x += fx) row.push(a[y][x]);
    out.push(row);
  }
  return out;
}

export function stats2D(a: number[][]): { min: number; max: number; mean: number; std: number } {
  let min = Infinity, max = -Infinity, sum = 0, n = 0;
  for (const row of a) for (const v of row) { min = Math.min(min, v); max = Math.max(max, v); sum += v; n++; }
  const mean = sum / n;
  let s = 0;
  for (const row of a) for (const v of row) s += (v - mean) ** 2;
  return { min, max, mean, std: Math.sqrt(s / n) };
}
