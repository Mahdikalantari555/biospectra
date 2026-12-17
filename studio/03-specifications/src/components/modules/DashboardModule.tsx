"use client";

import React from "react";
import {
  Activity,
  ArrowLeft,
  Compass,
  Database,
  FlaskConical,
  Layers,
  Satellite,
  Sliders,
} from "lucide-react";
import { Badge, Button, MetricTile, Panel, PanelHeader } from "@/components/ui/primitives";
import type {
  ExperimentRecord,
  JobRecord,
  SceneRecord,
  StudioModule,
} from "@/components/shared/types";
import { formatDateFa, formatNum } from "@/lib/utils";
import { ALGORITHM_META, type InversionAlgorithm } from "@/lib/prosail/constants";

interface DashboardProps {
  overview: {
    project?: {
      name: string;
      description: string;
      storageMode: string;
      modelVersion: string;
      srfVersion: string;
      defaultSeed: number;
    };
    modelVersion: string;
    srfVersion: string;
    counts: {
      experiments: number;
      scenes: number;
      datasets: number;
      jobs: number;
      rasterOutputs: number;
      activeJobs: number;
    };
    recentExperiments: ExperimentRecord[];
    scenes: SceneRecord[];
    recentJobs: JobRecord[];
  } | null;
  onNavigate: (mod: StudioModule) => void;
}

export function DashboardModule({ overview, onNavigate }: DashboardProps) {
  const counts = overview?.counts ?? {
    experiments: 0,
    scenes: 0,
    datasets: 0,
    jobs: 0,
    rasterOutputs: 0,
    activeJobs: 0,
  };

  return (
    <div className="space-y-4">
      {/* Crisp scientific research banner */}
      <div className="relative overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xs">
        <div className="grid grid-cols-1 lg:grid-cols-12">
          <div className="flex flex-col justify-between p-5 lg:col-span-7">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="teal">CPU-Only · Local Scientific Engine</Badge>
                <Badge tone="blue" className="font-mono">
                  {overview?.modelVersion ?? "PROSPECT-5B + 4SAIL v1.0"}
                </Badge>
                <Badge tone="slate" className="font-mono">
                  {overview?.srfVersion ?? "ESA S2A-MSI SRF v3.2"}
                </Badge>
              </div>
              <h2 className="mt-3 text-xl font-bold tracking-tight text-slate-900">
                آزمایشگاه علمی وارون‌سازی فیزیکی PROSAIL برای بازیابی EWT
              </h2>
              <p className="mt-1.5 text-xs leading-6 text-slate-600">
                {overview?.project?.description ??
                  "محیط یکپارچه برای شبیه‌سازی طیف Sentinel-2 L2A، اعتبارسنجی الگوریتم‌های وارون‌سازی در آزمایشگاه مصنوعی، تحلیل عدم‌قطعیت مستقل از RMSE و پردازش مکانی-زمانی تصاویر واقعی GeoTIFF."}
              </p>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-2">
              <Button onClick={() => onNavigate("synthetic")}>
                <FlaskConical className="h-3.5 w-3.5" />
                شروع آزمایشگاه مصنوعی (Synthetic Lab)
              </Button>
              <Button variant="outline" onClick={() => onNavigate("satellite")}>
                <Satellite className="h-3.5 w-3.5" />
                آزمایشگاه تصاویر ماهواره‌ای (GeoTIFF)
              </Button>
              <Button variant="ghost" onClick={() => onNavigate("workbench")}>
                <Sliders className="h-3.5 w-3.5" />
                میزکار وارون‌سازی ۳‌پنلی
              </Button>
            </div>
          </div>

          <div className="relative min-h-[180px] overflow-hidden border-t border-slate-100 lg:col-span-5 lg:border-t-0 lg:border-r">
            <img
              src="/images/sentinel-canopy-hero.jpg"
              alt="Sentinel-2 agricultural canopy reflectance"
              className="h-full w-full object-cover"
            />
            <div className="absolute inset-0 bg-gradient-to-t from-slate-950/70 via-slate-900/15 to-transparent" />
            <div className="absolute right-3 bottom-3 left-3 flex items-center justify-between text-[11px] text-white">
              <span className="font-medium">حوضه کشاورزی زاینده‌رود (نمونه آماده)</span>
              <span className="rounded bg-slate-950/60 px-1.5 py-0.5 font-mono text-[10px]" dir="ltr">
                EPSG:32639 · 10 bands
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Scientific KPI Strip */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
        <MetricTile
          label="هدف اصلی بازیابی"
          value="EWT"
          unit="cm / mm"
          sublabel="ضخامت معادل آب برگ (Cw)"
          tone="teal"
        />
        <MetricTile
          label="آزمایش‌های ثبت‌شده"
          value={String(counts.experiments)}
          sublabel="قابل بازتولید با Seed ثابت"
          tone="blue"
        />
        <MetricTile
          label="مجموعه‌های مصنوعی"
          value={String(counts.datasets)}
          sublabel="LHS / Random / Grid"
          tone="slate"
        />
        <MetricTile
          label="صحنه‌های GeoTIFF"
          value={String(counts.scenes)}
          sublabel="سری زمانی ۳‌تاریخه آماده"
          tone="teal"
        />
        <MetricTile
          label="نقشه‌های تولیدشده"
          value={String(counts.rasterOutputs)}
          sublabel="EWT, LAI, Cab, Cm, RMSE, σ"
          tone="blue"
        />
        <MetricTile
          label="حالت ذخیره‌سازی"
          value={
            overview?.project?.storageMode === "hybrid"
              ? "Hybrid"
              : overview?.project?.storageMode === "project"
              ? "Project"
              : "DB"
          }
          sublabel={`${counts.activeJobs} پردازش فعال در پس‌زمینه`}
          tone="amber"
        />
      </div>

      {/* Dual Lab Cards sharing unified core */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Panel>
          <PanelHeader
            title="۱. آزمایشگاه مصنوعی (Synthetic Lab)"
            subtitle="تولید داده کنترل‌شده با مقادیر واقعی معلوم و بنچمارک الگوریتم‌ها"
            action={
              <Button size="sm" variant="outline" onClick={() => onNavigate("synthetic")}>
                ورود <ArrowLeft className="h-3 w-3" />
              </Button>
            }
          />
          <div className="space-y-3 p-4 text-xs text-slate-600">
            <div className="grid grid-cols-3 gap-2 text-center" dir="ltr">
              <div className="rounded border border-slate-200 bg-slate-50 p-2">
                <div className="font-mono text-[10px] text-slate-500">Sampling</div>
                <div className="mt-0.5 font-semibold text-slate-800">LHS · Grid · Rand</div>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-2">
                <div className="font-mono text-[10px] text-slate-500">Solvers</div>
                <div className="mt-0.5 font-semibold text-slate-800">5 Algorithms</div>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-2">
                <div className="font-mono text-[10px] text-slate-500">Metrics</div>
                <div className="mt-0.5 font-semibold text-slate-800">RMSE · Bias · R²</div>
              </div>
            </div>
            <p className="leading-5">
              پیش از پردازش تصاویر واقعی، حساسیت و قابلیت شناسایی <span className="font-mono">EWT (Cw)</span> را در حضور نویز Sentinel-2 و هم‌خطی با <span className="font-mono">Cm</span> و <span className="font-mono">LAI</span> اعتبارسنجی کنید.
            </p>
          </div>
        </Panel>

        <Panel>
          <PanelHeader
            title="۲. آزمایشگاه ماهواره‌ای (Satellite Lab)"
            subtitle="ورود GeoTIFF چندباندی Sentinel-2 L2A، ماسک ابر/سایه و تولید نقشه"
            action={
              <Button size="sm" variant="outline" onClick={() => onNavigate("satellite")}>
                ورود <ArrowLeft className="h-3 w-3" />
              </Button>
            }
          />
          <div className="space-y-3 p-4 text-xs text-slate-600">
            <div className="grid grid-cols-3 gap-2 text-center" dir="ltr">
              <div className="rounded border border-slate-200 bg-slate-50 p-2">
                <div className="font-mono text-[10px] text-slate-500">Input (v1)</div>
                <div className="mt-0.5 font-semibold text-slate-800">GeoTIFF only</div>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-2">
                <div className="font-mono text-[10px] text-slate-500">Processing</div>
                <div className="mt-0.5 font-semibold text-slate-800">Tile + Checkpoint</div>
              </div>
              <div className="rounded border border-slate-200 bg-slate-50 p-2">
                <div className="font-mono text-[10px] text-slate-500">Export</div>
                <div className="mt-0.5 font-semibold text-slate-800">GeoTIFF + CRS</div>
              </div>
            </div>
            <p className="leading-5">
              پشتیبانی از نگاشت خودکار/دستی باندهای ۱۰ و ۲۰ متری با SRF رسمی، انتخاب ROI مستطیلی یا چندضلعی و بازرسی طیف هر پیکسل روی نقشه.
            </p>
          </div>
        </Panel>
      </div>

      {/* Scientific warning note matching prompt Section 4 & 11 */}
      <div className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-900">
        <div className="flex items-start gap-2.5">
          <Compass className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
          <div className="leading-5">
            <span className="font-semibold">اصل علمی کلیدی: </span>
            خطای طیفی پایین (<span className="font-mono">RMSE</span>) به‌تنهایی به معنی تخمین دقیق <span className="font-mono">EWT</span> نیست؛ عدم‌قطعیت پارامترها باید مستقل از خطای طیفی با <span className="font-mono">Jacobian</span>، <span className="font-mono">Profile Likelihood</span>، <span className="font-mono">Multi-start</span> و <span className="font-mono">Ensemble</span> گزارش شود. اثرات باقی‌مانده جوی و مجاورت در داده‌های Sentinel-2 L2A نیز باید لحاظ گردند.
          </div>
        </div>
        <Button size="sm" variant="outline" onClick={() => onNavigate("sensitivity")}>
          <Activity className="h-3.5 w-3.5" />
          تحلیل حساسیت و عدم‌قطعیت
        </Button>
      </div>

      {/* Recent Reproducible Experiments & Scenes */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Panel className="lg:col-span-8">
          <PanelHeader
            title="آخرین آزمایش‌های علمی ثبت‌شده"
            subtitle="تمام آزمایش‌ها با نسخه مدل، SRF و Seed قابل بازتولید هستند"
            action={
              <Button size="sm" variant="ghost" onClick={() => onNavigate("experiments")}>
                مدیریت آزمایش‌ها <ArrowLeft className="h-3 w-3" />
              </Button>
            }
          />
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="border-b border-slate-100 bg-slate-50/80 text-[11px] text-slate-500">
                <tr>
                  <th className="px-4 py-2 font-medium">نام آزمایش</th>
                  <th className="px-3 py-2 font-medium">محیط</th>
                  <th className="px-3 py-2 font-medium">الگوریتم</th>
                  <th className="px-3 py-2 font-medium">RMSE طیفی</th>
                  <th className="px-3 py-2 font-medium">Seed</th>
                  <th className="px-3 py-2 font-medium">وضعیت</th>
                  <th className="px-3 py-2 font-medium">زمان</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(overview?.recentExperiments ?? []).slice(0, 6).map((exp) => {
                  const m = exp.summaryMetricsJson ?? {};
                  const rmse =
                    typeof m.meanSpectralRmse === "number"
                      ? m.meanSpectralRmse
                      : typeof m.meanRmse === "number"
                      ? m.meanRmse
                      : typeof m.rmse === "number"
                      ? m.rmse
                      : null;
                  return (
                    <tr key={exp.id} className="hover:bg-slate-50/80">
                      <td className="px-4 py-2.5 font-medium text-slate-800">{exp.name}</td>
                      <td className="px-3 py-2.5">
                        <Badge tone={exp.mode === "synthetic" ? "blue" : "teal"}>
                          {exp.mode}
                        </Badge>
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px] text-slate-600" dir="ltr">
                        {ALGORITHM_META[exp.algorithm as InversionAlgorithm]?.labelEn ?? exp.algorithm}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px] tabular-nums" dir="ltr">
                        {formatNum(rmse, 5)}
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[11px] text-slate-500" dir="ltr">
                        {exp.seed}
                      </td>
                      <td className="px-3 py-2.5">
                        <Badge
                          tone={
                            exp.status === "completed"
                              ? "emerald"
                              : exp.status === "running"
                              ? "blue"
                              : "amber"
                          }
                        >
                          {exp.status}
                        </Badge>
                      </td>
                      <td className="px-3 py-2.5 font-mono text-[10px] text-slate-400" dir="ltr">
                        {formatDateFa(exp.createdAt)}
                      </td>
                    </tr>
                  );
                })}
                {(!overview?.recentExperiments || overview.recentExperiments.length === 0) && (
                  <tr>
                    <td colSpan={7} className="px-4 py-6 text-center text-slate-400">
                      در حال بارگذاری آزمایش‌های مرجع...
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Panel>

        <Panel className="lg:col-span-4">
          <PanelHeader
            title="صحنه‌های Sentinel-2 آماده"
            subtitle="سری زمانی اصفهان (GeoTIFF واقعی)"
            action={<Layers className="h-4 w-4 text-teal-700" />}
          />
          <div className="divide-y divide-slate-100">
            {(overview?.scenes ?? []).map((s) => (
              <div
                key={s.id}
                className="flex items-center justify-between gap-2 px-4 py-2.5 text-xs hover:bg-slate-50"
              >
                <div className="min-w-0">
                  <div className="truncate font-medium text-slate-800">{s.name}</div>
                  <div className="mt-0.5 font-mono text-[10px] text-slate-500" dir="ltr">
                    {s.acquisitionDate} · {s.crs} · {s.width}×{s.height} · {s.bandCount}b
                  </div>
                </div>
                <Button size="sm" variant="ghost" onClick={() => onNavigate("satellite")}>
                  باز کردن
                </Button>
              </div>
            ))}
          </div>
          <div className="border-t border-slate-100 bg-slate-50/70 px-4 py-2.5 text-[11px] text-slate-500">
            <div className="flex items-center gap-1.5">
              <Database className="h-3.5 w-3.5 text-slate-400" />
              محدوده نسخه ۱: فقط ورودی محلی GeoTIFF چندباندی (بدون SAFE/Cloud/GPU)
            </div>
          </div>
        </Panel>
      </div>
    </div>
  );
}
