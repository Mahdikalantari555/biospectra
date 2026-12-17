"use client";

import React, { useEffect, useState } from "react";
import { LineChart, RefreshCw } from "lucide-react";
import { PlotlyChart } from "@/components/charts/PlotlyChart";
import { Badge, Button, Panel, PanelHeader } from "@/components/ui/primitives";
import {
  PARAMETER_SPECS,
  getDefaultParams,
  type ProsailParams,
} from "@/lib/prosail/constants";

interface SrfCurve {
  bandId: string;
  centerNm: number;
  fwhmNm: number;
  resolutionM: number;
  color: string;
  points: { wl: number; weight: number }[];
}

interface ForwardResp {
  wavelengths: number[];
  spectrum: number[];
  leafRho: number[];
  leafTau: number[];
  soil: number[];
  s2Bands: { id: string; centerNm: number; reflectance: number; color: string; resolutionM: number }[];
  indices: { ndvi: number; ndwi: number; msi: number; ndre: number; ndmi: number };
  srfCurves?: SrfCurve[];
}

export function SpectralAnalysisModule() {
  const [params, setParams] = useState<ProsailParams>(() => getDefaultParams());
  const [data, setData] = useState<ForwardResp | null>(null);
  const [refSpec, setRefSpec] = useState<{ label: string; wavelengths: number[]; spectrum: number[] } | null>(null);
  const [showLeaf, setShowLeaf] = useState(true);
  const [showSrf, setShowSrf] = useState(true);
  const [srfCurves, setSrfCurves] = useState<SrfCurve[]>([]);

  useEffect(() => {
    const timer = setTimeout(() => {
      fetch("/api/prosail/forward", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ params, includeSrf: srfCurves.length === 0 }),
      })
        .then((r) => r.json())
        .then((resp: ForwardResp) => {
          setData(resp);
          if (resp.srfCurves && resp.srfCurves.length > 0) {
            setSrfCurves(resp.srfCurves);
          }
        })
        .catch(console.error);
    }, 90);
    return () => clearTimeout(timer);
  }, [params]);

  const sliders: (keyof ProsailParams)[] = ["Cw", "Cm", "LAI", "Cab", "Car", "N", "ALA", "psoil", "tts"];

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Parameter Sliders */}
        <Panel className="lg:col-span-4">
          <PanelHeader
            title="کنترل پارامترهای فیزیکی PROSAIL"
            subtitle="تغییر آنی و مشاهده پاسخ طیفی در محدوده 400–2500 nm"
            action={
              <Button size="sm" variant="ghost" onClick={() => setParams(getDefaultParams())}>
                <RefreshCw className="h-3 w-3" /> بازنشانی
              </Button>
            }
          />
          <div className="space-y-2.5 p-3.5" dir="ltr">
            {sliders.map((key) => {
              const spec = PARAMETER_SPECS.find((s) => s.key === key)!;
              const val = params[key];
              const isEwt = key === "Cw";
              return (
                <div
                  key={key}
                  className={`rounded border p-2 ${
                    isEwt ? "border-teal-300 bg-teal-50/40" : "border-slate-200 bg-slate-50/40"
                  }`}
                >
                  <div className="mb-1 flex items-center justify-between text-[11px]">
                    <span className="font-mono font-semibold text-slate-800">
                      {spec.symbol}{" "}
                      <span className="font-normal text-slate-400">[{spec.unit}]</span>
                    </span>
                    <span className="font-mono font-semibold text-teal-800 tabular-nums">
                      {key === "Cw" || key === "Cm" ? val.toFixed(4) : val.toFixed(2)}
                      {key === "Cw" && (
                        <span className="ml-1 text-[9px] text-slate-500">
                          ({(val * 10).toFixed(2)} mm)
                        </span>
                      )}
                    </span>
                  </div>
                  <input
                    type="range"
                    min={spec.min}
                    max={spec.max}
                    step={spec.step}
                    value={val}
                    onChange={(e) =>
                      setParams((prev) => ({ ...prev, [key]: Number(e.target.value) }))
                    }
                    className={`w-full ${isEwt ? "accent-teal-700" : "accent-blue-700"}`}
                  />
                </div>
              );
            })}

            <div className="flex flex-wrap gap-1.5 pt-1" dir="rtl">
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  if (data) {
                    setRefSpec({
                      label: `مرجع (EWT=${params.Cw.toFixed(4)})`,
                      wavelengths: data.wavelengths,
                      spectrum: data.spectrum,
                    });
                  }
                }}
              >
                ثبت طیف فعلی برای مقایسه
              </Button>
              {refSpec && (
                <Button size="sm" variant="ghost" onClick={() => setRefSpec(null)}>
                  پاک کردن مرجع
                </Button>
              )}
            </div>
          </div>
        </Panel>

        {/* Continuous Spectra & SRF Overlay */}
        <div className="flex flex-col gap-4 lg:col-span-8">
          <Panel>
            <PanelHeader
              title="طیف بازتاب تاج پوشش (400–2500 nm) و باندهای Sentinel-2 L2A"
              subtitle="نمایش نواحی جذب آب (970, 1200, 1450, 1940 nm) و لبه قرمز"
              action={
                <div className="flex items-center gap-2 text-[11px]">
                  <label className="flex cursor-pointer items-center gap-1">
                    <input
                      type="checkbox"
                      checked={showLeaf}
                      onChange={(e) => setShowLeaf(e.target.checked)}
                      className="accent-teal-700"
                    />
                    ρ برگ / خاک
                  </label>
                  <label className="flex cursor-pointer items-center gap-1">
                    <input
                      type="checkbox"
                      checked={showSrf}
                      onChange={(e) => setShowSrf(e.target.checked)}
                      className="accent-blue-700"
                    />
                    پاسخ طیفی SRF
                  </label>
                </div>
              }
            />
            <div className="p-2">
              {data ? (
                <PlotlyChart
                  height={330}
                  data={[
                    {
                      x: data.wavelengths,
                      y: data.spectrum,
                      type: "scatter",
                      mode: "lines",
                      name: "Canopy BRF (PROSAIL)",
                      line: { color: "#0f766e", width: 2.5 },
                    },
                    ...(refSpec
                      ? [
                          {
                            x: refSpec.wavelengths,
                            y: refSpec.spectrum,
                            type: "scatter" as const,
                            mode: "lines" as const,
                            name: refSpec.label,
                            line: { color: "#b45309", width: 1.8, dash: "dash" as const },
                          },
                        ]
                      : []),
                    ...(showLeaf
                      ? [
                          {
                            x: data.wavelengths,
                            y: data.leafRho,
                            type: "scatter" as const,
                            mode: "lines" as const,
                            name: "Leaf ρ (PROSPECT-5B)",
                            line: { color: "#64748b", width: 1.2, dash: "dot" as const },
                          },
                          {
                            x: data.wavelengths,
                            y: data.soil,
                            type: "scatter" as const,
                            mode: "lines" as const,
                            name: "Soil Background",
                            line: { color: "#92400e", width: 1.2, dash: "dashdot" as const },
                          },
                        ]
                      : []),
                    {
                      x: data.s2Bands.map((b) => b.centerNm),
                      y: data.s2Bands.map((b) => b.reflectance),
                      type: "scatter",
                      mode: "markers",
                      name: "S2 L2A Convolved",
                      marker: { color: "#1d4ed8", size: 9, symbol: "diamond" },
                    },
                  ]}
                  layout={{
                    xaxis: { title: { text: "Wavelength (nm)" }, range: [400, 2450] },
                    yaxis: { title: { text: "Reflectance" }, range: [0, 0.72] },
                  }}
                />
              ) : (
                <div className="flex h-72 items-center justify-center text-xs text-slate-400">
                  <LineChart className="ml-2 h-4 w-4 animate-pulse" />
                  در حال محاسبه طیف PROSAIL...
                </div>
              )}
            </div>

            {/* Spectral Vegetation Indices strip */}
            {data && (
              <div className="grid grid-cols-5 gap-2 border-t border-slate-100 p-3 text-center font-mono text-xs" dir="ltr">
                {[
                  { k: "NDVI", v: data.indices.ndvi, note: "Greenness" },
                  { k: "NDWI", v: data.indices.ndwi, note: "Water (Gao)" },
                  { k: "MSI", v: data.indices.msi, note: "B11/B8A" },
                  { k: "NDRE", v: data.indices.ndre, note: "Red-Edge" },
                  { k: "NDMI", v: data.indices.ndmi, note: "B8-B11" },
                ].map((idx) => (
                  <div key={idx.k} className="rounded border border-slate-200 bg-slate-50 p-1.5">
                    <div className="text-[10px] text-slate-500">{idx.k}</div>
                    <div className="font-bold text-slate-900">{idx.v.toFixed(3)}</div>
                    <div className="text-[9px] text-slate-400">{idx.note}</div>
                  </div>
                ))}
              </div>
            )}
          </Panel>

          {/* ESA Sentinel-2 SRF Curves */}
          {showSrf && srfCurves.length > 0 && (
            <Panel>
              <PanelHeader
                title="توابع پاسخ طیفی Sentinel-2A MSI (SRF v3.2)"
                subtitle="تفکیک ۱۰ باند سطح زمین — باندهای اتمسفری B1, B9, B10 خارج شده‌اند"
                action={<Badge tone="blue">10m / 20m Bandpasses</Badge>}
              />
              <div className="p-2">
                <PlotlyChart
                  height={210}
                  data={srfCurves.map((c) => ({
                    x: c.points.map((p) => p.wl),
                    y: c.points.map((p) => p.weight),
                    type: "scatter",
                    mode: "lines",
                    fill: "tozeroy",
                    name: `${c.bandId} (${c.resolutionM}m)`,
                    line: { color: c.color, width: 1.4 },
                  }))}
                  layout={{
                    xaxis: { title: { text: "Wavelength (nm)" }, range: [430, 2360] },
                    yaxis: { title: { text: "Normalized SRF" }, range: [0, 1.05] },
                  }}
                />
              </div>
            </Panel>
          )}
        </div>
      </div>
    </div>
  );
}
