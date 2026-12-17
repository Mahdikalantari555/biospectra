// Inversion settings (client-safe: no model/spectral data imported)
export type Algorithm = "nls" | "de" | "da" | "lut" | "hybrid";
export const ALGORITHMS: { id: Algorithm; label: string }[] = [
  { id: "nls", label: "Bounded NLS (Levenberg–Marquardt)" },
  { id: "de", label: "Differential Evolution" },
  { id: "da", label: "Dual Annealing" },
  { id: "lut", label: "LUT search" },
  { id: "hybrid", label: "Hybrid LUT → NLS" },
];

export interface InvSettings {
  algorithm: Algorithm;
  cost: "rmse" | "wls";
  /** strength of prior regularisation (Bayesian MAP weight, 1 = statistically consistent) */
  lambda: number;
  noiseAbs: number;
  noiseRel: number;
  maxIter: number;
  popMult: number;
  polish: boolean;
  multiStart: number;
  lutSize: number;
  lutTopK: number;
  seed: number;
}
export const DEFAULT_SETTINGS: InvSettings = {
  algorithm: "hybrid",
  cost: "wls",
  lambda: 1,
  noiseAbs: 0.005,
  noiseRel: 0.02,
  maxIter: 100,
  popMult: 8,
  polish: false,
  multiStart: 1,
  lutSize: 4000,
  lutTopK: 5,
  seed: 42,
};

