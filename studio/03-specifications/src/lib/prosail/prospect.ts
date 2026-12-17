import { N_WAVELENGTHS } from "./constants";
import { getOpticalTables } from "./opticalData";

/**
 * Stern's transmission coefficient (tav) for an isotropic diffuse radiation beam
 * incident at angle `alphaDeg` on a flat dielectric interface of refractive index `nr`.
 */
function calctav(alphaDeg: number, nr: number): number {
  const rd = Math.PI / 180;
  const n2 = nr * nr;
  const np = n2 + 1;
  const nm = n2 - 1;
  const a = ((nr + 1) * (nr + 1)) / 2;
  const k = -((n2 - 1) * (n2 - 1)) / 4;
  const sa = Math.sin(alphaDeg * rd);

  let b1 = 0;
  if (alphaDeg !== 90) {
    b1 = Math.sqrt((sa * sa - np / 2) * (sa * sa - np / 2) + k);
  }
  const b2 = sa * sa - np / 2;
  const b = b1 - b2;
  const b3 = b * b * b;
  const a3 = a * a * a;
  const ts =
    (k * k) / (6 * b3) +
    k / b -
    b / 2 -
    ((k * k) / (6 * a3) + k / a - a / 2);

  const tp1 = -2 * n2 * (b - a) / (np * np);
  const tp2 = (-2 * n2 * np * Math.log(b / a)) / (nm * nm);
  const tp3 = n2 * (1 / b - 1 / a) / 2;
  const tp4 =
    ((16 * n2 * n2 * (n2 * n2 + 1)) *
      Math.log((2 * np * b - nm * nm) / (2 * np * a - nm * nm))) /
    (Math.pow(np, 3) * nm * nm);
  const tp5 =
    (16 * n2 * n2 * n2 * (1 / (2 * np * b - nm * nm) - 1 / (2 * np * a - nm * nm))) /
    Math.pow(np, 3);
  const tp = tp1 + tp2 + tp3 + tp4 + tp5;

  return (ts + tp) / (2 * sa * sa);
}

/**
 * Exponential integral E1(x) = ∫_x^∞ exp(-t)/t dt for x > 0.
 * Uses Abramowitz & Stegun 5.1.53 (0 < x <= 1) and 5.1.56 (x > 1), max err < 2e-7.
 */
function expintE1(x: number): number {
  if (x <= 1e-12) return 27.0;
  if (x > 50) return 0.0;
  if (x <= 1.0) {
    const a0 = -0.57721566;
    const a1 = 0.99999193;
    const a2 = -0.24991055;
    const a3 = 0.05519968;
    const a4 = -0.00976004;
    const a5 = 0.00107857;
    return (
      -Math.log(x) +
      a0 +
      x * (a1 + x * (a2 + x * (a3 + x * (a4 + x * a5))))
    );
  }
  const a1 = 8.5733287401;
  const a2 = 18.059016973;
  const a3 = 8.6347608925;
  const a4 = 0.2677737343;
  const b1 = 9.5733223454;
  const b2 = 25.6329561486;
  const b3 = 21.0996530827;
  const b4 = 3.9584969228;
  const num = x * (x * (x * (x + a1) + a2) + a3) + a4;
  const den = x * (x * (x * (x + b1) + b2) + b3) + b4;
  return (Math.exp(-x) / x) * (num / den);
}

// Precompute tav(40, n) and tav(90, n) once for blazing speed
let cachedTav40: Float64Array | null = null;
let cachedTav90: Float64Array | null = null;

function getTavArrays(): { t40: Float64Array; t90: Float64Array } {
  if (cachedTav40 && cachedTav90) {
    return { t40: cachedTav40, t90: cachedTav90 };
  }
  const { nRef } = getOpticalTables();
  const t40 = new Float64Array(N_WAVELENGTHS);
  const t90 = new Float64Array(N_WAVELENGTHS);
  for (let i = 0; i < N_WAVELENGTHS; i++) {
    t40[i] = calctav(40, nRef[i]);
    t90[i] = calctav(90, nRef[i]);
  }
  cachedTav40 = t40;
  cachedTav90 = t90;
  return { t40, t90 };
}

export interface LeafOptics {
  rho: Float64Array; // Leaf reflectance [0..1]
  tau: Float64Array; // Leaf transmittance [0..1]
}

/**
 * PROSPECT-5B leaf optical model.
 * Computes leaf hemispherical reflectance (rho) and transmittance (tau)
 * across 400..2500 nm given leaf structure (N), pigments (Cab, Car),
 * equivalent water thickness (Cw [cm]), and dry matter content (Cm [g/cm²]).
 */
export function runProspect5B(
  N: number,
  Cab: number,
  Car: number,
  Cw: number,
  Cm: number,
  outRho?: Float64Array,
  outTau?: Float64Array
): LeafOptics {
  const { nRef, kCab, kCar, kW, kM } = getOpticalTables();
  const { t40, t90 } = getTavArrays();

  const rho = outRho ?? new Float64Array(N_WAVELENGTHS);
  const tau = outTau ?? new Float64Array(N_WAVELENGTHS);

  const nSafe = Math.max(1.0, Math.min(4.0, N));
  const cabSafe = Math.max(0, Cab);
  const carSafe = Math.max(0, Car);
  const cwSafe = Math.max(0, Cw);
  const cmSafe = Math.max(0, Cm);

  for (let i = 0; i < N_WAVELENGTHS; i++) {
    const k = (cabSafe * kCab[i] + carSafe * kCar[i] + cwSafe * kW[i] + cmSafe * kM[i]) / nSafe;

    let trans = 1.0;
    if (k > 0) {
      if (k > 40) {
        trans = 0.0;
      } else {
        trans = (1 - k) * Math.exp(-k) + k * k * expintE1(k);
        if (trans < 0) trans = 0;
        if (trans > 1) trans = 1;
      }
    }

    const nr = nRef[i];
    const tAlfa = t40[i];
    const t90i = t90[i];
    const rAlfa = 1 - tAlfa;
    const t12 = t90i;
    const r12 = 1 - t12;
    const t21 = t12 / (nr * nr);
    const r21 = 1 - t21;

    // Top surface reflectance/transmittance (incidence 40 deg)
    const denom = 1 - r21 * r21 * trans * trans;
    const Ta = (tAlfa * trans * t21) / denom;
    const Ra = rAlfa + (tAlfa * r21 * trans * trans * t21) / denom;

    // Internal isotropic layers (incidence 90 deg)
    const t = (t12 * trans * t21) / denom;
    const r = r12 + (t12 * r21 * trans * trans * t21) / denom;

    if (r + t >= 1.0) {
      // Conservative limit (no absorption)
      const inv = 1 / (1 + (nSafe - 1) * (r / Math.max(1 - r, 1e-12)));
      const Rb = (nSafe - 1) * r / (Math.max(1 - r, 1e-12) + (nSafe - 1) * r);
      const Tb = Math.max(0, inv);
      const d = 1 - Rb * r;
      rho[i] = Math.min(0.99, Math.max(0, Ra + (Ta * Rb * Ta) / Math.max(d, 1e-12)));
      tau[i] = Math.min(0.99, Math.max(0, (Ta * Tb) / Math.max(d, 1e-12)));
      continue;
    }

    const D = Math.sqrt(Math.max(0, (1 + r + t) * (1 + r - t) * (1 - r + t) * (1 - r - t)));
    if (D < 1e-12) {
      rho[i] = Ra;
      tau[i] = Ta;
      continue;
    }

    const rq = r * r;
    const tq = t * t;
    const a = (1 + rq - tq + D) / Math.max(2 * r, 1e-12);
    const b = (1 - rq + tq + D) / Math.max(2 * t, 1e-12);

    const bNm1 = Math.pow(b, nSafe - 1);
    const bN2 = bNm1 * bNm1;
    const a2 = a * a;
    const denom2 = a2 * bN2 - 1;

    const Rsub = (a * (bN2 - 1)) / Math.max(denom2, 1e-15);
    const Tsub = (bNm1 * (a2 - 1)) / Math.max(denom2, 1e-15);

    // Combine top layer with N-1 sublayers (Stokes equations)
    const j = r + t >= 1 ? 1 : 0;
    if (j === 1) {
      rho[i] = Ra;
      tau[i] = Ta;
    } else {
      const denomFinal = 1 - Rsub * r;
      rho[i] = Math.min(0.995, Math.max(0, Ra + (Ta * Rsub * Ta) / Math.max(denomFinal, 1e-15)));
      tau[i] = Math.min(0.995, Math.max(0, (Ta * Tsub) / Math.max(denomFinal, 1e-15)));
    }
  }

  return { rho, tau };
}
