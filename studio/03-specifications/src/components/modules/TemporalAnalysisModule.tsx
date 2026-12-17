"use client";

import React, { useEffect, useState } from "react";
import { CalendarClock, Play } from "lucide-react";
import { PlotlyChart } from "@/components/charts/PlotlyChart";
import { GeoRasterCanvas } from "@/components/map/GeoRasterCanvas";
import { Badge, Button, Panel, PanelHeader, Select } from "@/components/ui/primitives";
import { formatNum } from "@/lib/utils";

interface TemporalRow {
  sceneId: number;
  sceneName: string;
  acquisitionDate: string;
  crs: string;
  width: number;
  height: number;
  hasOutputs: boolean;
  cwMean: number | null;
  cwStd: number | null;
  laiMean: number | null;
  cabMean: number | null;
  cmMean: number | null;
  rmseMean: number | null;
  uncMean: number | null;
}

interface ChangeMap {
  param: string;
  fromDate: string;
  toDate: string;
  width: number;
  height: number;
  values: (number | null)[];
  meanDelta: number;
  minDelta: number;
  maxDelta: number;
}

export function TemporalAnalysisModule() {
  const [series, setSeries] = useState<TemporalRow[]>([]);
  const [changeMap, setChangeMap] = useState<ChangeMap | null>(null);
  const [fromScene, setFromScene] = useState<number>(0);
  const [toScene, setToScene] = useState<number>(0);
  const [param, setParam] = useState("Cw");
  const [running, setRunning] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  async function loadTemporal(fId?: number, tId?: number, p?: string) {
    const q = new URLSearchParams();
    if (fId && tId && fId !== tId) {
      q.set("fromScene", String(fId));
      q.set("toScene", String(tId));
      q.set("param", p ?? param);
    }
    const res = await fetch(`/api/temporal?${q.toString()}`);
    const data = await res.json();
    if (Array.isArray(data.timeSeries)) {
      setSeries(data.timeSeries);
      if (data.changeMap) setChangeMap(data.changeMap);
      else setChangeMap(null);

      if ((!fromScene || !toScene) && data.timeSeries.length >= 2) {
        setFromScene(data.timeSeries[0].sceneId);
        setToScene(data.timeSeries[data.timeSeries.length - 1].sceneId);
      }
    }
  }

  useEffect(() => {
    loadTemporal();
  }, []);

  useEffect(() => {
    if (fromScene > 0 && toScene > 0 && fromScene !== toScene) {
      loadTemporal(fromScene, toScene, param);
    }
  }, [fromScene, toScene, param]);

  async function runAllDates() {
    if (series.length < 2) return;
    setRunning(true);
    setMsg(null);
    try {
      const res = await fetch("/api/temporal", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          sceneIds: series.map((s) => s.sceneId),
          algorithm: "lut",
          objective: "regularized",
          lutSize: 650,
          seed: 42,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ?? "Failed");
      setMsg(data.message ?? "پردازش سری زمانی تکمیل شد.");
      await loadTemporal(fromScene, toScene, param);
    } catch (e) {
      setMsg(`خطا: ${(e as Error).message}`);
    } finally {
      setRunning(false);
    }
  }

  const readyRows = series.filter((s) => s.hasOutputs);

  return (
    <div className="space-y-4">
      <Panel>
        <div className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <CalendarClock className="h-4 w-4 text-teal-700" />
            <span className="font-semibold text-slate-900">
              پردازش مستقل چندتاریخه و تحلیل تغییرات مکانی
            </span>
            <Badge tone="slate">نسخه ۱: بدون منظم‌سازی زمانی (Independent per Date)</Badge>
          </div>
          <Button onClick={runAllDates} disabled={running || series.length < 2}>
            <Play className="h-3.5 w-3.5" />
            {running
              ? "در حال وارون‌سازی تمام تاریخ‌ها..."
              : `اجرای وارون‌سازی مستقل روی ${series.length} تاریخ`}
          </Button>
        </div>
        {msg && (
          <div className="border-t border-teal-100 bg-teal-50/70 px-4 py-2 text-xs text-teal-900">
            {msg}
          </div>
        )}
      </Panel>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Time Series Plot */}
        <Panel className="lg:col-span-6">
          <PanelHeader
            title="سری زمانی پارامترهای زیوفیزیکی (میانگین مکانی ± ۱σ)"
            subtitle="روند تغییرات EWT (Cw) و LAI در تاریخ‌های تصویربرداری Sentinel-2"
          />
          <div className="p-2">
            {readyRows.length > 0 ? (
              <PlotlyChart
                height={300}
                data={[
                  {
                    x: readyRows.map((r) => r.acquisitionDate),
                    y: readyRows.map((r) => r.cwMean),
                    error_y: {
                      type: "data",
                      array: readyRows.map((r) => r.cwStd ?? 0),
                      visible: true,
                    },
                    type: "scatter",
                    mode: "lines+markers",
                    name: "EWT (Cw, cm)",
                    line: { color: "#0f766e", width: 2.5 },
                    marker: { size: 9 },
                  },
                  {
                    x: readyRows.map((r) => r.acquisitionDate),
                    y: readyRows.map((r) => r.laiMean),
                    type: "scatter",
                    mode: "lines+markers",
                    name: "LAI (m²/m²)",
                    yaxis: "y2",
                    line: { color: "#1d4ed8", width: 2, dash: "dot" },
                    marker: { size: 7, symbol: "diamond" },
                  },
                ]}
                layout={{
                  xaxis: { title: { text: "Acquisition Date" } },
                  yaxis: { title: { text: "EWT (cm)" } },
                  yaxis2: {
                    title: { text: "LAI (m²/m²)" },
                    overlaying: "y",
                    side: "right",
                    showgrid: false,
                  },
                }}
              />
            ) : (
              <div className="flex h-64 items-center justify-center text-xs text-slate-400">
                دکمه «اجرای وارون‌سازی مستقل» را بزنید تا سری زمانی تمام تاریخ‌ها محاسبه شود.
              </div>
            )}
          </div>

          <div className="overflow-x-auto border-t border-slate-100">
            <table className="w-full text-right text-xs">
              <thead className="bg-slate-50 text-[10px] text-slate-500">
                <tr>
                  <th className="px-3 py-1.5">تاریخ</th>
                  <th className="px-2 py-1.5">EWT (cm)</th>
                  <th className="px-2 py-1.5">LAI</th>
                  <th className="px-2 py-1.5">Cab</th>
                  <th className="px-2 py-1.5">RMSE</th>
                  <th className="px-2 py-1.5">وضعیت</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-mono text-[11px]">
                {series.map((r) => (
                  <tr key={r.sceneId}>
                    <td className="px-3 py-2">{r.acquisitionDate}</td>
                    <td className="px-2 py-2 text-teal-800">{formatNum(r.cwMean, 4)}</td>
                    <td className="px-2 py-2">{formatNum(r.laiMean, 2)}</td>
                    <td className="px-2 py-2">{formatNum(r.cabMean, 1)}</td>
                    <td className="px-2 py-2">{formatNum(r.rmseMean, 4)}</td>
                    <td className="px-2 py-2 font-sans">
                      <Badge tone={r.hasOutputs ? "emerald" : "slate"}>
                        {r.hasOutputs ? "پردازش‌شده" : "منتظر پردازش"}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>

        {/* Change Detection Map */}
        <Panel className="lg:col-span-6">
          <PanelHeader
            title="نقشه تغییرات مکانی (Change Map Δ = T2 - T1)"
            subtitle="کاهش (قرمز) در برابر افزایش (آبی) محتوای آب یا شاخص سطح برگ"
          />
          <div className="space-y-3 p-4">
            <div className="grid grid-cols-3 gap-2 text-xs">
              <label className="space-y-0.5 text-[11px] text-slate-600">
                تاریخ اول (T1)
                <Select
                  value={fromScene}
                  onChange={(e) => setFromScene(Number(e.target.value))}
                >
                  {series.map((s) => (
                    <option key={s.sceneId} value={s.sceneId}>
                      {s.acquisitionDate}
                    </option>
                  ))}
                </Select>
              </label>
              <label className="space-y-0.5 text-[11px] text-slate-600">
                تاریخ دوم (T2)
                <Select
                  value={toScene}
                  onChange={(e) => setToScene(Number(e.target.value))}
                >
                  {series.map((s) => (
                    <option key={s.sceneId} value={s.sceneId}>
                      {s.acquisitionDate}
                    </option>
                  ))}
                </Select>
              </label>
              <label className="space-y-0.5 text-[11px] text-slate-600">
                پارامتر
                <Select value={param} onChange={(e) => setParam(e.target.value)}>
                  <option value="Cw">ΔEWT (Cw)</option>
                  <option value="LAI">ΔLAI</option>
                  <option value="Cab">ΔCab</option>
                  <option value="Cm">ΔCm</option>
                </Select>
              </label>
            </div>

            {changeMap ? (
              <div className="space-y-2">
                <GeoRasterCanvas
                  width={changeMap.width}
                  height={changeMap.height}
                  scalar={changeMap.values}
                  colormap="rdbu"
                  divergingZero
                  unit={param === "Cw" ? "cm" : ""}
                  label={`Δ${param} (${changeMap.toDate} − ${changeMap.fromDate})`}
                  showMask={false}
                  maxHeightPx={300}
                />
                <div className="grid grid-cols-3 gap-2 font-mono text-[11px]" dir="ltr">
                  <div className="rounded border border-slate-200 bg-slate-50 p-1.5 text-center">
                    <span className="text-[10px] text-slate-500">Min Δ </span>
                    {formatNum(changeMap.minDelta, 4)}
                  </div>
                  <div className="rounded border border-slate-200 bg-slate-50 p-1.5 text-center">
                    <span className="text-[10px] text-slate-500">Mean Δ </span>
                    {formatNum(changeMap.meanDelta, 4)}
                  </div>
                  <div className="rounded border border-slate-200 bg-slate-50 p-1.5 text-center">
                    <span className="text-[10px] text-slate-500">Max Δ </span>
                    {formatNum(changeMap.maxDelta, 4)}
                  </div>
                </div>
              </div>
            ) : (
              <div className="flex h-60 items-center justify-center rounded border border-dashed border-slate-300 px-4 text-center text-xs text-slate-400">
                برای نمایش نقشه تغییرات ΔEWT، ابتدا دکمه «اجرای وارون‌سازی مستقل» را بزنید تا هر دو تاریخ خروجی GeoTIFF داشته باشند.
              </div>
            )}
          </div>
        </Panel>
      </div>
    </div>
  );
}
