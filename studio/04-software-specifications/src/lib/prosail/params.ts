// Parameter registry: names, units, physical ranges and default values for PROSPECT-D + 4SAIL.

export const MODEL_VERSION = "PROSPECT-D (Féret 2017, alpha=40°) + 4SAIL (Verhoef 2007) · Campbell ellipsoidal LIDF · engine 1.0";

export const PARAM_KEYS = [
  "N",
  "Cab",
  "Car",
  "Canth",
  "Cbrown",
  "Cw",
  "Cm",
  "LAI",
  "ALA",
  "hspot",
  "tts",
  "tto",
  "psi",
  "psoil",
  "bsoil",
] as const;

export type ParamKey = (typeof PARAM_KEYS)[number];
export type ParamVector = Record<ParamKey, number>;

export interface ParamSpec {
  key: ParamKey;
  label: string;
  unit: string;
  min: number; // hard physical limit
  max: number;
  def: number;
  group: "leaf" | "canopy" | "geometry" | "soil";
  retrievable: boolean;
  description: string;
}

export const PARAM_SPECS: ParamSpec[] = [
  { key: "N", label: "N (leaf structure)", unit: "–", min: 1, max: 3, def: 1.5, group: "leaf", retrievable: true, description: "Number of elementary mesophyll layers" },
  { key: "Cab", label: "Cab (chlorophyll a+b)", unit: "µg cm⁻²", min: 0, max: 100, def: 40, group: "leaf", retrievable: true, description: "Leaf chlorophyll content" },
  { key: "Car", label: "Car (carotenoids)", unit: "µg cm⁻²", min: 0, max: 25, def: 8, group: "leaf", retrievable: true, description: "Leaf carotenoid content" },
  { key: "Canth", label: "Canth (anthocyanins)", unit: "µg cm⁻²", min: 0, max: 10, def: 1, group: "leaf", retrievable: false, description: "Leaf anthocyanin content" },
  { key: "Cbrown", label: "Cbrown (brown pigments)", unit: "arb. units", min: 0, max: 1, def: 0, group: "leaf", retrievable: false, description: "Senescent/brown pigment" },
  { key: "Cw", label: "EWT / Cw (water)", unit: "cm (g cm⁻²)", min: 0.0005, max: 0.08, def: 0.012, group: "leaf", retrievable: true, description: "Equivalent Water Thickness — target variable" },
  { key: "Cm", label: "Cm / LMA (dry matter)", unit: "g cm⁻²", min: 0.001, max: 0.03, def: 0.005, group: "leaf", retrievable: true, description: "Leaf mass per area" },
  { key: "LAI", label: "LAI", unit: "m² m⁻²", min: 0.05, max: 10, def: 3, group: "canopy", retrievable: true, description: "Leaf area index" },
  { key: "ALA", label: "ALA (avg. leaf angle)", unit: "deg", min: 10, max: 85, def: 57, group: "canopy", retrievable: true, description: "Campbell ellipsoidal average leaf inclination angle" },
  { key: "hspot", label: "Hotspot", unit: "–", min: 0.005, max: 0.5, def: 0.1, group: "canopy", retrievable: false, description: "Leaf width / canopy height ratio" },
  { key: "tts", label: "SZA (θs)", unit: "deg", min: 0, max: 80, def: 30, group: "geometry", retrievable: false, description: "Solar zenith angle" },
  { key: "tto", label: "VZA (θv)", unit: "deg", min: 0, max: 60, def: 0, group: "geometry", retrievable: false, description: "View zenith angle" },
  { key: "psi", label: "RAA (ψ)", unit: "deg", min: 0, max: 180, def: 0, group: "geometry", retrievable: false, description: "Relative azimuth angle" },
  { key: "psoil", label: "psoil (soil wetness mix)", unit: "–", min: 0, max: 1, def: 0.5, group: "soil", retrievable: false, description: "Dry(1)–wet(0) soil spectra mixing" },
  { key: "bsoil", label: "bsoil (soil brightness)", unit: "–", min: 0.2, max: 1.8, def: 1, group: "soil", retrievable: false, description: "Soil brightness scale factor" },
];

export const SPEC: Record<ParamKey, ParamSpec> = Object.fromEntries(PARAM_SPECS.map((s) => [s.key, s])) as Record<ParamKey, ParamSpec>;
export const KEY_INDEX: Record<ParamKey, number> = Object.fromEntries(PARAM_KEYS.map((k, i) => [k, i])) as Record<ParamKey, number>;

export type ParamMode = "fixed" | "bounded" | "prior";
export interface ParamConfig {
  mode: ParamMode;
  /** fixed value (mode=fixed) or initial guess */
  value: number;
  min: number;
  max: number;
  priorMean: number;
  priorSd: number;
}
export type ParamConfigSet = Record<ParamKey, ParamConfig>;

/** default scientific configuration: EWT-oriented retrieval from Sentinel-2 */
export function defaultConfig(): ParamConfigSet {
  const free: Partial<Record<ParamKey, [number, number]>> = {
    N: [1, 2.5],
    Cab: [10, 80],
    Cw: [0.003, 0.05],
    Cm: [0.002, 0.02],
    LAI: [0.3, 7],
  };
  const out = {} as ParamConfigSet;
  for (const s of PARAM_SPECS) {
    const f = free[s.key];
    out[s.key] = {
      mode: f ? "bounded" : "fixed",
      value: s.def,
      min: f ? f[0] : s.min,
      max: f ? f[1] : s.max,
      priorMean: s.def,
      priorSd: (s.max - s.min) / 6,
    };
  }
  return out;
}

export function physicalConfig(base: ParamConfigSet): ParamConfigSet {
  const out = JSON.parse(JSON.stringify(base)) as ParamConfigSet;
  for (const s of PARAM_SPECS)
    if (out[s.key].mode !== "fixed") {
      out[s.key].min = s.min;
      out[s.key].max = s.max;
    }
  return out;
}

export function defaultVector(): ParamVector {
  const v = {} as ParamVector;
  for (const s of PARAM_SPECS) v[s.key] = s.def;
  return v;
}
export function toArray(v: ParamVector): Float64Array {
  return Float64Array.from(PARAM_KEYS.map((k) => v[k]));
}
export function fromArray(a: ArrayLike<number>): ParamVector {
  const v = {} as ParamVector;
  PARAM_KEYS.forEach((k, i) => (v[k] = a[i]));
  return v;
}
