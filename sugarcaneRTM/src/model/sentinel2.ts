/**
 * Sensor Observation Operator (module E): Sentinel-2 MSI.
 *
 * Band reflectance = Σ SRF_norm(λ) · R(λ) over the 400-2500 nm grid, using
 * the official ESA average spectral response functions, S2A,
 * COPE-GSEG-EOPG-TN-15-0007 v4.0 (2024), 1 nm sampling.
 */
import { S2_BANDS, S2_BAND_META, srf, S2Band } from "../data/sentinel2Srf";

export { S2_BANDS, S2_BAND_META };
export type { S2Band };

/** Bands used for biophysical retrieval (B9 = water vapour, excluded). */
export const RETRIEVAL_BANDS: S2Band[] = [
  "B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12",
];

const cache = new Map<string, Float64Array>();

/** Convolve a 2101-point 1nm spectrum into S2 band reflectances. */
export function toS2Bands(R: Float64Array, bands: readonly string[] = S2_BANDS): Record<string, number> {
  if (R.length !== 2101) throw new Error(`Spectrum must have 2101 points (400-2500 nm); got ${R.length}`);
  for (let i = 0; i < R.length; i++) {
    if (!Number.isFinite(R[i])) throw new Error(`Non-finite reflectance at ${400 + i} nm`);
  }
  const out: Record<string, number> = {};
  for (const b of bands) {
    let w = cache.get(b);
    if (!w) {
      w = srf(b);
      cache.set(b, w);
    }
    let acc = 0;
    // SRF support limits for speed
    let lo = 2101, hi = 0;
    for (let i = 0; i < w.length; i++) {
      if (w[i] > 0) { if (i < lo) lo = i; if (i > hi) hi = i; }
    }
    for (let i = lo; i <= hi; i++) acc += w[i] * R[i];
    out[b] = acc;
  }
  return out;
}

/** Vegetation spectral indices from S2 bands. */
export interface SpectralIndices {
  NDVI: number;
  NDRE: number;   // normalized difference red-edge (B8A,B5)
  NDMI: number;   // moisture (B8A,B11)
  MSI: number;    // moisture stress index B11/B8A
  SAVI: number;   // L=0.5
  CIRE: number;   // chlorophyll index red-edge B7/B4-1
  SWIRratio: number; // B11/B12
}

export function computeIndices(b: Record<string, number>): SpectralIndices {
  const ndvi = (b.B8 - b.B4) / Math.max(1e-9, b.B8 + b.B4);
  return {
    NDVI: ndvi,
    NDRE: (b.B8A - b.B5) / Math.max(1e-9, b.B8A + b.B5),
    NDMI: (b.B8A - b.B11) / Math.max(1e-9, b.B8A + b.B11),
    MSI: b.B11 / Math.max(1e-9, b.B8A),
    SAVI: ((b.B8 - b.B4) / Math.max(1e-9, b.B8 + b.B4 + 0.5)) * 1.5,
    CIRE: b.B7 / Math.max(1e-9, b.B4) - 1,
    SWIRratio: b.B11 / Math.max(1e-9, b.B12),
  };
}

export const BAND_COLORS: Record<string, string> = {
  B2: "#3b82f6",
  B3: "#22c55e",
  B4: "#ef4444",
  B5: "#f97316",
  B6: "#f59e0b",
  B7: "#a855f7",
  B8: "#84cc16",
  B8A: "#10b981",
  B9: "#64748b",
  B11: "#eab308",
  B12: "#d946ef",
};

export const BAND_NAMES_FA: Record<string, string> = {
  B2: "آبی",
  B3: "سبز",
  B4: "قرمز",
  B5: "لبه سرخ ۱",
  B6: "لبه سرخ ۲",
  B7: "لبه سرخ ۳",
  B8: "مادون قرمز نزدیک",
  B8A: "NIR باریک",
  B9: "بخار آب",
  B11: "SWIR ۱",
  B12: "SWIR ۲",
};
