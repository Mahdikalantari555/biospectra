import { NextRequest } from "next/server";
import { sampleParams, generateSynthetic, computeMetrics } from "@/lib/prosail/sampling";
import { invert } from "@/lib/prosail/inversion";
import { DEFAULT_PARAMS, type ConstraintSet, type InversionConfig, type ParamKey } from "@/lib/prosail/types";

export async function POST(req: NextRequest) {
  const body = await req.json();
  const {
    n = 24,
    method = "lhs",
    seed = 42,
    noiseSigma = 0.005,
    freeKeys = ["Cw", "Cab", "LAI", "Cm"],
    ranges = {},
    baseParams = {},
    algorithms = ["hybrid"],
    maxIter = 250,
    lutSize = 2000,
    weighted = false,
  } = body;

  const base = { ...DEFAULT_PARAMS, ...baseParams };
  const rangeMap: Record<string, { min: number; max: number }> = {};
  for (const k of freeKeys) {
    rangeMap[k] = ranges[k] ?? { min: 0, max: 1 };
  }
  const truth = sampleParams(freeKeys as ParamKey[], rangeMap, base, n, method, seed);
  const { noisy } = generateSynthetic(truth, noiseSigma, seed);

  const results: Record<string, { metrics: Record<ParamKey, ReturnType<typeof computeMetrics>>; details: { truth: number[]; est: number[] }[]; meanRmse: number }> = {};

  for (const algo of algorithms as string[]) {
    const constraints = {} as ConstraintSet;
    for (const k of Object.keys(base) as ParamKey[]) {
      const spec = (await import("@/lib/prosail/types")).SPEC_MAP[k];
      if ((freeKeys as string[]).includes(k)) {
        constraints[k] = { mode: "bounded", min: rangeMap[k]?.min ?? spec.min, max: rangeMap[k]?.max ?? spec.max, prior: base[k], priorWeight: 0 };
      } else {
        constraints[k] = { mode: "fixed", min: spec.min, max: spec.max, prior: base[k], priorWeight: 0 };
      }
    }
    const cfg: InversionConfig = {
      algorithm: algo as InversionConfig["algorithm"],
      constraints, weighted, regularization: 0, maxIter, seed, lutSize,
    };
    const perParam: Record<string, { t: number[]; e: number[] }> = {};
    freeKeys.forEach((k: string) => { perParam[k] = { t: [], e: [] }; });
    let rmseSum = 0;
    for (let i = 0; i < n; i++) {
      const r = invert(noisy[i], cfg);
      rmseSum += r.rmse;
      freeKeys.forEach((k: string) => {
        perParam[k].t.push(truth[i][k as ParamKey]);
        perParam[k].e.push(r.params[k as ParamKey]);
      });
    }
    const metrics = {} as Record<ParamKey, ReturnType<typeof computeMetrics>>;
    freeKeys.forEach((k: string) => { metrics[k as ParamKey] = computeMetrics(perParam[k].t, perParam[k].e); });
    results[algo] = {
      metrics,
      details: freeKeys.map((k: string) => ({ truth: perParam[k].t, est: perParam[k].e })),
      meanRmse: rmseSum / n,
    };
  }

  return Response.json({ truth, noisy, results, freeKeys, n, seed, noiseSigma });
}
