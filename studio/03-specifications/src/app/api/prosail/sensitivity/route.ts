import { z } from "zod";
import {
  MODEL_VERSION,
  SRF_VERSION,
  getDefaultConstraints,
  getDefaultParams,
  type ParameterConfigMap,
  type ProsailParams,
} from "@/lib/prosail/constants";
import { runSensitivityAndUncertainty } from "@/lib/prosail/sensitivity";

const ConstraintSchema = z.object({
  mode: z.enum(["fixed", "bounded", "prior"]),
  value: z.number(),
  min: z.number(),
  max: z.number(),
  priorMean: z.number(),
  priorStd: z.number(),
});

const SensitivitySchema = z.object({
  baseParams: z.record(z.string(), z.number()).optional(),
  constraints: z.record(z.string(), ConstraintSchema).optional(),
  observedBands: z.array(z.number()).length(10).optional(),
  objective: z.enum(["rmse", "wls", "regularized"]).optional(),
  seed: z.number().int().optional(),
  noiseStd: z.number().min(0.0005).max(0.05).optional(),
  ensembleRuns: z.number().int().min(4).max(20).optional(),
  multiStartRuns: z.number().int().min(3).max(10).optional(),
});

export async function POST(req: Request) {
  try {
    const body = await req.json().catch(() => ({}));
    const parsed = SensitivitySchema.safeParse(body);
    if (!parsed.success) {
      return Response.json(
        { error: "Invalid sensitivity request", details: parsed.error.flatten() },
        { status: 400 }
      );
    }

    const baseParams: ProsailParams = getDefaultParams();
    if (parsed.data.baseParams) {
      for (const k of Object.keys(baseParams) as (keyof ProsailParams)[]) {
        const v = parsed.data.baseParams[k];
        if (typeof v === "number" && Number.isFinite(v)) baseParams[k] = v;
      }
    }

    const constraints: ParameterConfigMap = getDefaultConstraints();
    if (parsed.data.constraints) {
      for (const k of Object.keys(constraints) as (keyof ProsailParams)[]) {
        if (parsed.data.constraints[k]) constraints[k] = parsed.data.constraints[k];
      }
    }

    const report = runSensitivityAndUncertainty({
      baseParams,
      constraints,
      observedBands: parsed.data.observedBands,
      objective: parsed.data.objective ?? "wls",
      seed: parsed.data.seed ?? 42,
      noiseStd: parsed.data.noiseStd ?? 0.006,
      ensembleRuns: parsed.data.ensembleRuns ?? 12,
      multiStartRuns: parsed.data.multiStartRuns ?? 6,
    });

    return Response.json({
      modelVersion: MODEL_VERSION,
      srfVersion: SRF_VERSION,
      ...report,
    });
  } catch (err) {
    console.error("POST /api/prosail/sensitivity error:", err);
    return Response.json(
      { error: "Sensitivity analysis failed" },
      { status: 500 }
    );
  }
}
