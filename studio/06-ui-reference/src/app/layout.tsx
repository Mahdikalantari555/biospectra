import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import Sidebar from "@/components/Sidebar";

export const metadata: Metadata = {
  title: "PROSAIL Inversion Studio | استودیو وارون‌سازی پروسایل",
  description: "Scientific workbench for PROSAIL vegetation parameter retrieval from Sentinel-2",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    
        
          
          {children}
        

      
  );
}


src/app/page.tsx
"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import PlotlyChart from "@/components/PlotlyChart";
import { DEFAULT_PARAMS, PARAM_SPECS, SENTINEL2_BANDS } from "@/lib/prosail/types";
import { forwardSpectrum, indicesFromBands } from "@/lib/prosail/srf";
import { FlaskConical, Satellite, SlidersHorizontal, Gauge, ArrowLeft, Droplets, Leaf, Sun } from "lucide-react";

export default function Dashboard() {
  const [cw, setCw] = useState(0.02);
  const [cab, setCab] = useState(40);
  const [lai, setLai] = useState(3);
  const [spec, setSpec] = useState<{ wl: number[]; refl: number[]; bands: number[] } | null>(null);

  useEffect(() => {
    const p = { ...DEFAULT_PARAMS, Cw: cw, Cab: cab, LAI: lai };
    setSpec(forwardSpectrum(p));
  }, [cw, cab, lai]);

  const idx = spec ? indicesFromBands(spec.bands) : { ndvi: 0, ndwi: 0, evi: 0 };

  return (
    <div className="space-y-4">
      {/* Hero */}
      <div className="panel p-5 relative overflow-hidden">
        <div className="absolute -left-20 -top-20 w-72 h-72 rounded-full bg-cyan-500/10 blur-3xl" />
        <div className="absolute -right-10 -bottom-20 w-72 h-72 rounded-full bg-lime-500/10 blur-3xl" />
        <div className="relative flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl">
            <div className="flex items-center gap-2 text-[11px] text-cyan-400 font-bold">
              <Leaf size={14} /> محیط پژوهشی علمی • PROSPECT + SAIL • Sentinel-2 L2A
            </div>
            <h1 className="text-2xl lg:text-3xl font-extrabold text-white mt-2 leading-snug">
              PROSAIL Inversion Studio
              <span className="block text-base font-medium text-slate-400 mt-1">بازیابی پارامترهای زیوفیزیکی پوشش گیاهی — با تمرکز بر ضخامت معادل آب (EWT)</span>
            </h1>
            <p className="text-[13px] text-slate-400 mt-2 leading-relaxed">
              هسته علمی مشترک برای دو محیط <b className="text-slate-200">Synthetic Lab</b> و <b className="text-slate-200">Satellite Lab</b>:
              تولید طیف مصنوعی، وارون‌سازی با ۵ الگوریتم، تحلیل حساسیت و عدم‌قطعیت، و پردازش پیکسلی رستر — کاملاً روی CPU و بدون سرویس ابری.
            </p>
          </div>
          <div className="flex gap-2">
            <Link href="/synthetic" className="btn btn-primary"><FlaskConical size={15} /> Synthetic Lab</Link>
            <Link href="/satellite" className="btn"><Satellite size={15} /> Satellite Lab</Link>
          </div>
        </div>
        {/* KPI row */}
        <div className="relative grid grid-cols-2 lg:grid-cols-4 gap-3 mt-5">
          {[
            { icon: Droplets, label: "EWT (Cw)", value: `${cw.toFixed(3)} g/cm²`, sub: "هدف اصلی بازیابی" },
            { icon: Leaf, label: "Cab", value: `${cab} µg/cm²`, sub: "کلروفیل برگ" },
            { icon: Sun, label: "LAI", value: `${lai.toFixed(1)} m²/m²`, sub: "شاخص سطح برگ" },
            { icon: Gauge, label: "NDVI", value: idx.ndvi.toFixed(3), sub: `NDWI ${idx.ndwi.toFixed(3)} • EVI ${idx.evi.toFixed(3)}` },
          ].map((k) => (
            <div key={k.label} className="rounded-xl border border-[#22314f] bg-[#0b1526]/80 p-3">
              <div className="flex items-center gap-1.5 text-[11px] text-slate-400"><k.icon size={13} className="text-cyan-400" />{k.label}</div>
              <div className="kpi-num mt-1">{k.value}</div>
              <div className="text-[10px] text-slate-500">{k.sub}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        {/* Forward model live */}
        <div className="panel lg:col-span-2">
          <div className="panel-hd flex items-center justify-between">
            <span>مدل پیشرو PROSAIL — طیف زنده (۴۰۰–۲۵۰۰ نانومتر)</span>
            <span className="tag">PROSPECT-5 + SAIL</span>
          </div>
          <div className="p-3">
            {spec && (
              <PlotlyChart
                id="dash-spec"
                height={300}
                data={[
                  { x: spec.wl, y: spec.refl, type: "scatter", mode: "lines", name: "طیف پیوسته", line: { color: "#22d3ee", width: 2 } },
                  { x: SENTINEL2_BANDS.map((b) => b.center), y: spec.bands, type: "scatter", mode: "markers", name: "باندهای Sentinel-2 (SRF)", marker: { color: "#a3e635", size: 9 } },
                ]}
                layout={{ title: { text: "بازتاب سطحی vs طول موج", font: { size: 12 } }, xaxis: { title: "nm" }, yaxis: { title: "Reflectance", range: [0, 0.6] } }}
              />
            )}
            <div className="grid grid-cols-3 gap-3 mt-2">
              {[
                { label: "EWT (Cw)", v: cw, set: setCw, min: 0.002, max: 0.06, step: 0.001, unit: "g/cm²" },
                { label: "Cab", v: cab, set: setCab, min: 0, max: 100, step: 1, unit: "µg/cm²" },
                { label: "LAI", v: lai, set: setLai, min: 0.1, max: 8, step: 0.1, unit: "m²/m²" },
              ].map((s) => (
                <div key={s.label} className="rounded-lg border border-[#22314f] bg-[#0b1526] p-2.5">
                  <div className="flex justify-between text-[11px]"><span className="text-slate-400">{s.label}</span><span className="mono text-cyan-300">{s.v} {s.unit}</span></div>
                  <input type="range" className="w-full mt-1.5" min={s.min} max={s.max} step={s.step} value={s.v} onChange={(e) => s.set(Number(e.target.value))} />
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Scientific principles */}
        <div className="panel">
          <div className="panel-hd">اصول علمی کلیدی</div>
          <div className="p-3 space-y-2.5 text-[12px] leading-relaxed text-slate-400">
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-2.5">
              <b className="text-amber-300">هشدار علمی:</b> RMSE طیفی پایین ≠ تخمین دقیق EWT. عدم‌قطعیت پارامترها مستقل از RMSE گزارش می‌شود.
            </div>
            <p><b className="text-slate-200">حساسیت EWT:</b> قوی‌ترین سیگنال در SWIR (B11/B12) و لبه قرمز؛ در VIS ضعیف است.</p>
            <p><b className="text-slate-200">همبستگی Cab–LAI:</b> در وارون‌سازی چندپارامتری، کلروفیل و LAI همبسته‌اند — نیازمند قیود Prior.</p>
            <p><b className="text-slate-200">بازتولیدپذیری:</b> Seed، نسخه مدل، SRF و محدوده‌ها در هر آزمایش ذخیره می‌شوند.</p>
            <div className="pt-1">
              <Link href="/workbench" className="btn btn-primary w-full justify-center"><SlidersHorizontal size={14} /> ورود به میز کار وارون‌سازی <ArrowLeft size={14} /></Link>
            </div>
          </div>
        </div>
      </div>

      {/* Modules */}
      <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          { href: "/synthetic", t: "Synthetic Lab", d: "تولید داده مصنوعی، نویز، مقایسه الگوریتم‌ها و معیارهای MAE/RMSE/Bias", icon: FlaskConical },
          { href: "/satellite", t: "Satellite Lab", d: "صحنه Sentinel-2 مصنوعی، پیش‌نمایش باندها، نقشه EWT و ROI", icon: Satellite },
          { href: "/sensitivity", t: "Sensitivity & Uncertainty", d: "ژاکوبین، همبستگی، Identifiability، Profile و Ensemble", icon: Gauge },
          { href: "/experiments", t: "Experiment Manager", d: "ذخیره‌سازی Hybrid، Seed و بازتولید آزمایش‌ها", icon: SlidersHorizontal },
        ].map((m) => (
          <Link key={m.href} href={m.href} className="panel p-4 hover:border-cyan-500/40 transition group">
            <m.icon size={20} className="text-cyan-400" />
            <div className="font-bold text-sm text-white mt-2">{m.t}</div>
            <div className="text-[11px] text-slate-400 mt-1 leading-relaxed">{m.d}</div>
            <div className="text-[11px] text-cyan-400 mt-2 flex items-center gap-1 group-hover:gap-2 transition-all">باز کردن <ArrowLeft size={12} /></div>
          </Link>
        ))}
      </div>

      <div className="panel p-3 flex flex-wrap gap-2 items-center text-[11px] text-slate-500">
        <span className="font-bold text-slate-300">پارامترهای مدل:</span>
        {PARAM_SPECS.map((s) => <span key={s.key} className="tag mono">{s.label} [{s.unit}]</span>)}
        <span className="tag">۱۰ باند Sentinel-2 با SRF گاوسی ESA</span>
      </div>
    </div>
  );
}
