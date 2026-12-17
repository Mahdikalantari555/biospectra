import { desc } from "drizzle-orm";
import { db } from "@/db";
import { experiments } from "@/db/schema";
import { errorResponse } from "@/lib/engine";
import { configHash, ENGINE_VERSION, experimentSummary } from "@/lib/experiments";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET() {
  try {
    const rows = await db
      .select({
        id: experiments.id,
        kind: experiments.kind,
        name: experiments.name,
        notes: experiments.notes,
        seed: experiments.seed,
        durationMs: experiments.durationMs,
        configHash: experiments.configHash,
        engineVersion: experiments.engineVersion,
        summary: experiments.summary,
        createdAt: experiments.createdAt,
      })
      .from(experiments)
      .orderBy(desc(experiments.createdAt))
      .limit(200);
    return Response.json({ experiments: rows });
  } catch (err) {
    return errorResponse(err);
  }
}

interface CreateBody {
  kind: "synthetic" | "optimizer";
  name: string;
  notes?: string;
  config: Record<string, unknown>;
  result: Record<string, unknown>;
  seed?: number;
  durationMs?: number;
}

/** Persists a synthetic-lab run with its exact configuration for reproducibility. */
export async function POST(request: Request) {
  try {
    const body = (await request.json()) as CreateBody;
    if (!body.name || !body.kind || !body.config) {
      return Response.json({ error: "name, kind and config are required" }, { status: 400 });
    }
    const hash = configHash({ kind: body.kind, config: body.config });
    const summary = experimentSummary(body.kind === "optimizer" ? "optimizer" : "synthetic", body.result ?? {});
    const [row] = await db
      .insert(experiments)
      .values({
        kind: body.kind,
        name: body.name.trim().slice(0, 120),
        notes: (body.notes ?? "").slice(0, 2000),
        config: { kind: body.kind, config: body.config, engineVersion: ENGINE_VERSION },
        summary,
        configHash: hash,
        engineVersion: ENGINE_VERSION,
        seed: body.seed ?? null,
        durationMs: body.durationMs ?? null,
      })
      .returning();
    return Response.json({ experiment: row }, { status: 201 });
  } catch (err) {
    return errorResponse(err);
  }
}
