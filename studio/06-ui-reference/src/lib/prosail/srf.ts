// Sentinel-2 SRF convolution (Gaussian approximation of ESA SRF) + wavelength grid utilities.
import { SENTINEL2_BANDS, type ProsailParams } from "./types";
import { prosailSpectrum } from "./sail";

export function makeWavelengthGrid(step = 5): Float64Array {
  const arr: number[] = [];
  for (let wl = 400; wl <= 2500; wl += step) arr.push(wl);
  return Float64Array.from(arr);
}

export const WL_GRID = makeWavelengthGrid(5); // 421 points

// Gaussian SRF weights for a band over the grid
export function srfWeights(center: number, fwhm: number, grid: Float64Array = WL_GRID): Float64Array {
  const sigma = fwhm / 2.355;
  const w = new Float64Array(grid.length);
  let sum = 0;
  for (let i = 0; i < grid.length; i++) {
    const d = (grid[i] - center) / sigma;
    const v = Math.exp(-0.5 * d * d);
    w[i] = v;
    sum += v;
  }
  for (let i = 0; i < w.length; i++) w[i] /= sum;
  return w;
}

export const SRF_CACHE: Record<string, Float64Array> = {};
for (const b of SENTINEL2_BANDS) SRF_CACHE[b.id] = srfWeights(b.center, b.width);

export function convolveSRF(spectrum: Float64Array, grid: Float64Array = WL_GRID): number[] {
  return SENTINEL2_BANDS.map((b) => {
    const w = SRF_CACHE[b.id];
    let s = 0;
    for (let i = 0; i < grid.length; i++) s += spectrum[i] * w[i];
    return s;
  });
}

export function bandCenters(): number[] {
  return SENTINEL2_BANDS.map((b) => b.center);
}

export function forwardBands(p: ProsailParams): number[] {
  const spec = prosailSpectrum(WL_GRID, p);
  return convolveSRF(spec);
}

export function forwardSpectrum(p: ProsailParams): { wl: number[]; refl: number[]; bands: number[] } {
  const spec = prosailSpectrum(WL_GRID, p);
  return { wl: Array.from(WL_GRID), refl: Array.from(spec), bands: convolveSRF(spec) };
}

// NDVI / NDWI helpers from band vector (order matches SENTINEL2_BANDS)
export function indicesFromBands(b: number[]): { ndvi: number; ndwi: number; evi: number } {
  const B3 = b[1], B4 = b[2], B8 = b[6], B11 = b[8];
  const ndvi = (B8 - B4) / (B8 + B4 + 1e-9);
  const ndwi = (B3 - B11) / (B3 + B11 + 1e-9);
  const evi = 2.5 * ((B8 - B4) / (B8 + 6 * B4 - 7.5 * B3 + 1));
  return { ndvi, ndwi, evi };
}
