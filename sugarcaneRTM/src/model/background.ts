/**
 * Background & Layer Module (module C of SugarcaneRTM-Hybrid) +
 * Row Geometry Module (part of module B).
 *
 * Everything below the leaf canopy is constructed from physical components:
 *
 *  1. Soil: linear mixture of the reference dry / wet soil spectra shipped
 *     with the 4SAIL distribution, scaled by a brightness factor
 *     (Price-style scalar widely used with PROSAIL, e.g. Atzberger 2003).
 *
 *  2. Understory (trash blanket + stalks): sugarcane fields contain a layer
 *     of senescent/dry leaf trash on the ground and green stalks (culms)
 *     inside the rows. Both are generated with PROSPECT-D instead of
 *     inventing spectra:
 *       - trash  -> fully brown-pigmented, dry leaf optics
 *       - stalk  -> hydrated, low-chlorophyll "leaf-like" optics
 *     (documented first-order approximation: stalks are modeled as flat
 *     photosynthetic-like tissue; their cylindrical geometry is not resolved
 *     in v1).
 *
 *  3. Weed layer: a second, underlying SAIL canopy (own LAI, planophile-
 *     leaning broadleaf LIDF, own biochemistry) above the ground background.
 *     Coupling to the main canopy uses the generalized bgDir/bgDif boundary
 *     of fourSail (first-order two-layer scheme: inter-layer multiple
 *     scattering beyond the background BRDF is neglected — documented).
 *
 *  4. Row geometry: sugarcane is a row crop. A first-order geometric-optical
 *     module computes, from row spacing / canopy width / canopy height and
 *     sun-view-row azimuths:
 *       - the fraction of inter-row soil visible to the sensor,
 *       - the sunlit vs shaded state of that soil (shadow band cast by the
 *         canopy wall across the inter-row),
 *     and composes the effective background spectra for the direct and
 *     diffuse streams of the four-stream solver. Shaded soil is seen under
 *     diffuse light only, hence scaled by the diffuse fraction `skyl`
 *     (reflectance-factor formulation).
 *     This module is ablatable (rows on/off) — see Experiments.
 */
import { prospectD } from "./prospect";
import { fourSail, SailOutput } from "./sail";
import { campbellLIDF, clamp } from "./lidf";
import { SOIL_DRY, SOIL_WET } from "../data/soilSpectra";

const NW = 2101;

export interface SoilParams {
  /** brightness scalar (1 = reference dry soil), typical 0.5-1.8 */
  brightness: number;
  /** surface soil moisture 0 (dry ref) .. 1 (wet ref) */
  moisture: number;
}

export interface UnderstoryParams {
  /** include trash + stalk ground layer under the canopy */
  enabled: boolean;
  /** fraction of ground covered by dry trash blanket (0..1) */
  trashCover: number;
  /** contribution of stalks to the non-trash ground under rows (0..1) */
  stalkShare: number;
}

export interface RowParams {
  enabled: boolean;
  /** row spacing [m] (Khuzestan / literature range 1.1-1.8 m) */
  spacing: number;
  /** canopy (row) width at top of canopy [m] */
  canopyWidth: number;
  /** canopy height [m] */
  height: number;
  /** row azimuth [deg clockwise from north] */
  azimuth: number;
}

export interface WeedParams {
  enabled: boolean;
  /** weed LAI [m²/m²] */
  LAI: number;
  /** weed mean leaf angle [deg] — broadleaf weeds lean planophile */
  MFIA: number;
  /** weed canopy height [m] */
  height: number;
  Cab: number;
  Cw: number;
  Cm: number;
  CBrown: number;
}

export interface SunViewGeometry {
  sunZenith: number;
  sunAzimuth: number;
  viewZenith: number;
  viewAzimuth: number;
  /** diffuse fraction of incoming irradiance (0..1) */
  skyl: number;
}

/** Reference soil spectrum: brightness × ((1−moisture)·dry + moisture·wet). */
export function soilSpectrum(p: SoilParams): Float64Array {
  const out = new Float64Array(NW);
  const wDry = 1 - clamp(p.moisture, 0, 1);
  for (let i = 0; i < NW; i++) {
    out[i] = clamp(p.brightness * (wDry * SOIL_DRY[i] + p.moisture * SOIL_WET[i]), 0, 0.99);
  }
  return out;
}

/** Dry trash spectrum (senescent sugarcane leaves on the ground), via PROSPECT-D. */
let trashCache: Float64Array | null = null;
export function trashSpectrum(): Float64Array {
  if (!trashCache) trashCache = prospectD({ N: 1.8, Cab: 0, Car: 0, CBrown: 1.0, Cw: 0.003, Cm: 0.012 }).refl;
  return trashCache;
}

/** Green stalk (culm) spectrum, via PROSPECT-D with stalk-like biochemistry. */
const stalkCache = new Map<string, Float64Array>();
export function stalkSpectrum(cab = 15, cw = 0.025): Float64Array {
  const k = `${cab}|${cw}`;
  let s = stalkCache.get(k);
  if (!s) {
    s = prospectD({ N: 2.2, Cab: cab, Car: 4, CBrown: 0.05, Cw: cw, Cm: 0.006 }).refl;
    stalkCache.set(k, s);
  }
  return s;
}

/** Composite ground background under the canopy rows (no row geometry yet). */
export function groundBackground(soil: Float64Array, u: UnderstoryParams): Float64Array {
  if (!u.enabled) return soil;
  const trash = trashSpectrum();
  const stalk = stalkSpectrum();
  const under = new Float64Array(NW);
  const tc = clamp(u.trashCover, 0, 1);
  const ss = clamp(u.stalkShare, 0, 1);
  for (let i = 0; i < NW; i++) {
    under[i] = (1 - tc) * ((1 - ss) * soil[i] + ss * stalk[i]) + tc * trash[i];
  }
  return under;
}

export interface RowFactors {
  /** visible fraction of inter-row soil [0..1] of total ground area */
  visibleSoil: number;
  /** fraction of the ground area covered by the row footprint */
  coveredGround: number;
  /** sunlit share of the visible inter-row soil [0..1] */
  sunlitShare: number;
  /** shadow band width cast across inter-row by sun [m] */
  shadowBandSun: number;
  /** occlusion band width for the sensor view [m] */
  occlusionBandView: number;
  /** inter-row gap width [m] */
  gap: number;
}

/**
 * First-order geometric-optical row model (rectangular row cross-section,
 * periodic spacing). Distances are measured perpendicular to the rows.
 */
export function rowFactors(row: RowParams, geo: SunViewGeometry): RowFactors {
  const s = Math.max(row.spacing, 0.3);
  const w = clamp(row.canopyWidth, 0.05, s - 0.05);
  const h = Math.max(row.height, 0.05);
  const gap = Math.max(0, s - w);

  const dSun = Math.abs(Math.sin(((geo.sunAzimuth - row.azimuth) * Math.PI) / 180));
  const dView = Math.abs(Math.sin(((geo.viewAzimuth - row.azimuth) * Math.PI) / 180));
  const shadowBandSun = h * Math.tan((clamp(geo.sunZenith, 0, 85) * Math.PI) / 180) * dSun;
  const occlusionBandView = h * Math.tan((clamp(geo.viewZenith, 0, 70) * Math.PI) / 180) * dView;

  const visibleSoil = Math.max(0, gap - occlusionBandView) / s;
  const coveredGround = 1 - visibleSoil;
  const sunlitShare = gap > 1e-6 ? clamp((gap - shadowBandSun) / gap, 0, 1) : 0;

  return { visibleSoil, coveredGround, sunlitShare, shadowBandSun, occlusionBandView, gap };
}

export interface BackgroundResult {
  /** effective background for the direct illumination stream */
  bgDir: Float64Array;
  /** effective background for the diffuse illumination stream */
  bgDif: Float64Array;
  /** diagnostics */
  row?: RowFactors;
  weed?: SailOutput;
  soilOnly: Float64Array;
  groundOnly: Float64Array;
}

/**
 * Build the effective canopy background (modules C + row geometry + weed).
 * Order of composition:
 *   soil -> (+ understory trash/stalks) -> (+ row visibility/shading) -> (+ weed SAIL layer)
 */
export function buildBackground(opts: {
  soil: SoilParams;
  understory: UnderstoryParams;
  row: RowParams;
  weed: WeedParams;
  geo: SunViewGeometry;
  weedHotspot: number;
}): BackgroundResult {
  const soilOnly = soilSpectrum(opts.soil);
  const groundOnly = groundBackground(soilOnly, opts.understory);

  let bgDir = groundOnly;
  let bgDif = groundOnly;
  let rowInfo: RowFactors | undefined;

  if (opts.row.enabled) {
    rowInfo = rowFactors(opts.row, opts.geo);
    const fv = rowInfo.visibleSoil;
    const fc = rowInfo.coveredGround;
    const sunlit = rowInfo.sunlitShare;
    const skyl = clamp(opts.geo.skyl, 0, 1);
    bgDir = new Float64Array(NW);
    bgDif = new Float64Array(NW);
    for (let i = 0; i < NW; i++) {
      // inter-row soil: sunlit part at full brightness, shaded part seen in
      // diffuse light only -> scaled by skyl (reflectance-factor formulation)
      const soilStateDir = (sunlit + (1 - sunlit) * skyl) * soilOnly[i];
      const soilStateDif = soilOnly[i]; // diffuse illumination: no cast shadows
      bgDir[i] = fv * soilStateDir + fc * groundOnly[i];
      bgDif[i] = fv * soilStateDif + fc * groundOnly[i];
    }
  }

  let weedOut: SailOutput | undefined;
  if (opts.weed.enabled && opts.weed.LAI > 0) {
    const wleaf = prospectD({
      N: 1.6,
      Cab: opts.weed.Cab,
      Car: Math.max(2, 0.22 * opts.weed.Cab),
      CBrown: opts.weed.CBrown,
      Cw: opts.weed.Cw,
      Cm: opts.weed.Cm,
    });
    weedOut = fourSail({
      rho: wleaf.refl,
      tau: wleaf.tran,
      lidf: campbellLIDF(opts.weed.MFIA),
      lai: opts.weed.LAI,
      hotspot: opts.weedHotspot,
      tts: opts.geo.sunZenith,
      tto: opts.geo.viewZenith,
      psi: opts.geo.sunAzimuth - opts.geo.viewAzimuth,
      bgDir,
      bgDif,
    });
    // weed layer becomes the background of the main canopy (first-order
    // two-layer coupling): directional response under direct light and
    // hemispherical-directional response under diffuse light.
    bgDir = weedOut.rsot;
    bgDif = weedOut.rdot;
  }

  return { bgDir, bgDif, row: rowInfo, weed: weedOut, soilOnly, groundOnly };
}
