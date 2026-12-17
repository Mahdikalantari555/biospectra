import { NextResponse } from "next/server";
import { createRasterJob, createSyntheticJob, listJobs } from "@/lib/jobs";
import { RasterJobConfig } from "@/lib/rasterjob";
import { SyntheticConfig } from "@/lib/prosail/synthetic";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  const rows = await listJobs(60);
  return NextResponse.json(rows.map((r) => ({ ...r, checkpoint: r.checkpoint ? { present: true } : null, rasterId: (r.config as { rasterId?: number } | null)?.rasterId ?? null, config: undefined })));
}

export async function POST(req: Request) {
  try {
    const b = (await req.json()) as { type: "synthetic" | "raster"; name?: string; srfId?: string; config?: SyntheticConfig; raster?: RasterJobConfig; rasters?: RasterJobConfig[] };
    const srfId = b.srfId ?? "builtin-approx";
    if (b.type === "synthetic") {
      const r = await createSyntheticJob(b.config!, b.name || `Synthetic ${new Date().toISOString().slice(0, 16)}`, srfId);
      return NextResponse.json({ jobId: r.job.id, experimentId: r.experiment.id });
    }
    // raster: one job per date (multi-date = independent inversions, queued sequentially)
    const list = b.rasters ?? (b.raster ? [b.raster] : []);
    if (!list.length) return NextResponse.json({ error: "no raster config" }, { status: 400 });
    const ids = [];
    for (const jc of list) {
      const r = await createRasterJob(jc, `${b.name || "Raster inversion"} · raster ${jc.rasterId}`, srfId);
      ids.push({ jobId: r.job.id, experimentId: r.experiment.id, rasterId: jc.rasterId });
    }
    return NextResponse.json({ jobs: ids });
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 500 });
  }
}
