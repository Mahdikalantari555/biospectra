"use client";
import { useEffect, useMemo, useState } from "react";
import { RasterCanvas } from "@/components/RasterCanvas";
import { Badge, Card, Notice, PageHeader, Plot, Sel, Td, Th, useJobs } from "@/components/ui";
import { api, fmt } from "@/lib/client";

const NODATA = -9999;
const STATUS_NAMES = ["no-data", "masked", "invalid", "outside ROI", "retrieved"];

async function fetchBand(jobId: number, band: string): Promise<{ w: number; h: number; data: Float32Array }> {
  const r = await fetch(`/api/jobs/${jobId}?band=${encodeURIComponent(band)}`);
  if (!r.ok) throw new Error("band fetch failed");
  return { w: parseInt(r.headers.get("x-width")!, 10), h: parseInt(r.headers.get("x-height")!, 10), data: new Float32Array(await r.arrayBuffer()) };
}

export default function ResultsExplorer() {
  const { jobs } = useJobs();
  const done = jobs.filter((j) => j.type === "raster" && j.status === "done");
  const [jobId, setJobId] = useState<number | null>(null);
  const job = done.find((j) => j.id === jobId) ?? done[0] ?? null;
  const [bands, setBands] = useState<Record<string, Float32Array>>({});
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const [band, setBand] = useState("Cw");
  const [pix, setPix] = useState<{ x: number; y: number } | null>(null);
  const [valid, setValid] = useState<any>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!job) return;
    setBands({});
    setPix(null);
    setValid(null);
    const names: string[] = job.summary.bands;
    Promise.all(names.map(async (n) => [n, await fetchBand(job.id, n)] as const))
      .then((arr) => {
        setBands(Object.fromEntries(arr.map(([n, b]) => [n, b.data])));
        setSize({ w: arr[0][1].w, h: arr[0][1].h });
      })
      .catch((e) => setErr(e.message));
    api<any>(`/api/jobs/${job.id}?validate=1`).then(setValid).catch(() => {});
  }, [job?.id]); // eslint-disable-line

  const arr = bands[band];
  const status = bands["STATUS"];
  const stats = useMemo(() => {
    if (!arr || !status) return null;
    const v: number[] = [];
    for (let i = 0; i < arr.length; i++) if (status[i] === 4 && arr[i] !== NODATA && Number.isFinite(arr[i])) v.push(arr[i]);
    v.sort((a, b) => a - b);
    return { v, lo: v[Math.floor(v.length * 0.02)] ?? 0, hi: v[Math.floor(v.length * 0.98)] ?? 1 };
  }, [arr, status]);
  const scalar = useMemo(() => {
    if (!arr || !status) return undefined;
    const o = Float32Array.from(arr);
    for (let i = 0; i < o.length; i++) if (status[i] !== 4) o[i] = NODATA;
    return o;
  }, [arr, status]);
  const statusU8 = useMemo(() => (status ? Uint8Array.from(status, (s) => (s === 4 ? 4 : s)) : undefined), [status]);
  const S = job?.summary;
  const idx = pix && size ? pix.y * size.w + pix.x : -1;
  const paramBands: string[] = S?.bands?.filter((b: string) => b !== "STATUS") ?? [];

  return (
    <div>
      <PageHeader title="Results Explorer" subtitle="Maps of retrieved parameters, uncertainty and RMSE (GeoTIFF output with preserved CRS & affine transform), histograms, per-pixel inspection and validation against known truth." fa="نقشه‌های EWT، LAI، Cab، Cm، RMSE و عدم‌قطعیت؛ خروجی GeoTIFF با حفظ CRS و Affine Transform." />
      {err && <Notice tone="red">{err}</Notice>}
      {!done.length ? (
        <Notice tone="blue">No finished raster jobs yet. Run an inversion in the Satellite Lab (demo scenes are available there).</Notice>
      ) : (
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
          <div className="space-y-4">
            <Card title="Map" right={<div className="flex gap-2"><Sel className="!w-64" value={String(job?.id)} onChange={(v) => setJobId(parseInt(v, 10))} options={done.map((j) => ({ value: String(j.id), label: `#${j.id} ${j.label}` }))} /><Sel className="!w-32" value={band} onChange={setBand} options={paramBands.map((b) => ({ value: b, label: b }))} /></div>}>
              {size && scalar && statusU8 ? (
                <div className="flex flex-wrap gap-4">
                  <RasterCanvas width={size.w} height={size.h} scalar={scalar} nodata={NODATA} vmin={stats?.lo} vmax={stats?.hi} status={statusU8.map((s) => (s === 4 ? 4 : s === 3 ? 4 : s))} overlay marker={pix} onPixel={(x, y) => setPix({ x, y })} maxWidth={620} />
                  <div className="min-w-[150px] text-[12px]">
                    <div className="mb-1 font-semibold text-slate-600">Legend ({band})</div>
                    <div className="h-3 w-40 rounded" style={{ background: "linear-gradient(90deg,#440154,#3b528b,#21918c,#5ec962,#fde725)" }} />
                    <div className="flex w-40 justify-between font-mono text-[11px]"><span>{fmt(stats?.lo, 4)}</span><span>{fmt(stats?.hi, 4)}</span></div>
                    <p className="mt-2 text-[11px] text-slate-500">Grey/magenta/dark = non-retrieved pixels (masked, no-data). Stretch: 2–98 %.</p>
                    <a className="mt-2 inline-block text-teal-700 underline" href={`/api/jobs/${job!.id}?download=1`}>Download GeoTIFF</a>
                  </div>
                </div>
              ) : <p className="text-[13px] text-slate-500">Loading bands…</p>}
            </Card>
            {stats && (
              <Card title={`Histogram — ${band} (${stats.v.length} retrieved pixels)`}>
                <Plot data={[{ type: "histogram", x: stats.v, marker: { color: "#0f766e" }, nbinsx: 40 }]} layout={{ xaxis: { title: { text: band } }, yaxis: { title: { text: "pixels" } } }} height={240} />
              </Card>
            )}
          </div>
          <div className="space-y-4">
            {S && (
              <Card title="Georeferencing & run summary">
                <dl className="grid grid-cols-[90px_1fr] gap-y-1 font-mono text-[11.5px]">
                  <dt className="text-slate-500">CRS</dt><dd>{S.crs ?? "—"}</dd>
                  <dt className="text-slate-500">Grid</dt><dd>{S.width} × {S.height}{S.aggregate > 1 ? ` (aggregated ${S.aggregate}×)` : ""}</dd>
                  <dt className="text-slate-500">Affine</dt><dd>x0 {S.transform.originX}, y0 {S.transform.originY}, px {S.transform.pixelX}, py {S.transform.pixelY}</dd>
                  <dt className="text-slate-500">Time</dt><dd>{fmt(S.seconds, 1)} s</dd>
                  <dt className="text-slate-500">Checksum</dt><dd>{S.checksum}</dd>
                </dl>
                <table className="mt-2 w-full border-collapse"><tbody>
                  {Object.entries(S.statusCount).map(([k, v]) => <tr key={k}><Td className="font-sans">{k}</Td><Td>{String(v)}</Td></tr>)}
                </tbody></table>
              </Card>
            )}
            <Card title="Selected pixel">
              {pix && idx >= 0 ? (
                <>
                  <p className="mb-1 text-[12px]">({pix.x}, {pix.y}) <Badge tone={bands["STATUS"]?.[idx] === 4 ? "green" : "amber"}>{STATUS_NAMES[bands["STATUS"]?.[idx]] ?? "?"}</Badge></p>
                  <table className="w-full border-collapse"><thead><tr><Th>Band</Th><Th>Value</Th></tr></thead>
                    <tbody>{paramBands.map((b) => <tr key={b}><Td className="font-sans">{b}</Td><Td>{bands[b]?.[idx] === NODATA ? "–" : fmt(bands[b]?.[idx], 5)}</Td></tr>)}</tbody></table>
                </>
              ) : <p className="text-[12px] text-slate-500">Click a pixel on the map.</p>}
            </Card>
            {S?.stats && (
              <Card title="Statistics over retrieved pixels">
                <table className="w-full border-collapse"><thead><tr><Th>Band</Th><Th>mean</Th><Th>sd</Th><Th>min</Th><Th>max</Th></tr></thead>
                  <tbody>{Object.entries(S.stats as Record<string, any>).map(([k, v]) => <tr key={k}><Td className="font-sans">{k}</Td><Td>{fmt(v.mean, 4)}</Td><Td>{fmt(v.sd, 4)}</Td><Td>{fmt(v.min, 4)}</Td><Td>{fmt(v.max, 4)}</Td></tr>)}</tbody></table>
              </Card>
            )}
            {valid?.available && (
              <Card title="Validation vs known truth (demo scene)">
                <table className="w-full border-collapse"><thead><tr><Th>Param</Th><Th>RMSE</Th><Th>MAE</Th><Th>Bias</Th><Th>Rel %</Th><Th>R²</Th></tr></thead>
                  <tbody>{["Cw", "LAI", "Cab", "Cm"].filter((k) => valid[k]).map((k) => <tr key={k}><Td className="font-sans">{k}</Td><Td>{fmt(valid[k].rmse, 4)}</Td><Td>{fmt(valid[k].mae, 4)}</Td><Td>{fmt(valid[k].bias, 4)}</Td><Td>{fmt(valid[k].relErrPct, 1)}</Td><Td>{fmt(valid[k].r2, 3)}</Td></tr>)}</tbody></table>
                <p className="mt-1 text-[11px] text-slate-500">The demo scene is generated by the same forward model (inverse crime) — real data will perform worse.</p>
              </Card>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
