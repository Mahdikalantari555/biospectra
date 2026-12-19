import { desc, eq } from "drizzle-orm";
import { db } from "@/db";
import {
  experiments,
  inversionJobs,
  projects,
  rasterOutputs,
  satelliteScenes,
  syntheticDatasets,
} from "@/db/schema";
import { MODEL_VERSION, SRF_VERSION } from "@/lib/prosail/constants";
import { ensureSeededDatabase } from "@/lib/prosail/seed";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const projectId = await ensureSeededDatabase();
    const [project] = await db
      .select()
      .from(projects)
      .where(eq(projects.id, projectId));
    const allExperiments = await db
      .select()
      .from(experiments)
      .orderBy(desc(experiments.createdAt))
      .limit(12);
    const allScenes = await db
      .select()
      .from(satelliteScenes)
      .orderBy(satelliteScenes.acquisitionDate);
    const allDatasets = await db
      .select({
        id: syntheticDatasets.id,
        name: syntheticDatasets.name,
        samplingMethod: syntheticDatasets.samplingMethod,
        sampleCount: syntheticDatasets.sampleCount,
        noiseStd: syntheticDatasets.noiseStd,
        seed: syntheticDatasets.seed,
        createdAt: syntheticDatasets.createdAt,
      })
      .from(syntheticDatasets)
      .orderBy(desc(syntheticDatasets.createdAt));
    const allJobs = await db
      .select()
      .from(inversionJobs)
      .orderBy(desc(inversionJobs.updatedAt))
      .limit(10);
    const allOutputs = await db
      .select()
      .from(rasterOutputs)
      .orderBy(desc(rasterOutputs.createdAt))
      .limit(24);

    return Response.json({
      project,
      modelVersion: MODEL_VERSION,
      srfVersion: SRF_VERSION,
      counts: {
        experiments: allExperiments.length,
        scenes: allScenes.length,
        datasets: allDatasets.length,
        jobs: allJobs.length,
        rasterOutputs: allOutputs.length,
        activeJobs: allJobs.filter((j) => j.status === "running" || j.status === "queued").length,
      },
      recentExperiments: allExperiments,
      scenes: allScenes,
      datasets: allDatasets,
      recentJobs: allJobs,
      recentOutputs: allOutputs,
    });
  } catch (err) {
    console.error("GET /api/overview error:", err);
    return Response.json(
      { error: "Failed to load workspace overview" },
      { status: 500 }
    );
  }
}
