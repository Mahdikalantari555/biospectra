/**
 * Parameter Catalog (Phase 0 deliverable): every model parameter with its
 * physical range, unit and literature source. Rule #1: no parameter enters
 * the model without a documented source.
 */
export interface CatalogEntry {
  key: string;
  symbol: string;
  nameFa: string;
  nameEn: string;
  unit: string;
  min: number;
  max: number;
  nominal: number;
  group: "leaf" | "canopy" | "sugarcane" | "background" | "weed" | "geometry";
  source: string;
  freeDefault: boolean; // free in the default retrieval LUT?
}

export const PARAMETER_CATALOG: CatalogEntry[] = [
  // ---------------- leaf ----------------
  { key: "N", symbol: "N", nameFa: "پارامتر ساختار مزوفیل", nameEn: "Leaf structure parameter", unit: "–", min: 1.0, max: 2.5, nominal: 1.8, group: "leaf",
    source: "Jacquemoud et al. 1995 (1–2.5); LOTUS/ANGERS range", freeDefault: false },
  { key: "Cab", symbol: "C_ab", nameFa: "کلروفیل a+b برگ", nameEn: "Leaf chlorophyll content", unit: "µg cm⁻²", min: 5, max: 75, nominal: 45, group: "leaf",
    source: "ISPRS LUT 15–45؛ Jacquemoud 1995 (1–100)؛ نیشکر: بازه گسترده‌تر برای تنش/پیری", freeDefault: true },
  { key: "Car", symbol: "C_ar", nameEn: "Carotenoids", nameFa: "کاروتنوئید برگ", unit: "µg cm⁻²", min: 2, max: 15, nominal: 9, group: "leaf",
    source: "نسبت Car≈0.2·Cab (Feret et al. 2017؛ رویه متعارف PROSAIL)", freeDefault: false },
  { key: "CBrown", symbol: "C_brown", nameFa: "رنگدانه‌های قهوه‌ای (پیری)", nameEn: "Brown pigments", unit: "–", min: 0, max: 1, nominal: 0.05, group: "leaf",
    source: "PROSPECT-5b/D (0–1)؛ برای برگ‌های پایینی نیشکر در مرحله رسیدگی", freeDefault: true },
  { key: "Cw", symbol: "C_w (EWT)", nameFa: "ضخامت معادل آب برگ", nameEn: "Equivalent water thickness", unit: "cm", min: 0.004, max: 0.03, nominal: 0.012, group: "leaf",
    source: "MDPI 2025 (نیشکر: 0.01–0.03)؛ Jacquemoud 1995 (0.001–0.1)", freeDefault: true },
  { key: "Cm", symbol: "C_m (LMA)", nameFa: "ماده خشک برگ", nameEn: "Leaf dry matter", unit: "g cm⁻²", min: 0.002, max: 0.016, nominal: 0.008, group: "leaf",
    source: "LOPEX/GSV محدوده عمومی 0.002–0.016", freeDefault: false },
  { key: "ant", symbol: "C_anth", nameFa: "آنتوسیانین", nameEn: "Anthocyanins", unit: "µg cm⁻²", min: 0, max: 40, nominal: 0, group: "leaf",
    source: "PROSPECT-D (Feret et al. 2017)؛ تنش/پیری", freeDefault: false },

  // ---------------- canopy ----------------
  { key: "LAI", symbol: "LAI", nameFa: "شاخص سطح برگ", nameEn: "Leaf area index", unit: "m² m⁻²", min: 0.2, max: 8, nominal: 5, group: "canopy",
    source: "IntechOpen 2024 (نیشکر ۰.۵-۸)؛ Luo 2013 (۰.۶-۲.۳ CI-100)؛ MDPI 2025 (۰.۱-۷)", freeDefault: true },
  { key: "MFIA", symbol: "MFIA", nameFa: "میانگین زاویه تمایل برگ", nameEn: "Mean foliage inclination angle", unit: "°", min: 22, max: 80, nominal: 39, group: "canopy",
    source: "Luo 2013 اندازه‌گیری مرحله‌ای: ۳۱° (رشد سریع) تا ۷۱° (جوانه‌زنی)؛ ±SD ۹-۱۶°", freeDefault: true },
  { key: "hotspot", symbol: "h/c", nameFa: "پارامتر هات‌اسپات", nameEn: "Hot-spot (leaf width / height)", unit: "m m⁻¹", min: 0.005, max: 0.1, nominal: 0.02, group: "canopy",
    source: "عرض برگ نیشکر ۳-۵cm / ارتفاع ۲-۳m؛ Jacquemoud 1995 (0–1)", freeDefault: false },
  { key: "height", symbol: "H_c", nameFa: "ارتفاع تاج‌پوشش", nameEn: "Canopy height", unit: "m", min: 0.3, max: 3.5, nominal: 2.6, group: "canopy",
    source: "مراحل رشد نیشکر ۰.۴-۳m (IntechOpen 2024)", freeDefault: false },

  // ---------------- sugarcane row structure ----------------
  { key: "rowSpacing", symbol: "s_row", nameFa: "فاصله ردیف‌ها", nameEn: "Row spacing", unit: "m", min: 0.9, max: 1.8, nominal: 1.5, group: "sugarcane",
    source: "فلوریدا ۱.۲/۱.۵/۱.۸ (ASA 2017)؛ فوجیان ۱.۱ (Luo 2013)؛ خوزستان متعارف ۱.۴-۱.۸", freeDefault: false },
  { key: "rowWidth", symbol: "w_row", nameFa: "عرض تاج ردیف", nameEn: "Row canopy width", unit: "m", min: 0.1, max: 1.4, nominal: 1.05, group: "sugarcane",
    source: "تابع مرحله رشد؛ بستن ردیف‌ها در پایان پنجه‌زنی [Intech24 T3]", freeDefault: false },
  { key: "rowAzimuth", symbol: "φ_row", nameFa: "آزیموت ردیف‌ها", nameEn: "Row azimuth", unit: "°", min: 0, max: 180, nominal: 0, group: "sugarcane",
    source: "هندسه مزرعه (اختیاری)", freeDefault: false },

  // ---------------- background ----------------
  { key: "soilBrightness", symbol: "α_soil", nameFa: "روشنایی خاک", nameEn: "Soil brightness", unit: "–", min: 0.5, max: 1.8, nominal: 1.0, group: "background",
    source: "Price-style scalar با PROSAIL (Atzberger 2003)", freeDefault: true },
  { key: "soilMoisture", symbol: "SM", nameFa: "رطوبت سطح خاک", nameEn: "Surface soil moisture", unit: "–", min: 0, max: 1, nominal: 0.4, group: "background",
    source: "اختلاط خطی طیف خشک/مرجع 4SAIL", freeDefault: false },
  { key: "trashCover", symbol: "f_trash", nameFa: "پوشش بقایای خشک", nameEn: "Trash blanket cover", unit: "–", min: 0, max: 0.8, nominal: 0.35, group: "background",
    source: "مدیریت راتون/برگ‌سوزی‌نشدن؛ تخمینی — نیازمند اندازه‌گیری محلی", freeDefault: false },
  { key: "stalkShare", symbol: "f_stalk", nameFa: "سهم ساقه در پس‌زمینه", nameEn: "Stalk share of understory", unit: "–", min: 0, max: 0.7, nominal: 0.4, group: "background",
    source: "تقریب مرتبه اول؛ ساقه ۷۰-۸۰٪ زیست‌توده [Intech24]", freeDefault: false },

  // ---------------- weed ----------------
  { key: "weedLAI", symbol: "LAI_weed", nameFa: "LAI لایه علف هرز", nameEn: "Weed layer LAI", unit: "m² m⁻²", min: 0, max: 2.5, nominal: 0.6, group: "weed",
    source: "MDPI 2025 (اثر علف هرز بر بازتاب و LAI نیشکر)", freeDefault: false },

  // ---------------- geometry ----------------
  { key: "sunZenith", symbol: "θ_s", nameFa: "زاویه زنیت خورشید", nameEn: "Solar zenith angle", unit: "°", min: 5, max: 80, nominal: 35, group: "geometry",
    source: "MDPI 2025 (۱۰-۹۰)", freeDefault: false },
  { key: "viewZenith", symbol: "θ_v", nameFa: "زاویه زنیت سنجنده", nameEn: "View zenith angle", unit: "°", min: 0, max: 65, nominal: 7, group: "geometry",
    source: "Sentinel-2 ±20.6° nadir؛ تا ۶۵° در لبه swath", freeDefault: false },
  { key: "skyl", symbol: "s_ky", nameFa: "کسر نور منتشر", nameEn: "Diffuse fraction", unit: "–", min: 0, max: 1, nominal: 0.15, group: "geometry",
    source: "شرایط جو (ورودی SAIL)", freeDefault: false },
];

export function cat(key: string): CatalogEntry {
  const e = PARAMETER_CATALOG.find((x) => x.key === key);
  if (!e) throw new Error("unknown catalog key " + key);
  return e;
}

export const GROUP_LABELS_FA: Record<CatalogEntry["group"], string> = {
  leaf: "A. نوری برگ (PROSPECT-D)",
  canopy: "B. ساختار تاج‌پوشش",
  sugarcane: "B+. هندسه ردیف نیشکر",
  background: "C. خاک و پس‌زمینه",
  weed: "C+. لایه علف هرز",
  geometry: "هندسه تابش/سنجش",
};
