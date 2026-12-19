import path from "path";
import { eq } from "drizzle-orm";
import { db } from "@/db";
import {
  experiments,
  inversionJobs,
  rasterOutputs,
  satelliteScenes,
} from "@/db/schema";
import {
  N_S2_BANDS,
  type InversionAlgorithm,
  type ObjectiveType,
  type ParameterConfigMap,
} from "./constants";
import {
  OUTPUTS_DIR,
  isPixelInRoi,
  loadGeoTiffFromFile,
  writeSingleBandGeoTiff,
  type RoiSpec,
} from "./geotiff";
import { buildLutTable, runInversion } from "./inversion";

// Global cancellation registry across server hot reloads
const globalCancelFlags = globalThis as typeof globalThis & {
  __prosailJobCancelFlags?: Map<number, "cancel" | "pause">;
  __prosailJobActiveSet?: Set<number>;
};

if (!globalCancelFlags.__prosailJobCancelFlags) {
  globalCancelFlags.__prosailJobCancelFlags = new Map();
}
if (!globalCancelFlags.__prosailJobActiveSet) {
  globalCancelFlags.__prosailJobActiveSet = new Set();
}

export function signalJobControl(jobId: number, action: "cancel" | "pause"): void {
  globalCancelFlags.__prosailJobCancelFlags!.set(jobId, action);
}

export interface RasterJobConfig {
  algorithm: InversionAlgorithm;
  objective: ObjectiveType;
  constraints: ParameterConfigMap;
  seed: number;
  lutSize?: number;
  lutK?: number;
  maxIter?: number;
  bandMask?: boolean[];
  regWeight?: number;
  tileSize?: number;
  applyMask?: boolean;
  scaleDivisor?: number; // 1 for 0..1 reflectance, 10000 for S2 DN
}

/**
 * Starts or resumes a tile-based spatial GeoTIFF inversion job asynchronously
 * with PostgreSQL checkpointing after every tile so it can be paused, cancelled,
 * and resumed reliably on CPU-only hardware.
 */
export function launchRasterJobAsync(jobId: number): void {
  if (globalCancelFlags.__prosailJobActiveSet!.has(jobId)) return;
  globalCancelFlags.__prosailJobActiveSet!.add(jobId);
  globalCancelFlags.__prosailJobCancelFlags!.delete(jobId);

  void executeRasterJob(jobId)
    .catch(async (err) => {
      console.error(`Raster job ${jobId} failed:`, err);
      await db
        .update(inversionJobs)
        .set({
          status: "failed",
          errorLogJson: [String(err?.message ?? err)],
          updatedAt: new Date(),
        })
        .where(eq(inversionJobs.id, jobId));
    })
    .finally(() => {
      globalCancelFlags.__prosailJobActiveSet!.delete(jobId);
      globalCancelFlags.__prosailJobCancelFlags!.delete(jobId);
    });
}

async function executeRasterJob(jobId: number): Promise<void> {
  const [job] = await db
    .select()
    .from(inversionJobs)
    .where(eq(inversionJobs.id, jobId));
  if (!job || !job.sceneId) {
    throw new Error("Job or scene not found");
  }

  const [scene] = await db
    .select()
    .from(satelliteScenes)
    .where(eq(satelliteScenes.id, job.sceneId));
  if (!scene) {
    throw new Error("Satellite scene not found");
  }

  await db
    .update(inversionJobs)
    .set({ status: "running", updatedAt: new Date() })
    .where(eq(inversionJobs.id, jobId));

  const cfg = job.configJson as unknown as RasterJobConfig;
  const roi = (job.roiJson ?? { type: "full" }) as unknown as RoiSpec;
  const loaded = await loadGeoTiffFromFile(scene.filePath);
  const { width, height, affineTransform, epsgCode, noDataValue, hasMask } = loaded.meta;
  const totalPixels = width * height;
  const tileSize = Math.max(80, Math.min(400, cfg.tileSize ?? 160));
  const totalTiles = Math.ceil(totalPixels / tileSize);
  const bandMapping = (scene.bandMappingJson ?? {}) as Record<string, number>;
  const bandIds = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"];
  const scaleDiv =
    cfg.scaleDivisor ??
    (loaded.meta.previewStats.scaleHint === "s2_dn_0_10000" ? 10000 : 1);
  const applyMask = cfg.applyMask !== false;

  // Allocate or restore checkpoint arrays
  const cp = (job.checkpointDataJson ?? {}) as {
    cw?: number[];
    lai?: number[];
    cab?: number[];
    cm?: number[];
    rmse?: number[];
    unc?: number[];
  };

  const cwArr = new Float32Array(totalPixels).fill(noDataValue);
  const laiArr = new Float32Array(totalPixels).fill(noDataValue);
  const cabArr = new Float32Array(totalPixels).fill(noDataValue);
  const cmArr = new Float32Array(totalPixels).fill(noDataValue);
  const rmseArr = new Float32Array(totalPixels).fill(noDataValue);
  const uncArr = new Float32Array(totalPixels).fill(noDataValue);

  if (cp.cw && cp.cw.length === totalPixels) cwArr.set(cp.cw);
  if (cp.lai && cp.lai.length === totalPixels) laiArr.set(cp.lai);
  if (cp.cab && cp.cab.length === totalPixels) cabArr.set(cp.cab);
  if (cp.cm && cp.cm.length === totalPixels) cmArr.set(cp.cm);
  if (cp.rmse && cp.rmse.length === totalPixels) rmseArr.set(cp.rmse);
  if (cp.unc && cp.unc.length === totalPixels) uncArr.set(cp.unc);

  // Build shared LUT once for LUT or Hybrid algorithms
  const lut =
    cfg.algorithm === "lut" || cfg.algorithm === "hybrid"
      ? buildLutTable(cfg.constraints, cfg.lutSize ?? 700, "lhs", cfg.seed ?? 42)
      : undefined;

  let startTile = job.checkpointTileIndex ?? 0;
  let processedUnits = startTile * tileSize;
  let validUnits = job.validUnits ?? 0;
  let failedUnits = job.failedUnits ?? 0;
  const errors: string[] = Array.isArray(job.errorLogJson) ? [...job.errorLogJson] : [];

  for (let tileIdx = startTile; tileIdx < totalTiles; tileIdx++) {
    const signal = globalCancelFlags.__prosailJobCancelFlags!.get(jobId);
    if (signal === "cancel" || signal === "pause") {
      await db
        .update(inversionJobs)
        .set({
          status: signal === "cancel" ? "cancelled" : "paused",
          processedUnits,
          validUnits,
          failedUnits,
          checkpointTileIndex: tileIdx,
          checkpointDataJson:
            signal === "pause"
              ? {
                  cw: Array.from(cwArr),
                  lai: Array.from(laiArr),
                  cab: Array.from(cabArr),
                  cm: Array.from(cmArr),
                  rmse: Array.from(rmseArr),
                  unc: Array.from(uncArr),
                }
              : {},
          updatedAt: new Date(),
        })
        .where(eq(inversionJobs.id, jobId));
      return;
    }

    const startPx = tileIdx * tileSize;
    const endPx = Math.min(totalPixels, startPx + tileSize);

    for (let i = startPx; i < endPx; i++) {
      const y = Math.floor(i / width);
      const x = i % width;

      if (!isPixelInRoi(x, y, roi)) continue;

      if (applyMask && hasMask) {
        const maskBandIdx = bandMapping.MASK ?? 10;
        const mVal = Math.round(loaded.bands[maskBandIdx]?.[i] ?? 0);
        if (mVal !== 0) continue; // skip cloud (1), shadow (2), NoData (3)
      }

      const obs = new Array<number>(N_S2_BANDS);
      let invalid = false;
      for (let b = 0; b < N_S2_BANDS; b++) {
        const bIdx = bandMapping[bandIds[b]] ?? b;
        const raw = loaded.bands[bIdx]?.[i];
        if (raw === undefined || !Number.isFinite(raw) || raw === noDataValue) {
          invalid = true;
          break;
        }
        const scaled = raw / scaleDiv;
        if (scaled < -0.05 || scaled > 1.2) {
          invalid = true;
          break;
        }
        obs[b] = Math.max(0.0005, Math.min(0.98, scaled));
      }
      if (invalid) continue;

      try {
        const res = runInversion({
          algorithm: cfg.algorithm,
          objective: cfg.objective,
          constraints: cfg.constraints,
          observedBands: obs,
          bandMask: cfg.bandMask,
          regWeight: cfg.regWeight ?? 1.0,
          seed: (cfg.seed ?? 42) + i,
          maxIter: cfg.maxIter ?? (cfg.algorithm === "de" ? 18 : 14),
          lutK: cfg.lutK ?? 10,
          precomputedLut: lut,
        });

        cwArr[i] = res.params.Cw;
        laiArr[i] = res.params.LAI;
        cabArr[i] = res.params.Cab;
        cmArr[i] = res.params.Cm;
        rmseArr[i] = res.rmse;
        uncArr[i] = Math.min(0.03, Math.max(0.0012, res.rmse * 0.65 + 0.0011));
        validUnits++;
      } catch (e) {
        failedUnits++;
        if (errors.length < 25) {
          errors.push(`px(${x},${y}): ${String((e as Error)?.message ?? e)}`);
        }
      }
    }

    processedUnits = endPx;
    await db
      .update(inversionJobs)
      .set({
        processedUnits,
        validUnits,
        failedUnits,
        checkpointTileIndex: tileIdx + 1,
        errorLogJson: errors,
        updatedAt: new Date(),
      })
      .where(eq(inversionJobs.id, jobId));

    // Yield to Node event loop so HTTP UI polling & cancel requests stay instant
    await new Promise((resolve) => setImmediate(resolve));
  }

  // Write final GeoTIFF output maps preserving exact CRS & Affine Transform
  const maps: { key: string; arr: Float32Array }[] = [
    { key: "Cw", arr: cwArr },
    { key: "LAI", arr: laiArr },
    { key: "Cab", arr: cabArr },
    { key: "Cm", arr: cmArr },
    { key: "RMSE", arr: rmseArr },
    { key: "Cw_uncertainty", arr: uncArr },
  ];

  // Clean old outputs if resuming from an earlier run of same job
  await db.delete(rasterOutputs).where(eq(rasterOutputs.jobId, jobId));

  const outMapMeta: Record<string, { filePath: string; mean: number; min: number; max: number }> = {};

  let meanCw = 0;
  let meanRmse = 0;

  for (const mp of maps) {
    const outFile = path.join(OUTPUTS_DIR, `job_${jobId}_${mp.key}.tif`);
    await writeSingleBandGeoTiff(outFile, mp.arr, {
      width,
      height,
      affineTransform,
      epsgCode,
      noDataValue,
    });
    let mn = Infinity, mx = -Infinity, sum = 0, sq = 0, cnt = 0;
    for (let i = 0; i < totalPixels; i++) {
      const v = mp.arr[i];
      if (v === noDataValue || !Number.isFinite(v)) continue;
      if (v < mn) mn = v;
      if (v > mx) mx = v;
      sum += v;
      sq += v * v;
      cnt++;
    }
    const mean = cnt > 0 ? sum / cnt : 0;
    const std = cnt > 1 ? Math.sqrt(Math.max(0, sq / cnt - mean * mean)) : 0;
    if (mp.key === "Cw") meanCw = mean;
    if (mp.key === "RMSE") meanRmse = mean;

    await db.insert(rasterOutputs).values({
      jobId,
      sceneId: scene.id,
      parameterName: mp.key,
      acquisitionDate: scene.acquisitionDate,
      filePath: outFile,
      minVal: cnt > 0 ? Number(mn.toFixed(6)) : 0,
      maxVal: cnt > 0 ? Number(mx.toFixed(6)) : 0,
      meanVal: Number(mean.toFixed(6)),
      stdVal: Number(std.toFixed(6)),
      validPixelCount: cnt,
    });
    outMapMeta[mp.key] = {
      filePath: outFile,
      mean: Number(mean.toFixed(5)),
      min: cnt > 0 ? Number(mn.toFixed(5)) : 0,
      max: cnt > 0 ? Number(mx.toFixed(5)) : 0,
    };
  }

  await db
    .update(inversionJobs)
    .set({
      status: "completed",
      processedUnits: totalPixels,
      validUnits,
      failedUnits,
      checkpointDataJson: { finished: true },
      outputMapsJson: outMapMeta,
      completedAt: new Date(),
      updatedAt: new Date(),
    })
    .where(eq(inversionJobs.id, jobId));

  await db
    .update(experiments)
    .set({
      status: "completed",
      summaryMetricsJson: {
        validPixels: validUnits,
        failedPixels: failedUnits,
        meanCw: Number(meanCw.toFixed(5)),
        meanRmse: Number(meanRmse.toFixed(5)),
      },
      outputPath: OUTPUTS_DIR,
      updatedAt: new Date(),
    })
    .where(eq(experiments.id, job.experimentId));
}
