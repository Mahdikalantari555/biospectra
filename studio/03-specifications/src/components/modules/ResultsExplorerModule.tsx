"use client";

import React, { useEffect, useState } from "react";
import { Download, Map as MapIcon } from "lucide-react";
import { PlotlyChart } from "@/components/charts/PlotlyChart";
import {
  GeoRasterCanvas,
  type ColorMapName,
} from "@/components/map/GeoRasterCanvas";
import { Badge, Button, Panel, PanelHeader, Select } from "@/components/ui/primitives";
import type { RasterOutputRecord, SceneRecord } from "@/components/shared/types";
import { formatNum } from "@/lib/utils";

const PARAM_STYLE: Record<
  string,
  { labelFa: string; unit: string; cmap: ColorMapName }
> = {
  Cw: { labelFa: "ضخامت معادل آب (EWT)", unit: "cm", cmap: "ylgnbu" },
  LAI: { labelFa: "شاخص سطح برگ (LAI)", unit: "m²/m²", cmap: "viridis" },
  Cab: { labelFa: "کلروفیل (Cab)", unit: "μg/cm²", cmap: "viridis" },
  Cm: { labelFa: "ماده خشک (Cm)", unit: "g/cm²", cmap: "plasma" },
  RMSE: { labelFa: "خطای طیفی (RMSE)", unit: "ref", cmap: "plasma" },
  Cw_uncertainty: { labelFa: "عدم‌قطعیت EWT (±σ)", unit: "cm", cmap: "plasma" },
};

interface RasterDetail {
  output: RasterOutputRecord;
  scene: SceneRecord;
  width: number;
  height: number;
  crs: string;
  affineTransform: number[];
  values: (number | null)[];
}

export function ResultsExplorerModule() {
  const [outputs, setOutputs] = useState<RasterOutputRecord[]>([]);
  const [scenes, setScenes] = useState<SceneRecord[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<RasterDetail | null>(null);
  const [filterParam, setFilterParam] = useState("ALL");

  async function loadAll() {
    const res = await fetch("/api/rasters");
    const data = await res.json();
    if (Array.isArray(data.outputs)) {
      setOutputs(data.outputs);
      setScenes(data.scenes ?? []);
      if (!selectedId && data.outputs.length > 0) {
        const defaultCw =
          data.outputs.find((o: RasterOutputRecord) => o.parameterName === "Cw") ??
          data.outputs[0];
        setSelectedId(defaultCw.id);
      }
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    fetch(`/api/rasters/${selectedId}?format=json`)
      .then((r) => r.json())
      .then((data) => {
        if (data.width) setDetail(data);
      })
      .catch(console.error);
  }, [selectedId]);

  const filtered =
    filterParam === "ALL"
      ? outputs
      : outputs.filter((o) => o.parameterName === filterParam);

  const meta = detail
    ? PARAM_STYLE[detail.output.parameterName] ?? {
        labelFa: detail.output.parameterName,
        unit: "",
        cmap: "viridis" as ColorMapName,
      }
    : null;

  const validValues = detail
    ? (detail.values.filter((v) => v !== null && Number.isFinite(v)) as number[])
    : [];

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left List of Generated GeoTIFF Outputs */}
        <Panel className="lg:col-span-4">
          <PanelHeader
            title="نقشه‌های GeoTIFF تولیدشده"
            subtitle="با حفظ CRS و Affine Transform دقیق"
            action={
              <Select
                className="h-7 w-28 text-[11px]"
                value={filterParam}
                onChange={(e) => setFilterParam(e.target.value)}
              >
                <option value="ALL">همه پارامترها</option>
                <option value="Cw">EWT (Cw)</option>
                <option value="LAI">LAI</option>
                <option value="Cab">Cab</option>
                <option value="Cm">Cm</option>
                <option value="RMSE">RMSE</option>
                <option value="Cw_uncertainty">Uncertainty</option>
              </Select>
            }
          />
          <div className="max-h-[540px] divide-y divide-slate-100 overflow-y-auto">
            {filtered.map((o) => {
              const scene = scenes.find((s) => s.id === o.sceneId);
              const style = PARAM_STYLE[o.parameterName];
              const active = o.id === selectedId;
              return (
                <button
                  key={o.id}
                  type="button"
                  onClick={() => setSelectedId(o.id)}
                  className={`flex w-full cursor-pointer items-center justify-between gap-2 px-3.5 py-2.5 text-right text-xs transition ${
                    active ? "bg-teal-50/80 ring-1 ring-inset ring-teal-500/30" : "hover:bg-slate-50"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <Badge tone={o.parameterName === "Cw" ? "teal" : o.parameterName === "Cw_uncertainty" ? "amber" : "blue"}>
                        {o.parameterName === "Cw" ? "EWT" : o.parameterName}
                      </Badge>
                      <span className="font-mono text-[10px] text-slate-500">
                        {o.acquisitionDate}
                      </span>
                    </div>
                    <div className="mt-0.5 truncate text-[11px] font-medium text-slate-800">
                      {style?.labelFa ?? o.parameterName} — {scene?.crs ?? ""}
                    </div>
                  </div>
                  <div className="shrink-0 text-left font-mono text-[10px] text-slate-500" dir="ltr">
                    μ={formatNum(o.meanVal, 4)}
                    <div className="text-[9px] text-slate-400">job #{o.jobId}</div>
                  </div>
                </button>
              );
            })}
            {filtered.length === 0 && (
              <div className="p-6 text-center text-xs text-slate-400">
                هنوز نقشه خروجی در این فیلتر وجود ندارد.
              </div>
            )}
          </div>
        </Panel>

        {/* Main Map Viewer + Distribution Histogram */}
        <div className="flex flex-col gap-4 lg:col-span-8">
          <Panel>
            <PanelHeader
              title={meta?.labelFa ?? "کاوشگر نتایج مکانی"}
              subtitle={
                detail
                  ? `${detail.scene?.name ?? ""} · ${detail.output.acquisitionDate} · Job #${detail.output.jobId}`
                  : "یک نقشه را از فهرست انتخاب کنید"
              }
              action={
                detail && (
                  <a
                    href={`/api/rasters/${detail.output.id}?format=geotiff`}
                    className="inline-flex h-7 items-center gap-1.5 rounded-md border border-teal-700 bg-teal-700 px-3 text-xs font-medium text-white hover:bg-teal-800"
                  >
                    <Download className="h-3.5 w-3.5" />
                    دانلود GeoTIFF (.tif)
                  </a>
                )
              }
            />
            <div className="p-4">
              {detail && meta ? (
                <div className="space-y-3">
                  <GeoRasterCanvas
                    width={detail.width}
                    height={detail.height}
                    crs={detail.crs}
                    affineTransform={detail.affineTransform}
                    scalar={detail.values}
                    colormap={meta.cmap}
                    unit={meta.unit}
                    label={`${detail.output.parameterName} (${meta.unit})`}
                    showMask={false}
                    maxHeightPx={360}
                  />
                  <div className="grid grid-cols-2 gap-2 font-mono text-xs sm:grid-cols-5" dir="ltr">
                    <div className="rounded border border-slate-200 bg-slate-50 p-2 text-center">
                      <div className="text-[10px] text-slate-500">Min</div>
                      <div className="font-semibold">{formatNum(detail.output.minVal, 4)}</div>
                    </div>
                    <div className="rounded border border-teal-200 bg-teal-50 p-2 text-center">
                      <div className="text-[10px] text-teal-700">Mean</div>
                      <div className="font-bold text-teal-900">
                        {formatNum(detail.output.meanVal, 4)}
                      </div>
                    </div>
                    <div className="rounded border border-slate-200 bg-slate-50 p-2 text-center">
                      <div className="text-[10px] text-slate-500">Max</div>
                      <div className="font-semibold">{formatNum(detail.output.maxVal, 4)}</div>
                    </div>
                    <div className="rounded border border-slate-200 bg-slate-50 p-2 text-center">
                      <div className="text-[10px] text-slate-500">Std Dev</div>
                      <div className="font-semibold">{formatNum(detail.output.stdVal, 4)}</div>
                    </div>
                    <div className="rounded border border-slate-200 bg-slate-50 p-2 text-center">
                      <div className="text-[10px] text-slate-500">Valid px</div>
                      <div className="font-semibold">{detail.output.validPixelCount}</div>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="flex h-64 items-center justify-center text-xs text-slate-400">
                  <MapIcon className="ml-2 h-4 w-4" />
                  نقشه‌ای انتخاب نشده است.
                </div>
              )}
            </div>
          </Panel>

          {validValues.length > 0 && meta && (
            <Panel>
              <PanelHeader
                title="هیستوگرام توزیع مکانی پارامتر"
                subtitle="تراکم مقادیر پیکسل‌های معتبر داخل ROI"
              />
              <div className="p-2">
                <PlotlyChart
                  height={200}
                  data={[
                    {
                      x: validValues,
                      type: "histogram",
                      marker: { color: "#0f766e", opacity: 0.85 },
                      name: meta.labelFa,
                    },
                  ]}
                  layout={{
                    margin: { t: 18, r: 16, b: 36, l: 46 },
                    xaxis: { title: { text: `${detail?.output.parameterName} (${meta.unit})` } },
                    yaxis: { title: { text: "Pixel Count" } },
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
