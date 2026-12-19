import { NextRequest, NextResponse } from "next/server";
import { db } from "@/db";
import { experiments } from "@/db/schema";
import { eq } from "drizzle-orm";

export async function DELETE(_req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  await db.delete(experiments).where(eq(experiments.id, id));
  return NextResponse.json({ ok: true });
}

export async function PATCH(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const body = await req.json();
  const [row] = await db
    .update(experiments)
    .set({ name: body.name, notes: body.notes, updatedAt: new Date() })
    .where(eq(experiments.id, id))
    .returning();
  return NextResponse.json(row);
}
