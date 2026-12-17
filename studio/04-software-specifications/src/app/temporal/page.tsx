"use client";
import { useEffect, useMemo, useState } from "react";
import { RasterCanvas } from "@/components/RasterCanvas";
import { Badge, Btn, Card, JobsPanel, Notice, PageHeader, Plot, Sel, useJobs } from "@/components/ui";
import { api, fmt, useWorkspace } from "@/lib/client";

const NODATA = -9999;
async function fetchBand(jobId: number, band: string): Promise<{ w: number; h: number; data: Float32Array }> {
  const r = await fetch(`/api/jobs/${jobId}?band=${encodeURIComponent(band)}`);
  if (!r.ok) throw new Error("band fetch failed");
  return { w: parseInt(r.headers.get("x-width")!, 10), h: parseInt(r.headers.get("x-height")!, 10), data: new Float32Array(await r.arrayBuffer()) };
}

export default function Temporal() {
  const [ws] = useWorkspace();
  const { jobs, reload } = useJobs();
  const [rasters, setRasters] = useState<any[]>([]);
  const [sel, setSel] = useState<number[]>([]);
  const [msg, setMsg] = useState("");
  const [param, setParam] = useState("Cw");
  const [maps, setMaps] = useState<Record<number, { val: Float32Array; sig?: Float32Array; st: Float32Array; w: number; h: number }>>({});
  const [pix, setPix] = useState<{ x: number; y: number } | null>(null);
  const [A, setA] = useState<number | null>(null);
  const [B, setB] = useState<number | null>(null);

  useEffect(() => {
    api<any[]>("/api/rasters").then(setRasters).catch((e) => setMsg(e.message));
  }, []);

  // latest finished job per raster (selected rasters), ordered by date
  const series = useMemo(() => {
    const out: { raster: any; job: any }[] = [];
    for (const id of sel) {
      const job = jobs.filter((j) => j.type === "raster" && j.status === "done" && (j as any).rasterId === id).sort((a, b) => b.id - a.id)[0];
      const raster = rasters.find((r) => r.id === id);
      if (job && raster) out.push({ raster, job });
    }
    return out.sort((a, b) => (a.raster.acquisitionDate ?? "").localeCompare(b.raster.acquisitionDate ?? "") || a.raster.id - b.raster.id);
  }, [jobs, sel, rasters]);

  useEffect(() => {
    (async () => {
      const m: typeof maps = {};
      for (const s of series) {
        try {
          const v = await fetchBand(s.job.id, param);
          const st = await fetchBand(s.job.id, "STATUS");
          let sig;
          if (s.job.summary.bands.includes(`sigma_${param}`)) sig = (await fetchBand(s.job.id, `sigma_${param}`)).data;
          m[s.job.id] = { val: v.data, sig, st: st.data, w: v.w, h: v.h };
        } catch {}
      }
      setMaps(m);
      if (series.length >= 2) {
        setA((a) => a ?? series[0].job.id);
        setB((b) => b ?? series[series.length - 1].job.id);
      }
    })();
  }, [series.map((s) => s.job.id).join(), param]); // eslint-disable-line

  const run = async () => {
    const R = ws.raster;
    const list = sel.map((rasterId) => ({ rasterId, bandMap: R.bandMap, scale: R.scale, offset: R.offset, mask: { ...R.mask }, roi: R.roi, aggregate: R.aggregate, geometry: R.geometry, cfg: ws.cfg, settings: ws.settings, step: ws.step, withSigma: true, tileRows: 16 }));
    try {
      await api("/api/jobs", { type: "raster", rasters: list, name: "Temporal series", srfId: ws.srfId });
      reload();
      setMsg(`${list.length} dates queued; each date is inverted independently (no temporal regularisation in v1).`);
    } catch (e) {
      setMsg((e as Error).message);
    }
  };

  const mean_sd = series.map((s) => {
    const st = s.job.summary.stats[param];
    return { date: s.raster.acquisitionDate ?? `#${s.raster.id}`, mean: st?.mean, sd: st?.sd, n: st?.n };
  });
  const pixSeries = series.map((s) => {
    const m = maps[s.job.id];
    if (!m || !pix) return null;
    const i = pix.y * m.w + pix.x;
    return m.st[i] === 4 ? { v: m.val[i], s: m.sig ? m.sig[i] : 0 } : null;
  });
  const mA = A ? maps[A] : null;
  const mB = B ? maps[B] : null;
  const diff = useMemo(() => {
    if (!mA || !mB || mA.w !== mB.w || mA.h !== mB.h) return null;
    const d = new Float32Array(mA.val.length).fill(NODATA);
    let mx = 1e-9;
    for (let i = 0; i < d.length; i++) if (mA.st[i] === 4 && mB.st[i] === 4) {
      d[i] = mB.val[i] - mA.val[i];
      mx = Math.max(mx, Math.abs(d[i]));
    }
    return { d, mx };
  }, [mA, mB]);
  const first = series[0] ? maps[series[0].job.id] : null;
  const dateOf = (jobId: number | null) => series.find((s) => s.job.id === jobId)?.raster.acquisitionDate ?? jobId;

  return (
    <div>
      <PageHeader title="Temporal Analysis" subtitle="Multi-date inversion (each date independent), parameter time series and change maps. Temporal regularisation is a planned extension." fa="پردازش چندتاریخه: وارون‌سازی مستقل هر تاریخ، سری زمانی پارامترها و نقشه تغییرات." />
      {msg && <div className="mb-3"><Notice tone="blue">{msg}</Notice></div>}
      <div className="grid gap-4 xl:grid-cols-[340px_minmax(0,1fr)]">
        <div className="space-y-4">
          <Card title="Acquisition dates (rasters)">
            <div className="max-h-64 space-y-1 overflow-y-auto">
              {rasters.map((r) => (
                <label key={r.id} className="flex items-start gap-2 rounded border border-slate-200 p-1.5 text-[12px]">
                  <input type="checkbox" checked={sel.includes(r.id)} onChange={(e) => setSel(e.target.checked ? [...sel, r.id] : sel.filter((x) => x !== r.id))} />
                  <span><b>#{r.id}</b> {r.acquisitionDate ?? "no date"} · {r.width}×{r.height}<br /><span className="text-slate-500">{r.name}</span></span>
                </label>
              ))}
              {!rasters.length && <p className="text-[12px] text-slate-500">Create demo scenes in the Satellite Lab first.</p>}
            </div>
            <p className="mt-2 text-[11px] text-slate-500">Uses the band mapping, masks, geometry, constraints and algorithm currently set in the Satellite Lab / workspace. All dates must share the same band layout.</p>
            <Btn variant="primary" className="mt-2 w-full" disabled={!sel.length} onClick={run}>Run selected dates (background)</Btn>
          </Card>
          <Card title="Jobs"><JobsPanel jobs={jobs} reload={reload} filter={(j) => j.type === "raster"} /></Card>
        </div>
        <div className="space-y-4">
          {series.length === 0 ? <Notice tone="blue">Select dates and run (or select dates that already have finished jobs).</Notice> : (
            <>
              <Card title="Time series of the scene mean ± sd (retrieved pixels)" right={<Sel className="!w-28" value={param} onChange={setParam} options={Object.keys(series[0].job.summary.stats).filter((k) => !k.startsWith("sigma_")).map((k) => ({ value: k, label: k }))} />}>
                <Plot data={[{ x: mean_sd.map((m) => m.date), y: mean_sd.map((m) => m.mean), error_y: { type: "data", array: mean_sd.map((m) => m.sd), visible: true }, mode: "lines+markers", marker: { color: "#0f766e" }, name: `${param} mean` }]} layout={{ yaxis: { title: { text: param } }, xaxis: { type: "category" } }} height={280} />
              </Card>
              <div className="grid gap-4 lg:grid-cols-2">
                <Card title="Pixel time series (click map)">
                  {first && <RasterCanvas width={first.w} height={first.h} scalar={Float32Array.from(first.val, (v, i) => (first.st[i] === 4 ? v : NODATA))} nodata={NODATA} vmin={Math.min(...Array.from(first.val).filter((v) => v !== NODATA))} vmax={Math.max(...Array.from(first.val))} status={Uint8Array.from(first.st, (s) => (s === 4 ? 4 : s))} marker={pix} onPixel={(x, y) => setPix({ x, y })} maxWidth={360} />}
                  {pix && <Plot data={[{ x: series.map((s) => s.raster.acquisitionDate ?? s.raster.id), y: pixSeries.map((p) => p?.v ?? null), error_y: { type: "data", array: pixSeries.map((p) => p?.s ?? 0), visible: true }, mode: "lines+markers", marker: { color: "#b45309" } }]} layout={{ title: { text: `pixel (${pix.x},${pix.y}) ${param} ± σ`, font: { size: 12 } }, xaxis: { type: "category" } }} height={220} />}
                  <p className="text-[11px] text-slate-500">Gaps = masked (cloud/shadow) on that date. Error bars = Jacobian σ.</p>
                </Card>
                <Card title="Change map (B − A)" right={<div className="flex gap-1"><Sel className="!w-24" value={String(A)} onChange={(v) => setA(parseInt(v, 10))} options={series.map((s) => ({ value: String(s.job.id), label: `A ${s.raster.acquisitionDate ?? s.job.id}` }))} /><Sel className="!w-24" value={String(B)} onChange={(v) => setB(parseInt(v, 10))} options={series.map((s) => ({ value: String(s.job.id), label: `B ${s.raster.acquisitionDate ?? s.job.id}` }))} /></div>}>
                  {diff && mA ? (
                    <>
                      <RasterCanvas width={mA.w} height={mA.h} scalar={Float32Array.from(diff.d, (v) => (v === NODATA ? NODATA : v))} nodata={NODATA} cmap="diverging" vmin={-diff.mx} vmax={diff.mx} maxWidth={360} />
                      <div className="mt-1 flex items-center gap-2 text-[11px]"><Badge>blue: decrease</Badge><Badge tone="red">red: increase</Badge><span className="font-mono">±{fmt(diff.mx, 4)} {param}</span></div>
                      <p className="text-[11px] text-slate-500">Only pixels valid on both dates ({String(dateOf(A))} → {String(dateOf(B))}).</p>
                    </>
                  ) : <p className="text-[12px] text-slate-500">Need two dates with identical grids.</p>}
                </Card>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
