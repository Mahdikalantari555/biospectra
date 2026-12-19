import type { Rect } from "@/components/MapView";

export interface SceneRow {
  id: string;
  name: string;
  date: string;
  filePath: string;
  source: string;
  sza: number;
  vza: number;
  raa: number;
  width: number;
  height: number;
  bands: number;
  epsg: number | null;
  x0: number;
  y0: number;
  pixelSizeX: number;
  pixelSizeY: number;
  createdAt: string;
}

export interface MapPayload {
  w: number;
  h: number;
  data: (number | null)[];
}

export interface VarStats {
  n: number;
  mean?: number;
  std?: number;
  p05?: number;
  p50?: number;
  p95?: number;
  min?: number;
  max?: number;
}

export interface SceneResult {
  index: number;
  name: string;
  date: string;
  sceneId: string;
  width: number;
  height: number;
  validFraction: number;
  validPixels: number;
  lutCacheHit: boolean;
  geometry: { tts: number; tto: number; psi: number };
  epsg: number | null;
  origin: { x0: number; y0: number; sx: number; sy: number };
  maps: Record<string, MapPayload>;
  ndvi: MapPayload;
  rgb: MapPayload;
  stats: Record<string, VarStats>;
  hist: Record<string, { edges: number[]; counts: number[] }>;
  roiMeanRefl: number[];
  roiStdRefl: number[];
  resultFile: string;
  resultUrl: string;
  time_s: number;
}

export interface SatResult {
  algorithm: "knn" | "ridge";
  bands_out: string[];
  units_out: string[];
  s2_bands: string[];
  scenes: SceneResult[];
  series: { date: string; name: string; EWT: number | null; EWT_std: number | null; LAI: number | null; LAI_std: number | null; Cab: number | null; Cab_std: number | null; Cm: number | null; Cm_std: number | null }[];
  time_s: number;
  runId: string;
  durationMs: number;
  experimentId: string | null;
  params: { ndviMin: number; cloudMax: number; k: number; nLut: number; seed: number; roi: Rect | null };
}

export interface LayerDef {
  key: string;
  label: string;
  unit: string;
  cmap: string;
  range?: [number, number];
  rgb?: boolean;
  hint: string;
}

export const LAYERS: LayerDef[] = [
  { key: "LAI", label: "Leaf area index", unit: "m² m⁻²", cmap: "greens", hint: "Canopy green leaf area per ground area" },
  { key: "Cab", label: "Chlorophyll a+b", unit: "µg cm⁻²", cmap: "viridis", hint: "Leaf pigment content, drives visible absorption" },
  { key: "EWT", label: "Equivalent water thickness", unit: "g cm⁻²", cmap: "blues", hint: "Leaf water thickness; SWIR absorption" },
  { key: "Cm", label: "Leaf dry matter (LMA)", unit: "g cm⁻²", cmap: "magma", hint: "Leaf mass per area; structural carbon" },
  { key: "N", label: "Leaf structure N", unit: "–", cmap: "viridis", hint: "PROSPECT mesophyll structure parameter" },
  { key: "ALA", label: "Average leaf angle", unit: "°", cmap: "spectral", hint: "SAIL leaf inclination distribution" },
  { key: "RMSE", label: "LUT fit RMSE", unit: "reflectance", cmap: "magma", hint: "Residual between observation and nearest LUT spectra" },
  { key: "UNC", label: "Retrieval uncertainty", unit: "normalised σ", cmap: "magma", hint: "Ensemble spread of k neighbours, normalised by prior range" },
  { key: "NDVI", label: "NDVI (mask basis)", unit: "–", cmap: "ndvi", range: [-0.2, 0.9], hint: "(B8 − B4)/(B8 + B4)" },
  { key: "RGB", label: "True colour", unit: "B4·B3·B2", cmap: "gray", rgb: true, hint: "Stretched 2–98 % true-colour composite" },
];

export const S2_CENTRES = [492, 560, 665, 705, 740, 783, 833, 865, 1614, 2202];
