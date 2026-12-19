import { NextRequest } from "next/server";
import { invert, jacobianAt, uncertaintyFromJacobian } from "@/lib/prosail/inversion";
import { forwardBands } from "@/lib/prosail/srf";
import { DEFAULT_PARAMS, type InversionConfig } from "@/lib/prosail/types";

export async function POST(req: NextRequest) {
  const body = await req.json();
  const obs: number[] = body.obs;
  const cfg: InversionConfig = body.config;
  if (!obs || obs.length !== 10) return Response.json({ error: "obs must be 10 Sentinel-2 bands" }, { status: 400 });
  const t0 = Date.now();
  const result = invert(obs, cfg);
  const pred = forwardBands(result.params);
  // uncertainty
  let paramStd: Record<string, number> = {};
  let corrMatrix: number[][] = [];
  let conditionNumber = 0;
  if (result.freeParams.length > 0) {
    const { J } = jacobianAt(result.params, result.freeParams);
    const u = uncertaintyFromJacobian(J, result.rmse);
    result.freeParams.forEach((k, i) => { paramStd[k] = u.std[i]; });
    corrMatrix = u.corr;
    conditionNumber = u.cond;
  }
  return Response.json({
    ...result,
    pred,
    paramStd,
    corrMatrix,
    conditionNumber,
    elapsedMs: Date.now() - t0,
    defaults: DEFAULT_PARAMS,
  });
}
