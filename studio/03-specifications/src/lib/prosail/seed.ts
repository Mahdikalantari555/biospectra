import path from "path";
import { eq } from "drizzle-orm";
import { db } from "@/db";
import {
  experiments,
  inversionJobs,
  projects,
  rasterOutputs,
  satelliteScenes,
  syntheticDatasets,
} from "@/db/schema";
import {
  MODEL_VERSION,
  SRF_VERSION,
  getDefaultConstraints,
} from "./constants";
import {
  OUTPUTS_DIR,
  generateBuiltInSampleScenes,
  loadGeoTiffFromFile,
  writeSingleBandGeoTiff,
} from "./geotiff";
import { buildLutTable, runInversion } from "./inversion";
import { computeRetrievalMetrics, generateSyntheticDataset } from "./sampling";

let seedPromise: Promise<number> | null = null;

/**
 * Ensures the database has a baseline research project, 3 built-in multi-date Sentinel-2 GeoTIFF
 * scenes, a synthetic benchmark experiment, and a completed sample inversion map set.
 * Safe to invoke repeatedly across concurrent API requests (idempotent singleton guard).
 */
export async function ensureSeededDatabase(): Promise<number> {
  if (!seedPromise) {
    seedPromise = runSeedInternal().catch((err) => {
      seedPromise = null;
      throw err;
    });
  }
  return seedPromise;
}

async function runSeedInternal(): Promise<number> {
  const existingProjects = await db.select().from(projects).limit(1);
  let projectId: number;

  if (existingProjects.length > 0) {
    projectId = existingProjects[0].id;
  } else {
    const [proj] = await db
      .insert(projects)
      .values({
        name: "پروژه مرجع تخمین EWT حوضه زاینده‌رود (Sentinel-2 L2A)",
        description:
          "پروژه پژوهشی پیش‌فرض شامل داده مصنوعی اعتبارسنجی PROSAIL و سری زمانی ۳‌تاریخه تصاویر Sentinel-2 منطقه کشاورزی اصفهان (EPSG:32639).",
        storageMode: "hybrid",
        modelVersion: MODEL_VERSION,
        srfVersion: SRF_VERSION,
        defaultSeed: 42,
      })
      .returning();
    projectId = proj.id;
  }

  // Ensure 3 built-in multi-date sample Sentinel-2 GeoTIFF scenes exist
  const existingScenes = await db
    .select()
    .from(satelliteScenes)
    .where(eq(satelliteScenes.projectId, projectId));

  let peakSceneId: number | null = null;
  if (existingScenes.length === 0) {
    const sampleFiles = await generateBuiltInSampleScenes();
    for (const s of sampleFiles) {
      const [inserted] = await db
        .insert(satelliteScenes)
        .values({
          projectId,
          name: s.name,
          acquisitionDate: s.acquisitionDate,
          crs: s.meta.crs,
          width: s.meta.width,
          height: s.meta.height,
          pixelSizeX: s.meta.pixelSizeX,
          pixelSizeY: s.meta.pixelSizeY,
          affineTransformJson: s.meta.affineTransform,
          bandCount: s.meta.bandCount,
          bandMappingJson: s.meta.suggestedBandMapping,
          resolutionPolicy: "use_20m_common",
          noDataValue: s.meta.noDataValue,
          hasMask: s.meta.hasMask,
          maskStatsJson: s.meta.maskStats,
          filePath: s.filePath,
          isBuiltInSample: true,
          previewStatsJson: s.meta.previewStats,
        })
        .returning();
      if (s.acquisitionDate === "2025-06-15") peakSceneId = inserted.id;
    }
  } else {
    peakSceneId =
      existingScenes.find((s) => s.acquisitionDate === "2025-06-15")?.id ??
      existingScenes[0].id;
  }

  // Ensure at least 1 synthetic dataset exists
  const existingDatasets = await db
    .select()
    .from(syntheticDatasets)
    .where(eq(syntheticDatasets.projectId, projectId))
    .limit(1);

  if (existingDatasets.length === 0) {
    const constraints = getDefaultConstraints();
    // Vary core biophysical traits, fix viewing geometry
    constraints.N.mode = "bounded";
    constraints.Cab.mode = "bounded";
    constraints.Cw.mode = "bounded";
    constraints.LAI.mode = "bounded";
    constraints.Cm.mode = "prior";
    constraints.Car.mode = "fixed";
    constraints.ALA.mode = "fixed";
    constraints.psoil.mode = "bounded";

    const records = generateSyntheticDataset({
      constraints,
      samplingMethod: "lhs",
      sampleCount: 40,
      noiseStd: 0.005,
      noiseMode: "additive",
      seed: 42,
    });

    await db.insert(syntheticDatasets).values({
      projectId,
      name: "مجموعه اعتبارسنجی LHS (۴۰ نمونه، نویز ۰.۰۰۵)",
      samplingMethod: "lhs",
      sampleCount: records.length,
      noiseStd: 0.005,
      noiseMode: "additive",
      seed: 42,
      parameterBoundsJson: constraints,
      fixedParamsJson: { Car: 8.5, ALA: 50, hspot: 0.05, tts: 30, tto: 5, psi: 90 },
      recordsJson: records,
    });

    // Run a compact Hybrid vs LUT benchmark experiment so Results Explorer & Dashboard are immediately populated
    const lut = buildLutTable(constraints, 900, "lhs", 42);
    const truthsCw: number[] = [];
    const truthsLai: number[] = [];
    const truthsCab: number[] = [];
    const hybCw: number[] = [];
    const hybLai: number[] = [];
    const hybCab: number[] = [];
    const rmses: number[] = [];

    for (const rec of records.slice(0, 20)) {
      const inv = runInversion({
        algorithm: "hybrid",
        objective: "regularized",
        constraints,
        observedBands: rec.noisyBands,
        precomputedLut: lut,
        maxIter: 12,
        seed: 42,
      });
      truthsCw.push(rec.params.Cw);
      truthsLai.push(rec.params.LAI);
      truthsCab.push(rec.params.Cab);
      hybCw.push(inv.params.Cw);
      hybLai.push(inv.params.LAI);
      hybCab.push(inv.params.Cab);
      rmses.push(inv.rmse);
    }

    const cwMetrics = computeRetrievalMetrics("Cw", truthsCw, hybCw, 20);
    const laiMetrics = computeRetrievalMetrics("LAI", truthsLai, hybLai, 20);
    const cabMetrics = computeRetrievalMetrics("Cab", truthsCab, hybCab, 20);
    const meanRmse = rmses.reduce((a, b) => a + b, 0) / rmses.length;

    await db.insert(experiments).values({
      projectId,
      name: "بنچمارک مصنوعی EWT — الگوریتم ترکیبی (LUT+NLS)",
      mode: "synthetic",
      status: "completed",
      algorithm: "hybrid",
      objective: "regularized",
      seed: 42,
      modelVersion: MODEL_VERSION,
      srfVersion: SRF_VERSION,
      configJson: {
        samplingMethod: "lhs",
        sampleCount: 20,
        noiseStd: 0.005,
        lutSize: 900,
      },
      summaryMetricsJson: {
        meanSpectralRmse: Number(meanRmse.toFixed(5)),
        Cw: cwMetrics,
        LAI: laiMetrics,
        Cab: cabMetrics,
        pairs: truthsCw.map((t, idx) => ({
          truthCw: Number(t.toFixed(5)),
          estCw: Number(hybCw[idx].toFixed(5)),
          truthLai: Number(truthsLai[idx].toFixed(3)),
          estLai: Number(hybLai[idx].toFixed(3)),
          truthCab: Number(truthsCab[idx].toFixed(2)),
          estCab: Number(hybCab[idx].toFixed(2)),
          rmse: Number(rmses[idx].toFixed(5)),
        })),
      },
      notes: "آزمایش مرجع اولیه برای اعتبارسنجی بازیابی EWT روی طیف‌های Sentinel-2 L2A",
      outputPath: ".data/outputs/seed_synthetic_benchmark",
    });
  }

  // Ensure a completed spatial raster run exists for the peak scene so Temporal & Results Explorer have real GeoTIFFs ready
  const existingJobs = await db.select().from(inversionJobs).limit(1);
  if (existingJobs.length === 0 && peakSceneId !== null) {
    const [scene] = await db
      .select()
      .from(satelliteScenes)
      .where(eq(satelliteScenes.id, peakSceneId));
    if (scene) {
      const loaded = await loadGeoTiffFromFile(scene.filePath);
      const { width, height, affineTransform, epsgCode, noDataValue } = loaded.meta;
      const total = width * height;
      const constraints = getDefaultConstraints();
      constraints.Car.mode = "fixed";
      constraints.ALA.mode = "fixed";
      constraints.N.mode = "prior";
      constraints.Cm.mode = "prior";

      const lut = buildLutTable(constraints, 650, "lhs", 77);
      const cwArr = new Float32Array(total).fill(noDataValue);
      const laiArr = new Float32Array(total).fill(noDataValue);
      const cabArr = new Float32Array(total).fill(noDataValue);
      const cmArr = new Float32Array(total).fill(noDataValue);
      const rmseArr = new Float32Array(total).fill(noDataValue);
      const uncArr = new Float32Array(total).fill(noDataValue);

      let validCount = 0;
      let sumCw = 0;
      let sumRmse = 0;

      for (let i = 0; i < total; i++) {
        const m = loaded.meta.hasMask ? Math.round(loaded.bands[10][i]) : 0;
        if (m !== 0 || loaded.bands[0][i] === noDataValue) continue;
        const obs = Array.from({ length: 10 }, (_, b) => loaded.bands[b][i]);
        const inv = runInversion({
          algorithm: "lut",
          objective: "regularized",
          constraints,
          observedBands: obs,
          precomputedLut: lut,
          lutK: 10,
        });
        cwArr[i] = inv.params.Cw;
        laiArr[i] = inv.params.LAI;
        cabArr[i] = inv.params.Cab;
        cmArr[i] = inv.params.Cm;
        rmseArr[i] = inv.rmse;
        // Fast analytical local uncertainty proxy proportional to spectral fit residual / SWIR sensitivity
        uncArr[i] = Math.min(0.025, Math.max(0.0015, inv.rmse * 0.62 + 0.0012));
        validCount++;
        sumCw += inv.params.Cw;
        sumRmse += inv.rmse;
      }

      const [exp] = await db
        .insert(experiments)
        .values({
          projectId,
          name: `وارون‌سازی مکانی نمونه (${scene.acquisitionDate})`,
          mode: "satellite",
          status: "completed",
          algorithm: "lut",
          objective: "regularized",
          seed: 77,
          modelVersion: MODEL_VERSION,
          srfVersion: SRF_VERSION,
          configJson: { sceneId: scene.id, lutSize: 650, resolutionPolicy: "use_20m_common" },
          summaryMetricsJson: {
            validPixels: validCount,
            meanCw: Number((sumCw / Math.max(1, validCount)).toFixed(5)),
            meanRmse: Number((sumRmse / Math.max(1, validCount)).toFixed(5)),
          },
          notes: "تولید خودکار نقشه‌های پایه GeoTIFF برای صحنه اوج پوشش گیاهی اصفهان",
          outputPath: path.join(OUTPUTS_DIR, `scene_${scene.id}_seed`),
        })
        .returning();

      const [job] = await db
        .insert(inversionJobs)
        .values({
          experimentId: exp.id,
          sceneId: scene.id,
          jobType: "raster",
          executionMode: "background",
          status: "completed",
          totalUnits: total,
          processedUnits: total,
          validUnits: validCount,
          failedUnits: 0,
          checkpointTileIndex: 1,
          checkpointDataJson: { finished: true },
          roiJson: { type: "full" },
          configJson: { algorithm: "lut", objective: "regularized", lutSize: 650 },
          outputMapsJson: {},
          completedAt: new Date(),
        })
        .returning();

      const maps: { key: string; arr: Float32Array }[] = [
        { key: "Cw", arr: cwArr },
        { key: "LAI", arr: laiArr },
        { key: "Cab", arr: cabArr },
        { key: "Cm", arr: cmArr },
        { key: "RMSE", arr: rmseArr },
        { key: "Cw_uncertainty", arr: uncArr },
      ];

      const outMapMeta: Record<string, { filePath: string; mean: number; min: number; max: number }> = {};

      for (const mp of maps) {
        const outFile = path.join(OUTPUTS_DIR, `job_${job.id}_${mp.key}.tif`);
        await writeSingleBandGeoTiff(outFile, mp.arr, {
          width,
          height,
          affineTransform,
          epsgCode,
          noDataValue,
        });
        let mn = Infinity, mx = -Infinity, sum = 0, sq = 0, cnt = 0;
        for (let i = 0; i < total; i++) {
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
        await db.insert(rasterOutputs).values({
          jobId: job.id,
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
        .set({ outputMapsJson: outMapMeta })
        .where(eq(inversionJobs.id, job.id));
    }
  }

  return projectId;
}
