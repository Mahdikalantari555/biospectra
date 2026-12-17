// ─────────────────────────────────────────────────────────────────────────────
// PROSAIL radiative transfer engine (TypeScript port)
// Faithful port of PROSPECT-D (Feret et al. 2008; Jacquemoud et al. 2009)
// coupled with the Four-stream SAILh model (Verhoef et al. 2007).
// Mirrors the reference Python `prosail` package (run_prosail / run_prospect).
// All computations are wavelength-independent, so arbitrary wavelengths are
// supported by interpolating the constituent absorption spectra.
// ─────────────────────────────────────────────────────────────────────────────
import { NR, KAB, KCAR, KANT, KBROWN, KW, KM, RSOIL1, RSOIL2, WL_MIN, WL_STEP, WL_N } from "./spectra-data";

export interface ProsailParams {
  N: number; // leaf mesophyll structure (layers)
  Cab: number; // chlorophyll a+b (µg/cm²)
  Car: number; // carotenoids (µg/cm²)
  Cbrown: number; // brown pigments (µg/cm²)
  Cw: number; // equivalent water thickness (g/cm²)
  Cm: number; // dry matter (g/cm²)
  Ant: number; // anthocyanins (µg/cm²)
  LAI: number; // leaf area index (m²/m²)
  lidfa: number; // mean leaf inclination angle (°), Campbell LIDF
  hspot: number; // hotspot parameter
  tts: number; // solar zenith angle (°)
  tto: number; // view zenith angle (°)
  psi: number; // relative azimuth angle (°)
  rsoil: number; // soil brightness scalar
  psoil: number; // soil moisture scalar (1 = dry)
}

export const PARAM_DEFS: Record<
  keyof ProsailParams,
  { label: string; unit: string; min: number; max: number; step: number; def: number; desc: string }
> = {
  N: { label: "N", unit: "layers", min: 1.0, max: 3.0, step: 0.05, def: 1.5, desc: "Leaf mesophyll structure" },
  Cab: { label: "Cab", unit: "µg/cm²", min: 0, max: 100, step: 1, def: 40, desc: "Chlorophyll a+b" },
  Car: { label: "Car", unit: "µg/cm²", min: 0, max: 30, step: 0.5, def: 8, desc: "Carotenoids" },
  Cbrown: { label: "Cbrown", unit: "µg/cm²", min: 0, max: 1, step: 0.02, def: 0, desc: "Brown (senescent) pigments" },
  Cw: { label: "Cw", unit: "g/cm²", min: 0, max: 0.5, step: 0.005, def: 0.02, desc: "Equivalent water thickness" },
  Cm: { label: "Cm", unit: "g/cm²", min: 0, max: 0.2, step: 0.002, def: 0.01, desc: "Dry matter content" },
  Ant: { label: "Ant", unit: "µg/cm²", min: 0, max: 10, step: 0.2, def: 0, desc: "Anthocyanins" },
  LAI: { label: "LAI", unit: "m²/m²", min: 0, max: 8, step: 0.1, def: 3.0, desc: "Leaf area index" },
  lidfa: { label: "lidfa", unit: "°", min: 10, max: 80, step: 1, def: 60, desc: "Mean leaf angle (Campbell)" },
  hspot: { label: "hspot", unit: "—", min: 0, max: 1, step: 0.05, def: 0.1, desc: "Hotspot parameter" },
  tts: { label: "tts", unit: "°", min: 0, max: 75, step: 1, def: 30, desc: "Solar zenith angle" },
  tto: { label: "tto", unit: "°", min: 0, max: 60, step: 1, def: 0, desc: "View zenith angle" },
  psi: { label: "psi", unit: "°", min: 0, max: 180, step: 1, def: 0, desc: "Relative azimuth" },
  rsoil: { label: "rsoil", unit: "—", min: 0, max: 1.5, step: 0.05, def: 0.5, desc: "Soil brightness" },
  psoil: { label: "psoil", unit: "—", min: 0, max: 1, step: 0.05, def: 0.5, desc: "Soil moisture (1=dry)" },
};

export const DEFAULT_PARAMS: ProsailParams = {
  N: 1.5, Cab: 40, Car: 8, Cbrown: 0, Cw: 0.02, Cm: 0.01, Ant: 0,
  LAI: 3.0, lidfa: 60, hspot: 0.1, tts: 30, tto: 0, psi: 0, rsoil: 0.5, psoil: 0.5,
};

export const PRESETS: Record<string, { label: string; params: Partial<ProsailParams> }> = {
  wheat: { label: "Healthy wheat", params: { Cab: 55, Car: 10, Cw: 0.025, Cm: 0.012, LAI: 4.5, lidfa: 55, N: 1.6 } },
  maize: { label: "Maize (mid-season)", params: { Cab: 45, Car: 9, Cw: 0.03, Cm: 0.014, LAI: 3.5, lidfa: 65, N: 1.8 } },
  stressed: { label: "Water-stressed", params: { Cab: 28, Car: 7, Cw: 0.008, Cm: 0.016, LAI: 1.8, lidfa: 70, N: 1.4 } },
  senescent: { label: "Senescent", params: { Cab: 8, Car: 4, Cbrown: 0.35, Cw: 0.006, Cm: 0.02, LAI: 1.2, lidfa: 60, N: 1.3 } },
  forest: { label: "Broadleaf forest", params: { Cab: 35, Car: 8, Cw: 0.02, Cm: 0.025, LAI: 5.5, lidfa: 45, N: 2.0 } },
  sparse: { label: "Sparse / bare soil", params: { Cab: 20, Car: 5, Cw: 0.01, Cm: 0.01, LAI: 0.4, lidfa: 60, N: 1.5, rsoil: 0.8 } },
};

export const FULL_WAVELENGTHS: number[] = Array.from({ length: WL_N }, (_, i) => WL_MIN + i * WL_STEP);

// ── Sentinel-2 MSI bands (L2A-like) ──────────────────────────────────────────
export interface S2Band { name: string; center: number; fwhm: number; res: number }
export const S2_BANDS: S2Band[] = [
  { name: "B02", center: 490, fwhm: 65, res: 10 },
  { name: "B03", center: 560, fwhm: 35, res: 10 },
  { name: "B04", center: 665, fwhm: 30, res: 10 },
  { name: "B05", center: 705, fwhm: 15, res: 20 },
  { name: "B06", center: 740, fwhm: 15, res: 20 },
  { name: "B07", center: 783, fwhm: 20, res: 20 },
  { name: "B08", center: 842, fwhm: 115, res: 10 },
  { name: "B8A", center: 865, fwhm: 20, res: 20 },
  { name: "B09", center: 945, fwhm: 20, res: 60 },
  { name: "B11", center: 1610, fwhm: 90, res: 20 },
  { name: "B12", center: 2190, fwhm: 180, res: 20 },
];

// ── Exponential integral E1(x) (Numerical Recipes expint, n=1) ──────────────
function expint1(x: number): number {
  const MAXIT = 100, EPS = 3e-7, FPMIN = 1e-30;
  if (x <= 0) return Infinity;
  let ans: number;
  if (x < 1) {
    // E1(x) = -γ - ln(x) - Σ_{k≥1} (-x)^k / (k·k!)
    const GAMMA = 0.5772156649015329;
    let sum = 0;
    let term = -x; // k = 1
    sum += term;
    for (let k = 2; k <= MAXIT; k++) {
      term *= (-x * (k - 1)) / (k * k);
      sum += term;
      if (Math.abs(term) < 1e-14) break;
    }
    ans = -GAMMA - Math.log(x) - sum;
  } else {
    let b = x + 1; let c = 1 / FPMIN; let d = 1 / b; let h = d;
    for (let i = 1; i <= MAXIT; i++) {
      const a = -i * i;
      b += 2;
      d = 1 / (a * d + b);
      c = b + a / c;
      const del = c * d;
      h *= del;
      if (Math.abs(del - 1) < EPS) break;
    }
    ans = h * Math.exp(-x);
  }
  return ans;
}

// ── PROSPECT-D ────────────────────────────────────────────────────────────────
function calctav(alphaDeg: number, nr: number): number {
  const n2 = nr * nr;
  const npx = n2 + 1;
  const nm = n2 - 1;
  const a = ((nr + 1) * (nr + 1)) / 2;
  const k = (-(n2 - 1) * (n2 - 1)) / 4;
  const sa = Math.sin((alphaDeg * Math.PI) / 180);
  let b1: number;
  if (alphaDeg !== 90) b1 = Math.sqrt((sa * sa - npx / 2) * (sa * sa - npx / 2) + k);
  else b1 = 0;
  const b2 = sa * sa - npx / 2;
  const b = b1 - b2;
  const b3 = b * b * b;
  const a3 = a * a * a;
  const ts = (k * k) / (6 * b3) + k / b - b / 2 - ((k * k) / (6 * a3) + k / a - a / 2);
  const tp1 = (-2 * n2 * (b - a)) / (npx * npx);
  const tp2 = (-2 * n2 * npx * Math.log(b / a)) / (nm * nm);
  const tp3 = (n2 * (1 / b - 1 / a)) / 2;
  const tp4 = (16 * n2 * n2 * (n2 * n2 + 1) * Math.log((2 * npx * b - nm * nm) / (2 * npx * a - nm * nm))) / (npx * npx * npx * nm * nm);
  const tp5 = (16 * n2 * n2 * n2 * (1 / (2 * npx * b - nm * nm) - 1 / (2 * npx * a - nm * nm))) / (npx * npx * npx);
  const tp = tp1 + tp2 + tp3 + tp4 + tp5;
  return (ts + tp) / (2 * sa * sa);
}

function reflTransOneLayer(alpha: number, nr: number, tau: number) {
  const talf = calctav(alpha, nr);
  const ralf = 1 - talf;
  const t12 = calctav(90, nr);
  const r12 = 1 - t12;
  const t21 = t12 / (nr * nr);
  const r21 = 1 - t21;
  const denom = 1 - r21 * r21 * tau * tau;
  const Ta = (talf * tau * t21) / denom;
  const Ra = ralf + r21 * tau * Ta;
  const t = (t12 * tau * t21) / denom;
  const r = r12 + r21 * tau * t;
  return { r, t, Ra, Ta };
}

/** Interpolate a 211-point library spectrum to arbitrary wavelengths. */
function interpSpec(lib: number[], wl: number): number {
  const pos = (wl - WL_MIN) / WL_STEP;
  if (pos <= 0) return lib[0];
  if (pos >= WL_N - 1) return lib[WL_N - 1];
  const i = Math.floor(pos);
  const f = pos - i;
  return lib[i] * (1 - f) + lib[i + 1] * f;
}

export interface LeafRT { R: Float64Array; T: Float64Array }

/** PROSPECT-D leaf reflectance & transmittance at given wavelengths. */
export function prospectLeaf(p: ProsailParams, wavelengths: number[]): LeafRT {
  const n = wavelengths.length;
  const R = new Float64Array(n);
  const T = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const wl = wavelengths[i];
    const nr = interpSpec(NR, wl);
    const kall =
      (p.Cab * interpSpec(KAB, wl) + p.Car * interpSpec(KCAR, wl) + p.Ant * interpSpec(KANT, wl) +
        p.Cbrown * interpSpec(KBROWN, wl) + p.Cw * interpSpec(KW, wl) + p.Cm * interpSpec(KM, wl)) / p.N;
    let tau: number;
    if (kall > 0) {
      const t1 = (1 - kall) * Math.exp(-kall);
      const t2 = kall * kall * expint1(kall); // -expi(-k) = E1(k)
      tau = t1 + t2;
    } else tau = 1;
    const { r, t, Ra, Ta } = reflTransOneLayer(40, nr, tau);
    const D = Math.sqrt(Math.max(0, (1 + r + t) * (1 + r - t) * (1 - r + t) * (1 - r - t)));
    const rq = r * r, tq = t * t;
    const a = (1 + rq - tq + D) / (2 * r);
    const b = (1 - rq + tq + D) / (2 * t);
    const bNm1 = Math.pow(b, p.N - 1);
    const bN2 = bNm1 * bNm1;
    const a2 = a * a;
    const denom = a2 * bN2 - 1;
    let Rsub = (a * (bN2 - 1)) / denom;
    let Tsub = (bNm1 * (a2 - 1)) / denom;
    if (r + t >= 1) {
      Tsub = t / (t + (1 - t) * (p.N - 1));
      Rsub = 1 - Tsub;
    }
    const den2 = 1 - Rsub * r;
    T[i] = (Ta * Tsub) / den2;
    R[i] = Ra + (Ta * Rsub * t) / den2;
  }
  return { R, T };
}

// ── Four-stream SAILh ─────────────────────────────────────────────────────────
function volscatt(tts: number, tto: number, psi: number, ttl: number) {
  const cts = Math.cos((tts * Math.PI) / 180);
  const cto = Math.cos((tto * Math.PI) / 180);
  const sts = Math.sin((tts * Math.PI) / 180);
  const sto = Math.sin((tto * Math.PI) / 180);
  const cospsi = Math.cos((psi * Math.PI) / 180);
  const psir = (psi * Math.PI) / 180;
  const cttl = Math.cos((ttl * Math.PI) / 180);
  const sttl = Math.sin((ttl * Math.PI) / 180);
  const cs = cttl * cts, co = cttl * cto, ss = sttl * sts, so = sttl * sto;
  let cosbts = 5;
  if (Math.abs(ss) > 1e-6) cosbts = -cs / ss;
  let cosbto = 5;
  if (Math.abs(so) > 1e-6) cosbto = -co / so;
  let bts: number, ds: number;
  if (Math.abs(cosbts) < 1) { bts = Math.acos(cosbts); ds = ss; }
  else { bts = Math.PI; ds = cs; }
  const chi_s = (2 / Math.PI) * ((bts - Math.PI * 0.5) * cs + Math.sin(bts) * ss);
  let bto: number, do_: number;
  if (Math.abs(cosbto) < 1) { bto = Math.acos(cosbto); do_ = so; }
  else if (tto < 90) { bto = Math.PI; do_ = co; }
  else { bto = 0; do_ = -co; }
  const chi_o = (2 / Math.PI) * ((bto - Math.PI * 0.5) * co + Math.sin(bto) * so);
  const btran1 = Math.abs(bts - bto);
  const btran2 = Math.PI - Math.abs(bts + bto - Math.PI);
  let bt1: number, bt2: number, bt3: number;
  if (psir <= btran1) { bt1 = psir; bt2 = btran1; bt3 = btran2; }
  else if (psir <= btran2) { bt1 = btran1; bt2 = psir; bt3 = btran2; }
  else { bt1 = btran1; bt2 = btran2; bt3 = psir; }
  const t1 = 2 * cs * co + ss * so * cospsi;
  let t2 = 0;
  if (bt2 > 0) t2 = Math.sin(bt2) * (2 * ds * do_ + ss * so * Math.cos(bt1) * Math.cos(bt3));
  const denom = 2 * Math.PI * Math.PI;
  let frho = ((Math.PI - bt2) * t1 + t2) / denom;
  let ftau = (-bt2 * t1 + t2) / denom;
  if (frho < 0) frho = 0;
  if (ftau < 0) ftau = 0;
  return { chi_s, chi_o, frho, ftau };
}

function campbell(alpha: number, nElements = 18): number[] {
  const excent = Math.exp(-1.6184e-5 * alpha ** 3 + 2.1145e-3 * alpha ** 2 - 1.239e-1 * alpha + 3.2491);
  const freq = new Array(nElements).fill(0);
  const step = 90 / nElements;
  for (let i = 0; i < nElements; i++) {
    const tl1 = ((i * step) * Math.PI) / 180;
    const tl2 = (((i + 1) * step) * Math.PI) / 180;
    const x1 = excent / Math.sqrt(1 + excent * excent * Math.tan(tl1) ** 2);
    const x2 = excent / Math.sqrt(1 + excent * excent * Math.tan(tl2) ** 2);
    if (excent === 1) freq[i] = Math.abs(Math.cos(tl1) - Math.cos(tl2));
    else {
      const alph = excent / Math.sqrt(Math.abs(1 - excent * excent));
      const alph2 = alph * alph;
      const x12 = x1 * x1, x22 = x2 * x2;
      if (excent > 1) {
        const alpx1 = Math.sqrt(alph2 + x12), alpx2 = Math.sqrt(alph2 + x22);
        const dum = x1 * alpx1 + alph2 * Math.log(x1 + alpx1);
        freq[i] = Math.abs(dum - (x2 * alpx2 + alph2 * Math.log(x2 + alpx2)));
      } else {
        const almx1 = Math.sqrt(alph2 - x12), almx2 = Math.sqrt(alph2 - x22);
        const dum = x1 * almx1 + alph2 * Math.asin(x1 / alph);
        freq[i] = Math.abs(dum - (x2 * almx2 + alph2 * Math.asin(x2 / alph)));
      }
    }
  }
  const sum0 = freq.reduce((a, b) => a + b, 0);
  return freq.map((f) => f / sum0);
}

function weightedSumOverLidf(lidf: number[], tts: number, tto: number, psi: number) {
  let ks = 0, ko = 0, bf = 0, sob = 0, sof = 0;
  const cts = Math.cos((tts * Math.PI) / 180);
  const cto = Math.cos((tto * Math.PI) / 180);
  const ctscto = cts * cto;
  const nAngles = lidf.length;
  const angleStep = 90 / nAngles;
  for (let i = 0; i < nAngles; i++) {
    const ttl = i * angleStep + angleStep * 0.5;
    const cttl = Math.cos((ttl * Math.PI) / 180);
    const { chi_s, chi_o, frho, ftau } = volscatt(tts, tto, psi, ttl);
    const ksli = chi_s / cts;
    const koli = chi_o / cto;
    const sobli = (frho * Math.PI) / ctscto;
    const sofli = (ftau * Math.PI) / ctscto;
    const bfli = cttl * cttl;
    ks += ksli * lidf[i]; ko += koli * lidf[i]; bf += bfli * lidf[i];
    sob += sobli * lidf[i]; sof += sofli * lidf[i];
  }
  return { ks, ko, bf, sob, sof };
}

function hotspotCalculations(alf: number, lai: number, ko: number, ks: number) {
  const fhot = lai * Math.sqrt(ko * ks);
  let x1 = 0, y1 = 0, f1 = 1;
  const fint = (1 - Math.exp(-alf)) * 0.05;
  let sumint = 0;
  for (let istep = 1; istep <= 20; istep++) {
    const x2 = istep < 20 ? -Math.log(1 - istep * fint) / alf : 1;
    const y2 = -(ko + ks) * lai * x2 + (fhot * (1 - Math.exp(-alf * x2))) / alf;
    const f2 = Math.exp(y2);
    sumint += ((f2 - f1) * (x2 - x1)) / (y2 - y1);
    x1 = x2; y1 = y2; f1 = f2;
  }
  const tsstoo = f1;
  if (Number.isNaN(sumint)) sumint = 0;
  return { tsstoo, sumint };
}

function Jfunc1(k: number, l: number, t: number): number {
  const del = (k - l) * t;
  if (Math.abs(del) > 1e-3) return (Math.exp(-l * t) - Math.exp(-k * t)) / (k - l);
  return 0.5 * t * (Math.exp(-k * t) + Math.exp(-l * t)) * (1 - (del * del) / 12);
}
function Jfunc2(k: number, l: number, t: number): number {
  return (1 - Math.exp(-(k + l) * t)) / (k + l);
}

export interface SailOutputs {
  rsot: Float64Array; rddt: Float64Array; rsdt: Float64Array; rdot: Float64Array;
  rso: Float64Array; rdd: Float64Array; tdd: Float64Array; tss: Float64Array; too: Float64Array;
}

interface SailGeom { ks: number; ko: number; bf: number; sob: number; sof: number; dso: number }
const geomCache = new Map<string, SailGeom>();
function sailGeometry(lidfa: number, tts: number, tto: number, psi: number): SailGeom {
  const key = `${lidfa}|${tts}|${tto}|${psi}`;
  const hit = geomCache.get(key);
  if (hit) return hit;
  const tants = Math.tan((tts * Math.PI) / 180);
  const tanto = Math.tan((tto * Math.PI) / 180);
  const cospsi = Math.cos((psi * Math.PI) / 180);
  const dso = Math.sqrt(tants * tants + tanto * tanto - 2 * tants * tanto * cospsi);
  const lidf = campbell(lidfa, 18);
  const { ks, ko, bf, sob, sof } = weightedSumOverLidf(lidf, tts, tto, psi);
  const g = { ks, ko, bf, sob, sof, dso };
  if (geomCache.size > 64) geomCache.clear();
  geomCache.set(key, g);
  return g;
}

/** Four-stream SAILh canopy model. Returns surface bidirectional reflectance (rsot) etc. */
export function sailCanopy(
  rho: Float64Array, tau: Float64Array, rsoil: Float64Array,
  lidfa: number, lai: number, hotspot: number, tts: number, tto: number, psi: number,
): SailOutputs {
  const n = rho.length;
  const { ks, ko, bf, sob, sof, dso } = sailGeometry(lidfa, tts, tto, psi);
  const tssS = Math.exp(-ks * lai), tooS = Math.exp(-ko * lai);
  let tsstoo: number, sumint: number;
  let alf = 1e36;
  if (hotspot > 0) alf = (dso / hotspot) * (2 / (ks + ko));
  if (alf === 0) { tsstoo = tssS; sumint = (1 - tssS) / (ks * lai); }
  else { const h = hotspotCalculations(alf, lai, ko, ks); tsstoo = h.tsstoo; sumint = h.sumint; }
  const sdb = 0.5 * (ks + bf), sdf = 0.5 * (ks - bf);
  const dob = 0.5 * (ko + bf), dof = 0.5 * (ko - bf);
  const ddb = 0.5 * (1 + bf), ddf = 0.5 * (1 - bf);
  const rsot = new Float64Array(n), rddt = new Float64Array(n), rsdt = new Float64Array(n),
    rdot = new Float64Array(n), rso = new Float64Array(n), rdd = new Float64Array(n),
    tdd = new Float64Array(n), tss = new Float64Array(n), too = new Float64Array(n);
  if (lai <= 0) {
    for (let i = 0; i < n; i++) {
      tss[i] = 1; too[i] = 1; tdd[i] = 1;
      rddt[i] = rsoil[i]; rsdt[i] = rsoil[i]; rdot[i] = rsoil[i]; rsot[i] = rsoil[i];
    }
    return { rsot, rddt, rsdt, rdot, rso, rdd, tdd, tss, too };
  }
  for (let i = 0; i < n; i++) {
    const r = rho[i], t = tau[i];
    let sigb = ddb * r + ddf * t;
    let sigf = ddf * r + ddb * t;
    if (sigf === 0) sigf = 1e-36;
    if (sigb === 0) sigb = 1e-36;
    const att = 1 - sigf;
    const m = Math.sqrt(Math.max(0, att * att - sigb * sigb));
    const sb = sdb * r + sdf * t;
    const sf = sdf * r + sdb * t;
    const vb = dob * r + dof * t;
    const vf = dof * r + dob * t;
    const w = sob * r + sof * t;
    const e1 = Math.exp(-m * lai);
    const e2 = e1 * e1;
    const rinf = (att - m) / sigb;
    const rinf2 = rinf * rinf;
    const re = rinf * e1;
    const denom = 1 - rinf2 * e2;
    const j1ks = Jfunc1(ks, m, lai), j2ks = Jfunc2(ks, m, lai);
    const j1ko = Jfunc1(ko, m, lai), j2ko = Jfunc2(ko, m, lai);
    const Pss = (sf + sb * rinf) * j1ks;
    const Qss = (sf * rinf + sb) * j2ks;
    const Pv = (vf + vb * rinf) * j1ko;
    const Qv = (vf * rinf + vb) * j2ko;
    const tddI = ((1 - rinf2) * e1) / denom;
    const rddI = (rinf * (1 - e2)) / denom;
    const tsd = (Pss - re * Qss) / denom;
    const rsd = (Qss - re * Pss) / denom;
    const tdo = (Pv - re * Qv) / denom;
    const rdo = (Qv - re * Pv) / denom;
    const z = Jfunc2(ks, ko, lai);
    const g1 = (z - j1ks * tooS) / (ko + m);
    const g2 = (z - j1ko * tssS) / (ks + m);
    const Tv1 = (vf * rinf + vb) * g1;
    const Tv2 = (vf + vb * rinf) * g2;
    const T1 = Tv1 * (sf + sb * rinf);
    const T2 = Tv2 * (sf * rinf + sb);
    const T3 = (rdo * Qss + tdo * Pss) * rinf;
    const rsod = (T1 + T2 - T3) / (1 - rinf2);
    const rsos = w * lai * sumint;
    const rsoI = rsos + rsod;
    const rs = rsoil[i];
    let dn = 1 - rs * rddI;
    if (dn < 1e-36) dn = 1e-36;
    const rddtI = rddI + (tddI * rs * tddI) / dn;
    const rsdtI = rsd + ((tsd + tssS) * rs * tddI) / dn;
    const rdotI = rdo + (tddI * rs * (tdo + tooS)) / dn;
    const rsodt = ((tssS + tsd) * tdo + (tsd + tssS * rs * rddI) * tooS) * rs / dn;
    const rsost = rsoI + tsstoo * rs;
    rsot[i] = rsost + rsodt;
    rddt[i] = rddtI; rsdt[i] = rsdtI; rdot[i] = rdotI;
    rso[i] = rsoI; rdd[i] = rddI; tdd[i] = tddI; tss[i] = tssS; too[i] = tooS;
  }
  return { rsot, rddt, rsdt, rdot, rso, rdd, tdd, tss, too };
}

export function soilSpectrum(rsoil: number, psoil: number, wavelengths: number[]): Float64Array {
  const out = new Float64Array(wavelengths.length);
  for (let i = 0; i < wavelengths.length; i++) {
    out[i] = rsoil * (psoil * interpSpec(RSOIL1, wavelengths[i]) + (1 - psoil) * interpSpec(RSOIL2, wavelengths[i]));
  }
  return out;
}

export interface ProsailResult {
  wavelengths: number[];
  rsot: Float64Array; // surface bidirectional reflectance factor (SDR)
  rddt: Float64Array; rdot: Float64Array; rsdt: Float64Array;
  leafR: Float64Array; leafT: Float64Array; soil: Float64Array;
}

/** Full PROSAIL forward run at arbitrary wavelengths. */
export function prosail(p: ProsailParams, wavelengths: number[] = FULL_WAVELENGTHS): ProsailResult {
  const { R, T } = prospectLeaf(p, wavelengths);
  const soil = soilSpectrum(p.rsoil, p.psoil, wavelengths);
  const sail = sailCanopy(R, T, soil, p.lidfa, p.LAI, p.hspot, p.tts, p.tto, p.psi);
  return { wavelengths, rsot: sail.rsot, rddt: sail.rddt, rdot: sail.rdot, rsdt: sail.rsdt, leafR: R, leafT: T, soil };
}

/** Sentinel-2 band-integrated reflectance (Gaussian SRF, 5 nm sampling). */
export function prosailS2(p: ProsailParams, bands: S2Band[] = S2_BANDS): number[] {
  const out: number[] = [];
  for (const b of bands) {
    const half = b.fwhm * 1.5;
    const step = 5;
    const wls: number[] = [];
    for (let wl = b.center - half; wl <= b.center + half; wl += step) wls.push(wl);
    const res = prosail(p, wls);
    let num = 0, den = 0;
    const sigma = b.fwhm / 2.355;
    for (let i = 0; i < wls.length; i++) {
      const w = Math.exp(-0.5 * ((wls[i] - b.center) / sigma) ** 2);
      num += res.rsot[i] * w; den += w;
    }
    out.push(num / den);
  }
  return out;
}

/** Fast band-center approximation (for scene generation / LUT). */
export function prosailS2Fast(p: ProsailParams, bands: S2Band[] = S2_BANDS): number[] {
  const wls = bands.map((b) => b.center);
  const res = prosail(p, wls);
  return Array.from(res.rsot);
}

// ── Seeded RNG (mulberry32) ───────────────────────────────────────────────────
export function mulberry32(seed: number) {
  let a = seed >>> 0;
  return function () {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function addNoise(spectrum: ArrayLike<number>, sigma: number, seed: number): number[] {
  const rnd = mulberry32(seed);
  // Box-Muller
  const out: number[] = [];
  let spare: number | null = null;
  const gauss = () => {
    if (spare !== null) { const s = spare; spare = null; return s; }
    let u = 0, v = 0;
    while (u === 0) u = rnd();
    v = rnd();
    const mag = Math.sqrt(-2 * Math.log(u));
    spare = mag * Math.sin(2 * Math.PI * v);
    return mag * Math.cos(2 * Math.PI * v);
  };
  for (let i = 0; i < spectrum.length; i++) out.push(Math.max(0, spectrum[i] + sigma * gauss()));
  return out;
}

export function rmse(a: ArrayLike<number>, b: ArrayLike<number>): number {
  let s = 0;
  for (let i = 0; i < a.length; i++) { const d = a[i] - b[i]; s += d * d; }
  return Math.sqrt(s / a.length);
}

export function clampParams(p: ProsailParams): ProsailParams {
  const out = { ...p };
  (Object.keys(PARAM_DEFS) as (keyof ProsailParams)[]).forEach((k) => {
    const d = PARAM_DEFS[k];
    out[k] = Math.min(d.max, Math.max(d.min, out[k]));
  });
  return out;
}
