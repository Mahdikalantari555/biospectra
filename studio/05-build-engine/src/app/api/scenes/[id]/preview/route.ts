import { eq } from "drizzle-orm";
import { db } from "@/db";
import { scenes } from "@/db/schema";
import { errorResponse, runEngine } from "@/lib/engine";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

/** Full-extent true-colour preview of a scene (used for ROI drawing). */
export async function GET(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  try {
    const { id } = await params;
    const [row] = await db.select().from(scenes).where(eq(scenes.id, id));
    if (!row) return Response.json({ error: "Scene not found" }, { status: 404 });
    const preview = await runEngine("preview", { file: row.filePath });
    return Response.json({ scene: row, preview });
  } catch (err) {
    return errorResponse(err);
  }
}
