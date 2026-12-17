import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Shell } from "@/components/Shell";
import "./globals.css";

export const metadata: Metadata = {
  title: "PROSAIL Inversion Studio",
  description: "Scientific PROSPECT-D + 4SAIL inversion environment for EWT retrieval from Sentinel-2.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    
        {children}
      
  );
}


src/app/page.tsx
"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Badge, Btn, Card, Notice, PageHeader, Td, Th } from "@/components/ui";
import { api } from "@/lib/client";

interface Settings {
  storageMode: string;
  modelVersion: string;
  srf: { id: string; name: string; source: string }[];
  bands: { id: string; center: number; fwhm: number; res: number }[];
}
interface Test {
  name: string;
  category: string;
  pass: boolean;
  detail: string;
}

export default function Dashboard() {
  const [s, setS] = useState<Settings | null>(null);
  const [tests, setTests] = useState<{ tests: Test[]; passed: number; total: number; seconds: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [exps, setExps] = useState<any[]>([]);
  const [rasters, setRasters] = useState<any[]>([]);
  const [msg, setMsg] = useState("");
  const file = useRef<HTMLInputElement>(null);

  const load = async () => {
    setS(await api<Settings>("/api/settings"));
    setExps(await api<any[]>("/api/experiments"));
    setRasters(await api<any[]>("/api/rasters"));
  };
  useEffect(() => {
    load().catch((e) => setMsg(e.message));
  }, []);

  const runTests = async () => {
    setBusy(true);
    try {
      setTests(await api("/api/settings?selftest=1"));
    } catch (e) {
      setMsg((e as Error).message);
    }
    setBusy(false);
  };
  const upload = async (f: File) => {
    const fd = new FormData();
    fd.append("file", f);
    fd.append("name", f.name);
    try {
      await api("/api/settings", fd);
      setMsg("SRF set uploaded.");
      load();
    } catch (e) {
      setMsg((e as Error).message);
    }
  };

  return (
    <div>
      <PageHeader
        title="Dashboard"
        subtitle="Shared scientific engine for Synthetic Lab and Satellite Lab — PROSPECT-D + 4SAIL forward model, five inversion algorithms, sensitivity & uncertainty analysis."
        fa="هر دو محیط (آزمایش مصنوعی و تصاویر ماهواره‌ای) از یک موتور علمی مشترک استفاده می‌کنند. اصل پروژه: صحت علمی و بازتولیدپذیری نتایج."
      />
      {msg && (
        <div className="mb-3">
          <Notice tone="blue">{msg}</Notice>
        </div>
      )}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Scientific audit — self tests" className="lg:col-span-2" right={<Btn variant="primary" onClick={runTests} disabled={busy}>{busy ? "Running…" : "Run test suite"}</Btn>}>
          {!tests && <p className="text-[13px] text-slate-600">Runs physics checks (agreement with reference Python PROSAIL 2.0.5, energy conservation, monotonic responses), numerical checks, noise-free recovery for all five algorithms, Jacobian-uncertainty independence from RMSE and seed reproducibility.</p>}
          {tests && (
            <>
              <div className="mb-2 flex items-center gap-2 text-[13px]">
                <Badge tone={tests.passed === tests.total ? "green" : "red"}>
                  {tests.passed}/{tests.total} passed
                </Badge>
                <span className="text-slate-500">{tests.seconds.toFixed(1)} s</span>
              </div>
              <table className="w-full border-collapse">
                <thead>
                  <tr>
                    <Th>Result</Th>
                    <Th>Test</Th>
                    <Th>Detail</Th>
                  </tr>
                </thead>
                <tbody>
                  {tests.tests.map((t) => (
                    <tr key={t.name}>
                      <Td>
                        <Badge tone={t.pass ? "green" : "red"}>{t.pass ? "PASS" : "FAIL"}</Badge>
                      </Td>
                      <Td className="font-sans">
                        {t.name}
                        <div className="text-[10px] uppercase text-slate-400">{t.category}</div>
                      </Td>
                      <Td className="text-[11px] text-slate-600">{t.detail}</Td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </Card>

        <div className="space-y-4">
          <Card title="Model & provenance">
            <p className="font-mono text-[11.5px] leading-5 text-slate-700">{s?.modelVersion}</p>
            <p className="mt-2 text-[12px] text-slate-600">
              Leaf optical data: PROSPECT-D (Féret et al. 2017). Soil: dry/wet mixture. Target variable <b>EWT = Cw</b> (cm).
            </p>
            <div className="mt-3">
              <div className="mb-1 text-[11px] font-semibold uppercase text-slate-500">Storage mode (experiments)</div>
              <div className="flex gap-1">
                {["project", "database", "hybrid"].map((m) => (
                  <Btn key={m} variant={s?.storageMode === m ? "primary" : "default"} className="flex-1 capitalize" onClick={async () => { await api("/api/settings", { storageMode: m }); load(); }}>
                    {m}
                  </Btn>
                ))}
              </div>
              <p className="mt-1 text-[11px] text-slate-500">Hybrid (default): metadata, config and summaries in PostgreSQL; heavy results and rasters on disk (data/).</p>
            </div>
          </Card>
          <Card title="Library">
            <ul className="space-y-1 text-[13px]">
              <li>
                <Link className="text-teal-700 underline" href="/experiments">{exps.length} experiments</Link>
              </li>
              <li>
                <Link className="text-teal-700 underline" href="/satellite">{rasters.length} rasters</Link> registered
              </li>
            </ul>
          </Card>
        </div>

        <Card title="Sentinel-2 bands & SRF" className="lg:col-span-2" right={<><input ref={file} type="file" accept=".csv,.tsv,.txt" hidden onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} /><Btn onClick={() => file.current?.click()}>Upload ESA SRF (CSV)</Btn></>}>
          <Notice>
            The built-in SRF is an <b>analytic approximation</b> (super-Gaussian from ESA centre wavelength/FWHM). For publication-grade work upload the official ESA SRF table as CSV (first column wavelength in nm, columns B2…B12 incl. B8A) and select it in the labs.
          </Notice>
          <table className="mt-3 w-full border-collapse">
            <thead>
              <tr>
                <Th>Band</Th>
                <Th>Centre (nm)</Th>
                <Th>FWHM (nm)</Th>
                <Th>Native res.</Th>
                <Th>EWT relevance</Th>
              </tr>
            </thead>
            <tbody>
              {s?.bands.map((b) => (
                <tr key={b.id}>
                  <Td className="font-sans font-medium">{b.id}</Td>
                  <Td>{b.center}</Td>
                  <Td>{b.fwhm}</Td>
                  <Td>{b.res} m</Td>
                  <Td className="font-sans text-[11px] text-slate-500">{b.id === "B8A" || b.id === "B11" || b.id === "B12" ? "water absorption / SWIR (primary)" : b.id === "B4" || b.id === "B5" ? "chlorophyll" : b.id === "B8" || b.id === "B7" ? "structure / LAI" : "–"}</Td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-[11px] text-slate-500">SRF sets available: {s?.srf.map((x) => x.name).join(" · ")}</p>
        </Card>

        <Card title="Workflow">
          <ol className="list-decimal space-y-1.5 pl-5 text-[13px] text-slate-700">
            <li><Link className="text-teal-700 underline" href="/synthetic">Synthetic Lab</Link>: generate truth + noise, compare algorithms.</li>
            <li><Link className="text-teal-700 underline" href="/sensitivity">Sensitivity</Link>: identifiability of EWT, profile likelihood.</li>
            <li><Link className="text-teal-700 underline" href="/satellite">Satellite Lab</Link>: load GeoTIFF, map bands, mask, ROI, run.</li>
            <li><Link className="text-teal-700 underline" href="/results">Results</Link> &amp; <Link className="text-teal-700 underline" href="/temporal">Temporal</Link>.</li>
          </ol>
          <Notice tone="blue">
            <b>Scientific caution.</b> Surface reflectance (L2A) still contains residual atmospheric and adjacency effects. Low spectral RMSE does not mean accurate EWT — always report the Jacobian/profile uncertainty.
          </Notice>
        </Card>
      </div>
    </div>
  );
}
