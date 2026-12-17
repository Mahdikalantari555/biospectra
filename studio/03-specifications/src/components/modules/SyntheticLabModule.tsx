"use client";

import React, { useEffect, useState } from "react";
import { FlaskConical, Play, Sparkles } from "lucide-react";
import { PlotlyChart } from "@/components/charts/PlotlyChart";
import { Badge, Button, Input, Panel, PanelHeader, Select } from "@/components/ui/primitives";
import {
  ALGORITHM_META,
  getDefaultConstraints,
  type InversionAlgorithm,
  type ObjectiveType,
  type SamplingMethod,
} from "@/lib/prosail/constants";
import type { RetrievalMetricSet } from "@/lib/prosail/sampling";
import { formatNum } from "@/lib/utils";

interface DatasetSummary {
  id: number;
  name: string;
  samplingMethod: string;
  sampleCount: number;
  noiseStd: number;
  noiseMode: string;
  seed: number;
}

interface BenchmarkRow {
  algorithm: InversionAlgorithm;
  meanSpectralRmse: number;
  meanElapsedMs: number;
  Cw: RetrievalMetricSet;
  LAI: RetrievalMetricSet;
  Cab: RetrievalMetricSet;
  Cm: RetrievalMetricSet;
  pairs: {
    id: number;
    truthCw: number;
    estCw: number;
    truthLai: number;
    estLai: number;
    truthCab: number;
    estCab: number;
    rmse: number;
  }[];
}

export function SyntheticLabModule() {
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState<number | null>(null);

  // Generator controls
  const [genName, setGenName] = useState("");
  const [sampling, setSampling] = useState<SamplingMethod>("lhs");
  const [sampleCount, setSampleCount] = useState(30);
  const [noiseStd, setNoiseStd] = useState(0.005);
  const [noiseMode, setNoiseMode] = useState<"additive" | "mixed">("additive");
  const [seed, setSeed] = useState(42);
  const [cwMin, setCwMin] = useState(0.003);
  const [cwMax, setCwMax] = useState(0.04);
  const [generating, setGenerating] = useState(false);

  // Benchmark controls
  const [selectedAlgos, setSelectedAlgos] = useState<InversionAlgorithm[]>([
    "bounded_nls",
    "lut",
    "hybrid",
  ]);
  const [objective, setObjective] = useState<ObjectiveType>("regularized");
  const [maxSamples, setMaxSamples] = useState(20);
  const [tolerancePct, setTolerancePct] = useState(20);
  const [benchmarking, setBenchmarking] = useState(false);

  const [results, setResults] = useState<BenchmarkRow[]>([]);
  const [plotParam, setPlotParam] = useState<"Cw" | "LAI" | "Cab">("Cw");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  async function loadDatasets() {
    const res = await fetch("/api/synthetic/generate");
    const data = await res.json();
    if (Array.isArray(data.datasets)) {
      setDatasets(data.datasets);
      if (!selectedDatasetId && data.datasets[0]) {
        setSelectedDatasetId(data.datasets[0].id);
      }
    }
  }

  useEffect(() => {
    loadDatasets();
  }, []);

  async function handleGenerate() {
    setGenerating(true);
    setStatusMsg(null);
    try {
      const constraints = getDefaultConstraints();
      constraints.Car.mode = "fixed";
      constraints.ALA.mode = "fixed";
      constraints.hspot.mode = "fixed";
      constraints.tts.mode = "fixed";
      constraints.tto.mode = "fixed";
      constraints.psi.mode = "fixed";
      constraints.Cm.mode = "prior";
      constraints.Cw.min = cwMin;
      constraints.Cw.max = cwMax;

      const res = await fetch("/api/synthetic/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: genName.trim() || undefined,
          samplingMethod: sampling,
          sampleCount,
          noiseStd,
          noiseMode,
          seed,
          constraints,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ?? "Failed");
      setStatusMsg(`مجموعه داده مصنوعی #${data.dataset.id} با ${data.dataset.sampleCount} نمونه ایجاد شد.`);
      await loadDatasets();
      setSelectedDatasetId(data.dataset.id);
    } catch (e) {
      setStatusMsg(`خطا: ${(e as Error).message}`);
    } finally {
      setGenerating(false);
    }
  }

  function toggleAlgo(algo: InversionAlgorithm) {
    setSelectedAlgos((prev) =>
      prev.includes(algo)
        ? prev.length > 1
          ? prev.filter((a) => a !== algo)
          : prev
        : [...prev, algo]
    );
  }

  async function handleBenchmark() {
    if (!selectedDatasetId) return;
    setBenchmarking(true);
    setStatusMsg(null);
    try {
      const res = await fetch("/api/synthetic/benchmark", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          datasetId: selectedDatasetId,
          algorithms: selectedAlgos,
          objective,
          maxSamples,
          tolerancePct,
          lutSize: 900,
          seed,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ?? "Benchmark failed");
      setResults(data.results ?? []);
      setStatusMsg(`مقایسه ${data.results.length} الگوریتم تکمیل و با شناسه آزمایش #${data.experiment.id} ذخیره شد.`);
    } catch (e) {
      setStatusMsg(`خطا: ${(e as Error).message}`);
    } finally {
      setBenchmarking(false);
    }
  }

  const maxAxis =
    plotParam === "Cw" ? 0.045 : plotParam === "LAI" ? 8.2 : 102;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Synthetic Generator Card */}
        <Panel className="lg:col-span-5">
          <PanelHeader
            title="تولید داده مصنوعی (PROSAIL Forward)"
            subtitle="نمونه‌گیری Random / Grid / Latin Hypercube با نویز کنترل‌شده"
            action={<FlaskConical className="h-4 w-4 text-teal-700" />}
          />
          <div className="space-y-3 p-4 text-xs">
            <label className="block space-y-1">
              <span className="text-slate-600">نام مجموعه داده (اختیاری)</span>
              <Input
                placeholder="مثلاً: آزمایش LHS نویز ۰.۰۰۸"
                value={genName}
                onChange={(e) => setGenName(e.target.value)}
              />
            </label>
            <div className="grid grid-cols-2 gap-2.5">
              <label className="space-y-1">
                <span className="text-slate-600">روش نمونه‌گیری</span>
                <Select
                  value={sampling}
                  onChange={(e) => setSampling(e.target.value as SamplingMethod)}
                >
                  <option value="lhs">Latin Hypercube (LHS)</option>
                  <option value="random">Random Uniform</option>
                  <option value="grid">Structured Grid</option>
                </Select>
              </label>
              <label className="space-y-1">
                <span className="text-slate-600">تعداد نمونه</span>
                <Input
                  type="number"
                  min={5}
                  max={120}
                  value={sampleCount}
                  onChange={(e) => setSampleCount(Number(e.target.value))}
                  className="font-mono"
                />
              </label>
              <label className="space-y-1">
                <span className="text-slate-600">انحراف معیار نویز (σ)</span>
                <Input
                  type="number"
                  step={0.001}
                  min={0}
                  max={0.04}
                  value={noiseStd}
                  onChange={(e) => setNoiseStd(Number(e.target.value))}
                  className="font-mono"
                />
              </label>
              <label className="space-y-1">
                <span className="text-slate-600">مدل نویز</span>
                <Select
                  value={noiseMode}
                  onChange={(e) => setNoiseMode(e.target.value as "additive" | "mixed")}
                >
                  <option value="additive">افزایشی (Additive Gaussian)</option>
                  <option value="mixed">ترکیبی (Additive + Multiplicative)</option>
                </Select>
              </label>
              <label className="space-y-1">
                <span className="text-slate-600">کمینه EWT (cm)</span>
                <Input
                  type="number"
                  step={0.001}
                  value={cwMin}
                  onChange={(e) => setCwMin(Number(e.target.value))}
                  className="font-mono"
                />
              </label>
              <label className="space-y-1">
                <span className="text-slate-600">بیشینه EWT (cm)</span>
                <Input
                  type="number"
                  step={0.001}
                  value={cwMax}
                  onChange={(e) => setCwMax(Number(e.target.value))}
                  className="font-mono"
                />
              </label>
            </div>
            <label className="block space-y-1">
              <span className="text-slate-600">بذر تصادفی (Seed بازتولید)</span>
              <Input
                type="number"
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value))}
                className="font-mono"
              />
            </label>
            <Button className="w-full" onClick={handleGenerate} disabled={generating}>
              <Sparkles className="h-3.5 w-3.5" />
              {generating ? "در حال تولید طیف‌های مصنوعی..." : "تولید و ذخیره داده مصنوعی"}
            </Button>
          </div>
        </Panel>

        {/* Benchmark Selector Card */}
        <Panel className="lg:col-span-7">
          <PanelHeader
            title="مقایسه الگوریتم‌های وارون‌سازی (Algorithm Benchmark)"
            subtitle="ارزیابی MAE، RMSE، Bias، خطای نسبی و نرخ موفقیت بازیابی"
          />
          <div className="space-y-3 p-4 text-xs">
            <label className="block space-y-1">
              <span className="text-slate-600">انتخاب مجموعه داده مصنوعی</span>
              <Select
                value={selectedDatasetId ?? ""}
                onChange={(e) => setSelectedDatasetId(Number(e.target.value))}
              >
                {datasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    #{d.id} — {d.name} ({d.samplingMethod.toUpperCase()} · n={d.sampleCount} · σ={d.noiseStd})
                  </option>
                ))}
              </Select>
            </label>

            <div>
              <div className="mb-1.5 text-slate-600">الگوریتم‌های مورد مقایسه:</div>
              <div className="flex flex-wrap gap-1.5">
                {(Object.keys(ALGORITHM_META) as InversionAlgorithm[]).map((algo) => {
                  const active = selectedAlgos.includes(algo);
                  return (
                    <button
                      key={algo}
                      type="button"
                      onClick={() => toggleAlgo(algo)}
                      className={`cursor-pointer rounded-md border px-2.5 py-1.5 text-[11px] font-medium transition ${
                        active
                          ? "border-teal-700 bg-teal-700 text-white"
                          : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      {ALGORITHM_META[algo].labelEn}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2.5">
              <label className="space-y-1">
                <span className="text-slate-600">تابع هدف</span>
                <Select
                  value={objective}
                  onChange={(e) => setObjective(e.target.value as ObjectiveType)}
                >
                  <option value="rmse">Spectral RMSE</option>
                  <option value="wls">Weighted LS (WLS)</option>
                  <option value="regularized">Regularized (Prior)</option>
                </Select>
              </label>
              <label className="space-y-1">
                <span className="text-slate-600">تعداد نمونه ارزیابی</span>
                <Input
                  type="number"
                  min={5}
                  max={40}
                  value={maxSamples}
                  onChange={(e) => setMaxSamples(Number(e.target.value))}
                  className="font-mono"
                />
              </label>
              <label className="space-y-1">
                <span className="text-slate-600">آستانه موفقیت (±%)</span>
                <Input
                  type="number"
                  min={5}
                  max={50}
                  value={tolerancePct}
                  onChange={(e) => setTolerancePct(Number(e.target.value))}
                  className="font-mono"
                />
              </label>
            </div>

            <Button
              size="lg"
              variant="secondary"
              className="w-full"
              disabled={benchmarking || !selectedDatasetId}
              onClick={handleBenchmark}
            >
              <Play className="h-4 w-4" />
              {benchmarking
                ? "در حال اجرای بنچمارک روی CPU..."
                : `اجرای مقایسه (${selectedAlgos.length} الگوریتم × ${maxSamples} نمونه)`}
            </Button>

            {statusMsg && (
              <div className="rounded border border-teal-200 bg-teal-50 px-3 py-2 text-[11px] text-teal-900">
                {statusMsg}
              </div>
            )}
          </div>
        </Panel>
      </div>

      {/* Results Table & Scatter Validation */}
      {results.length > 0 && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <Panel className="lg:col-span-7">
            <PanelHeader
              title="جدول معیارهای ارزیابی بازیابی EWT (Cw)"
              subtitle={`نرخ موفقیت بر اساس خطای نسبی ≤ ±${tolerancePct}% محاسبه شده است`}
            />
            <div className="overflow-x-auto">
              <table className="w-full text-right text-xs">
                <thead className="border-b border-slate-100 bg-slate-50 text-[11px] text-slate-600">
                  <tr>
                    <th className="px-3 py-2">الگوریتم</th>
                    <th className="px-2 py-2">RMSE (EWT)</th>
                    <th className="px-2 py-2">MAE</th>
                    <th className="px-2 py-2">Bias</th>
                    <th className="px-2 py-2">MRE %</th>
                    <th className="px-2 py-2">R²</th>
                    <th className="px-2 py-2">نرخ موفقیت</th>
                    <th className="px-2 py-2">RMSE طیفی</th>
                    <th className="px-2 py-2">زمان (ms)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-mono text-[11px] tabular-nums">
                  {results.map((r) => (
                    <tr key={r.algorithm} className="hover:bg-slate-50">
                      <td className="px-3 py-2.5 font-sans font-semibold text-slate-800">
                        {ALGORITHM_META[r.algorithm].labelEn}
                      </td>
                      <td className="px-2 py-2.5 text-teal-800">{formatNum(r.Cw.rmse, 5)}</td>
                      <td className="px-2 py-2.5">{formatNum(r.Cw.mae, 5)}</td>
                      <td className="px-2 py-2.5">{formatNum(r.Cw.bias, 5)}</td>
                      <td className="px-2 py-2.5">{r.Cw.mrePct.toFixed(1)}%</td>
                      <td className="px-2 py-2.5">{r.Cw.r2.toFixed(3)}</td>
                      <td className="px-2 py-2.5">
                        <Badge
                          tone={
                            r.Cw.successRatePct >= 75
                              ? "emerald"
                              : r.Cw.successRatePct >= 50
                              ? "amber"
                              : "rose"
                          }
                        >
                          {r.Cw.successRatePct.toFixed(1)}%
                        </Badge>
                      </td>
                      <td className="px-2 py-2.5 text-slate-500">{formatNum(r.meanSpectralRmse, 5)}</td>
                      <td className="px-2 py-2.5 text-slate-500">{r.meanElapsedMs.toFixed(1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          <Panel className="lg:col-span-5">
            <PanelHeader
              title="نمودار واقعی در برابر بازیابی‌شده (1:1 Scatter)"
              action={
                <Select
                  className="h-7 w-24 text-[11px]"
                  value={plotParam}
                  onChange={(e) => setPlotParam(e.target.value as "Cw" | "LAI" | "Cab")}
                >
                  <option value="Cw">EWT (Cw)</option>
                  <option value="LAI">LAI</option>
                  <option value="Cab">Cab</option>
                </Select>
              }
            />
            <div className="p-2">
              <PlotlyChart
                height={300}
                data={[
                  {
                    x: [0, maxAxis],
                    y: [0, maxAxis],
                    type: "scatter",
                    mode: "lines",
                    name: "1:1 Line",
                    line: { color: "#64748b", dash: "dash", width: 1.5 },
                  },
                  ...results.map((r, idx) => {
                    const colors = ["#0f766e", "#1d4ed8", "#b45309", "#7c3aed", "#dc2626"];
                    const xVals = r.pairs.map((p) =>
                      plotParam === "Cw" ? p.truthCw : plotParam === "LAI" ? p.truthLai : p.truthCab
                    );
                    const yVals = r.pairs.map((p) =>
                      plotParam === "Cw" ? p.estCw : plotParam === "LAI" ? p.estLai : p.estCab
                    );
                    return {
                      x: xVals,
                      y: yVals,
                      type: "scatter" as const,
                      mode: "markers" as const,
                      name: ALGORITHM_META[r.algorithm].labelEn,
                      marker: { color: colors[idx % colors.length], size: 7, opacity: 0.85 },
                    };
                  }),
                ]}
                layout={{
                  xaxis: { title: { text: `True ${plotParam}` } },
                  yaxis: { title: { text: `Retrieved ${plotParam}` } },
                }}
              />
            </div>
          </Panel>
        </div>
      )}
    </div>
  );
}
