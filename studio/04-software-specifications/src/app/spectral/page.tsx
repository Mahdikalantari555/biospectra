"use client";
import { useEffect, useState } from "react";
import { Btn, Card, Notice, PageHeader, Plot, Td, Th, VectorEditor } from "@/components/ui";
import { api, fmt, useWorkspace } from "@/lib/client";
import { ParamVector } from "@/lib/prosail/params";

export default function SpectralAnalysis() {
  const [ws, setWs] = useWorkspace();
  const [B, setB] = useState<ParamVector | null>(null);
  const [A, setA] = useState<any>(null);
  const [Bs, setBs] = useState<any>(null);
  const [err, setErr] = useState("");
  const [showLeaf, setShowLeaf] = useState(true);
  const [srfBands, setSrfBands] = useState<{ id: string; center: number; fwhm: number }[]>([]);
  const b = B ?? { ...ws.point, Cw: ws.point.Cw * 0.5 };

  const run = async () => {
    setErr("");
    try {
      setA(await api("/api/compute", { op: "spectrum", params: ws.point, srfId: ws.srfId }));
      setBs(await api("/api/compute", { op: "spectrum", params: b, srfId: ws.srfId }));
    } catch (e) {
      setErr((e as Error).message);
    }
  };
  useEffect(() => {
    api<any>("/api/settings").then((s) => setSrfBands(s.bands)).catch(() => {});
  }, []);
  useEffect(() => {
    const t = setTimeout(run, 300);
    return () => clearTimeout(t);
  }, [JSON.stringify(ws.point), JSON.stringify(b), ws.srfId]); // eslint-disable-line

  const shapes = srfBands.map((s) => ({ type: "rect", xref: "x", yref: "paper", x0: s.center - s.fwhm / 2, x1: s.center + s.fwhm / 2, y0: 0, y1: 1, fillcolor: "rgba(15,118,110,0.10)", line: { width: 0 }, layer: "below" }));
  const traces: any[] = [];
  if (A) {
    traces.push({ x: A.wl, y: A.rsot, mode: "lines", name: "A canopy ρ", line: { color: "#0f766e", width: 1.8 } });
    if (showLeaf) traces.push({ x: A.wl, y: A.leafR, mode: "lines", name: "A leaf R (PROSPECT)", line: { color: "#0f766e", dash: "dot", width: 1 } }, { x: A.wl, y: A.leafT, mode: "lines", name: "A leaf T", line: { color: "#0f766e", dash: "dash", width: 1 } });
    traces.push({ x: A.bandCenters, y: A.bands, mode: "markers", name: "A S2 bands", marker: { color: "#0f766e", size: 9, symbol: "diamond" } });
  }
  if (Bs) {
    traces.push({ x: Bs.wl, y: Bs.rsot, mode: "lines", name: "B canopy ρ", line: { color: "#b45309", width: 1.8 } });
    if (showLeaf) traces.push({ x: Bs.wl, y: Bs.leafR, mode: "lines", name: "B leaf R", line: { color: "#b45309", dash: "dot", width: 1 } });
    traces.push({ x: Bs.bandCenters, y: Bs.bands, mode: "markers", name: "B S2 bands", marker: { color: "#b45309", size: 9, symbol: "diamond" } });
  }

  return (
    <div>
      <PageHeader title="Spectral Analysis" subtitle="Forward model explorer: canopy reflectance (4SAIL bidirectional factor), leaf R/T (PROSPECT-D) and Sentinel-2 band simulation for two parameter sets." fa="مقایسه طیف‌های شبیه‌سازی‌شده برای دو مجموعه پارامتر و باندهای Sentinel-2 (با SRF)." />
      {err && <Notice tone="red">{err}</Notice>}
      <div className="grid gap-4 xl:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
        <div className="space-y-4">
          <Card title="Parameter set A">
            <VectorEditor v={ws.point} onChange={(point) => setWs({ point })} />
          </Card>
          <Card title="Parameter set B" right={<Btn onClick={() => setB({ ...ws.point })}>Copy A</Btn>}>
            <VectorEditor v={b} onChange={setB} />
          </Card>
        </div>
        <div className="space-y-4">
          <Card title="Reflectance spectra (400–2500 nm, shaded = S2 band FWHM)" right={<label className="flex items-center gap-1 text-[12px]"><input type="checkbox" checked={showLeaf} onChange={(e) => setShowLeaf(e.target.checked)} /> leaf R/T</label>}>
            <Plot data={traces} layout={{ shapes, xaxis: { title: { text: "wavelength (nm)" } }, yaxis: { title: { text: "reflectance / transmittance" }, rangemode: "tozero" } }} height={430} />
          </Card>
          {A && Bs && (
            <Card title="Simulated Sentinel-2 band reflectance (SRF-weighted)">
              <table className="w-full border-collapse">
                <thead><tr><Th>Band</Th><Th>Centre nm</Th><Th>A</Th><Th>B</Th><Th>B − A</Th></tr></thead>
                <tbody>
                  {A.bandIds.map((id: string, i: number) => (
                    <tr key={id}><Td className="font-sans font-medium">{id}</Td><Td>{fmt(A.bandCenters[i], 1)}</Td><Td>{fmt(A.bands[i], 4)}</Td><Td>{fmt(Bs.bands[i], 4)}</Td><Td>{fmt(Bs.bands[i] - A.bands[i], 4)}</Td></tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
