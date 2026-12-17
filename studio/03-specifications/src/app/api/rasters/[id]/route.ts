import fs from "fs/promises";
import path from "path";
import { eq } from "drizzle-orm";
import { db } from "@/db";
import { rasterOutputs, satelliteScenes } from "@/db/schema";
import { loadGeoTiffFromFile } from "@/lib/prosail/geotiff";

export const dynamic = "force-dynamic";

export async function GET(
  req: Request,
  ctx: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await ctx.params;
    const outputId = Number(id);
    if (!Number.isInteger(outputId) || outputId <= 0) {
      return Response.json({ error: "Invalid raster ID" }, { status: 400 });
    }
    const [output] = await db
      .select()
      .from(rasterOutputs)
      .where(eq(rasterOutputs.id, outputId));
    if (!output) return Response.json({ error: "Raster not found" }, { status: 404 });

    const [scene] = await db
      .select()
      .from(satelliteScenes)
      .where(eq(satelliteScenes.id, output.sceneId));

    const url = new URL(req.url);
    const format = url.searchParams.get("format") ?? "json";

    if (format === "geotiff") {
      const fileBuf = await fs.readFile(output.filePath);
      const fileName = path.basename(output.filePath);
      return new Response(fileBuf, {
        status: 200,
        headers: {
          "Content-Type": "image/tiff",
          "Content-Disposition": `attachment; filename="${fileName}"`,
          "Cache-Control": "no-store",
        },
      });
    }

    const loaded = await loadGeoTiffFromFile(output.filePath);
    const arr = loaded.bands[0];
    const noData = loaded.meta.noDataValue;
    const values: (number | null)[] = new Array(arr.length);
    for (let i = 0; i < arr.length; i++) {
      const v = arr[i];
      if (!Number.isFinite(v) || Math.abs(v - noData) < 1e-2) values[i] = null;
      else values[i] = Number(v.toFixed(6));
    }

    return Response.json({
      output,
      scene,
      width: loaded.meta.width,
      height: loaded.meta.height,
      crs: loaded.meta.crs,
      affineTransform: loaded.meta.affineTransform,
      values,
    });
  } catch (err) {
    console.error("GET /api/rasters/[id] error:", err);
    return Response.json({ error: "Failed to read raster" }, { status: 500 });
  }
}
