import { NextRequest } from "next/server";
import { spectralSensitivity, identifiability, profileLikelihood, ensembleUncertainty, multiStart } from "@/lib/prosail/sensitivity";
import { forwardBands } from "@/lib/prosail/srf";
import { DEFAULT_PARAMS, type ParamKey } from "@/lib/prosail/types";

export async function POST(req: NextRequest) {
  const body = await req.json();
  const base = { ...DEFAULT_PARAMS, ...(body.base ?? {}) };
  const keys = (body.keys ?? ["Cw", "Cab", "LAI", "Cm", "N"]) as ParamKey[];
  const sens = spectralSensitivity(base, keys);
  const ident = identifiability(base, keys, body.rmse ?? 0.005);
  const obs = body.obs ?? forwardBands(base);
  const profileKey = (body.profileKey ?? "Cw") as ParamKey;
  const profileVals: number[] = body.profileVals ?? [0.005, 0.01, 0.015, 0.02, 0.03, 0.04, 0.05];
  const profile = profileLikelihood(base, obs, profileKey, profileVals);
  const ensemble = body.withEnsemble ? ensembleUncertainty(obs, base, keys, { algorithm: "nlls", maxIter: 150, seed: body.seed ?? 42 }, 10, body.noiseSigma ?? 0.005) : [];
  const multi = body.withMultiStart ? multiStart(obs, base, keys, 6, body.seed ?? 42) : [];
  return Response.json({ sens, ident, profile, profileKey, ensemble, multi, obs });
}
