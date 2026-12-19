import { eq } from "drizzle-orm";
import { z } from "zod";
import { db } from "@/db";
import { experiments } from "@/db/schema";

const PatchExpSchema = z.object({
  name: z.string().min(1).max(200).optional(),
  notes: z.string().max(1500).optional(),
});

export async function GET(
  _req: Request,
  ctx: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await ctx.params;
    const expId = Number(id);
    if (!Number.isInteger(expId) || expId <= 0) {
      return Response.json({ error: "Invalid experiment ID" }, { status: 400 });
    }
    const [exp] = await db
      .select()
      .from(experiments)
      .where(eq(experiments.id, expId));
    if (!exp) return Response.json({ error: "Not found" }, { status: 404 });
    return Response.json({ experiment: exp });
  } catch (err) {
    console.error("GET /api/experiments/[id] error:", err);
    return Response.json({ error: "Database error" }, { status: 500 });
  }
}

export async function PATCH(
  req: Request,
  ctx: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await ctx.params;
    const expId = Number(id);
    if (!Number.isInteger(expId) || expId <= 0) {
      return Response.json({ error: "Invalid experiment ID" }, { status: 400 });
    }
    const body = await req.json();
    const parsed = PatchExpSchema.safeParse(body);
    if (!parsed.success) {
      return Response.json({ error: "Invalid payload" }, { status: 400 });
    }
    const [updated] = await db
      .update(experiments)
      .set({
        ...(parsed.data.name ? { name: parsed.data.name } : {}),
        ...(parsed.data.notes !== undefined ? { notes: parsed.data.notes } : {}),
        updatedAt: new Date(),
      })
      .where(eq(experiments.id, expId))
      .returning();
    if (!updated) return Response.json({ error: "Not found" }, { status: 404 });
    return Response.json({ experiment: updated });
  } catch (err) {
    console.error("PATCH /api/experiments/[id] error:", err);
    return Response.json({ error: "Update failed" }, { status: 500 });
  }
}

export async function DELETE(
  _req: Request,
  ctx: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await ctx.params;
    const expId = Number(id);
    if (!Number.isInteger(expId) || expId <= 0) {
      return Response.json({ error: "Invalid experiment ID" }, { status: 400 });
    }
    await db.delete(experiments).where(eq(experiments.id, expId));
    return Response.json({ deleted: true, id: expId });
  } catch (err) {
    console.error("DELETE /api/experiments/[id] error:", err);
    return Response.json({ error: "Delete failed" }, { status: 500 });
  }
}
