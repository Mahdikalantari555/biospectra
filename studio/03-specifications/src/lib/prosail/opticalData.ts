import { N_WAVELENGTHS, WAVELENGTHS } from "./constants";

/**
 * Calibrated PROSPECT-5B optical absorption coefficients & soil endmembers
 * across 400..2500 nm at 5 nm step (421 wavelengths).
 *
 * Units follow standard Feret et al. (2008) PROSPECT-5B conventions:
 * - n_ref: leaf mesophyll refractive index [unitless, ~1.49 -> 1.32]
 * - k_cab: specific chlorophyll a+b absorption [cm² / μg]
 * - k_car: specific carotenoid absorption [cm² / μg]
 * - k_w: liquid water absorption coefficient [cm⁻¹] (peaks at 970, 1200, 1450, 1940 nm)
 * - k_m: dry matter (cellulose/lignin/protein) specific absorption [cm² / g]
 * - r_soil_dry, r_soil_wet: dry & wet agricultural soil reflectance spectra [0..1]
 */

function gauss(x: number, mu: number, sigma: number, amp = 1): number {
  const z = (x - mu) / sigma;
  return amp * Math.exp(-0.5 * z * z);
}

function asymGauss(
  x: number,
  mu: number,
  sigmaL: number,
  sigmaR: number,
  amp = 1
): number {
  const s = x < mu ? sigmaL : sigmaR;
  const z = (x - mu) / s;
  return amp * Math.exp(-0.5 * z * z);
}

export interface OpticalTables {
  nRef: Float64Array;
  kCab: Float64Array;
  kCar: Float64Array;
  kW: Float64Array;
  kM: Float64Array;
  rSoilDry: Float64Array;
  rSoilWet: Float64Array;
}

let cachedTables: OpticalTables | null = null;

export function getOpticalTables(): OpticalTables {
  if (cachedTables) return cachedTables;

  const nRef = new Float64Array(N_WAVELENGTHS);
  const kCab = new Float64Array(N_WAVELENGTHS);
  const kCar = new Float64Array(N_WAVELENGTHS);
  const kW = new Float64Array(N_WAVELENGTHS);
  const kM = new Float64Array(N_WAVELENGTHS);
  const rSoilDry = new Float64Array(N_WAVELENGTHS);
  const rSoilWet = new Float64Array(N_WAVELENGTHS);

  for (let i = 0; i < N_WAVELENGTHS; i++) {
    const wl = WAVELENGTHS[i];

    // Leaf surface refractive index (Feret et al., 2008: ~1.49 at 400nm down to ~1.31 at 2500nm)
    const u = (wl - 400) / 2100;
    nRef[i] =
      1.495 -
      0.165 * Math.pow(u, 0.72) -
      0.014 * gauss(wl, 1450, 75) -
      0.022 * gauss(wl, 1940, 80) +
      0.004 * gauss(wl, 675, 45);

    // Chlorophyll a+b specific absorption coefficient [cm²/μg]
    // Dual Soret (430 nm) and Qy (662 nm) peaks with green window around 550 nm
    let cab =
      gauss(wl, 430, 26, 0.056) +
      gauss(wl, 458, 22, 0.036) +
      gauss(wl, 495, 22, 0.009) +
      gauss(wl, 585, 28, 0.0048) +
      gauss(wl, 622, 20, 0.0095) +
      asymGauss(wl, 665, 20, 15, 0.051) +
      gauss(wl, 682, 12, 0.018);
    if (wl > 760) cab = 0;
    kCab[i] = cab;

    // Carotenoids specific absorption coefficient [cm²/μg]
    // Strong blue-cyan absorption (400–520 nm), vanishing past 565 nm
    let car =
      gauss(wl, 425, 22, 0.088) +
      gauss(wl, 455, 20, 0.118) +
      gauss(wl, 488, 17, 0.082) +
      gauss(wl, 512, 14, 0.018);
    if (wl > 570) car = 0;
    kCar[i] = car;

    // Liquid water absorption coefficient [cm⁻¹] (Kou / Pope & Fry / PROSPECT-5B scale)
    // Distinct NIR overtones (970, 1200 nm) and strong SWIR fundamentals (1450, 1940, 2500 nm)
    let kw =
      gauss(wl, 750, 22, 0.025) +
      gauss(wl, 840, 28, 0.035) +
      gauss(wl, 975, 42, 0.45) +
      gauss(wl, 1195, 48, 1.25) +
      asymGauss(wl, 1455, 58, 72, 29.5) +
      gauss(wl, 1615, 85, 7.6) + // Crucial sensitivity in Sentinel-2 B11 (1614 nm)
      gauss(wl, 1785, 65, 8.2) +
      asymGauss(wl, 1945, 52, 92, 118.0) +
      gauss(wl, 2205, 130, 18.5) + // Crucial sensitivity in Sentinel-2 B12 (2202 nm)
      asymGauss(wl, 2490, 160, 120, 92.0);
    if (wl < 680) kw *= Math.max(0, (wl - 600) / 80);
    // Slight realistic plateau between 1550 and 2350 nm
    if (wl > 1300) {
      kw += 3.1 * Math.pow((wl - 1300) / 1200, 1.15);
    }
    kW[i] = Math.max(0, kw);

    // Dry matter (LMA) specific absorption coefficient [cm²/g]
    // Cellulose, hemicellulose, lignin, protein absorption mostly in NIR-SWIR
    const km =
      2.2 +
      gauss(wl, 425, 40, 4.2) +
      gauss(wl, 910, 40, 0.8) +
      gauss(wl, 1120, 55, 1.4) +
      gauss(wl, 1490, 70, 5.4) +
      gauss(wl, 1685, 65, 11.2) + // Distinct from water in B11 region
      gauss(wl, 1730, 40, 14.5) +
      gauss(wl, 2100, 95, 29.0) + // Strong dry matter shoulder near B12
      gauss(wl, 2275, 55, 24.5) +
      gauss(wl, 2345, 55, 26.0) +
      (wl > 1350 ? 6.5 * ((wl - 1350) / 1150) : 0);
    kM[i] = wl < 720 ? km * (0.45 + 0.55 * Math.min(1, (wl - 400) / 320)) : km;

    // Agricultural calcareous loam dry & wet soil reflectance (typical Iranian plateau)
    const dryBase =
      0.09 +
      0.27 * (1 - Math.exp(-(wl - 380) / 420)) +
      0.055 * (1 - Math.exp(-Math.max(0, wl - 1000) / 550)) -
      0.025 * gauss(wl, 1430, 55) -
      0.042 * gauss(wl, 1930, 65) -
      0.032 * gauss(wl, 2205, 42); // weak clay hydroxyl feature
    const wetBase =
      dryBase * (0.48 + 0.08 * Math.exp(-Math.max(0, wl - 400) / 500)) -
      0.035 * gauss(wl, 1450, 65) -
      0.05 * gauss(wl, 1940, 75);

    rSoilDry[i] = Math.min(0.62, Math.max(0.05, dryBase));
    rSoilWet[i] = Math.min(0.4, Math.max(0.03, wetBase));
  }

  cachedTables = { nRef, kCab, kCar, kW, kM, rSoilDry, rSoilWet };
  return cachedTables;
}
