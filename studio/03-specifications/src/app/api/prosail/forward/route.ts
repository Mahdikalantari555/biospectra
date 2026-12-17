import { z } from "zod";
import {
  MODEL_VERSION,
  S2_BANDS,
  SRF_VERSION,
  WAVELENGTHS,
  getDefaultParams,
  type ProsailParams,
} from "@/lib/prosail/constants";
import { runProsail } from "@/lib/prosail/sail";
import {
  computeSpectralIndices,
  convolveToS2,
  getSrfVisualizationData,
} from "@/lib/prosail/srf";

const ForwardSchema = z.object({
  params: z.record(z.string(), z.number()).optional(),
  includeSrf: z.boolean().optional(),
  subsample: z.number().min(1).max(4).optional(),
});

export async function POST(req: Request) {
  try {
    const body = await req.json().catch(() => ({}));
    const parsed = ForwardSchema.safeParse(body);
    if (!parsed.success) {
      return Response.json(
        { error: "Invalid input", details: parsed.error.flatten() },
        { status: 400 }
      );
    }

    const defaults = getDefaultParams();
    const params: ProsailParams = { ...defaults };
    if (parsed.data.params) {
      for (const k of Object.keys(defaults) as (keyof ProsailParams)[]) {
        const val = parsed.data.params[k];
        if (typeof val === "number" && Number.isFinite(val)) {
          params[k] = val;
        }
      }
    }

    const out = runProsail(params);
    const s2 = Array.from(convolveToS2(out.spectrum), (v) =>
      Number(v.toFixed(6))
    );
    const indices = computeSpectralIndices(s2);

    const step = parsed.data.subsample ?? 2;
    const wavelengths: number[] = [];
    const spectrum: number[] = [];
    const leafRho: number[] = [];
    const leafTau: number[] = [];
    const soil: number[] = [];

    for (let i = 0; i < WAVELENGTHS.length; i += step) {
      wavelengths.push(WAVELENGTHS[i]);
      spectrum.push(Number(out.spectrum[i].toFixed(5)));
      leafRho.push(Number(out.leafRho[i].toFixed(5)));
      leafTau.push(Number(out.leafTau[i].toFixed(5)));
      soil.push(Number(out.soil[i].toFixed(5)));
    }

    return Response.json({
      modelVersion: MODEL_VERSION,
      srfVersion: SRF_VERSION,
      params,
      wavelengths,
      spectrum,
      leafRho,
      leafTau,
      soil,
      s2Bands: S2_BANDS.map((b, i) => ({
        id: b.id,
        centerNm: b.centerNm,
        fwhmNm: b.fwhmNm,
        resolutionM: b.resolutionM,
        reflectance: s2[i],
        color: b.color,
      })),
      s2Vector: s2,
      indices: {
        ndvi: Number(indices.ndvi.toFixed(4)),
        ndwi: Number(indices.ndwi.toFixed(4)),
        msi: Number(indices.msi.toFixed(4)),
        ndre: Number(indices.ndre.toFixed(4)),
        ndmi: Number(indices.ndmi.toFixed(4)),
      },
      srfCurves: parsed.data.includeSrf ? getSrfVisualizationData() : undefined,
    });
  } catch (err) {
    console.error("POST /api/prosail/forward error:", err);
    return Response.json(
      { error: "Forward simulation failed" },
      { status: 500 }
    );
  }
}
