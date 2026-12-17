// Tile-based pixel-wise inversion of a multiband GeoTIFF with checkpoint/resume support.
import fs from "fs";
import path from "path";
import { InvSettings, InversionResult, invert } from "./prosail/inversion";
import { ForwardModel } from "./prosail/model";
import { ParamConfigSet, ParamKey, PARAM_KEYS } from "./prosail/params";
import { SrfSet } from "./prosail/srf";
import { checksum, mean, std, yieldToLoop } from "./prosail/util";
import { DEFAULT_SCL_INVALID, MaskConfig, OutBand, Roi, STATUS, classify, ensureDir, readWindow, roiTest, writeTiff, GeoMeta } from "./raster";

export const NODATA_OUT = -9999;

export interface RasterJobConfig {
  rasterId: number;
  bandMap: number[]; // 10 source band indices (1-based) for B2,B3,B4,B5,B6,B7,B8,B8A,B11,B12
  scale: number;
  offset: number;
  mask: MaskConfig;
  roi: Roi;
  aggregate: number;
  geometry: { tts: number; tto: number; psi: number };
  cfg: ParamConfigSet;
  settings: InvSettings;
  step: number;
  withSigma: boolean;
  tileRows: number;
}

export interface RasterInfo {
  id: number;
  filePath: string;
  width: number;
  height: number;
  originX: number;
  originY: number;
  resX: number;
  resY: number;
  geo: GeoMeta | null;
  crs: string | null;
}

export function defaultMask(): MaskConfig {
  return { sclBand: null, sclInvalid: DEFAULT_SCL_INVALID, maskBand: null, nodata: null, reflMin: 0.0001, reflMax: 1 };
}

export function withGeometry(cfg: ParamConfigSet, g: { tts: number; tto: number; psi: number }): ParamConfigSet {
  const c = JSON.parse(JSON.stringify(cfg)) as ParamConfigSet;
  for (const k of ["tts", "tto", "psi"] as const) {
    c[k].mode = "fixed";
    c[k].value = g[k];
  }
  return c;
}

export function outBandNames(cfg: ParamConfigSet, withSigma: boolean): string[] {
  const free = PARAM_KEYS.filter((k) => cfg[k].mode !== "fixed" && cfg[k].max - cfg[k].min > 1e-12);
  return [...free, ...(withSigma ? free.map((k) => `sigma_${k}`) : []), "RMSE", "STATUS"];
}

export interface RasterHooks {
  progress: (p: { processed: number; total: number; valid: number; failed: number; message: string }) => Promise<void>;
  cancelled: () => Promise<boolean>;
  checkpoint: (rowsDone: number, counters: { processed: number; valid: number; failed: number }) => Promise<void>;
}

export async function runRasterJob(
  jobId: number,
  ras: RasterInfo,
  jc: RasterJobConfig,
  srf: SrfSet | undefined,
  outDir: string,
  hooks: RasterHooks,
  resume?: { rowsDone: number; processed: number; valid: number; failed: number },
): Promise<{ cancelled: boolean; summary?: Record<string, unknown>; errors: string[] }> {
  const t0 = Date.now();
  const a = Math.max(1, Math.floor(jc.aggregate));
  const W = Math.floor(ras.width / a);
  const H = Math.floor(ras.height / a);
  const names = outBandNames(jc.cfg, jc.withSigma);
  const nFreeBands = names.length;
  const arrays = names.map((n) => new Float32Array(W * H).fill(n === "STATUS" ? STATUS.NODATA : NODATA_OUT));
  const partial = path.join(outDir, "partial.bin");
  ensureDir(outDir);
  let startRow = 0;
  let processed = 0;
  let valid = 0;
  let failed = 0;
  if (resume && resume.rowsDone > 0 && fs.existsSync(partial)) {
    const b = fs.readFileSync(partial);
    const f = new Float32Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength));
    if (f.length === W * H * nFreeBands) {
      arrays.forEach((arr, i) => arr.set(f.subarray(i * W * H, (i + 1) * W * H)));
      startRow = resume.rowsDone;
      processed = resume.processed;
      valid = resume.valid;
      failed = resume.failed;
    }
  }
  const model = new ForwardModel({ srf, step: jc.step });
  const cfg = withGeometry(jc.cfg, jc.geometry);
  const inRoi = roiTest(jc.roi);
  const samples = [...new Set([...jc.bandMap, ...(jc.mask.sclBand ? [jc.mask.sclBand] : []), ...(jc.mask.maskBand ? [jc.mask.maskBand] : [])])];
  const pos = (b: number) => samples.indexOf(b);
  const total = W * H;
  const errors: string[] = [];
  let lastReport = 0;
  const freeKeys = names.filter((n) => (PARAM_KEYS as readonly string[]).includes(n)) as ParamKey[];
  const obs = new Float64Array(10);
  const sub = new Float64Array(10);
  const statusCount = [0, 0, 0, 0, 0];

  for (let oy0 = startRow; oy0 < H; oy0 += jc.tileRows) {
    const oy1 = Math.min(H, oy0 + jc.tileRows);
    const data = await readWindow(ras.filePath, samples, [0, oy0 * a, W * a, oy1 * a]);
    const rowsInTile = (oy1 - oy0) * a;
    const stride = W * a;
    void rowsInTile;
    for (let oy = oy0; oy < oy1; oy++) {
      for (let ox = 0; ox < W; ox++) {
        if (processed % 16 === 0) {
          const now = Date.now();
          if (now - lastReport > 250) {
            lastReport = now;
            if (await hooks.cancelled()) return { cancelled: true, errors };
            await hooks.progress({ processed, total, valid, failed, message: `row ${oy + 1}/${H}` });
            await yieldToLoop();
          }
        }
        const oi = oy * W + ox;
        obs.fill(0);
        let nValid = 0;
        const invalidHist = [0, 0, 0, 0, 0];
        for (let sy = 0; sy < a; sy++) {
          for (let sx = 0; sx < a; sx++) {
            const gx = ox * a + sx;
            const gy = oy * a + sy;
            const li = (gy - oy0 * a) * stride + gx;
            for (let b = 0; b < 10; b++) sub[b] = data[pos(jc.bandMap[b])][li] * jc.scale + jc.offset;
            const raw0 = data[pos(jc.bandMap[0])][li];
            const scl = jc.mask.sclBand ? data[pos(jc.mask.sclBand)][li] : null;
            const mk = jc.mask.maskBand ? data[pos(jc.mask.maskBand)][li] : null;
            const st = classify(sub, raw0, scl, mk, jc.mask, inRoi(gx, gy));
            if (st === STATUS.VALID) {
              nValid++;
              for (let b = 0; b < 10; b++) obs[b] += sub[b];
            } else invalidHist[st]++;
          }
        }
        processed++;
        let status: number = STATUS.VALID;
        if (nValid < Math.ceil((a * a) / 2)) {
          status = invalidHist.indexOf(Math.max(...invalidHist));
          if (status === STATUS.VALID) status = STATUS.INVALID;
        }
        arrays[nFreeBands - 1][oi] = status;
        statusCount[status]++;
        if (status !== STATUS.VALID) continue;
        for (let b = 0; b < 10; b++) obs[b] /= nValid;
        try {
          const r: InversionResult = invert(model, cfg, obs, jc.settings, { withSigma: jc.withSigma, seedOffset: oi });
          freeKeys.forEach((k, i) => (arrays[i][oi] = r.params[k]));
          if (jc.withSigma) freeKeys.forEach((k, i) => (arrays[freeKeys.length + i][oi] = r.sigma?.[k] ?? NODATA_OUT));
          arrays[nFreeBands - 2][oi] = r.rmse;
          valid++;
        } catch (e) {
          failed++;
          arrays[nFreeBands - 1][oi] = STATUS.INVALID;
          if (errors.length < 20) errors.push(`pixel (${ox},${oy}): ${(e as Error).message}`);
        }
      }
    }
    // checkpoint after each tile
    const flat = new Float32Array(W * H * nFreeBands);
    arrays.forEach((arr, i) => flat.set(arr, i * W * H));
    fs.writeFileSync(partial, Buffer.from(flat.buffer));
    await hooks.checkpoint(oy1, { processed, valid, failed });
  }

  const bands: OutBand[] = names.map((n, i) => ({ name: n, data: arrays[i] }));
  writeTiff(path.join(outDir, "retrieval.tif"), {
    width: W,
    height: H,
    bands,
    geo: ras.geo,
    originX: ras.originX,
    originY: ras.originY,
    resX: ras.resX * a,
    resY: ras.resY * a,
    nodata: NODATA_OUT,
    epsgFallback: undefined,
  });
  const stats: Record<string, { mean: number; sd: number; min: number; max: number; n: number }> = {};
  for (const [i, n] of names.entries()) {
    if (n === "STATUS") continue;
    const vals: number[] = [];
    for (let k = 0; k < W * H; k++) if (arrays[nFreeBands - 1][k] === STATUS.VALID && arrays[i][k] !== NODATA_OUT) vals.push(arrays[i][k]);
    stats[n] = { mean: mean(vals), sd: std(vals), min: vals.length ? Math.min(...vals) : NaN, max: vals.length ? Math.max(...vals) : NaN, n: vals.length };
  }
  const key = arrays[Math.max(0, freeKeys.indexOf("Cw"))];
  const summary = {
    width: W,
    height: H,
    bands: names,
    statusCount: { nodata: statusCount[0], masked: statusCount[1], invalid: statusCount[2], outsideRoi: statusCount[3], retrieved: valid },
    stats,
    seconds: (Date.now() - t0) / 1000,
    checksum: checksum(key, 5),
    crs: ras.crs,
    transform: { originX: ras.originX, originY: ras.originY, pixelX: ras.resX * a, pixelY: -ras.resY * a },
    aggregate: a,
  };
  fs.rmSync(partial, { force: true });
  return { cancelled: false, summary, errors };
}

/** Single-pixel read + inversion (interactive mode) */
export async function readPixel(ras: RasterInfo, jc: Pick<RasterJobConfig, "bandMap" | "scale" | "offset" | "mask">, x: number, y: number) {
  const samples = [...new Set([...jc.bandMap, ...(jc.mask.sclBand ? [jc.mask.sclBand] : []), ...(jc.mask.maskBand ? [jc.mask.maskBand] : [])])];
  const data = await readWindow(ras.filePath, samples, [x, y, x + 1, y + 1]);
  const refl = jc.bandMap.map((b) => data[samples.indexOf(b)][0] * jc.scale + jc.offset);
  const raw0 = data[samples.indexOf(jc.bandMap[0])][0];
  const scl = jc.mask.sclBand ? data[samples.indexOf(jc.mask.sclBand)][0] : null;
  const mk = jc.mask.maskBand ? data[samples.indexOf(jc.mask.maskBand)][0] : null;
  const status = classify(refl, raw0, scl, mk, jc.mask, true);
  return { refl, status, scl };
}
