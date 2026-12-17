import { eq } from "drizzle-orm";
import { z } from "zod";
import { db } from "@/db";
import { experiments, syntheticDatasets } from "@/db/schema";
import {
  MODEL_VERSION,
  SRF_VERSION,
  getDefaultConstraints,
  type InversionAlgorithm,
  type ParameterConfigMap,
} from "@/lib/prosail/constants";
import { buildLutTable, runInversion } from "@/lib/prosail/inversion";
import {
  computeRetrievalMetrics,
  type SampledDatasetRecord,
} from "@/lib/prosail/sampling";
import { ensureSeededDatabase } from "@/lib/prosail/seed";

const BenchmarkSchema = z.object({
  datasetId: z.number().int().positive(),
  algorithms: z
    .array(z.enum(["bounded_nls", "de", "dual_annealing", "lut", "hybrid"]))
    .min(1)
    .max(5),
  objective: z.enum(["rmse", "wls", "regularized"]).default("regularized"),
  maxSamples: z.number().int().min(5).max(50).default(20),
  lutSize: z.number().int().min(200).max(2500).default(900),
  tolerancePct: z.number().min(5).max(50).default(20),
  seed: z.number().int().default(42),
  experimentName: z.string().optional(),
});

export async function POST(req: Request) {
  try {
    const body = await req.json();
    const parsed = BenchmarkSchema.safeParse(body);
    if (!parsed.success) {
      return Response.json(
        { error: "Invalid benchmark request", details: parsed.error.flatten() },
        { status: 400 }
      );
    }

    const projectId = await ensureSeededDatabase();
    const [dataset] = await db
      .select()
      .from(syntheticDatasets)
      .where(eq(syntheticDatasets.id, parsed.data.datasetId));

    if (!dataset) {
      return Response.json({ error: "Dataset not found" }, { status: 404 });
    }

    const records = (dataset.recordsJson ?? []) as SampledDatasetRecord[];
    const subset = records.slice(0, Math.min(records.length, parsed.data.maxSamples));
    const constraints = {
      ...getDefaultConstraints(),
      ...((dataset.parameterBoundsJson ?? {}) as Partial<ParameterConfigMap>),
    };

    const needsLut =
      parsed.data.algorithms.includes("lut") ||
      parsed.data.algorithms.includes("hybrid");
    const lut = needsLut
      ? buildLutTable(constraints, parsed.data.lutSize, "lhs", parsed.data.seed)
      : undefined;

    const results: {
      algorithm: InversionAlgorithm;
      meanSpectralRmse: number;
      meanElapsedMs: number;
      Cw: ReturnType<typeof computeRetrievalMetrics>;
      LAI: ReturnType<typeof computeRetrievalMetrics>;
      Cab: ReturnType<typeof computeRetrievalMetrics>;
      Cm: ReturnType<typeof computeRetrievalMetrics>;
      pairs: {
        id: number;
        truthCw: number;
        estCw: number;
        truthLai: number;
        estLai: number;
        truthCab: number;
        estCab: number;
        rmse: number;
      }[];
    }[] = [];

    for (const algo of parsed.data.algorithms) {
      const tCw: number[] = [];
      const eCw: number[] = [];
      const tLai: number[] = [];
      const eLai: number[] = [];
      const tCab: number[] = [];
      const eCab: number[] = [];
      const tCm: number[] = [];
      const eCm: number[] = [];
      const rmses: number[] = [];
      const times: number[] = [];
      const pairs: {
        id: number;
        truthCw: number;
        estCw: number;
        truthLai: number;
        estLai: number;
        truthCab: number;
        estCab: number;
        rmse: number;
      }[] = [];

      for (const rec of subset) {
        const inv = runInversion({
          algorithm: algo,
          objective: parsed.data.objective,
          constraints,
          observedBands: rec.noisyBands,
          precomputedLut: lut,
          seed: parsed.data.seed + rec.id,
          maxIter: algo === "de" ? 20 : algo === "dual_annealing" ? 75 : 18,
          lutK: 10,
        });

        tCw.push(rec.params.Cw);
        eCw.push(inv.params.Cw);
        tLai.push(rec.params.LAI);
        eLai.push(inv.params.LAI);
        tCab.push(rec.params.Cab);
        eCab.push(inv.params.Cab);
        tCm.push(rec.params.Cm);
        eCm.push(inv.params.Cm);
        rmses.push(inv.rmse);
        times.push(inv.elapsedMs);

        pairs.push({
          id: rec.id,
          truthCw: Number(rec.params.Cw.toFixed(5)),
          estCw: Number(inv.params.Cw.toFixed(5)),
          truthLai: Number(rec.params.LAI.toFixed(3)),
          estLai: Number(inv.params.LAI.toFixed(3)),
          truthCab: Number(rec.params.Cab.toFixed(2)),
          estCab: Number(inv.params.Cab.toFixed(2)),
          rmse: Number(inv.rmse.toFixed(5)),
        });
      }

      results.push({
        algorithm: algo,
        meanSpectralRmse: Number(
          (rmses.reduce((a, b) => a + b, 0) / Math.max(1, rmses.length)).toFixed(5)
        ),
        meanElapsedMs: Number(
          (times.reduce((a, b) => a + b, 0) / Math.max(1, times.length)).toFixed(2)
        ),
        Cw: computeRetrievalMetrics("Cw", tCw, eCw, parsed.data.tolerancePct),
        LAI: computeRetrievalMetrics("LAI", tLai, eLai, parsed.data.tolerancePct),
        Cab: computeRetrievalMetrics("Cab", tCab, eCab, parsed.data.tolerancePct),
        Cm: computeRetrievalMetrics("Cm", tCm, eCm, parsed.data.tolerancePct),
        pairs,
      });
    }

    const best = results
      .slice()
      .sort((a, b) => a.Cw.rmse - b.Cw.rmse)[0];

    const [exp] = await db
      .insert(experiments)
      .values({
        projectId,
        name:
          parsed.data.experimentName?.trim() ||
          `مقایسه ${parsed.data.algorithms.length} الگوریتم روی ${dataset.name}`,
        mode: "synthetic",
        status: "completed",
        algorithm: best?.algorithm ?? parsed.data.algorithms[0],
        objective: parsed.data.objective,
        seed: parsed.data.seed,
        modelVersion: MODEL_VERSION,
        srfVersion: SRF_VERSION,
        configJson: {
          datasetId: dataset.id,
          algorithms: parsed.data.algorithms,
          maxSamples: subset.length,
          lutSize: parsed.data.lutSize,
          tolerancePct: parsed.data.tolerancePct,
        },
        summaryMetricsJson: {
          comparison: results,
          bestAlgorithm: best?.algorithm,
          meanSpectralRmse: best?.meanSpectralRmse ?? 0,
          Cw: best?.Cw,
          pairs: best?.pairs ?? [],
        },
        notes: `Dataset #${dataset.id} | ${dataset.samplingMethod.toUpperCase()} | σ=${dataset.noiseStd}`,
        outputPath: `database://experiments`,
      })
      .returning();

    return Response.json({
      experiment: exp,
      dataset: {
        id: dataset.id,
        name: dataset.name,
        samplingMethod: dataset.samplingMethod,
        noiseStd: dataset.noiseStd,
        sampleCount: subset.length,
      },
      results,
    });
  } catch (err) {
    console.error("POST /api/synthetic/benchmark error:", err);
    return Response.json(
      { error: "Benchmark failed", details: String((err as Error)?.message ?? err) },
      { status: 500 }
    );
  }
}
