import { eq } from "drizzle-orm";
import { db } from "@/db";
import { satelliteScenes } from "@/db/schema";
import {
  N_S2_BANDS,
  S2_BAND_IDS,
  S2_BANDS,
  getDefaultConstraints,
} from "@/lib/prosail/constants";
import { loadGeoTiffFromFile } from "@/lib/prosail/geotiff";
import { runInversion } from "@/lib/prosail/inversion";
import { computeSpectralIndices } from "@/lib/prosail/srf";

export const dynamic = "force-dynamic";

export async function GET(
  req: Request,
  ctx: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await ctx.params;
    const sceneId = Number(id);
    if (!Number.isInteger(sceneId) || sceneId <= 0) {
      return Response.json({ error: "Invalid scene ID" }, { status: 400 });
    }
    const url = new URL(req.url);
    const x = parseInt(url.searchParams.get("x") ?? "0", 10);
    const y = parseInt(url.searchParams.get("y") ?? "0", 10);
    const invert = url.searchParams.get("invert") !== "false";

    const [scene] = await db
      .select()
      .from(satelliteScenes)
      .where(eq(satelliteScenes.id, sceneId));
    if (!scene) return Response.json({ error: "Scene not found" }, { status: 404 });

    const loaded = await loadGeoTiffFromFile(scene.filePath);
    const { width, height, affineTransform, noDataValue, hasMask, previewStats } = loaded.meta;
    if (x < 0 || x >= width || y < 0 || y >= height) {
      return Response.json({ error: "Pixel coordinate out of bounds" }, { status: 400 });
    }

    const idx = y * width + x;
    const mapping = (scene.bandMappingJson ?? {}) as Record<string, number>;
    const scaleDiv = previewStats.scaleHint === "s2_dn_0_10000" ? 10000 : 1;
    const maskIdx = mapping.MASK ?? (hasMask ? 10 : -1);
    const maskCode = maskIdx >= 0 ? Math.round(loaded.bands[maskIdx]?.[idx] ?? 0) : 0;

    const observedBands: number[] = [];
    for (let b = 0; b < N_S2_BANDS; b++) {
      const bandIdx = mapping[S2_BAND_IDS[b]] ?? b;
      const raw = loaded.bands[bandIdx]?.[idx];
      if (raw === undefined || !Number.isFinite(raw) || raw === noDataValue) {
        observedBands.push(0);
      } else {
        observedBands.push(Number(Math.max(0.0005, Math.min(0.98, raw / scaleDiv)).toFixed(5)));
      }
    }

    const geoX = affineTransform[2] + (x + 0.5) * affineTransform[0];
    const geoY = affineTransform[5] + (y + 0.5) * affineTransform[4];
    const indices = computeSpectralIndices(observedBands);

    let inversion = null;
    if (invert && maskCode === 0 && observedBands[0] > 0) {
      const constraints = getDefaultConstraints();
      constraints.Car.mode = "fixed";
      constraints.ALA.mode = "fixed";
      constraints.Cm.mode = "prior";
      inversion = runInversion({
        algorithm: "hybrid",
        objective: "regularized",
        constraints,
        observedBands,
        lutSize: 700,
        maxIter: 14,
      });
    }

    return Response.json({
      sceneId,
      pixel: { x, y, geoX: Number(geoX.toFixed(1)), geoY: Number(geoY.toFixed(1)) },
      crs: scene.crs,
      maskCode,
      maskLabelFa:
        maskCode === 0
          ? "معتبر"
          : maskCode === 1
          ? "ابر (Cloud)"
          : maskCode === 2
          ? "سایه ابر (Shadow)"
          : "NoData / کانال",
      bands: S2_BANDS.map((b, i) => ({
        id: b.id,
        centerNm: b.centerNm,
        resolutionM: b.resolutionM,
        reflectance: observedBands[i],
      })),
      observedBands,
      indices: {
        ndvi: Number(indices.ndvi.toFixed(4)),
        ndwi: Number(indices.ndwi.toFixed(4)),
        msi: Number(indices.msi.toFixed(4)),
        ndre: Number(indices.ndre.toFixed(4)),
      },
      inversion,
    });
  } catch (err) {
    console.error("GET /api/scenes/[id]/pixel error:", err);
    return Response.json({ error: "Pixel query failed" }, { status: 500 });
  }
}
