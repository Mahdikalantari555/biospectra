/**
 * Leaf Inclination Distribution Functions (LIDF).
 *
 * Two parameterizations, both as in the 4SAIL reference implementation:
 *  1. Verhoef bimodal LIDF (a, b) — planophile/erectophile/plagiophile/...
 *  2. Campbell (1990) ellipsoidal LIDF from the mean foliage inclination
 *     angle (MFIA, degrees) — the parameterization used for sugarcane here,
 *     because MFIA is directly measured in the field (e.g. by CI-100 /
 *     clinometer studies; Luo et al. 2013 measured sugarcane MFIA per
 *     growth stage).
 *
 * References:
 *  - Campbell, G.S. (1990). Derivation of an angle density function for
 *    canopies with ellipsoidal leaf angle distributions. Agric. For.
 *    Meteorol. 49, 173-176.
 *  - Verhoef, W. (1998). Theory of radiative transfer models applied in
 *    optical remote sensing of vegetation canopies. PhD thesis, NLR.
 */

export const NLIDF = 18;

/** Campbell ellipsoidal LIDF from mean foliage inclination angle [deg]. */
export function campbellLIDF(meanAngleDeg: number, n = NLIDF): Float64Array {
  const alpha = meanAngleDeg;
  const excent = Math.exp(
    -1.6184e-5 * alpha ** 3 + 2.1145e-3 * alpha ** 2 - 1.239 * 0.1 * alpha + 3.2491,
  );
  const freq = new Float64Array(n);
  const step = 90 / n;
  for (let i = 0; i < n; i++) {
    const tl1 = (i * step * Math.PI) / 180;
    const tl2 = ((i + 1) * step * Math.PI) / 180;
    const x1 = excent / Math.sqrt(1 + excent ** 2 * Math.tan(tl1) ** 2);
    const x2 = excent / Math.sqrt(1 + excent ** 2 * Math.tan(tl2) ** 2);
    if (excent === 1) {
      freq[i] = Math.abs(Math.cos(tl1) - Math.cos(tl2));
    } else {
      const alph = excent / Math.sqrt(Math.abs(1 - excent ** 2));
      const alph2 = alph ** 2;
      if (excent > 1) {
        const alpx1 = Math.sqrt(alph2 + x1 ** 2);
        const alpx2 = Math.sqrt(alph2 + x2 ** 2);
        const dum = x1 * alpx1 + alph2 * Math.log(x1 + alpx1);
        freq[i] = Math.abs(dum - (x2 * alpx2 + alph2 * Math.log(x2 + alpx2)));
      } else {
        const almx1 = Math.sqrt(Math.max(0, alph2 - x1 ** 2));
        const almx2 = Math.sqrt(Math.max(0, alph2 - x2 ** 2));
        const dum = x1 * almx1 + alph2 * Math.asin(clamp(x1 / alph, -1, 1));
        freq[i] = Math.abs(dum - (x2 * almx2 + alph2 * Math.asin(clamp(x2 / alph, -1, 1))));
      }
    }
  }
  const sum0 = freq.reduce((acc, v) => acc + v, 0);
  const lidf = new Float64Array(n);
  for (let i = 0; i < n; i++) lidf[i] = freq[i] / sum0;
  return lidf;
}

/** Verhoef bimodal LIDF from (a, b); |a|+|b| < 1. */
export function bimodalLIDF(a: number, b: number, n = NLIDF): Float64Array {
  let freq = 1.0;
  const step = 90 / n;
  const lidf = new Float64Array(n);
  // angles descending from (n-1)*step to 0
  let i = 0;
  for (let ai = n - 1; ai >= 0; ai--) {
    const angle = ai * step;
    const tl1 = (angle * Math.PI) / 180;
    let f: number;
    if (a > 1.0) {
      f = 1.0 - Math.cos(tl1);
    } else {
      const eps = 1e-8;
      let delx = 1.0;
      let x = 2.0 * tl1;
      const p = x;
      let y = x;
      let guard = 0;
      while (delx >= eps && guard < 1000) {
        y = a * Math.sin(x) + 0.5 * b * Math.sin(2.0 * x);
        const dx = 0.5 * (y - x + p);
        x = x + dx;
        delx = Math.abs(dx);
        guard++;
      }
      f = (2.0 * y + p) / Math.PI;
    }
    freq = freq - f;
    lidf[i] = freq;
    freq = f;
    i++;
  }
  // reference reverses the array at the end
  const out = new Float64Array(n);
  for (let k = 0; k < n; k++) out[k] = lidf[n - 1 - k];
  return out;
}

/** Classic LIDF archetypes (Verhoef bimodal a,b). */
export const LIDF_ARCHETYPES: Record<string, { a: number; b: number; meanAngle: number }> = {
  planophile: { a: 1, b: 0, meanAngle: 26.76 },
  erectophile: { a: -1, b: 0, meanAngle: 63.24 },
  plagiophile: { a: 0, b: -1, meanAngle: 45 },
  extremophile: { a: 0, b: 1, meanAngle: 45 },
  spherical: { a: -0.35, b: -0.15, meanAngle: 57.3 },
  uniform: { a: 0, b: 0, meanAngle: 45 },
};

export function clamp(x: number, lo: number, hi: number): number {
  return x < lo ? lo : x > hi ? hi : x;
}
