import { desc } from "drizzle-orm";
import { db } from "@/db";
import { rasterOutputs, satelliteScenes } from "@/db/schema";
import { ensureSeededDatabase } from "@/lib/prosail/seed";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    await ensureSeededDatabase();
    const outputs = await db
      .select()
      .from(rasterOutputs)
      .orderBy(desc(rasterOutputs.createdAt));
    const scenes = await db.select().from(satelliteScenes);
    return Response.json({ outputs, scenes });
  } catch (err) {
    console.error("GET /api/rasters error:", err);
    return Response.json({ error: "Failed to load raster outputs" }, { status: 500 });
  }
}
