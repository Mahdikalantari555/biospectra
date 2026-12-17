import { NextResponse } from "next/server";
import fs from "fs";
import path from "path";
import { desc } from "drizzle-orm";
import { db } from "@/db";
import { rasters } from "@/db/schema";
import { DATA_DIR, ensureDir, generateDemoScene, guessBandMap, readMeta, saveTruth } from "@/lib/raster";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  const rows = await db.select().from(rasters).orderBy(desc(rasters.id));
  return NextResponse.json(rows.map((r) => ({ ...r, geo: undefined })));
}

async function register(file: string, name: string, date: string | null, extra: { isDemo?: number; truthPath?: string } = {}) {
  const m = await readMeta(file);
  const [row] = await db
    .insert(rasters)
    .values({
      name,
      filePath: file,
      acquisitionDate: date,
      width: m.width,
      height: m.height,
      bandCount: m.bandCount,
      crs: m.crs,
      resX: m.resX,
      resY: m.resY,
      originX: m.originX,
      originY: m.originY,
      nodata: m.nodata,
      bandInfo: m.bandInfo,
      geo: m.geo as object | null,
      isDemo: extra.isDemo ?? 0,
      truthPath: extra.truthPath ?? null,
    })
    .returning();
  return { row, meta: m, guess: guessBandMap(m.bandInfo, m.bandCount) };
}

export async function POST(req: Request) {
  try {
    const dir = path.join(DATA_DIR, "rasters");
    ensureDir(dir);
    const ct = req.headers.get("content-type") ?? "";
    if (ct.includes("multipart/form-data")) {
      const fd = await req.formData();
      const f = fd.get("file") as File | null;
      if (!f) return NextResponse.json({ error: "file missing" }, { status: 400 });
      const safe = f.name.replace(/[^a-zA-Z0-9._-]/g, "_");
      const file = path.join(dir, `${Date.now()}_${safe}`);
      fs.writeFileSync(file, Buffer.from(await f.arrayBuffer()));
      try {
        const r = await register(file, (fd.get("name") as string) || f.name, (fd.get("date") as string) || null);
        return NextResponse.json({ id: r.row.id, warnings: r.meta.warnings, guess: r.guess });
      } catch (e) {
        fs.rmSync(file, { force: true });
        return NextResponse.json({ error: `Not a readable GeoTIFF: ${(e as Error).message}` }, { status: 400 });
      }
    }
    const b = (await req.json()) as { demo?: boolean; dates?: number };
    if (b.demo) {
      const n = Math.min(Math.max(b.dates ?? 3, 1), 6);
      const stamp = Date.now();
      const ids: number[] = [];
      for (let i = 0; i < n; i++) {
        const file = path.join(dir, `demo_${stamp}_t${i}.tif`);
        const { truth } = generateDemoScene(file, i);
        const tp = path.join(dir, `demo_${stamp}_t${i}.truth.bin`);
        saveTruth(tp, truth);
        const d = new Date(Date.UTC(2024, 5, 1 + i * 12)).toISOString().slice(0, 10);
        const r = await register(file, `Demo scene S2-like (t${i})`, d, { isDemo: 1, truthPath: tp });
        ids.push(r.row.id);
      }
      return NextResponse.json({ ids });
    }
    return NextResponse.json({ error: "bad request" }, { status: 400 });
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 500 });
  }
}
