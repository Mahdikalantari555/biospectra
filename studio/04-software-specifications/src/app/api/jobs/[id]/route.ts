import { NextResponse } from "next/server";
import fs from "fs";
import path from "path";
import { eq } from "drizzle-orm";
import { db } from "@/db";
import { jobs, rasters } from "@/db/schema";
import { cancelJob, rasterOutputPath, resumeJob } from "@/lib/jobs";
import { readWindow, loadTruth, DEMO_H, DEMO_W } from "@/lib/raster";
import { NODATA_OUT } from "@/lib/rasterjob";
import { mean } from "@/lib/prosail/util";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type Ctx = { params: Promise<{ id: string }> };

/** GET: job info. ?band=NAME → binary Float32 band (x-width/x-height headers). ?download=1 → GeoTIFF. ?validate=1 → comparison with demo truth. */
export async function GET(req: Request, ctx: Ctx) {
  const { id } = await ctx.params;
  const jobId = parseInt(id, 10);
  const [job] = await db.select().from(jobs).where(eq(jobs.id, jobId));
  if (!job) return NextResponse.json({ error: "not found" }, { status: 404 });
  const url = new URL(req.url);
  const summary = job.summary as { bands?: string[]; width?: number; height?: number } | null;
  if (url.searchParams.get("download")) {
    const p = rasterOutputPath(job, "retrieval.tif");
    if (!p) return NextResponse.json({ error: "no output" }, { status: 404 });
    return new Response(new Uint8Array(fs.readFileSync(p)), { headers: { "content-type": "image/tiff", "content-disposition": `attachment; filename="job${jobId}_retrieval.tif"` } });
  }
  const band = url.searchParams.get("band");
  if (band) {
    const p = rasterOutputPath(job, "retrieval.tif");
    if (!p || !summary?.bands) return NextResponse.json({ error: "no output" }, { status: 404 });
    const idx = summary.bands.indexOf(band);
    if (idx < 0) return NextResponse.json({ error: "band not found" }, { status: 404 });
    const [arr] = await readWindow(p, [idx + 1], [0, 0, summary.width!, summary.height!]);
    return new Response(new Uint8Array(arr.buffer.slice(arr.byteOffset, arr.byteOffset + arr.byteLength) as ArrayBuffer), { headers: { "content-type": "application/octet-stream", "x-width": String(summary.width), "x-height": String(summary.height) } });
  }
  if (url.searchParams.get("validate")) {
    const jc = job.config as { rasterId: number };
    const [ras] = await db.select().from(rasters).where(eq(rasters.id, jc.rasterId));
    const truth = ras?.truthPath ? loadTruth(ras.truthPath) : null;
    const p = rasterOutputPath(job, "retrieval.tif");
    if (!truth || !p || !summary?.bands || summary.width !== DEMO_W || summary.height !== DEMO_H) return NextResponse.json({ available: false });
    const out: Record<string, unknown> = { available: true };
    const status = (await readWindow(p, [summary.bands.indexOf("STATUS") + 1], [0, 0, DEMO_W, DEMO_H]))[0];
    const pairs: [string, Float32Array][] = [["Cw", truth.ewt], ["LAI", truth.lai], ["Cab", truth.cab], ["Cm", truth.cm]];
    for (const [k, t] of pairs) {
      const bi = summary.bands.indexOf(k);
      if (bi < 0) continue;
      const est = (await readWindow(p, [bi + 1], [0, 0, DEMO_W, DEMO_H]))[0];
      const xs: number[] = [];
      const ys: number[] = [];
      for (let i = 0; i < est.length; i++) if (status[i] === 4 && est[i] !== NODATA_OUT) {
        xs.push(t[i]);
        ys.push(est[i]);
      }
      const e = ys.map((y, i) => y - xs[i]);
      const mt = mean(xs);
      const sse = e.reduce((a, c) => a + c * c, 0);
      const sst = xs.reduce((a, c) => a + (c - mt) ** 2, 0);
      out[k] = { n: xs.length, rmse: Math.sqrt(sse / xs.length), mae: mean(e.map(Math.abs)), bias: mean(e), r2: 1 - sse / sst, relErrPct: (100 * mean(e.map((v, i) => Math.abs(v) / xs[i]))) };
    }
    return NextResponse.json(out);
  }
  return NextResponse.json({ ...job, checkpoint: job.checkpoint ? { present: true } : null, config: job.config });
}

export async function POST(req: Request, ctx: Ctx) {
  const { id } = await ctx.params;
  const { action } = (await req.json()) as { action: "cancel" | "resume" };
  if (action === "cancel") await cancelJob(parseInt(id, 10));
  else if (action === "resume") await resumeJob(parseInt(id, 10));
  return NextResponse.json({ ok: true });
}

export async function DELETE(_req: Request, ctx: Ctx) {
  const { id } = await ctx.params;
  const [job] = await db.select().from(jobs).where(eq(jobs.id, parseInt(id, 10)));
  if (job?.outputDir && fs.existsSync(job.outputDir) && job.outputDir.includes(path.join("data", "jobs"))) fs.rmSync(job.outputDir, { recursive: true, force: true });
  await db.delete(jobs).where(eq(jobs.id, parseInt(id, 10)));
  return NextResponse.json({ ok: true });
}
