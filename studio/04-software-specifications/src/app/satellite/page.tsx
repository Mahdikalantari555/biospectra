"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { RasterCanvas, b64ToU8 } from "@/components/RasterCanvas";
import { InvSettingsForm, SrfSelect } from "@/components/forms";
import { Badge, Btn, Card, Field, JobsPanel, Notice, Num, PageHeader, ParamTable, Plot, Sel, useJobs } from "@/components/ui";
import { api, defaultRasterSetup, fmt, useWorkspace } from "@/lib/client";
import { BAND_IDS, S2_BANDS } from "@/lib/prosail/srf";

interface RasterRow {
  id: number;
  name: string;
  acquisitionDate: string | null;
  width: number;
  height: number;
  bandCount: number;
  crs: string | null;
  resX: number;
  resY: number;
  originX: number;
  originY: number;
  nodata: number | null;
  bandInfo: { index: number; description: string }[];
  isDemo: number;
  guess?: { map: number[]; sclBand: number | null; how: string };
}

export default function SatelliteLab() {
  const [ws, setWs] = useWorkspace();
  const [rasters, setRasters] = useState<RasterRow[]>([]);
  const [cur, setCur] = useState<RasterRow | null>(null);
  const [msg, setMsg] = useState("");
  const [tool, setTool] = useState<"pixel" | "rect" | "polygon">("pixel");
  const [rgbSel, setRgbSel] = useState<[number, number, number]>([3, 2, 1]);
  const [prev, setPrev] = useState<{ w: number; h: number; f: number; rgb: Uint8Array; status: Uint8Array; counts: number[] } | null>(null);
  const [overlay, setOverlay] = useState(true);
  const [pix, setPix] = useState<{ x: number; y: number; refl: number[]; status: number; easting: number; northing: number } | null>(null);
  const [tileRows, setTileRows] = useState(16);
  const [withSigma, setWithSigma] = useState(true);
  const [runName, setRunName] = useState("Raster inversion");
  const fileRef = useRef<HTMLInputElement>(null);
  const [date, setDate] = useState("");
  const { jobs, reload } = useJobs();
  const R = ws.raster;
  const setR = (p: Partial<typeof R>) => setWs((w) => ({ raster: { ...w.raster, ...p } }));

  const loadList = async () => setRasters(await api<RasterRow[]>("/api/rasters"));
  useEffect(() => {
    loadList().catch((e) => setMsg(e.message));
  }, []);

  const select = async (id: number, resetMapping = true) => {
    const r = await api<RasterRow>(`/api/rasters/${id}`);
    setCur(r);
    if (resetMapping || R.rasterId !== id) {
      const g = r.guess!;
      setWs((w) => ({ raster: { ...defaultRasterSetup(), geometry: w.raster.geometry, rasterId: id, bandMap: g.map, mask: { ...defaultRasterSetup().mask, sclBand: g.sclBand, nodata: r.nodata }, scale: 0.0001 } }));
      setRgbSel([g.map[2], g.map[1], g.map[0]]);
    }
  };
  useEffect(() => {
    if (R.rasterId && !cur) select(R.rasterId, false).catch(() => {});
  }, [R.rasterId]); // eslint-disable-line

  const config = () => ({ bandMap: R.bandMap, scale: R.scale, offset: R.offset, mask: R.mask, roi: R.roi });

  // preview refresh (debounced)
  useEffect(() => {
    if (!cur) return;
    const t = setTimeout(async () => {
      try {
        const p = await api<any>(`/api/rasters/${cur.id}`, { op: "preview", config: config(), rgb: rgbSel, maxSize: 640 });
        setPrev({ w: p.width, h: p.height, f: p.factor, rgb: b64ToU8(p.rgb), status: b64ToU8(p.status), counts: p.counts });
      } catch (e) {
        setMsg((e as Error).message);
      }
    }, 350);
    return () => clearTimeout(t);
  }, [cur?.id, JSON.stringify(R), rgbSel.join()]); // eslint-disable-line

  const upload = async (f: File) => {
    const fd = new FormData();
    fd.append("file", f);
    fd.append("name", f.name);
    if (date) fd.append("date", date);
    try {
      const r = await api<{ id: number; warnings: string[] }>("/api/rasters", fd);
      await loadList();
      await select(r.id);
      setMsg(r.warnings.length ? `Loaded with warnings: ${r.warnings.join(" · ")}` : "GeoTIFF loaded.");
    } catch (e) {
      setMsg((e as Error).message);
    }
  };
  const demo = async () => {
    setMsg("Generating demo scenes with the forward model…");
    const r = await api<{ ids: number[] }>("/api/rasters", { demo: true, dates: 3 });
    await loadList();
    await select(r.ids[0]);
    setMsg("3 demo dates created (UTM 39N, 20 m, 10 bands + SCL, clouds, nodata corner, progressive drought patch). Truth is stored for validation.");
  };
  const pickPixel = async (x: number, y: number) => {
    if (!cur) return;
    const p = await api<any>(`/api/rasters/${cur.id}`, { op: "pixel", config: config(), x, y });
    setPix(p);
    localStorage.setItem("prosail-studio.pixel", JSON.stringify({ rasterId: cur.id, x, y }));
  };
  const run = async () => {
    if (!cur) return;
    try {
      const jc = { rasterId: cur.id, bandMap: R.bandMap, scale: R.scale, offset: R.offset, mask: R.mask, roi: R.roi, aggregate: R.aggregate, geometry: R.geometry, cfg: ws.cfg, settings: ws.settings, step: ws.step, withSigma, tileRows };
      await api("/api/jobs", { type: "raster", raster: jc, name: runName, srfId: ws.srfId });
      reload();
      setMsg("Background job queued — progress is shown below. Results appear in Results Explorer.");
    } catch (e) {
      setMsg((e as Error).message);
    }
  };

  const bandOpts = cur ? cur.bandInfo.map((b) => ({ value: String(b.index), label: `${b.index}${b.description ? ` · ${b.description}` : ""}` })) : [];
  const resNote = R.aggregate > 1 && cur ? `Output pixel = ${(cur.resX * R.aggregate).toFixed(1)} units (${R.aggregate}×${R.aggregate} block mean of valid sub-pixels).` : "";

  return (
    <div>
      <PageHeader
        title="Satellite Lab"
        subtitle="Multiband Sentinel-2 L2A GeoTIFF → band mapping → masks → ROI → pixel-wise PROSAIL inversion. CRS and affine transform are preserved in the GeoTIFF outputs."
        fa="ورودی: GeoTIFF چندباندی بازتاب سطحی L2A. نگاشت باند، ماسک ابر/سایه/NoData، انتخاب ROI و اجرای وارون‌سازی پیکسلی (Tile-based) با حفظ CRS."
      />
      {msg && (
        <div className="mb-3">
          <Notice tone="blue">{msg}</Notice>
        </div>
      )}
      <div className="grid gap-4 xl:grid-cols-[320px_minmax(0,1fr)_340px]">
        <div className="space-y-4">
          <Card title="Data" right={<Btn onClick={demo}>Create demo scenes</Btn>}>
            <div className="mb-2 flex gap-2">
              <Field label="Acquisition date (optional)">
                <input type="date" className="w-full rounded border border-slate-300 px-2 py-1 text-[12px]" value={date} onChange={(e) => setDate(e.target.value)} />
              </Field>
            </div>
            <input ref={fileRef} type="file" accept=".tif,.tiff" hidden onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
            <Btn className="w-full" onClick={() => fileRef.current?.click()}>
              Upload multiband GeoTIFF…
            </Btn>
            <div className="mt-3 max-h-56 space-y-1 overflow-y-auto">
              {rasters.map((r) => (
                <button key={r.id} onClick={() => select(r.id)} className={`block w-full rounded border px-2 py-1 text-left text-[12px] ${cur?.id === r.id ? "border-teal-600 bg-teal-50" : "border-slate-200 hover:bg-slate-50"}`}>
                  <div className="truncate font-medium">#{r.id} {r.name}</div>
                  <div className="text-[10.5px] text-slate-500">{r.acquisitionDate ?? "no date"} · {r.width}×{r.height}×{r.bandCount} · {r.crs ?? "no CRS"} {r.isDemo ? "· demo" : ""}</div>
                </button>
              ))}
              {!rasters.length && <p className="text-[12px] text-slate-500">No rasters yet. Upload a GeoTIFF or create demo scenes.</p>}
            </div>
          </Card>
          {cur && (
            <Card title="Raster metadata">
              <dl className="grid grid-cols-[90px_1fr] gap-y-1 font-mono text-[11.5px]">
                <dt className="text-slate-500">CRS</dt><dd>{cur.crs ?? "—"}</dd>
                <dt className="text-slate-500">Size</dt><dd>{cur.width} × {cur.height} px, {cur.bandCount} bands</dd>
                <dt className="text-slate-500">Resolution</dt><dd>{fmt(cur.resX, 3)} × {fmt(cur.resY, 3)}</dd>
                <dt className="text-slate-500">Origin (UL)</dt><dd>{cur.originX}, {cur.originY}</dd>
                <dt className="text-slate-500">Extent</dt><dd>{fmt(cur.originX + cur.width * cur.resX, 1)}, {fmt(cur.originY - cur.height * cur.resY, 1)} (LR)</dd>
                <dt className="text-slate-500">NoData</dt><dd>{cur.nodata ?? "—"}</dd>
                <dt className="text-slate-500">Auto-map</dt><dd className="font-sans">{cur.guess?.how}</dd>
              </dl>
            </Card>
          )}
          <Card title="Spectral response">
            <SrfSelect value={ws.srfId} onChange={(srfId) => setWs({ srfId })} />
          </Card>
        </div>

        <div className="space-y-4">
          <Card
            title="Preview, mask & ROI"
            right={
              <div className="flex items-center gap-1">
                <Sel className="!w-24" value={tool} onChange={setTool} options={[{ value: "pixel", label: "Pixel" }, { value: "rect", label: "ROI rect" }, { value: "polygon", label: "ROI polygon" }]} />
                <Btn onClick={() => setR({ roi: { type: "none" } })}>Clear ROI</Btn>
                <label className="flex items-center gap-1 text-[11px]"><input type="checkbox" checked={overlay} onChange={(e) => setOverlay(e.target.checked)} />mask</label>
              </div>
            }
          >
            {!cur && <p className="text-[13px] text-slate-500">Select or create a raster.</p>}
            {cur && prev && (
              <div className="flex flex-wrap gap-4">
                <RasterCanvas width={prev.w} height={prev.h} factor={prev.f} rgb={prev.rgb} status={prev.status} overlay={overlay} roi={R.roi} tool={tool} marker={pix ? { x: pix.x, y: pix.y } : null} onPixel={pickPixel} onRoi={(roi) => setR({ roi })} maxWidth={560} />
                <div className="min-w-[190px] flex-1 text-[12px]">
                  <div className="mb-2 font-semibold text-slate-600">Pixel status</div>
                  {[
                    ["No-data", "#1e1e1e", 0],
                    ["Cloud / shadow / mask", "#e879f9", 1],
                    ["Invalid reflectance", "#fb923c", 2],
                    ["Outside ROI", "#555", 3],
                    ["Valid → inverted", "#22c55e", 4],
                  ].map(([n, c, i]) => (
                    <div key={n as string} className="flex items-center justify-between border-b border-slate-100 py-0.5">
                      <span className="flex items-center gap-1.5"><i className="inline-block h-3 w-3 rounded-sm" style={{ background: c as string }} />{n}</span>
                      <span className="font-mono">{prev.counts[i as number]}</span>
                    </div>
                  ))}
                  <p className="mt-1 text-[10.5px] text-slate-400">Counts at preview resolution (factor {prev.f.toFixed(2)}).</p>
                  <div className="mt-3 grid grid-cols-3 gap-1">
                    {[0, 1, 2].map((i) => (
                      <Field key={i} label={["R", "G", "B"][i] + " band"}>
                        <Sel value={String(rgbSel[i])} onChange={(v) => setRgbSel((s) => s.map((x, k) => (k === i ? parseInt(v, 10) : x)) as [number, number, number])} options={bandOpts} />
                      </Field>
                    ))}
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">ROI: {R.roi.type === "none" ? "whole scene" : R.roi.type}</p>
                </div>
              </div>
            )}
            {pix && (
              <div className="mt-3 grid gap-3 border-t border-slate-200 pt-3 lg:grid-cols-2">
                <div className="text-[12px]">
                  <div className="font-semibold">Pixel ({pix.x}, {pix.y}) <Badge tone={pix.status === 4 ? "green" : "amber"}>{["no-data", "masked", "invalid", "outside ROI", "valid"][pix.status]}</Badge></div>
                  <div className="font-mono text-[11px] text-slate-500">E {fmt(pix.easting, 1)} · N {fmt(pix.northing, 1)} ({cur?.crs})</div>
                  <Link className="mt-1 inline-block text-teal-700 underline" href="/workbench">Invert this pixel in the Workbench →</Link>
                </div>
                <Plot data={[{ x: BAND_IDS, y: pix.refl, mode: "lines+markers", marker: { color: "#0f766e" } }]} layout={{ margin: { l: 40, r: 10, t: 10, b: 30 }, yaxis: { title: { text: "ρ" } } }} height={170} />
              </div>
            )}
          </Card>
          <Card title="Processing jobs (background)">
            <JobsPanel jobs={jobs} reload={reload} filter={(j) => j.type === "raster"} />
            <Link className="mt-2 inline-block text-[12px] text-teal-700 underline" href="/results">Open Results Explorer →</Link>
          </Card>
        </div>

        <div className="space-y-4">
          <Card title="Band mapping (Sentinel-2 → source band)" right={<Btn onClick={() => cur && select(cur.id)}>Auto</Btn>}>
            <div className="grid grid-cols-2 gap-x-2 gap-y-1">
              {BAND_IDS.map((id, i) => (
                <Field key={id} label={`${id} · ${S2_BANDS[i].center} nm · ${S2_BANDS[i].res} m`}>
                  <Sel value={String(R.bandMap[i])} onChange={(v) => setR({ bandMap: R.bandMap.map((x, k) => (k === i ? parseInt(v, 10) : x)) })} options={bandOpts} />
                </Field>
              ))}
            </div>
            <div className="mt-2 grid grid-cols-2 gap-2">
              <Field label="Scale (DN → ρ)" hint="L2A: 1/10000">
                <Num value={R.scale} onChange={(scale) => setR({ scale })} step={0.0001} />
              </Field>
              <Field label="Offset" hint="baseline ≥04.00: −0.1">
                <Num value={R.offset} onChange={(offset) => setR({ offset })} step={0.01} />
              </Field>
            </div>
          </Card>
          <Card title="Resolution (10 m vs 20 m bands)">
            <Field label="Block aggregation factor" hint="1 = use the stack grid as provided (20 m bands must already be co-registered/resampled)">
              <Num value={R.aggregate} min={1} onChange={(v) => setR({ aggregate: Math.max(1, Math.round(v)) })} />
            </Field>
            <p className="mt-1 text-[11px] text-slate-500">{resNote || "Pixels of the 10 m bands (B2,B3,B4,B8) mixed with 20 m bands (B5–B8A,B11,B12) imply spatial mismatch; aggregate to the coarse grid to avoid fake sub-pixel information."}</p>
          </Card>
          <Card title="Masks & validity">
            <div className="grid grid-cols-2 gap-2">
              <Field label="SCL band">
                <Sel value={String(R.mask.sclBand ?? 0)} onChange={(v) => setR({ mask: { ...R.mask, sclBand: v === "0" ? null : parseInt(v, 10) } })} options={[{ value: "0", label: "none" }, ...bandOpts]} />
              </Field>
              <Field label="Mask band (≠0 invalid)">
                <Sel value={String(R.mask.maskBand ?? 0)} onChange={(v) => setR({ mask: { ...R.mask, maskBand: v === "0" ? null : parseInt(v, 10) } })} options={[{ value: "0", label: "none" }, ...bandOpts]} />
              </Field>
              <div className="col-span-2">
                <Field label="Invalid SCL classes" hint="0 nodata,1 saturated,3 cloud shadow,8/9 cloud,10 cirrus,11 snow">
                  <input className="w-full rounded border border-slate-300 px-2 py-1 font-mono text-[12px]" value={R.mask.sclInvalid.join(",")} onChange={(e) => setR({ mask: { ...R.mask, sclInvalid: e.target.value.split(",").map((x) => parseInt(x, 10)).filter(Number.isFinite) } })} />
                </Field>
              </div>
              <Field label="NoData value (band 1 raw)">
                <Num value={R.mask.nodata ?? -1} onChange={(v) => setR({ mask: { ...R.mask, nodata: v } })} />
              </Field>
              <label className="mt-5 flex items-center gap-1 text-[12px]"><input type="checkbox" checked={R.mask.nodata === null} onChange={(e) => setR({ mask: { ...R.mask, nodata: e.target.checked ? null : 0 } })} /> ignore</label>
              <Field label="ρ min">
                <Num value={R.mask.reflMin} step={0.0001} onChange={(v) => setR({ mask: { ...R.mask, reflMin: v } })} />
              </Field>
              <Field label="ρ max">
                <Num value={R.mask.reflMax} step={0.05} onChange={(v) => setR({ mask: { ...R.mask, reflMax: v } })} />
              </Field>
            </div>
          </Card>
          <Card title="Inversion setup">
            <div className="mb-2 grid grid-cols-3 gap-2">
              {(["tts", "tto", "psi"] as const).map((k) => (
                <Field key={k} label={{ tts: "SZA θs", tto: "VZA θv", psi: "RAA ψ" }[k] + " (°)"}>
                  <Num value={R.geometry[k]} onChange={(v) => setR({ geometry: { ...R.geometry, [k]: v } })} />
                </Field>
              ))}
            </div>
            <InvSettingsForm s={ws.settings} onChange={(settings) => setWs({ settings })} showAlgorithm />
            <details className="mt-2">
              <summary className="cursor-pointer text-[12px] font-medium text-slate-600">Parameter constraints (Fixed / Bounded / Prior)</summary>
              <div className="mt-2">
                <ParamTable cfg={ws.cfg} onChange={(cfg) => setWs({ cfg })} compact groups={["leaf", "canopy", "soil"]} />
              </div>
            </details>
            <div className="mt-2 grid grid-cols-2 gap-2">
              <Field label="Tile rows (memory / checkpoint)">
                <Num value={tileRows} onChange={(v) => setTileRows(Math.max(1, Math.round(v)))} />
              </Field>
              <label className="mt-5 flex items-center gap-1 text-[12px]"><input type="checkbox" checked={withSigma} onChange={(e) => setWithSigma(e.target.checked)} /> uncertainty maps</label>
            </div>
            <div className="mt-2">
              <Field label="Run name">
                <input className="w-full rounded border border-slate-300 px-2 py-1 text-[12.5px]" value={runName} onChange={(e) => setRunName(e.target.value)} />
              </Field>
            </div>
            <Btn variant="primary" className="mt-3 w-full" disabled={!cur} onClick={run}>
              Run pixel-wise inversion (background)
            </Btn>
          </Card>
        </div>
      </div>
    </div>
  );
}
