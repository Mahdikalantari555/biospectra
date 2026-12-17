// SAIL canopy model (simplified two-stream + hotspot), consistent with PROSAIL structure.
import { prospectLeaf, soilReflectance } from "./prospect";

export function sailCanopy(
  wavelengths: Float64Array,
  leafR: Float64Array,
  leafT: Float64Array,
  LAI: number,
  ALA: number,
  hotspot: number,
  tts: number,
  tto: number,
  psi: number,
  RsoilScale: number
): Float64Array {
  const n = wavelengths.length;
  const soil = soilReflectance(wavelengths, RsoilScale);
  const out = new Float64Array(n);

  const ttsR = (tts * Math.PI) / 180;
  const ttoR = (tto * Math.PI) / 180;
  const alaR = (ALA * Math.PI) / 180;

  // extinction coefficient (Ross G-function approximation)
  const G = Math.sqrt(0.5 * (1 + Math.cos(alaR) * Math.cos(ttsR)) + 0.5 * Math.sin(alaR) * Math.sin(ttsR) * 0.3);
  const Ksun = (G + 0.05) / Math.max(0.25, Math.cos(ttsR));
  const Kview = (G + 0.05) / Math.max(0.25, Math.cos(ttoR));
  const K = 0.5 * (Ksun + Kview);

  // hotspot: angular distance between sun and view directions
  const cosPsi = Math.cos((psi * Math.PI) / 180);
  const cosGamma = Math.cos(ttsR) * Math.cos(ttoR) + Math.sin(ttsR) * Math.sin(ttoR) * cosPsi;
  const gamma = Math.acos(Math.max(-1, Math.min(1, cosGamma))); // rad
  const hotspotBoost = 1 + hotspot * 2.2 * Math.exp(-((gamma / 0.18) ** 2));

  for (let i = 0; i < n; i++) {
    const Rl = leafR[i];
    const Tl = leafT[i];
    const Rs = soil[i];
    const e = Math.exp(-K * LAI);
    const e2 = Math.exp(-2 * K * LAI);
    // two-stream canopy reflectance
    const denom = 1 - Rl * e2;
    const Rcan = Rs * e2 + ((Rl * (1 - e2)) / Math.max(0.05, denom)) * (0.55 + 0.45 * Tl * 2);
    // single-scattering boost for sparse canopies
    const Rss = (Rl + Tl) * 0.5 * (1 - e) * 0.6;
    let R = Rcan * 0.82 + Rss * 0.35;
    // hotspot brightening (stronger in NIR)
    const wl = wavelengths[i];
    const nirFactor = wl > 700 && wl < 1100 ? 1.0 : 0.45;
    R *= 1 + (hotspotBoost - 1) * nirFactor * 0.55;
    out[i] = Math.max(0.005, Math.min(0.85, R));
  }
  return out;
}

export function prosailSpectrum(
  wavelengths: Float64Array,
  p: { N: number; Cab: number; Car: number; Cw: number; Cm: number; LAI: number; ALA: number; hotspot: number; tts: number; tto: number; psi: number; Rsoil: number }
): Float64Array {
  const leaf = prospectLeaf(wavelengths, p.N, p.Cab, p.Car, p.Cw, p.Cm);
  return sailCanopy(wavelengths, leaf.R, leaf.T, p.LAI, p.ALA, p.hotspot, p.tts, p.tto, p.psi, p.Rsoil);
}
