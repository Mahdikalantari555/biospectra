"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { LineChart, Histogram } from "@/components/charts";
import { MapView, rasterRange, type Rect } from "@/components/MapView";
import { Check, ErrorBanner, Empty, Panel, ScanBar, Seg, Slider, Stat } from "@/components/ui";
import { apiJson, fmt, fmtTime } from "@/lib/science";
import { SceneLibrary } from "./SceneLibrary";
import { LAYERS, S2_CENTRES, type SatResult, type SceneRow, type SceneResult } from "./types";

interface PreviewData {
  rgb: { w: number; h: number; data: number[] };
  pixelScale: number;
  origin: { x0: number; y0: number; sx: number; sy: number };
  width: number;
  height: number;
}

interface Settings {
  ndviMin: number;
  cloudMax: number;
  algorithm: "knn" | "ridge";
  k: number;
  nLut: number;
  snr: number;
  name: string;
  save: boolean;
}

const DEFAULT_SETTINGS: Settings = {
  ndviMin: 0.25,
  cloudMax: 0.3,
  algorithm: "knn",
  k: 5,
  nLut: 2000,
  snr: 100,
  name: "",
  save: true,
};

const STAT_KEYS = ["LAI", "Cab", "EWT", "Cm", "N", "ALA", "RMSE", "UNC"];

export function SatelliteLab() {
  const [scenes, setScenes] = useState<SceneRow[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [preview, setPreview] = useState<PreviewData | null>(null);
  const [roi, setRoi] = useState<Rect | null>(null);
  const [settings, setSettings] = useState<Settings>(DEFAULT_SETTINGS);
  const [result, setResult] = useState<SatResult | null>(null);
  const [view, setView] = useState<"results" | "preview">("preview");
  const [layer, setLayer] = useState("LAI");
  const [diff, setDiff] = useState(false);
  const [sceneIdx, setSceneIdx] = useState(0);
  const [diffA, setDiffA] = useState(0);
  const [diffB, setDiffB] = useState(0);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [banner, setBanner] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const refresh = async () => {
    const d = await apiJson<{ scenes: SceneRow[] }>("/api/scenes");
    setScenes(d.scenes);
    setActiveId((cur) => cur ?? d.scenes[0]?.id ?? null);
    return d.scenes;
  };

  useEffect(() => {
    refresh().catch((e: Error) => setError(e.message));
    const id = new URLSearchParams(window.location.search).get("exp");
    if (id) {
      apiJson<{ experiment: { name: string; createdAt: string; config: { config: { sceneIds: string[]; roi: Rect | null } & Partial<Settings> & { ndviMin?: number } } } }>(`/api/experiments/${id}`)
        .then(({ experiment }) => {
          const c = experiment.config?.config;
          if (!c) return;
          setSettings((s) => ({ ...s, ...(c as Partial<Settings>), name: "" }));
          setRoi(c.roi ?? null);
          setSelected(c.sceneIds ?? []);
          setBanner(`Loaded configuration of "${experiment.name}" (${new Date(experiment.createdAt).toLocaleString()}). Press Run to reproduce.`);
        })
        .catch((e: Error) => setError(e.message));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (selected.length === 0 && scenes.length > 0 && !banner) setSelected(scenes.map((s) => s.id));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scenes]);

  useEffect(() => {
    if (!activeId) return;
    apiJson<{ preview: PreviewData }>(`/api/scenes/${activeId}/preview`)
      .then((d) => setPreview(d.preview))
      .catch((e: Error) => setError(e.message));
  }, [activeId]);

  const run = async () => {
    if (selected.length === 0) {
      setError("Select at least one scene in the library");
      return;
    }
    setError(null);
    setBusy(`Inverting ${selected.length} scene${selected.length > 1 ? "s" : ""} pixel-wise with PROSAIL…`);
    setElapsed(0);
    const t0 = performance.now();
    timer.current = setInterval(() => setElapsed((performance.now() - t0) / 1000), 200);
    try {
      const r = await apiJson<SatResult>("/api/satellite", {
        method: "POST",
        body: JSON.stringify({ sceneIds: selected, roi, ...settings, save: settings.save, name: settings.name }),
      });
      setResult(r);
      setView("results");
      setSceneIdx(Math.max(0, r.scenes.length - 1));
      setDiffA(0);
      setDiffB(Math.max(0, r.scenes.length - 1));
      setBanner(r.experimentId ? "Run archived in Experiments." : null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      if (timer.current) clearInterval(timer.current);
      setBusy(null);
    }
  };

  const scene: SceneResult | null = result?.scenes[sceneIdx] ?? null;
  const layerDef = LAYERS.find((l) => l.key === layer) ?? LAYERS[0];

  const mapData = useMemo(() => {
    if (view === "preview" || !result) {
      if (!preview) return null;
      return {
        data: preview.rgb.data as (number | null)[],
        w: preview.rgb.w,
        h: preview.rgb.h,
        rgb: true,
        pixelScale: preview.pixelScale,
        origin: preview.origin,
        vmin: undefined as number | undefined,
        vmax: undefined as number | undefined,
        title: "Scene preview",
        units: "true colour · draw ROI",
        cmap: "gray",
      };
    }
    if (diff && result.scenes[diffA] && result.scenes[diffB]) {
      const A = result.scenes[diffA];
      const B = result.scenes[diffB];
      const key = layerDef.rgb || layerDef.key === "NDVI" ? "LAI" : layerDef.key;
      const ma = A.maps[key];
      const mb = B.maps[key];
      if (!ma || !mb || ma.w !== mb.w || ma.h !== mb.h) return null;
      const d = ma.data.map((v, i) => {
        const w = mb.data[i];
        return v === null || w === null ? null : w - v;
      });
      const [lo, hi] = rasterRange(d, [1, 99]);
      const m = Math.max(Math.abs(lo), Math.abs(hi), 1e-6);
      return {
        data: d,
        w: ma.w,
        h: ma.h,
        rgb: false,
        pixelScale: A.width / ma.w,
        origin: A.origin,
        vmin: -m,
        vmax: m,
        title: `Δ ${key} · ${B.date} − ${A.date}`,
        units: `${LAYERS.find((l) => l.key === key)?.unit ?? ""} change`,
        cmap: "spectral",
      };
    }
    if (!scene) return null;
    const key = layerDef.key;
    const map = layerDef.rgb ? scene.rgb : key === "NDVI" ? scene.ndvi : scene.maps[key];
    if (!map) return null;
    return {
      data: map.data,
      w: map.w,
      h: map.h,
      rgb: !!layerDef.rgb,
      pixelScale: scene.width / map.w,
      origin: scene.origin,
      vmin: layerDef.range?.[0],
      vmax: layerDef.range?.[1],
      title: layerDef.label,
      units: `${layerDef.unit} · ${scene.date}`,
      cmap: layerDef.cmap,
    };
  }, [view, result, preview, scene, layerDef, diff, diffA, diffB]);

  const seriesChart = useMemo(() => {
    if (!result) return null;
    return result.series.map((s, i) => ({ i, label: s.date ? s.date.slice(5) : `t${i}`, ...s }));
  }, [result]);

  const roiArea = roi && preview ? ((roi.w * roi.h * preview.origin.sx * preview.origin.sy) / 10000).toFixed(1) : null;

  const exportUrl = scene ? scene.resultUrl : null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <div className="eyebrow mb-1.5">Satellite Laboratory · Sentinel-2 GeoTIFF</div>
          <h1 className="text-[22px] font-semibold tracking-tight md:text-[26px]">Pixel-wise PROSAIL inversion & mapping</h1>
          <p className="mt-1.5 max-w-3xl text-[13px] leading-relaxed" style={{ color: "var(--ink-2)" }}>
            Register multiband scenes, mask clouds and bare soil, draw a region of interest, and invert every valid pixel into georeferenced biophysical maps with per-pixel uncertainty. Multiple dates produce a multi-temporal trajectory for the same ROI.
          </p>
        </div>
        {result && (
          <div className="flex flex-wrap gap-2">
            <Seg
              value={view}
              onChange={setView}
              options={[
                { value: "preview", label: "Scene & ROI" },
                { value: "results", label: "Inversion maps" },
              ]}
            />
          </div>
        )}
      </div>

      {banner && <div className="fade-in rounded-xl px-4 py-2.5 text-[12px]" style={{ background: "var(--accent-soft)", border: "1px solid color-mix(in oklab, var(--accent) 35%, transparent)" }}>{banner}</div>}
      {error && <ErrorBanner message={error} onClose={() => setError(null)} />}

      <div className="grid gap-5 2xl:grid-cols-[300px_minmax(0,1fr)_340px] xl:grid-cols-[280px_minmax(0,1fr)]">
        <div className="space-y-5 xl:col-span-1">
          <SceneLibrary
            scenes={scenes}
            selected={selected}
            setSelected={setSelected}
            activeId={activeId}
            onActive={(id) => {
              setActiveId(id);
              setView("preview");
            }}
            onRefresh={async () => {
              await refresh();
            }}
            onError={setError}
            busy={busy && busy.startsWith("Inverting") ? null : busy}
            setBusy={setBusy}
          />

          <Panel eyebrow="Module 02 · Inversion" title="Masks & retrieval">
            <div className="space-y-4">
              <Slider label="NDVI mask · minimum" value={settings.ndviMin} min={-0.1} max={0.8} step={0.01} decimals={2} onChange={(v) => setSettings((s) => ({ ...s, ndviMin: v }))} hint="vegetation only" />
              <Slider label="Cloud / bright-soil screen" value={settings.cloudMax} min={0.05} max={0.6} step={0.01} decimals={2} unit="vis refl" onChange={(v) => setSettings((s) => ({ ...s, cloudMax: v }))} hint="max mean(B2,B3,B4)" />
              <div>
                <div className="label-sm mb-2">Point estimator</div>
                <Seg
                  value={settings.algorithm}
                  onChange={(v) => setSettings((s) => ({ ...s, algorithm: v }))}
                  options={[
                    { value: "knn", label: "LUT k-NN" },
                    { value: "ridge", label: "PCA ridge" },
                  ]}
                />
                <p className="mt-2 text-[10.5px] leading-relaxed" style={{ color: "var(--ink-3)" }}>
                  Uncertainty and LUT-fit RMSE always come from the k-NN ensemble. The ridge emulator gives a smoother point estimate.
                </p>
              </div>
              <Slider label="LUT size" value={settings.nLut} min={500} max={6000} step={100} decimals={0} unit="spectra" onChange={(v) => setSettings((s) => ({ ...s, nLut: v }))} />
              <Slider label="k neighbours" value={settings.k} min={1} max={15} step={1} decimals={0} onChange={(v) => setSettings((s) => ({ ...s, k: v }))} />
              <Slider label="Assumed SNR (emulator training)" value={settings.snr} min={30} max={300} step={5} decimals={0} onChange={(v) => setSettings((s) => ({ ...s, snr: v }))} />
              <div className="space-y-2.5 border-t pt-3" style={{ borderColor: "var(--line)" }}>
                <Check checked={settings.save} onChange={(v) => setSettings((s) => ({ ...s, save: v }))} label="Archive run in Experiments" />
                {settings.save && (
                  <input className="input" style={{ fontFamily: "var(--font-sans)" }} placeholder={`Run name (optional)`} value={settings.name} onChange={(e) => setSettings((s) => ({ ...s, name: e.target.value }))} />
                )}
              </div>
              <button className="btn btn-primary w-full" onClick={run} disabled={!!busy || selected.length === 0}>
                {busy ? "Inverting…" : `Run inversion · ${selected.length} scene${selected.length === 1 ? "" : "s"}`}
              </button>
              {busy && (
                <div className="space-y-2">
                  <ScanBar label={busy} />
                  <div className="num text-right text-[11px]" style={{ color: "var(--ink-3)" }}>{elapsed.toFixed(1)} s</div>
                </div>
              )}
            </div>
          </Panel>
        </div>

        <div className="min-w-0 space-y-5">
          <Panel
            eyebrow={result ? `Run ${result.runId} · ${result.algorithm === "knn" ? "LUT k-NN" : "PCA ridge"}` : "Scene viewer"}
            title={
              view === "preview" || !result
                ? "Region of interest"
                : mapData?.title ?? "Map"
            }
            actions={
              <div className="flex flex-wrap items-center gap-2">
                {view === "results" && result && (
                  <>
                    <button className={`btn btn-sm ${diff ? "btn-warm" : ""}`} onClick={() => setDiff((d) => !d)} disabled={result.scenes.length < 2}>
                      {diff ? "Exit change map" : "Change map"}
                    </button>
                    {exportUrl && (
                      <a className="btn btn-sm" href={exportUrl} download>
                        GeoTIFF ↓
                      </a>
                    )}
                  </>
                )}
              </div>
            }
            bodyClassName="pt-2"
          >
            {view === "results" && result && (
              <div className="mb-4 space-y-3">
                <div className="flex flex-wrap gap-1.5">
                  {LAYERS.map((l) => (
                    <button
                      key={l.key}
                      type="button"
                      onClick={() => setLayer(l.key)}
                      className="btn btn-sm"
                      style={{
                        height: 26,
                        fontSize: 11.5,
                        background: layer === l.key ? "var(--accent-soft)" : undefined,
                        borderColor: layer === l.key ? "var(--accent)" : undefined,
                        color: layer === l.key ? "var(--ink)" : undefined,
                      }}
                      title={l.hint}
                    >
                      {l.key === "RGB" ? "True colour" : l.key === "NDVI" ? "NDVI" : l.key}
                    </button>
                  ))}
                </div>
                {!diff ? (
                  <div className="flex flex-wrap items-center gap-3">
                    <span className="label-sm">Date</span>
                    <Seg
                      size="sm"
                      value={sceneIdx}
                      onChange={(v) => setSceneIdx(v)}
                      options={result.scenes.map((s) => ({ value: s.index, label: s.date }))}
                    />
                  </div>
                ) : (
                  <div className="flex flex-wrap items-center gap-3">
                    <span className="label-sm">From</span>
                    <Seg size="sm" value={diffA} onChange={setDiffA} options={result.scenes.map((s) => ({ value: s.index, label: s.date }))} />
                    <span className="label-sm">to</span>
                    <Seg size="sm" value={diffB} onChange={setDiffB} options={result.scenes.map((s) => ({ value: s.index, label: s.date }))} />
                  </div>
                )}
              </div>
            )}
            {view === "preview" && !result && (
              <p className="mb-3 text-[12px]" style={{ color: "var(--ink-2)" }}>
                Drag across the scene to define a region of interest. Only the ROI is inverted, which keeps large scenes responsive. Double-click to clear.
              </p>
            )}
            {mapData ? (
              <MapView
                key={`${view}-${layer}-${sceneIdx}-${diff}-${diffA}-${diffB}-${activeId}`}
                w={mapData.w}
                h={mapData.h}
                data={mapData.data}
                rgb={mapData.rgb}
                colormap={mapData.cmap}
                vmin={mapData.vmin}
                vmax={mapData.vmax}
                label={view === "preview" || !result ? "True colour preview" : undefined}
                units={mapData.units}
                pixelScale={mapData.pixelScale}
                origin={mapData.origin}
                roi={view === "preview" || !result ? roi : null}
                onRoi={view === "preview" || !result ? setRoi : undefined}
                maxHeight={600}
                footer={
                  view === "preview" || !result ? (
                    roi ? (
                      <span className="num text-[11px]" style={{ color: "var(--ink-2)" }}>
                        ROI x{roi.x} y{roi.y} · {roi.w}×{roi.h} px · {roiArea} ha
                        <button className="btn btn-ghost btn-sm ml-2" onClick={() => setRoi(null)}>clear</button>
                      </span>
                    ) : (
                      <span className="text-[11px]" style={{ color: "var(--ink-3)" }}>Full scene</span>
                    )
                  ) : null
                }
              />
            ) : (
              <Empty title={busy ? "Inverting pixels…" : scenes.length ? "Select a scene" : "No scenes registered"}>
                {scenes.length ? "Pick a scene from the library to preview it." : "Generate the demo time series or upload a Sentinel-2 GeoTIFF to begin."}
              </Empty>
            )}
          </Panel>

          {result && scene && view === "results" && (
            <Panel eyebrow="Acquisition" title="Scene metadata & processing">
              <div className="grid gap-3 text-[12px] md:grid-cols-4" style={{ color: "var(--ink-2)" }}>
                <div><div className="eyebrow mb-1">Valid pixels</div><div className="num text-[15px]" style={{ color: "var(--ink)" }}>{(scene.validFraction * 100).toFixed(1)}%</div><div className="num text-[10.5px]">{scene.validPixels.toLocaleString()} px</div></div>
                <div><div className="eyebrow mb-1">Geometry</div><div className="num text-[11.5px]">θs {scene.geometry.tts.toFixed(1)}° θv {scene.geometry.tto.toFixed(1)}° ψ {scene.geometry.psi.toFixed(0)}°</div></div>
                <div><div className="eyebrow mb-1">Georeference</div><div className="num text-[11.5px]">EPSG:{scene.epsg ?? "?"} · {scene.origin.sx} m</div><div className="num text-[10.5px]">E {scene.origin.x0.toFixed(0)} · N {scene.origin.y0.toFixed(0)}</div></div>
                <div><div className="eyebrow mb-1">Processing</div><div className="num text-[11.5px]">{fmtTime(scene.time_s)}</div><div className="num text-[10.5px]">LUT {scene.lutCacheHit ? "cache hit" : "generated"}</div></div>
              </div>
              {exportUrl && (
                <div className="mt-4 flex flex-wrap items-center gap-2 text-[11.5px]" style={{ color: "var(--ink-3)" }}>
                  <span>Output GeoTIFF bands: EWT · LAI · Cab · Cm · N · ALA · RMSE · UNC (float32, nodata −9999)</span>
                  <a className="btn btn-sm" href={exportUrl} download>Download {scene.date}</a>
                </div>
              )}
            </Panel>
          )}
        </div>

        <div className="min-w-0 space-y-5 xl:col-span-2 2xl:col-span-1">
          {result && scene ? (
            <>
              <div className="grid grid-cols-2 gap-3">
                <Stat label="LAI median" value={fmt(scene.stats.LAI?.p50, 2)} unit="m²/m²" sub={`P5–P95 ${fmt(scene.stats.LAI?.p05, 2)}–${fmt(scene.stats.LAI?.p95, 2)}`} tone="accent" />
                <Stat label="Cab median" value={fmt(scene.stats.Cab?.p50, 1)} unit="µg/cm²" sub={`P5–P95 ${fmt(scene.stats.Cab?.p05, 1)}–${fmt(scene.stats.Cab?.p95, 1)}`} tone="warm" />
                <Stat label="EWT median" value={scene.stats.EWT?.p50 !== undefined ? (scene.stats.EWT.p50 * 1000).toFixed(2) : "—"} unit="mg/cm²" sub="equivalent water thickness" />
                <Stat label="Uncertainty" value={fmt(scene.stats.UNC?.mean, 3)} sub="mean normalised σ" />
              </div>

              <Panel eyebrow="Statistics" title="Valid-pixel summary">
                <div className="overflow-x-auto">
                  <table className="table-sci">
                    <thead>
                      <tr>
                        <th className="lbl">Variable</th>
                        <th>Mean</th>
                        <th>Std</th>
                        <th>P5</th>
                        <th>P95</th>
                      </tr>
                    </thead>
                    <tbody>
                      {STAT_KEYS.map((k) => {
                        const st = scene.stats[k];
                        if (!st || !st.n) return null;
                        const fmtK = (v?: number) => (v === undefined ? "—" : k === "EWT" || k === "Cm" ? v.toFixed(4) : Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(3));
                        return (
                          <tr key={k}>
                            <td className="lbl font-semibold" style={{ color: "var(--ink)" }}>{k}</td>
                            <td>{fmtK(st.mean)}</td>
                            <td>{fmtK(st.std)}</td>
                            <td>{fmtK(st.p05)}</td>
                            <td>{fmtK(st.p95)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </Panel>

              <Panel eyebrow="Distributions" title="Retrieved parameter histograms">
                <div className="space-y-5">
                  {(["LAI", "Cab", "EWT"] as const).map((k, i) => {
                    const h = scene.hist[k];
                    if (!h || !h.counts.length) return null;
                    return (
                      <Histogram
                        key={k}
                        label={`${k} · ${LAYERS.find((l) => l.key === k)?.unit ?? ""}`}
                        edges={h.edges}
                        counts={h.counts}
                        color={`var(--c${i + 1})`}
                        height={140}
                        xFormat={(v) => (k === "EWT" ? (v * 1000).toFixed(1) : v.toFixed(1))}
                      />
                    );
                  })}
                </div>
              </Panel>

              <Panel eyebrow="ROI spectrum" title="Mean observed reflectance">
                <LineChart
                  height={230}
                  xLabel="Sentinel-2 band centre (nm)"
                  xFormat={(v) => v.toFixed(0)}
                  yFormat={(v) => v.toFixed(3)}
                  series={[
                    {
                      name: "ROI mean ± σ",
                      x: S2_CENTRES,
                      y: scene.roiMeanRefl,
                      color: "var(--c1)",
                      dots: true,
                      errors: scene.roiStdRefl,
                      width: 2,
                    },
                  ]}
                />
              </Panel>
            </>
          ) : (
            <Empty title="Scene statistics appear here">
              After an inversion run you will see valid-pixel statistics, histograms of retrieved traits, the ROI reflectance spectrum and the multi-temporal trajectory.
            </Empty>
          )}
        </div>
      </div>

      {result && seriesChart && result.series.length > 0 && (
        <Panel eyebrow="Module 03 · Multi-temporal" title="Phenology trajectory over the selected ROI">
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-4">
            {(["LAI", "Cab", "EWT", "Cm"] as const).map((k, i) => {
              const scale = k === "EWT" || k === "Cm" ? 1000 : 1;
              const unit = k === "EWT" || k === "Cm" ? "mg cm⁻²" : k === "LAI" ? "m² m⁻²" : "µg cm⁻²";
              return (
                <div key={k} className="panel-flat p-3">
                  <div className="mb-1 flex items-baseline justify-between">
                    <span className="text-[13px] font-semibold">{k}</span>
                    <span className="num text-[10.5px]" style={{ color: "var(--ink-3)" }}>{unit}</span>
                  </div>
                  <LineChart
                    height={200}
                    legend={false}
                    xTickLabels={Object.fromEntries(seriesChart.map((s) => [s.i, s.label]))}
                    xDomain={[-0.2, seriesChart.length - 0.8]}
                    xTickCount={seriesChart.length}
                    yFormat={(v) => (scale === 1000 ? v.toFixed(1) : v.toFixed(2))}
                    series={[
                      {
                        name: k,
                        x: seriesChart.map((s) => s.i),
                        y: seriesChart.map((s) => {
                          const v = (s as unknown as Record<string, number | null>)[k];
                          return v === null || v === undefined ? null : v * scale;
                        }),
                        color: `var(--c${(i % 4) + 1})`,
                        dots: true,
                        width: 2.2,
                        area: true,
                        errors: seriesChart.map((s) => {
                          const sd = (s as unknown as Record<string, number | null>)[`${k}_std`];
                          return sd === null || sd === undefined ? null : sd * scale;
                        }),
                      },
                    ]}
                  />
                </div>
              );
            })}
          </div>
          <p className="mt-3 text-[11.5px] leading-relaxed" style={{ color: "var(--ink-3)" }}>
            ROI means across valid pixels per acquisition date; error bars show the within-ROI spatial standard deviation, which separates genuine phenological change from spatial heterogeneity.
          </p>
        </Panel>
      )}
    </div>
  );
}
