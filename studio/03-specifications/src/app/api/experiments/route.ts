import { desc, eq } from "drizzle-orm";
import { z } from "zod";
import { db } from "@/db";
import { experiments, projects } from "@/db/schema";
import { MODEL_VERSION, SRF_VERSION } from "@/lib/prosail/constants";
import { ensureSeededDatabase } from "@/lib/prosail/seed";

export const dynamic = "force-dynamic";

const UpdateProjectSchema = z.object({
  storageMode: z.enum(["hybrid", "project", "sqlite_equivalent"]).optional(),
  name: z.string().min(1).max(160).optional(),
  description: z.string().max(600).optional(),
  defaultSeed: z.number().int().optional(),
});

export async function GET() {
  try {
    const projectId = await ensureSeededDatabase();
    const [project] = await db
      .select()
      .from(projects)
      .where(eq(projects.id, projectId));
    const list = await db
      .select()
      .from(experiments)
      .orderBy(desc(experiments.createdAt));

    return Response.json({
      project,
      experiments: list,
      modelVersion: MODEL_VERSION,
      srfVersion: SRF_VERSION,
    });
  } catch (err) {
    console.error("GET /api/experiments error:", err);
    return Response.json({ error: "Failed to load experiments" }, { status: 500 });
  }
}

export async function PATCH(req: Request) {
  try {
    const projectId = await ensureSeededDatabase();
    const body = await req.json();
    const parsed = UpdateProjectSchema.safeParse(body);
    if (!parsed.success) {
      return Response.json({ error: "Invalid project update" }, { status: 400 });
    }
    const [updated] = await db
      .update(projects)
      .set({
        ...(parsed.data.storageMode ? { storageMode: parsed.data.storageMode } : {}),
        ...(parsed.data.name ? { name: parsed.data.name } : {}),
        ...(parsed.data.description !== undefined
          ? { description: parsed.data.description }
          : {}),
        ...(parsed.data.defaultSeed !== undefined
          ? { defaultSeed: parsed.data.defaultSeed }
          : {}),
        updatedAt: new Date(),
      })
      .where(eq(projects.id, projectId))
      .returning();

    return Response.json({ project: updated });
  } catch (err) {
    console.error("PATCH /api/experiments error:", err);
    return Response.json({ error: "Failed to update project" }, { status: 500 });
  }
}
