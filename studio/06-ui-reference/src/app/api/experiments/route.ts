import { NextRequest } from "next/server";
import { db } from "@/db";
import { experiments, runs } from "@/db/schema";
import { desc, eq } from "drizzle-orm";

export async function GET() {
  const rows = await db.select().from(experiments).orderBy(desc(experiments.id)).limit(50);
  return Response.json({ experiments: rows });
}

export async function POST(req: NextRequest) {
  const body = await req.json();
  const [row] = await db.insert(experiments).values({
    name: body.name ?? "Untitled Experiment",
    mode: body.mode ?? "hybrid",
    lab: body.lab ?? "synthetic",
    config: body.config ?? {},
    seed: body.seed ?? 42,
    outputPath: body.outputPath ?? "/outputs",
  }).returning();
  return Response.json({ experiment: row });
}

export async function DELETE(req: NextRequest) {
  const id = Number(req.nextUrl.searchParams.get("id"));
  if (!id) return Response.json({ error: "id required" }, { status: 400 });
  await db.delete(runs).where(eq(runs.experimentId, id));
  await db.delete(experiments).where(eq(experiments.id, id));
  return Response.json({ ok: true });
}
