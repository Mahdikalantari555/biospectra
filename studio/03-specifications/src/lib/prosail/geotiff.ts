import fs from "fs/promises";
import path from "path";
import { fromArrayBuffer, writeArrayBuffer } from "geotiff";
import {
  N_S2_BANDS,
  S2_BAND_IDS,
  S2_BANDS,
  getDefaultParams,
  type ProsailParams,
} from "./constants";
import { SeededRNG } from "./prng";
import { simulateS2 } from "./srf";

export const DATA_ROOT = path.resolve(process.cwd(), ".data");
export const SCENES_DIR = path.join(DATA_ROOT, "scenes");
export const OUTPUTS_DIR = path.join(DATA_ROOT, "outputs");
export const LUTS_DIR = path.join(DATA_ROOT, "luts");

export async function ensureDataDirs(): Promise<void> {
  await fs.mkdir(SCENES_DIR, { recursive: true });
  await fs.mkdir(OUTPUTS_DIR, { recursive: true });
  await fs.mkdir(LUTS_DIR, { recursive: true });
}

export interface ParsedGeoTiffMeta {
  width: number;
  height: number;
  bandCount: number;
  crs: string;
  epsgCode: number | null;
  pixelSizeX: number;
  pixelSizeY: number;
  originX: number;
  originY: number;
  affineTransform: number[]; // [dx, rotX, originX, rotY, -dy, originY]
  noDataValue: number;
  hasMask: boolean;
  suggestedBandMapping: Record<string, number>; // e.g. { B2: 0, B3: 1, ..., MASK: 10 }
  previewStats: {
    bandMins: number[];
    bandMaxs: number[];
    bandMeans: number[];
    scaleHint: "reflectance_0_1" | "s2_dn_0_10000";
  };
  maskStats: {
    totalPixels: number;
    validPixels: number;
    cloudPixels: number;
    shadowPixels: number;
    noDataPixels: number;
  };
}

export interface LoadedRaster {
  meta: ParsedGeoTiffMeta;
  bands: Float32Array[]; // length bandCount, each width*height
}

/**
 * Parses a multiband GeoTIFF buffer (from uploaded file or disk) and extracts full CRS/metadata.
 */
export async function parseGeoTiffBuffer(
  buffer: ArrayBuffer
): Promise<LoadedRaster> {
  const tif = await fromArrayBuffer(buffer);
  const img = await tif.getImage();
  const width = img.getWidth();
  const height = img.getHeight();
  const bandCount = img.getSamplesPerPixel();

  const geoKeys = (img.getGeoKeys() ?? {}) as Record<string, number>;
  const epsgCode =
    geoKeys.ProjectedCSTypeGeoKey ||
    geoKeys.GeographicTypeGeoKey ||
    null;
  const crs = epsgCode ? `EPSG:${epsgCode}` : "Unknown CRS (pixel grid)";

  let originX = 0;
  let originY = height;
  let pixelSizeX = 20;
  let pixelSizeY = 20;
  try {
    const origin = img.getOrigin();
    const res = img.getResolution();
    if (origin && origin.length >= 2) {
      originX = origin[0];
      originY = origin[1];
    }
    if (res && res.length >= 2) {
      pixelSizeX = Math.abs(res[0]);
      pixelSizeY = Math.abs(res[1]);
    }
  } catch {
    // fallback if unreferenced TIFF
  }

  const affineTransform = [
    pixelSizeX,
    0,
    originX,
    0,
    -pixelSizeY,
    originY,
  ];

  const fileDir = (img.fileDirectory ?? {}) as unknown as Record<string, unknown>;
  const rawNoData = fileDir.GDAL_NODATA;
  let noDataValue = -9999;
  if (typeof rawNoData === "string") {
    const parsed = parseFloat(rawNoData.replace(/\0/g, "").trim());
    if (Number.isFinite(parsed)) noDataValue = parsed;
  } else if (typeof rawNoData === "number" && Number.isFinite(rawNoData)) {
    noDataValue = rawNoData;
  }

  const rasters = await img.readRasters({ interleave: false });
  const bands: Float32Array[] = [];
  for (let b = 0; b < bandCount; b++) {
    const src = rasters[b] as ArrayLike<number>;
    const f32 = new Float32Array(width * height);
    for (let i = 0; i < width * height; i++) {
      f32[i] = Number(src[i]);
    }
    bands.push(f32);
  }

  // Detect DN scaling (Sentinel-2 L2A GeoTIFFs are often 0..10000 int16 or 0..1 float32)
  let maxSample = 0;
  for (let b = 0; b < Math.min(bandCount, N_S2_BANDS); b++) {
    const arr = bands[b];
    const step = Math.max(1, Math.floor(arr.length / 400));
    for (let i = 0; i < arr.length; i += step) {
      const v = arr[i];
      if (Number.isFinite(v) && v !== noDataValue && v > maxSample) maxSample = v;
    }
  }
  const scaleHint: "reflectance_0_1" | "s2_dn_0_10000" =
    maxSample > 2.5 ? "s2_dn_0_10000" : "reflectance_0_1";

  // Band stats
  const bandMins: number[] = [];
  const bandMaxs: number[] = [];
  const bandMeans: number[] = [];
  for (let b = 0; b < bandCount; b++) {
    const arr = bands[b];
    let mn = Infinity;
    let mx = -Infinity;
    let sum = 0;
    let cnt = 0;
    for (let i = 0; i < arr.length; i++) {
      const v = arr[i];
      if (!Number.isFinite(v) || v === noDataValue) continue;
      if (v < mn) mn = v;
      if (v > mx) mx = v;
      sum += v;
      cnt++;
    }
    bandMins.push(cnt > 0 ? Number(mn.toFixed(4)) : 0);
    bandMaxs.push(cnt > 0 ? Number(mx.toFixed(4)) : 0);
    bandMeans.push(cnt > 0 ? Number((sum / cnt).toFixed(4)) : 0);
  }

  // Auto band mapping heuristic:
  // If 10+ bands assume standard B2,B3,B4,B5,B6,B7,B8,B8A,B11,B12 (+ optional MASK at index 10)
  const suggestedBandMapping: Record<string, number> = {};
  for (let i = 0; i < Math.min(bandCount, N_S2_BANDS); i++) {
    suggestedBandMapping[S2_BAND_IDS[i]] = i;
  }
  const hasMask = bandCount >= 11;
  if (hasMask) {
    suggestedBandMapping.MASK = 10;
  }

  // Compute mask stats
  const totalPixels = width * height;
  let validPixels = 0;
  let cloudPixels = 0;
  let shadowPixels = 0;
  let noDataPixels = 0;

  for (let i = 0; i < totalPixels; i++) {
    const b0 = bands[0]?.[i];
    if (!Number.isFinite(b0) || b0 === noDataValue || b0 < -0.1) {
      noDataPixels++;
      continue;
    }
    if (hasMask) {
      const m = Math.round(bands[10][i]);
      if (m === 1) {
        cloudPixels++;
      } else if (m === 2) {
        shadowPixels++;
      } else if (m === 3) {
        noDataPixels++;
      } else {
        validPixels++;
      }
    } else {
      validPixels++;
    }
  }

  return {
    meta: {
      width,
      height,
      bandCount,
      crs,
      epsgCode,
      pixelSizeX,
      pixelSizeY,
      originX,
      originY,
      affineTransform,
      noDataValue,
      hasMask,
      suggestedBandMapping,
      previewStats: {
        bandMins,
        bandMaxs,
        bandMeans,
        scaleHint,
      },
      maskStats: {
        totalPixels,
        validPixels,
        cloudPixels,
        shadowPixels,
        noDataPixels,
      },
    },
    bands,
  };
}

export async function loadGeoTiffFromFile(filePath: string): Promise<LoadedRaster> {
  const buf = await fs.readFile(filePath);
  const ab = buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
  return parseGeoTiffBuffer(ab);
}

/**
 * Writes a single-band Float32 GeoTIFF preserving exact CRS & Affine Transform.
 */
export async function writeSingleBandGeoTiff(
  filePath: string,
  data: Float32Array,
  options: {
    width: number;
    height: number;
    affineTransform: number[];
    epsgCode?: number | null;
    noDataValue?: number;
  }
): Promise<void> {
  const [dx, , originX, , negDy, originY] = options.affineTransform;
  const dy = Math.abs(negDy || dx);
  const epsg = options.epsgCode ?? 32639;
  const noData = options.noDataValue ?? -9999;

  const metadata: Record<string, unknown> = {
    width: options.width,
    height: options.height,
    SamplesPerPixel: 1,
    BitsPerSample: [32],
    SampleFormat: [3],
    PlanarConfiguration: 1,
    PhotometricInterpretation: 1,
    ModelPixelScale: [dx, dy, 0],
    ModelTiepoint: [0, 0, 0, originX, originY, 0],
    GTModelTypeGeoKey: epsg === 4326 ? 2 : 1,
    GDAL_NODATA: String(noData),
  };
  if (epsg === 4326) {
    metadata.GeographicTypeGeoKey = 4326;
  } else {
    metadata.ProjectedCSTypeGeoKey = epsg;
  }

  const ab = await writeArrayBuffer(data, metadata);
  await fs.mkdir(path.dirname(filePath), { recursive: true });
  await fs.writeFile(filePath, Buffer.from(ab));
}

/**
 * Writes a multiband pixel-interleaved Float32 GeoTIFF preserving CRS & Affine Transform.
 */
export async function writeMultiBandGeoTiff(
  filePath: string,
  bands: Float32Array[],
  options: {
    width: number;
    height: number;
    affineTransform: number[];
    epsgCode?: number | null;
    noDataValue?: number;
  }
): Promise<void> {
  const nBands = bands.length;
  const total = options.width * options.height;
  const interleaved = new Float32Array(total * nBands);
  for (let i = 0; i < total; i++) {
    for (let b = 0; b < nBands; b++) {
      interleaved[i * nBands + b] = bands[b][i];
    }
  }
  const [dx, , originX, , negDy, originY] = options.affineTransform;
  const dy = Math.abs(negDy || dx);
  const epsg = options.epsgCode ?? 32639;
  const noData = options.noDataValue ?? -9999;

  const ab = await writeArrayBuffer(interleaved, {
    width: options.width,
    height: options.height,
    SamplesPerPixel: nBands,
    BitsPerSample: Array(nBands).fill(32),
    SampleFormat: Array(nBands).fill(3),
    PlanarConfiguration: 1,
    PhotometricInterpretation: 1,
    ModelPixelScale: [dx, dy, 0],
    ModelTiepoint: [0, 0, 0, originX, originY, 0],
    GTModelTypeGeoKey: epsg === 4326 ? 2 : 1,
    ProjectedCSTypeGeoKey: epsg,
    GDAL_NODATA: String(noData),
  });
  await fs.mkdir(path.dirname(filePath), { recursive: true });
  await fs.writeFile(filePath, Buffer.from(ab));
}

export interface RoiSpec {
  type: "rect" | "polygon" | "full";
  rect?: { x0: number; y0: number; x1: number; y1: number }; // pixel coords inclusive
  polygon?: { x: number; y: number }[]; // pixel coordinates
}

export function isPixelInRoi(x: number, y: number, roi?: RoiSpec | null): boolean {
  if (!roi || roi.type === "full") return true;
  if (roi.type === "rect" && roi.rect) {
    const minX = Math.min(roi.rect.x0, roi.rect.x1);
    const maxX = Math.max(roi.rect.x0, roi.rect.x1);
    const minY = Math.min(roi.rect.y0, roi.rect.y1);
    const maxY = Math.max(roi.rect.y0, roi.rect.y1);
    return x >= minX && x <= maxX && y >= minY && y <= maxY;
  }
  if (roi.type === "polygon" && roi.polygon && roi.polygon.length >= 3) {
    // Ray casting algorithm
    const pts = roi.polygon;
    let inside = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const xi = pts[i].x, yi = pts[i].y;
      const xj = pts[j].x, yj = pts[j].y;
      const intersect =
        yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi + 1e-12) + xi;
      if (intersect) inside = !inside;
    }
    return inside;
  }
  return true;
}

/**
 * Generates 3 realistic Sentinel-2 L2A multiband sample GeoTIFF scenes
 * representing an irrigated agricultural block in Isfahan (EPSG:32639, UTM 39N).
 * Bands: B2, B3, B4, B5, B6, B7, B8, B8A, B11, B12, SCL_MASK
 * Mask codes: 0 = valid, 1 = cloud, 2 = cloud shadow, 3 = NoData/canal
 */
export async function generateBuiltInSampleScenes(): Promise<
  {
    name: string;
    acquisitionDate: string;
    filePath: string;
    meta: ParsedGeoTiffMeta;
  }[]
> {
  await ensureDataDirs();

  const width = 40;
  const height = 32;
  const pixelSize = 20;
  const affineTransform = [pixelSize, 0, 562400, 0, -pixelSize, 3614800];
  const epsgCode = 32639;
  const noData = -9999;

  const dates = [
    {
      date: "2025-05-10",
      label: "Isfahan_S2L2A_2025-05-10 (رشد اولیه)",
      file: "isfahan_s2_2025_05_10.tif",
      stage: "early" as const,
      seed: 101,
    },
    {
      date: "2025-06-15",
      label: "Isfahan_S2L2A_2025-06-15 (اوج پوشش گیاهی)",
      file: "isfahan_s2_2025_06_15.tif",
      stage: "peak" as const,
      seed: 202,
    },
    {
      date: "2025-07-22",
      label: "Isfahan_S2L2A_2025-07-22 (تنش آبی تابستانه)",
      file: "isfahan_s2_2025_07_22.tif",
      stage: "stress" as const,
      seed: 303,
    },
  ];

  const results = [];
  const defaults = getDefaultParams();

  for (const d of dates) {
    const filePath = path.join(SCENES_DIR, d.file);
    let exists = false;
    try {
      await fs.access(filePath);
      exists = true;
    } catch {
      exists = false;
    }

    if (!exists) {
      const rng = new SeededRNG(d.seed);
      const bands: Float32Array[] = Array.from(
        { length: 11 },
        () => new Float32Array(width * height)
      );
      const simBuf = new Float64Array(N_S2_BANDS);

      for (let y = 0; y < height; y++) {
        for (let x = 0; x < width; x++) {
          const idx = y * width + x;

          // Bare soil road / irrigation canal at x==19..20 and y==15
          const isCanal = y === 15 || (x === 19 && y < 15);
          // Cloud + shadow patch on June/May scenes to demonstrate masking
          const distCloud = Math.hypot(x - (d.stage === "peak" ? 32 : 34), y - 6);
          const isCloud = d.stage !== "stress" && distCloud < 2.8;
          const isShadow =
            d.stage !== "stress" &&
            Math.hypot(x - (d.stage === "peak" ? 29 : 31), y - 8) < 2.3 &&
            !isCloud;

          if (isCanal) {
            for (let b = 0; b < 10; b++) bands[b][idx] = noData;
            bands[10][idx] = 3; // NoData/canal
            continue;
          }

          // Define 4 realistic agricultural parcels with distinct crop & irrigation regimes
          let lai = 1.5;
          let cab = 30;
          let cw = 0.012;
          let cm = 0.005;
          let psoil = 0.65;
          let ala = 50;

          const northWest = x < 19 && y < 15; // Drip-irrigated alfalfa / wheat
          const northEast = x >= 20 && y < 15; // Furrow-irrigated corn
          const southWest = x < 19 && y > 15; // Deficit-irrigated barley
          const southEast = x >= 20 && y > 15; // Rainfed / sparse orchard margin

          if (d.stage === "early") {
            if (northWest) { lai = 2.6; cab = 38; cw = 0.017; cm = 0.0045; psoil = 0.4; ala = 48; }
            else if (northEast) { lai = 2.1; cab = 34; cw = 0.015; cm = 0.0048; psoil = 0.48; ala = 52; }
            else if (southWest) { lai = 1.8; cab = 31; cw = 0.013; cm = 0.0052; psoil = 0.58; ala = 55; }
            else if (southEast) { lai = 0.7; cab = 18; cw = 0.006; cm = 0.0065; psoil = 0.78; ala = 60; }
          } else if (d.stage === "peak") {
            if (northWest) { lai = 4.6; cab = 56; cw = 0.027; cm = 0.005; psoil = 0.25; ala = 44; }
            else if (northEast) { lai = 3.9; cab = 50; cw = 0.022; cm = 0.0055; psoil = 0.35; ala = 49; }
            else if (southWest) { lai = 3.0; cab = 42; cw = 0.016; cm = 0.0058; psoil = 0.48; ala = 53; }
            else if (southEast) { lai = 1.1; cab = 22; cw = 0.0075; cm = 0.0072; psoil = 0.8; ala = 62; }
          } else {
            // Summer water stress: NW drip-irrigated retains EWT, SW/NE decline sharply!
            if (northWest) { lai = 3.5; cab = 46; cw = 0.021; cm = 0.0058; psoil = 0.38; ala = 47; }
            else if (northEast) { lai = 2.0; cab = 30; cw = 0.010; cm = 0.0078; psoil = 0.62; ala = 56; }
            else if (southWest) { lai = 1.3; cab = 23; cw = 0.0072; cm = 0.0085; psoil = 0.74; ala = 60; }
            else if (southEast) { lai = 0.6; cab = 15; cw = 0.0045; cm = 0.008; psoil = 0.88; ala = 65; }
          }

          // Smooth within-parcel spatial gradient + small texture
          const grad = 0.88 + 0.24 * Math.sin((x / width) * Math.PI) * Math.cos((y / height) * 1.3);
          const p: ProsailParams = {
            ...defaults,
            N: 1.5 + rng.normal(0, 0.05),
            LAI: Math.max(0.2, lai * grad + rng.normal(0, 0.14)),
            Cab: Math.max(8, cab + rng.normal(0, 2.2)),
            Car: Math.max(2, cab * 0.2 + rng.normal(0, 0.6)),
            Cw: Math.max(0.002, Math.min(0.045, cw * (0.9 + 0.18 * grad) + rng.normal(0, 0.001))),
            Cm: Math.max(0.002, cm + rng.normal(0, 0.0004)),
            ALA: Math.max(25, Math.min(75, ala + rng.normal(0, 1.5))),
            psoil: Math.max(0.05, Math.min(0.98, psoil + rng.normal(0, 0.03))),
          };

          // Border road strip around parcel edges
          const isBorder = x === 0 || x === width - 1 || y === 0 || y === height - 1;
          if (isBorder) {
            p.LAI = 0.25;
            p.Cab = 12;
            p.Cw = 0.003;
            p.psoil = 0.85;
          }

          simulateS2(p, simBuf);

          for (let b = 0; b < 10; b++) {
            const bandNoise = S2_BANDS[b].defaultNoiseStd * 0.65;
            let val = simBuf[b] + rng.normal(0, bandNoise);
            if (isCloud) {
              val = Math.min(0.92, val * 0.35 + 0.58 + rng.normal(0, 0.02));
            } else if (isShadow) {
              val = Math.max(0.004, val * 0.32 + rng.normal(0, 0.003));
            } else {
              val = Math.max(0.002, Math.min(0.95, val));
            }
            bands[b][idx] = val;
          }

          bands[10][idx] = isCloud ? 1 : isShadow ? 2 : 0;
        }
      }

      await writeMultiBandGeoTiff(filePath, bands, {
        width,
        height,
        affineTransform,
        epsgCode,
        noDataValue: noData,
      });
    }

    const loaded = await loadGeoTiffFromFile(filePath);
    results.push({
      name: d.label,
      acquisitionDate: d.date,
      filePath,
      meta: loaded.meta,
    });
  }

  return results;
}
