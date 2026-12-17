import { eq } from "drizzle-orm";
import { z } from "zod";
import { db } from "@/db";
import { satelliteScenes } from "@/db/schema";
import { loadGeoTiffFromFile } from "@/lib/prosail/geotiff";

export const dynamic = "force-dynamic";

const UpdateSceneSchema = z.object({
  bandMapping: z.record(z.string(), z.number().int().min(0)).optional(),
  resolutionPolicy: z
    .enum(["use_20m_common", "bilinear_10m", "psf_aggregate"])
    .optional(),
  acquisitionDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional(),
});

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

    const [scene] = await db
      .select()
      .from(satelliteScenes)
      .where(eq(satelliteScenes.id, sceneId));
    if (!scene) return Response.json({ error: "Scene not found" }, { status: 404 });

    const url = new URL(req.url);
    const mode = url.searchParams.get("mode") ?? "rgb"; // rgb | nir | ndvi | ndwi | band_N

    const loaded = await loadGeoTiffFromFile(scene.filePath);
    const { width, height, noDataValue, hasMask, previewStats } = loaded.meta;
    const scaleDiv = previewStats.scaleHint === "s2_dn_0_10000" ? 10000 : 1;
    const mapping = (scene.bandMappingJson ?? {}) as Record<string, number>;

    const bIdx = (k: string, fallback: number) =>
      Math.min(loaded.bands.length - 1, Math.max(0, mapping[k] ?? fallback));

    const getScaled = (band: number, i: number) => {
      const v = loaded.bands[band]?.[i];
      if (v === undefined || !Number.isFinite(v) || v === noDataValue) return NaN;
      return v / scaleDiv;
    };

    const maskIdx = mapping.MASK ?? (hasMask ? 10 : -1);
    const mask: number[] = new Array(width * height);
    for (let i = 0; i < width * height; i++) {
      const b0 = getScaled(0, i);
      if (!Number.isFinite(b0)) {
        mask[i] = 3; // NoData
      } else if (maskIdx >= 0 && loaded.bands[maskIdx]) {
        mask[i] = Math.round(loaded.bands[maskIdx][i]);
      } else {
        mask[i] = 0;
      }
    }

    let rArr: (number | null)[] | undefined;
    let gArr: (number | null)[] | undefined;
    let bArr: (number | null)[] | undefined;
    let scalar: (number | null)[] | undefined;

    if (mode === "rgb" || mode === "nir") {
      const rB = mode === "nir" ? bIdx("B8", 6) : bIdx("B4", 2);
      const gB = mode === "nir" ? bIdx("B4", 2) : bIdx("B3", 1);
      const bB = mode === "nir" ? bIdx("B3", 1) : bIdx("B2", 0);
      rArr = new Array(width * height);
      gArr = new Array(width * height);
      bArr = new Array(width * height);
      for (let i = 0; i < width * height; i++) {
        const rv = getScaled(rB, i);
        const gv = getScaled(gB, i);
        const bv = getScaled(bB, i);
        rArr[i] = Number.isFinite(rv) ? Number(rv.toFixed(4)) : null;
        gArr[i] = Number.isFinite(gv) ? Number(gv.toFixed(4)) : null;
        bArr[i] = Number.isFinite(bv) ? Number(bv.toFixed(4)) : null;
      }
    } else if (mode === "ndvi") {
      const nirB = bIdx("B8", 6);
      const redB = bIdx("B4", 2);
      scalar = new Array(width * height);
      for (let i = 0; i < width * height; i++) {
        const n = getScaled(nirB, i);
        const r = getScaled(redB, i);
        if (!Number.isFinite(n) || !Number.isFinite(r) || n + r <= 1e-6) scalar[i] = null;
        else scalar[i] = Number(((n - r) / (n + r)).toFixed(4));
      }
    } else if (mode === "ndwi") {
      const nirB = bIdx("B8A", 7);
      const swirB = bIdx("B11", 8);
      scalar = new Array(width * height);
      for (let i = 0; i < width * height; i++) {
        const n = getScaled(nirB, i);
        const s = getScaled(swirB, i);
        if (!Number.isFinite(n) || !Number.isFinite(s) || n + s <= 1e-6) scalar[i] = null;
        else scalar[i] = Number(((n - s) / (n + s)).toFixed(4));
      }
    } else {
      const bNum = Math.min(loaded.bands.length - 1, Math.max(0, parseInt(mode.replace("band_", ""), 10) || 0));
      scalar = new Array(width * height);
      for (let i = 0; i < width * height; i++) {
        const v = getScaled(bNum, i);
        scalar[i] = Number.isFinite(v) ? Number(v.toFixed(4)) : null;
      }
    }

    return Response.json({
      scene,
      meta: loaded.meta,
      mode,
      width,
      height,
      mask,
      rgb: rArr ? { r: rArr, g: gArr, b: bArr } : undefined,
      scalar,
    });
  } catch (err) {
    console.error("GET /api/scenes/[id]/preview error:", err);
    return Response.json({ error: "Preview failed" }, { status: 500 });
  }
}

export async function PATCH(
  req: Request,
  ctx: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await ctx.params;
    const sceneId = Number(id);
    if (!Number.isInteger(sceneId) || sceneId <= 0) {
      return Response.json({ error: "Invalid scene ID" }, { status: 400 });
    }
    const body = await req.json();
    const parsed = UpdateSceneSchema.safeParse(body);
    if (!parsed.success) {
      return Response.json({ error: "Invalid update payload" }, { status: 400 });
    }
    const [updated] = await db
      .update(satelliteScenes)
      .set({
        ...(parsed.data.bandMapping ? { bandMappingJson: parsed.data.bandMapping } : {}),
        ...(parsed.data.resolutionPolicy
          ? { resolutionPolicy: parsed.data.resolutionPolicy }
          : {}),
        ...(parsed.data.acquisitionDate
          ? { acquisitionDate: parsed.data.acquisitionDate }
          : {}),
      })
      .where(eq(satelliteScenes.id, sceneId))
      .returning();

    if (!updated) return Response.json({ error: "Scene not found" }, { status: 404 });
    return Response.json({ scene: updated });
  } catch (err) {
    console.error("PATCH /api/scenes/[id]/preview error:", err);
    return Response.json({ error: "Update failed" }, { status: 500 });
  }
}
