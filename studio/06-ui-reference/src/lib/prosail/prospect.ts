// PROSPECT leaf model (PROSPECT-5 inspired, simplified but physically consistent)
// Returns leaf reflectance R and transmittance T over wavelength grid.

export function absorptionSpectra(wl: number): { chl: number; car: number; water: number; dry: number } {
  const g = (c: number, w: number) => Math.exp(-(((wl - c) / w) ** 2));
  const chl = 0.85 * g(430, 32) + 1.15 * g(680, 26) + 0.12 * g(550, 90) + 0.05 * g(490, 60);
  const car = 0.75 * g(470, 42) + 0.25 * g(510, 30);
  const water =
    0.45 * g(970, 32) +
    0.75 * g(1200, 65) +
    2.4 * g(1450, 85) +
    3.4 * g(1950, 110) +
    0.5 * g(2500, 220) +
    0.15 * g(760, 40);
  const dry =
    0.04 +
    0.10 * g(2100, 320) +
    0.14 * g(2300, 210) +
    0.06 * g(1700, 260) +
    0.015 * ((wl - 400) / 2100);
  return { chl, car, water, dry };
}

function scattering(wl: number): { rs: number; ts: number } {
  // NIR plateau with visible drop and SWIR decline
  const vis = 1 / (1 + Math.exp(-(wl - 690) / 28)); // 0 in blue, 1 in NIR
  const swirDecline = Math.exp(-Math.max(0, wl - 1250) / 900);
  const rs = 0.06 + 0.44 * vis * (0.55 + 0.45 * swirDecline);
  const ts = 0.05 + 0.40 * vis * (0.5 + 0.5 * swirDecline);
  return { rs, ts };
}

export interface LeafRT {
  R: Float64Array;
  T: Float64Array;
}

export function prospectLeaf(
  wavelengths: Float64Array,
  N: number,
  Cab: number,
  Car: number,
  Cw: number,
  Cm: number
): LeafRT {
  const n = wavelengths.length;
  const R = new Float64Array(n);
  const T = new Float64Array(n);
  // scaling: concentrations normalized to typical values
  const kCab = Cab / 40;
  const kCar = Car / 8;
  const kCw = Cw / 0.02;
  const kCm = Cm / 0.008;
  const nFactor = 0.55 + 0.45 * (N / 2.2); // N increases scattering

  for (let i = 0; i < n; i++) {
    const wl = wavelengths[i];
    const a = absorptionSpectra(wl);
    const aTot =
      0.55 * kCab * a.chl + 0.22 * kCar * a.car + 0.38 * kCw * a.water + 0.30 * kCm * a.dry + 0.03;
    const { rs, ts } = scattering(wl);
    // optical depth per layer stack; N layers => more scattering, less transmission
    const tau = (aTot * 0.9) / Math.max(0.4, N * 0.7);
    const att = Math.exp(-tau);
    // plate reflectance grows with N (multiple scattering)
    const rPlate = Math.min(0.92, rs * nFactor * (1 - att * 0.35) + 0.008);
    const tPlate = Math.min(0.92, ts * att * (1.15 - 0.12 * N));
    R[i] = Math.max(0.002, Math.min(0.95, rPlate));
    T[i] = Math.max(0.002, Math.min(0.95, tPlate));
  }
  return { R, T };
}

export function soilReflectance(wavelengths: Float64Array, scale: number): Float64Array {
  const n = wavelengths.length;
  const out = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const wl = wavelengths[i];
    // typical bright soil: dark in blue, rising to NIR, moderate SWIR
    const base = 0.10 + 0.00014 * (wl - 400) + 0.06 * Math.exp(-(((wl - 900) / 500) ** 2));
    const swirDip = wl > 1300 ? -0.04 * Math.exp(-(((wl - 1450) / 200) ** 2)) : 0;
    out[i] = Math.max(0.03, Math.min(0.6, (base + swirDip) * scale));
  }
  return out;
}
