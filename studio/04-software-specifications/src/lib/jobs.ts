// Background job manager: sequential in-process queue with progress, cancel and checkpoint/resume.
import fs from "fs";
import path from "path";
import { desc, eq } from "drizzle-orm";
import { db } from "@/db";
import { jobs, rasters } from "@/db/schema";
import { SyntheticConfig, SyntheticResult, SyntheticState, runSynthetic } from "@/lib/prosail/synthetic";
import { DATA_DIR, ensureDir } from "@/lib/raster";
import { RasterJobConfig, runRasterJob } from "@/lib/rasterjob";
import { completeExperiment, createExperiment, getSrf } from "@/lib/storage";

interface JobState {
  queue: Promise<void>;
  active: Set<number>;
  cancel: Set<number>;
}
const g = globalThis as typeof globalThis & { __prosailJobs?: JobState };
const state: JobState = (g.__prosailJobs ??= { queue: Promise.resolve(), active: new Set(), cancel: new Set() });

export function condenseSynthetic(r: SyntheticResult) {
  return {
    n: r.truth.length,
    freeKeys: r.freeKeys,
    checksum: r.checksum,
    perAlgo: Object.fromEntries(
      Object.entries(r.perAlgo).map(([a, v]) => [a, { metrics: v.metrics, meanMsPerSample: v.meanMsPerSample, meanEval: v.meanEval, meanSpectralRmse: v.meanSpectralRmse }]),
    ),
  };
}

function enqueue(jobId: number) {
  state.active.add(jobId);
  state.queue = state.queue.then(() => execute(jobId)).catch(() => undefined);
}

async function execute(jobId: number) {
  const [job] = await db.select().from(jobs).where(eq(jobs.id, jobId));
  if (!job) return;
  if (state.cancel.has(jobId)) {
    state.cancel.delete(jobId);
    state.active.delete(jobId);
    await db.update(jobs).set({ status: "cancelled", message: "cancelled before start", finishedAt: new Date() }).where(eq(jobs.id, jobId));
    return;
  }
  await db.update(jobs).set({ status: "running", startedAt: job.startedAt ?? new Date(), message: "running" }).where(eq(jobs.id, jobId));
  let lastWrite = 0;
  const cancelled = async () => state.cancel.has(jobId);
  try {
    if (job.type === "synthetic") {
      const sc = job.config as SyntheticConfig;
      const srf = await getSrf(((job.summary as { srfId?: string } | null)?.srfId as string | undefined) ?? undefined);
      const resume = (job.checkpoint as SyntheticState | null) ?? undefined;
      const out = await runSynthetic(
        sc,
        srf,
        {
          shouldCancel: cancelled,
          onProgress: async (done, total) => {
            if (Date.now() - lastWrite > 400) {
              lastWrite = Date.now();
              await db.update(jobs).set({ processed: done, total, progress: done / total, message: `${done}/${total} samples` }).where(eq(jobs.id, jobId));
            }
          },
          checkpoint: async (st) => {
            await db.update(jobs).set({ checkpoint: st as unknown as object }).where(eq(jobs.id, jobId));
          },
        },
        resume,
      );
      if (out.cancelled) {
        await db.update(jobs).set({ status: "cancelled", checkpoint: out.state as unknown as object, processed: out.state.done, message: "cancelled — can be resumed from checkpoint", finishedAt: new Date() }).where(eq(jobs.id, jobId));
        if (job.experimentId) await completeExperiment(job.experimentId, { status: "cancelled" });
      } else {
        const result = out.result!;
        const summary = condenseSynthetic(result);
        await db.update(jobs).set({ status: "done", progress: 1, processed: result.truth.length, total: result.truth.length, summary, checkpoint: null, message: "completed", finishedAt: new Date() }).where(eq(jobs.id, jobId));
        if (job.experimentId) await completeExperiment(job.experimentId, { summary, result, checksum: result.checksum });
      }
    } else if (job.type === "raster") {
      const jc = job.config as RasterJobConfig;
      const [ras] = await db.select().from(rasters).where(eq(rasters.id, jc.rasterId));
      if (!ras) throw new Error("raster not found");
      const srf = await getSrf((job.summary as { srfId?: string } | null)?.srfId);
      const outDir = job.outputDir ?? path.join(DATA_DIR, "jobs", String(jobId));
      ensureDir(outDir);
      const cp = job.checkpoint as { rowsDone: number; processed: number; valid: number; failed: number } | null;
      const out = await runRasterJob(
        jobId,
        { id: ras.id, filePath: ras.filePath, width: ras.width, height: ras.height, originX: ras.originX ?? 0, originY: ras.originY ?? 0, resX: ras.resX ?? 1, resY: ras.resY ?? 1, geo: ras.geo as never, crs: ras.crs },
        jc,
        srf,
        outDir,
        {
          cancelled,
          progress: async (p) => {
            if (Date.now() - lastWrite > 400) {
              lastWrite = Date.now();
              await db.update(jobs).set({ processed: p.processed, total: p.total, failed: p.failed, progress: p.total ? p.processed / p.total : 0, message: p.message }).where(eq(jobs.id, jobId));
            }
          },
          checkpoint: async (rowsDone, c) => {
            await db.update(jobs).set({ checkpoint: { rowsDone, ...c }, processed: c.processed, failed: c.failed }).where(eq(jobs.id, jobId));
          },
        },
        cp ?? undefined,
      );
      if (out.cancelled) {
        await db.update(jobs).set({ status: "cancelled", message: "cancelled — resume continues from last completed tile", finishedAt: new Date(), errors: out.errors }).where(eq(jobs.id, jobId));
        if (job.experimentId) await completeExperiment(job.experimentId, { status: "cancelled" });
      } else {
        await db.update(jobs).set({ status: "done", progress: 1, summary: { ...(out.summary as object), srfId: srf.id }, checkpoint: null, errors: out.errors, message: "completed", finishedAt: new Date() }).where(eq(jobs.id, jobId));
        if (job.experimentId) await completeExperiment(job.experimentId, { summary: out.summary, checksum: (out.summary as { checksum: string }).checksum, outputPath: outDir });
      }
    }
  } catch (e) {
    await db.update(jobs).set({ status: "failed", message: (e as Error).message, errors: [(e as Error).stack ?? String(e)], finishedAt: new Date() }).where(eq(jobs.id, jobId));
    if (job.experimentId) await completeExperiment(job.experimentId, { status: "failed" });
  } finally {
    state.active.delete(jobId);
    state.cancel.delete(jobId);
  }
}

export async function createSyntheticJob(sc: SyntheticConfig, name: string, srfId: string, reproducedFrom?: number | null) {
  const exp = await createExperiment({ name, kind: "synthetic", config: sc, seed: sc.seed, srfId, reproducedFrom });
  const [job] = await db
    .insert(jobs)
    .values({ type: "synthetic", label: name, experimentId: exp.id, config: sc as unknown as object, total: sc.n, status: "queued", summary: { srfId } })
    .returning();
  enqueue(job.id);
  return { job, experiment: exp };
}

export async function createRasterJob(jc: RasterJobConfig, name: string, srfId: string, reproducedFrom?: number | null) {
  const exp = await createExperiment({ name, kind: "raster", config: jc, seed: jc.settings.seed, srfId, reproducedFrom });
  const outDir = path.join(DATA_DIR, "jobs", `exp-${exp.id}`);
  const [job] = await db
    .insert(jobs)
    .values({ type: "raster", label: name, experimentId: exp.id, config: jc as unknown as object, status: "queued", outputDir: outDir, summary: { srfId } })
    .returning();
  enqueue(job.id);
  return { job, experiment: exp };
}

export async function cancelJob(id: number) {
  state.cancel.add(id);
  const [job] = await db.select().from(jobs).where(eq(jobs.id, id));
  if (job && job.status === "queued" && !state.active.has(id)) {
    await db.update(jobs).set({ status: "cancelled", finishedAt: new Date() }).where(eq(jobs.id, id));
  }
}

export async function resumeJob(id: number) {
  const [job] = await db.select().from(jobs).where(eq(jobs.id, id));
  if (!job || state.active.has(id)) return job;
  state.cancel.delete(id);
  await db.update(jobs).set({ status: "queued", message: "re-queued (resume from checkpoint)", finishedAt: null }).where(eq(jobs.id, id));
  enqueue(id);
  return job;
}

export async function listJobs(limit = 50) {
  const rows = await db.select().from(jobs).orderBy(desc(jobs.id)).limit(limit);
  const out = [];
  for (const r of rows) {
    if ((r.status === "running" || r.status === "queued") && !state.active.has(r.id)) {
      await db.update(jobs).set({ status: "interrupted", message: "server restarted — resume from checkpoint" }).where(eq(jobs.id, r.id));
      out.push({ ...r, status: "interrupted", message: "server restarted — resume from checkpoint" });
    } else out.push(r);
  }
  return out;
}

export function rasterOutputPath(job: { outputDir: string | null; id: number }, file: string) {
  const dir = job.outputDir ?? path.join(DATA_DIR, "jobs", String(job.id));
  const p = path.join(dir, file);
  return fs.existsSync(p) ? p : null;
}
