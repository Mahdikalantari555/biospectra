import { eq } from "drizzle-orm";
import { z } from "zod";
import { db } from "@/db";
import { inversionJobs, rasterOutputs } from "@/db/schema";
import { launchRasterJobAsync, signalJobControl } from "@/lib/prosail/jobRunner";

export const dynamic = "force-dynamic";

const ActionSchema = z.object({
  action: z.enum(["cancel", "pause", "resume"]),
});

export async function GET(
  _req: Request,
  ctx: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await ctx.params;
    const jobId = Number(id);
    if (!Number.isInteger(jobId) || jobId <= 0) {
      return Response.json({ error: "Invalid job ID" }, { status: 400 });
    }
    const [job] = await db
      .select()
      .from(inversionJobs)
      .where(eq(inversionJobs.id, jobId));
    if (!job) return Response.json({ error: "Job not found" }, { status: 404 });

    const outputs = await db
      .select()
      .from(rasterOutputs)
      .where(eq(rasterOutputs.jobId, jobId));

    return Response.json({ job, outputs });
  } catch (err) {
    console.error("GET /api/jobs/[id] error:", err);
    return Response.json({ error: "Failed to load job" }, { status: 500 });
  }
}

export async function POST(
  req: Request,
  ctx: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await ctx.params;
    const jobId = Number(id);
    if (!Number.isInteger(jobId) || jobId <= 0) {
      return Response.json({ error: "Invalid job ID" }, { status: 400 });
    }
    const body = await req.json();
    const parsed = ActionSchema.safeParse(body);
    if (!parsed.success) {
      return Response.json({ error: "Invalid action" }, { status: 400 });
    }

    const [job] = await db
      .select()
      .from(inversionJobs)
      .where(eq(inversionJobs.id, jobId));
    if (!job) return Response.json({ error: "Job not found" }, { status: 404 });

    if (parsed.data.action === "cancel" || parsed.data.action === "pause") {
      signalJobControl(jobId, parsed.data.action);
      // Update status immediately if still queued
      if (job.status === "queued") {
        await db
          .update(inversionJobs)
          .set({
            status: parsed.data.action === "cancel" ? "cancelled" : "paused",
            updatedAt: new Date(),
          })
          .where(eq(inversionJobs.id, jobId));
      }
      return Response.json({
        jobId,
        action: parsed.data.action,
        message:
          parsed.data.action === "cancel"
            ? "درخواست لغو پردازش ثبت شد"
            : "درخواست توقف و ذخیره Checkpoint ثبت شد",
      });
    }

    // Resume from checkpoint
    if (job.status === "paused" || job.status === "failed") {
      launchRasterJobAsync(jobId);
      return Response.json({
        jobId,
        action: "resume",
        message: `ادامه پردازش از Tile #${job.checkpointTileIndex}`,
      });
    }

    return Response.json(
      { error: "Job is not paused or resumable" },
      { status: 400 }
    );
  } catch (err) {
    console.error("POST /api/jobs/[id] error:", err);
    return Response.json({ error: "Job control failed" }, { status: 500 });
  }
}
