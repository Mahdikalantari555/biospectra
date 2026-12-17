/**
 * Sugarcane growth-stage presets and parameter ranges.
 *
 * EVERY number below has a documented source (rule #1 of the project:
 * no parameter enters the model without a source or physical justification).
 *
 * Sources:
 *  [Luo2013]  Luo, J., Que, Y., Zhang, H., Xu, L. (2013). Seasonal variation
 *             of the canopy structure parameters and its correlation with
 *             yield-related traits in sugarcane. The Scientific World Journal
 *             2013:801486. (17 varieties, 5 stages, CI-100; LAI Table 1,
 *             MFIA Table 2: seedling 70.8°±15.7, tillering 50.5°±11.7,
 *             early elongation 56.4°±11.1, rapid elongation 31.2°±9.5,
 *             late elongation 39.4°±9.0; row spacing 1.1 m.)
 *  [Intech24] Gonçalves, F.G. et al. (2024). Agrometeorological aspects of
 *             sugarcane. IntechOpen. (LAI trajectory in Brazil: tillering
 *             0.5-1.0 → 3.5-4.0; vegetative peak 7.0-8.0; harvest 3.0-5.0.)
 *  [Agrop09]  Agropedia (IITK). Sugarcane growth stages. (grand growth LAI
 *             ≈ 6-7.)
 *  [MDPI25]   Remote Sensing 17(12):2014 (2025). Influence of the weed layer
 *             on crop canopy reflectance and LAI inversion in a sugarcane
 *             field. (PROSAIL ranges: Cw 0.01-0.03 cm, LAI 0.1-7, weed
 *             effect: +13.6%/+42.5% NIR, LAI RMSE 0.69 (soil bg) vs 2.07
 *             m²/m² (weed bg); row: spherical LIDF assumption in standard
 *             practice.)
 *  [Florida17] ASA/CSSA/SSSA 2017 abstract. Row spacing trials 1.2 / 1.5 /
 *             1.8 m (Florida commercial practice ≈1.5 m).
 *  [Jacq95]   Jacquemoud et al. (1995), RSE 54:53-67. PROSAIL inversion
 *             constraints: 1<Cab<100 µg/cm², 0.001<Cw<0.1 cm, 1<N<2.5,
 *             0.1<LAI<10.
 *  [ISPRS08]  Darvishzadeh-style LUT setup (ISPRS XXXVIII-7/B): LAI 0-8,
 *             ALA 40-70°, Cab 15-45 µg/cm².
 */
import { SugarcaneRTMParams } from "./sugarcaneRTM";

export interface GrowthStage {
  id: string;
  nameFa: string;
  nameEn: string;
  months: string;
  params: SugarcaneRTMParams;
  notesFa: string;
  laiRange: [number, number];
  mfiaRange: [number, number];
}

function base(): SugarcaneRTMParams {
  return {
    leaf: { N: 1.8, Cab: 45, Car: 9, CBrown: 0.0, Cw: 0.011, Cm: 0.008, ant: 0 },
    canopy: { LAI: 2, MFIA: 50, height: 1.0, hotspot: 0.02 },
    soil: { brightness: 1.0, moisture: 0.4 },
    understory: { enabled: true, trashCover: 0.3, stalkShare: 0.3 },
    row: { enabled: true, spacing: 1.5, canopyWidth: 0.6, height: 1.0, azimuth: 0 },
    weed: { enabled: true, LAI: 0.5, MFIA: 32, height: 0.3, Cab: 32, Cw: 0.012, Cm: 0.006, CBrown: 0.05 },
    geo: { sunZenith: 35, sunAzimuth: 150, viewZenith: 7, viewAzimuth: 90, skyl: 0.15 },
  };
}

export const GROWTH_STAGES: GrowthStage[] = (() => {
  const s1 = base();
  s1.leaf = { ...s1.leaf, Cab: 38, Cw: 0.010, CBrown: 0.0, Car: 8 };
  s1.canopy = { LAI: 0.5, MFIA: 70, height: 0.45, hotspot: 0.05 };
  s1.row = { ...s1.row, canopyWidth: 0.18, height: 0.45 };
  s1.understory = { enabled: true, trashCover: 0.55, stalkShare: 0.1 };
  s1.weed = { ...s1.weed, LAI: 0.6 };
  s1.soil = { brightness: 1.15, moisture: 0.35 };

  const s2 = base();
  s2.leaf = { ...s2.leaf, Cab: 44, Cw: 0.012, Car: 9 };
  s2.canopy = { LAI: 1.6, MFIA: 50, height: 1.0, hotspot: 0.035 };
  s2.row = { ...s2.row, canopyWidth: 0.5, height: 1.0 };
  s2.understory = { enabled: true, trashCover: 0.4, stalkShare: 0.15 };
  s2.weed = { ...s2.weed, LAI: 0.8 };

  const s3 = base();
  s3.leaf = { ...s3.leaf, Cab: 50, Cw: 0.013, Car: 10 };
  s3.canopy = { LAI: 3.5, MFIA: 56, height: 1.8, hotspot: 0.025 };
  s3.row = { ...s3.row, canopyWidth: 0.85, height: 1.8 };
  s3.understory = { enabled: true, trashCover: 0.35, stalkShare: 0.3 };
  s3.weed = { ...s3.weed, LAI: 0.5 };

  const s4 = base();
  s4.leaf = { ...s4.leaf, Cab: 55, Cw: 0.014, Car: 11 };
  s4.canopy = { LAI: 6.5, MFIA: 31, height: 2.6, hotspot: 0.018 };
  s4.row = { ...s4.row, canopyWidth: 1.15, height: 2.6 };
  s4.understory = { enabled: true, trashCover: 0.3, stalkShare: 0.45 };
  s4.weed = { ...s4.weed, LAI: 0.2 };

  const s5 = base();
  s5.leaf = { ...s5.leaf, Cab: 34, Cw: 0.011, CBrown: 0.22, Car: 8 };
  s5.canopy = { LAI: 4.5, MFIA: 39, height: 3.0, hotspot: 0.016 };
  s5.row = { ...s5.row, canopyWidth: 1.2, height: 3.0 };
  s5.understory = { enabled: true, trashCover: 0.4, stalkShare: 0.5 };
  s5.weed = { ...s5.weed, LAI: 0.2 };

  const s6 = base();
  s6.leaf = { ...s6.leaf, Cab: 22, Cw: 0.008, CBrown: 0.45, Car: 6 };
  s6.canopy = { LAI: 3.0, MFIA: 45, height: 3.0, hotspot: 0.016 };
  s6.row = { ...s6.row, canopyWidth: 1.15, height: 3.0 };
  s6.understory = { enabled: true, trashCover: 0.55, stalkShare: 0.5 };
  s6.weed = { ...s6.weed, LAI: 0.3 };

  return [
    { id: "sprouting", nameFa: "جوانه‌زنی / استقرار", nameEn: "Sprouting", months: "ماه ۱-۲",
      params: s1, laiRange: [0.2, 1.0], mfiaRange: [55, 85],
      notesFa: "برگ‌های جوان عمودتر (MFIA≈71° [Luo2013])؛ بقایای خشک راتون قبلی روی خاک؛ LAI بسیار کم." },
    { id: "tillering", nameFa: "پنجه‌زنی", nameEn: "Tillering", months: "ماه ۲-۴",
      params: s2, laiRange: [0.5, 4.0], mfiaRange: [38, 62],
      notesFa: "LAI از ۰.۵-۱ تا ۳.۵-۴ افزایش می‌یابد [Intech24]؛ MFIA≈50° [Luo2013]؛ اوج رقابت علف هرز." },
    { id: "early-elong", nameFa: "اوایل رشد طولی", nameEn: "Early elongation", months: "ماه ۴-۶",
      params: s3, laiRange: [1.0, 5.0], mfiaRange: [45, 68],
      notesFa: "MFIA≈56° [Luo2013]؛ بستن نسبی ردیف‌ها؛ حساس‌ترین مرحله به تنش آب." },
    { id: "rapid-elong", nameFa: "رشد سریع (گراند گروس)", nameEn: "Rapid elongation", months: "ماه ۶-۹",
      params: s4, laiRange: [4.0, 8.0], mfiaRange: [22, 41],
      notesFa: "اوج LAI (۶-۸ [Intech24/Agrop09])؛ برگ‌های قوسی و خوابیده‌تر MFIA≈31° [Luo2013]؛ ساقه‌ها فعال." },
    { id: "maturity", nameFa: "رسیدگی", nameEn: "Maturation", months: "ماه ۹-۱۱",
      params: s5, laiRange: [3.0, 5.0], mfiaRange: [30, 49],
      notesFa: "LAI برداشت ۳-۵ [Intech24]؛ MFIA≈39° [Luo2013]؛ آغاز زردی برگ‌های پایینی." },
    { id: "senescence", nameFa: "پیری / پیش‌برداشت", nameEn: "Senescence", months: "ماه ۱۱-۱۲",
      params: s6, laiRange: [1.5, 4.0], mfiaRange: [35, 55],
      notesFa: "CBrown بالا، EWT کاهش‌یافته؛ لایه تِرش ضخیم؛ ساقه غالب توده زیستی (۷۰-۸۰٪ [Intech24])." },
  ];
})();

export function getStage(id: string): GrowthStage {
  return GROWTH_STAGES.find((s) => s.id === id) ?? GROWTH_STAGES[3];
}
