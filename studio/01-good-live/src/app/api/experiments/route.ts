import { NextRequest, NextResponse } from "next/server";
import { db } from "@/db";
import { experiments } from "@/db/schema";
import { desc } from "drizzle-orm";

export async function GET() {
  const rows = await db.select().from(experiments).orderBy(desc(experiments.createdAt)).limit(200);
  return NextResponse.json(rows);
}

export async function POST(req: NextRequest) {
  const body = await req.json();
  if (!body.name || !body.params || !body.results) {
    return NextResponse.json({ error: "name, params and results are required" }, { status: 400 });
  }
  const [row] = await db
    .insert(experiments)
    .values({
      name: String(body.name),
      kind: String(body.kind ?? "synthetic"),
      params: body.params,
      results: body.results,
      notes: String(body.notes ?? ""),
    })
    .returning();
  return NextResponse.json(row, { status: 201 });
}
