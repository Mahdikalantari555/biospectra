import { eq } from "drizzle-orm";
import { db } from "@/db";
import { experiments } from "@/db/schema";
import { errorResponse } from "@/lib/engine";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  try {
    const { id } = await params;
    const [row] = await db.select().from(experiments).where(eq(experiments.id, id));
    if (!row) return Response.json({ error: "Experiment not found" }, { status: 404 });
    return Response.json({ experiment: row });
  } catch (err) {
    return errorResponse(err);
  }
}

export async function DELETE(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  try {
    const { id } = await params;
    await db.delete(experiments).where(eq(experiments.id, id));
    return Response.json({ ok: true });
  } catch (err) {
    return errorResponse(err);
  }
}
