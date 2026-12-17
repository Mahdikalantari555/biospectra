import { randomUUID } from "node:crypto";
import { inArray } from "drizzle-orm";
import { db } from "@/db";
import { experiments, scenes } from "@/db/schema";
import { errorResponse, runEngine } from "@/lib/engine";
import { configHash, ENGINE_VERSION, experimentSummary } from "@/lib/experiments";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

interface SatelliteBody {
  sceneIds: string[];
  roi?: { x: number; y: number; w: number; h: number } | null;
  ndviMin?: number;
  cloudMax?: number;
  algorithm?: "knn" | "ridge";
  k?: number;
  nLut?: number;
  snr?: number;
  seed?: number;
  save?: boolean;
  name?: string;
}

/** Runs the pixel-wise inversion over the selected scenes (multi-temporal). */
export async function POST(request: Request) {
  try {
    const body = (await request.json()) as SatelliteBody;
    if (!Array.isArray(body.sceneIds) || body.sceneIds.length === 0) {
      return Response.json({ error: "Select at least one scene" }, { status: 400 });
    }
    const rows = await db.select().from(scenes).where(inArray(scenes.id, body.sceneIds));
    if (rows.length === 0) return Response.json({ error: "Scenes not found" }, { status: 404 });
    rows.sort((a, b) => a.date.localeCompare(b.date));

    const runId = randomUUID().slice(0, 8);
    const config = {
      sceneIds: rows.map((r) => r.id),
      roi: body.roi ?? null,
      ndviMin: body.ndviMin ?? 0.25,
      cloudMax: body.cloudMax ?? 0.3,
      algorithm: body.algorithm ?? "knn",
      k: body.k ?? 5,
      nLut: body.nLut ?? 3000,
      snr: body.snr ?? 100,
      seed: body.seed ?? 11,
    };
    const started = Date.now();
    const result = await runEngine<Record<string, unknown> & { scenes: Array<{ resultFile: string }>; series: unknown[] }>(
      "satellite",
      {
        ...config,
        runId,
        scenes: rows.map((r) => ({
          id: r.id,
          file: r.filePath,
          name: r.name,
          date: r.date,
          sza: r.sza,
          vza: r.vza,
          raa: r.raa,
        })),
      },
      600_000,
    );
    const durationMs = Date.now() - started;

    const scenesOut = result.scenes.map((s) => ({
      ...s,
      resultUrl: `/api/results/${s.resultFile}`,
    }));

    let experimentId: string | null = null;
    if (body.save) {
      const hash = configHash({ kind: "satellite", config });
      const summary = experimentSummary("satellite", result);
      const [row] = await db
        .insert(experiments)
        .values({
          kind: "satellite",
          name: body.name?.trim() || `Satellite run ${runId}`,
          config: { kind: "satellite", config, engineVersion: ENGINE_VERSION },
          summary,
          configHash: hash,
          engineVersion: ENGINE_VERSION,
          seed: config.seed,
          durationMs,
        })
        .returning({ id: experiments.id });
      experimentId = row.id;
    }

    return Response.json({ ...result, scenes: scenesOut, runId, durationMs, experimentId, config });
  } catch (err) {
    return errorResponse(err);
  }
}
