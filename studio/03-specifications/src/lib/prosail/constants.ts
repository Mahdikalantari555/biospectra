export const MODEL_VERSION = "PROSPECT-5B + 4SAIL v1.0";
export const SRF_VERSION = "ESA S2A-MSI SRF v3.2 (analytical bandpass)";

/** Internal spectral wavelength grid: 400..2500 nm at 5 nm step (421 points). */
export const WL_START = 400;
export const WL_END = 2500;
export const WL_STEP = 5;
export const N_WAVELENGTHS = (WL_END - WL_START) / WL_STEP + 1; // 421

export const WAVELENGTHS: Float64Array = Float64Array.from(
  { length: N_WAVELENGTHS },
  (_, i) => WL_START + i * WL_STEP
);

export type ParamKey =
  | "N"
  | "Cab"
  | "Car"
  | "Cw"
  | "Cm"
  | "LAI"
  | "ALA"
  | "hspot"
  | "psoil"
  | "tts"
  | "tto"
  | "psi";

export type ConstraintMode = "fixed" | "bounded" | "prior";

export type InversionAlgorithm =
  | "bounded_nls"
  | "de"
  | "dual_annealing"
  | "lut"
  | "hybrid";

export type ObjectiveType = "rmse" | "wls" | "regularized";

export type SamplingMethod = "random" | "grid" | "lhs";

export interface ParameterSpec {
  key: ParamKey;
  symbol: string;
  labelFa: string;
  labelEn: string;
  unit: string;
  min: number;
  max: number;
  defaultVal: number;
  step: number;
  priorMean: number;
  priorStd: number;
  defaultMode: ConstraintMode;
  category: "leaf" | "canopy" | "soil" | "geometry";
  noteFa: string;
}

export const PARAMETER_SPECS: ParameterSpec[] = [
  {
    key: "N",
    symbol: "N",
    labelFa: "پارامتر ساختار برگ",
    labelEn: "Leaf Structure Parameter",
    unit: "unitless",
    min: 1.0,
    max: 3.5,
    defaultVal: 1.5,
    step: 0.05,
    priorMean: 1.6,
    priorStd: 0.35,
    defaultMode: "bounded",
    category: "leaf",
    noteFa: "تعداد لایه‌های میان‌برگ و پاشش داخلی برگ",
  },
  {
    key: "Cab",
    symbol: "Cab",
    labelFa: "کلروفیل a+b",
    labelEn: "Chlorophyll a+b",
    unit: "μg/cm²",
    min: 0.0,
    max: 100.0,
    defaultVal: 42.0,
    step: 1.0,
    priorMean: 42.0,
    priorStd: 18.0,
    defaultMode: "bounded",
    category: "leaf",
    noteFa: "عامل اصلی جذب در محدوده مرئی و لبه قرمز",
  },
  {
    key: "Car",
    symbol: "Car",
    labelFa: "کاروتنوئیدها",
    labelEn: "Carotenoids",
    unit: "μg/cm²",
    min: 0.0,
    max: 25.0,
    defaultVal: 8.5,
    step: 0.5,
    priorMean: 8.5,
    priorStd: 4.0,
    defaultMode: "prior",
    category: "leaf",
    noteFa: "جذب در ناحیه آبی-سبز (400–520 nm)",
  },
  {
    key: "Cw",
    symbol: "EWT (Cw)",
    labelFa: "ضخامت معادل آب برگ",
    labelEn: "Equivalent Water Thickness",
    unit: "cm",
    min: 0.0005,
    max: 0.05,
    defaultVal: 0.015,
    step: 0.0005,
    priorMean: 0.016,
    priorStd: 0.01,
    defaultMode: "bounded",
    category: "leaf",
    noteFa: "هدف اصلی تخمین (1 cm = 10 mm = 10,000 g/m²)",
  },
  {
    key: "Cm",
    symbol: "Cm",
    labelFa: "ماده خشک برگ",
    labelEn: "Dry Matter Content (LMA)",
    unit: "g/cm²",
    min: 0.001,
    max: 0.02,
    defaultVal: 0.0055,
    step: 0.0005,
    priorMean: 0.0055,
    priorStd: 0.003,
    defaultMode: "prior",
    category: "leaf",
    noteFa: "هم‌خطی طیفی با Cw در باندهای SWIR",
  },
  {
    key: "LAI",
    symbol: "LAI",
    labelFa: "شاخص سطح برگ",
    labelEn: "Leaf Area Index",
    unit: "m²/m²",
    min: 0.05,
    max: 8.0,
    defaultVal: 3.2,
    step: 0.1,
    priorMean: 3.0,
    priorStd: 1.5,
    defaultMode: "bounded",
    category: "canopy",
    noteFa: "سطح کل برگ در واحد سطح زمین",
  },
  {
    key: "ALA",
    symbol: "ALA",
    labelFa: "زاویه میانگین برگ",
    labelEn: "Average Leaf Angle",
    unit: "deg",
    min: 10,
    max: 80,
    defaultVal: 50,
    step: 1,
    priorMean: 50,
    priorStd: 15,
    defaultMode: "prior",
    category: "canopy",
    noteFa: "توزیع زاویه تمایل برگ‌ها (Campbell LIDF)",
  },
  {
    key: "hspot",
    symbol: "Hotspot",
    labelFa: "پارامتر نقطه داغ",
    labelEn: "Hotspot Size Parameter",
    unit: "unitless",
    min: 0.001,
    max: 0.5,
    defaultVal: 0.05,
    step: 0.005,
    priorMean: 0.05,
    priorStd: 0.04,
    defaultMode: "fixed",
    category: "canopy",
    noteFa: "نسبت اندازه برگ به ارتفاع تاج پوشش",
  },
  {
    key: "psoil",
    symbol: "psoil",
    labelFa: "ضریب روشنایی خاک",
    labelEn: "Soil Brightness Factor",
    unit: "0–1",
    min: 0.0,
    max: 1.0,
    defaultVal: 0.5,
    step: 0.05,
    priorMean: 0.5,
    priorStd: 0.25,
    defaultMode: "bounded",
    category: "soil",
    noteFa: "0 = خاک مرطوب تیره، 1 = خاک خشک روشن",
  },
  {
    key: "tts",
    symbol: "tts",
    labelFa: "زاویه زنیت خورشید",
    labelEn: "Solar Zenith Angle",
    unit: "deg",
    min: 0,
    max: 80,
    defaultVal: 30,
    step: 1,
    priorMean: 30,
    priorStd: 5,
    defaultMode: "fixed",
    category: "geometry",
    noteFa: "از فراداده تصویر Sentinel-2",
  },
  {
    key: "tto",
    symbol: "tto",
    labelFa: "زاویه زنیت سنجنده",
    labelEn: "Observer Zenith Angle",
    unit: "deg",
    min: 0,
    max: 70,
    defaultVal: 5,
    step: 1,
    priorMean: 5,
    priorStd: 3,
    defaultMode: "fixed",
    category: "geometry",
    noteFa: "زاویه دید نزدیک به نادیر در Sentinel-2",
  },
  {
    key: "psi",
    symbol: "psi",
    labelFa: "زاویه آزیموت نسبی",
    labelEn: "Relative Azimuth Angle",
    unit: "deg",
    min: 0,
    max: 180,
    defaultVal: 90,
    step: 5,
    priorMean: 90,
    priorStd: 20,
    defaultMode: "fixed",
    category: "geometry",
    noteFa: "اختلاف آزیموت خورشید و سنجنده",
  },
];

export const PARAM_SPEC_MAP: Record<ParamKey, ParameterSpec> = PARAMETER_SPECS.reduce(
  (acc, spec) => {
    acc[spec.key] = spec;
    return acc;
  },
  {} as Record<ParamKey, ParameterSpec>
);

export const PARAM_KEYS: ParamKey[] = PARAMETER_SPECS.map((p) => p.key);

export type ProsailParams = Record<ParamKey, number>;

export interface ParamConstraint {
  mode: ConstraintMode;
  value: number; // used when fixed or as initial guess
  min: number;
  max: number;
  priorMean: number;
  priorStd: number;
}

export type ParameterConfigMap = Record<ParamKey, ParamConstraint>;

export function getDefaultParams(): ProsailParams {
  const out = {} as ProsailParams;
  for (const spec of PARAMETER_SPECS) {
    out[spec.key] = spec.defaultVal;
  }
  return out;
}

export function getDefaultConstraints(): ParameterConfigMap {
  const out = {} as ParameterConfigMap;
  for (const spec of PARAMETER_SPECS) {
    out[spec.key] = {
      mode: spec.defaultMode,
      value: spec.defaultVal,
      min: spec.min,
      max: spec.max,
      priorMean: spec.priorMean,
      priorStd: spec.priorStd,
    };
  }
  return out;
}

/**
 * ESA Sentinel-2A MSI L2A Surface Reflectance bands used in PROSAIL inversion.
 * Excludes atmospheric bands B1 (443 nm), B9 (945 nm), B10 (1375 nm).
 */
export interface S2BandSpec {
  id: string;
  index: number;
  nameFa: string;
  centerNm: number;
  fwhmNm: number;
  resolutionM: 10 | 20;
  defaultNoiseStd: number; // typical L2A surface reflectance uncertainty
  color: string;
}

export const S2_BANDS: S2BandSpec[] = [
  { id: "B2", index: 0, nameFa: "آبی", centerNm: 492.4, fwhmNm: 66, resolutionM: 10, defaultNoiseStd: 0.008, color: "#2563eb" },
  { id: "B3", index: 1, nameFa: "سبز", centerNm: 559.8, fwhmNm: 36, resolutionM: 10, defaultNoiseStd: 0.006, color: "#16a34a" },
  { id: "B4", index: 2, nameFa: "قرمز", centerNm: 664.6, fwhmNm: 31, resolutionM: 10, defaultNoiseStd: 0.005, color: "#dc2626" },
  { id: "B5", index: 3, nameFa: "لبه قرمز ۱", centerNm: 704.1, fwhmNm: 15, resolutionM: 20, defaultNoiseStd: 0.005, color: "#ea580c" },
  { id: "B6", index: 4, nameFa: "لبه قرمز ۲", centerNm: 740.5, fwhmNm: 15, resolutionM: 20, defaultNoiseStd: 0.006, color: "#d97706" },
  { id: "B7", index: 5, nameFa: "لبه قرمز ۳", centerNm: 782.8, fwhmNm: 20, resolutionM: 20, defaultNoiseStd: 0.006, color: "#b45309" },
  { id: "B8", index: 6, nameFa: "NIR پهن", centerNm: 832.8, fwhmNm: 106, resolutionM: 10, defaultNoiseStd: 0.007, color: "#7c3aed" },
  { id: "B8A", index: 7, nameFa: "NIR باریک", centerNm: 864.7, fwhmNm: 21, resolutionM: 20, defaultNoiseStd: 0.006, color: "#6d28d9" },
  { id: "B11", index: 8, nameFa: "SWIR 1", centerNm: 1613.7, fwhmNm: 91, resolutionM: 20, defaultNoiseStd: 0.006, color: "#0f766e" },
  { id: "B12", index: 9, nameFa: "SWIR 2", centerNm: 2202.4, fwhmNm: 175, resolutionM: 20, defaultNoiseStd: 0.006, color: "#115e59" },
];

export const N_S2_BANDS = S2_BANDS.length;

export const S2_BAND_IDS = S2_BANDS.map((b) => b.id);

export const ALGORITHM_META: Record<
  InversionAlgorithm,
  { labelFa: string; labelEn: string; descFa: string }
> = {
  bounded_nls: {
    labelFa: "کمترین مربعات غیرخطی مقید",
    labelEn: "Bounded NLS (LM)",
    descFa: "الگوریتم Levenberg-Marquardt سریع با Jacobian عددی و قید جعبه‌ای",
  },
  de: {
    labelFa: "تکامل تفاضلی",
    labelEn: "Differential Evolution",
    descFa: "بهینه‌سازی سراسری جمعیتی مقاوم در برابر کمینه‌های محلی",
  },
  dual_annealing: {
    labelFa: "بازپخت دوگانه",
    labelEn: "Dual Annealing",
    descFa: "جست‌وجوی حرارتی سراسری همراه با پالایش محلی دقیق",
  },
  lut: {
    labelFa: "جست‌وجوی جدول LUT",
    labelEn: "LUT-based Inversion",
    descFa: "جست‌وجوی سریع روی جدول پیش‌محاسبه‌شده با میانگین‌گیری وزنی k-نزدیک‌ترین",
  },
  hybrid: {
    labelFa: "ترکیبی (LUT + LM)",
    labelEn: "Hybrid (LUT + NLS)",
    descFa: "یافتن نقطه شروع بهینه با LUT و پالایش دقیق با Levenberg-Marquardt",
  },
};

export const OBJECTIVE_META: Record<
  ObjectiveType,
  { labelFa: string; labelEn: string; descFa: string }
> = {
  rmse: {
    labelFa: "خطای جذر میانگین مربعات طیفی (RMSE)",
    labelEn: "Spectral RMSE",
    descFa: "وزن‌دهی یکسان برای تمام باندهای فعال Sentinel-2",
  },
  wls: {
    labelFa: "کمترین مربعات وزنی (WLS)",
    labelEn: "Weighted Least Squares",
    descFa: "وزن‌دهی معکوس بر اساس واریانس نویز هر باند (σ_b)",
  },
  regularized: {
    labelFa: "منظم‌شده با اطلاعات پیشین (MAP)",
    labelEn: "Regularized (Prior + WLS)",
    descFa: "ترکیب WLS با جریمه گاوسی پیشین برای بهبود پایداری و Identifiability",
  },
};
