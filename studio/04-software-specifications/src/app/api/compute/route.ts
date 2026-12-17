import { NextResponse } from "next/server";
import { DEFAULT_SETTINGS, InvSettings, Objective, Algorithm, invert, jacobianUncertainty } from "@/lib/prosail/inversion";
import { ForwardModel } from "@/lib/prosail/model";
import { PARAM_KEYS, ParamConfigSet, ParamKey, ParamVector, defaultConfig, defaultVector, toArray } from "@/lib/prosail/params";
import { Rng } from "@/lib/prosail/util";
import { addNoise, SyntheticConfig, runSynthetic } from "@/lib/prosail/synthetic";
import { ensembleAnalysis, identifiability, multiStartAnalysis, profileLikelihood, sensitivityAnalysis } from "@/lib/prosail/analysis";
import { getSrf } from "@/lib/storage";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const modelCache = new Map<string, ForwardModel>();
async function getModel(srfId: string | undefined, step: number) {
  const key = `${srfId ?? "builtin"}|${step}`;
  let m = modelCache.get(key);
  if (!m) {
    m = new ForwardModel({ srf: await getSrf(srfId), step });
    if (modelCache.size > 8) modelCache.clear();
    modelCache.set(key, m);
  }
  return m;
}

interface Body {
  op: string;
  cfg?: ParamConfigSet;
  settings?: Partial<InvSettings>;
  srfId?: string;
  step?: number;
  params?: Partial<ParamVector>;
  obs?: number[];
  noise?: { abs: number; rel: number };
  seed?: number;
  algorithms?: Algorithm[];
  key?: ParamKey;
  keys?: ParamKey[];
  n?: number;
  synthetic?: SyntheticConfig;
}

export async function POST(req: Request) {
  try {
    const b = (await req.json()) as Body;
    const step = b.step ?? 5;
    const model = await getModel(b.srfId, b.op === "spectrum" ? 1 : step);
    const cfg = b.cfg ?? defaultConfig();
    const settings: InvSettings = { ...DEFAULT_SETTINGS, ...(b.settings ?? {}) };
    const vec = toArray({ ...defaultVector(), ...(b.params ?? {}) });

    switch (b.op) {
      case "spectrum": {
        const s = model.spectrum(vec, 1);
        return NextResponse.json({ ...s, bands: Array.from(model.bands(vec)), bandCenters: model.srf.bands.map((x) => x.center), bandIds: model.srf.bands.map((x) => x.id) });
      }
      case "simulate": {
        return NextResponse.json({ bands: Array.from(model.bands(vec)), bandIds: model.srf.bands.map((x) => x.id) });
      }
      case "invert": {
        let obs = b.obs;
        let truthBands: number[] | undefined;
        if (!obs) {
          truthBands = Array.from(model.bands(vec));
          obs = Array.from(addNoise(truthBands, b.noise ?? { abs: 0, rel: 0 }, new Rng((b.seed ?? settings.seed) * 31 + 5)));
        }
        const algos = b.algorithms?.length ? b.algorithms : [settings.algorithm];
        const results = algos.map((a) => {
          const r = invert(model, cfg, obs!, { ...settings, algorithm: a }, { withSigma: true });
          const fit = model.spectrum(toArray(r.params), 5);
          return { ...r, fitWl: fit.wl, fitSpectrum: fit.rsot };
        });
        const sp = model.spectrum(vec, 5);
        return NextResponse.json({
          obs,
          truthBands,
          truthSpectrum: b.obs ? undefined : { wl: sp.wl, rsot: sp.rsot },
          bandCenters: model.srf.bands.map((x) => x.center),
          bandIds: model.srf.bands.map((x) => x.id),
          results,
        });
      }
      case "sensitivity": {
        const keys = b.keys?.length ? b.keys : (PARAM_KEYS.filter((k) => cfg[k].mode !== "fixed") as ParamKey[]);
        const sens = sensitivityAnalysis(model, vec, cfg, keys, 5);
        const ident = identifiability(model, vec, cfg, settings);
        return NextResponse.json({ sens, ident });
      }
      case "profile": {
        const obsB = b.obs ?? Array.from(addNoise(model.bands(vec), b.noise ?? { abs: 0, rel: 0 }, new Rng(settings.seed + 3)));
        const keys = b.keys?.length ? b.keys : [b.key ?? "Cw"];
        const out = keys.map((k) => profileLikelihood(model, cfg, obsB, settings, k, 25));
        return NextResponse.json({ profiles: out });
      }
      case "multistart": {
        const obsB = b.obs ?? Array.from(addNoise(model.bands(vec), b.noise ?? { abs: 0, rel: 0 }, new Rng(settings.seed + 3)));
        return NextResponse.json(multiStartAnalysis(model, cfg, obsB, settings, Math.min(b.n ?? 30, 100)));
      }
      case "ensemble": {
        const obsB = b.obs ?? Array.from(model.bands(vec));
        return NextResponse.json(ensembleAnalysis(model, cfg, obsB, settings, Math.min(b.n ?? 30, 100)));
      }
      case "uncertainty": {
        const obsB = b.obs ?? Array.from(addNoise(model.bands(vec), b.noise ?? { abs: 0, rel: 0 }, new Rng(settings.seed + 3)));
        const r = invert(model, cfg, obsB, settings);
        const obj = new Objective(model, cfg, obsB, settings);
        const u = new Float64Array(obj.nFree);
        obj.freeIdx.forEach((gi, j) => (u[j] = Math.min(1, Math.max(0, (r.params[PARAM_KEYS[gi]] - obj.lo[j]) / (obj.hi[j] - obj.lo[j])))));
        const ju = jacobianUncertainty(obj, u, true);
        return NextResponse.json({ result: r, keys: ju.keys, sigma: ju.sigma, relSigma: ju.relSigma, corr: ju.corr, cond: ju.cond });
      }
      case "synthetic": {
        const sc = b.synthetic!;
        const total = sc.n * sc.algorithms.length;
        if (total > 400) return NextResponse.json({ error: "Interactive mode is limited to n × algorithms ≤ 400. Use Background mode." }, { status: 400 });
        const out = await runSynthetic(sc, await getSrf(b.srfId));
        return NextResponse.json(out.result);
      }
      default:
        return NextResponse.json({ error: `unknown op ${b.op}` }, { status: 400 });
    }
  } catch (e) {
    return NextResponse.json({ error: (e as Error).message }, { status: 500 });
  }
}
