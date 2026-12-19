import { rm } from "node:fs/promises";
import { eq } from "drizzle-orm";
import { db } from "@/db";
import { scenes } from "@/db/schema";
import { errorResponse } from "@/lib/engine";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function DELETE(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  try {
    const { id } = await params;
    const [row] = await db.delete(scenes).where(eq(scenes.id, id)).returning();
    if (!row) return Response.json({ error: "Scene not found" }, { status: 404 });
    if (row.source === "upload") await rm(row.filePath, { force: true }).catch(() => undefined);
    return Response.json({ ok: true });
  } catch (err) {
    return errorResponse(err);
  }
}
