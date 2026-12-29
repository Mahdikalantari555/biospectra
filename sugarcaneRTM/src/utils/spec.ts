/** Spectrum utilities for display. */

/** Downsample a 1nm Float64Array spectrum (400-2500) to a plain number[] at `step` nm. */
export function spec5(a: Float64Array, step = 5): number[] {
  const out: number[] = [];
  for (let i = 0; i < a.length; i += step) out.push(a[i]);
  return out;
}

/** Downsample and round for JSON persistence. */
export function specJson(a: Float64Array, step = 5): number[] {
  const out: number[] = [];
  for (let i = 0; i < a.length; i += step) out.push(Math.round(a[i] * 1e6) / 1e6);
  return out;
}
