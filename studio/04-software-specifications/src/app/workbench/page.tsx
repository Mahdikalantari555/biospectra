"use client";
import { useEffect, useMemo, useState } from "react";
import { RasterCanvas, b64ToU8 } from "@/components/RasterCanvas";
import { AlgoPicker, InvSettingsForm, SrfSelect } from "@/components/forms";
import { Badge, Btn, Card, Field, Notice, Num, PageHeader, ParamTable, Plot, ResultTable, Sel, VectorEditor } from "@/components/ui";
import { api, fmt, useWorkspace } from "@/lib/client";
import { Algorithm, ALGORITHMS } from "@/lib/prosail/settings";
import { ParamKey } from "@/lib/prosail/params";

const COLORS = ["#0f766e", "#b45309", "#6d28d9", "#be123c", "#1d4ed8"];

export default function Workbench() {
  const [ws, setWs, ready] = useWorkspace();
  const [source, setSource] = useState<"synthetic" | "raster">("synthetic");
  const [algos, setAlgos] = useState<Algorithm[]>(["hybrid", "nls"]);
  const [out, setOut] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [prev, setPrev] = useState<any>(null);
  const [pixel, setPixel] = useState<{ rasterId: number; x: number; y: number } | null>(null);
  const [pixInfo, setPixInfo] = useState<any>(null);
  const [rasters, setRasters] = useState<any[]>([]);
  const R = ws.raster;

  useEffect(() => {
    api<any[]>("/api/rasters").then(setRasters).catch(() => {});
    try {
      const p = localStorage.getItem("prosail-studio.pixel");
      if (p) setPixel(JSON.parse(p));
    } catch {}
  }, []);

  const rasterId = pixel?.rasterId ?? R.rasterId ?? rasters[0]?.id ?? null;
  const rcfg = () => ({ bandMap: R.bandMap, scale: R.scale, offset: R.offset, mask: R.mask, roi: R.roi });

  // map preview for pixel picking
  useEffect(() => {
    if (source !== "raster" || !rasterId || !ready) return;
    api<any>(`/api/rasters/${rasterId}`, { op: "preview", config: rcfg(), maxSize: 480 })
      .then((p) => setPrev({ w: p.width, h: p.height, f: p.factor, rgb: b64ToU8(p.rgb), status: b64ToU8(p.status) }))
      .catch((e) => setErr(e.message));
  }, [source, rasterId, ready]); // eslint-disable-line

  const cfgForRun = () => {
    if (source !== "raster") return ws.cfg;
    const c = JSON.parse(JSON.stringify(ws.cfg));
    (["tts", "tto", "psi"] as const).forEach((k) => {
      c[k].mode = "fixed";
      c[k].value = R.geometry[k];
    });
    return c;
  };

  const invertWith = async (obs?: number[]) => {
    setBusy(true);
    setErr("");
    try {
      const body: any = { op: "invert", cfg: cfgForRun(), settings: ws.settings, srfId: ws.srfId, step: ws.step, algorithms: algos };
      if (obs) body.obs = obs;
      else {
        body.params = ws.point;
        body.noise = ws.noise;
        body.seed = ws.settings.seed;
      }
      setOut(await api("/api/compute", body));
    } catch (e) {
      setErr((e as Error).message);
    }
    setBusy(false);
  };

  const pickPixel = async (x: number, y: number) => {
    if (!rasterId) return;
    const p = { rasterId, x, y };
    setPixel(p);
    localStorage.setItem("prosail-studio.pixel", JSON.stringify(p));
    try {
      const info = await api<any>(`/api/rasters/${rasterId}`, { op: "pixel", config: rcfg(), x, y });
      setPixInfo(info);
      if (info.status === 4) await invertWith(info.refl);
      else {
        setOut(null);
        setErr(`Pixel (${x},${y}) is ${["no-data", "masked (cloud/shadow)", "invalid reflectance", "outside ROI"][info.status]} — not invertible.`);
      }
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  const results: any[] = out?.results ?? [];
  const specTraces = useMemo(() => {
    if (!out) return [];
    const t: any[] = [];
    if (out.truthSpectrum) t.push({ x: out.truthSpectrum.wl, y: out.truthSpectrum.rsot, mode: "lines", name: "true canopy spectrum", line: { color: "#94a3b8", width: 2 } });
    results.forEach((r, i) => t.push({ x: r.fitWl, y: r.fitSpectrum, mode: "lines", name: `${r.algorithm} fit`, line: { color: COLORS[i % 5], width: 1.4, dash: i ? "dot" : "solid" } }));
    t.push({ x: out.bandCenters, y: out.obs, mode: "markers", name: "observed bands", marker: { size: 9, color: "#111827", symbol: "diamond" } });
    results.forEach((r, i) => t.push({ x: out.bandCenters, y: r.modelBands, mode: "markers", name: `${r.algorithm} bands`, marker: { size: 6, color: COLORS[i % 5], symbol: "circle-open" } }));
    return t;
  }, [out, results]);
  const histTraces = results.map((r, i) => ({ x: r.history.map((_: number, k: number) => k), y: r.history.map((c: number) => Math.max(c, 1e-20)), mode: "lines", name: r.algorithm, line: { color: COLORS[i % 5] } }));
  const truth = source === "synthetic" ? ws.point : undefined;

  return (
    <div>
      <PageHeader
        title="Inversion Workbench"
        subtitle="Left: parameters, bounds, constraints · Centre: spectra and optimisation history · Right: algorithms, settings, results with uncertainty."
        fa="انتخاب یک پیکسل روی نقشه، نمودار طیفی و نتایج وارون‌سازی همان پیکسل را به‌روزرسانی می‌کند."
      />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Sel className="!w-64" value={source} onChange={setSource} options={[{ value: "synthetic", label: "Source: synthetic spectrum (known truth)" }, { value: "raster", label: "Source: raster pixel (Satellite Lab)" }]} />
        <div className="w-72"><SrfSelect value={ws.srfId} onChange={(srfId) => setWs({ srfId })} /></div>
        {err && <Notice tone="red">{err}</Notice>}
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,430px)_minmax(0,1fr)_minmax(0,380px)]">
        {/* LEFT */}
        <div className="space-y-4">
          <Card title="Parameters · ranges · constraints">
            <ParamTable cfg={ws.cfg} onChange={(cfg) => setWs({ cfg })} compact groups={source === "raster" ? ["leaf", "canopy", "soil"] : ["leaf", "canopy", "soil", "geometry"]} />
          </Card>
          {source === "synthetic" ? (
            <Card title="True parameters (spectrum generator)">
              <VectorEditor v={ws.point} onChange={(point) => setWs({ point })} />
              <div className="mt-2 grid grid-cols-2 gap-2">
                <Field label="Noise σ abs"><Num value={ws.noise.abs} step={0.001} onChange={(v) => setWs({ noise: { ...ws.noise, abs: Math.max(0, v) } })} /></Field>
                <Field label="Noise σ rel"><Num value={ws.noise.rel} step={0.005} onChange={(v) => setWs({ noise: { ...ws.noise, rel: Math.max(0, v) } })} /></Field>
              </div>
            </Card>
          ) : (
            <Card title="Raster pixel">
              <Field label="Raster">
                <Sel value={String(rasterId ?? "")} onChange={(v) => { setPixel(null); setPixInfo(null); setWs({ raster: { ...R, rasterId: parseInt(v, 10) } }); }} options={rasters.map((r) => ({ value: String(r.id), label: `#${r.id} ${r.name} ${r.acquisitionDate ?? ""}` }))} />
              </Field>
              <p className="mt-1 text-[11px] text-slate-500">Band mapping, scale, masks and geometry are taken from the Satellite Lab setup.</p>
              {prev && <div className="mt-2"><RasterCanvas width={prev.w} height={prev.h} factor={prev.f} rgb={prev.rgb} status={prev.status} roi={R.roi} marker={pixel ? { x: pixel.x, y: pixel.y } : null} onPixel={pickPixel} maxWidth={400} /></div>}
              {pixInfo && <div className="mt-1 font-mono text-[11px] text-slate-600">pixel ({pixInfo.x},{pixInfo.y}) · E {fmt(pixInfo.easting, 1)} N {fmt(pixInfo.northing, 1)}</div>}
            </Card>
          )}
        </div>

        {/* CENTRE */}
        <div className="space-y-4">
          <Card title="Spectrum — observed vs fitted (canopy reflectance, 400–2500 nm)">
            {!out ? <p className="py-16 text-center text-[13px] text-slate-500">Run an inversion{source === "raster" ? " or click a pixel on the map" : ""} to see the spectra.</p> : <Plot data={specTraces} layout={{ xaxis: { title: { text: "wavelength (nm)" } }, yaxis: { title: { text: "reflectance" } } }} height={360} />}
          </Card>
          <Card title="Optimisation history (best cost per iteration, log scale)">
            {!out ? <p className="py-10 text-center text-[13px] text-slate-500">—</p> : <Plot data={histTraces} layout={{ xaxis: { title: { text: "iteration / generation" } }, yaxis: { title: { text: "cost" }, type: "log" } }} height={280} />}
          </Card>
          {out && (
            <Card title="Band residuals (fit − observed)">
              <Plot data={results.map((r, i) => ({ type: "bar", x: out.bandIds, y: r.modelBands.map((m: number, b: number) => m - out.obs[b]), name: r.algorithm, marker: { color: COLORS[i % 5] } }))} layout={{ barmode: "group", yaxis: { title: { text: "Δρ" } } }} height={230} />
            </Card>
          )}
        </div>

        {/* RIGHT */}
        <div className="space-y-4">
          <Card title="Algorithm & settings">
            <AlgoPicker value={algos} onChange={setAlgos} />
            <div className="mt-3">
              <InvSettingsForm s={ws.settings} onChange={(settings) => setWs({ settings })} />
            </div>
            <Btn variant="primary" className="mt-3 w-full" disabled={busy || !algos.length || (source === "raster" && !pixInfo)} onClick={() => (source === "synthetic" ? invertWith() : invertWith(pixInfo.refl))}>
              {busy ? "Inverting…" : source === "synthetic" ? "Generate spectrum & invert" : "Re-run on selected pixel"}
            </Btn>
          </Card>
          {results.map((r, i) => {
            const j = r.free.indexOf("Cw");
            const sEwt = r.sigma?.Cw;
            const range = ws.cfg.Cw.max - ws.cfg.Cw.min;
            return (
              <Card key={r.algorithm} title={`Result — ${ALGORITHMS.find((a) => a.id === r.algorithm)?.label}`} right={<span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: COLORS[i % 5] }} />}>
                <div className="mb-2 flex flex-wrap gap-1 text-[11px]">
                  <Badge>RMSE {fmt(r.rmse, 5)}</Badge>
                  <Badge>cost {fmt(r.cost, 3)}</Badge>
                  <Badge>{r.nEval} evals</Badge>
                  <Badge>{fmt(r.timeMs, 1)} ms</Badge>
                </div>
                <ResultTable keys={r.free as ParamKey[]} values={r.params} sigma={r.sigma} truth={truth} />
                {j >= 0 && (
                  <div className="mt-2">
                    <Notice tone={sEwt && sEwt / range < 0.15 ? "blue" : "amber"}>
                      <b>EWT = {fmt(r.params.Cw, 4)} cm</b>, σ<sub>Jac</sub> = {sEwt && Number.isFinite(sEwt) ? fmt(sEwt, 4) : "∞"} cm ({sEwt ? ((100 * sEwt) / range).toFixed(0) : "–"} % of range). Uncertainty is independent of the spectral RMSE.
                    </Notice>
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      </div>
    </div>
  );
}
