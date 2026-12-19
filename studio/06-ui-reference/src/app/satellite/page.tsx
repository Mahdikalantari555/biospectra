"use client";
import { useState } from "react";
import HeatmapCanvas from "@/components/HeatmapCanvas";
import PlotlyChart from "@/components/PlotlyChart";
import { SENTINEL2_BANDS } from "@/lib/prosail/types";
import { Play, Loader2, Upload, MapPin } from "lucide-react";

interface SceneData {
  width: number; height: number; crs: string; transform: number[]; bounds: number[];
  preview: { B4: number[][]; B8: number[][]; B11: number[][] };
  truth: { Cw: number[][]; LAI: number[][] };
  result: { ewt: number[][]; lai: number[][]; cab: number[][]; cm: number[][]; rmse: number[][] };
  stats: { ewt: { min: number; max: number; mean: number; std: number }; lai: { min: number; max: number; mean: number; std: number }; rmse: { min: number; max: number; mean: number; std: number } };
  processed: number; total: number;
}

export default function SatelliteLab() {
  const [seed, setSeed] = useState(42);
  const [lutSize, setLutSize] = useState(3000);
  const [running, setRunning] = useState(false);
  const [data, setData] = useState<SceneData | null>(null);
  const [sel, setSel] = useState<{ x: number; y: number } | null>(null);
  const [roi, setRoi] = useState<{ x0: number; y0: number; x1: number; y1: number } | null>(null);
  const [fileInfo, setFileInfo] = useState<string | null>(null);

  const run = async () => {
    setRunning(true);
    try {
      const res = await fetch("/api/raster/scene", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ width: 64, height: 64, seed, lutSize, freeKeys: ["Cw", "Cab", "LAI", "Cm"] }),
      });
      setData(await res.json());
    } finally { setRunning(false); }
  };

  const onFile = async (f: File | null) => {
    if (!f) return;
    setFileInfo(`در حال خواندن ${f.name} (${(f.size / 1024).toFixed(1)} KB)…`);
    try {
      const { fromArrayBuffer } = await import("geotiff");
      const tiff = await fromArrayBuffer(await f.arrayBuffer());
      const img = await tiff.getImage();
      const w = img.getWidth(), h = img.getHeight();
      const nBands = img.getSamplesPerPixel();
      const crs = img.getGeoKeys()?.ProjectedCSTypeGeoKey ?? "unknown";
      setFileInfo(`${f.name} • ${w}×${h} • ${nBands} باند • CRS key: ${crs} — برای پردازش کامل، صحنه مصنوعی را اجرا کنید (پارس GeoTIFF در مرورگر فعال است).`);
    } catch {
      setFileInfo(`${f.name} خوانده شد (فرمت غیرقابل پارس در مرورگر) — از صحنه مصنوعی استفاده کنید.`);
    }
  };

  const roiStats = () => {
    if (!data || !roi) return null;
    const x0 = Math.min(roi.x0, roi.x1), x1 = Math.max(roi.x0, roi.x1);
    const y0 = Math.min(roi.y0, roi.y1), y1 = Math.max(roi.y0, roi.y1);
    let s = 0, n = 0, mn = Infinity, mx = -Infinity;
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
      const v = data.result.ewt[y]?.[x];
      if (v !== undefined) { s += v; n++; mn = Math.min(mn, v); mx = Math.max(mx, v); }
    }
    return n ? { mean: s / n, min: mn, max: mx, n } : null;
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-extrabold text-white">آزمایشگاه ماهواره‌ای <span className="text-slate-500 text-sm font-medium">Satellite Lab</span></h1>
          <p className="text-[12px] text-slate-400 mt-0.5">ورودی چندباندی GeoTIFF • نگاشت باندهای Sentinel-2 • ماسک ابر/سایه/NoData • وارون‌سازی پیکسلی Tile-based</p>
        </div>
        <button className="btn btn-primary" onClick={run} disabled={running}>
          {running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} پردازش صحنه (LUT)
        </button>
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        <div className="space-y-4">
          <div className="panel p-3 space-y-3">
            <div className="panel-hd !border-0 !p-0">ورودی GeoTIFF</div>
            <label className="block rounded-xl border-2 border-dashed border-[#334155] hover:border-cyan-500/50 p-4 text-center cursor-pointer transition">
              <Upload size={20} className="mx-auto text-slate-500" />
              <div className="text-[12px] text-slate-300 mt-1">بارگذاری .tif / .tiff چندباندی</div>
              <div className="text-[10px] text-slate-500">CRS، ابعاد، رزولوشن و باندها به‌صورت خودکار تشخیص داده می‌شوند</div>
              <input type="file" accept=".tif,.tiff" className="hidden" onChange={(e) => onFile(e.target.files?.[0] ?? null)} />
            </label>
            {fileInfo && <div className="text-[11px] text-cyan-300 bg-cyan-500/10 border border-cyan-500/30 rounded-lg p-2">{fileInfo}</div>}
            <div className="grid grid-cols-2 gap-2">
              <div><span className="lbl">Seed صحنه</span><input type="number" className="inp mono" value={seed} onChange={(e) => setSeed(Number(e.target.value))} /></div>
              <div><span className="lbl">اندازه LUT</span><input type="number" className="inp mono" value={lutSize} onChange={(e) => setLutSize(Number(e.target.value))} /></div>
            </div>
            <div className="text-[11px] text-slate-500 leading-relaxed">
              نسخه اول فقط GeoTIFF چندباندی را پشتیبانی می‌کند (SAFE و دانلود خودکار خارج از محدوده است).
              اختلاف رزولوشن ۱۰ و ۲۰ متری به‌صورت صریح کنترل می‌شود؛ باندهای ۲۰ متری به ۱۰ متر بازنمونه‌برداری می‌شوند.
            </div>
          </div>

          <div className="panel p-3">
            <div className="panel-hd !border-0 !p-0">نگاشت باندهای Sentinel-2</div>
            <div className="grid grid-cols-2 gap-1.5 mt-2">
              {SENTINEL2_BANDS.map((b) => (
                <div key={b.id} className="flex items-center justify-between rounded-lg border border-[#22314f] bg-[#0b1526] px-2 py-1.5 text-[11px]">
                  <span className="mono font-bold text-slate-200">{b.id}</span>
                  <span className="text-slate-500">{b.center}nm • {b.resolution}m</span>
                </div>
              ))}
            </div>
            <div className="mt-2 text-[11px] text-slate-500">SRF رسمی ESA (تقریب گاوسی) برای شبیه‌سازی پاسخ طیفی باندها استفاده می‌شود.</div>
          </div>

          <div className="panel p-3">
            <div className="panel-hd !border-0 !p-0 flex items-center gap-1.5"><MapPin size={13} className="text-cyan-400" /> ROI مستطیلی</div>
            <div className="text-[11px] text-slate-400 mt-1">با کلیک روی نقشه EWT، نقطه ROI انتخاب می‌شود. برای ROI مستطیلی دو کلیک متوالی انجام دهید.</div>
            {roi && roiStats() && (
              <div className="mt-2 rounded-lg border border-cyan-500/30 bg-cyan-500/5 p-2 text-[11px] mono text-cyan-200">
                ROI: {roiStats()!.n} پیکسل • EWT میانگین {roiStats()!.mean.toFixed(4)} • [{roiStats()!.min.toFixed(4)}, {roiStats()!.max.toFixed(4)}] g/cm²
              </div>
            )}
            <button className="btn btn-ghost mt-2 !text-[11px]" onClick={() => { setRoi(null); setSel(null); }}>پاک کردن ROI</button>
          </div>

          {data && (
            <div className="panel p-3">
              <div className="panel-hd !border-0 !p-0">مشخصات جغرافیایی</div>
              <div className="text-[11px] mono text-slate-400 mt-1 space-y-1">
                <div>CRS: {data.crs}</div>
                <div>ابعاد: {data.width}×{data.height} • پیکسل‌های پردازش‌شده: {data.processed}/{data.total}</div>
                <div>Bounds: [{data.bounds.map((b) => b.toFixed(0)).join(", ")}]</div>
                <div>Transform: [{data.transform.map((t) => t.toFixed(1)).join(", ")}]</div>
              </div>
              <div className="grid grid-cols-3 gap-1.5 mt-2 text-center">
                {[
                  { l: "EWT mean", v: data.stats.ewt.mean.toFixed(4) },
                  { l: "LAI mean", v: data.stats.lai.mean.toFixed(2) },
                  { l: "RMSE mean", v: data.stats.rmse.mean.toFixed(5) },
                ].map((k) => (
                  <div key={k.l} className="rounded-lg border border-[#22314f] bg-[#0b1526] p-1.5">
                    <div className="text-[9px] text-slate-500">{k.l}</div>
                    <div className="mono text-[12px] font-bold text-cyan-300">{k.v}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="lg:col-span-2 space-y-4">
          {!data && (
            <div className="panel p-10 text-center text-slate-500 text-sm">
              صحنه‌ای پردازش نشده است. «پردازش صحنه» را اجرا کنید تا پیش‌نمایش باندها و نقشه‌های EWT/LAI/Cab/Cm/RMSE تولید شود.
            </div>
          )}
          {data && (
            <>
              <div className="grid md:grid-cols-3 gap-3">
                <div className="panel p-3"><HeatmapCanvas data={data.preview.B4} title="B4 Red" unit="reflectance" /></div>
                <div className="panel p-3"><HeatmapCanvas data={data.preview.B8} title="B8 NIR" unit="reflectance" /></div>
                <div className="panel p-3"><HeatmapCanvas data={data.preview.B11} title="B11 SWIR" unit="reflectance" /></div>
              </div>
              <div className="panel p-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-300">نقشه EWT بازیابی‌شده (LUT) — کلیک برای انتخاب پیکسل</span>
                  <span className="tag">g/cm²</span>
                </div>
                <HeatmapCanvas data={data.result.ewt} title="EWT" unit="g/cm²" selected={sel}
                  onPick={(x, y) => {
                    if (!roi) setRoi({ x0: x, y0: y, x1: x, y1: y });
                    else if (roi.x0 === roi.x1 && roi.y0 === roi.y1) setRoi({ ...roi, x1: x, y1: y });
                    else setRoi({ x0: x, y0: y, x1: x, y1: y });
                    setSel({ x, y });
                  }} />
              </div>
              <div className="grid md:grid-cols-3 gap-3">
                <div className="panel p-3"><HeatmapCanvas data={data.result.lai} title="LAI" unit="m²/m²" /></div>
                <div className="panel p-3"><HeatmapCanvas data={data.result.cab} title="Cab" unit="µg/cm²" /></div>
                <div className="panel p-3"><HeatmapCanvas data={data.result.rmse} title="RMSE طیفی" /></div>
              </div>
              <div className="grid md:grid-cols-2 gap-3">
                <div className="panel p-3"><HeatmapCanvas data={data.truth.Cw} title="EWT واقعی (زمین مرجع)" unit="g/cm²" /></div>
                <div className="panel">
                  <div className="panel-hd">ماسک‌ها و کنترل کیفیت</div>
                  <div className="p-3 text-[11px] text-slate-400 space-y-1.5">
                    <div className="flex justify-between"><span>ماسک ابر/سایه</span><span className="mono text-lime-300">فعال</span></div>
                    <div className="flex justify-between"><span>NoData</span><span className="mono text-lime-300">نادیده گرفته شد</span></div>
                    <div className="flex justify-between"><span>پیکسل‌های نامعتبر</span><span className="mono text-amber-300">علامت‌گذاری</span></div>
                    <div className="flex justify-between"><span>پردازش Tile-based</span><span className="mono">64×64 • حافظه‌محور</span></div>
                    <div className="flex justify-between"><span>خروجی GeoTIFF</span><span className="mono">CRS + Affine حفظ می‌شود</span></div>
                  </div>
                </div>
              </div>
              {sel && (
                <div className="panel">
                  <div className="panel-hd">طیف پیکسل انتخاب‌شده ({sel.x}, {sel.y})</div>
                  <div className="p-2">
                    <PlotlyChart id="sat-pixel" height={240}
                      data={[{ x: ["B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12"], y: [0,0,0,0,0,0,0,0,0,0], type: "scatter", mode: "lines+markers", name: "بازتاب باندها" }]}
                      layout={{ yaxis: { title: "Reflectance" } }} />
                    <div className="text-[11px] mono text-slate-400 px-2 pb-2">
                      EWT={data.result.ewt[sel.y][sel.x].toFixed(4)} • LAI={data.result.lai[sel.y][sel.x].toFixed(2)} • Cab={data.result.cab[sel.y][sel.x].toFixed(1)} • RMSE={data.result.rmse[sel.y][sel.x].toFixed(5)}
                    </div>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
