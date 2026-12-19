"use client";

import { create } from "zustand";

export type Theme = "dark" | "light";

type AppState = {
  theme: Theme;
  sidebarOpen: boolean;
  setTheme: (t: Theme) => void;
  toggleTheme: () => void;
  setSidebarOpen: (b: boolean) => void;
};

export const useAppStore = create<AppState>((set) => ({
  theme: "dark",
  sidebarOpen: true,
  setTheme: (t) => set({ theme: t }),
  toggleTheme: () => set((s) => ({ theme: s.theme === "dark" ? "light" : "dark" })),
  setSidebarOpen: (b) => set({ sidebarOpen: b }),
}));

// Parameter metadata
export const PARAM_META: Record<string, {
  label: string;
  unit?: string;
  min: number;
  max: number;
  step: number;
  default: number;
  group: "leaf" | "canopy" | "geometry" | "soil";
  description: string;
}> = {
  N:       { label: "N",          min: 1,    max: 3.5,  step: 0.05, default: 1.5,  group: "leaf",     description: "Leaf mesophyll structure parameter" },
  Cab:     { label: "Cab",        min: 0,    max: 100,  step: 1,    default: 40,   group: "leaf",     description: "Chlorophyll a+b concentration", unit: "µg/cm²" },
  Car:     { label: "Car",        min: 0,    max: 25,   step: 0.5,  default: 8,    group: "leaf",     description: "Carotenoid concentration", unit: "µg/cm²" },
  Cbrown:  { label: "Cbrown",     min: 0,    max: 2,    step: 0.05, default: 0,    group: "leaf",     description: "Brown pigment / senescent matter" },
  Cw:      { label: "Cw (EWT)",   min: 0.001,max: 0.05, step: 0.001,default: 0.015,group: "leaf",     description: "Equivalent water thickness", unit: "g/cm²" },
  Cm:      { label: "Cm",         min: 0.001,max: 0.025,step: 0.001,default: 0.009,group: "leaf",     description: "Leaf dry matter content", unit: "g/cm²" },
  LAI:     { label: "LAI",        min: 0,    max: 8,    step: 0.1,  default: 3,    group: "canopy",   description: "Leaf Area Index", unit: "m²/m²" },
  ALA:     { label: "ALA",        min: 20,   max: 80,   step: 1,    default: 55,   group: "canopy",   description: "Average leaf inclination angle", unit: "°" },
  hot:     { label: "Hot-spot",   min: 0.0005, max: 0.2, step: 0.005, default: 0.01, group: "canopy", description: "Hot-spot size parameter (relative leaf size / canopy height)" },
  psoil:   { label: "Soil factor", min: 0,  max: 1,     step: 0.05, default: 0.3,  group: "soil",     description: "Soil moisture factor (0=dry, 1=wet)" },
  sza:     { label: "SZA",        min: 0,    max: 70,   step: 1,    default: 30,   group: "geometry", description: "Solar zenith angle", unit: "°" },
  oza:     { label: "OZA",        min: 0,    max: 45,   step: 1,    default: 0,    group: "geometry", description: "View zenith angle", unit: "°" },
  rAA:     { label: "Rel. Az.",   min: 0,    max: 180,  step: 5,    default: 0,    group: "geometry", description: "Relative azimuth (0° = hotspot)", unit: "°" },
  skyl:    { label: "Skyl",       min: 0,    max: 0.5,  step: 0.02, default: 0.1,  group: "geometry", description: "Diffuse skylight fraction" },
};

export const RETRIEVAL_PARAMS = ["Cab", "Cw", "Cm", "LAI", "ALA", "N"];
