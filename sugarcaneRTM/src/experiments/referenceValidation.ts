/**
 * Experiment E1 — Reference validation.
 * Compares the TypeScript implementation against reference outputs computed
 * with the `prosail` v2.0.5 Python package (PROSPECT-D + FourSAIL), plus the
 * physical invariant checks P1-P9.
 */
import { prospectD } from "../model/prospect";
import { fourSail } from "../model/sail";
import { campbellLIDF } from "../model/lidf";
import { soilSpectrum } from "../model/background";
import { LEAF_FIXTURES, CANOPY_FIXTURES, FIXTURE_META } from "../data/validationFixtures";
import { runPhysicsChecks, CheckResult } from "../model/physicsChecks";

export interface LeafValidationRow {
  label: string;
  rmseR: number;
  rmseT: number;
  maxR: number;
  maxT: number;
  pass: boolean;
}
export interface CanopyValidationRow {
  label: string;
  rmseRsot: number;
  rmseRsdt: number;
  rmseRddt: number;
  rmseRdot: number;
  maxStreamMeanDelta: number;
  pass: boolean;
}
export interface E1Result {
  meta: typeof FIXTURE_META;
  leaf: LeafValidationRow[];
  canopy: CanopyValidationRow[];
  physics: CheckResult[];
  worstLeafRMSE: number;
  worstCanopyRMSE: number;
  worstStreamMean: number;
  allPass: boolean;
  timingMs: number;
}

function rmseStride(a: ArrayLike<number>, b: number[], stride: number): number {
  let s = 0;
  for (let i = 0; i < b.length; i++) s += (a[i * stride] - b[i]) ** 2;
  return Math.sqrt(s / b.length);
}
function maxAbsStride(a: ArrayLike<number>, b: number[], stride: number): number {
  let m = 0;
  for (let i = 0; i < b.length; i++) m = Math.max(m, Math.abs(a[i * stride] - b[i]));
  return m;
}
function meanArr(a: ArrayLike<number>): number {
  let s = 0;
  for (let i = 0; i < a.length; i++) s += a[i];
  return s / a.length;
}

const STREAM_NAMES = ["tss","too","tsstoo","rdd","tdd","rsd","tsd","rdo","tdo","rso","rsos","rsod","rddt","rsdt","rdot","rsodt","rsost","rsot","gammasdf","gammasdb","gammaso"] as const;

export function runE1(): E1Result {
  const t0 = performance.now();
  const leaf: LeafValidationRow[] = [];
  let worstLeaf = 0;
  for (const f of LEAF_FIXTURES) {
    const { refl, tran } = prospectD({
      N: f.p.N, Cab: f.p.Cab, Car: f.p.Car, CBrown: f.p.CBrown,
      Cw: f.p.Cw, Cm: f.p.Cm, ant: f.p.ant,
    });
    const rr = rmseStride(refl, f.R, 5);
    const rt = rmseStride(tran, f.T, 5);
    const row: LeafValidationRow = {
      label: f.label, rmseR: rr, rmseT: rt,
      maxR: maxAbsStride(refl, f.R, 5), maxT: maxAbsStride(tran, f.T, 5),
      pass: rr < 1e-5 && rt < 1e-5,
    };
    worstLeaf = Math.max(worstLeaf, rr, rt);
    leaf.push(row);
  }

  const canopy: CanopyValidationRow[] = [];
  let worstCanopy = 0, worstStream = 0;
  for (const f of CANOPY_FIXTURES) {
    const p = f.p;
    const l = prospectD({ N: p.N, Cab: p.Cab, Car: p.Car, CBrown: p.CBrown, Cw: p.Cw, Cm: p.Cm, ant: p.ant });
    const bg = soilSpectrum({ brightness: p.soilBrightness, moisture: 1 - p.psoil });
    const out = fourSail({
      rho: l.refl, tau: l.tran, lidf: campbellLIDF(p.MFIA), lai: p.LAI,
      hotspot: p.hspot, tts: p.tts, tto: p.tto, psi: p.psi, bgDir: bg, bgDif: bg,
    });
    const r1 = rmseStride(out.rsot, f.rsot5, 5);
    const r2 = rmseStride(out.rsdt, f.rsdt5, 5);
    const r3 = rmseStride(out.rddt, f.rddt10, 10);
    const r4 = rmseStride(out.rdot, f.rdot10, 10);
    let md = 0;
    for (const name of STREAM_NAMES) {
      const v = out[name];
      const m = typeof v === "number" ? v : meanArr(v);
      md = Math.max(md, Math.abs(m - f.means[name]));
    }
    worstCanopy = Math.max(worstCanopy, r1, r2, r3, r4);
    worstStream = Math.max(worstStream, md);
    canopy.push({
      label: f.label, rmseRsot: r1, rmseRsdt: r2, rmseRddt: r3, rmseRdot: r4,
      maxStreamMeanDelta: md, pass: Math.max(r1, r2, r3, r4) < 1e-4 && md < 1e-5,
    });
  }

  const physics = runPhysicsChecks();
  const allPass =
    leaf.every((r) => r.pass) && canopy.every((r) => r.pass) && physics.every((c) => c.pass);

  return {
    meta: FIXTURE_META, leaf, canopy, physics,
    worstLeafRMSE: worstLeaf, worstCanopyRMSE: worstCanopy, worstStreamMean: worstStream,
    allPass, timingMs: performance.now() - t0,
  };
}
