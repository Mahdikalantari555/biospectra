// PROSAIL forward model: PROSPECT-D (leaf) + 4SAIL (canopy, bidirectional reflectance factor, hotspot).
// Pure TypeScript, no I/O — shared by Synthetic Lab, Workbench and raster inversion.
import spectra from "./spectra.json";
import { NWL, WL0, SrfSet, builtinSrf } from "./srf";
import { KEY_INDEX, PARAM_KEYS } from "./params";

const D2R = Math.PI / 180;

const arr = (a: number[]) => Float64Array.from(a);
const NR = arr(spectra.nr);
const KAB = arr(spectra.kab);
const KCAR = arr(spectra.kcar);
const KANT = arr(spectra.kant);
const KBROWN = arr(spectra.kbrown);
const KW = arr(spectra.kw);
const KM = arr(spectra.km);
const SOIL_DRY = arr(spectra.soilDry);
const SOIL_WET = arr(spectra.soilWet);

/** Fresnel average transmissivity of a dielectric plane interface (Stern 1964; Allen et al. 1969) */
export function tav(thetaDeg: number, ref: number): number {
  const teta = thetaDeg * D2R;
  const r2 = ref * ref;
  const rp = r2 + 1;
  const rm = r2 - 1;
  const a = ((ref + 1) * (ref + 1)) / 2;
  const k = (-(r2 - 1) * (r2 - 1)) / 4;
  const ds = Math.sin(teta);
  if (teta === 0) return (4 * ref) / ((ref + 1) * (ref + 1));
  const b1 = thetaDeg === 90 ? 0 : Math.sqrt((ds * ds - rp / 2) * (ds * ds - rp / 2) + k);
  const b2 = ds * ds - rp / 2;
  const b = b1 - b2;
  const b3 = b ** 3;
  const a3 = a ** 3;
  const ts = (k * k) / (6 * b3) + k / b - b / 2 - ((k * k) / (6 * a3) + k / a - a / 2);
  const tp1 = (-2 * r2 * (b - a)) / (rp * rp);
  const tp2 = (-2 * r2 * rp * Math.log(b / a)) / (rm * rm);
  const tp3 = (r2 * (1 / b - 1 / a)) / 2;
  const tp4 = (16 * r2 * r2 * (r2 * r2 + 1) * Math.log((2 * rp * b - rm * rm) / (2 * rp * a - rm * rm))) / (rp ** 3 * rm * rm);
  const tp5 = (16 * r2 ** 3 * (1 / (2 * rp * b - rm * rm) - 1 / (2 * rp * a - rm * rm))) / rp ** 3;
  return (ts + tp1 + tp2 + tp3 + tp4 + tp5) / (2 * ds * ds);
}

/** Exponential integral E1(x), x>0 */
export function expint1(x: number): number {
  if (x <= 0) return Infinity;
  if (x <= 1) {
    let sum = 0;
    let term = 1;
    for (let n = 1; n <= 30; n++) {
      term *= -x / n;
      sum -= term / n;
    }
    return -0.5772156649015329 - Math.log(x) + sum;
  }
  let b = x + 1;
  let c = 1e300;
  let d = 1 / b;
  let h = d;
  for (let i = 1; i <= 200; i++) {
    const an = -i * i;
    b += 2;
    d = 1 / (an * d + b);
    c = b + an / c;
    const del = c * d;
    h *= del;
    if (Math.abs(del - 1) < 1e-13) break;
  }
  return h * Math.exp(-x);
}

// wavelength-only interface quantities (PROSPECT, alpha = 40°)
const TALF = new Float64Array(NWL);
const T12 = new Float64Array(NWL);
for (let i = 0; i < NWL; i++) {
  TALF[i] = tav(40, NR[i]);
  T12[i] = tav(90, NR[i]);
}

/** PROSPECT-D for the wavelength indices in idx. Writes into refl/tran (length NWL). */
export function prospectD(N: number, Cab: number, Car: number, Cant: number, Cbrown: number, Cw: number, Cm: number, idx: ArrayLike<number>, refl: Float64Array, tran: Float64Array) {
  for (let q = 0; q < idx.length; q++) {
    const i = idx[q];
    const k = (Cab * KAB[i] + Car * KCAR[i] + Cant * KANT[i] + Cbrown * KBROWN[i] + Cw * KW[i] + Cm * KM[i]) / N;
    const tau = k <= 1e-9 ? 1 : (1 - k) * Math.exp(-k) + k * k * expint1(k);
    const nr = NR[i];
    const talf = TALF[i];
    const ralf = 1 - talf;
    const t12 = T12[i];
    const r12 = 1 - t12;
    const t21 = t12 / (nr * nr);
    const r21 = 1 - t21;
    const tau2 = tau * tau;
    let denom = 1 - r21 * r21 * tau2;
    const Ta = (talf * tau * t21) / denom;
    const Ra = ralf + r21 * tau * Ta;
    const t = (t12 * tau * t21) / denom;
    const r = r12 + r21 * tau * t;
    const D = Math.sqrt(Math.max(0, (1 + r + t) * (1 + r - t) * (1 - r + t) * (1 - r - t)));
    const rq = r * r;
    const tq = t * t;
    const a = (1 + rq - tq + D) / (2 * r);
    const b = (1 - rq + tq + D) / (2 * t);
    const bNm1 = Math.pow(b, N - 1);
    const bN2 = bNm1 * bNm1;
    const a2 = a * a;
    denom = a2 * bN2 - 1;
    let Rsub = (a * (bN2 - 1)) / denom;
    let Tsub = (bNm1 * (a2 - 1)) / denom;
    if (r + t >= 1 || !Number.isFinite(Rsub) || !Number.isFinite(Tsub)) {
      Tsub = t / (t + (1 - t) * (N - 1));
      Rsub = 1 - Tsub;
    }
    denom = 1 - Rsub * r;
    tran[i] = (Ta * Tsub) / denom;
    refl[i] = Ra + (Ta * Rsub * t) / denom;
  }
}

// ---- LIDF (Campbell ellipsoidal) ----
const LITAB = [5, 15, 25, 35, 45, 55, 65, 75, 81, 83, 85, 87, 89];
const lidfCache = new Map<number, Float64Array>();
export function lidfCampbell(ala: number): Float64Array {
  const key = Math.round(ala * 1e6);
  const hit = lidfCache.get(key);
  if (hit) return hit;
  const tx1 = [10, 20, 30, 40, 50, 60, 70, 80, 82, 84, 86, 88, 90];
  const tx2 = [0, 10, 20, 30, 40, 50, 60, 70, 80, 82, 84, 86, 88];
  const excent = Math.exp(-1.6184e-5 * ala ** 3 + 2.1145e-3 * ala ** 2 - 1.239e-1 * ala + 3.2491);
  const freq = new Float64Array(13);
  let sum = 0;
  for (let i = 0; i < 13; i++) {
    const tl1 = tx1[i] * D2R;
    const tl2 = tx2[i] * D2R;
    const x1 = excent / Math.sqrt(1 + excent ** 2 * Math.tan(tl1) ** 2);
    const x2 = excent / Math.sqrt(1 + excent ** 2 * Math.tan(tl2) ** 2);
    if (Math.abs(excent - 1) < 1e-9) {
      freq[i] = Math.abs(Math.cos(tl1) - Math.cos(tl2));
    } else {
      const alpha = excent / Math.sqrt(Math.abs(1 - excent ** 2));
      const alpha2 = alpha * alpha;
      const x12 = x1 * x1;
      const x22 = x2 * x2;
      if (excent > 1) {
        const alpx1 = Math.sqrt(alpha2 + x12);
        const alpx2 = Math.sqrt(alpha2 + x22);
        freq[i] = Math.abs(x1 * alpx1 + alpha2 * Math.log(x1 + alpx1) - (x2 * alpx2 + alpha2 * Math.log(x2 + alpx2)));
      } else {
        const almx1 = Math.sqrt(Math.max(0, alpha2 - x12));
        const almx2 = Math.sqrt(Math.max(0, alpha2 - x22));
        freq[i] = Math.abs(x1 * almx1 + alpha2 * Math.asin(Math.min(1, x1 / alpha)) - (x2 * almx2 + alpha2 * Math.asin(Math.min(1, x2 / alpha))));
      }
    }
    sum += freq[i];
  }
  for (let i = 0; i < 13; i++) freq[i] /= sum;
  if (lidfCache.size > 500) lidfCache.clear();
  lidfCache.set(key, freq);
  return freq;
}

function volscatt(tts: number, tto: number, psiDeg: number, ttl: number) {
  const cospsi = Math.cos(psiDeg * D2R);
  const psi = psiDeg * D2R;
  const cosTtli = Math.cos(ttl * D2R);
  const sinTtli = Math.sin(ttl * D2R);
  const cosTts = Math.cos(tts * D2R);
  const sinTts = Math.sin(tts * D2R);
  const cosTto = Math.cos(tto * D2R);
  const sinTto = Math.sin(tto * D2R);
  const cs = cosTtli * cosTts;
  const ss = sinTtli * sinTts;
  const co = cosTtli * cosTto;
  const so = sinTtli * sinTto;
  const cosbts = Math.abs(ss) > 1e-6 ? -cs / ss : 5;
  let bts: number;
  let ds: number;
  if (Math.abs(cosbts) < 1) {
    bts = Math.acos(cosbts);
    ds = ss;
  } else {
    bts = Math.PI;
    ds = cs;
  }
  const chiS = (2 / Math.PI) * ((bts - Math.PI / 2) * cs + Math.sin(bts) * ss);
  const cosbto = Math.abs(so) > 1e-6 ? -co / so : 5;
  let bto: number;
  let dO: number;
  if (Math.abs(cosbto) < 1) {
    bto = Math.acos(cosbto);
    dO = so;
  } else if (tto < 90) {
    bto = Math.PI;
    dO = co;
  } else {
    bto = 0;
    dO = -co;
  }
  const chiO = (2 / Math.PI) * ((bto - Math.PI / 2) * co + Math.sin(bto) * so);
  const btran1 = Math.abs(bts - bto);
  const btran2 = Math.PI - Math.abs(bts + bto - Math.PI);
  let bt1: number;
  let bt2: number;
  let bt3: number;
  if (psi <= btran1) {
    bt1 = psi;
    bt2 = btran1;
    bt3 = btran2;
  } else {
    bt1 = btran1;
    if (psi <= btran2) {
      bt2 = psi;
      bt3 = btran2;
    } else {
      bt2 = btran2;
      bt3 = psi;
    }
  }
  const t1 = 2 * cs * co + ss * so * cospsi;
  let t2 = 0;
  if (bt2 > 0) t2 = Math.sin(bt2) * (2 * ds * dO + ss * so * Math.cos(bt1) * Math.cos(bt3));
  const denom = 2 * Math.PI * Math.PI;
  let frho = ((Math.PI - bt2) * t1 + t2) / denom;
  let ftau = (-bt2 * t1 + t2) / denom;
  if (frho < 0) frho = 0;
  if (ftau < 0) ftau = 0;
  return { chiS, chiO, frho, ftau };
}

const J1 = (k: number, l: number, t: number) => {
  const del = (k - l) * t;
  if (Math.abs(del) > 1e-3) return (Math.exp(-l * t) - Math.exp(-k * t)) / (k - l);
  return 0.5 * t * (Math.exp(-k * t) + Math.exp(-l * t)) * (1 - (del * del) / 12);
};
const J2 = (k: number, l: number, t: number) => (1 - Math.exp(-(k + l) * t)) / (k + l);

interface Geom {
  ks: number;
  ko: number;
  bf: number;
  sob: number;
  sof: number;
  sdb: number;
  sdf: number;
  dob: number;
  dof: number;
  ddb: number;
  ddf: number;
  tss: number;
  too: number;
  tsstoo: number;
  sumint: number;
  lai: number;
}

function geometry(lai: number, ala: number, hotspot: number, tts: number, tto: number, psi: number): Geom {
  const lidf = lidfCampbell(ala);
  let ks = 0;
  let ko = 0;
  let bf = 0;
  let sob = 0;
  let sof = 0;
  const cts = Math.cos(tts * D2R);
  const cto = Math.cos(tto * D2R);
  for (let i = 0; i < 13; i++) {
    const ttl = LITAB[i];
    const ctl = Math.cos(ttl * D2R);
    const { chiS, chiO, frho, ftau } = volscatt(tts, tto, psi, ttl);
    ks += (chiS / cts) * lidf[i];
    ko += (chiO / cto) * lidf[i];
    bf += ctl * ctl * lidf[i];
    sob += ((frho * Math.PI) / (cts * cto)) * lidf[i];
    sof += ((ftau * Math.PI) / (cts * cto)) * lidf[i];
  }
  const sdb = 0.5 * (ks + bf);
  const sdf = 0.5 * (ks - bf);
  const dob = 0.5 * (ko + bf);
  const dof = 0.5 * (ko - bf);
  const ddb = 0.5 * (1 + bf);
  const ddf = 0.5 * (1 - bf);
  const tss = Math.exp(-ks * lai);
  const too = Math.exp(-ko * lai);
  // hotspot treatment
  const tanS = Math.tan(tts * D2R);
  const tanO = Math.tan(tto * D2R);
  const dso = Math.sqrt(Math.max(0, tanS * tanS + tanO * tanO - 2 * tanS * tanO * Math.cos(psi * D2R)));
  let alf = 1e6;
  if (hotspot > 0) alf = ((dso / hotspot) * 2) / (ks + ko);
  if (alf > 200) alf = 200;
  let tsstoo: number;
  let sumint: number;
  if (alf === 0) {
    tsstoo = tss;
    sumint = (1 - tss) / (ks * lai);
  } else {
    const fhot = lai * Math.sqrt(ko * ks);
    let x1 = 0;
    let y1 = 0;
    let f1 = 1;
    const fint = (1 - Math.exp(-alf)) * 0.05;
    sumint = 0;
    for (let istep = 1; istep <= 20; istep++) {
      const x2 = istep < 20 ? -Math.log(1 - istep * fint) / alf : 1;
      const y2 = -(ko + ks) * lai * x2 + (fhot * (1 - Math.exp(-alf * x2))) / alf;
      const f2 = Math.exp(y2);
      const dy = y2 - y1;
      sumint += Math.abs(dy) < 1e-14 ? f1 * (x2 - x1) : ((f2 - f1) * (x2 - x1)) / dy;
      x1 = x2;
      y1 = y2;
      f1 = f2;
    }
    tsstoo = f1;
  }
  return { ks, ko, bf, sob, sof, sdb, sdf, dob, dof, ddb, ddf, tss, too, tsstoo, sumint, lai };
}

/** 4SAIL bidirectional reflectance factor (rsot) for a single wavelength */
function sailRsot(g: Geom, rho: number, tau: number, rsoil: number): number {
  const { ks, ko, lai } = g;
  const sigb = g.ddb * rho + g.ddf * tau;
  const sigf = g.ddf * rho + g.ddb * tau;
  const att = 1 - sigf;
  const m2 = Math.max(0, (att + sigb) * (att - sigb));
  const m = Math.sqrt(m2);
  const sb = g.sdb * rho + g.sdf * tau;
  const sf = g.sdf * rho + g.sdb * tau;
  const vb = g.dob * rho + g.dof * tau;
  const vf = g.dof * rho + g.dob * tau;
  const w = g.sob * rho + g.sof * tau;

  const e1 = Math.exp(-m * lai);
  const e2 = e1 * e1;
  const rinf = (att - m) / sigb;
  const rinf2 = rinf * rinf;
  const re = rinf * e1;
  const denom = 1 - rinf2 * e2;

  const J1ks = J1(ks, m, lai);
  const J2ks = J2(ks, m, lai);
  const J1ko = J1(ko, m, lai);
  const J2ko = J2(ko, m, lai);
  const Ps = (sf + sb * rinf) * J1ks;
  const Qs = (sf * rinf + sb) * J2ks;
  const Pv = (vf + vb * rinf) * J1ko;
  const Qv = (vf * rinf + vb) * J2ko;

  const rdd = (rinf * (1 - e2)) / denom;
  const tdd = ((1 - rinf2) * e1) / denom;
  const tsd = (Ps - re * Qs) / denom;
  const tdo = (Pv - re * Qv) / denom;
  const rdo = (Qv - re * Pv) / denom;

  const z = J2(ks, ko, lai);
  const g1 = (z - J1ks * g.too) / (ko + m);
  const g2 = (z - J1ko * g.tss) / (ks + m);
  const Tv1 = (vf * rinf + vb) * g1;
  const Tv2 = (vf + vb * rinf) * g2;
  const T1 = Tv1 * (sf + sb * rinf);
  const T2 = Tv2 * (sf * rinf + sb);
  const T3 = (rdo * Qs + tdo * Ps) * rinf;
  const rsod = (T1 + T2 - T3) / (1 - rinf2);
  const rsos = w * lai * g.sumint;
  const dn = 1 - rsoil * rdd;
  const rsodt = rsod + (((g.tss + tsd) * tdo + (tsd + g.tss * rsoil * rdd) * g.too) * rsoil) / dn;
  const rsost = rsos + g.tsstoo * rsoil;
  return rsost + rsodt;
}

export interface ForwardOptions {
  srf?: SrfSet;
  /** wavelength stride (nm) used inside band simulation; 1 = full resolution */
  step?: number;
}

export class ForwardModel {
  readonly srf: SrfSet;
  readonly step: number;
  readonly nBands: number;
  private idx: Int32Array; // needed wavelength indices
  private bandStart: Int32Array;
  private bandLen: Int32Array;
  private bandW: Float64Array[]; // weights over needed index positions (in the sampled grid)
  private bandPos: Int32Array[]; // positions into idx
  private refl = new Float64Array(NWL);
  private tran = new Float64Array(NWL);
  private rsot = new Float64Array(NWL);
  private geomKey = "";
  private geomVal: Geom | null = null;
  evalCount = 0;

  constructor(opts: ForwardOptions = {}) {
    this.srf = opts.srf ?? builtinSrf();
    this.step = Math.max(1, Math.round(opts.step ?? 5));
    this.nBands = this.srf.bands.length;
    const needed = new Set<number>();
    this.bandPos = [];
    this.bandW = [];
    this.bandStart = new Int32Array(this.nBands);
    this.bandLen = new Int32Array(this.nBands);
    const tmp: { i: number; w: number }[][] = [];
    for (const b of this.srf.bands) {
      const list: { i: number; w: number }[] = [];
      for (let j = 0; j < b.w.length; j++) {
        const i = b.wl0 - WL0 + j;
        if (b.w[j] > 0 && i % this.step === 0) {
          list.push({ i, w: b.w[j] });
          needed.add(i);
        }
      }
      if (!list.length) {
        // band narrower than stride: use nearest centre sample
        const i = Math.round(b.center - WL0);
        list.push({ i, w: 1 });
        needed.add(i);
      }
      tmp.push(list);
    }
    this.idx = Int32Array.from([...needed].sort((a, b) => a - b));
    const pos = new Map<number, number>();
    this.idx.forEach((v, k) => pos.set(v, k));
    for (const list of tmp) {
      const s = list.reduce((a, c) => a + c.w, 0);
      this.bandPos.push(Int32Array.from(list.map((c) => pos.get(c.i)!)));
      this.bandW.push(Float64Array.from(list.map((c) => c.w / s)));
    }
  }

  private geom(v: ArrayLike<number>): Geom {
    const key = `${v[7]}|${v[8]}|${v[9]}|${v[10]}|${v[11]}|${v[12]}`;
    if (key !== this.geomKey || !this.geomVal) {
      this.geomVal = geometry(Math.max(v[7], 1e-6), v[8], v[9], v[10], v[11], v[12]);
      this.geomKey = key;
    }
    return this.geomVal;
  }

  private run(v: ArrayLike<number>, idx: ArrayLike<number>) {
    prospectD(v[0], v[1], v[2], v[3], v[4], v[5], v[6], idx, this.refl, this.tran);
    const g = this.geom(v);
    const psoil = v[13];
    const bs = v[14];
    for (let q = 0; q < idx.length; q++) {
      const i = idx[q];
      const rs = bs * (psoil * SOIL_DRY[i] + (1 - psoil) * SOIL_WET[i]);
      this.rsot[i] = sailRsot(g, this.refl[i], this.tran[i], rs);
    }
    this.evalCount++;
  }

  /** Sentinel-2 band reflectance (SRF-weighted) for a parameter array in PARAM_KEYS order */
  bands(v: ArrayLike<number>, out?: Float64Array): Float64Array {
    this.run(v, this.idx);
    const res = out ?? new Float64Array(this.nBands);
    for (let b = 0; b < this.nBands; b++) {
      const p = this.bandPos[b];
      const w = this.bandW[b];
      let s = 0;
      for (let k = 0; k < p.length; k++) s += w[k] * this.rsot[this.idx[p[k]]];
      res[b] = s;
    }
    return res;
  }

  /** Canopy reflectance (rsot) on the 400-2500 nm grid at given stride */
  spectrum(v: ArrayLike<number>, stride = 1): { wl: number[]; rsot: number[]; leafR: number[]; leafT: number[] } {
    const ids: number[] = [];
    for (let i = 0; i < NWL; i += stride) ids.push(i);
    this.run(v, ids);
    return {
      wl: ids.map((i) => WL0 + i),
      rsot: ids.map((i) => this.rsot[i]),
      leafR: ids.map((i) => this.refl[i]),
      leafT: ids.map((i) => this.tran[i]),
    };
  }
}

export function vecFrom(values: Partial<Record<(typeof PARAM_KEYS)[number], number>>, base: ArrayLike<number>): Float64Array {
  const v = Float64Array.from(base as ArrayLike<number>);
  for (const k of Object.keys(values) as (typeof PARAM_KEYS)[number][]) v[KEY_INDEX[k]] = values[k]!;
  return v;
}
