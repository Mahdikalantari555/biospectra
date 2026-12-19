import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Shell } from "@/components/Shell";
import "./globals.css";

export const metadata: Metadata = {
  title: "PROSAIL Inversion Studio",
  description:
    "Physics-based vegetation parameter retrieval: PROSPECT-D + 4SAIL forward modelling, LUT / emulator / Levenberg-Marquardt inversion, and Sentinel-2 GeoTIFF mapping.",
};

const themeScript = `(function(){try{var t=localStorage.getItem('pis-theme');if(!t){t=window.matchMedia&&window.matchMedia('(prefers-color-scheme: light)').matches?'light':'dark';}document.documentElement.dataset.theme=t;}catch(e){document.documentElement.dataset.theme='dark';}})();`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    

src/app/page.tsx
import Link from "next/link";
import { PARAM_META, PARAM_KEYS } from "@/lib/science";

const STEPS = [
  { t: "Leaf optics", d: "PROSPECT-D: N, Cab, Car, Cw, Cm → leaf reflectance & transmittance" },
  { t: "Canopy RT", d: "4SAIL: LAI, leaf angle distribution, geometry, soil background" },
  { t: "Band model", d: "Sentinel-2 SRF convolution or 10 nm hyperspectral binning" },
  { t: "Inversion", d: "LUT k-NN · PCA ridge emulator · Levenberg–Marquardt on the physics" },
  { t: "Products", d: "EWT, LAI, Cab, Cm with RMSE and uncertainty, as georeferenced GeoTIFF" },
];

export default function OverviewPage() {
  return (
    <div className="space-y-8">
      <section className="panel tick-corners relative overflow-hidden px-6 py-8 md:px-10 md:py-12">
        <div className="pointer-events-none absolute inset-0 opacity-70" aria-hidden="true">
          <svg viewBox="0 0 1200 300" className="h-full w-full" preserveAspectRatio="none">
            <defs>
              <linearGradient id="hero-g" x1="0" x2="1">
                <stop offset="0" stopColor="var(--c1)" stopOpacity="0" />
                <stop offset="0.5" stopColor="var(--c1)" stopOpacity="0.9" />
                <stop offset="1" stopColor="var(--c3)" stopOpacity="0" />
              </linearGradient>
            </defs>
            {[0, 1, 2, 3, 4, 5].map((i) => (
              <path
                key={i}
                d={`M0 ${200 + i * 8} C 180 ${120 - i * 14}, 300 ${260 + i * 6}, 480 ${170 + i * 4} S 780 ${60 + i * 16}, 960 ${150 - i * 6} S 1120 ${220 + i * 4}, 1200 ${190}`}
                fill="none"
                stroke="url(#hero-g)"
                strokeWidth={i === 2 ? 2 : 1}
                opacity={0.25 + i * 0.1}
              />
            ))}
          </svg>
        </div>
        <div className="relative max-w-3xl">
          <div className="eyebrow mb-3">Physics-based vegetation retrieval · v1.0</div>
          <h1 className="text-[clamp(2rem,4.6vw,3.4rem)] font-semibold leading-[1.05] tracking-tight">
            Invert the canopy.
            <span className="block" style={{ color: "var(--accent)" }}>Measure what the light carries.</span>
          </h1>
          <p className="mt-5 max-w-2xl text-[15px] leading-relaxed" style={{ color: "var(--ink-2)" }}>
            PROSAIL Inversion Studio couples PROSPECT-D leaf optics with 4SAIL canopy radiative transfer to simulate reflectance, quantify how well each biophysical parameter is observable, benchmark retrieval algorithms against known truth, and map EWT, LAI, chlorophyll and leaf dry matter from Sentinel-2 imagery.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link href="/synthetic" className="btn btn-primary">Open Synthetic Laboratory →</Link>
            <Link href="/satellite" className="btn">Open Satellite Laboratory</Link>
            <Link href="/experiments" className="btn btn-ghost">Experiments ledger</Link>
          </div>
        </div>
      </section>

      <section className="grid gap-5 lg:grid-cols-2">
        <Link href="/synthetic" className="panel group p-6 transition-transform hover:-translate-y-0.5">
          <div className="flex items-center justify-between">
            <span className="badge badge-accent">Lab 01</span>
            <span className="num text-[11px]" style={{ color: "var(--ink-3)" }}>ground truth known</span>
          </div>
          <h2 className="mt-4 text-[20px] font-semibold tracking-tight">Synthetic Laboratory</h2>
          <p className="mt-2 text-[13.5px] leading-relaxed" style={{ color: "var(--ink-2)" }}>
            Forward modelling with live sliders, spectral sensitivity and identifiability analysis, a multi-algorithm inversion benchmark with calibration plots and learning curves, and an animated Levenberg–Marquardt optimiser.
          </p>
          <ul className="mt-4 grid gap-1.5 text-[12.5px]" style={{ color: "var(--ink-2)" }}>
            <li>· Real-time PROSAIL spectrum with band convolution</li>
            <li>· ΔR across prior ranges · Jacobian correlation heatmap</li>
            <li>· LUT k-NN vs PCA-ridge emulator vs physics-based LM</li>
            <li>· Trajectory playback: spectral fit, cost, parameter paths</li>
          </ul>
        </Link>
        <Link href="/satellite" className="panel group p-6 transition-transform hover:-translate-y-0.5">
          <div className="flex items-center justify-between">
            <span className="badge badge-warm">Lab 02</span>
            <span className="num text-[11px]" style={{ color: "var(--ink-3)" }}>GeoTIFF in · GeoTIFF out</span>
          </div>
          <h2 className="mt-4 text-[20px] font-semibold tracking-tight">Satellite Laboratory</h2>
          <p className="mt-2 text-[13.5px] leading-relaxed" style={{ color: "var(--ink-2)" }}>
            Import Sentinel-2 multiband scenes, screen clouds and non-vegetated pixels with NDVI and brightness masks, draw regions of interest, and produce georeferenced trait maps with uncertainty for every date.
          </p>
          <ul className="mt-4 grid gap-1.5 text-[12.5px]" style={{ color: "var(--ink-2)" }}>
            <li>· Multiband GeoTIFF import with tiepoint & EPSG parsing</li>
            <li>· Pixel-wise inversion · RMSE and uncertainty maps</li>
            <li>· Multi-temporal ROI trajectories · change maps</li>
            <li>· Output GeoTIFFs ready for GIS</li>
          </ul>
        </Link>
      </section>

      <section className="panel p-6">
        <div className="eyebrow mb-4">Scientific pipeline</div>
        <ol className="grid gap-4 md:grid-cols-5">
          {STEPS.map((s, i) => (
            <li key={s.t} className="relative">
              <div className="num text-[11px]" style={{ color: "var(--accent)" }}>0{i + 1}</div>
              <div className="mt-1 text-[14px] font-semibold">{s.t}</div>
              <div className="mt-1 text-[12px] leading-relaxed" style={{ color: "var(--ink-2)" }}>{s.d}</div>
            </li>
          ))}
        </ol>
      </section>

      <section className="panel overflow-x-auto p-6">
        <div className="eyebrow mb-3">Retrieved state vector</div>
        <table className="table-sci">
          <thead>
            <tr>
              <th className="lbl">Symbol</th>
              <th className="lbl">Quantity</th>
              <th>Prior min</th>
              <th>Prior max</th>
              <th className="lbl">Unit</th>
            </tr>
          </thead>
          <tbody>
            {PARAM_KEYS.map((k) => (
              <tr key={k}>
                <td className="lbl font-semibold">{PARAM_META[k].label}</td>
                <td className="lbl">{PARAM_META[k].name}</td>
                <td>{PARAM_META[k].min}</td>
                <td>{PARAM_META[k].max}</td>
                <td className="lbl">{PARAM_META[k].unit}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-4 text-[12px]" style={{ color: "var(--ink-3)" }}>
          Fixed in this release: Car = 8 µg cm⁻², Cbrown = 0, anthocyanin = 0, hot-spot = 0.05. Physical units follow PROSAIL conventions; EWT in g cm⁻² equals cm.
        </p>
      </section>
    </div>
  );
}
