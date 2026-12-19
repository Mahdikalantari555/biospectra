export const S2_BANDS: Record<string, { wl: number; fwhm: number; spatial: number; label: string; color: string }> = {
  B2:  { wl: 490,  fwhm: 65,  spatial: 10, label: "Blue",      color: "#3b82f6" },
  B3:  { wl: 560,  fwhm: 35,  spatial: 10, label: "Green",     color: "#22c55e" },
  B4:  { wl: 665,  fwhm: 30,  spatial: 10, label: "Red",       color: "#ef4444" },
  B5:  { wl: 705,  fwhm: 15,  spatial: 20, label: "Red Edge 1", color: "#dc2626" },
  B6:  { wl: 740,  fwhm: 15,  spatial: 20, label: "Red Edge 2", color: "#b91c1c" },
  B7:  { wl: 783,  fwhm: 20,  spatial: 20, label: "Red Edge 3", color: "#991b1b" },
  B8:  { wl: 842,  fwhm: 115, spatial: 10, label: "NIR broad", color: "#059669" },
  B8a: { wl: 865,  fwhm: 20,  spatial: 20, label: "NIR narrow",color: "#047857" },
  B11: { wl: 1610, fwhm: 90,  spatial: 20, label: "SWIR 1",    color: "#a16207" },
  B12: { wl: 2190, fwhm: 180, spatial: 20, label: "SWIR 2",    color: "#7c2d12" },
};

export const S2_BAND_ORDER = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8a", "B11", "B12"] as const;

// Palette for biophysical parameters
export const PARAM_COLORS: Record<string, string> = {
  Cab: "#f97316",
  Cw: "#0ea5e9",
  Cm: "#a855f7",
  LAI: "#22c55e",
  ALA: "#eab308",
  N: "#f472b6",
  Car: "#ef4444",
};

// Full range for parameters (for visualisation)
export const PARAM_RANGES: Record<string, [number, number]> = {
  N: [1, 3.5],
  Cab: [0, 100],
  Car: [0, 25],
  Cbrown: [0, 2],
  Cw: [0.001, 0.05],
  Cm: [0.001, 0.025],
  LAI: [0, 8],
  ALA: [20, 80],
};
