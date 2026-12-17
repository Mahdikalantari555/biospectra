import { desc } from "drizzle-orm";
import { z } from "zod";
import { db } from "@/db";
import { syntheticDatasets } from "@/db/schema";
import {
  getDefaultConstraints,
  getDefaultParams,
  type ParameterConfigMap,
  type ProsailParams,
} from "@/lib/prosail/constants";
import { generateSyntheticDataset } from "@/lib/prosail/sampling";
import { ensureSeededDatabase } from "@/lib/prosail/seed";

export const dynamic = "force-dynamic";

const ConstraintSchema = z.object({
  mode: z.enum(["fixed", "bounded", "prior"]),
  value: z.number(),
  min: z.number(),
  max: z.number(),
  priorMean: z.number(),
  priorStd: z.number(),
});

const GenerateSchema = z.object({
  name: z.string().min(1).max(160).optional(),
  samplingMethod: z.enum(["random", "grid", "lhs"]).default("lhs"),
  sampleCount: z.number().int().min(5).max(150).default(30),
  noiseStd: z.number().min(0).max(0.05).default(0.005),
  noiseMode: z.enum(["additive", "mixed"]).default("additive"),
  seed: z.number().int().default(42),
  constraints: z.record(z.string(), ConstraintSchema).optional(),
});

export async function GET() {
  try {
    await ensureSeededDatabase();
    const list = await db
      .select({
        id: syntheticDatasets.id,
        name: syntheticDatasets.name,
        samplingMethod: syntheticDatasets.samplingMethod,
        sampleCount: syntheticDatasets.sampleCount,
        noiseStd: syntheticDatasets.noiseStd,
        noiseMode: syntheticDatasets.noiseMode,
        seed: syntheticDatasets.seed,
        parameterBoundsJson: syntheticDatasets.parameterBoundsJson,
        createdAt: syntheticDatasets.createdAt,
      })
      .from(syntheticDatasets)
      .orderBy(desc(syntheticDatasets.createdAt));

    return Response.json({ datasets: list });
  } catch (err) {
    console.error("GET /api/synthetic/generate error:", err);
    return Response.json({ error: "Failed to list datasets" }, { status: 500 });
  }
}

export async function POST(req: Request) {
  try {
    const body = await req.json();
    const parsed = GenerateSchema.safeParse(body);
    if (!parsed.success) {
      return Response.json(
        { error: "Invalid dataset configuration", details: parsed.error.flatten() },
        { status: 400 }
      );
    }

    const projectId = await ensureSeededDatabase();
    const constraints: ParameterConfigMap = getDefaultConstraints();
    if (parsed.data.constraints) {
      const defaults = getDefaultParams();
      for (const k of Object.keys(defaults) as (keyof ProsailParams)[]) {
        if (parsed.data.constraints[k]) constraints[k] = parsed.data.constraints[k];
      }
    }

    const records = generateSyntheticDataset({
      constraints,
      samplingMethod: parsed.data.samplingMethod,
      sampleCount: parsed.data.sampleCount,
      noiseStd: parsed.data.noiseStd,
      noiseMode: parsed.data.noiseMode,
      seed: parsed.data.seed,
    });

    const name =
      parsed.data.name?.trim() ||
      `داده مصنوعی ${parsed.data.samplingMethod.toUpperCase()} (${records.length} نمونه، σ=${parsed.data.noiseStd})`;

    const [created] = await db
      .insert(syntheticDatasets)
      .values({
        projectId,
        name,
        samplingMethod: parsed.data.samplingMethod,
        sampleCount: records.length,
        noiseStd: parsed.data.noiseStd,
        noiseMode: parsed.data.noiseMode,
        seed: parsed.data.seed,
        parameterBoundsJson: constraints,
        fixedParamsJson: {},
        recordsJson: records,
      })
      .returning();

    return Response.json({
      dataset: created,
      preview: records.slice(0, 8),
    });
  } catch (err) {
    console.error("POST /api/synthetic/generate error:", err);
    return Response.json(
      { error: "Synthetic generation failed" },
      { status: 500 }
    );
  }
}
