/**
 * PROSPECT-D leaf optical properties model (TypeScript implementation).
 *
 * Independent re-implementation of:
 *   Feret, J.-B., et al. (2017). PROSPECT-D: towards modeling leaf optical
 *   properties through a complete decomposition of leaf chemical composition.
 *   Remote Sensing of Environment 202, 13-21.
 *
 * Algorithm structure follows the classic plate model:
 *   - Allen et al. (1969) one-layer reflectance/transmittance
 *   - Stern (1964) / Allen (1973) isotropic interface transmissivity (calctav)
 *   - Stokes (1862) N-layer pile recursion
 *
 * Validated at runtime against reference outputs computed with the `prosail`
 * v2.0.5 Python package (J. Gomez-Dans, UCL; GPLv3) — see src/data/validationFixtures.ts
 * and the in-app "Validation" section.
 *
 * SugarcaneRTM note: this is the "Leaf Optical Module" (module A of the
 * SugarcaneRTM-Hybrid architecture). The interface is swappable: leaf water
 * (Cw) and dry matter (Cm) are treated as independent parameters, which is the
 * PROSPECT-PRO-style parameterization; upgrading to full PROSPECT-PRO only
 * requires adding the carbon-based-constituent SAC spectrum to `kAll`.
 */
import { NR, KAB, KCAR, KANT, KBROWN, KW, KM } from "../data/prospectSpectra";

export interface ProspectParams {
  /** Mesophyll structure parameter N (dimensionless, typically 1-2.5) */
  N: number;
  /** Chlorophyll a+b content [µg cm⁻²] */
  Cab: number;
  /** Carotenoid content [µg cm⁻²] */
  Car: number;
  /** Brown (senescence) pigments [0-1 arbitrary units] */
  CBrown: number;
  /** Equivalent water thickness (EWT) [cm] */
  Cw: number;
  /** Leaf dry matter content (LMA) [g cm⁻²] */
  Cm: number;
  /** Anthocyanin content [µg cm⁻²] */
  ant?: number;
  /** Surface scattering integration angle [deg], default 40 per Feret et al. */
  alpha?: number;
}

export interface ProspectResult {
  /** Hemispherical leaf reflectance, 400-2500 nm @1 nm (2101 pts) */
  refl: Float64Array;
  /** Hemispherical leaf transmittance, same grid */
  tran: Float64Array;
}

const NW = 2101;
const GAMMA_E = 0.5772156649015329;

/**
 * Exponential integral E1(x) = ∫ₓ^∞ e^{-t}/t dt for x > 0.
 * Note: expi(-x) = -E1(x); PROSPECT uses tau = (1-k)e^{-k} + k²·E1(k).
 * Series expansion for x < 1; continued fraction (A&S 5.1.22, bottom-up
 * evaluation) for x ≥ 1. Relative accuracy ~1e-13.
 */
export function e1(x: number): number {
  if (x <= 0) return Infinity;
  if (x < 1) {
    // E1(x) = -gamma - ln(x) + sum_{k>=1} (-1)^(k+1) x^k / (k * k!)
    let term = x; // k=1 term
    let sum = term;
    for (let k = 2; k <= 60; k++) {
      term *= (-x * (k - 1)) / (k * k);
      sum += term;
      if (Math.abs(term) < Math.abs(sum) * 1e-16) break;
    }
    return -GAMMA_E - Math.log(x) + sum;
  }
  // Continued fraction: E1(x) = e^-x * 1/(x + 1/(1 + 1/(x + 2/(1 + 2/(x+...)))))
  // a_1 = 1; for k>=1: b_(2k-1+2)=... bottom-up with a_{2k}=k, b_{2k}=1, a_{2k+1}=k, b_{2k+1}=x
  const NITER = 90;
  let denom = 1e300; // start deep
  let val = 0;
  // build from the deepest level: value = b_N then recurse
  // levels: i = N..1 with b_i = (i odd ? x : 1), a_i = ceil((i-1)/2) for i>=2
  const b = (i: number) => (i % 2 === 1 ? x : 1);
  const a = (i: number) => Math.ceil((i - 1) / 2); // a_2 = 1, a_3 = 1, a_4 = 2, ...
  val = b(NITER);
  for (let i = NITER - 1; i >= 1; i--) {
    val = b(i) + a(i + 1) / val;
    if (val === 0) val = 1e-300;
    if (denom > 1e250) denom = val;
  }
  return (Math.exp(-x) * 1) / val;
}

// ---------------------------------------------------------------------------
// calctav: transmission of isotropic radiation across a dielectric interface
// Stern F. (1964), Appl. Opt. 3(1):111-113; Allen W.A. (1973), JOSA 63:664-666
// ---------------------------------------------------------------------------
export function calctav(alphaDeg: number, nr: number): number {
  const n2 = nr * nr;
  const npx = n2 + 1;
  const nm = n2 - 1;
  const a = ((nr + 1) * (nr + 1)) / 2;
  const k = (-(n2 - 1) * (n2 - 1)) / 4;
  const sa = Math.sin((alphaDeg * Math.PI) / 180);

  let b1: number;
  if (alphaDeg !== 90) {
    b1 = Math.sqrt((sa * sa - npx / 2) * (sa * sa - npx / 2) + k);
  } else {
    b1 = 0;
  }
  const b2 = sa * sa - npx / 2;
  const b = b1 - b2;
  const b3 = b ** 3;
  const a3 = a ** 3;
  const ts = (k ** 2) / (6 * b3) + k / b - b / 2 - ((k ** 2) / (6 * a3) + k / a - a / 2);

  const tp1 = (-2 * n2 * (b - a)) / npx ** 2;
  const tp2 = (-2 * n2 * npx * Math.log(b / a)) / nm ** 2;
  const tp3 = (n2 * (1 / b - 1 / a)) / 2;
  const tp4 =
    (16 * n2 ** 2 * (n2 ** 2 + 1) * Math.log((2 * npx * b - nm ** 2) / (2 * npx * a - nm ** 2))) /
    (npx ** 3 * nm ** 2);
  const tp5 = 16 * n2 ** 3 * (1 / (2 * npx * b - nm ** 2) - 1 / (2 * npx * a - nm ** 2)) / npx ** 3;
  const tp = tp1 + tp2 + tp3 + tp4 + tp5;

  return (ts + tp) / (2 * sa * sa);
}

// cached interface optics for the fixed SAC wavelength grid
const tavCache = new Map<number, { talf: Float64Array; ralf: Float64Array; t12: Float64Array; r12: Float64Array; t21: Float64Array; r21: Float64Array }>();

function interfaceOptics(alphaDeg: number) {
  let c = tavCache.get(alphaDeg);
  if (c) return c;
  const talf = new Float64Array(NW);
  const ralf = new Float64Array(NW);
  const t12 = new Float64Array(NW);
  const r12 = new Float64Array(NW);
  const t21 = new Float64Array(NW);
  const r21 = new Float64Array(NW);
  const t90Cache = new Float64Array(NW);
  for (let i = 0; i < NW; i++) {
    const n = NR[i];
    talf[i] = calctav(alphaDeg, n);
    ralf[i] = 1 - talf[i];
    t90Cache[i] = calctav(90, n);
    t12[i] = t90Cache[i];
    r12[i] = 1 - t12[i];
    t21[i] = t12[i] / (n * n);
    r21[i] = 1 - t21[i];
  }
  c = { talf, ralf, t12, r12, t21, r21 };
  tavCache.set(alphaDeg, c);
  return c;
}

// ---------------------------------------------------------------------------
// PROSPECT-D main routine
// ---------------------------------------------------------------------------
export function prospectD(p: ProspectParams): ProspectResult {
  const alpha = p.alpha ?? 40;
  const ant = p.ant ?? 0;
  const { talf, ralf, t12, r12, t21, r21 } = interfaceOptics(alpha);
  const N = p.N;

  const refl = new Float64Array(NW);
  const tran = new Float64Array(NW);

  for (let i = 0; i < NW; i++) {
    // total absorption coefficient of one layer
    const kall =
      (p.Cab * KAB[i] + p.Car * KCAR[i] + ant * KANT[i] + p.CBrown * KBROWN[i] +
        p.Cw * KW[i] + p.Cm * KM[i]) / N;

    // transmissivity of a single compact layer
    let tau: number;
    if (kall > 0) {
      const t1 = (1 - kall) * Math.exp(-kall);
      const t2 = kall * kall * e1(kall);
      tau = t1 + t2;
    } else {
      tau = 1;
    }
    if (tau < 0) tau = 0;
    if (tau > 1) tau = 1;

    // reflectivity / transmissivity of one layer (Allen et al. 1969)
    const denom0 = 1 - r21[i] * r21[i] * tau * tau;
    const Ta = (talf[i] * tau * t21[i]) / denom0;
    const Ra = ralf[i] + r21[i] * tau * Ta;
    const t = (t12[i] * tau * t21[i]) / denom0;
    const r = r12[i] + r21[i] * tau * t;

    // Stokes (1862): N-layer pile
    const D = Math.sqrt(
      Math.max(0, (1 + r + t) * (1 + r - t) * (1 - r + t) * (1 - r - t)),
    );
    let Rsub: number;
    let Tsub: number;
    if (r + t >= 1) {
      // zero-absorption case
      Tsub = t / (t + (1 - t) * (N - 1));
      Rsub = 1 - Tsub;
    } else {
      const rq = r * r;
      const tq = t * t;
      const a = (1 + rq - tq + D) / (2 * r);
      const b = (1 - rq + tq + D) / (2 * t);
      const bNm1 = Math.pow(b, N - 1);
      const bN2 = bNm1 * bNm1;
      const a2 = a * a;
      const denom = a2 * bN2 - 1;
      Rsub = (a * (bN2 - 1)) / denom;
      Tsub = (bNm1 * (a2 - 1)) / denom;
    }

    const denom = 1 - Rsub * r;
    tran[i] = (Ta * Tsub) / denom;
    refl[i] = Ra + (Ta * Rsub * t) / denom;
  }

  return { refl, tran };
}

/** Convenience: full parameter set with sugarcane defaults. */
export const SUGARCANE_LEAF_DEFAULTS: Required<Pick<ProspectParams, "N" | "Cab" | "Car" | "CBrown" | "Cw" | "Cm">> & { ant: number } = {
  N: 1.8,
  Cab: 45,
  Car: 9,
  CBrown: 0.05,
  Cw: 0.012,
  Cm: 0.008,
  ant: 0,
};
