import fs from "fs/promises";
import path from "path";
import { asc } from "drizzle-orm";
import { db } from "@/db";
import { satelliteScenes } from "@/db/schema";
import {
  SCENES_DIR,
  ensureDataDirs,
  parseGeoTiffBuffer,
} from "@/lib/prosail/geotiff";
import { ensureSeededDatabase } from "@/lib/prosail/seed";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    await ensureSeededDatabase();
    const scenes = await db
      .select()
      .from(satelliteScenes)
      .orderBy(asc(satelliteScenes.acquisitionDate), asc(satelliteScenes.id));
    return Response.json({ scenes });
  } catch (err) {
    console.error("GET /api/scenes error:", err);
    return Response.json({ error: "Failed to load scenes" }, { status: 500 });
  }
}

export async function POST(req: Request) {
  try {
    const projectId = await ensureSeededDatabase();
    await ensureDataDirs();

    const formData = await req.formData();
    const file = formData.get("file");
    const nameRaw = formData.get("name");
    const dateRaw = formData.get("acquisitionDate");
    const resPolicyRaw = formData.get("resolutionPolicy");

    if (!file || !(file instanceof File)) {
      return Response.json(
        { error: "فایل GeoTIFF چندباندی ارسال نشده است" },
        { status: 400 }
      );
    }

    const lowerName = file.name.toLowerCase();
    if (!lowerName.endsWith(".tif") && !lowerName.endsWith(".tiff")) {
      return Response.json(
        { error: "نسخه اول فقط از فرمت GeoTIFF (.tif / .tiff) پشتیبانی می‌کند. ورود مستقیم SAFE خارج از محدوده است." },
        { status: 400 }
      );
    }

    if (file.size > 40 * 1024 * 1024) {
      return Response.json(
        { error: "حداکثر حجم فایل مجاز در نسخه محلی 40 مگابایت است" },
        { status: 400 }
      );
    }

    const arrayBuf = await file.arrayBuffer();
    const parsed = await parseGeoTiffBuffer(arrayBuf);

    const safeFileName = `upload_${Date.now()}_${path
      .basename(file.name)
      .replace(/[^a-zA-Z0-9._-]/g, "_")}`;
    const filePath = path.join(SCENES_DIR, safeFileName);
    await fs.writeFile(filePath, Buffer.from(arrayBuf));

    const acqDate =
      typeof dateRaw === "string" && /^\d{4}-\d{2}-\d{2}$/.test(dateRaw)
        ? dateRaw
        : new Date().toISOString().slice(0, 10);

    const sceneName =
      typeof nameRaw === "string" && nameRaw.trim().length > 0
        ? nameRaw.trim()
        : file.name.replace(/\.(tif|tiff)$/i, "");

    const resolutionPolicy =
      resPolicyRaw === "bilinear_10m" || resPolicyRaw === "psf_aggregate"
        ? resPolicyRaw
        : "use_20m_common";

    const [created] = await db
      .insert(satelliteScenes)
      .values({
        projectId,
        name: sceneName,
        acquisitionDate: acqDate,
        crs: parsed.meta.crs,
        width: parsed.meta.width,
        height: parsed.meta.height,
        pixelSizeX: parsed.meta.pixelSizeX,
        pixelSizeY: parsed.meta.pixelSizeY,
        affineTransformJson: parsed.meta.affineTransform,
        bandCount: parsed.meta.bandCount,
        bandMappingJson: parsed.meta.suggestedBandMapping,
        resolutionPolicy,
        noDataValue: parsed.meta.noDataValue,
        hasMask: parsed.meta.hasMask,
        maskStatsJson: parsed.meta.maskStats,
        filePath,
        isBuiltInSample: false,
        previewStatsJson: parsed.meta.previewStats,
      })
      .returning();

    return Response.json({
      scene: created,
      meta: parsed.meta,
    });
  } catch (err) {
    console.error("POST /api/scenes upload error:", err);
    return Response.json(
      { error: "خطا در خواندن یا اعتبارسنجی فایل GeoTIFF", details: String((err as Error)?.message ?? err) },
      { status: 500 }
    );
  }
}
