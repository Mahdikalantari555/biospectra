"use client";

import React, { useEffect, useState } from "react";
import { Activity, AlertTriangle, Play } from "lucide-react";
import { PlotlyChart } from "@/components/charts/PlotlyChart";
import { Badge, Button, Input, Panel, PanelHeader, Select } from "@/components/ui/primitives";
import {
  getDefaultConstraints,
  getDefaultParams,
  type ObjectiveType,
  type ParamKey,
  type ParameterConfigMap,
  type ProsailParams,
} from "@/lib/prosail/constants";
import type { SensitivityAnalysisReport } from "@/lib/prosail/sensitivity";
import { formatNum } from "@/lib/utils";

interface SensitivityProps {
  seedContext?: {
    params: ProsailParams;
    observedBands: number[];
    constraints: ParameterConfigMap;
  } | null;
}

export function SensitivityAnalysisModule({ seedContext }: SensitivityProps) {
  const [objective, setObjective] = useState<ObjectiveType>("wls");
  const [noiseStd, setNoiseStd] = useState(0.006);
  const [ensembleRuns, setEnsembleRuns] = useState(12);
  const [report, setReport] = useState<SensitivityAnalysisReport | null>(null);
  const [loading, setLoading] = useState(false);

  async function runAnalysis() {
    setLoading(true);
    try {
      const baseParams = seedContext?.params ?? getDefaultParams();
      const constraints =
        seedContext?.constraints ??
        (() => {
          const c = getDefaultConstraints();
          c.Car.mode = "fixed";
          c.ALA.mode = "fixed";
          c.hspot.mode = "fixed";
          c.tts.mode = "fixed";
          c.tto.mode = "fixed";
          c.psi.mode = "fixed";
          c.Cm.mode = "bounded"; // keep Cm unbounded initially to demonstrate EWT/Cm collinearity!
          return c;
        })();

      const res = await fetch("/api/prosail/sensitivity", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          baseParams,
          constraints,
          observedBands: seedContext?.observedBands,
          objective,
          noiseStd,
          ensembleRuns,
          multiStartRuns: 6,
          seed: 42,
        }),
      });
      const data = await res.json();
      if (res.ok) setReport(data);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    runAnalysis();
  }, [seedContext]);

  const sensColors: Record<string, string> = {
    Cw: "#0f766e",
    Cm: "#b45309",
    LAI: "#1d4ed8",
    Cab: "#16a34a",
    N: "#7c3aed",
    psoil: "#92400e",
  };

  return (
    <div className="space-y-4">
      {/* Control Strip */}
      <Panel>
        <div className="flex flex-wrap items-end justify-between gap-3 p-4">
          <div className="flex flex-wrap items-end gap-3 text-xs">
            <label className="w-44 space-y-1">
              <span className="text-slate-600">تابع هدف تحلیل</span>
              <Select
                value={objective}
                onChange={(e) => setObjective(e.target.value as ObjectiveType)}
              >
                <option value="rmse">Spectral RMSE</option>
                <option value="wls">Weighted LS (WLS)</option>
                <option value="regularized">Regularized (Prior)</option>
              </Select>
            </label>
            <label className="w-32 space-y-1">
              <span className="text-slate-600">نویز بازتاب (σ)</span>
              <Input
                type="number"
                step={0.001}
                min={0.001}
                max={0.03}
                value={noiseStd}
                onChange={(e) => setNoiseStd(Number(e.target.value))}
                className="font-mono"
              />
            </label>
            <label className="w-32 space-y-1">
              <span className="text-slate-600">تکرار Ensemble</span>
              <Input
                type="number"
                min={6}
                max={20}
                value={ensembleRuns}
                onChange={(e) => setEnsembleRuns(Number(e.target.value))}
                className="font-mono"
              />
            </label>
            <Button onClick={runAnalysis} disabled={loading}>
              <Play className="h-3.5 w-3.5" />
              {loading ? "در حال محاسبه Jacobian و Profile..." : "اجرای تحلیل حساسیت و عدم‌قطعیت"}
            </Button>
          </div>

          {report && (
            <div className="flex items-center gap-2">
              <Badge
                tone={
                  report.identifiability.overallGrade === "High"
                    ? "emerald"
                    : report.identifiability.overallGrade === "Moderate"
                    ? "blue"
                    : report.identifiability.overallGrade === "Low"
                    ? "amber"
                    : "rose"
                }
              >
                Identifiability: {report.identifiability.overallGrade}
              </Badge>
              <Badge tone="slate" className="font-mono">
                κ(J) = {report.identifiability.conditionNumber}
              </Badge>
            </div>
          )}
        </div>
      </Panel>

      {/* Scientific Low-RMSE Warning Banner */}
      {report && (
        <div
          className={`flex items-start gap-3 rounded-lg border px-4 py-3 text-xs ${
            report.uncertainty.lowRmseWarning.triggered
              ? "border-amber-300 bg-amber-50 text-amber-950"
              : "border-teal-200 bg-teal-50/70 text-teal-950"
          }`}
        >
          <AlertTriangle
            className={`mt-0.5 h-4 w-4 shrink-0 ${
              report.uncertainty.lowRmseWarning.triggered
                ? "text-amber-700"
                : "text-teal-700"
            }`}
          />
          <div className="leading-5 font-medium">
            {report.uncertainty.lowRmseWarning.messageFa}
          </div>
        </div>
      )}

      {report ? (
        <>
          {/* Row 1: Spectral Sensitivity & S2 Band Heatmap */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <Panel className="lg:col-span-7">
              <PanelHeader
                title="حساسیت طیفی (∂R/∂θ نرمال‌شده با مشتق‌گیری عددی مرکزی)"
                subtitle="تفکیک نواحی حساس به EWT (SWIR 1400–2300 nm) در برابر Cab و LAI"
              />
              <div className="p-2">
                <PlotlyChart
                  height={290}
                  data={(["Cw", "Cm", "LAI", "Cab", "N", "psoil"] as ParamKey[]).map((k) => ({
                    x: report.wavelengths,
                    y: report.spectralSensitivity[k],
                    type: "scatter",
                    mode: "lines",
                    name: k === "Cw" ? "EWT (Cw)" : k,
                    line: { color: sensColors[k], width: k === "Cw" ? 2.6 : 1.5 },
                  }))}
                  layout={{
                    xaxis: { title: { text: "Wavelength (nm)" } },
                    yaxis: { title: { text: "∂R / ∂θ_norm" } },
                  }}
                />
              </div>
            </Panel>

            <Panel className="lg:col-span-5">
              <PanelHeader
                title="ماتریس حساسیت در باندهای Sentinel-2 L2A"
                subtitle="قدرت سیگنال هر پارامتر روی ۱۰ باند سطح زمین"
              />
              <div className="p-2">
                <PlotlyChart
                  height={290}
                  data={[
                    {
                      z: report.s2BandSensitivity.matrix,
                      x: report.s2BandSensitivity.bands,
                      y: report.s2BandSensitivity.params.map((p) => (p === "Cw" ? "EWT" : p)),
                      type: "heatmap",
                      colorscale: "RdBu",
                      reversescale: true,
                      zmin: -0.5,
                      zmax: 0.5,
                    },
                  ]}
                  layout={{
                    margin: { t: 22, r: 16, b: 36, l: 56 },
                  }}
                />
              </div>
            </Panel>
          </div>

          {/* Row 2: Correlation Matrix & Identifiability Table */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <Panel className="lg:col-span-5">
              <PanelHeader
                title="ماتریس همبستگی پارامترها (از معکوس JᵀWJ)"
                subtitle="مقادیر نزدیک به ±1 نشان‌دهنده هم‌خطی و ضعف قابلیت شناسایی هستند"
              />
              <div className="p-2">
                <PlotlyChart
                  height={280}
                  data={[
                    {
                      z: report.correlationMatrix.matrix,
                      x: report.correlationMatrix.params.map((p) => (p === "Cw" ? "EWT" : p)),
                      y: report.correlationMatrix.params.map((p) => (p === "Cw" ? "EWT" : p)),
                      type: "heatmap",
                      colorscale: "RdBu",
                      zmin: -1,
                      zmax: 1,
                      text: report.correlationMatrix.matrix.map((row) =>
                        row.map((v) => v.toFixed(2))
                      ) as unknown as string[],
                      texttemplate: "%{text}",
                    },
                  ]}
                  layout={{
                    margin: { t: 20, r: 16, b: 38, l: 54 },
                  }}
                />
              </div>
            </Panel>

            <Panel className="lg:col-span-7">
              <PanelHeader
                title="بررسی قابلیت شناسایی (Identifiability & VIF)"
                subtitle={`ارزش‌های ویژه Jacobian: ${report.identifiability.singularValues.join(", ")}`}
              />
              <div className="overflow-x-auto">
                <table className="w-full text-right text-xs">
                  <thead className="border-b border-slate-100 bg-slate-50 text-[11px] text-slate-600">
                    <tr>
                      <th className="px-3 py-2">پارامتر</th>
                      <th className="px-3 py-2">حساسیت نرمال</th>
                      <th className="px-3 py-2">VIF</th>
                      <th className="px-3 py-2">رتبه شناسایی</th>
                      <th className="px-3 py-2">تفسیر علمی</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {report.identifiability.perParameter.map((row) => (
                      <tr key={row.param} className="hover:bg-slate-50">
                        <td className="px-3 py-2 font-mono font-semibold text-slate-800">
                          {row.symbol}
                        </td>
                        <td className="px-3 py-2 font-mono">{row.normSensitivity}</td>
                        <td className="px-3 py-2 font-mono">{row.vif}</td>
                        <td className="px-3 py-2">
                          <Badge
                            tone={
                              row.grade === "High"
                                ? "emerald"
                                : row.grade === "Moderate"
                                ? "blue"
                                : row.grade === "Low"
                                ? "amber"
                                : "rose"
                            }
                          >
                            {row.grade}
                          </Badge>
                        </td>
                        <td className="px-3 py-2 text-[11px] text-slate-600">
                          {row.noteFa}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          </div>

          {/* Row 3: 4 Independent Uncertainty Methods */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <Panel className="lg:col-span-6">
              <PanelHeader
                title="Profile Likelihood برای EWT (Cw)"
                subtitle={`بازه اطمینان ۹۵٪ غیرخطی: [${report.uncertainty.profileLikelihood.ci95Low.toFixed(4)}, ${report.uncertainty.profileLikelihood.ci95High.toFixed(4)}] cm`}
              />
              <div className="p-2">
                <PlotlyChart
                  height={250}
                  data={[
                    {
                      x: report.uncertainty.profileLikelihood.ewtValues,
                      y: report.uncertainty.profileLikelihood.chi2Delta,
                      type: "scatter",
                      mode: "lines+markers",
                      name: "Δχ² Profile",
                      line: { color: "#0f766e", width: 2.2 },
                    },
                    {
                      x: [
                        report.uncertainty.profileLikelihood.ewtValues[0],
                        report.uncertainty.profileLikelihood.ewtValues[
                          report.uncertainty.profileLikelihood.ewtValues.length - 1
                        ],
                      ],
                      y: [3.84, 3.84],
                      type: "scatter",
                      mode: "lines",
                      name: "95% χ² Threshold (3.84)",
                      line: { color: "#dc2626", dash: "dash", width: 1.5 },
                    },
                  ]}
                  layout={{
                    xaxis: { title: { text: "Fixed EWT (cm)" } },
                    yaxis: { title: { text: "Δχ²" } },
                  }}
                />
              </div>
            </Panel>

            <Panel className="lg:col-span-6">
              <PanelHeader
                title="عدم‌قطعیت Ensemble و Multi-start (توزیع EWT)"
                subtitle="مقایسه ۴ روش مستقل تخمین عدم‌قطعیت مستقل از RMSE"
              />
              <div className="space-y-3 p-3">
                <PlotlyChart
                  height={165}
                  data={[
                    {
                      x: report.uncertainty.ensemble.ewtValues,
                      type: "histogram",
                      name: "Ensemble Perturbations",
                      marker: { color: "#1d4ed8", opacity: 0.78 },
                    },
                  ]}
                  layout={{
                    margin: { t: 18, r: 16, b: 32, l: 42 },
                    xaxis: { title: { text: "Retrieved EWT (cm)" } },
                    yaxis: { title: { text: "Count" } },
                  }}
                />
                <div className="grid grid-cols-2 gap-2 font-mono text-[11px] sm:grid-cols-4" dir="ltr">
                  <div className="rounded border border-slate-200 bg-slate-50 p-2">
                    <div className="text-[10px] text-slate-500">Jacobian SE</div>
                    <div className="font-semibold text-teal-800">
                      ±{formatNum(
                        report.uncertainty.jacobian.find((x) => x.param === "Cw")?.se,
                        5
                      )}
                    </div>
                  </div>
                  <div className="rounded border border-slate-200 bg-slate-50 p-2">
                    <div className="text-[10px] text-slate-500">Profile CI</div>
                    <div className="font-semibold text-slate-800">
                      {(
                        report.uncertainty.profileLikelihood.ci95High -
                        report.uncertainty.profileLikelihood.ci95Low
                      ).toFixed(4)}
                    </div>
                  </div>
                  <div className="rounded border border-slate-200 bg-slate-50 p-2">
                    <div className="text-[10px] text-slate-500">Multi-start σ</div>
                    <div className="font-semibold text-amber-800">
                      ±{formatNum(report.uncertainty.multiStart.ewtStd, 5)}
                    </div>
                  </div>
                  <div className="rounded border border-slate-200 bg-slate-50 p-2">
                    <div className="text-[10px] text-slate-500">Ensemble σ</div>
                    <div className="font-semibold text-blue-800">
                      ±{formatNum(report.uncertainty.ensemble.ewtStd, 5)}
                    </div>
                  </div>
                </div>
              </div>
            </Panel>
          </div>
        </>
      ) : (
        <div className="flex h-64 items-center justify-center rounded-lg border border-slate-200 bg-white text-xs text-slate-500">
          <Activity className="ml-2 h-4 w-4 animate-spin text-teal-700" />
          در حال اجرای محاسبات حساسیت عددی، SVD، Profile Likelihood و Ensemble...
        </div>
      )}
    </div>
  );
}
