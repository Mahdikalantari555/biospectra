"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  Layers,
  Pause,
  Play,
  Square,
  Upload,
  XCircle,
} from "lucide-react";
import { PlotlyChart } from "@/components/charts/PlotlyChart";
import { GeoRasterCanvas } from "@/components/map/GeoRasterCanvas";
import { Badge, Button, Input, Panel, PanelHeader, Select } from "@/components/ui/primitives";
import type {
  JobRecord,
  PixelProbeContext,
  SceneRecord,
  StudioModule,
} from "@/components/shared/types";
import {
  ALGORITHM_META,
  S2_BAND_IDS,
  S2_BANDS,
  type InversionAlgorithm,
  type ObjectiveType,
} from "@/lib/prosail/constants";
import type { RoiSpec } from "@/lib/prosail/geotiff";
import { formatNum } from "@/lib/utils";

interface SatelliteLabProps {
  onSendPixelToWorkbench: (ctx: PixelProbeContext) => void;
  onNavigate: (mod: StudioModule) => void;
}

interface PreviewData {
  width: number;
  height: number;
  mode: string;
  mask: number[];
  rgb?: { r: (number | null)[]; g: (number | null)[]; b: (number | null)[] };
  scalar?: (number | null)[];
}

interface PixelProbeResult {
  pixel: { x: number; y: number; geoX: number; geoY: number };
  crs: string;
  maskCode: number;
  maskLabelFa: string;
  bands: { id: string; centerNm: number; resolutionM: number; reflectance: number }[];
  observedBands: number[];
  indices: { ndvi: number; ndwi: number; msi: number; ndre: number };
  inversion: {
    rmse: number;
    params: { Cw: number; LAI: number; Cab: number; Cm: number };
    predictedBands: number[];
  } | null;
}

export function SatelliteLabModule({
  onSendPixelToWorkbench,
  onNavigate,
}: SatelliteLabProps) {
  const [scenes, setScenes] = useState<SceneRecord[]>([]);
  const [selectedSceneId, setSelectedSceneId] = useState<number | null>(null);
  const [previewMode, setPreviewMode] = useState("rgb");
  const [preview, setPreview] = useState<PreviewData | null>(null);
  const [showMask, setShowMask] = useState(true);
  const [maskOpacity, setMaskOpacity] = useState(0.55);

  // Band mapping & resolution policy
  const [bandMapping, setBandMapping] = useState<Record<string, number>>({});
  const [resPolicy, setResPolicy] = useState("use_20m_common");

  // ROI drawing
  const [roiMode, setRoiMode] = useState<"none" | "rect" | "polygon">("none");
  const [roi, setRoi] = useState<RoiSpec | null>(null);

  // Clicked pixel probe
  const [selectedPixel, setSelectedPixel] = useState<{ x: number; y: number } | null>(null);
  const [pixelData, setPixelData] = useState<PixelProbeResult | null>(null);

  // Upload
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [uploadDate, setUploadDate] = useState("2025-06-20");
  const [uploading, setUploading] = useState(false);

  // Spatial job runner
  const [jobAlgo, setJobAlgo] = useState<InversionAlgorithm>("lut");
  const [jobObjective, setJobObjective] = useState<ObjectiveType>("regularized");
  const [lutSize, setLutSize] = useState(700);
  const [applyMask, setApplyMask] = useState(true);
  const [jobs, setJobs] = useState<JobRecord[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const selectedScene = scenes.find((s) => s.id === selectedSceneId) ?? null;

  async function loadScenes() {
    const res = await fetch("/api/scenes");
    const data = await res.json();
    if (Array.isArray(data.scenes)) {
      setScenes(data.scenes);
      if (!selectedSceneId && data.scenes.length > 0) {
        // Default to peak canopy scene if present
        const peak = data.scenes.find((s: SceneRecord) => s.acquisitionDate === "2025-06-15") ?? data.scenes[0];
        setSelectedSceneId(peak.id);
      }
    }
  }

  async function loadJobs() {
    const res = await fetch("/api/jobs");
    const data = await res.json();
    if (Array.isArray(data.jobs)) setJobs(data.jobs);
  }

  useEffect(() => {
    loadScenes();
    loadJobs();
  }, []);

  // Poll active jobs every 1.2s
  useEffect(() => {
    const hasActive = jobs.some((j) => j.status === "running" || j.status === "queued");
    if (!hasActive) return;
    const t = setInterval(loadJobs, 1200);
    return () => clearInterval(t);
  }, [jobs]);

  useEffect(() => {
    if (!selectedSceneId) return;
    const sc = scenes.find((s) => s.id === selectedSceneId);
    if (sc) {
      setBandMapping(sc.bandMappingJson ?? {});
      setResPolicy(sc.resolutionPolicy ?? "use_20m_common");
    }
    fetch(`/api/scenes/${selectedSceneId}/preview?mode=${previewMode}`)
      .then((r) => r.json())
      .then((data) => {
        if (data.width && data.height) setPreview(data);
      })
      .catch(console.error);
  }, [selectedSceneId, previewMode, scenes.length]);

  async function handlePixelClick(x: number, y: number) {
    if (!selectedSceneId) return;
    setSelectedPixel({ x, y });
    const res = await fetch(`/api/scenes/${selectedSceneId}/pixel?x=${x}&y=${y}&invert=true`);
    const data = await res.json();
    if (res.ok) setPixelData(data);
  }

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setStatusMsg(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("acquisitionDate", uploadDate);
      fd.append("resolutionPolicy", resPolicy);
      const res = await fetch("/api/scenes", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ?? "Upload failed");
      setStatusMsg(`تصویر GeoTIFF «${data.scene.name}» با CRS ${data.scene.crs} بارگذاری شد.`);
      await loadScenes();
      setSelectedSceneId(data.scene.id);
    } catch (err) {
      setStatusMsg(`خطا در ورود GeoTIFF: ${(err as Error).message}`);
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function saveMapping() {
    if (!selectedSceneId) return;
    const res = await fetch(`/api/scenes/${selectedSceneId}/preview`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ bandMapping, resolutionPolicy: resPolicy }),
    });
    if (res.ok) {
      setStatusMsg("نگاشت باند و سیاست رزولوشن ۱۰/۲۰ متری ذخیره شد.");
      loadScenes();
    }
  }

  async function launchSpatialInversion() {
    if (!selectedSceneId) return;
    setStatusMsg(null);
    try {
      const res = await fetch("/api/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          sceneId: selectedSceneId,
          algorithm: jobAlgo,
          objective: jobObjective,
          executionMode: "background",
          lutSize,
          applyMask,
          roi: roi ?? { type: "full" },
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ?? "Failed to start job");
      setStatusMsg(`پردازش مکانی Tile-based (#${data.job.id}) در پس‌زمینه آغاز شد.`);
      await loadJobs();
    } catch (e) {
      setStatusMsg(`خطا: ${(e as Error).message}`);
    }
  }

  async function controlJob(jobId: number, action: "pause" | "resume" | "cancel") {
    const res = await fetch(`/api/jobs/${jobId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action }),
    });
    const data = await res.json();
    if (data.message) setStatusMsg(data.message);
    await loadJobs();
  }

  return (
    <div className="space-y-4">
      {/* Top Scene & Upload Toolbar */}
      <Panel>
        <div className="flex flex-wrap items-end justify-between gap-3 p-4">
          <div className="flex flex-wrap items-end gap-3">
            <label className="w-72 space-y-1 text-xs">
              <span className="font-medium text-slate-700">صحنه Sentinel-2 L2A (GeoTIFF)</span>
              <Select
                value={selectedSceneId ?? ""}
                onChange={(e) => {
                  setSelectedSceneId(Number(e.target.value));
                  setPixelData(null);
                  setSelectedPixel(null);
                  setRoi(null);
                }}
              >
                {scenes.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.acquisitionDate} — {s.name} ({s.width}×{s.height})
                  </option>
                ))}
              </Select>
            </label>

            <div className="space-y-1 text-xs">
              <span className="font-medium text-slate-700">تاریخ تصویر جدید</span>
              <Input
                type="date"
                className="w-36 font-mono"
                value={uploadDate}
                onChange={(e) => setUploadDate(e.target.value)}
              />
            </div>

            <div>
              <input
                ref={fileRef}
                type="file"
                accept=".tif,.tiff"
                className="hidden"
                onChange={handleUpload}
              />
              <Button
                variant="outline"
                disabled={uploading}
                onClick={() => fileRef.current?.click()}
              >
                <Upload className="h-3.5 w-3.5" />
                {uploading ? "در حال خواندن GeoTIFF..." : "ورود فایل GeoTIFF (.tif)"}
              </Button>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <Badge tone="slate">نسخه ۱: فقط GeoTIFF چندباندی</Badge>
            <Badge tone="amber">بدون ورود مستقیم SAFE / دانلود خودکار</Badge>
          </div>
        </div>
        {statusMsg && (
          <div className="border-t border-teal-100 bg-teal-50/70 px-4 py-2 text-xs text-teal-900">
            {statusMsg}
          </div>
        )}
      </Panel>

      {/* Main Split: Interactive Map & ROI | Pixel Inspector & Settings */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left/Center Map Viewer */}
        <Panel className="lg:col-span-7">
          <PanelHeader
            title="پیش‌نمایش تصویر، ماسک و انتخاب ROI"
            subtitle="روی هر پیکسل کلیک کنید تا طیف و وارون‌سازی همان پیکسل به‌روز شود"
            action={
              <div className="flex flex-wrap items-center gap-1.5">
                <Select
                  className="h-7 w-32 text-[11px]"
                  value={previewMode}
                  onChange={(e) => setPreviewMode(e.target.value)}
                >
                  <option value="rgb">True Color (RGB)</option>
                  <option value="nir">False Color (NIR)</option>
                  <option value="ndvi">NDVI Index</option>
                  <option value="ndwi">NDWI (Water)</option>
                  <option value="band_8">B11 (SWIR1)</option>
                </Select>
              </div>
            }
          />
          <div className="space-y-3 p-4">
            {/* ROI & Mask Toolbar */}
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-medium text-slate-600">حالت ابزار:</span>
                <Button
                  size="sm"
                  variant={roiMode === "none" ? "default" : "outline"}
                  onClick={() => setRoiMode("none")}
                >
                  بازرسی پیکسل
                </Button>
                <Button
                  size="sm"
                  variant={roiMode === "rect" ? "default" : "outline"}
                  onClick={() => setRoiMode("rect")}
                >
                  ROI مستطیلی
                </Button>
                <Button
                  size="sm"
                  variant={roiMode === "polygon" ? "default" : "outline"}
                  onClick={() => setRoiMode("polygon")}
                >
                  ROI چندضلعی
                </Button>
                {roi && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      setRoi(null);
                      setRoiMode("none");
                    }}
                  >
                    حذف ROI
                  </Button>
                )}
              </div>

              <div className="flex items-center gap-2">
                <label className="flex cursor-pointer items-center gap-1.5 text-[11px]">
                  <input
                    type="checkbox"
                    checked={showMask}
                    onChange={(e) => setShowMask(e.target.checked)}
                    className="accent-teal-700"
                  />
                  نمایش ماسک
                </label>
                <input
                  type="range"
                  min={0.1}
                  max={0.95}
                  step={0.05}
                  value={maskOpacity}
                  onChange={(e) => setMaskOpacity(Number(e.target.value))}
                  className="w-16 accent-amber-600"
                />
              </div>
            </div>

            {preview && selectedScene ? (
              <GeoRasterCanvas
                width={preview.width}
                height={preview.height}
                crs={selectedScene.crs}
                affineTransform={selectedScene.affineTransformJson}
                rgb={preview.rgb}
                scalar={preview.scalar}
                mask={preview.mask}
                showMask={showMask}
                maskOpacity={maskOpacity}
                colormap={previewMode === "ndwi" ? "ylgnbu" : "viridis"}
                label={previewMode.toUpperCase()}
                selectedPixel={selectedPixel}
                onPixelClick={handlePixelClick}
                roiMode={roiMode}
                roi={roi}
                onRoiChange={setRoi}
                maxHeightPx={390}
              />
            ) : (
              <div className="flex h-64 items-center justify-center rounded border border-dashed border-slate-300 text-xs text-slate-400">
                در حال بارگذاری پیش‌نمایش رستر...
              </div>
            )}

            {/* Mask Legend & Metadata strip */}
            {selectedScene && (
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-600">
                <div className="flex flex-wrap items-center gap-3">
                  <span className="flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-sm bg-amber-500" /> ابر:{" "}
                    {selectedScene.maskStatsJson?.cloudPixels ?? 0}
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-sm bg-indigo-500" /> سایه:{" "}
                    {selectedScene.maskStatsJson?.shadowPixels ?? 0}
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="h-2.5 w-2.5 rounded-sm bg-slate-500" /> NoData/کانال:{" "}
                    {selectedScene.maskStatsJson?.noDataPixels ?? 0}
                  </span>
                  <span className="font-medium text-teal-800">
                    معتبر: {selectedScene.maskStatsJson?.validPixels ?? 0} px
                  </span>
                </div>
                <span className="font-mono text-[10px] text-slate-500" dir="ltr">
                  res: {selectedScene.pixelSizeX}×{selectedScene.pixelSizeY}m · bands:{" "}
                  {selectedScene.bandCount} · noData: {selectedScene.noDataValue}
                </span>
              </div>
            )}
          </div>
        </Panel>

        {/* Right Panel: Clicked Pixel Spectrum + Band Mapping & Job Launch */}
        <div className="flex flex-col gap-4 lg:col-span-5">
          {/* Pixel Probe Card */}
          <Panel>
            <PanelHeader
              title="طیف و وارون‌سازی پیکسل انتخاب‌شده"
              subtitle={
                pixelData
                  ? `px(${pixelData.pixel.x}, ${pixelData.pixel.y}) · ${pixelData.maskLabelFa}`
                  : "یک پیکسل معتبر روی نقشه انتخاب کنید"
              }
              action={
                pixelData && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() =>
                      onSendPixelToWorkbench({
                        sourceLabel: `${selectedScene?.acquisitionDate ?? "S2"} px(${pixelData.pixel.x},${pixelData.pixel.y})`,
                        observedBands: pixelData.observedBands,
                        pixelCoords: {
                          x: pixelData.pixel.x,
                          y: pixelData.pixel.y,
                          geoX: pixelData.pixel.geoX,
                          geoY: pixelData.pixel.geoY,
                          crs: pixelData.crs,
                        },
                      })
                    }
                  >
                    ارسال به Workbench <ArrowUpRight className="h-3 w-3" />
                  </Button>
                )
              }
            />
            <div className="p-3">
              {pixelData ? (
                <div className="space-y-2.5">
                  <PlotlyChart
                    height={195}
                    data={[
                      {
                        x: pixelData.bands.map((b) => b.id),
                        y: pixelData.observedBands,
                        type: "scatter",
                        mode: "lines+markers",
                        name: "Observed S2",
                        line: { color: "#0f766e", width: 2 },
                        marker: { size: 7 },
                      },
                      ...(pixelData.inversion
                        ? [
                            {
                              x: pixelData.bands.map((b) => b.id),
                              y: pixelData.inversion.predictedBands,
                              type: "scatter" as const,
                              mode: "lines+markers" as const,
                              name: "PROSAIL Fit",
                              line: { color: "#1d4ed8", width: 1.8, dash: "dot" as const },
                              marker: { size: 5, symbol: "diamond" },
                            },
                          ]
                        : []),
                    ]}
                    layout={{
                      margin: { t: 22, r: 14, b: 32, l: 44 },
                      yaxis: { title: { text: "R" }, range: [0, 0.7] },
                    }}
                  />
                  {pixelData.inversion ? (
                    <div className="grid grid-cols-4 gap-1.5 font-mono text-[10px]" dir="ltr">
                      <div className="rounded border border-teal-200 bg-teal-50 p-1.5 text-center">
                        <div className="text-teal-700">EWT</div>
                        <div className="font-bold text-teal-900">
                          {formatNum(pixelData.inversion.params.Cw, 4)}
                        </div>
                      </div>
                      <div className="rounded border border-slate-200 p-1.5 text-center">
                        <div className="text-slate-500">LAI</div>
                        <div className="font-semibold">
                          {formatNum(pixelData.inversion.params.LAI, 2)}
                        </div>
                      </div>
                      <div className="rounded border border-slate-200 p-1.5 text-center">
                        <div className="text-slate-500">Cab</div>
                        <div className="font-semibold">
                          {formatNum(pixelData.inversion.params.Cab, 1)}
                        </div>
                      </div>
                      <div className="rounded border border-slate-200 p-1.5 text-center">
                        <div className="text-slate-500">RMSE</div>
                        <div className="font-semibold">
                          {formatNum(pixelData.inversion.rmse, 4)}
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="rounded border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-800">
                      پیکسل انتخابی تحت ماسک ({pixelData.maskLabelFa}) قرار دارد و در پردازش نادیده گرفته می‌شود.
                    </div>
                  )}
                </div>
              ) : (
                <div className="flex h-40 items-center justify-center text-xs text-slate-400">
                  برای مشاهده طیف واقعی Sentinel-2 و بازیابی آنی EWT روی نقشه کلیک کنید.
                </div>
              )}
            </div>
          </Panel>

          {/* Spatial Processing Launcher */}
          <Panel>
            <PanelHeader
              title="تنظیمات وارون‌سازی مکانی (Tile-based)"
              subtitle="اجرای مستقل برای تمام پیکسل‌های معتبر داخل ROI"
              action={<Layers className="h-4 w-4 text-teal-700" />}
            />
            <div className="space-y-2.5 p-3 text-xs">
              <div className="grid grid-cols-2 gap-2">
                <label className="space-y-0.5 text-[11px] text-slate-600">
                  الگوریتم مکانی
                  <Select
                    value={jobAlgo}
                    onChange={(e) => setJobAlgo(e.target.value as InversionAlgorithm)}
                  >
                    <option value="lut">LUT-based (بسیار سریع)</option>
                    <option value="hybrid">Hybrid (LUT + NLS)</option>
                    <option value="bounded_nls">Bounded NLS (LM)</option>
                  </Select>
                </label>
                <label className="space-y-0.5 text-[11px] text-slate-600">
                  تابع هدف
                  <Select
                    value={jobObjective}
                    onChange={(e) => setJobObjective(e.target.value as ObjectiveType)}
                  >
                    <option value="regularized">Regularized (Prior)</option>
                    <option value="wls">WLS</option>
                    <option value="rmse">RMSE</option>
                  </Select>
                </label>
                <label className="space-y-0.5 text-[11px] text-slate-600">
                  سیاست رزولوشن ۱۰ و ۲۰ متر
                  <Select value={resPolicy} onChange={(e) => setResPolicy(e.target.value)}>
                    <option value="use_20m_common">تجمیع به شبکه ۲۰ متری (توصیه‌شده)</option>
                    <option value="bilinear_10m">نمونه‌برداری Bilinear به ۱۰ متر</option>
                    <option value="psf_aggregate">PSF-weighted Aggregation</option>
                  </Select>
                </label>
                <label className="space-y-0.5 text-[11px] text-slate-600">
                  اندازه LUT
                  <Input
                    type="number"
                    min={200}
                    max={2000}
                    step={100}
                    value={lutSize}
                    onChange={(e) => setLutSize(Number(e.target.value))}
                    className="font-mono"
                  />
                </label>
              </div>

              <div className="flex items-center justify-between gap-2 text-[11px]">
                <label className="flex cursor-pointer items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={applyMask}
                    onChange={(e) => setApplyMask(e.target.checked)}
                    className="accent-teal-700"
                  />
                  اعمال ماسک ابر، سایه و NoData
                </label>
                <Button size="sm" variant="ghost" onClick={saveMapping}>
                  ذخیره نگاشت باند
                </Button>
              </div>

              <Button
                className="w-full"
                onClick={launchSpatialInversion}
                disabled={!selectedSceneId}
              >
                <Play className="h-3.5 w-3.5" />
                شروع وارون‌سازی مکانی و تولید GeoTIFF
                {roi?.type !== "full" && roi ? " (ROI)" : ""}
              </Button>
            </div>
          </Panel>
        </div>
      </div>

      {/* Band Mapping Compact Grid */}
      {selectedScene && (
        <Panel>
          <PanelHeader
            title="نگاشت باندهای Sentinel-2 L2A (خودکار / دستی)"
            subtitle="تفکیک صریح باندهای ۱۰ متری (B2, B3, B4, B8) و ۲۰ متری (B5, B6, B7, B8A, B11, B12)"
          />
          <div className="grid grid-cols-2 gap-2 p-3 sm:grid-cols-5 lg:grid-cols-10" dir="ltr">
            {S2_BANDS.map((band) => (
              <label key={band.id} className="space-y-0.5 text-[10px]">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold">{band.id}</span>
                  <span className="text-slate-400">{band.resolutionM}m</span>
                </div>
                <Select
                  className="h-6.5 font-mono text-[10px]"
                  value={bandMapping[band.id] ?? band.index}
                  onChange={(e) =>
                    setBandMapping((prev) => ({
                      ...prev,
                      [band.id]: Number(e.target.value),
                    }))
                  }
                >
                  {Array.from({ length: selectedScene.bandCount }, (_, i) => (
                    <option key={i} value={i}>
                      Band {i + 1}
                    </option>
                  ))}
                </Select>
              </label>
            ))}
          </div>
        </Panel>
      )}

      {/* Background Jobs Queue with Progress, Pause/Resume & Cancel */}
      <Panel>
        <PanelHeader
          title="صف پردازش‌های مکانی (Background & Checkpoint Monitor)"
          subtitle="نمایش پیشرفت، شمارنده پیکسل‌های معتبر/خطا، لغو و ادامه از Checkpoint"
          action={
            <Button size="sm" variant="outline" onClick={() => onNavigate("results")}>
              مشاهده نقشه‌های خروجی
            </Button>
          }
        />
        <div className="overflow-x-auto">
          <table className="w-full text-right text-xs">
            <thead className="border-b border-slate-100 bg-slate-50 text-[11px] text-slate-600">
              <tr>
                <th className="px-3 py-2">شناسه</th>
                <th className="px-3 py-2">وضعیت</th>
                <th className="px-3 py-2">پیشرفت</th>
                <th className="px-3 py-2">پیکسل معتبر</th>
                <th className="px-3 py-2">خطا</th>
                <th className="px-3 py-2">Checkpoint</th>
                <th className="px-3 py-2">کنترل</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {jobs.slice(0, 8).map((j) => {
                const pct =
                  j.totalUnits > 0
                    ? Math.round((j.processedUnits / j.totalUnits) * 100)
                    : 0;
                return (
                  <tr key={j.id} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-mono text-[11px]">#{j.id}</td>
                    <td className="px-3 py-2">
                      <Badge
                        tone={
                          j.status === "completed"
                            ? "emerald"
                            : j.status === "running"
                            ? "blue"
                            : j.status === "paused"
                            ? "amber"
                            : j.status === "cancelled" || j.status === "failed"
                            ? "rose"
                            : "slate"
                        }
                      >
                        {j.status}
                      </Badge>
                    </td>
                    <td className="w-44 px-3 py-2">
                      <div className="flex items-center gap-2" dir="ltr">
                        <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-200">
                          <div
                            className="h-full bg-teal-600 transition-all"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <span className="font-mono text-[10px]">{pct}%</span>
                      </div>
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px]">
                      {j.validUnits} / {j.totalUnits}
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px] text-rose-600">
                      {j.failedUnits}
                    </td>
                    <td className="px-3 py-2 font-mono text-[10px] text-slate-500">
                      Tile #{j.checkpointTileIndex}
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex items-center gap-1">
                        {j.status === "running" && (
                          <>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => controlJob(j.id, "pause")}
                              title="Pause & save checkpoint"
                            >
                              <Pause className="h-3 w-3" />
                            </Button>
                            <Button
                              size="sm"
                              variant="danger"
                              onClick={() => controlJob(j.id, "cancel")}
                              title="Cancel"
                            >
                              <XCircle className="h-3 w-3" />
                            </Button>
                          </>
                        )}
                        {(j.status === "paused" || j.status === "failed") && (
                          <Button
                            size="sm"
                            variant="default"
                            onClick={() => controlJob(j.id, "resume")}
                          >
                            <Square className="h-2.5 w-2.5 rotate-90" />
                            ادامه از Checkpoint
                          </Button>
                        )}
                        {j.status === "completed" && (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => onNavigate("results")}
                          >
                            نقشه‌ها
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
              {jobs.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-6 text-center text-slate-400">
                    هنوز پردازشی ثبت نشده است.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
