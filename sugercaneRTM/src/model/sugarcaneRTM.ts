/**
 * SugarcaneRTM-Hybrid — top-level forward model (orchestrator).
 *
 * Architecture (per the research design):
 *   A. Leaf optical module      -> PROSPECT-D (swappable interface)
 *   B. Sugarcane canopy module  -> Campbell LIDF from measured MFIA,
 *                                  4-stream solver, row-geometry module
 *   C. Background & layers      -> soil (dry/wet mixture), trash/stalk
 *                                  understory, weed sub-canopy (ablatable)
 *   D. RT solver                -> FourSAIL with generalized bgDir/bgDif
 *   E. Sensor operator          -> src/model/sentinel2.ts (ESA SRF v4.0)
 *   F. Inversion & uncertainty  -> src/model/inversion.ts
 *
 * The same engine can be switched into a "generic PROSAIL baseline" mode
 * (row geometry, weed layer and understory disabled; spherical LIDF) which is
 * used for the scientific comparison experiments.
 */
import { prospectD, ProspectParams } from "./prospect";
import { fourSail, SailOutput } from "./sail";
import { campbellLIDF } from "./lidf";
import {
  buildBackground,
  RowFactors,
  RowParams,
  SoilParams,
  SunViewGeometry,
  UnderstoryParams,
  WeedParams,
} from "./background";

const NW = 2101;

export interface CanopyStructure {
  /** leaf area index [m² m⁻²] */
  LAI: number;
  /** mean foliage inclination angle [deg] (Campbell ellipsoidal LIDF) */
  MFIA: number;
  /** canopy height [m] */
  height: number;
  /** hot-spot parameter = leaf width / canopy height [m m⁻¹] */
  hotspot: number;
}

export interface SugarcaneRTMParams {
  leaf: ProspectParams;
  canopy: CanopyStructure;
  soil: SoilParams;
  understory: UnderstoryParams;
  row: RowParams;
  weed: WeedParams;
  geo: SunViewGeometry;
  /** hot-spot parameter of the weed sub-canopy */
  weedHotspot?: number;
}

export interface SimulationResult {
  leafR: Float64Array;
  leafT: Float64Array;
  soilOnly: Float64Array;
  groundOnly: Float64Array;
  bgDir: Float64Array;
  bgDif: Float64Array;
  sail: SailOutput;
  /** bidirectional reflectance factor under mixed direct+diffuse illumination */
  sdr: Float64Array;
  /** directional-hemispherical (albedo-like, directional sun) */
  dhr: Float64Array;
  /** hemispherical-directional (diffuse sun, directional view) */
  hdr: Float64Array;
  /** bi-hemispherical (black-sky-free albedo) */
  bhr: Float64Array;
  row?: RowFactors;
  weed?: SailOutput;
  timingMs: number;
}

export function simulateSugarcane(p: SugarcaneRTMParams): SimulationResult {
  const t0 = performance.now();

  // A. leaf optics
  const leaf = prospectD(p.leaf);

  // B/C. background (soil + understory + rows + weeds)
  const bg = buildBackground({
    soil: p.soil,
    understory: p.understory,
    row: p.row,
    weed: p.weed,
    geo: p.geo,
    weedHotspot: p.weedHotspot ?? 0.05,
  });

  // D. four-stream solver for the main (sugarcane) canopy
  const psi = p.geo.sunAzimuth - p.geo.viewAzimuth;
  const sail = fourSail({
    rho: leaf.refl,
    tau: leaf.tran,
    lidf: campbellLIDF(p.canopy.MFIA),
    lai: p.canopy.LAI,
    hotspot: p.canopy.hotspot,
    tts: p.geo.sunZenith,
    tto: p.geo.viewZenith,
    psi,
    bgDir: bg.bgDir,
    bgDif: bg.bgDif,
  });

  // E. reflectance factors under mixed illumination (classic SAIL skyl mix)
  const skyl = Math.min(1, Math.max(0, p.geo.skyl));
  const sdr = new Float64Array(NW);
  const dhr = new Float64Array(NW);
  for (let i = 0; i < NW; i++) {
    sdr[i] = (1 - skyl) * sail.rsot[i] + skyl * sail.rdot[i];
    dhr[i] = (1 - skyl) * sail.rsdt[i] + skyl * sail.rddt[i];
  }

  return {
    leafR: leaf.refl,
    leafT: leaf.tran,
    soilOnly: bg.soilOnly,
    groundOnly: bg.groundOnly,
    bgDir: bg.bgDir,
    bgDif: bg.bgDif,
    sail,
    sdr,
    dhr,
    hdr: sail.rdot,
    bhr: sail.rddt,
    row: bg.row,
    weed: bg.weed,
    timingMs: performance.now() - t0,
  };
}

/** Nominal rapid-elongation sugarcane scene (documented defaults). */
export function defaultParams(): SugarcaneRTMParams {
  return {
    leaf: { N: 1.8, Cab: 50, Car: 10, CBrown: 0.02, Cw: 0.013, Cm: 0.008, ant: 0 },
    canopy: { LAI: 5.0, MFIA: 34, height: 2.6, hotspot: 0.02 },
    soil: { brightness: 1.0, moisture: 0.45 },
    understory: { enabled: true, trashCover: 0.35, stalkShare: 0.4 },
    row: { enabled: true, spacing: 1.5, canopyWidth: 1.05, height: 2.6, azimuth: 0 },
    weed: { enabled: false, LAI: 0.6, MFIA: 32, height: 0.35, Cab: 32, Cw: 0.012, Cm: 0.006, CBrown: 0.05 },
    geo: { sunZenith: 35, sunAzimuth: 150, viewZenith: 8, viewAzimuth: 90, skyl: 0.15 },
  };
}

/**
 * Generic PROSAIL-style baseline: same leaf + LAI biochemistry but the
 * structural assumptions of a "standard" crop inversion setup —
 * spherical-ish LIDF, no rows, no weeds, no trash/stalk understory.
 * Used as the control arm in the "sugarcane vs generic" experiments.
 */
export function toGenericBaseline(p: SugarcaneRTMParams): SugarcaneRTMParams {
  return {
    ...p,
    canopy: { ...p.canopy, MFIA: 57.3, hotspot: p.canopy.hotspot },
    understory: { ...p.understory, enabled: false },
    row: { ...p.row, enabled: false },
    weed: { ...p.weed, enabled: false },
  };
}
