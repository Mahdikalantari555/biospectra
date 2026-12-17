"use client";
import { useEffect, useState } from "react";
import PlotlyChart from "@/components/PlotlyChart";
import { DEFAULT_PARAMS, SENTINEL2_BANDS } from "@/lib/prosail/types";
import { forwardSpectrum, indicesFromBands } from "@/lib/prosail/srf";
import { TrendingUp } from "lucide-react";

export default function SpectralAnalysis() {
  const [cw, setCw] = useState(0.02);
  const [cab, setCab] = useState(40);
  const [lai, setLai] = useState(3);
  const [spec, setSpec] = useState<{ wl: number[]; refl: number[]; bands: number[] } | null>(null);
  const [base, setBase] = useState<{ wl: number[]; refl: number[]; bands: number[] } | null>(null);

  useEffect(() => {
    setBase(forwardSpectrum(DEFAULT_PARAMS));
    setSpec(forwardSpectrum({ ...DEFAULT_PARAMS, Cw: cw, Cab: cab, LAI: lai }));
  }, [cw, cab, lai]);

  const idx = spec ? indicesFromBands(spec.bands) : { ndvi: 0, ndwi: 0, evi: 0 };
  const idxBase = base ? indicesFromBands(base.bands) : { ndvi: 0, ndwi: 0, evi: 0 };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-extrabold text-white">تحلیل طیفی <span className="text-slate-500 text-sm font-medium">Spectral Analysis</span></h1>
        <p className="text-[12px] text-slate-400 mt-0.5">اثر هر پارامتر بر طیف پیوسته و باندهای Sentinel-2 • شاخص‌های NDVI/NDWI/EVI</p>
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        <div className="panel p-3 space-y-3">
          <div className="panel-hd !border-0 !p-0">کنترل پارامترها</div>
          {[
            { label: "EWT (Cw)", v: cw, set: setCw, min: 0.002, max: 0.06, step: 0.001, unit: "g/cm²" },
            { label: "Cab", v: cab, set: setCab, min: 0, max: 100, step: 1, unit: "µg/cm²" },
            { label: "LAI", v: lai, set: setLai, min: 0.1, max: 8, step: 0.1, unit: "m²/m²" },
          ].map((s) => (
            <div key={s.label}>
              <div className="flex justify-between text-[12px]"><span className="text-slate-300">{s.label}</span><span className="mono text-cyan-300">{s.v} {s.unit}</span></div>
              <input type="range" className="w-full" min={s.min} max={s.max} step={s.step} value={s.v} onChange={(e) => s.set(Number(e.target.value))} />
            </div>
          ))}
          <div className="rounded-lg border border-[#22314f] bg-[#0b1526] p-2.5 text-[11px] text-slate-400 leading-relaxed">
            <b className="text-slate-200">راهنما:</b> افزایش Cw جذب آب را در ۱۴۵۰ و ۱۹۵۰ نانومتر عمیق‌تر می‌کند (افت SWIR)؛
            افزایش Cab جذب قرمز (۶۸۰) را بیشتر و قله سبز را برجسته‌تر می‌کند؛ افزایش LAI فلات NIR را بالا می‌برد.
          </div>
          <div className="grid grid-cols-3 gap-2 text-center">
            {[
              { l: "NDVI", v: idx.ndvi, b: idxBase.ndvi },
              { l: "NDWI", v: idx.ndwi, b: idxBase.ndwi },
              { l: "EVI", v: idx.evi, b: idxBase.evi },
            ].map((k) => (
              <div key={k.l} className="rounded-lg border border-[#22314f] bg-[#0b1526] p-2">
                <div className="text-[10px] text-slate-500">{k.l}</div>
                <div className="mono font-bold text-cyan-300">{k.v.toFixed(3)}</div>
                <div className="text-[9px] text-slate-600">مرجع: {k.b.toFixed(3)}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="lg:col-span-2 space-y-4">
          <div className="panel">
            <div className="panel-hd">طیف پیوسته: مرجع vs تنظیم‌شده</div>
            <div className="p-2">
              {spec && base && (
                <PlotlyChart id="spec-cont" height={320}
                  data={[
                    { x: base.wl, y: base.refl, type: "scatter", mode: "lines", name: "مرجع (پیش‌فرض)", line: { color: "#64748b", width: 1.5 } },
                    { x: spec.wl, y: spec.refl, type: "scatter", mode: "lines", name: "تنظیم‌شده", line: { color: "#22d3ee", width: 2 } },
                  ]}
                  layout={{ xaxis: { title: "طول موج (nm)" }, yaxis: { title: "بازتاب", range: [0, 0.6] } }} />
              )}
            </div>
          </div>
          <div className="panel">
            <div className="panel-hd flex items-center gap-1.5"><TrendingUp size={13} className="text-cyan-400" /> پاسخ باندهای Sentinel-2 (SRF)</div>
            <div className="p-2">
              {spec && base && (
                <PlotlyChart id="spec-bands" height={260}
                  data={[
                    { x: SENTINEL2_BANDS.map((b) => b.id), y: base.bands, type: "bar", name: "مرجع", marker: { color: "#334155" } },
                    { x: SENTINEL2_BANDS.map((b) => b.id), y: spec.bands, type: "scatter", mode: "lines+markers", name: "تنظیم‌شده", line: { color: "#a3e635", width: 2.5 }, marker: { size: 8 } },
                  ]}
                  layout={{ yaxis: { title: "بازتاب باند" } }} />
              )}
            </div>
          </div>
          <div className="panel p-3">
            <div className="panel-hd !border-0 !p-0">جدول باندها</div>
            <div className="overflow-x-auto mt-2">
              <table className="w-full text-[12px]">
                <thead><tr className="text-slate-500 border-b border-[#22314f]"><th className="text-right py-1.5">باند</th><th>مرکز (nm)</th><th>رزولوشن</th><th>مرجع</th><th>تنظیم‌شده</th><th>Δ</th></tr></thead>
                <tbody>
                  {SENTINEL2_BANDS.map((b, i) => {
                    const d = (spec?.bands[i] ?? 0) - (base?.bands[i] ?? 0);
                    return (
                      <tr key={b.id} className="border-b border-[#1e293b] mono">
                        <td className="py-1.5 font-bold text-slate-200">{b.id}</td>
                        <td className="text-center">{b.center}</td><td className="text-center">{b.resolution}m</td>
                        <td className="text-center">{base?.bands[i].toFixed(4)}</td>
                        <td className="text-center text-cyan-300">{spec?.bands[i].toFixed(4)}</td>
                        <td className={`text-center ${d >= 0 ? "text-lime-300" : "text-rose-300"}`}>{d >= 0 ? "+" : ""}{d.toFixed(4)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
