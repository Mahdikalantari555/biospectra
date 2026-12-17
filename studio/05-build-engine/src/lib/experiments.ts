import { createHash } from "node:crypto";

export const ENGINE_VERSION = "1.0.0";

/** Stable hash of the exact request, used to detect identical re-runs. */
export function configHash(obj: unknown): string {
  const canonical = JSON.stringify(sortKeys(obj));
  return createHash("sha256").update(canonical).digest("hex").slice(0, 16);
}

function sortKeys(v: unknown): unknown {
  if (Array.isArray(v)) return v.map(sortKeys);
  if (v && typeof v === "object") {
    return Object.keys(v as Record<string, unknown>)
      .sort()
      .reduce<Record<string, unknown>>((acc, k) => {
        acc[k] = sortKeys((v as Record<string, unknown>)[k]);
        return acc;
      }, {});
  }
  return v;
}

type AnyRecord = Record<string, unknown>;

/**
 * Compact, storage-friendly summary of an engine result. Full per-pixel arrays are
 * not stored in the database; GeoTIFF outputs are kept on disk and referenced.
 */
export function experimentSummary(kind: string, result: AnyRecord): AnyRecord {
  if (kind === "satellite") {
    const scenes = (result.scenes as AnyRecord[]) ?? [];
    return {
      algorithm: result.algorithm,
      series: result.series,
      scenes: scenes.map((s) => ({
        name: s.name,
        date: s.date,
        validFraction: s.validFraction,
        resultFile: s.resultFile,
        stats: s.stats,
      })),
    };
  }
  if (kind === "synthetic") {
    const results = (result.results as Record<string, AnyRecord>) ?? {};
    const out: AnyRecord = {};
    for (const [algo, r] of Object.entries(results)) {
      const m = r.metrics as AnyRecord;
      out[algo] = {
        meanNrmse: m._mean_nrmse,
        meanR2: m._mean_r2,
        perParam: Object.fromEntries(
          ["n", "cab", "cw", "cm", "lai", "ala"].map((k) => [k, pick(m[k] as AnyRecord, ["rmse", "r2", "bias", "nrmse"])]),
        ),
        timeS: r.time_s,
      };
    }
    return { algorithms: out, timing: result.timing, sensor: result.sensor, snr: result.snr };
  }
  return { ...result };
}

function pick(o: AnyRecord | undefined, keys: string[]) {
  if (!o) return {};
  return Object.fromEntries(keys.map((k) => [k, o[k]]));
}
