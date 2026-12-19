// PROSAIL parameter definitions — units and physical bounds
export interface ProsailParams {
  N: number;      // mesophyll structure parameter [-]
  Cab: number;    // chlorophyll a+b [µg/cm²]
  Car: number;    // carotenoids [µg/cm²]
  Cw: number;     // equivalent water thickness [g/cm²]  (EWT)
  Cm: number;     // dry matter [g/cm²]
  LAI: number;    // leaf area index [m²/m²]
  ALA: number;    // average leaf angle [deg]
  hotspot: number; // hotspot parameter [-]
  tts: number;    // sun zenith angle [deg]
  tto: number;    // view zenith angle [deg]
  psi: number;    // relative azimuth [deg]
  Rsoil: number;  // soil reflectance scaling factor [-]
}

export type ParamKey = keyof ProsailParams;

export interface ParamSpec {
  key: ParamKey;
  label: string;
  labelFa: string;
  unit: string;
  min: number;
  max: number;
  default: number;
  step: number;
  description: string;
}

export const PARAM_SPECS: ParamSpec[] = [
  { key: "N", label: "N", labelFa: "ساختار مزوفیل", unit: "–", min: 1.0, max: 3.0, default: 1.5, step: 0.05, description: "Mesophyll structure parameter" },
  { key: "Cab", label: "Cab", labelFa: "کلروفیل", unit: "µg/cm²", min: 0, max: 100, default: 40, step: 1, description: "Chlorophyll a+b content" },
  { key: "Car", label: "Car", labelFa: "کاروتنوئید", unit: "µg/cm²", min: 0, max: 20, default: 8, step: 0.5, description: "Carotenoid content" },
  { key: "Cw", label: "Cw (EWT)", labelFa: "ضخامت معادل آب", unit: "g/cm²", min: 0.002, max: 0.06, default: 0.02, step: 0.001, description: "Equivalent Water Thickness" },
  { key: "Cm", label: "Cm", labelFa: "ماده خشک", unit: "g/cm²", min: 0.001, max: 0.03, default: 0.008, step: 0.001, description: "Dry matter content" },
  { key: "LAI", label: "LAI", labelFa: "شاخص سطح برگ", unit: "m²/m²", min: 0.1, max: 8, default: 3, step: 0.1, description: "Leaf Area Index" },
  { key: "ALA", label: "ALA", labelFa: "زاویه متوسط برگ", unit: "deg", min: 0, max: 90, default: 45, step: 1, description: "Average Leaf Angle" },
  { key: "hotspot", label: "Hotspot", labelFa: "هات‌اسپات", unit: "–", min: 0, max: 0.5, default: 0.1, step: 0.01, description: "Hotspot parameter" },
  { key: "tts", label: "TTS", labelFa: "زاویه خورشید", unit: "deg", min: 0, max: 75, default: 35, step: 1, description: "Sun zenith angle" },
  { key: "tto", label: "TTO", labelFa: "زاویه دید", unit: "deg", min: 0, max: 75, default: 10, step: 1, description: "View zenith angle" },
  { key: "psi", label: "PSI", labelFa: "آزیموت نسبی", unit: "deg", min: 0, max: 180, default: 0, step: 5, description: "Relative azimuth" },
  { key: "Rsoil", label: "Rsoil", labelFa: "بازتاب خاک", unit: "–", min: 0.3, max: 2.0, default: 1.0, step: 0.05, description: "Soil reflectance scaling" },
];

export const SPEC_MAP: Record<ParamKey, ParamSpec> = Object.fromEntries(
  PARAM_SPECS.map((s) => [s.key, s])
) as Record<ParamKey, ParamSpec>;

export const DEFAULT_PARAMS: ProsailParams = Object.fromEntries(
  PARAM_SPECS.map((s) => [s.key, s.default])
) as unknown as ProsailParams;

export interface Sentinel2Band {
  id: string;
  name: string;
  center: number; // nm
  width: number;  // FWHM nm
  resolution: number; // m
}

export const SENTINEL2_BANDS: Sentinel2Band[] = [
  { id: "B2", name: "B2 Blue", center: 490, width: 65, resolution: 10 },
  { id: "B3", name: "B3 Green", center: 560, width: 35, resolution: 10 },
  { id: "B4", name: "B4 Red", center: 665, width: 30, resolution: 10 },
  { id: "B5", name: "B5 Red Edge 1", center: 705, width: 15, resolution: 20 },
  { id: "B6", name: "B6 Red Edge 2", center: 740, width: 15, resolution: 20 },
  { id: "B7", name: "B7 Red Edge 3", center: 783, width: 20, resolution: 20 },
  { id: "B8", name: "B8 NIR", center: 842, width: 115, resolution: 10 },
  { id: "B8A", name: "B8A NIR Narrow", center: 865, width: 20, resolution: 20 },
  { id: "B11", name: "B11 SWIR 1", center: 1610, width: 90, resolution: 20 },
  { id: "B12", name: "B12 SWIR 2", center: 2190, width: 180, resolution: 20 },
];

export type InversionAlgorithm = "nlls" | "de" | "da" | "lut" | "hybrid";
export type ParamMode = "fixed" | "bounded" | "prior";

export interface ParamConstraint {
  mode: ParamMode;
  min: number;
  max: number;
  prior: number;
  priorWeight: number; // regularization weight
}

export type ConstraintSet = Record<ParamKey, ParamConstraint>;

export function defaultConstraints(): ConstraintSet {
  const c = {} as ConstraintSet;
  for (const s of PARAM_SPECS) {
    c[s.key] = { mode: "fixed", min: s.min, max: s.max, prior: s.default, priorWeight: 0 };
  }
  return c;
}

export interface InversionConfig {
  algorithm: InversionAlgorithm;
  constraints: ConstraintSet;
  weighted: boolean;
  regularization: number; // global prior regularization strength
  maxIter: number;
  seed: number;
  lutSize: number; // target LUT entries for lut/hybrid
}

export interface InversionResult {
  params: ProsailParams;
  rmse: number;
  cost: number;
  nfev: number;
  success: boolean;
  message: string;
  history: { iter: number; cost: number }[];
  freeParams: ParamKey[];
  jacobian?: number[][]; // [nBands x nFree]
  paramStd?: Partial<Record<ParamKey, number>>;
  corrMatrix?: number[][];
  conditionNumber?: number;
}
