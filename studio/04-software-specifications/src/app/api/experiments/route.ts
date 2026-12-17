import { NextResponse } from "next/server";
import { desc } from "drizzle-orm";
import { db } from "@/db";
import { experiments } from "@/db/schema";
import { completeExperiment, createExperiment, loadExperiment } from "@/lib/storage";
import { condenseSynthetic } from "@/lib/jobs";
import { SyntheticResult } from "@/lib/prosail/synthetic";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  const rows = await db.select().from(experiments).orderBy(desc(experiments.id)).limit(200);
  const out = [];
  for (const r of rows) {
    const full = r.storageMode === "project" ? await loadExperiment(r.id) : r;
    out.push({ id: r.id, name: r.name, kind: r.kind, status: r.status, storageMode: r.storageMode, modelVersion: r.modelVersion, srfId: r.srfId, seed: r.seed, checksum: r.checksum, reproducedFrom: r.reproducedFrom, outputPath: r.outputPath, projectPath: r.projectPath, notes: r.notes, createdAt: r.createdAt, summary: full?.summary ?? null });
  }
  return NextResponse.json(out);
}

/** Save an interactively computed result as an experiment */
export async function POST(req: Request) {
  const b = (await req.json()) as { name: string; kind: string; config: unknown; result?: unknown; summary?: unknown; seed?: number; srfId?: string; notes?: string };
  const exp = await createExperiment({ name: b.name, kind: b.kind, config: b.config, seed: b.seed, srfId: b.srfId, notes: b.notes });
  let summary = b.summary;
  let checksum: string | undefined;
  if (b.kind === "synthetic" && b.result) {
    const r = b.result as SyntheticResult;
    summary = condenseSynthetic(r);
    checksum = r.checksum;
  }
  await completeExperiment(exp.id, { summary, result: b.result, checksum });
  return NextResponse.json({ id: exp.id });
}
