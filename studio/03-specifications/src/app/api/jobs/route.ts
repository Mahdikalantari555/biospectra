import { desc, eq } from "drizzle-orm";
import { z } from "zod";
import { db } from "@/db";
import { experiments, inversionJobs, satelliteScenes } from "@/db/schema";
import {
  MODEL_VERSION,
  SRF_VERSION,
  getDefaultConstraints,
  getDefaultParams,
  type ParameterConfigMap,
  type ProsailParams,
} from "@/lib/prosail/constants";
import { OUTPUTS_DIR } from "@/lib/prosail/geotiff";
import { launchRasterJobAsync } from "@/lib/prosail/jobRunner";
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

const CreateJobSchema = z.object({
  sceneId: z.number().int().positive(),
  name: z.string().optional(),
  algorithm: z.enum(["bounded_nls", "de", "dual_annealing", "lut", "hybrid"]).default("lut"),
  objective: z.enum(["rmse", "wls", "regularized"]).default("regularized"),
  executionMode: z.enum(["interactive", "background"]).default("background"),
  seed: z.number().int().default(42),
  lutSize: z.number().int().min(150).max(2500).default(700),
  applyMask: z.boolean().default(true),
  bandMask: z.array(z.boolean()).length(10).optional(),
  constraints: z.record(z.string(), ConstraintSchema).optional(),
  roi: z
    .object({
      type: z.enum(["full", "rect", "polygon"]),
      rect: z
        .object({ x0: z.number(), y0: z.number(), x1: z.number(), y1: z.number() })
        .optional(),
      polygon: z.array(z.object({ x: z.number(), y: z.number() })).optional(),
    })
    .optional(),
});

export async function GET() {
  try {
    await ensureSeededDatabase();
    const jobs = await db
      .select()
      .from(inversionJobs)
      .orderBy(desc(inversionJobs.updatedAt))
      .limit(30);
    return Response.json({ jobs });
  } catch (err) {
    console.error("GET /api/jobs error:", err);
    return Response.json({ error: "Failed to load jobs" }, { status: 500 });
  }
}

export async function POST(req: Request) {
  try {
    const projectId = await ensureSeededDatabase();
    const body = await req.json();
    const parsed = CreateJobSchema.safeParse(body);
    if (!parsed.success) {
      return Response.json(
        { error: "Invalid job payload", details: parsed.error.flatten() },
        { status: 400 }
      );
    }

    const [scene] = await db
      .select()
      .from(satelliteScenes)
      .where(eq(satelliteScenes.id, parsed.data.sceneId));
    if (!scene) {
      return Response.json({ error: "Scene not found" }, { status: 404 });
    }

    const constraints: ParameterConfigMap = getDefaultConstraints();
    constraints.Car.mode = "fixed";
    constraints.ALA.mode = "fixed";
    constraints.N.mode = "prior";
    constraints.Cm.mode = "prior";
    if (parsed.data.constraints) {
      const defaults = getDefaultParams();
      for (const k of Object.keys(defaults) as (keyof ProsailParams)[]) {
        if (parsed.data.constraints[k]) constraints[k] = parsed.data.constraints[k];
      }
    }

    const [exp] = await db
      .insert(experiments)
      .values({
        projectId,
        name:
          parsed.data.name?.trim() ||
          `پردازش مکانی ${scene.acquisitionDate} (${parsed.data.algorithm})`,
        mode: "satellite",
        status: "running",
        algorithm: parsed.data.algorithm,
        objective: parsed.data.objective,
        seed: parsed.data.seed,
        modelVersion: MODEL_VERSION,
        srfVersion: SRF_VERSION,
        configJson: {
          sceneId: scene.id,
          roi: parsed.data.roi ?? { type: "full" },
          applyMask: parsed.data.applyMask,
          resolutionPolicy: scene.resolutionPolicy,
          lutSize: parsed.data.lutSize,
        },
        summaryMetricsJson: {},
        notes: `CRS: ${scene.crs} | ${scene.width}×${scene.height}`,
        outputPath: OUTPUTS_DIR,
      })
      .returning();

    const [job] = await db
      .insert(inversionJobs)
      .values({
        experimentId: exp.id,
        sceneId: scene.id,
        jobType: "raster",
        executionMode: parsed.data.executionMode,
        status: "queued",
        totalUnits: scene.width * scene.height,
        processedUnits: 0,
        validUnits: 0,
        failedUnits: 0,
        checkpointTileIndex: 0,
        checkpointDataJson: {},
        roiJson: parsed.data.roi ?? { type: "full" },
        configJson: {
          algorithm: parsed.data.algorithm,
          objective: parsed.data.objective,
          constraints,
          seed: parsed.data.seed,
          lutSize: parsed.data.lutSize,
          applyMask: parsed.data.applyMask,
          bandMask: parsed.data.bandMask,
          tileSize: 160,
        },
        outputMapsJson: {},
        errorLogJson: [],
      })
      .returning();

    // Launch background tile-based execution immediately
    launchRasterJobAsync(job.id);

    return Response.json({ job, experiment: exp }, { status: 201 });
  } catch (err) {
    console.error("POST /api/jobs error:", err);
    return Response.json({ error: "Failed to start job" }, { status: 500 });
  }
}
