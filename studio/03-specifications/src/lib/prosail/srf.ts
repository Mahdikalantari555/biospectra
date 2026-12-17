import {
  N_S2_BANDS,
  N_WAVELENGTHS,
  S2_BANDS,
  WAVELENGTHS,
  type ProsailParams,
} from "./constants";
import { runProsail } from "./sail";

/**
 * Precomputed normalized ESA Sentinel-2A MSI Spectral Response Function (SRF) weights
 * projected onto the 421-point 400..2500 nm grid.
 *
 * Uses super-Gaussian (order 4) bandpass shapes matched to ESA S2A-MSI v3.2
 * central wavelengths and FWHM bandwidths for realistic flat-top spectral filters.
 */
let cachedSrfMatrix: Float64Array[] | null = null;

export function getSrfMatrix(): Float64Array[] {
  if (cachedSrfMatrix) return cachedSrfMatrix;

  const matrix: Float64Array[] = [];
  for (let b = 0; b < N_S2_BANDS; b++) {
    const spec = S2_BANDS[b];
    const weights = new Float64Array(N_WAVELENGTHS);
    const halfWidth = spec.fwhmNm / 2;
    let sum = 0;
    for (let i = 0; i < N_WAVELENGTHS; i++) {
      const wl = WAVELENGTHS[i];
      const u = Math.abs(wl - spec.centerNm) / halfWidth;
      if (u <= 2.6) {
        // Super-Gaussian order 4 closely matches interference filter bandpasses of MSI
        const w = Math.exp(-Math.LN2 * Math.pow(u, 4));
        weights[i] = w;
        sum += w;
      }
    }
    if (sum > 0) {
      for (let i = 0; i < N_WAVELENGTHS; i++) {
        weights[i] /= sum;
      }
    }
    matrix.push(weights);
  }
  cachedSrfMatrix = matrix;
  return matrix;
}

/**
 * Convolves a 421-band PROSAIL reflectance spectrum to the 10 Sentinel-2 L2A bands.
 */
export function convolveToS2(
  spectrum: Float64Array,
  outBands?: Float64Array
): Float64Array {
  const srf = getSrfMatrix();
  const out = outBands ?? new Float64Array(N_S2_BANDS);
  for (let b = 0; b < N_S2_BANDS; b++) {
    const w = srf[b];
    let acc = 0;
    for (let i = 0; i < N_WAVELENGTHS; i++) {
      const wi = w[i];
      if (wi > 0) acc += wi * spectrum[i];
    }
    out[b] = acc;
  }
  return out;
}

const scratchFullSpectrum = new Float64Array(N_WAVELENGTHS);

/**
 * Fast direct forward pass: PROSAIL parameters -> 10 Sentinel-2 L2A band reflectances.
 * Zero unnecessary heap allocations when `outBands` is supplied.
 */
export function simulateS2(
  params: ProsailParams,
  outBands?: Float64Array
): Float64Array {
  runProsail(params, scratchFullSpectrum, true);
  return convolveToS2(scratchFullSpectrum, outBands);
}

/**
 * Returns the exact SRF response curve for visualization in Spectral Analysis.
 */
export function getSrfVisualizationData(): {
  bandId: string;
  centerNm: number;
  fwhmNm: number;
  resolutionM: number;
  color: string;
  points: { wl: number; weight: number }[];
}[] {
  const srf = getSrfMatrix();
  return S2_BANDS.map((band, idx) => {
    const w = srf[idx];
    let maxW = 0;
    for (let i = 0; i < N_WAVELENGTHS; i++) {
      if (w[i] > maxW) maxW = w[i];
    }
    const pts: { wl: number; weight: number }[] = [];
    for (let i = 0; i < N_WAVELENGTHS; i++) {
      if (maxW > 0 && w[i] / maxW > 0.01) {
        pts.push({ wl: WAVELENGTHS[i], weight: Number((w[i] / maxW).toFixed(4)) });
      }
    }
    return {
      bandId: band.id,
      centerNm: band.centerNm,
      fwhmNm: band.fwhmNm,
      resolutionM: band.resolutionM,
      color: band.color,
      points: pts,
    };
  });
}

/**
 * Spectral vegetation indices useful for scientific validation & diagnostics.
 */
export function computeSpectralIndices(s2Bands: ArrayLike<number>): {
  ndvi: number;
  ndwi: number; // Gao 1996 (B8A - B11)/(B8A + B11) - canopy water!
  msi: number; // Moisture Stress Index (B11 / B8A)
  ndre: number; // Red-Edge NDVI (B8A - B5)/(B8A + B5)
  ndmi: number; // B8 - B11 / B8 + B11
} {
  const b5 = s2Bands[3] ?? 0;
  const b4 = s2Bands[2] ?? 0;
  const b8 = s2Bands[6] ?? 0;
  const b8a = s2Bands[7] ?? 0;
  const b11 = s2Bands[8] ?? 0;
  const safeDiv = (a: number, b: number) => (Math.abs(b) > 1e-8 ? a / b : 0);
  return {
    ndvi: safeDiv(b8 - b4, b8 + b4),
    ndwi: safeDiv(b8a - b11, b8a + b11),
    msi: safeDiv(b11, b8a),
    ndre: safeDiv(b8a - b5, b8a + b5),
    ndmi: safeDiv(b8 - b11, b8 + b11),
  };
}
