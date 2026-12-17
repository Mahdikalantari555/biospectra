import { randomUUID } from "node:crypto";
import { mkdir, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { desc } from "drizzle-orm";
import { db } from "@/db";
import { scenes } from "@/db/schema";
import { errorResponse, runEngine, SCENES_DIR } from "@/lib/engine";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET() {
  try {
    const rows = await db.select().from(scenes).orderBy(desc(scenes.date));
    return Response.json({ scenes: rows });
  } catch (err) {
    return errorResponse(err);
  }
}

interface InspectResult {
  width: number;
  height: number;
  bands: number;
  epsg: number | null;
  x0: number;
  y0: number;
  sx: number;
  sy: number;
  meta: { date?: string; sza?: number; vza?: number; raa?: number };
}

function numField(v: FormDataEntryValue | null, fallback: number): number {
  if (v === null || String(v).trim() === "") return fallback;
  const n = Number(v);
  return Number.isFinite(n) ? n : fallback;
}

/** Register an uploaded GeoTIFF scene (10 Sentinel-2 bands, B2..B12 order). */
export async function POST(request: Request) {
  let filePath: string | null = null;
  try {
    const form = await request.formData();
    const file = form.get("file");
    if (!(file instanceof File) || file.size === 0) {
      return Response.json({ error: "Attach a GeoTIFF file" }, { status: 400 });
    }
    if (!/\.tiff?$/i.test(file.name)) {
      return Response.json({ error: "Only .tif / .tiff GeoTIFF files are accepted" }, { status: 400 });
    }
    await mkdir(SCENES_DIR, { recursive: true });
    filePath = path.join(SCENES_DIR, `${randomUUID()}.tif`);
    await writeFile(filePath, Buffer.from(await file.arrayBuffer()));

    const info = await runEngine<InspectResult>("inspect", { file: filePath });
    if (info.bands < 10) {
      await rm(filePath, { force: true });
      return Response.json(
        {
          error: `Scene has ${info.bands} bands; the 10 Sentinel-2 reflectance bands (B2, B3, B4, B5, B6, B7, B8, B8A, B11, B12) are required`,
        },
        { status: 422 },
      );
    }

    const date = String(form.get("date") || info.meta?.date || new Date().toISOString().slice(0, 10));
    const name = String(form.get("name") || file.name.replace(/\.tiff?$/i, ""));

    const [row] = await db
      .insert(scenes)
      .values({
        name,
        date,
        filePath,
        source: "upload",
        sza: numField(form.get("sza"), info.meta?.sza ?? 30),
        vza: numField(form.get("vza"), info.meta?.vza ?? 5),
        raa: numField(form.get("raa"), info.meta?.raa ?? 20),
        width: info.width,
        height: info.height,
        bands: info.bands,
        epsg: info.epsg,
        x0: info.x0,
        y0: info.y0,
        pixelSizeX: info.sx,
        pixelSizeY: info.sy,
      })
      .returning();
    return Response.json({ scene: row }, { status: 201 });
  } catch (err) {
    if (filePath) await rm(filePath, { force: true }).catch(() => undefined);
    return errorResponse(err);
  }
}
