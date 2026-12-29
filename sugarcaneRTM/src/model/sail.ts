/**
 * FourSAIL — four-stream radiative transfer for homogeneous vegetation
 * canopies (TypeScript implementation).
 *
 * Reference theory:
 *   Verhoef, W., Jia, L., Xiao, Q., Su, Z. (2007). Unified optical-thermal
 *   four-stream radiative transfer theory for homogeneous vegetation
 *   canopies. IEEE TGRS 45(6), 1808-1822.
 * Original SAIL: Verhoef, W. (1984). Light scattering by leaf layers with
 *   application to crop reflectance modeling. RSE 14, 125-141.
 *
 * This port is numerically validated (runtime fixtures, see Validation page)
 * against the `prosail` v2.0.5 Python implementation (J. Gomez-Dans, UCL).
 *
 * Extension over the reference package (documented, backwards compatible):
 *   the soil boundary condition is generalized to separate spectra for the
 *   direct- and diffuse-illumination streams (bgDir / bgDif). Setting
 *   bgDir = bgDif = rsoil reproduces the classic SAIL exactly. This is what
 *   enables (a) row-structure shading states and (b) two-layer weed
 *   coupling in SugarcaneRTM without touching the four-stream kernel.
 */
import { clamp } from "./lidf";

const NW = 2101;

export interface SailInput {
  /** leaf hemispherical reflectance (2101) */
  rho: Float64Array;
  /** leaf hemispherical transmittance (2101) */
  tau: Float64Array;
  /** leaf inclination distribution, 18 classes */
  lidf: Float64Array;
  /** leaf area index [m²/m²] */
  lai: number;
  /** hot-spot parameter = leaf width / canopy height [m/m] */
  hotspot: number;
  /** solar zenith angle [deg] */
  tts: number;
  /** view zenith angle [deg] */
  tto: number;
  /** relative azimuth (sun − view) [deg] */
  psi: number;
  /** background reflectance for the direct illumination stream (2101) */
  bgDir: Float64Array;
  /** background reflectance for the diffuse illumination stream (2101) */
  bgDif: Float64Array;
}

export interface SailOutput {
  /** scalar stream quantities */
  tss: number;
  too: number;
  tsstoo: number;
  /** spectral stream quantities (2101 each) */
  rdd: Float64Array;
  tdd: Float64Array;
  rsd: Float64Array;
  tsd: Float64Array;
  rdo: Float64Array;
  tdo: Float64Array;
  rso: Float64Array;
  rsos: Float64Array;
  rsod: Float64Array;
  rddt: Float64Array;
  rsdt: Float64Array;
  rdot: Float64Array;
  rsodt: Float64Array;
  rsost: Float64Array;
  rsot: Float64Array;
  gammasdf: Float64Array;
  gammasdb: Float64Array;
  gammaso: Float64Array;
}

/**
 * Volume scattering functions and interception coefficients for given
 * solar zenith, view zenith, azimuth and leaf inclination angle.
 * Wout Verhoef, April 2001 (CROMA).
 */
export function volscatt(tts: number, tto: number, psi: number, ttl: number): [number, number, number, number] {
  const d2r = Math.PI / 180;
  const cts = Math.cos(tts * d2r);
  const cto = Math.cos(tto * d2r);
  const sts = Math.sin(tts * d2r);
  const sto = Math.sin(tto * d2r);
  const cospsi = Math.cos(psi * d2r);
  const psir = psi * d2r;
  const cttl = Math.cos(ttl * d2r);
  const sttl = Math.sin(ttl * d2r);

  const cs = cttl * cts;
  const co = cttl * cto;
  const ss = sttl * sts;
  const so = sttl * sto;

  let cosbts = 5.0;
  if (Math.abs(ss) > 1e-6) cosbts = -cs / ss;
  let cosbto = 5.0;
  if (Math.abs(so) > 1e-6) cosbto = -co / so;

  let bts: number;
  let ds: number;
  if (Math.abs(cosbts) < 1.0) {
    bts = Math.acos(cosbts);
    ds = ss;
  } else {
    bts = Math.PI;
    ds = cs;
  }
  const chi_s = (2 / Math.PI) * ((bts - Math.PI * 0.5) * cs + Math.sin(bts) * ss);

  let bto: number;
  let do_: number;
  if (Math.abs(cosbto) < 1.0) {
    bto = Math.acos(cosbto);
    do_ = so;
  } else if (tto < 90) {
    bto = Math.PI;
    do_ = co;
  } else {
    bto = 0.0;
    do_ = -co;
  }
  const chi_o = (2 / Math.PI) * ((bto - Math.PI * 0.5) * co + Math.sin(bto) * so);

  const btran1 = Math.abs(bts - bto);
  const btran2 = Math.PI - Math.abs(bts + bto - Math.PI);

  let bt1: number, bt2: number, bt3: number;
  if (psir <= btran1) {
    bt1 = psir;
    bt2 = btran1;
    bt3 = btran2;
  } else {
    bt1 = btran1;
    if (psir <= btran2) {
      bt2 = psir;
      bt3 = btran2;
    } else {
      bt2 = btran2;
      bt3 = psir;
    }
  }

  const t1 = 2 * cs * co + ss * so * cospsi;
  let t2 = 0.0;
  if (bt2 > 0) {
    t2 = Math.sin(bt2) * (2 * ds * do_ + ss * so * Math.cos(bt1) * Math.cos(bt3));
  }
  const denom = 2 * Math.PI ** 2;
  let frho = ((Math.PI - bt2) * t1 + t2) / denom;
  let ftau = (-bt2 * t1 + t2) / denom;
  if (frho < 0) frho = 0;
  if (ftau < 0) ftau = 0;

  return [chi_s, chi_o, frho, ftau];
}

/** Weighted sum of extinction/scattering coefficients over the LIDF. */
export function weightedSumOverLidf(lidf: Float64Array, tts: number, tto: number, psi: number) {
  let ks = 0, ko = 0, bf = 0, sob = 0, sof = 0;
  const cts = Math.cos((tts * Math.PI) / 180);
  const cto = Math.cos((tto * Math.PI) / 180);
  const ctscto = cts * cto;
  const n = lidf.length;
  const angleStep = 90 / n;
  for (let i = 0; i < n; i++) {
    const ttl = i * angleStep + angleStep * 0.5;
    const cttl = Math.cos((ttl * Math.PI) / 180);
    const [chi_s, chi_o, frho, ftau] = volscatt(tts, tto, psi, ttl);
    const ksli = chi_s / cts;
    const koli = chi_o / cto;
    const sobli = (frho * Math.PI) / ctscto;
    const sofli = (ftau * Math.PI) / ctscto;
    const bfli = cttl ** 2;
    const w = lidf[i];
    ks += ksli * w;
    ko += koli * w;
    bf += bfli * w;
    sob += sobli * w;
    sof += sofli * w;
  }
  return { ks, ko, bf, sob, sof };
}

interface GeomConstants {
  cts: number; cto: number; ctscto: number; tants: number; tanto: number; cospsi: number; dso: number;
}
function geometricConstants(tts: number, tto: number, psi: number): GeomConstants {
  const d2r = Math.PI / 180;
  const cts = Math.cos(tts * d2r);
  const cto = Math.cos(tto * d2r);
  const tants = Math.tan(tts * d2r);
  const tanto = Math.tan(tto * d2r);
  const cospsi = Math.cos(psi * d2r);
  const dso = Math.sqrt(tants ** 2 + tanto ** 2 - 2 * tants * tanto * cospsi);
  return { cts, cto, ctscto: cts * cto, tants, tanto, cospsi, dso };
}

/** Hot-spot joint probability integration (exponential Simpson, 20 steps). */
function hotspotCalculations(alf: number, lai: number, ko: number, ks: number): { tsstoo: number; sumint: number } {
  const fhot = lai * Math.sqrt(ko * ks);
  const x1let = 0;
  let x1 = x1let, y1 = 0, f1 = 1;
  const fint = (1 - Math.exp(-alf)) * 0.05;
  let sumint = 0;
  for (let istep = 1; istep <= 20; istep++) {
    const x2 = istep < 20 ? (-Math.log(1 - istep * fint)) / alf : 1;
    const y2 = -(ko + ks) * lai * x2 + (fhot * (1 - Math.exp(-alf * x2))) / alf;
    const f2 = Math.exp(y2);
    sumint = sumint + ((f2 - f1) * (x2 - x1)) / (y2 - y1);
    x1 = x2;
    y1 = y2;
    f1 = f2;
  }
  const tsstoo = f1;
  if (Number.isNaN(sumint)) sumint = 0;
  return { tsstoo, sumint };
}

/** J1 function with avoidance of the singularity problem. */
function jfunc1(k: number, l: number, t: number): number {
  const del = (k - l) * t;
  if (Math.abs(del) > 1e-3) {
    return (Math.exp(-l * t) - Math.exp(-k * t)) / (k - l);
  }
  return 0.5 * t * (Math.exp(-k * t) + Math.exp(-l * t)) * (1 - (del * del) / 12);
}

/** J2 function. */
function jfunc2(k: number, l: number, t: number): number {
  const s = k + l;
  if (Math.abs(s) < 1e-12) return t;
  return (1 - Math.exp(-s * t)) / s;
}

export function fourSail(inp: SailInput): SailOutput {
  const { rho, tau, lidf, lai, hotspot, tts, tto, psi, bgDir, bgDif } = inp;
  const { dso } = geometricConstants(tts, tto, psi);

  const { ks, ko, bf, sob, sof } = weightedSumOverLidf(lidf, tts, tto, psi);

  // geometric factors used with rho and tau
  const sdb = 0.5 * (ks + bf);
  const sdf = 0.5 * (ks - bf);
  const dob = 0.5 * (ko + bf);
  const dof = 0.5 * (ko - bf);
  const ddb = 0.5 * (1.0 + bf);
  const ddf = 0.5 * (1.0 - bf);

  // scalar transmittances
  let tss: number, too: number, tsstoo: number, sumint: number;
  if (lai <= 0) {
    tss = 1; too = 1; tsstoo = 1; sumint = 0;
  } else {
    tss = Math.exp(-ks * lai);
    too = Math.exp(-ko * lai);
    let alf = 1e36;
    if (hotspot > 0) alf = (dso / hotspot) * 2 / (ks + ko);
    if (alf === 0) {
      // pure hot spot
      tsstoo = tss;
      sumint = (1 - tss) / (ks * lai);
    } else {
      const h = hotspotCalculations(alf, lai, ko, ks);
      tsstoo = h.tsstoo;
      sumint = h.sumint;
    }
  }

  // allocate outputs
  const mk = (fill?: number) => {
    const a = new Float64Array(NW);
    if (fill !== undefined) a.fill(fill);
    return a;
  };

  if (lai <= 0) {
    // no canopy: background passthrough (generalized for bgDir/bgDif)
    return {
      tss, too, tsstoo: tsstoo!,
      rdd: mk(0), tdd: mk(1), rsd: mk(0), tsd: mk(0), rdo: mk(0), tdo: mk(0),
      rso: mk(0), rsos: mk(0), rsod: mk(0),
      rddt: bgDif.slice(), rsdt: bgDir.slice(), rdot: bgDif.slice(),
      rsodt: mk(0), rsost: bgDir.slice(), rsot: bgDir.slice(),
      gammasdf: mk(0), gammasdb: mk(0), gammaso: mk(0),
    };
  }

  const rdd = mk(), tdd = mk(), rsd = mk(), tsd = mk();
  const rdo = mk(), tdo = mk();
  const rso = mk(), rsos = mk(), rsod = mk();
  const rddt = mk(), rsdt = mk(), rdot = mk();
  const rsodt = mk(), rsost = mk(), rsot = mk();
  const gammasdf = mk(), gammasdb = mk(), gammaso = mk();

  for (let i = 0; i < NW; i++) {
    const R = rho[i];
    const T = tau[i];

    let sigb = ddb * R + ddf * T;
    let sigf = ddf * R + ddb * T;
    if (sigf === 0) sigf = 1e-36;
    if (sigb === 0) sigb = 1e-36;

    const att = 1 - sigf;
    const m = Math.sqrt(Math.max(0, att * att - sigb * sigb));
    const sb = sdb * R + sdf * T;
    const sf = sdf * R + sdb * T;
    const vb = dob * R + dof * T;
    const vf = dof * R + dob * T;
    const w = sob * R + sof * T;

    const e1 = Math.exp(-m * lai);
    const e2 = e1 * e1;
    const rinf = (att - m) / sigb;
    const rinf2 = rinf * rinf;
    const re = rinf * e1;
    const denom = 1 - rinf2 * e2;

    const J1ks = jfunc1(ks, m, lai);
    const J2ks = jfunc2(ks, m, lai);
    const J1ko = jfunc1(ko, m, lai);
    const J2ko = jfunc2(ko, m, lai);

    const Pss = (sf + sb * rinf) * J1ks;
    const Qss = (sf * rinf + sb) * J2ks;
    const Pv = (vf + vb * rinf) * J1ko;
    const Qv = (vf * rinf + vb) * J2ko;

    tdd[i] = ((1 - rinf2) * e1) / denom;
    rdd[i] = (rinf * (1 - e2)) / denom;
    tsd[i] = (Pss - re * Qss) / denom;
    rsd[i] = (Qss - re * Pss) / denom;
    tdo[i] = (Pv - re * Qv) / denom;
    rdo[i] = (Qv - re * Pv) / denom;

    gammasdf[i] = ((1 + rinf) * (J1ks - re * J2ks)) / denom;
    gammasdb[i] = ((1 + rinf) * (-re * J1ks + J2ks)) / denom;

    const z = jfunc2(ks, ko, lai);
    const g1 = (z - J1ks * too) / (ko + m);
    const g2 = (z - J1ko * tss) / (ks + m);
    const Tv1 = (vf * rinf + vb) * g1;
    const Tv2 = (vf + vb * rinf) * g2;
    const T1 = Tv1 * (sf + sb * rinf);
    const T2 = Tv2 * (sf * rinf + sb);
    const T3 = (rdo[i] * Qss + tdo[i] * Pss) * rinf;
    rsod[i] = (T1 + T2 - T3) / (1 - rinf2);

    const T4 = Tv1 * (1 + rinf);
    const T5 = Tv2 * (1 + rinf);
    const T6 = (rdo[i] * J2ks + tdo[i] * J1ks) * (1 + rinf) * rinf;
    const gammasod = (T4 + T5 - T6) / (1 - rinf2);

    rsos[i] = w * lai * sumint;
    rso[i] = rsos[i] + rsod[i];
    const gammasos = ko * lai * sumint;
    gammaso[i] = gammasos + gammasod;

    // ---- interaction with the background (generalized: bgDir / bgDif) ----
    const bgD = bgDir[i];
    const bgF = bgDif[i];
    let dnDir = 1 - bgD * rdd[i];
    if (dnDir < 1e-36) dnDir = 1e-36;
    let dnDif = 1 - bgF * rdd[i];
    if (dnDif < 1e-36) dnDif = 1e-36;

    rddt[i] = rdd[i] + (tdd[i] * bgF * tdd[i]) / dnDif;
    rsdt[i] = rsd[i] + ((tsd[i] + tss) * bgD * tdd[i]) / dnDir;
    rdot[i] = rdo[i] + (tdd[i] * bgF * (tdo[i] + too)) / dnDif;
    rsodt[i] = (((tss + tsd[i]) * tdo[i] + (tsd[i] + tss * bgD * rdd[i]) * too) * bgD) / dnDir;
    rsost[i] = rso[i] + tsstoo * bgD;
    rsot[i] = rsost[i] + rsodt[i];
  }

  return {
    tss, too, tsstoo: tsstoo!,
    rdd, tdd, rsd, tsd, rdo, tdo, rso, rsos, rsod,
    rddt, rsdt, rdot, rsodt, rsost, rsot,
    gammasdf, gammasdb, gammaso,
  };
}

/** Downsample 1nm spectrum (2101) to a coarser grid for display/storage. */
export function downsample(spec: Float64Array, step: number): number[] {
  const out: number[] = [];
  for (let i = 0; i < spec.length; i += step) out.push(spec[i]);
  return out;
}

export { clamp };
