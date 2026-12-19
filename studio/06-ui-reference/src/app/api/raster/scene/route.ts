import { NextRequest } from "next/server";
import { generateScene, invertSceneLUT, downsample2D, stats2D } from "@/lib/prosail/raster";
import { DEFAULT_PARAMS, SPEC_MAP, type ConstraintSet, type ParamKey } from "@/lib/prosail/types";

export async function POST(req: NextRequest) {
  const body = await req.json().catch(() => ({}));
  const width = Math.min(128, body.width ?? 64);
  const height = Math.min(128, body.height ?? 64);
  const seed = body.seed ?? 42;
  const lutSize = body.lutSize ?? 3000;
  const freeKeys: ParamKey[] = body.freeKeys ?? ["Cw", "Cab", "LAI", "Cm"];
  const scene = generateScene(width, height, seed);

  const constraints = {} as ConstraintSet;
  for (const k of Object.keys(DEFAULT_PARAMS) as ParamKey[]) {
    const spec = SPEC_MAP[k];
    constraints[k] = freeKeys.includes(k)
      ? { mode: "bounded", min: spec.min, max: spec.max, prior: DEFAULT_PARAMS[k], priorWeight: 0 }
      : { mode: "fixed", min: spec.min, max: spec.max, prior: DEFAULT_PARAMS[k], priorWeight: 0 };
  }
  const res = invertSceneLUT(scene, constraints, lutSize, seed + 7);
  // preview bands (downsampled B4, B8, B11)
  const preview = (bi: number) => downsample2D(scene.bands[bi], 64);
  return Response.json({
    width, height, crs: scene.crs, transform: scene.transform, bounds: scene.bounds,
    preview: { B4: preview(2), B8: preview(6), B11: preview(8) },
    truth: { Cw: downsample2D(scene.truth.Cw, 64), LAI: downsample2D(scene.truth.LAI, 64) },
    result: {
      ewt: downsample2D(res.ewt, 64), lai: downsample2D(res.lai, 64),
      cab: downsample2D(res.cab, 64), cm: downsample2D(res.cm, 64), rmse: downsample2D(res.rmse, 64),
    },
    stats: { ewt: stats2D(res.ewt), lai: stats2D(res.lai), rmse: stats2D(res.rmse) },
    processed: res.processed, total: res.total,
  });
}
