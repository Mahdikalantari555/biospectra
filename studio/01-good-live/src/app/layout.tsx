import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { IBM_Plex_Mono, IBM_Plex_Sans } from "next/font/google";
import "./globals.css";
import { Shell } from "@/components/Shell";

const plexSans = IBM_Plex_Sans({ subsets: ["latin"], weight: ["400", "500", "600", "700"], variable: "--font-sans" });
const plexMono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500", "600"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "PROSAIL Inversion Studio — Physics-Based Vegetation Retrieval",
  description: "Interactive research workstation for PROSAIL radiative-transfer inversion: synthetic laboratory, Sentinel-2 satellite laboratory, multi-algorithm comparison and reproducible experiments.",
};

export const viewport: Viewport = { themeColor: "#0a0f0d" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    
        {children}
      
  );
}


src/app/page.tsx
"use client";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { FlaskConical, Satellite, ArrowRight, Cpu, Database, Zap, ShieldCheck, Layers } from "lucide-react";
import { prosail, DEFAULT_PARAMS, FULL_WAVELENGTHS, PRESETS, type ProsailParams } from "@/lib/prosail";
import { SpectralChart } from "@/components/SpectralChart";
import { Panel, Stat, SliderRow } from "@/components/ui";

export default function OverviewPage() {
  const [params, setParams] = useState<ProsailParams>({ ...DEFAULT_PARAMS, ...PRESETS.wheat.params });
  const [experiments, setExperiments] = useState<{ id: string; name: string; kind: string; createdAt: string }[]>([]);

  useEffect(() => {
    fetch("/api/experiments").then((r) => r.json()).then((d) => Array.isArray(d) && setExperiments(d.slice(0, 5))).catch(() => {});
  }, []);

  const spectrum = useMemo(() => prosail(params, FULL_WAVELENGTHS), [params]);
  const ndvi = useMemo(() => {
    const i = (wl: number) => FULL_WAVELENGTHS.indexOf(wl);
    const nir = spectrum.rsot[i(840)], red = spectrum.rsot[i(670)];
    return (nir - red) / (nir + red);
  }, [spectrum]);

  return (
    <div className="space-y-5">
      {/* ── Hero ── */}
      <section className="panel p-6 lg:p-8 relative overflow-hidden fade-up">
        <div
          className="absolute inset-0 opacity-[0.35] pointer-events-none"
          style={{ background: "radial-gradient(600px 220px at 85% 0%, var(--grid), transparent 70%)" }}
        />
        <div className="relative grid lg:grid-cols-[1.1fr_1fr] gap-8">
          <div>
            <div className="chip chip-accent mb-4">PHYSICS-BASED VEGETATION RETRIEVAL</div>
            <h1 className="text-[30px] lg:text-[38px] font-semibold leading-[1.08] tracking-tight">
              Invert the canopy.
              <br />
              <span style={{ color: "var(--accent)" }}>Understand the signal.</span>
            </h1>
            <p className="mt-4 text-[14px] leading-relaxed max-w-[52ch]" style={{ color: "var(--muted)" }}>
              PROSAIL Inversion Studio couples the PROSPECT-D leaf model with the Four-stream SAILh
              radiative-transfer model to retrieve chlorophyll (Cab), leaf area index, equivalent water
              thickness and dry matter from hyperspectral and Sentinel-2 observations — with full
              uncertainty quantification and reproducible experiments.
            </p>
            <div className="flex flex-wrap gap-2.5 mt-6">
              <Link href="/synthetic" className="btn btn-primary">
                <FlaskConical size={15} /> Synthetic Laboratory
              </Link>
              <Link href="/satellite" className="btn">
                <Satellite size={15} /> Satellite Laboratory
              </Link>
              <Link href="/engine" className="btn">
                <Cpu size={15} /> Engine & Docs
              </Link>
            </div>
            <div className="grid grid-cols-3 gap-2.5 mt-7 max-w-[520px]">
              <Stat label="NDVI (live)" value={ndvi.toFixed(3)} accent />
              <Stat label="LAI" value={params.LAI.toFixed(1)} unit="m²/m²" />
              <Stat label="Cab" value={params.Cab.toFixed(0)} unit="µg/cm²" />
            </div>
          </div>
          <div>
            <div className="panel-title mb-2">Live forward model — drag to explore</div>
            <SpectralChart
              wavelengths={FULL_WAVELENGTHS}
              series={[{ label: "Canopy SDR", color: "#34d399", data: Array.from(spectrum.rsot), fill: true }]}
              height={190}
              xRange={[400, 2500]}
            />
            <div className="grid grid-cols-3 gap-3 mt-3">
              <SliderRow k="Cab" value={params.Cab} onChange={(v) => setParams({ ...params, Cab: v })} />
              <SliderRow k="LAI" value={params.LAI} onChange={(v) => setParams({ ...params, LAI: v })} />
              <SliderRow k="Cw" value={params.Cw} onChange={(v) => setParams({ ...params, Cw: v })} />
            </div>
          </div>
        </div>
      </section>

      {/* ── Workflow cards ── */}
      <div className="grid md:grid-cols-3 gap-4">
        {[
          {
            href: "/synthetic", icon: FlaskConical, title: "Synthetic Laboratory",
            desc: "Generate PROSAIL spectra, add noise, invert with five algorithms and score against known ground truth. Sensitivity and multi-temporal phenology included.",
            tags: ["LUT", "LM", "Adam", "DE"],
          },
          {
            href: "/satellite", icon: Satellite, title: "Satellite Laboratory",
            desc: "Import Sentinel-2 GeoTIFFs or use the built-in synthetic scene. Draw ROIs, apply NDVI masks, invert every pixel and export georeferenced EWT / LAI / Cab / Cm / RMSE / uncertainty maps.",
            tags: ["GeoTIFF", "ROI", "LUT maps", "Export"],
          },
          {
            href: "/experiments", icon: Database, title: "Experiment Manager",
            desc: "Every run is stored with its full parameter set, seed and results. Reload, compare and export JSON bundles for reproducibility.",
            tags: ["PostgreSQL", "JSON export", "Reproducible"],
          },
        ].map((c) => (
          <Link key={c.href} href={c.href} className="panel p-5 group hover:border-[var(--accent)] transition-colors">
            <c.icon size={22} style={{ color: "var(--accent)" }} />
            <h3 className="font-semibold text-[15px] mt-3 flex items-center gap-1.5">
              {c.title} <ArrowRight size={14} className="opacity-0 group-hover:opacity-100 transition-opacity" />
            </h3>
            <p className="text-[12.5px] leading-relaxed mt-1.5" style={{ color: "var(--muted)" }}>{c.desc}</p>
            <div className="flex flex-wrap gap-1.5 mt-3">
              {c.tags.map((t) => <span key={t} className="chip">{t}</span>)}
            </div>
          </Link>
        ))}
      </div>

      {/* ── Science + recent ── */}
      <div className="grid lg:grid-cols-2 gap-4">
        <Panel title="The forward model" sub="PROSPECT-D leaf optics → Four-stream SAILh canopy">
          <div className="space-y-3 text-[12.5px] leading-relaxed" style={{ color: "var(--muted)" }}>
            <p>
              <span className="mono" style={{ color: "var(--accent)" }}>PROSPECT-D</span> computes leaf reflectance and
              transmittance from constituent absorption spectra (chlorophyll, carotenoids, anthocyanins, brown
              pigments, water, dry matter) via the plate model of Allen et al. and Stokes stacking of N layers.
            </p>
            <p>
              <span className="mono" style={{ color: "var(--accent)" }}>SAILh</span> propagates radiation through the
              canopy using Verhoef's four-stream equations with a Campbell ellipsoidal leaf-angle distribution and
              hotspot correction, including soil interaction and all reflectance factors (SDR, BHR, DHR, HDR).
            </p>
            <p>
              The TypeScript core is a faithful port validated against the reference Python <span className="mono">prosail</span> package
              (agreement &lt; 10⁻⁴ reflectance). The Python engine (scipy <span className="mono">least_squares</span>) is
              reachable from the Engine page for cross-validation.
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5 mt-4">
            {["Jacquemoud & Baret 2009", "Feret et al. 2008", "Verhoef et al. 2007", "Campbell 1990"].map((r) => (
              <span key={r} className="chip">{r}</span>
            ))}
          </div>
        </Panel>
        <Panel title="Recent experiments" sub="Stored in PostgreSQL via Drizzle ORM" right={<Link href="/experiments" className="btn !py-1 !px-2.5 !text-[11px]">View all</Link>}>
          {experiments.length === 0 ? (
            <div className="flex items-center gap-2 text-[12.5px] py-6" style={{ color: "var(--faint)" }}>
              <Layers size={15} /> No experiments yet — run an inversion in the Synthetic Lab and save it.
            </div>
          ) : (
            <div className="space-y-2">
              {experiments.map((e) => (
                <Link key={e.id} href="/experiments" className="panel-flat flex items-center gap-3 px-3 py-2.5 hover:border-[var(--accent)] transition-colors">
                  <span className="chip">{e.kind}</span>
                  <span className="text-[12.5px] font-medium truncate">{e.name}</span>
                  <span className="mono text-[10px] ml-auto shrink-0" style={{ color: "var(--faint)" }}>
                    {new Date(e.createdAt).toLocaleDateString()}
                  </span>
                </Link>
              ))}
            </div>
          )}
          <div className="flex items-center gap-2 mt-4 text-[11px]" style={{ color: "var(--faint)" }}>
            <ShieldCheck size={13} style={{ color: "var(--accent)" }} />
            CPU-only · deterministic seeds · Tauri-ready (Next.js + Python bridge)
            <Zap size={13} className="ml-auto" style={{ color: "var(--amber)" }} />
          </div>
        </Panel>
      </div>
    </div>
  );
}
