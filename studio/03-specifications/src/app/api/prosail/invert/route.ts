import { z } from "zod";
import { db } from "@/db";
import { experiments } from "@/db/schema";
import {
  MODEL_VERSION,
  S2_BANDS,
  SRF_VERSION,
  WAVELENGTHS,
  getDefaultConstraints,
  getDefaultParams,
  type ParameterConfigMap,
  type ProsailParams,
} from "@/lib/prosail/constants";
import { runInversion } from "@/lib/prosail/inversion";
import { runProsailSpectrum } from "@/lib/prosail/sail";
import { ensureSeededDatabase } from "@/lib/prosail/seed";

const ConstraintSchema = z.object({
  mode: z.enum(["fixed", "bounded", "prior"]),
  value: z.number(),
  min: z.number(),
  max: z.number(),
  priorMean: z.number(),
  priorStd: z.number(),
});

const InvertSchema = z.object({
  algorithm: z.enum(["bounded_nls", "de", "dual_annealing", "lut", "hybrid"]),
  objective: z.enum(["rmse", "wls", "regularized"]).default("wls"),
  observedBands: z.array(z.number()).length(10),
  constraints: z.record(z.string(), ConstraintSchema).optional(),
  bandMask: z.array(z.boolean()).length(10).optional(),
  bandSigmas: z.array(z.number()).length(10).optional(),
  regWeight: z.number().min(0).max(10).optional(),
  seed: z.number().int().optional(),
  maxIter: z.number().int().min(5).max(300).optional(),
  lutSize: z.number().int().min(100).max(5000).optional(),
  lutK: z.number().int().min(1).max(50).optional(),
  lutSampling: z.enum(["random", "grid", "lhs"]).optional(),
  saveExperiment: z.boolean().optional(),
  experimentName: z.string().optional(),
  notes: z.string().optional(),
});

export async function POST(req: Request) {
  try {
    const body = await req.json();
    const parsed = InvertSchema.safeParse(body);
    if (!parsed.success) {
      return Response.json(
        { error: "Invalid inversion request", details: parsed.error.flatten() },
        { status: 400 }
      );
    }

    const constraints: ParameterConfigMap = getDefaultConstraints();
    if (parsed.data.constraints) {
      const defaults = getDefaultParams();
      for (const k of Object.keys(defaults) as (keyof ProsailParams)[]) {
        if (parsed.data.constraints[k]) {
          constraints[k] = parsed.data.constraints[k];
        }
      }
    }

    const result = runInversion({
      algorithm: parsed.data.algorithm,
      objective: parsed.data.objective,
      constraints,
      observedBands: parsed.data.observedBands,
      bandMask: parsed.data.bandMask,
      bandSigmas: parsed.data.bandSigmas,
      regWeight: parsed.data.regWeight,
      seed: parsed.data.seed ?? 42,
      maxIter: parsed.data.maxIter,
      lutSize: parsed.data.lutSize,
      lutK: parsed.data.lutK,
      lutSampling: parsed.data.lutSampling,
    });

    // Generate full continuous fitted reflectance curve for Workbench chart
    const fullSpec = runProsailSpectrum(result.params);
    const wavelengths: number[] = [];
    const fittedSpectrum: number[] = [];
    for (let i = 0; i < WAVELENGTHS.length; i += 2) {
      wavelengths.push(WAVELENGTHS[i]);
      fittedSpectrum.push(Number(fullSpec[i].toFixed(5)));
    }

    let experimentId: number | null = null;
    if (parsed.data.saveExperiment) {
      const projectId = await ensureSeededDatabase();
      const [exp] = await db
        .insert(experiments)
        .values({
          projectId,
          name:
            parsed.data.experimentName?.trim() ||
            `وارون‌سازی تک‌پیکسل (${parsed.data.algorithm})`,
          mode: "workbench",
          status: "completed",
          algorithm: parsed.data.algorithm,
          objective: parsed.data.objective,
          seed: parsed.data.seed ?? 42,
          modelVersion: MODEL_VERSION,
          srfVersion: SRF_VERSION,
          configJson: {
            constraints,
            bandMask: parsed.data.bandMask,
            regWeight: parsed.data.regWeight ?? 1.0,
            lutSize: parsed.data.lutSize,
          },
          summaryMetricsJson: {
            rmse: Number(result.rmse.toFixed(6)),
            mae: Number(result.mae.toFixed(6)),
            cost: Number(result.cost.toFixed(6)),
            ewt: Number(result.params.Cw.toFixed(6)),
            lai: Number(result.params.LAI.toFixed(4)),
            cab: Number(result.params.Cab.toFixed(3)),
            cm: Number(result.params.Cm.toFixed(6)),
            elapsedMs: result.elapsedMs,
            iterations: result.iterations,
          },
          notes: parsed.data.notes ?? "",
          outputPath: "database://experiments",
        })
        .returning();
      experimentId = exp.id;
    }

    return Response.json({
      modelVersion: MODEL_VERSION,
      srfVersion: SRF_VERSION,
      experimentId,
      result,
      wavelengths,
      fittedSpectrum,
      bandCenters: S2_BANDS.map((b) => ({ id: b.id, centerNm: b.centerNm })),
    });
  } catch (err) {
    console.error("POST /api/prosail/invert error:", err);
    return Response.json(
      { error: "Inversion failed", details: String((err as Error)?.message ?? err) },
      { status: 500 }
    );
  }
}
