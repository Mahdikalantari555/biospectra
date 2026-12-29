/**
 * Physical invariant checks — "physics sanity" tests that a radiative
 * transfer implementation must satisfy regardless of any field data:
 *
 *  P1  Leaf energy conservation:      R(λ) + T(λ) ≤ 1  (strictly < 1 with absorption)
 *  P2  Canopy energy conservation:    BHR ≤ 1
 *  P3  Helmholtz reciprocity:         BRF(θs,θv,ψ) = BRF(θv,θs,ψ)
 *  P4  Hot-spot peak:                 retro-illumination (ψ=0, θv=θs) ≥ away geometry
 *  P5  Background asymptote:          soil influence → 0 as LAI → ∞
 *  P6  Transparency limit:            LAI=0 ⇒ scene reflectance = background
 *  P7  Water monotonicity:            R(1450nm), R(1940nm) strictly decreasing in EWT
 *  P8  Chlorophyll monotonicity:      R(670nm) decreasing in Cab
 *  P9  Row module azimuth symmetry:   identical geometry ⇒ identical output
 */
import { prospectD } from "./prospect";
import { fourSail } from "./sail";
import { campbellLIDF } from "./lidf";
import { simulateSugarcane, SugarcaneRTMParams } from "./sugarcaneRTM";
import { soilSpectrum } from "./background";

export interface CheckResult {
  id: string;
  titleFa: string;
  detailFa: string;
  pass: boolean;
  value: string;
  threshold: string;
}

const wlIndex = (lam: number) => lam - 400;

export function runPhysicsChecks(): CheckResult[] {
  const out: CheckResult[] = [];

  // P1 leaf energy conservation
  {
    let worst = -Infinity;
    for (const [N, Cab, Cw, Cm, CB] of [
      [1.2, 60, 0.03, 0.015, 0], [1.5, 40, 0.01, 0.009, 0], [2.5, 0, 0.004, 0.002, 1],
      [1.8, 20, 0.006, 0.011, 0.4], [1.05, 100, 0.02, 0.009, 0],
    ] as const) {
      const { refl, tran } = prospectD({ N, Cab, Car: 0.2 * Cab, CBrown: CB, Cw, Cm });
      for (let i = 0; i < refl.length; i++) worst = Math.max(worst, refl[i] + tran[i]);
    }
    out.push({
      id: "P1", titleFa: "بقای انرژی برگ", detailFa: "بیشینه R+T در تمام طول‌موج‌ها و ۵ پیکربندی برگ",
      pass: worst <= 1 + 1e-9, value: worst.toFixed(6), threshold: "≤ 1",
    });
  }

  // P2 canopy energy conservation (BHR)
  {
    const leaf = prospectD({ N: 1.8, Cab: 45, Car: 9, CBrown: 0, Cw: 0.012, Cm: 0.008 });
    const bg = soilSpectrum({ brightness: 1.2, moisture: 0.3 });
    const s = fourSail({
      rho: leaf.refl, tau: leaf.tran, lidf: campbellLIDF(45), lai: 4,
      hotspot: 0.02, tts: 35, tto: 20, psi: 90, bgDir: bg, bgDif: bg,
    });
    let worst = -Infinity;
    for (let i = 0; i < s.rddt.length; i++) worst = Math.max(worst, s.rddt[i]);
    out.push({
      id: "P2", titleFa: "بقای انرژی تاج‌پوشش", detailFa: "بیشینه BHR (بازتاب نیم‌کره‌ای دوطرفه)",
      pass: worst <= 1 + 1e-9, value: worst.toFixed(6), threshold: "≤ 1",
    });
  }

  // P3 reciprocity
  {
    const leaf = prospectD({ N: 1.8, Cab: 45, Car: 9, CBrown: 0.05, Cw: 0.012, Cm: 0.008 });
    const bg = soilSpectrum({ brightness: 1.0, moisture: 0.5 });
    const lidf = campbellLIDF(42);
    const A = fourSail({ rho: leaf.refl, tau: leaf.tran, lidf, lai: 3, hotspot: 0.03, tts: 30, tto: 45, psi: 70, bgDir: bg, bgDif: bg });
    const B = fourSail({ rho: leaf.refl, tau: leaf.tran, lidf, lai: 3, hotspot: 0.03, tts: 45, tto: 30, psi: 70, bgDir: bg, bgDif: bg });
    let worst = 0;
    for (let i = 0; i < A.rsot.length; i++) worst = Math.max(worst, Math.abs(A.rsot[i] - B.rsot[i]));
    out.push({
      id: "P3", titleFa: "اصل تقارن هلمهولتز", detailFa: "بیشینه اختلاف BRF با جابه‌جایی زاویه خورشید/سنجنده (۳۰°↔۴۵°)",
      pass: worst < 1e-9, value: worst.toExponential(2), threshold: "< 1e-9",
    });
  }

  // P4 hot spot
  {
    const leaf = prospectD({ N: 1.8, Cab: 45, Car: 9, CBrown: 0, Cw: 0.012, Cm: 0.008 });
    const bg = soilSpectrum({ brightness: 1.0, moisture: 0.5 });
    const common = { rho: leaf.refl, tau: leaf.tran, lidf: campbellLIDF(50), lai: 3, hotspot: 0.08, tts: 35, bgDir: bg, bgDif: bg };
    const hot = fourSail({ ...common, tto: 35, psi: 0 });
    const away = fourSail({ ...common, tto: 35, psi: 180 });
    const i = wlIndex(850);
    out.push({
      id: "P4", titleFa: "اوج هات‌اسپات", detailFa: `بازتاب ۸۵۰nm در حالت پس‌روشنایی (${hot.rsot[i].toFixed(4)}) ≥ دور از آن (${away.rsot[i].toFixed(4)})`,
      pass: hot.rsot[i] >= away.rsot[i] - 1e-12, value: hot.rsot[i].toFixed(4) + " vs " + away.rsot[i].toFixed(4), threshold: "hot ≥ away",
    });
  }

  // P5 soil influence vanishes at high LAI
  {
    const leaf = prospectD({ N: 1.8, Cab: 45, Car: 9, CBrown: 0, Cw: 0.012, Cm: 0.008 });
    const bgA = soilSpectrum({ brightness: 0.6, moisture: 0.8 });
    const bgB = soilSpectrum({ brightness: 1.6, moisture: 0.1 });
    const diffAt = (lai: number) => {
      const A = fourSail({ rho: leaf.refl, tau: leaf.tran, lidf: campbellLIDF(45), lai, hotspot: 0.02, tts: 35, tto: 15, psi: 90, bgDir: bgA, bgDif: bgA });
      const B = fourSail({ rho: leaf.refl, tau: leaf.tran, lidf: campbellLIDF(45), lai, hotspot: 0.02, tts: 35, tto: 15, psi: 90, bgDir: bgB, bgDif: bgB });
      let w = 0;
      for (let i = 0; i < A.rsot.length; i++) w = Math.max(w, Math.abs(A.rsot[i] - B.rsot[i]));
      return w;
    };
    const d1 = diffAt(1.5), d8 = diffAt(8);
    out.push({
      id: "P5", titleFa: "محدوده مجانبی خاک", detailFa: `اختلاف خاک روشن/تیره: LAI=1.5 → ${d1.toFixed(4)} ؛ LAI=8 → ${d8.toFixed(4)}`,
      pass: d8 < 0.05 * d1 && d8 < 0.01, value: `نسبت ${((d8 / d1) * 100).toFixed(1)}٪`, threshold: "< 5٪ و < 0.01",
    });
  }

  // P6 transparency limit
  {
    const p: SugarcaneRTMParams = {
      leaf: { N: 1.8, Cab: 45, Car: 9, CBrown: 0, Cw: 0.012, Cm: 0.008 },
      canopy: { LAI: 0, MFIA: 45, height: 2.5, hotspot: 0.02 },
      soil: { brightness: 1.1, moisture: 0.3 },
      understory: { enabled: false, trashCover: 0, stalkShare: 0 },
      row: { enabled: false, spacing: 1.5, canopyWidth: 1, height: 2.5, azimuth: 0 },
      weed: { enabled: false, LAI: 0, MFIA: 32, height: 0.3, Cab: 32, Cw: 0.012, Cm: 0.006, CBrown: 0 },
      geo: { sunZenith: 35, sunAzimuth: 150, viewZenith: 10, viewAzimuth: 90, skyl: 0.2 },
    };
    const r = simulateSugarcane(p);
    const bg = soilSpectrum(p.soil);
    let worst = 0;
    for (let i = 0; i < r.sdr.length; i++) worst = Math.max(worst, Math.abs(r.sdr[i] - bg[i]));
    out.push({
      id: "P6", titleFa: "حد شفافیت", detailFa: "با LAI=0 و بدون لایه‌ها، بازتاب صحنه = بازتاب خاک",
      pass: worst < 1e-12, value: worst.toExponential(2), threshold: "< 1e-12",
    });
  }

  // P7 water monotonicity at 1450 / 1940 nm
  {
    let mono = true;
    const i1 = wlIndex(1450), i2 = wlIndex(1940);
    let prev1 = Infinity, prev2 = Infinity;
    for (const cw of [0.002, 0.005, 0.01, 0.015, 0.02, 0.03, 0.05]) {
      const { refl } = prospectD({ N: 1.8, Cab: 45, Car: 9, CBrown: 0, Cw: cw, Cm: 0.008 });
      if (refl[i1] >= prev1 || refl[i2] >= prev2) mono = false;
      prev1 = refl[i1]; prev2 = refl[i2];
    }
    out.push({
      id: "P7", titleFa: "یکنوایی آب", detailFa: "کاهش بازتاب برگ در ۱۴۵۰ و ۱۹۴۰nm با افزایش EWT",
      pass: mono, value: mono ? "یکنوا ↓" : "نقض شد", threshold: "یکنوا",
    });
  }

  // P8 chlorophyll monotonicity at 670 nm
  {
    let mono = true;
    const i = wlIndex(670);
    let prev = Infinity;
    for (const cab of [0, 5, 10, 20, 40, 60, 80]) {
      const { refl } = prospectD({ N: 1.8, Cab: cab, Car: 0.2 * cab, CBrown: 0, Cw: 0.012, Cm: 0.008 });
      if (refl[i] >= prev) mono = false;
      prev = refl[i];
    }
    out.push({
      id: "P8", titleFa: "یکنوایی کلروفیل", detailFa: "کاهش بازتاب ۶۷۰nm با افزایش Cab",
      pass: mono, value: mono ? "یکنوا ↓" : "نقض شد", threshold: "یکنوا",
    });
  }

  // P9 row module determinism / symmetry
  {
    const p = {
      leaf: { N: 1.8, Cab: 45, Car: 9, CBrown: 0, Cw: 0.012, Cm: 0.008 },
      canopy: { LAI: 2, MFIA: 50, height: 1.5, hotspot: 0.03 },
      soil: { brightness: 1.0, moisture: 0.4 },
      understory: { enabled: true, trashCover: 0.3, stalkShare: 0.3 },
      row: { enabled: true, spacing: 1.5, canopyWidth: 0.8, height: 1.5, azimuth: 20 },
      weed: { enabled: false, LAI: 0, MFIA: 32, height: 0.3, Cab: 32, Cw: 0.012, Cm: 0.006, CBrown: 0 },
      geo: { sunZenith: 40, sunAzimuth: 110, viewZenith: 25, viewAzimuth: 60, skyl: 0.15 },
    } as SugarcaneRTMParams;
    const pSym = JSON.parse(JSON.stringify(p)) as SugarcaneRTMParams;
    // mirror scene: rotate all azimuths by +90° — row factors must be identical
    pSym.row.azimuth += 90; pSym.geo.sunAzimuth += 90; pSym.geo.viewAzimuth += 90;
    const A = simulateSugarcane(p);
    const B = simulateSugarcane(pSym);
    let worst = 0;
    for (let i = 0; i < A.sdr.length; i++) worst = Math.max(worst, Math.abs(A.sdr[i] - B.sdr[i]));
    out.push({
      id: "P9", titleFa: "تقارن آزیموتی صحنه ردیفی", detailFa: "چرخش کل هندسه (۹۰°) نباید خروجی را تغییر دهد",
      pass: worst < 1e-12, value: worst.toExponential(2), threshold: "< 1e-12",
    });
  }

  return out;
}
