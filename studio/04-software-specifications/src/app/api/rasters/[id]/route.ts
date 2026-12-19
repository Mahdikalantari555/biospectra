import { NextResponse } from "next/server";
import fs from "fs";
import { eq } from "drizzle-orm";
import { db } from "@/db";
import { rasters } from "@/db/schema";
import { MaskConfig, Roi, STATUS, classify, guessBandMap, readWindow, roiTest } from "@/lib/raster";
import { readPixel } from "@/lib/rasterjob";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
type Ctx = { params: Promise<{ id: string }> };

async function load(id: string) {
  const [r] = await db.select().from(rasters).where(eq(rasters.id, parseInt(id, 10)));
  return r;
}

export async function GET(_req: Request, ctx: Ctx) {
  const r = await load((await ctx.params).id);
  if (!r) return NextResponse.json({ error: "not found" }, { status: 404 });
  const info = (r.bandInfo as { index: number; description: string }[]) ?? [];
  return NextResponse.json({ ...r, geo: undefined, guess: guessBandMap(info, r.bandCount) });
}

export async function DELETE(_req: Request, ctx: Ctx) {
  const r = await load((await ctx.params).id);
  if (r) {
    fs.rmSync(r.filePath, { force: true });
    if (r.truthPath) fs.rmSync(r.truthPath, { force: true });
    await db.delete(rasters).where(eq(rasters.id, r.id));
  }
  return NextResponse.json({ ok: true });
}

interface Cfg {
  bandMap: number[];
  scale: number;
  offset: number;
  mask: MaskConfig;
  roi: Roi;
}

export async function POST(req: Request, ctx: Ctx) {
  try {
    const r = await load((await ctx.params).id);
    if (!r) return NextResponse.json({ error: "not found" }, { status: 404 });
    const b = (await req.json()) as { op: "preview" | "pixel"; config: Cfg; rgb?: [number, number, number]; maxSize?: number; x?: number; y?: number };
    const info = { id: r.id, filePath: r.filePath, width: r.width, height: r.height, originX: r.originX ?? 0, originY: r.originY ?? 0, resX: r.resX ?? 1, resY: r.resY ?? 1, geo: r.geo as never, crs: r.crs };
    if (b.op === "pixel") {
      const p = await readPixel(info, b.config, b.x!, b.y!);
      const inRoi = roiTest(b.config.roi)(b.x!, b.y!);
      return NextResponse.json({ ...p, status: inRoi ? p.status : STATUS.OUTSIDE, x: b.x, y: b.y, easting: info.originX + (b.x! + 0.5) * info.resX, northing: info.originY - (b.y! + 0.5) * info.resY });
    }
    // preview
    const max = b.maxSize ?? 640;
    const f = Math.max(1, Math.max(r.width, r.height) / max);
    const pw = Math.max(1, Math.round(r.width / f));
    const ph = Math.max(1, Math.round(r.height / f));
    const c = b.config;
    const rgb = b.rgb ?? [c.bandMap[2], c.bandMap[1], c.bandMap[0]];
    const samples = [...new Set([...c.bandMap, ...rgb, ...(c.mask.sclBand ? [c.mask.sclBand] : []), ...(c.mask.maskBand ? [c.mask.maskBand] : [])])];
    const data = await readWindow(r.filePath, samples, [0, 0, r.width, r.height], { width: pw, height: ph });
    const at = (band: number) => data[samples.indexOf(band)];
    const inRoi = roiTest(c.roi);
    const n = pw * ph;
    const status = new Uint8Array(n);
    const refl = new Float64Array(10);
    const counts = [0, 0, 0, 0, 0];
    for (let i = 0; i < n; i++) {
      for (let k = 0; k < 10; k++) refl[k] = at(c.bandMap[k])[i] * c.scale + c.offset;
      const x = ((i % pw) + 0.5) * (r.width / pw);
      const y = (Math.floor(i / pw) + 0.5) * (r.height / ph);
      status[i] = classify(refl, at(c.bandMap[0])[i], c.mask.sclBand ? at(c.mask.sclBand)[i] : null, c.mask.maskBand ? at(c.mask.maskBand)[i] : null, c.mask, inRoi(x, y));
      counts[status[i]]++;
    }
    const rgbOut = new Uint8Array(n * 3);
    rgb.forEach((band, ch) => {
      const a = at(band);
      const vals: number[] = [];
      for (let i = 0; i < n; i += Math.max(1, Math.floor(n / 4000))) if (status[i] !== STATUS.NODATA) vals.push(a[i]);
      vals.sort((p, q) => p - q);
      const lo = vals[Math.floor(vals.length * 0.02)] ?? 0;
      const hi = vals[Math.floor(vals.length * 0.98)] ?? 1;
      for (let i = 0; i < n; i++) rgbOut[i * 3 + ch] = Math.max(0, Math.min(255, ((a[i] - lo) / Math.max(hi - lo, 1e-9)) * 255));
    });
    return NextResponse.json({ width: pw, height: ph, factor: f, rgb: Buffer.from(rgbOut).toString("base64"), status: Buffer.from(status).toString("base64"), counts });
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 500 });
  }
}
