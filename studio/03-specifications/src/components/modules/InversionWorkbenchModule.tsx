"use client";

import React, { useEffect, useState } from "react";
import {
  Activity,
  BookmarkPlus,
  Play,
  RefreshCw,
  RotateCcw,
  Sliders,
} from "lucide-react";
import { PlotlyChart } from "@/components/charts/PlotlyChart";
import { Badge, Button, Input, Panel, PanelHeader, Select } from "@/components/ui/primitives";
import type { PixelProbeContext, StudioModule } from "@/components/shared/types";
import {
  ALGORITHM_META,
  OBJECTIVE_META,
  PARAMETER_SPECS,
  S2_BANDS,
  getDefaultConstraints,
  getDefaultParams,
  type ConstraintMode,
  type InversionAlgorithm,
  type ObjectiveType,
  type ParameterConfigMap,
  type ProsailParams,
} from "@/lib/prosail/constants";
import type { InversionResult } from "@/lib/prosail/inversion";
import { formatNum } from "@/lib/utils";

interface WorkbenchProps {
  probeContext?: PixelProbeContext | null;
  onClearProbe?: () => void;
  onInspectSensitivity?: (params: ProsailParams, obs: number[], constraints: ParameterConfigMap) => void;
  onNavigate?: (mod: StudioModule) => void;
}

export function InversionWorkbenchModule({
  probeContext,
  onClearProbe,
  onInspectSensitivity,
}: WorkbenchProps) {
  const [constraints, setConstraints] = useState<ParameterConfigMap>(() => {
    const c = getDefaultConstraints();
    c.Car.mode = "fixed";
    c.ALA.mode = "fixed";
    c.hspot.mode = "fixed";
    c.tts.mode = "fixed";
    c.tto.mode = "fixed";
    c.psi.mode = "fixed";
    c.Cm.mode = "prior";
    return c;
  });
  const [bandMask, setBandMask] = useState<boolean[]>(() => S2_BANDS.map(() => true));
  const [algorithm, setAlgorithm] = useState<InversionAlgorithm>("hybrid");
  const [objective, setObjective] = useState<ObjectiveType>("regularized");
  const [seed, setSeed] = useState(42);
  const [regWeight, setRegWeight] = useState(1.0);
  const [lutSize, setLutSize] = useState(1200);
  const [maxIter, setMaxIter] = useState(25);
  const [expName, setExpName] = useState("");

  // Synthetic target observation generated from forward pass (or loaded from satellite pixel probe!)
  const [observedBands, setObservedBands] = useState<number[]>([]);
  const [sourceLabel, setSourceLabel] = useState("طیف مرجع پیش‌فرض (PROSAIL EWT=0.018 cm)");
  const [targetTruth, setTargetTruth] = useState<ProsailParams>(() => ({
    ...getDefaultParams(),
    Cw: 0.018,
    LAI: 3.6,
    Cab: 48,
    Cm: 0.0052,
  }));

  const [invResult, setInvResult] = useState<InversionResult | null>(null);
  const [wavelengths, setWavelengths] = useState<number[]>([]);
  const [fittedSpec, setFittedSpec] = useState<number[]>([]);
  const [running, setRunning] = useState(false);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  // Sync pixel probe context when coming from Satellite Lab
  useEffect(() => {
    if (probeContext?.observedBands && probeContext.observedBands.length === 10) {
      setObservedBands(probeContext.observedBands);
      setSourceLabel(probeContext.sourceLabel);
      setInvResult(null);
      setFittedSpec([]);
    }
  }, [probeContext]);

  // Initial load of default target spectrum
  useEffect(() => {
    if (observedBands.length === 10) return;
    fetch("/api/prosail/forward", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ params: targetTruth }),
    })
      .then((r) => r.json())
      .then((data) => {
        if (Array.isArray(data.s2Vector)) {
          setObservedBands(data.s2Vector);
          setWavelengths(data.wavelengths ?? []);
          setFittedSpec(data.spectrum ?? []);
        }
      })
      .catch(console.error);
  }, []);

  async function regenerateTargetSpectrum() {
    const res = await fetch("/api/prosail/forward", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ params: targetTruth }),
    });
    const data = await res.json();
    if (Array.isArray(data.s2Vector)) {
      // Slight realistic S2 sensor noise
      const noisy = data.s2Vector.map((v: number, i: number) =>
        Number(
          Math.max(0.001, v + Math.sin(seed * 7 + i * 3.1) * 0.003).toFixed(5)
        )
      );
      setObservedBands(noisy);
      setWavelengths(data.wavelengths);
      setFittedSpec(data.spectrum);
      setSourceLabel(`طیف مصنوعی با نویز (EWT واقعی=${targetTruth.Cw.toFixed(4)} cm)`);
      onClearProbe?.();
    }
  }

  async function executeInversion(save = false) {
    if (observedBands.length !== 10) return;
    if (save) setSaving(true);
    else setRunning(true);
    setToast(null);

    try {
      const res = await fetch("/api/prosail/invert", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          algorithm,
          objective,
          observedBands,
          constraints,
          bandMask,
          regWeight,
          seed,
          lutSize,
          maxIter,
          saveExperiment: save,
          experimentName:
            expName.trim() ||
            `Workbench: ${ALGORITHM_META[algorithm].labelEn} (${sourceLabel.slice(0, 28)})`,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ?? "Inversion failed");
      setInvResult(data.result);
      setWavelengths(data.wavelengths ?? []);
      setFittedSpec(data.fittedSpectrum ?? []);
      if (save && data.experimentId) {
        setToast(`آزمایش #${data.experimentId} با موفقیت در پایگاه داده ذخیره شد.`);
      }
    } catch (e) {
      setToast(`خطا: ${(e as Error).message}`);
    } finally {
      setRunning(false);
      setSaving(false);
    }
  }

  function updateConstraint(key: keyof ProsailParams, patch: Partial<ParameterConfigMap[keyof ProsailParams]>) {
    setConstraints((prev) => ({
      ...prev,
      [key]: { ...prev[key], ...patch },
    }));
  }

  const activeParamCount = Object.values(constraints).filter((c) => c.mode !== "fixed").length;

  return (
    <div className="space-y-3">
      {/* Header strip showing active data source */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Sliders className="h-4 w-4 text-teal-700" />
          <span className="font-semibold text-slate-900">میزکار وارون‌سازی (Inversion Workbench)</span>
          <Badge tone={probeContext ? "amber" : "teal"}>{sourceLabel}</Badge>
          {probeContext?.pixelCoords && (
            <span className="font-mono text-[10px] text-slate-500" dir="ltr">
              px({probeContext.pixelCoords.x},{probeContext.pixelCoords.y}) · {probeContext.pixelCoords.crs}
            </span>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone="slate">{activeParamCount} پارامتر آزاد</Badge>
          <Badge tone="blue">{bandMask.filter(Boolean).length}/10 باند فعال</Badge>
          {probeContext && onClearProbe && (
            <Button size="sm" variant="ghost" onClick={onClearProbe}>
              <RotateCcw className="h-3 w-3" />
              بازگشت به طیف مصنوعی
            </Button>
          )}
        </div>
      </div>

      {/* Explicit 3-Panel Scientific Layout: Physical Left = Params | Center = Plots | Right = Algorithm & Results */}
      <div className="grid grid-cols-1 gap-3 xl:grid-cols-12" dir="ltr">
        {/* LEFT PANEL: Parameters, Bounds & Constraints */}
        <Panel className="flex max-h-[820px] flex-col xl:col-span-4">
          <PanelHeader
            title="Parameters, Bounds & Constraints"
            subtitle="چپ: تنظیم حالت Fixed / Bounded / Prior-constrained"
            className="text-left"
          />
          <div className="flex-1 space-y-2 overflow-y-auto p-3">
            {PARAMETER_SPECS.map((spec) => {
              const c = constraints[spec.key];
              const isEwt = spec.key === "Cw";
              return (
                <div
                  key={spec.key}
                  className={`rounded-md border p-2.5 text-xs ${
                    isEwt
                      ? "border-teal-300 bg-teal-50/40"
                      : "border-slate-200 bg-slate-50/40"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono font-semibold text-slate-900">
                        {spec.symbol}
                      </span>
                      <span className="text-[10px] text-slate-500">[{spec.unit}]</span>
                    </div>
                    <select
                      aria-label={`Constraint mode for ${spec.key}`}
                      value={c.mode}
                      onChange={(e) =>
                        updateConstraint(spec.key, {
                          mode: e.target.value as ConstraintMode,
                        })
                      }
                      className="h-6 rounded border border-slate-300 bg-white px-1.5 text-[10px] font-medium text-slate-700"
                    >
                      <option value="fixed">Fixed</option>
                      <option value="bounded">Bounded</option>
                      <option value="prior">Prior-constrained</option>
                    </select>
                  </div>

                  {c.mode === "fixed" ? (
                    <div className="mt-1.5 flex items-center gap-2">
                      <span className="w-14 text-[10px] text-slate-500">Value</span>
                      <Input
                        type="number"
                        step={spec.step}
                        value={c.value}
                        onChange={(e) =>
                          updateConstraint(spec.key, { value: Number(e.target.value) })
                        }
                        className="h-7 font-mono text-[11px]"
                      />
                    </div>
                  ) : (
                    <div className="mt-1.5 grid grid-cols-2 gap-1.5">
                      <label className="flex flex-col gap-0.5 text-[10px] text-slate-500">
                        Min
                        <Input
                          type="number"
                          step={spec.step}
                          value={c.min}
                          onChange={(e) =>
                            updateConstraint(spec.key, { min: Number(e.target.value) })
                          }
                          className="h-6.5 font-mono text-[10px]"
                        />
                      </label>
                      <label className="flex flex-col gap-0.5 text-[10px] text-slate-500">
                        Max
                        <Input
                          type="number"
                          step={spec.step}
                          value={c.max}
                          onChange={(e) =>
                            updateConstraint(spec.key, { max: Number(e.target.value) })
                          }
                          className="h-6.5 font-mono text-[10px]"
                        />
                      </label>
                      {c.mode === "prior" && (
                        <>
                          <label className="flex flex-col gap-0.5 text-[10px] text-blue-700">
                            Prior μ
                            <Input
                              type="number"
                              step={spec.step}
                              value={c.priorMean}
                              onChange={(e) =>
                                updateConstraint(spec.key, {
                                  priorMean: Number(e.target.value),
                                })
                              }
                              className="h-6.5 border-blue-200 font-mono text-[10px]"
                            />
                          </label>
                          <label className="flex flex-col gap-0.5 text-[10px] text-blue-700">
                            Prior σ
                            <Input
                              type="number"
                              step={spec.step}
                              value={c.priorStd}
                              onChange={(e) =>
                                updateConstraint(spec.key, {
                                  priorStd: Number(e.target.value),
                                })
                              }
                              className="h-6.5 border-blue-200 font-mono text-[10px]"
                            />
                          </label>
                        </>
                      )}
                    </div>
                  )}
                </div>
              );
            })}

            {/* Band selector */}
            <div className="rounded-md border border-slate-200 bg-white p-2.5">
              <div className="mb-1.5 text-[10px] font-semibold text-slate-600">
                Active Sentinel-2 L2A Bands (SRF)
              </div>
              <div className="flex flex-wrap gap-1">
                {S2_BANDS.map((b, idx) => (
                  <button
                    key={b.id}
                    type="button"
                    onClick={() =>
                      setBandMask((prev) => prev.map((v, i) => (i === idx ? !v : v)))
                    }
                    className={`cursor-pointer rounded border px-1.5 py-0.5 font-mono text-[10px] transition ${
                      bandMask[idx]
                        ? "border-teal-600 bg-teal-50 text-teal-800"
                        : "border-slate-200 bg-slate-100 text-slate-400 line-through"
                    }`}
                  >
                    {b.id} ({b.resolutionM}m)
                  </button>
                ))}
              </div>
            </div>
          </div>
        </Panel>

        {/* CENTER PANEL: Spectral Fit & Optimization History */}
        <div className="flex flex-col gap-3 xl:col-span-5">
          <Panel>
            <PanelHeader
              title="Spectral Reflectance Fit (400–2500 nm)"
              subtitle="مرکز: مقایسه طیف مشاهده‌شده Sentinel-2 و مدل برازش‌شده PROSAIL"
            />
            <div className="p-2">
              <PlotlyChart
                height={295}
                data={[
                  {
                    x: wavelengths,
                    y: fittedSpec,
                    type: "scatter",
                    mode: "lines",
                    name: "PROSAIL Fit (400–2500 nm)",
                    line: { color: "#1d4ed8", width: 2 },
                  },
                  {
                    x: S2_BANDS.map((b) => b.centerNm),
                    y: observedBands,
                    type: "scatter",
                    mode: "markers",
                    name: "Observed S2 L2A",
                    marker: { color: "#0f766e", size: 9, symbol: "diamond" },
                  },
                  ...(invResult
                    ? [
                        {
                          x: S2_BANDS.map((b) => b.centerNm),
                          y: invResult.predictedBands,
                          type: "scatter" as const,
                          mode: "markers" as const,
                          name: "Simulated S2 (SRF)",
                          marker: {
                            color: "#dc2626",
                            size: 7,
                            symbol: "x-thin",
                            line: { width: 2, color: "#dc2626" },
                          },
                        },
                      ]
                    : []),
                ]}
                layout={{
                  xaxis: { title: { text: "Wavelength (nm)" }, range: [400, 2450] },
                  yaxis: { title: { text: "Reflectance" }, range: [0, 0.65] },
                }}
              />
            </div>

            {/* Residual subplot */}
            {invResult && (
              <div className="border-t border-slate-100 p-2">
                <PlotlyChart
                  height={145}
                  data={[
                    {
                      x: S2_BANDS.map((b) => b.id),
                      y: invResult.residuals,
                      type: "bar",
                      name: "Residual (Pred - Obs)",
                      marker: {
                        color: invResult.residuals.map((r) =>
                          Math.abs(r) > 0.015 ? "#b45309" : "#0f766e"
                        ),
                      },
                    },
                  ]}
                  layout={{
                    margin: { t: 18, r: 16, b: 32, l: 50 },
                    yaxis: { title: { text: "ΔR" } },
                    xaxis: { title: { text: "Sentinel-2 Band" } },
                    showlegend: false,
                  }}
                />
              </div>
            )}
          </Panel>

          <Panel>
            <PanelHeader
              title="Optimization Convergence History"
              subtitle="روند کاهش تابع هدف و همگرایی EWT در طول تکرارها"
            />
            <div className="p-2">
              <PlotlyChart
                height={225}
                data={
                  invResult?.convergence?.length
                    ? [
                        {
                          x: invResult.convergence.map((p) => p.iteration),
                          y: invResult.convergence.map((p) => p.rmse),
                          type: "scatter",
                          mode: "lines+markers",
                          name: "Spectral RMSE",
                          line: { color: "#0f766e", width: 2 },
                          marker: { size: 5 },
                        },
                        {
                          x: invResult.convergence.map((p) => p.iteration),
                          y: invResult.convergence.map((p) => p.ewt),
                          type: "scatter",
                          mode: "lines",
                          name: "EWT (cm)",
                          yaxis: "y2",
                          line: { color: "#b45309", width: 1.8, dash: "dot" },
                        },
                      ]
                    : [
                        {
                          x: [0, 1],
                          y: [0, 0],
                          type: "scatter",
                          mode: "lines",
                          name: "Run inversion to plot convergence",
                        },
                      ]
                }
                layout={{
                  xaxis: { title: { text: "Iteration" } },
                  yaxis: { title: { text: "RMSE" } },
                  yaxis2: {
                    title: { text: "EWT (cm)" },
                    overlaying: "y",
                    side: "right",
                    showgrid: false,
                  },
                }}
              />
            </div>
          </Panel>
        </div>

        {/* RIGHT PANEL: Algorithm, Settings & Results */}
        <Panel className="flex max-h-[820px] flex-col xl:col-span-3">
          <PanelHeader
            title="Algorithm & Results"
            subtitle="راست: انتخاب روش وارون‌سازی و خروجی‌ها"
          />
          <div className="flex-1 space-y-3 overflow-y-auto p-3 text-xs">
            {/* Algorithm */}
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-slate-700">Inversion Algorithm</span>
              <Select
                value={algorithm}
                onChange={(e) => setAlgorithm(e.target.value as InversionAlgorithm)}
              >
                {Object.entries(ALGORITHM_META).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v.labelEn}
                  </option>
                ))}
              </Select>
              <p className="text-[10px] text-slate-500" dir="rtl">
                {ALGORITHM_META[algorithm].descFa}
              </p>
            </label>

            {/* Objective */}
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-slate-700">Objective Function</span>
              <Select
                value={objective}
                onChange={(e) => setObjective(e.target.value as ObjectiveType)}
              >
                {Object.entries(OBJECTIVE_META).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v.labelEn}
                  </option>
                ))}
              </Select>
            </label>

            {/* Hyperparams */}
            <div className="grid grid-cols-2 gap-2">
              <label className="space-y-0.5 text-[10px] text-slate-600">
                Random Seed
                <Input
                  type="number"
                  value={seed}
                  onChange={(e) => setSeed(Number(e.target.value))}
                  className="font-mono"
                />
              </label>
              <label className="space-y-0.5 text-[10px] text-slate-600">
                Reg Weight
                <Input
                  type="number"
                  step={0.1}
                  min={0}
                  max={10}
                  value={regWeight}
                  onChange={(e) => setRegWeight(Number(e.target.value))}
                  className="font-mono"
                />
              </label>
              {(algorithm === "lut" || algorithm === "hybrid") && (
                <label className="space-y-0.5 text-[10px] text-slate-600">
                  LUT Entries
                  <Input
                    type="number"
                    min={200}
                    max={4000}
                    step={200}
                    value={lutSize}
                    onChange={(e) => setLutSize(Number(e.target.value))}
                    className="font-mono"
                  />
                </label>
              )}
              {algorithm !== "lut" && (
                <label className="space-y-0.5 text-[10px] text-slate-600">
                  Max Iter / Gen
                  <Input
                    type="number"
                    min={10}
                    max={250}
                    value={maxIter}
                    onChange={(e) => setMaxIter(Number(e.target.value))}
                    className="font-mono"
                  />
                </label>
              )}
            </div>

            {/* Quick synthetic test target generator */}
            {!probeContext && (
              <div className="rounded border border-slate-200 bg-slate-50 p-2">
                <div className="mb-1 flex items-center justify-between text-[10px] font-medium text-slate-600">
                  <span>Synthetic Target EWT (cm)</span>
                  <span className="font-mono">{targetTruth.Cw.toFixed(4)}</span>
                </div>
                <input
                  type="range"
                  min={0.002}
                  max={0.04}
                  step={0.001}
                  value={targetTruth.Cw}
                  onChange={(e) =>
                    setTargetTruth((p) => ({ ...p, Cw: Number(e.target.value) }))
                  }
                  className="w-full accent-teal-700"
                />
                <Button
                  size="sm"
                  variant="outline"
                  className="mt-1.5 w-full"
                  onClick={regenerateTargetSpectrum}
                >
                  <RefreshCw className="h-3 w-3" />
                  Generate New Target Spectrum
                </Button>
              </div>
            )}

            {/* Run button */}
            <Button
              className="w-full"
              size="lg"
              disabled={running || observedBands.length !== 10}
              onClick={() => executeInversion(false)}
            >
              <Play className="h-4 w-4" />
              {running ? "Running Inversion..." : "Run Inversion"}
            </Button>

            {toast && (
              <div className="rounded border border-teal-200 bg-teal-50 p-2 text-[11px] text-teal-900" dir="rtl">
                {toast}
              </div>
            )}

            {/* Results summary */}
            {invResult && (
              <div className="space-y-2.5 border-t border-slate-200 pt-3">
                <div className="rounded-md border border-teal-200 bg-teal-50/70 p-2.5">
                  <div className="text-[10px] font-medium text-teal-800">
                    Retrieved EWT (Cw)
                  </div>
                  <div className="mt-0.5 flex items-baseline gap-2">
                    <span className="font-mono text-xl font-bold text-teal-900 tabular-nums">
                      {invResult.params.Cw.toFixed(5)}
                    </span>
                    <span className="font-mono text-[11px] text-teal-700">cm</span>
                  </div>
                  <div className="font-mono text-[10px] text-teal-700">
                    = {(invResult.params.Cw * 10).toFixed(3)} mm · {(invResult.params.Cw * 10000).toFixed(0)} g/m²
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-1.5 font-mono text-[11px]">
                  <div className="rounded border border-slate-200 p-2">
                    <div className="text-[10px] text-slate-500">Spectral RMSE</div>
                    <div className="font-semibold text-slate-900">{formatNum(invResult.rmse, 5)}</div>
                  </div>
                  <div className="rounded border border-slate-200 p-2">
                    <div className="text-[10px] text-slate-500">Runtime</div>
                    <div className="font-semibold text-slate-900">{invResult.elapsedMs} ms</div>
                  </div>
                  <div className="rounded border border-slate-200 p-2">
                    <div className="text-[10px] text-slate-500">Iterations</div>
                    <div className="font-semibold text-slate-900">{invResult.iterations}</div>
                  </div>
                  <div className="rounded border border-slate-200 p-2">
                    <div className="text-[10px] text-slate-500">Model Evals</div>
                    <div className="font-semibold text-slate-900">{invResult.evaluations}</div>
                  </div>
                </div>

                <div className="overflow-hidden rounded border border-slate-200">
                  <table className="w-full font-mono text-[11px]">
                    <thead className="bg-slate-50 text-[10px] text-slate-500">
                      <tr>
                        <th className="px-2 py-1 text-left">Param</th>
                        <th className="px-2 py-1 text-right">Retrieved</th>
                        <th className="px-2 py-1 text-right">Unit</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 tabular-nums">
                      {(["N", "Cab", "Car", "Cw", "Cm", "LAI", "ALA", "psoil"] as const).map(
                        (k) => (
                          <tr key={k} className={k === "Cw" ? "bg-teal-50/40 font-semibold" : ""}>
                            <td className="px-2 py-1">{k}</td>
                            <td className="px-2 py-1 text-right">
                              {formatNum(invResult.params[k], k === "Cw" || k === "Cm" ? 5 : 2)}
                            </td>
                            <td className="px-2 py-1 text-right text-[10px] text-slate-400">
                              {PARAMETER_SPECS.find((s) => s.key === k)?.unit}
                            </td>
                          </tr>
                        )
                      )}
                    </tbody>
                  </table>
                </div>

                {/* Save & send to sensitivity */}
                <div className="space-y-1.5">
                  <Input
                    placeholder="Experiment name (optional)"
                    value={expName}
                    onChange={(e) => setExpName(e.target.value)}
                  />
                  <Button
                    variant="outline"
                    className="w-full"
                    size="sm"
                    disabled={saving}
                    onClick={() => executeInversion(true)}
                  >
                    <BookmarkPlus className="h-3.5 w-3.5" />
                    {saving ? "Saving..." : "Save to Experiment Manager"}
                  </Button>
                  {onInspectSensitivity && (
                    <Button
                      variant="secondary"
                      className="w-full"
                      size="sm"
                      onClick={() =>
                        onInspectSensitivity(invResult.params, observedBands, constraints)
                      }
                    >
                      <Activity className="h-3.5 w-3.5" />
                      Audit EWT Uncertainty & Identifiability
                    </Button>
                  )}
                </div>
              </div>
            )}
          </div>
        </Panel>
      </div>
    </div>
  );
}
