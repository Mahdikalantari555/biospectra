/**
 * Reproducible pseudo-random sampling utilities.
 * mulberry32 PRNG + Latin Hypercube Sampling (LHS).
 * Seeded — every experiment in the app is reproducible from its seed.
 */

export type RNG = () => number;

/** mulberry32 — small, fast, good-enough 32-bit PRNG. */
export function mulberry32(seed: number): RNG {
  let a = seed >>> 0;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export interface Range {
  min: number;
  max: number;
}

/**
 * Latin Hypercube sample of n points in d dimensions, returned as unit
 * coordinates [0,1]. Each dimension is stratified into n equal intervals and
 * every interval is used exactly once (random pairing across dimensions).
 */
export function latinHypercube(n: number, d: number, rng: RNG): Float64Array[] {
  const out: Float64Array[] = [];
  for (let i = 0; i < n; i++) out.push(new Float64Array(d));
  for (let j = 0; j < d; j++) {
    const perm = new Array<number>(n);
    for (let i = 0; i < n; i++) perm[i] = i;
    // Fisher-Yates shuffle
    for (let i = n - 1; i > 0; i--) {
      const k = Math.floor(rng() * (i + 1));
      [perm[i], perm[k]] = [perm[k], perm[i]];
    }
    for (let i = 0; i < n; i++) {
      const u = (perm[i] + rng()) / n;
      out[i][j] = u;
    }
  }
  return out;
}

/** Map unit coordinates into parameter ranges. */
export function scaleToRanges(units: Float64Array[], ranges: Range[]): Float64Array[] {
  return units.map((u) => {
    const v = new Float64Array(u.length);
    for (let j = 0; j < u.length; j++) v[j] = ranges[j].min + u[j] * (ranges[j].max - ranges[j].min);
    return v;
  });
}

/** Gaussian noise via Box-Muller. */
export function gaussianNoise(rng: RNG): () => number {
  return () => {
    let u = 0, v = 0;
    while (u === 0) u = rng();
    while (v === 0) v = rng();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  };
}
