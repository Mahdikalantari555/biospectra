"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Upload, Play, Download, MapPin, Layers, CalendarRange, Crosshair } from "lucide-react";
import {
  generateScene, buildSceneLUT, invertSceneLUT, computeIndex, buildMask, mapStats,
  readGeoTiff, writeGeoTiff, type Scene, type LutMaps, type ColormapName, type LutGrid,
} from "@/lib/scene";
import { prosailS2Fast, DEFAULT_PARAMS, S2_BANDS, type ProsailParams } from "@/lib/prosail";
import { MapCanvas, type RoiRect } from "@/components/MapCanvas";
import { SpectralChart } from "@/components/SpectralChart";
import { Histogram } from "@/components/charts";
import { Panel, Stat, ProgressBar, downloadFile } from "@/components/ui";

type Layer = "RGB" | "NDVI" | "NDWI" | "NDRE" | "EWT" | "LAI" | "Cab" | "Cm" | "RMSE" | "UNC" | "DELTA_EWT" | "DELTA_LAI";

const LAYERS: { id: Layer; label: string; unit: string; cmap: ColormapName }[] = [
  { id: "RGB", label: "True colour", unit: "", cmap: "viridis" },
  { id: "NDVI", label: "NDVI", unit: "", cmap: "canopy" },
  { id: "NDRE", label: "NDRE (red-edge)", unit: "", cmap: "canopy" },
  { id: "NDWI", label: "NDWI (water)", unit: "", cmap: "water" },
  { id: "EWT", label: "EWT (Cw)", unit: "g/m²", cmap: "turbo" },
  { id: "LAI", label: "LAI", unit: "m²/m²", cmap: "canopy" },
  { id: "Cab", label: "Cab (chlorophyll)", unit: "µg/cm²", cmap: "viridis" },
  { id: "Cm", label: "Cm (dry matter)", unit: "g/m²", cmap: "inferno" },
  { id: "RMSE", label: "Fit RMSE", unit: "", cmap: "inferno" },
  { id: "UNC", label: "Uncertainty", unit: "0–1", cmap: "gray" },
  { id: "DELTA_EWT", label: "ΔEWT (t3−t1)", unit: "g/m²", cmap: "turbo" },
  { id: "DELTA_LAI", label: "ΔLAI (t3−t1)", unit: "m²/m²", cmap: "canopy" },
];

export default function SatellitePage() {
  const [seed, setSeed] = useState(7);
  const [size, setSize] = useState(128);
  const [dateIdx, setDateIdx] = useState(1);
  const [scene, setScene] = useState<Scene | null>(null);
  const [lut, setLut] = useState<LutGrid | null>(null);
  const [maps, setMaps] = useState<LutMaps | null>(null);
  const [layer, setLayer] = useState<Layer>("RGB");
  const [cmap, setCmap] = useState<ColormapName>("viridis");
  const [ndviMin, setNdviMin] = useState(0.3);
  const [ndwiMax, setNdwiMax] = useState(0.3);
  const [rmseMax, setRmseMax] = useState(0.02);
  const [roi, setRoi] = useState<RoiRect | null>({ x0: 0.05, y0: 0.05, x1: 0.3, y1: 0.38 });
  const [inspect, setInspect] = useState<{ x: number; y: number } | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [delta, setDelta] = useState<{ ewt: Float32Array; lai: Float32Array } | null>(null);
  const [uploadInfo, setUploadInfo] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const regen = useCallback((s = seed, sz = size, d = dateIdx) => {
    setScene(generateScene(s, sz, d));
    setMaps(null); setDelta(null); setInspect(null);
  }, [seed, size, dateIdx]);

  useEffect(() => { regen(); }, []); // initial scene
  useEffect(() => { setLut(buildSceneLUT()); }, []);

  const mask = useMemo(
    () => (scene ? buildMask(scene, ndviMin, ndwiMax, maps ? rmseMax : null, maps?.RMSE ?? null) : null),
    [scene, ndviMin, ndwiMax, rmseMax, maps],
  );

  const invert = async () => {
    if (!scene || !lut) return;
    setProgress(0);
    const m = await invertSceneLUT(scene, lut, mask, setProgress);
    setMaps(m);
    setProgress(null);
    setLayer("EWT"); setCmap("turbo");
  };

  const computeDelta = async () => {
    if (!lut) return;
    setProgress(0);
    const s1 = generateScene(seed, size, 0);
    const s3 = generateScene(seed, size, 2);
    const m1 = await invertSceneLUT(s1, lut, null, (f) => setProgress(f * 0.5));
    const m3 = await invertSceneLUT(s3, lut, null, (f) => setProgress(0.5 + f * 0.5));
    const N = size * size;
    const ewt = new Float32Array(N), lai = new Float32Array(N);
    for (let i = 0; i < N; i++) { ewt[i] = m3.EWT[i] - m1.EWT[i]; lai[i] = m3.LAI[i] - m1.LAI[i]; }
    setDelta({ ewt, lai });
    setProgress(null);
  };

  const onUpload = async (file: File) => {
    const buf = await file.arrayBuffer();
    const gt = await readGeoTiff(buf);
    const nB = Math.min(gt.bands.length, S2_BANDS.length);
    const sc: Scene = {
      size: Math.round(Math.sqrt(gt.width * gt.height)),
      bands: gt.bands.slice(0, nB),
      bandNames: S2_BANDS.slice(0, nB).map((b) => b.name),
      truth: { Cab: new Float32Array(gt.width * gt.height), LAI: new Float32Array(gt.width * gt.height), Cw: new Float32Array(gt.width * gt.height), Cm: new Float32Array(gt.width * gt.height), cls: new Uint8Array(gt.width * gt.height) },
      georef: { crs: gt.crs, originX: gt.originX, originY: gt.originY, pixelSize: gt.pixelSize, date: "uploaded" },
      label: `${file.name} · ${gt.width}×${gt.height} · ${gt.crs}`,
    };
    setScene(sc);
    setMaps(null);
    setUploadInfo(`${file.name} · ${gt.width}×${gt.height} · ${gt.crs} · ${nB} bands`);
    setLut(buildSceneLUT(S2_BANDS.slice(0, nB)));
  };

  const layerData = useMemo((): { data?: Float32Array; rgb?: Float32Array[]; valid?: Uint8Array | null } => {
    if (!scene) return {};
    if (layer === "RGB") {
      const iR = scene.bandNames.indexOf("B04"), iG = scene.bandNames.indexOf("B03"), iB = scene.bandNames.indexOf("B02");
      return { rgb: [scene.bands[iR] ?? scene.bands[0], scene.bands[iG] ?? scene.bands[0], scene.bands[iB] ?? scene.bands[0]] };
    }
    if (layer === "NDVI" || layer === "NDWI" || layer === "NDRE") return { data: computeIndex(scene, layer) };
    if (layer === "DELTA_EWT" && delta) return { data: delta.ewt };
    if (layer === "DELTA_LAI" && delta) return { data: delta.lai };
    if (!maps) return {};
    const map: Record<string, Float32Array> = { EWT: maps.EWT, LAI: maps.LAI, Cab: maps.Cab, Cm: maps.Cm, RMSE: maps.RMSE, UNC: maps.UNC };
    return { data: map[layer], valid: maps.valid };
  }, [scene, layer, maps, delta]);

  const stats = useMemo(() => (layerData.data ? mapStats(layerData.data, layerData.valid ?? null) : null), [layerData]);

  const roiStats = useMemo(() => {
    if (!scene || !roi || !maps) return null;
    const { x0, y0, x1, y1 } = roi;
    const N = scene.size;
    const sel = (arr: Float32Array) => {
      let s = 0, n = 0;
      for (let y = Math.floor(y0 * N); y < Math.ceil(y1 * N); y++)
        for (let x = Math.floor(x0 * N); x < Math.ceil(x1 * N); x++) {
          const i = y * N + x;
          if (maps.valid[i]) { s += arr[i]; n++; }
        }
      return n ? s / n : NaN;
    };
    return { Cab: sel(maps.Cab), LAI: sel(maps.LAI), EWT: sel(maps.EWT), Cm: sel(maps.Cm), RMSE: sel(maps.RMSE) };
  }, [scene, roi, maps]);

  const inspectSpec = useMemo(() => {
    if (!scene || !inspect) return null;
    const i = inspect.y * scene.size + inspect.x;
    const obs = scene.bands.map((b) => b[i]);
    const base: ProsailParams = { ...DEFAULT_PARAMS, N: 1.5, Car: 8, Cbrown: 0, Ant: 0, lidfa: 60, hspot: 0.1, tts: 32, tto: 4, psi: 20, rsoil: 0.5, psoil: 0.6 };
    const modeled = maps && maps.valid[i]
      ? prosailS2Fast({ ...base, Cab: maps.Cab[i], LAI: maps.LAI[i], Cw: maps.EWT[i] / 1000, Cm: maps.Cm[i] / 1000 }, S2_BANDS.slice(0, scene.bands.length))
      : null;
    return { obs, modeled, i };
  }, [scene, inspect, maps]);

  const exportGeoTiff = async () => {
    if (!scene || !layerData.data) return;
    const buf = await writeGeoTiff(layerData.data, scene.size, scene.size, scene.georef.originX, scene.georef.originY, scene.georef.pixelSize);
    const url = URL.createObjectURL(new Blob([buf], { type: "image/tiff" }));
    const a = document.createElement("a");
    a.href = url; a.download = `prosail_${layer.toLowerCase()}.tif`; a.click();
    URL.revokeObjectURL(url);
  };

  const exportCSV = () => {
    if (!scene || !maps) return;
    const rows = ["pixel,x,y,Cab,LAI,EWT_gm2,Cm_gm2,RMSE,UNC"];
    for (let y = 0; y < scene.size; y += 4)
      for (let x = 0; x < scene.size; x += 4) {
        const i = y * scene.size + x;
        if (!maps.valid[i]) continue;
        rows.push(`${i},${x},${y},${maps.Cab[i].toFixed(2)},${maps.LAI[i].toFixed(2)},${maps.EWT[i].toFixed(1)},${maps.Cm[i].toFixed(1)},${maps.RMSE[i].toFixed(4)},${maps.UNC[i].toFixed(3)}`);
      }
    downloadFile("prosail_maps.csv", rows.join("\n"), "text/csv");
  };

  if (!scene) return <div className="panel p-8 text-center" style={{ color: "var(--faint)" }}>Generating scene…</div>;

  return (
    <div className="space-y-4">
      <div className="grid xl:grid-cols-[300px_1fr_320px] gap-4 items-start">
        {/* ── Scene & processing controls ── */}
        <Panel title="Scene & processing" sub={scene.label}>
          <div className="panel-title mb-1.5">Acquisition date</div>
          <div className="flex gap-1 mb-3">
            {["2024-05-18", "2024-07-02", "2024-08-27"].map((d, i) => (
              <button key={d} className={`tab-btn flex-1 ${dateIdx === i ? "active" : ""}`} onClick={() => { setDateIdx(i); regen(seed, size, i); }}>
                {d.slice(5)}
              </button>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-2 mb-3">
            <div>
              <label className="panel-title">Seed</label>
              <input className="input mono !py-1.5" type="number" value={seed} onChange={(e) => setSeed(parseInt(e.target.value) || 0)} />
            </div>
            <div>
              <label className="panel-title">Size (px)</label>
              <select className="select !py-1.5" value={size} onChange={(e) => { const s = parseInt(e.target.value); setSize(s); regen(seed, s, dateIdx); }}>
                <option value={96}>96 × 96</option>
                <option value={128}>128 × 128</option>
                <option value={160}>160 × 160</option>
              </select>
            </div>
          </div>
          <button className="btn w-full justify-center mb-2" onClick={() => regen()}>
            <CalendarRange size={13} /> Regenerate scene
          </button>
          <input ref={fileRef} type="file" accept=".tif,.tiff" className="hidden" onChange={(e) => e.target.files?.[0] && onUpload(e.target.files[0])} />
          <button className="btn w-full justify-center" onClick={() => fileRef.current?.click()}>
            <Upload size={13} /> Import GeoTIFF (S2 bands)
          </button>
          {uploadInfo && <div className="mono text-[10px] mt-1.5 break-all" style={{ color: "var(--accent)" }}>{uploadInfo}</div>}
          <div className="mono text-[10px] mt-2 leading-relaxed" style={{ color: "var(--faint)" }}>
            {scene.georef.crs} · origin ({scene.georef.originX}, {scene.georef.originY}) · {scene.georef.pixelSize} m/px
          </div>

          <div className="panel-title mt-4 mb-1.5">Valid-pixel mask</div>
          <div className="space-y-2">
            <div>
              <div className="flex justify-between text-[11px]"><span style={{ color: "var(--muted)" }}>NDVI ≥</span><span className="mono" style={{ color: "var(--accent)" }}>{ndviMin.toFixed(2)}</span></div>
              <input type="range" min={-0.2} max={0.8} step={0.05} value={ndviMin} onChange={(e) => setNdviMin(parseFloat(e.target.value))} />
            </div>
            <div>
              <div className="flex justify-between text-[11px]"><span style={{ color: "var(--muted)" }}>NDWI ≤</span><span className="mono" style={{ color: "var(--accent)" }}>{ndwiMax.toFixed(2)}</span></div>
              <input type="range" min={-0.5} max={1} step={0.05} value={ndwiMax} onChange={(e) => setNdwiMax(parseFloat(e.target.value))} />
            </div>
            <div>
              <div className="flex justify-between text-[11px]"><span style={{ color: "var(--muted)" }}>Fit RMSE ≤</span><span className="mono" style={{ color: "var(--accent)" }}>{rmseMax.toFixed(3)}</span></div>
              <input type="range" min={0.002} max={0.08} step={0.002} value={rmseMax} onChange={(e) => setRmseMax(parseFloat(e.target.value))} />
            </div>
          </div>

          <button className="btn btn-primary w-full justify-center mt-4" onClick={invert} disabled={progress !== null}>
            <Play size={14} /> Pixel-wise LUT inversion
          </button>
          <button className="btn w-full justify-center mt-2" onClick={computeDelta} disabled={progress !== null}>
            <Layers size={13} /> Multi-temporal Δ (t3−t1)
          </button>
          {progress !== null && <div className="mt-3"><ProgressBar frac={progress} label="Inverting pixels" /></div>}
          <div className="flex gap-2 mt-3">
            <button className="btn flex-1 justify-center" onClick={exportGeoTiff} disabled={!layerData.data}>
              <Download size={13} /> GeoTIFF
            </button>
            <button className="btn flex-1 justify-center" onClick={exportCSV} disabled={!maps}>
              <Download size={13} /> CSV
            </button>
          </div>
        </Panel>

        {/* ── Map ── */}
        <Panel
          title="Geospatial view" sub="Drag to draw ROI · click to inspect pixel"
          right={
            <select className="select !w-auto !py-1 !text-[11px]" value={layer} onChange={(e) => { setLayer(e.target.value as Layer); const l = LAYERS.find((x) => x.id === e.target.value); if (l) setCmap(l.cmap); }}>
              {LAYERS.map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
            </select>
          }
        >
          <MapCanvas
            size={scene.size}
            mode={layer === "RGB" ? "rgb" : "scalar"}
            rgb={layerData.rgb}
            scalar={layerData.data}
            valid={layerData.valid}
            mask={mask}
            colormap={cmap}
            roi={roi}
            onRoiChange={setRoi}
            onInspect={(x, y) => setInspect({ x, y })}
            inspect={inspect}
            height={430}
          />
          <div className="flex flex-wrap items-center gap-2 mt-3">
            <span className="panel-title">Colormap</span>
            {(["viridis", "turbo", "canopy", "water", "inferno", "gray"] as ColormapName[]).map((c) => (
              <button key={c} className={`chip ${cmap === c ? "chip-accent" : ""}`} onClick={() => setCmap(c)}>{c}</button>
            ))}
            {stats && (
              <span className="mono text-[10.5px] ml-auto" style={{ color: "var(--muted)" }}>
                min {stats.min.toFixed(3)} · mean {stats.mean.toFixed(3)} · max {stats.max.toFixed(3)}
              </span>
            )}
          </div>
          {layerData.data && <div className="mt-3"><Histogram data={layerData.data} valid={layerData.valid ?? null} /></div>}
        </Panel>

        {/* ── Inspector / ROI ── */}
        <div className="space-y-4">
          <Panel title="Pixel inspector" sub={inspect ? `x=${inspect.x} y=${inspect.y}` : "Click the map to inspect"}>
            {inspectSpec ? (
              <>
                <SpectralChart
                  wavelengths={S2_BANDS.slice(0, scene.bands.length).map((b) => b.center)}
                  series={[
                    { label: "Observed", color: "#e4ede7", data: inspectSpec.obs },
                    ...(inspectSpec.modeled ? [{ label: "Retrieved model", color: "#34d399", data: inspectSpec.modeled }] : []),
                  ]}
                  height={170}
                  showBands
                  xRange={[450, 2250]}
                />
                {maps && maps.valid[inspectSpec.i] ? (
                  <div className="grid grid-cols-2 gap-2 mt-2">
                    <Stat label="Cab" value={maps.Cab[inspectSpec.i].toFixed(0)} unit="µg/cm²" />
                    <Stat label="LAI" value={maps.LAI[inspectSpec.i].toFixed(2)} />
                    <Stat label="EWT" value={maps.EWT[inspectSpec.i].toFixed(1)} unit="g/m²" />
                    <Stat label="Cm" value={maps.Cm[inspectSpec.i].toFixed(1)} unit="g/m²" />
                    <Stat label="RMSE" value={maps.RMSE[inspectSpec.i].toFixed(4)} />
                    <Stat label="UNC" value={maps.UNC[inspectSpec.i].toFixed(3)} />
                  </div>
                ) : <div className="text-[11.5px] mt-2" style={{ color: "var(--faint)" }}>Masked / not inverted.</div>}
              </>
            ) : <div className="flex items-center gap-2 text-[12px] py-8" style={{ color: "var(--faint)" }}><Crosshair size={14} /> No pixel selected.</div>}
          </Panel>
          <Panel title="ROI statistics" sub="Mean retrieved values inside ROI">
            {roiStats ? (
              <div className="grid grid-cols-2 gap-2">
                <Stat label="Cab" value={roiStats.Cab.toFixed(1)} unit="µg/cm²" />
                <Stat label="LAI" value={roiStats.LAI.toFixed(2)} />
                <Stat label="EWT" value={roiStats.EWT.toFixed(1)} unit="g/m²" />
                <Stat label="Cm" value={roiStats.Cm.toFixed(1)} unit="g/m²" />
                <Stat label="RMSE" value={roiStats.RMSE.toFixed(4)} />
                <Stat label="Pixels" value={String(Math.round((roi!.x1 - roi!.x0) * (roi!.y1 - roi!.y0) * scene.size * scene.size))} />
              </div>
            ) : <div className="flex items-center gap-2 text-[12px] py-6" style={{ color: "var(--faint)" }}><MapPin size={14} /> Draw an ROI on the map.</div>}
            <div className="mono text-[10px] mt-3 leading-relaxed" style={{ color: "var(--faint)" }}>
              LUT: 8 Cab × 8 LAI × 5 Cw × 5 Cm = 1,600 spectra.
              Uncertainty = posterior separation of best vs runner-up LUT entries.
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
