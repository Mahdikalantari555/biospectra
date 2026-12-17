import { NextResponse } from "next/server";
import fs from "fs";
import { eq } from "drizzle-orm";
import { db } from "@/db";
import { experiments } from "@/db/schema";
import { loadExperiment } from "@/lib/storage";
import { createRasterJob, createSyntheticJob } from "@/lib/jobs";
import { SyntheticConfig } from "@/lib/prosail/synthetic";
import { RasterJobConfig } from "@/lib/rasterjob";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
type Ctx = { params: Promise<{ id: string }> };

export async function GET(req: Request, ctx: Ctx) {
  const e = await loadExperiment(parseInt((await ctx.params).id, 10), new URL(req.url).searchParams.get("result") === "1");
  if (!e) return NextResponse.json({ error: "not found" }, { status: 404 });
  return NextResponse.json(e);
}

export async function PATCH(req: Request, ctx: Ctx) {
  const id = parseInt((await ctx.params).id, 10);
  const b = (await req.json()) as { name?: string; notes?: string };
  await db.update(experiments).set({ ...(b.name ? { name: b.name } : {}), ...(b.notes !== undefined ? { notes: b.notes } : {}), updatedAt: new Date() }).where(eq(experiments.id, id));
  return NextResponse.json({ ok: true });
}

export async function DELETE(_req: Request, ctx: Ctx) {
  const id = parseInt((await ctx.params).id, 10);
  const e = await loadExperiment(id);
  if (e?.projectPath && fs.existsSync(e.projectPath)) fs.rmSync(e.projectPath, { recursive: true, force: true });
  await db.delete(experiments).where(eq(experiments.id, id));
  return NextResponse.json({ ok: true });
}

/** Re-run an experiment with the stored configuration + seed (reproducibility check by checksum). */
export async function POST(_req: Request, ctx: Ctx) {
  const id = parseInt((await ctx.params).id, 10);
  const e = await loadExperiment(id);
  if (!e || !e.config) return NextResponse.json({ error: "experiment or config not found" }, { status: 404 });
  if (e.kind === "synthetic") {
    const r = await createSyntheticJob(e.config as SyntheticConfig, `${e.name} (reproduction)`, e.srfId, id);
    return NextResponse.json({ jobId: r.job.id, experimentId: r.experiment.id });
  }
  if (e.kind === "raster") {
    const r = await createRasterJob(e.config as RasterJobConfig, `${e.name} (reproduction)`, e.srfId, id);
    return NextResponse.json({ jobId: r.job.id, experimentId: r.experiment.id });
  }
  return NextResponse.json({ error: "this experiment kind cannot be re-run" }, { status: 400 });
}
