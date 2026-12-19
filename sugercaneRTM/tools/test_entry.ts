/* Headless validation harness: TS implementation vs prosail-Python fixtures. */
import { prospectD } from "../src/model/prospect";
import { fourSail, SailOutput } from "../src/model/sail";
import { campbellLIDF } from "../src/model/lidf";
import { soilSpectrum } from "../src/model/background";
import { LEAF_FIXTURES, CANOPY_FIXTURES, FIXTURE_META } from "../src/data/validationFixtures";
import { runPhysicsChecks } from "../src/model/physicsChecks";

function rmse(a: ArrayLike<number>, b: ArrayLike<number>, stride = 1): number {
  let s = 0, n = 0;
  for (let i = 0; i < b.length; i++) {
    const d = a[i * stride] - b[i];
    s += d * d; n++;
  }
  return Math.sqrt(s / n);
}
function maxabs(a: ArrayLike<number>, b: ArrayLike<number>, stride = 1): number {
  let m = 0;
  for (let i = 0; i < b.length; i++) m = Math.max(m, Math.abs(a[i * stride] - b[i]));
  return m;
}
function mean(a: ArrayLike<number>): number {
  let s = 0;
  for (let i = 0; i < a.length; i++) s += a[i];
  return s / a.length;
}

console.log("Reference:", FIXTURE_META.referencePackage, "|", FIXTURE_META.referenceModel);

let fail = 0;
console.log("\n== LEAF FIXTURES (PROSPECT-D) ==");
let worstLeafR = 0, worstLeafT = 0;
for (const f of LEAF_FIXTURES) {
  const { refl, tran } = prospectD({
    N: f.p.N, Cab: f.p.Cab, Car: f.p.Car, CBrown: f.p.CBrown,
    Cw: f.p.Cw, Cm: f.p.Cm, ant: f.p.ant,
  });
  const rr = rmse(refl, f.R, 5), rt = rmse(tran, f.T, 5);
  const mr = maxabs(refl, f.R, 5), mt = maxabs(tran, f.T, 5);
  worstLeafR = Math.max(worstLeafR, rr); worstLeafT = Math.max(worstLeafT, rt);
  const ok = rr < 1e-5 && rt < 1e-5;
  if (!ok) fail++;
  console.log(`  ${ok ? "PASS" : "FAIL"}  ${f.label.padEnd(20)} RMSE_R=${rr.toExponential(2)} RMSE_T=${rt.toExponential(2)} maxR=${mr.toExponential(2)} maxT=${mt.toExponential(2)}`);
}
console.log(`  worst leaf RMSE: R=${worstLeafR.toExponential(2)}, T=${worstLeafT.toExponential(2)}`);

console.log("\n== CANOPY FIXTURES (FourSAIL) ==");
const streamNames = ["tss","too","tsstoo","rdd","tdd","rsd","tsd","rdo","tdo","rso","rsos","rsod","rddt","rsdt","rdot","rsodt","rsost","rsot","gammasdf","gammasdb","gammaso"] as const;
let worstCanopy = 0, worstMeanDiff = 0;
for (const f of CANOPY_FIXTURES) {
  const p = f.p;
  const leaf = prospectD({ N: p.N, Cab: p.Cab, Car: p.Car, CBrown: p.CBrown, Cw: p.Cw, Cm: p.Cm, ant: p.ant });
  const bg = soilSpectrum({ brightness: p.soilBrightness, moisture: 1 - p.psoil });
  const out: SailOutput = fourSail({
    rho: leaf.refl, tau: leaf.tran, lidf: campbellLIDF(p.MFIA), lai: p.LAI,
    hotspot: p.hspot, tts: p.tts, tto: p.tto, psi: p.psi, bgDir: bg, bgDif: bg,
  });
  const r1 = rmse(out.rsot, f.rsot5, 5);
  const r2 = rmse(out.rsdt, f.rsdt5, 5);
  const r3 = rmse(out.rddt, f.rddt10, 10);
  const r4 = rmse(out.rdot, f.rdot10, 10);
  // means of all 21 streams
  let md = 0;
  for (const name of streamNames) {
    const v = out[name];
    const m = typeof v === "number" ? v : mean(v);
    md = Math.max(md, Math.abs(m - f.means[name]));
  }
  const worst = Math.max(r1, r2, r3, r4);
  worstCanopy = Math.max(worstCanopy, worst);
  worstMeanDiff = Math.max(worstMeanDiff, md);
  const ok = worst < 1e-4 && md < 1e-5;
  if (!ok) fail++;
  console.log(`  ${ok ? "PASS" : "FAIL"}  ${f.label.padEnd(24)} rsot=${r1.toExponential(2)} rsdt=${r2.toExponential(2)} rddt=${r3.toExponential(2)} rdot=${r4.toExponential(2)} maxStreamMeanΔ=${md.toExponential(2)}`);
}
console.log(`  worst canopy RMSE=${worstCanopy.toExponential(2)}, worst stream-mean diff=${worstMeanDiff.toExponential(2)}`);

console.log("\n== PHYSICS INVARIANTS ==");
for (const c of runPhysicsChecks()) {
  if (!c.pass) fail++;
  console.log(`  ${c.pass ? "PASS" : "FAIL"}  [${c.id}] ${c.titleFa} — ${c.detailFa}: ${c.value} (${c.threshold})`);
}

// timing
{
  const leaf = prospectD({ N: 1.8, Cab: 45, Car: 9, CBrown: 0.05, Cw: 0.012, Cm: 0.008 });
  const bg = soilSpectrum({ brightness: 1, moisture: 0.5 });
  const t0 = Date.now();
  const ITER = 50;
  for (let i = 0; i < ITER; i++) {
    fourSail({ rho: leaf.refl, tau: leaf.tran, lidf: campbellLIDF(45), lai: 3 + i * 0.01, hotspot: 0.02, tts: 35, tto: 15, psi: 90, bgDir: bg, bgDif: bg });
  }
  const ms = (Date.now() - t0) / ITER;
  console.log(`\nTiming: fourSail ≈ ${ms.toFixed(2)} ms/run (1nm full grid)`);
  const t1 = Date.now();
  for (let i = 0; i < ITER; i++) prospectD({ N: 1.8 + i * 0.001, Cab: 45, Car: 9, CBrown: 0.05, Cw: 0.012, Cm: 0.008 });
  console.log(`Timing: prospectD ≈ ${((Date.now() - t1) / ITER).toFixed(2)} ms/run`);
}

console.log(fail === 0 ? "\nALL CHECKS PASSED ✅" : `\n${fail} CHECK(S) FAILED ❌`);
process.exit(fail === 0 ? 0 : 1);
