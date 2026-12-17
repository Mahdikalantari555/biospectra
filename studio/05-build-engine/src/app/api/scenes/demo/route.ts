import { eq } from "drizzle-orm";
import { db } from "@/db";
import { scenes } from "@/db/schema";
import { errorResponse, runEngine } from "@/lib/engine";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

interface DemoScene {
  file: string;
  name: string;
  date: string;
  sza: number;
  vza: number;
  raa: number;
  label: string;
  epsg: number;
  width: number;
  height: number;
  bands: number;
}

/**
 * Generates a three-date Sentinel-2-style demo time series (PROSAIL-simulated field
 * with a pond, a cloud patch and phenology) and registers it as scenes.
 */
export async function POST() {
  try {
    const { scenes: generated } = await runEngine<{ scenes: DemoScene[] }>("make_demo", { seed: 2025 });
    await db.delete(scenes).where(eq(scenes.source, "demo"));
    const rows = await db
      .insert(scenes)
      .values(
        generated.map((s) => ({
          name: s.name,
          date: s.date,
          filePath: s.file,
          source: "demo",
          sza: s.sza,
          vza: s.vza,
          raa: s.raa,
          width: s.width,
          height: s.height,
          bands: s.bands,
          epsg: s.epsg,
          x0: 500000,
          y0: 4650000,
          pixelSizeX: 10,
          pixelSizeY: 10,
        })),
      )
      .returning();
    return Response.json({ scenes: rows }, { status: 201 });
  } catch (err) {
    return errorResponse(err);
  }
}
