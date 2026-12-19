// ─────────────────────────────────────────────────────────────────────────────
// Synthetic Sentinel-2 scene generation, LUT pixel-wise inversion, colormaps,
// and GeoTIFF I/O helpers for the Satellite Laboratory.
// ─────────────────────────────────────────────────────────────────────────────
import { ProsailParams, prosailS2Fast, S2_BANDS, S2Band, mulberry32, DEFAULT_PARAMS } from "./prosail";

export interface Scene {
  size: number;
  bands: Float32Array[]; // per-band reflectance [11][size*size]
  bandNames: string[];
  truth: { Cab: Float32Array; LAI: Float32Array; Cw: Float32Array; Cm: Float32Array; cls: Uint8Array };
  georef: { crs: string; originX: number; originY: number; pixelSize: number; date: string };
  label: string;
}

export const CLASS_NAMES = ["Grassland", "Wheat", "Maize", "Forest", "Water", "Bare soil", "Road", "Vineyard"];

function smoothNoise(rnd: () => number, size: number, scale: number): Float32Array {
  // Value-noise with bilinear interpolation at coarse grid, upsampled
  const g = Math.max(2, Math.round(size / scale));
  const grid = new Float32Array(g * g);
  for (let i = 0; i < grid.length; i++) grid[i] = rnd();
  const out = new Float32Array(size * size);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const gx = (x / size) * (g - 1), gy = (y / size) * (g - 1);
      const x0 = Math.floor(gx), y0 = Math.floor(gy);
      const fx = gx - x0, fy = gy - y0;
      const x1 = Math.min(g - 1, x0 + 1), y1 = Math.min(g - 1, y0 + 1);
      const v00 = grid[y0 * g + x0], v10 = grid[y0 * g + x1], v01 = grid[y1 * g + x0], v11 = grid[y1 * g + x1];
      out[y * size + x] = v00 * (1 - fx) * (1 - fy) + v10 * fx * (1 - fy) + v01 * (1 - fx) * fy + v11 * fx * fy;
    }
  }
  return out;
}

interface FieldDef { x0: number; y0: number; x1: number; y1: number; cls: number; Cab: number; LAI: number; Cw: number; Cm: number }

const FIELDS: FieldDef[] = [
  { x0: 0.02, y0: 0.05, x1: 0.30, y1: 0.38, cls: 1, Cab: 58, LAI: 4.6, Cw: 0.026, Cm: 0.012 }, // wheat
  { x0: 0.33, y0: 0.04, x1: 0.62, y1: 0.34, cls: 2, Cab: 46, LAI: 3.6, Cw: 0.030, Cm: 0.014 }, // maize
  { x0: 0.66, y0: 0.06, x1: 0.98, y1: 0.30, cls: 3, Cab: 34, LAI: 5.8, Cw: 0.020, Cm: 0.026 }, // forest
  { x0: 0.04, y0: 0.44, x1: 0.36, y1: 0.72, cls: 7, Cab: 42, LAI: 2.8, Cw: 0.018, Cm: 0.016 }, // vineyard
  { x0: 0.40, y0: 0.42, x1: 0.70, y1: 0.70, cls: 1, Cab: 30, LAI: 2.0, Cw: 0.009, Cm: 0.017 }, // stressed wheat
  { x0: 0.74, y0: 0.38, x1: 0.98, y1: 0.66, cls: 0, Cab: 38, LAI: 2.4, Cw: 0.022, Cm: 0.013 }, // grassland
  { x0: 0.06, y0: 0.78, x1: 0.44, y1: 0.97, cls: 5, Cab: 12, LAI: 0.5, Cw: 0.006, Cm: 0.010 }, // bare soil
  { x0: 0.50, y0: 0.76, x1: 0.96, y1: 0.96, cls: 1, Cab: 52, LAI: 4.2, Cw: 0.024, Cm: 0.012 }, // wheat 2
];

const WATER_SPECTRUM = [0.055, 0.045, 0.028, 0.020, 0.014, 0.010, 0.008, 0.007, 0.005, 0.003, 0.002];
const ROAD_SPECTRUM = [0.16, 0.17, 0.18, 0.19, 0.20, 0.21, 0.22, 0.22, 0.21, 0.20, 0.19];

/** Generate a synthetic Sentinel-2-like scene with known ground truth. */
export function generateScene(seed: number, size: number, dateIndex: number, noiseSigma = 0.004): Scene {
  const rnd = mulberry32(seed + dateIndex * 7919);
  const N = size * size;
  const Cab = new Float32Array(N), LAI = new Float32Array(N), Cw = new Float32Array(N), Cm = new Float32Array(N);
  const cls = new Uint8Array(N);
  const texCab = smoothNoise(rnd, size, 9), texLai = smoothNoise(rnd, size, 7), texCw = smoothNoise(rnd, size, 11);
  // phenology evolution per date: [Cab factor, LAI factor, Cw factor]
  const pheno = [
    [0.55, 0.45, 0.8], // early season
    [1.0, 1.0, 1.0], // peak
    [0.7, 0.8, 0.55], // late / senescence
  ][Math.min(2, dateIndex)];
  const inField = (x: number, y: number, f: FieldDef) => x >= f.x0 && x <= f.x1 && y >= f.y0 && y <= f.y1;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const i = y * size + x;
      const fx = x / size, fy = y / size;
      // lake (ellipse)
      const dx = (fx - 0.82) / 0.13, dy = (fy - 0.82) / 0.10;
      if (dx * dx + dy * dy < 1) { cls[i] = 4; continue; }
      // road (diagonal band)
      const roadD = Math.abs(fy - 0.72 - 0.08 * Math.sin(fx * 9)) < 0.018;
      if (roadD) { cls[i] = 6; continue; }
      let f: FieldDef | null = null;
      for (const fd of FIELDS) if (inField(fx, fy, fd)) { f = fd; break; }
      if (!f) { // background grassland
        cls[i] = 0;
        Cab[i] = 36 + texCab[i] * 10; LAI[i] = 2.2 + texLai[i] * 0.8;
        Cw[i] = 0.02 * pheno[2]; Cm[i] = 0.013;
      } else {
        cls[i] = f.cls;
        const grad = 1 + 0.18 * (texCab[i] - 0.5) + 0.1 * Math.sin(fx * 12 + fy * 7);
        Cab[i] = Math.max(4, f.Cab * pheno[0] * grad);
        LAI[i] = Math.max(0.1, f.LAI * pheno[1] * (0.85 + 0.3 * texLai[i]));
        Cw[i] = Math.max(0.002, f.Cw * pheno[2] * (0.8 + 0.4 * texCw[i]));
        Cm[i] = f.Cm * (0.9 + 0.2 * texLai[i]);
      }
    }
  }
  // Forward model per pixel
  const bands = S2_BANDS.map(() => new Float32Array(N));
  const base: ProsailParams = { ...DEFAULT_PARAMS, N: 1.5, Car: 8, Cbrown: 0, Ant: 0, lidfa: 60, hspot: 0.1, tts: 32, tto: 4, psi: 20, rsoil: 0.5, psoil: 0.6 };
  const noiseRnd = mulberry32(seed * 31 + dateIndex);
  const gauss = () => {
    let u = 0; while (u === 0) u = noiseRnd();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * noiseRnd());
  };
  for (let i = 0; i < N; i++) {
    let spec: number[];
    if (cls[i] === 4) spec = WATER_SPECTRUM;
    else if (cls[i] === 6) spec = ROAD_SPECTRUM;
    else {
      spec = prosailS2Fast({ ...base, Cab: Cab[i], LAI: LAI[i], Cw: Cw[i], Cm: Cm[i] });
    }
    for (let b = 0; b < bands.length; b++) {
      bands[b][i] = Math.max(0, spec[b] + noiseSigma * gauss());
    }
  }
  const dates = ["2024-05-18", "2024-07-02", "2024-08-27"];
  return {
    size, bands, bandNames: S2_BANDS.map((b) => b.name),
    truth: { Cab, LAI, Cw, Cm, cls },
    georef: { crs: "EPSG:32632 (UTM 32N)", originX: 500000, originY: 6200000, pixelSize: 10, date: dates[dateIndex] },
    label: `Synthetic S2 scene · ${dates[dateIndex]} · seed ${seed}`,
  };
}

// ── LUT pixel inversion ───────────────────────────────────────────────────────
export interface LutMaps {
  Cab: Float32Array; LAI: Float32Array; EWT: Float32Array; Cm: Float32Array;
  RMSE: Float32Array; UNC: Float32Array; valid: Uint8Array;
}

export interface LutGrid {
  spectra: Float32Array; // [nEntries * nBands]
  cab: Float32Array; lai: Float32Array; cw: Float32Array; cm: Float32Array;
  nBands: number;
}

export function buildSceneLUT(bands: S2Band[] = S2_BANDS): LutGrid {
  const cabVals = [5, 15, 25, 35, 45, 55, 70, 90];
  const laiVals = [0.3, 0.8, 1.5, 2.5, 3.5, 4.5, 5.5, 7];
  const cwVals = [0.004, 0.010, 0.018, 0.026, 0.040];
  const cmVals = [0.006, 0.012, 0.018, 0.026, 0.040];
  const base: ProsailParams = { ...DEFAULT_PARAMS, N: 1.5, Car: 8, Cbrown: 0, Ant: 0, lidfa: 60, hspot: 0.1, tts: 32, tto: 4, psi: 20, rsoil: 0.5, psoil: 0.6 };
  const n = cabVals.length * laiVals.length * cwVals.length * cmVals.length;
  const spectra = new Float32Array(n * bands.length);
  const cab = new Float32Array(n), lai = new Float32Array(n), cw = new Float32Array(n), cm = new Float32Array(n);
  let e = 0;
  for (const c of cabVals) for (const l of laiVals) for (const w of cwVals) for (const m of cmVals) {
    const s = prosailS2Fast({ ...base, Cab: c, LAI: l, Cw: w, Cm: m }, bands);
    for (let b = 0; b < bands.length; b++) spectra[e * bands.length + b] = s[b];
    cab[e] = c; lai[e] = l; cw[e] = w; cm[e] = m;
    e++;
  }
  return { spectra, cab, lai, cw, cm, nBands: bands.length };
}

export async function invertSceneLUT(
  scene: Scene, lut: LutGrid, mask: Uint8Array | null,
  onProgress?: (frac: number) => void,
): Promise<LutMaps> {
  const { size, bands } = scene;
  const N = size * size;
  const nE = lut.cab.length;
  const nb = lut.nBands;
  const Cab = new Float32Array(N), LAI = new Float32Array(N), EWT = new Float32Array(N),
    Cm = new Float32Array(N), RMSE = new Float32Array(N), UNC = new Float32Array(N);
  const valid = new Uint8Array(N);
  const chunk = 1024;
  for (let start = 0; start < N; start += chunk) {
    const end = Math.min(N, start + chunk);
    for (let i = start; i < end; i++) {
      if (mask && !mask[i]) continue;
      // gather pixel spectrum
      let best = Infinity, bestE = -1;
      let second = Infinity;
      for (let e = 0; e < nE; e++) {
        let s = 0;
        const off = e * nb;
        for (let b = 0; b < nb; b++) {
          const d = lut.spectra[off + b] - bands[b][i];
          s += d * d;
        }
        if (s < best) { second = best; best = s; bestE = e; }
        else if (s < second) second = s;
      }
      const rmse = Math.sqrt(best / nb);
      Cab[i] = lut.cab[bestE]; LAI[i] = lut.lai[bestE];
      EWT[i] = lut.cw[bestE] * 1000; Cm[i] = lut.cm[bestE] * 1000;
      RMSE[i] = rmse;
      // uncertainty: posterior width proxy from best/second separation
      UNC[i] = Math.min(1, rmse / (Math.sqrt(second / nb) + 1e-6));
      valid[i] = 1;
    }
    onProgress?.(end / N);
    await new Promise((r) => setTimeout(r, 0));
  }
  return { Cab, LAI, EWT, Cm, RMSE, UNC, valid };
}

// ── Vegetation indices & masks ────────────────────────────────────────────────
export function bandIndex(scene: Scene, name: string): number {
  return scene.bandNames.indexOf(name);
}

export function computeIndex(scene: Scene, kind: "NDVI" | "NDWI" | "NDRE"): Float32Array {
  const N = scene.size * scene.size;
  const out = new Float32Array(N);
  const iNIR = bandIndex(scene, "B08"), iRed = bandIndex(scene, "B04"),
    iGreen = bandIndex(scene, "B03"), iRedEdge = bandIndex(scene, "B05");
  for (let i = 0; i < N; i++) {
    if (kind === "NDVI") {
      const a = scene.bands[iNIR][i], b = scene.bands[iRed][i];
      out[i] = a + b > 0 ? (a - b) / (a + b) : 0;
    } else if (kind === "NDWI") {
      const a = scene.bands[iGreen][i], b = scene.bands[iNIR][i];
      out[i] = a + b > 0 ? (a - b) / (a + b) : 0;
    } else {
      const a = scene.bands[iNIR][i], b = scene.bands[iRedEdge][i];
      out[i] = a + b > 0 ? (a - b) / (a + b) : 0;
    }
  }
  return out;
}

export function buildMask(scene: Scene, ndviMin: number, ndwiMax: number, rmseMax: number | null, rmseMap: Float32Array | null): Uint8Array {
  const N = scene.size * scene.size;
  const ndvi = computeIndex(scene, "NDVI");
  const ndwi = computeIndex(scene, "NDWI");
  const mask = new Uint8Array(N);
  for (let i = 0; i < N; i++) {
    let ok = ndvi[i] >= ndviMin && ndwi[i] <= ndwiMax;
    if (rmseMax !== null && rmseMap && rmseMap[i] > rmseMax) ok = false;
    mask[i] = ok ? 1 : 0;
  }
  return mask;
}

// ── Colormaps ─────────────────────────────────────────────────────────────────
export type ColormapName = "viridis" | "turbo" | "canopy" | "water" | "inferno" | "gray";

const STOPS: Record<ColormapName, [number, number, number][]> = {
  viridis: [[68, 1, 84], [59, 82, 139], [33, 145, 140], [94, 201, 98], [253, 231, 37]],
  turbo: [[48, 18, 59], [59, 82, 180], [0, 149, 206], [0, 201, 131], [140, 220, 60], [253, 231, 37], [252, 141, 89], [122, 4, 3]],
  canopy: [[12, 24, 18], [20, 60, 30], [34, 120, 52], [74, 180, 80], [180, 230, 120]],
  water: [[4, 12, 32], [10, 60, 120], [20, 120, 190], [80, 190, 230], [200, 240, 250]],
  inferno: [[0, 0, 4], [40, 11, 84], [101, 21, 110], [159, 42, 99], [212, 72, 66], [245, 125, 21], [252, 255, 164]],
  gray: [[10, 10, 12], [80, 80, 90], [160, 160, 170], [240, 240, 245]],
};

export function colormapColor(name: ColormapName, t: number): [number, number, number] {
  const stops = STOPS[name];
  const x = Math.min(1, Math.max(0, t)) * (stops.length - 1);
  const i = Math.min(stops.length - 2, Math.floor(x));
  const f = x - i;
  const a = stops[i], b = stops[i + 1];
  return [Math.round(a[0] + (b[0] - a[0]) * f), Math.round(a[1] + (b[1] - a[1]) * f), Math.round(a[2] + (b[2] - a[2]) * f)];
}

export function mapStats(data: Float32Array, valid: Uint8Array | null): { min: number; max: number; mean: number; std: number; p5: number; p95: number } {
  let min = Infinity, max = -Infinity, sum = 0, n = 0;
  const vals: number[] = [];
  for (let i = 0; i < data.length; i++) {
    if (valid && !valid[i]) continue;
    const v = data[i];
    vals.push(v);
    if (v < min) min = v;
    if (v > max) max = v;
    sum += v; n++;
  }
  if (n === 0) return { min: 0, max: 0, mean: 0, std: 0, p5: 0, p95: 0 };
  const mean = sum / n;
  let s = 0;
  for (const v of vals) s += (v - mean) ** 2;
  vals.sort((a, b) => a - b);
  return { min, max, mean, std: Math.sqrt(s / n), p5: vals[Math.floor(0.05 * n)], p95: vals[Math.floor(0.95 * n)] };
}

// ── GeoTIFF I/O (geotiff.js) ──────────────────────────────────────────────────
export interface GeoTiffData {
  bands: Float32Array[];
  bandNames: string[];
  width: number; height: number;
  crs: string; originX: number; originY: number; pixelSize: number;
}

export async function readGeoTiff(buffer: ArrayBuffer): Promise<GeoTiffData> {
  const { fromArrayBuffer } = await import("geotiff");
  const tiff = await fromArrayBuffer(buffer);
  const image = await tiff.getImage();
  const width = image.getWidth(), height = image.getHeight();
  const count = image.getSamplesPerPixel();
  const samples = Array.from({ length: count }, (_, i) => i);
  const raw = (await image.readRasters({ interleave: false, samples })) as unknown as ArrayLike<number>[];
  const bands: Float32Array[] = [];
  const perBand = width * height;
  for (let b = 0; b < count; b++) {
    const src = raw[b];
    const out = new Float32Array(perBand);
    let maxV = 0;
    const probe = Math.min(perBand, 4096);
    for (let i = 0; i < probe; i++) if (src[i] > maxV) maxV = src[i];
    const scale = maxV > 1.5 ? 1 / 10000 : 1;
    for (let i = 0; i < perBand; i++) out[i] = src[i] * scale;
    bands.push(out);
  }
  const geoKeys = image.getGeoKeys();
  const tiepoints = await image.getTiePoints();
  const tiepoint = tiepoints?.[0];
  const scaleArr = image.getResolution();
  const crsCode = (geoKeys as Record<number, number>)[1024] ?? 32632;
  return {
    bands, width, height,
    bandNames: bands.map((_, i) => `Band ${i + 1}`),
    crs: `EPSG:${crsCode}`,
    originX: tiepoint?.x ?? 500000, originY: tiepoint?.y ?? 6200000,
    pixelSize: scaleArr?.[0] ?? 10,
  };
}

export async function writeGeoTiff(
  data: Float32Array, width: number, height: number,
  originX: number, originY: number, pixelSize: number,
): Promise<ArrayBuffer> {
  const { writeArrayBuffer } = await import("geotiff");
  return writeArrayBuffer(data, {
    height, width,
    SamplesPerPixel: 1,
    SampleFormat: [3], // IEEE float
    BitsPerSample: [32],
    PhotometricInterpretation: 1,
    ModelPixelScale: [pixelSize, pixelSize, 0],
    ModelTiepoint: [0, 0, 0, originX, originY, 0],
    GTModelTypeGeoKey: 2,
    GTRasterTypeGeoKey: 1,
    GeographicTypeGeoKey: 32632,
  } as never);
}
