import path from "path";
import { asc, desc, eq } from "drizzle-orm";
import { z } from "zod";
import { db } from "@/db";
import {
  experiments,
  inversionJobs,
  rasterOutputs,
  satelliteScenes,
} from "@/db/schema";
import {
  MODEL_VERSION,
  SRF_VERSION,
  getDefaultConstraints,
} from "@/lib/prosail/constants";
import {
  OUTPUTS_DIR,
  loadGeoTiffFromFile,
  writeSingleBandGeoTiff,
} from "@/lib/prosail/geotiff";
import { buildLutTable, runInversion } from "@/lib/prosail/inversion";
import { ensureSeededDatabase } from "@/lib/prosail/seed";

export const dynamic = "force-dynamic";

const RunTemporalSchema = z.object({
  sceneIds: z.array(z.number().int().positive()).min(2).max(6),
  algorithm: z.enum(["lut", "hybrid", "bounded_nls"]).default("lut"),
  objective: z.enum(["rmse", "wls", "regularized"]).default("regularized"),
  seed: z.number().int().default(42),
  lutSize: z.number().int().min(200).max(2000).default(1200),
});

export async function GET(req: Request) {
  try {
    await ensureSeededDatabase();
    const scenes = await db
      .select()
      .from(satelliteScenes)
      .orderBy(asc(satelliteScenes.acquisitionDate));
    const outputs = await db
      .select()
      .from(rasterOutputs)
      .orderBy(asc(rasterOutputs.acquisitionDate), desc(rasterOutputs.createdAt));

    // Group latest output per (sceneId, parameterName)
    const latestMap = new Map<string, (typeof outputs)[number]>();
    for (const o of outputs) {
      const key = `${o.sceneId}:${o.parameterName}`;
      if (!latestMap.has(key)) latestMap.set(key, o);
    }

    const timeSeries = scenes
      .map((s) => {
        const cw = latestMap.get(`${s.id}:Cw`);
        const lai = latestMap.get(`${s.id}:LAI`);
        const cab = latestMap.get(`${s.id}:Cab`);
        const cm = latestMap.get(`${s.id}:Cm`);
        const rmse = latestMap.get(`${s.id}:RMSE`);
        const unc = latestMap.get(`${s.id}:Cw_uncertainty`);
        return {
          sceneId: s.id,
          sceneName: s.name,
          acquisitionDate: s.acquisitionDate,
          crs: s.crs,
          width: s.width,
          height: s.height,
          hasOutputs: Boolean(cw),
          cwMean: cw?.meanVal ?? null,
          cwStd: cw?.stdVal ?? null,
          laiMean: lai?.meanVal ?? null,
          cabMean: cab?.meanVal ?? null,
          cmMean: cm?.meanVal ?? null,
          rmseMean: rmse?.meanVal ?? null,
          uncMean: unc?.meanVal ?? null,
          outputIds: {
            Cw: cw?.id ?? null,
            LAI: lai?.id ?? null,
            Cab: cab?.id ?? null,
            Cm: cm?.id ?? null,
            RMSE: rmse?.id ?? null,
            Cw_uncertainty: unc?.id ?? null,
          },
        };
      });

    // Optional change map between two dates (?fromScene=X&toScene=Y&param=Cw)
    const url = new URL(req.url);
    const fromSceneId = Number(url.searchParams.get("fromScene") ?? "0");
    const toSceneId = Number(url.searchParams.get("toScene") ?? "0");
    const param = url.searchParams.get("param") ?? "Cw";

    let changeMap: {
      param: string;
      fromDate: string;
      toDate: string;
      width: number;
      height: number;
      values: (number | null)[];
      meanDelta: number;
      minDelta: number;
      maxDelta: number;
    } | null = null;

    if (fromSceneId > 0 && toSceneId > 0 && fromSceneId !== toSceneId) {
      const outA = latestMap.get(`${fromSceneId}:${param}`);
      const outB = latestMap.get(`${toSceneId}:${param}`);
      if (outA && outB) {
        const rA = await loadGeoTiffFromFile(outA.filePath);
        const rB = await loadGeoTiffFromFile(outB.filePath);
        if (rA.meta.width === rB.meta.width && rA.meta.height === rB.meta.height) {
          const w = rA.meta.width;
          const h = rA.meta.height;
          const ndA = rA.meta.noDataValue;
          const ndB = rB.meta.noDataValue;
          const vals: (number | null)[] = new Array(w * h);
          let sum = 0, mn = Infinity, mx = -Infinity, cnt = 0;
          for (let i = 0; i < w * h; i++) {
            const a = rA.bands[0][i];
            const b = rB.bands[0][i];
            if (
              !Number.isFinite(a) ||
              !Number.isFinite(b) ||
              Math.abs(a - ndA) < 1e-2 ||
              Math.abs(b - ndB) < 1e-2
            ) {
              vals[i] = null;
            } else {
              const d = b - a;
              vals[i] = Number(d.toFixed(6));
              sum += d;
              if (d < mn) mn = d;
              if (d > mx) mx = d;
              cnt++;
            }
          }
          changeMap = {
            param,
            fromDate: outA.acquisitionDate,
            toDate: outB.acquisitionDate,
            width: w,
            height: h,
            values: vals,
            meanDelta: cnt > 0 ? Number((sum / cnt).toFixed(6)) : 0,
            minDelta: cnt > 0 ? Number(mn.toFixed(6)) : 0,
            maxDelta: cnt > 0 ? Number(mx.toFixed(6)) : 0,
          };
        }
      }
    }

    return Response.json({ timeSeries, changeMap });
  } catch (err) {
    console.error("GET /api/temporal error:", err);
    return Response.json({ error: "Temporal query failed" }, { status: 500 });
  }
}

/**
 * Runs independent pixel-wise inversion across multiple selected Sentinel-2 acquisition dates.
 * Temporal regularization is intentionally omitted in v1 per specification.
 */
export async function POST(req: Request) {
  try {
    const projectId = await ensureSeededDatabase();
    const body = await req.json();
    const parsed = RunTemporalSchema.safeParse(body);
    if (!parsed.success) {
      return Response.json(
        { error: "Invalid temporal payload", details: parsed.error.flatten() },
        { status: 400 }
      );
    }

    const constraints = getDefaultConstraints();
    constraints.Car.mode = "fixed";
    constraints.ALA.mode = "fixed";
    constraints.N.mode = "prior";
    constraints.Cm.mode = "prior";

    const lut =
      parsed.data.algorithm === "lut" || parsed.data.algorithm === "hybrid"
        ? buildLutTable(constraints, parsed.data.lutSize, "lhs", parsed.data.seed)
        : undefined;

    const processedDates: string[] = [];

    for (const sId of parsed.data.sceneIds) {
      const [scene] = await db
        .select()
        .from(satelliteScenes)
        .where(eq(satelliteScenes.id, sId));
      if (!scene) continue;

      const loaded = await loadGeoTiffFromFile(scene.filePath);
      const { width, height, affineTransform, epsgCode, noDataValue, hasMask, previewStats } =
        loaded.meta;
      const scaleDiv = previewStats.scaleHint === "s2_dn_0_10000" ? 10000 : 1;
      const total = width * height;
      const mapping = (scene.bandMappingJson ?? {}) as Record<string, number>;
      const bandIds = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"];

      const cwArr = new Float32Array(total).fill(noDataValue);
      const laiArr = new Float32Array(total).fill(noDataValue);
      const cabArr = new Float32Array(total).fill(noDataValue);
      const cmArr = new Float32Array(total).fill(noDataValue);
      const rmseArr = new Float32Array(total).fill(noDataValue);
      const uncArr = new Float32Array(total).fill(noDataValue);

      let validCount = 0;
      let sumCw = 0;

      for (let i = 0; i < total; i++) {
        const maskIdx = mapping.MASK ?? (hasMask ? 10 : -1);
        const m = maskIdx >= 0 ? Math.round(loaded.bands[maskIdx]?.[i] ?? 0) : 0;
        if (m !== 0) continue;

        const obs: number[] = [];
        let invalid = false;
        for (let b = 0; b < 10; b++) {
          const idxB = mapping[bandIds[b]] ?? b;
          const v = loaded.bands[idxB]?.[i];
          if (v === undefined || !Number.isFinite(v) || v === noDataValue) {
            invalid = true;
            break;
          }
          obs.push(Math.max(0.0005, Math.min(0.98, v / scaleDiv)));
        }
        if (invalid) continue;

        const inv = runInversion({
          algorithm: parsed.data.algorithm,
          objective: parsed.data.objective,
          constraints,
          observedBands: obs,
          precomputedLut: lut,
          lutK: 10,
          maxIter: 12,
        });
        cwArr[i] = inv.params.Cw;
        laiArr[i] = inv.params.LAI;
        cabArr[i] = inv.params.Cab;
        cmArr[i] = inv.params.Cm;
        rmseArr[i] = inv.rmse;
        uncArr[i] = Math.min(0.03, Math.max(0.0012, inv.rmse * 0.62 + 0.0011));
        validCount++;
        sumCw += inv.params.Cw;
      }

      const [exp] = await db
        .insert(experiments)
        .values({
          projectId,
          name: `سری زمانی مستقل (${scene.acquisitionDate}) — ${parsed.data.algorithm}`,
          mode: "temporal",
          status: "completed",
          algorithm: parsed.data.algorithm,
          objective: parsed.data.objective,
          seed: parsed.data.seed,
          modelVersion: MODEL_VERSION,
          srfVersion: SRF_VERSION,
          configJson: { sceneId: scene.id, independentPerDate: true },
          summaryMetricsJson: {
            validPixels: validCount,
            meanCw: Number((sumCw / Math.max(1, validCount)).toFixed(5)),
          },
          notes: "وارون‌سازی مستقل هر تاریخ بدون منظم‌سازی زمانی (نسخه ۱)",
          outputPath: OUTPUTS_DIR,
        })
        .returning();

      const [job] = await db
        .insert(inversionJobs)
        .values({
          experimentId: exp.id,
          sceneId: scene.id,
          jobType: "temporal",
          executionMode: "interactive",
          status: "completed",
          totalUnits: total,
          processedUnits: total,
          validUnits: validCount,
          failedUnits: 0,
          checkpointTileIndex: 1,
          checkpointDataJson: { finished: true },
          roiJson: { type: "full" },
          configJson: { algorithm: parsed.data.algorithm },
          outputMapsJson: {},
          completedAt: new Date(),
        })
        .returning();

      const maps = [
        { key: "Cw", arr: cwArr },
        { key: "LAI", arr: laiArr },
        { key: "Cab", arr: cabArr },
        { key: "Cm", arr: cmArr },
        { key: "RMSE", arr: rmseArr },
        { key: "Cw_uncertainty", arr: uncArr },
      ];

      for (const mp of maps) {
        const outFile = path.join(OUTPUTS_DIR, `temporal_job_${job.id}_${mp.key}.tif`);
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
      }

      processedDates.push(scene.acquisitionDate);
    }

    return Response.json({
      success: true,
      processedDates,
      message: `پردازش مستقل برای ${processedDates.length} تاریخ تکمیل شد`,
    });
  } catch (err) {
    console.error("POST /api/temporal error:", err);
    return Response.json({ error: "Temporal processing failed" }, { status: 500 });
  }
}
