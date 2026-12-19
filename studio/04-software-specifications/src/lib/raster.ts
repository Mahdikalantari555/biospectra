// GeoTIFF I/O, masking, ROI and demo-scene generation (server only).
import fs from "fs";
import path from "path";
import { fromFile, writeArrayBuffer } from "geotiff";
import { ForwardModel } from "./prosail/model";
import { PARAM_KEYS, defaultVector, toArray, KEY_INDEX } from "./prosail/params";
import { BAND_IDS } from "./prosail/srf";
import { Rng } from "./prosail/util";

export const DATA_DIR = path.join(process.cwd(), "data");
export const ensureDir = (d: string) => fs.mkdirSync(d, { recursive: true });

export interface GeoMeta {
  keys: Record<string, number | string>;
}
export interface RasterMeta {
  width: number;
  height: number;
  bandCount: number;
  crs: string | null;
  resX: number;
  resY: number;
  originX: number;
  originY: number;
  nodata: number | null;
  bandInfo: { index: number; description: string }[];
  geo: GeoMeta | null;
  warnings: string[];
}

export async function readMeta(file: string): Promise<RasterMeta> {
  const tiff = await fromFile(file);
  const image = await tiff.getImage();
  const warnings: string[] = [];
  const width = image.getWidth();
  const height = image.getHeight();
  const bandCount = image.getSamplesPerPixel();
  let originX = 0;
  let originY = 0;
  let resX = 1;
  let resY = 1;
  let crs: string | null = null;
  let geo: GeoMeta | null = null;
  try {
    const o = image.getOrigin();
    const r = image.getResolution();
    originX = o[0];
    originY = o[1];
    resX = Math.abs(r[0]);
    resY = Math.abs(r[1]);
    const keys = image.getGeoKeys() as Record<string, number | string> | null;
    if (keys) {
      const code = (keys.ProjectedCSTypeGeoKey as number) || (keys.GeographicTypeGeoKey as number);
      crs = code && code !== 32767 ? `EPSG:${code}` : "user-defined";
      geo = { keys: { ...keys } };
    }
    const fd = image.fileDirectory as unknown as { hasTag: (n: string) => boolean };
    if (fd.hasTag("ModelTransformation")) warnings.push("File uses ModelTransformation (possibly rotated); outputs assume north-up pixel scale.");
  } catch {
    warnings.push("No georeferencing found in file (pixel coordinates only).");
  }
  if (!crs) warnings.push("CRS not detected.");
  const nodata = image.getGDALNoData();
  const fdl = image.fileDirectory as unknown as { hasTag: (n: string) => boolean; loadValue: (n: string) => Promise<unknown> };
  const xmlv = fdl.hasTag("GDAL_METADATA") ? await fdl.loadValue("GDAL_METADATA") : "";
  const xml = typeof xmlv === "string" ? xmlv : "";
  const bandInfo = Array.from({ length: bandCount }, (_, i) => ({ index: i + 1, description: "" }));
  const re = /<Item\s+name="DESCRIPTION"\s+sample="(\d+)"[^>]*>([^<]*)<\/Item>/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(xml))) {
    const i = parseInt(m[1], 10);
    if (bandInfo[i]) bandInfo[i].description = m[2];
  }
  if (Math.abs(resX - resY) > 1e-6 * Math.max(resX, 1)) warnings.push("Non-square pixels.");
  return { width, height, bandCount, crs, resX, resY, originX, originY, nodata, bandInfo, geo, warnings };
}


/** Auto-detect mapping of Sentinel-2 bands → source band indices (1-based) + optional SCL band */
export function guessBandMap(info: { index: number; description: string }[], count: number): { map: number[]; sclBand: number | null; how: string } {
  const found: number[] = [];
  for (const id of BAND_IDS) {
    const hit = info.find((b) => {
      const m = b.description.toUpperCase().match(/B0?(\d{1,2}A?)\b/);
      return m && `B${m[1]}` === id;
    });
    if (hit) found.push(hit.index);
  }
  const scl = info.find((b) => /SCL/i.test(b.description))?.index ?? null;
  if (found.length === 10) return { map: found, sclBand: scl, how: "from band descriptions" };
  if (count === 13) return { map: [2, 3, 4, 5, 6, 7, 8, 9, 12, 13], sclBand: null, how: "13-band L1C/L2A order (B1…B12 with B8A, B9, B10)" };
  if (count === 12) return { map: [2, 3, 4, 5, 6, 7, 8, 9, 11, 12], sclBand: null, how: "12-band L2A order (B1…B12, no B10)" };
  if (count === 11) return { map: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], sclBand: 11, how: "10 reflectance bands + SCL (band 11)" };
  if (count >= 10) return { map: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], sclBand: null, how: "assumed order B2,B3,B4,B5,B6,B7,B8,B8A,B11,B12" };
  return { map: Array.from({ length: 10 }, (_, i) => Math.min(i + 1, count)), sclBand: null, how: "fewer than 10 bands — please map manually" };
}

export async function readWindow(file: string, samples: number[], window: [number, number, number, number], size?: { width: number; height: number }): Promise<Float32Array[]> {
  const tiff = await fromFile(file);
  const image = await tiff.getImage();
  const opts: Record<string, unknown> = { window, samples: samples.map((s) => s - 1), interleave: false };
  if (size) {
    opts.width = size.width;
    opts.height = size.height;
    opts.resampleMethod = "nearest";
  }
  const res = (await image.readRasters(opts as never)) as unknown as ArrayLike<number>[];
  return res.map((a) => Float32Array.from(a));
}

// ---------------------------------------------------------------- masks & ROI
export const STATUS = { NODATA: 0, MASKED: 1, INVALID: 2, OUTSIDE: 3, VALID: 4 } as const;
export type MaskConfig = {
  sclBand: number | null;
  sclInvalid: number[];
  maskBand: number | null; // generic mask band: non-zero = invalid
  nodata: number | null;
  reflMin: number;
  reflMax: number;
};
export type Roi = { type: "none" } | { type: "rect"; rect: [number, number, number, number] } | { type: "polygon"; polygon: [number, number][] };
export const DEFAULT_SCL_INVALID = [0, 1, 3, 8, 9, 10, 11]; // nodata, saturated, cloud shadow, cloud medium/high, cirrus, snow

export function roiTest(roi: Roi): (x: number, y: number) => boolean {
  if (roi.type === "rect") {
    const [x0, y0, x1, y1] = roi.rect;
    return (x, y) => x >= Math.min(x0, x1) && x <= Math.max(x0, x1) && y >= Math.min(y0, y1) && y <= Math.max(y0, y1);
  }
  if (roi.type === "polygon" && roi.polygon.length >= 3) {
    const p = roi.polygon;
    return (x, y) => {
      let inside = false;
      for (let i = 0, j = p.length - 1; i < p.length; j = i++) {
        const [xi, yi] = p[i];
        const [xj, yj] = p[j];
        if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
      }
      return inside;
    };
  }
  return () => true;
}

/** classify a pixel; refl = 10 scaled reflectances, raw = raw band values (for nodata test) */
export function classify(refl: ArrayLike<number>, raw0: number, scl: number | null, mask: number | null, cfg: MaskConfig, inRoi: boolean): number {
  if (cfg.nodata !== null && raw0 === cfg.nodata) return STATUS.NODATA;
  if (!inRoi) return STATUS.OUTSIDE;
  if (scl !== null && cfg.sclInvalid.includes(Math.round(scl))) return STATUS.MASKED;
  if (mask !== null && mask !== 0) return STATUS.MASKED;
  for (let i = 0; i < 10; i++) if (!Number.isFinite(refl[i]) || refl[i] < cfg.reflMin || refl[i] > cfg.reflMax) return STATUS.INVALID;
  return STATUS.VALID;
}

// ---------------------------------------------------------------- writer
export interface OutBand {
  name: string;
  data: Float32Array;
}
export function writeTiff(file: string, o: { width: number; height: number; bands: OutBand[]; geo: GeoMeta | null; originX: number; originY: number; resX: number; resY: number; nodata: number; epsgFallback?: number }) {
  const { width, height, bands } = o;
  const nb = bands.length;
  const inter = new Float32Array(width * height * nb);
  for (let b = 0; b < nb; b++) for (let i = 0; i < width * height; i++) inter[i * nb + b] = bands[b].data[i];
  const meta: Record<string, unknown> = {
    height,
    width,
    ModelPixelScale: [o.resX, o.resY, 0],
    ModelTiepoint: [0, 0, 0, o.originX, o.originY, 0],
    GDAL_NODATA: String(o.nodata),
    PhotometricInterpretation: 1,
    ExtraSamples: Array.from({ length: nb - 1 }, () => 0),
  };
  if (o.geo) {
    Object.assign(meta, o.geo.keys);
  } else if (o.epsgFallback) {
    meta.ProjectedCSTypeGeoKey = o.epsgFallback;
    meta.GTModelTypeGeoKey = 1;
    meta.GTRasterTypeGeoKey = 1;
  }
  const ab = writeArrayBuffer(inter, meta as never);
  ensureDir(path.dirname(file));
  fs.writeFileSync(file, Buffer.from(ab as ArrayBuffer));
}

// ---------------------------------------------------------------- demo scenes
export const DEMO_W = 48;
export const DEMO_H = 48;

export interface DemoTruth {
  ewt: Float32Array;
  lai: Float32Array;
  cab: Float32Array;
  cm: Float32Array;
}

/** Synthetic Sentinel-2-like scene (UTM 39N, 20 m) generated with the forward model. dateIndex 0..n-1 simulates progressive drying. */
export function generateDemoScene(file: string, dateIndex: number, seed = 2024): { truth: DemoTruth; geo: GeoMeta } {
  const model = new ForwardModel({ step: 5 });
  const rng = new Rng(seed + dateIndex * 101);
  const n = DEMO_W * DEMO_H;
  const truth: DemoTruth = { ewt: new Float32Array(n), lai: new Float32Array(n), cab: new Float32Array(n), cm: new Float32Array(n) };
  const bands = Array.from({ length: 11 }, () => new Uint16Array(n));
  const base = toArray(defaultVector());
  const fieldRng = new Rng(seed);
  const ph = [fieldRng.next() * 6, fieldRng.next() * 6];
  for (let y = 0; y < DEMO_H; y++) {
    for (let x = 0; x < DEMO_W; x++) {
      const i = y * DEMO_W + x;
      const u = x / DEMO_W;
      const v = y / DEMO_H;
      const smooth = 0.5 + 0.25 * Math.sin(u * 5 + ph[0]) + 0.25 * Math.cos(v * 4 + ph[1]);
      const d = Math.hypot(x - 32, y - 16);
      const patch = Math.exp(-(d * d) / 90); // drought-affected patch
      const dry = dateIndex * 0.007 * (0.4 + patch * 1.6);
      const ewt = Math.max(0.004, 0.012 + 0.014 * smooth - dry - 0.006 * patch);
      const lai = 1.2 + 3.8 * (0.35 + 0.65 * smooth) - 0.4 * dateIndex * patch;
      const cab = 30 + 35 * smooth - 4 * dateIndex * patch;
      const cm = 0.0045 + 0.0035 * (1 - smooth);
      truth.ewt[i] = ewt;
      truth.lai[i] = lai;
      truth.cab[i] = cab;
      truth.cm[i] = cm;
      const p = Float64Array.from(base);
      p[KEY_INDEX.N] = 1.5;
      p[KEY_INDEX.Cab] = cab;
      p[KEY_INDEX.Cw] = ewt;
      p[KEY_INDEX.Cm] = cm;
      p[KEY_INDEX.LAI] = lai;
      p[KEY_INDEX.tts] = 32 + dateIndex * 3;
      const r = model.bands(p);
      for (let b = 0; b < 10; b++) {
        const noisy = r[b] * (1 + 0.015 * rng.normal()) + 0.003 * rng.normal();
        bands[b][i] = Math.max(1, Math.round(noisy * 10000));
      }
      bands[10][i] = 4; // SCL vegetation
    }
  }
  // cloud blob (moves with date) + cloud shadow + no-data corner
  const cx = 10 + dateIndex * 9;
  const cy = 34 - dateIndex * 6;
  for (let y = 0; y < DEMO_H; y++)
    for (let x = 0; x < DEMO_W; x++) {
      const i = y * DEMO_W + x;
      if (Math.hypot(x - cx, y - cy) < 5.5) {
        for (let b = 0; b < 10; b++) bands[b][i] = 6000 + Math.round(rng.next() * 800);
        bands[10][i] = 9;
      } else if (Math.hypot(x - cx - 5, y - cy - 4) < 3.5) {
        for (let b = 0; b < 10; b++) bands[b][i] = Math.round(bands[b][i] * 0.45);
        bands[10][i] = 3;
      }
      if (x + y < 4) {
        for (let b = 0; b < 11; b++) bands[b][i] = 0;
      }
    }
  const inter = new Uint16Array(n * 11);
  for (let b = 0; b < 11; b++) for (let i = 0; i < n; i++) inter[i * 11 + b] = bands[b][i];
  // EPSG:32639 (WGS84 / UTM 39N) GeoKeyDirectory
  const geo: GeoMeta = { keys: { GTModelTypeGeoKey: 1, GTRasterTypeGeoKey: 1, ProjectedCSTypeGeoKey: 32639 } };
  const ab = writeArrayBuffer(inter, {
    height: DEMO_H,
    width: DEMO_W,
    ModelPixelScale: [20, 20, 0],
    ModelTiepoint: [0, 0, 0, 500000, 3900000, 0],
    ProjectedCSTypeGeoKey: 32639,
    GTModelTypeGeoKey: 1,
    GTRasterTypeGeoKey: 1,
    GDAL_NODATA: "0",
    PhotometricInterpretation: 1,
    ExtraSamples: Array.from({ length: 10 }, () => 0),
  } as never);
  ensureDir(path.dirname(file));
  fs.writeFileSync(file, Buffer.from(ab as ArrayBuffer));
  void PARAM_KEYS;
  return { truth, geo };
}

export function saveTruth(file: string, t: DemoTruth) {
  const buf = Buffer.concat([t.ewt, t.lai, t.cab, t.cm].map((a) => Buffer.from(a.buffer, a.byteOffset, a.byteLength)));
  fs.writeFileSync(file, buf);
}
export function loadTruth(file: string): DemoTruth | null {
  if (!fs.existsSync(file)) return null;
  const b = fs.readFileSync(file);
  const n = DEMO_W * DEMO_H;
  const f = new Float32Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
  return { ewt: f.slice(0, n), lai: f.slice(n, 2 * n), cab: f.slice(2 * n, 3 * n), cm: f.slice(3 * n, 4 * n) };
}
