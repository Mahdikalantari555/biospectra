"use client";

import React, { useEffect, useState } from "react";
import {
  Activity,
  CalendarClock,
  FolderArchive,
  FlaskConical,
  LayoutDashboard,
  LineChart,
  Map as MapIcon,
  Menu,
  Satellite,
  Sliders,
  X,
} from "lucide-react";
import { DashboardModule } from "@/components/modules/DashboardModule";
import { ExperimentManagerModule } from "@/components/modules/ExperimentManagerModule";
import { InversionWorkbenchModule } from "@/components/modules/InversionWorkbenchModule";
import { ResultsExplorerModule } from "@/components/modules/ResultsExplorerModule";
import { SatelliteLabModule } from "@/components/modules/SatelliteLabModule";
import { SensitivityAnalysisModule } from "@/components/modules/SensitivityAnalysisModule";
import { SpectralAnalysisModule } from "@/components/modules/SpectralAnalysisModule";
import { SyntheticLabModule } from "@/components/modules/SyntheticLabModule";
import { TemporalAnalysisModule } from "@/components/modules/TemporalAnalysisModule";
import type {
  ExperimentRecord,
  JobRecord,
  PixelProbeContext,
  SceneRecord,
  StudioModule,
} from "@/components/shared/types";
import type { ParameterConfigMap, ProsailParams } from "@/lib/prosail/constants";

const NAV_ITEMS: {
  id: StudioModule;
  labelFa: string;
  labelEn: string;
  icon: React.ComponentType<{ className?: string }>;
  group: "core" | "labs" | "analysis" | "manage";
}[] = [
  { id: "dashboard", labelFa: "داشبورد", labelEn: "Dashboard", icon: LayoutDashboard, group: "core" },
  { id: "synthetic", labelFa: "آزمایشگاه مصنوعی", labelEn: "Synthetic Lab", icon: FlaskConical, group: "labs" },
  { id: "satellite", labelFa: "آزمایشگاه ماهواره‌ای", labelEn: "Satellite Lab", icon: Satellite, group: "labs" },
  { id: "workbench", labelFa: "میزکار وارون‌سازی", labelEn: "Inversion Workbench", icon: Sliders, group: "core" },
  { id: "spectral", labelFa: "تحلیل طیفی", labelEn: "Spectral Analysis", icon: LineChart, group: "analysis" },
  { id: "sensitivity", labelFa: "حساسیت و عدم‌قطعیت", labelEn: "Sensitivity Analysis", icon: Activity, group: "analysis" },
  { id: "results", labelFa: "کاوشگر نتایج", labelEn: "Results Explorer", icon: MapIcon, group: "analysis" },
  { id: "temporal", labelFa: "تحلیل زمانی", labelEn: "Temporal Analysis", icon: CalendarClock, group: "analysis" },
  { id: "experiments", labelFa: "مدیریت آزمایش‌ها", labelEn: "Experiment Manager", icon: FolderArchive, group: "manage" },
];

export function StudioShell() {
  const [activeMod, setActiveMod] = useState<StudioModule>("dashboard");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [overview, setOverview] = useState<{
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
  } | null>(null);

  // Cross-module scientific handoff state
  const [probeContext, setProbeContext] = useState<PixelProbeContext | null>(null);
  const [sensitivityContext, setSensitivityContext] = useState<{
    params: ProsailParams;
    observedBands: number[];
    constraints: ParameterConfigMap;
  } | null>(null);

  function loadOverview() {
    fetch("/api/overview")
      .then((r) => r.json())
      .then((data) => {
        if (data.counts) setOverview(data);
      })
      .catch(console.error);
  }

  useEffect(() => {
    loadOverview();
  }, [activeMod]);

  const activeNav = NAV_ITEMS.find((n) => n.id === activeMod)!;

  return (
    <div className="flex min-h-screen bg-[#f4f6f8] text-slate-900">
      {/* Desktop Scientific Navigation Rail */}
      <aside className="hidden w-60 shrink-0 flex-col border-l border-slate-200 bg-white lg:flex">
        {/* Crisp Brand Mark */}
        <div className="flex h-16 items-center gap-2.5 border-b border-slate-100 px-4">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-teal-700 text-white shadow-xs">
            <svg
              viewBox="0 0 24 24"
              className="h-5 w-5"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.9"
            >
              <path d="M12 3C7.5 8 5 11.5 5 14.5a7 7 0 0 0 14 0C19 11.5 16.5 8 12 3Z" />
              <path d="M9 15c1.2-1.5 2.8-2 6-2" strokeLinecap="round" />
            </svg>
          </div>
          <div className="min-w-0 leading-tight">
            <div className="truncate font-mono text-xs font-bold tracking-tight text-slate-900" dir="ltr">
              PROSAIL Studio
            </div>
            <div className="truncate text-[10px] text-teal-700">
              آزمایشگاه بازیابی EWT
            </div>
          </div>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeMod === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveMod(item.id)}
                className={`flex w-full cursor-pointer items-center justify-between gap-2 rounded-md px-3 py-2 text-right text-xs transition ${
                  active
                    ? "bg-teal-50 font-semibold text-teal-900 ring-1 ring-inset ring-teal-200"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                }`}
              >
                <span className="flex min-w-0 items-center gap-2.5">
                  <Icon
                    className={`h-4 w-4 shrink-0 ${
                      active ? "text-teal-700" : "text-slate-400"
                    }`}
                  />
                  <span className="truncate">{item.labelFa}</span>
                </span>
              </button>
            );
          })}
        </nav>

        {/* Bottom Reproducibility Badge */}
        <div className="border-t border-slate-100 bg-slate-50/80 p-3 text-[10px] text-slate-500">
          <div className="flex items-center justify-between">
            <span>موتور علمی:</span>
            <span className="font-mono font-medium text-slate-700">CPU-Only</span>
          </div>
          <div className="mt-1 truncate font-mono text-[9px] text-slate-400" dir="ltr">
            {overview?.modelVersion ?? "PROSPECT-5B + 4SAIL v1.0"}
          </div>
          <div className="truncate font-mono text-[9px] text-slate-400" dir="ltr">
            {overview?.srfVersion ?? "ESA S2A-MSI SRF v3.2"}
          </div>
        </div>
      </aside>

      {/* Mobile drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/40"
            onClick={() => setMobileMenuOpen(false)}
          />
          <aside className="relative z-10 flex w-64 flex-col bg-white shadow-xl">
            <div className="flex h-14 items-center justify-between border-b border-slate-100 px-4">
              <span className="font-mono text-xs font-bold text-slate-900" dir="ltr">
                PROSAIL Studio
              </span>
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                className="rounded p-1 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <nav className="flex-1 space-y-1 p-2">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active = activeMod === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      setActiveMod(item.id);
                      setMobileMenuOpen(false);
                    }}
                    className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-xs ${
                      active
                        ? "bg-teal-50 font-semibold text-teal-900"
                        : "text-slate-600 hover:bg-slate-50"
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    <span>{item.labelFa}</span>
                  </button>
                );
              })}
            </nav>
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Scientific Header Bar */}
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-4 backdrop-blur-sm">
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="rounded p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
              aria-label="Open navigation menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <h1 className="truncate text-sm font-bold text-slate-900">
              {activeNav.labelFa}
            </h1>
            <span className="hidden font-mono text-[11px] text-slate-400 sm:inline" dir="ltr">
              / {activeNav.labelEn}
            </span>
          </div>

          <div className="flex shrink-0 items-center gap-2 font-mono text-[10px]" dir="ltr">
            <span className="hidden items-center gap-1.5 rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-emerald-800 md:inline-flex">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-600" />
              S2 L2A Engine Ready
            </span>
            <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-slate-600">
              Seed: {overview?.project?.defaultSeed ?? 42}
            </span>
          </div>
        </header>

        {/* Active Module Workspace */}
        <main className="flex-1 p-4">
          {activeMod === "dashboard" && (
            <DashboardModule overview={overview} onNavigate={setActiveMod} />
          )}
          {activeMod === "synthetic" && <SyntheticLabModule />}
          {activeMod === "satellite" && (
            <SatelliteLabModule
              onSendPixelToWorkbench={(ctx) => {
                setProbeContext(ctx);
                setActiveMod("workbench");
              }}
              onNavigate={setActiveMod}
            />
          )}
          {activeMod === "workbench" && (
            <InversionWorkbenchModule
              probeContext={probeContext}
              onClearProbe={() => setProbeContext(null)}
              onInspectSensitivity={(params, obs, constraints) => {
                setSensitivityContext({
                  params,
                  observedBands: obs,
                  constraints,
                });
                setActiveMod("sensitivity");
              }}
              onNavigate={setActiveMod}
            />
          )}
          {activeMod === "spectral" && <SpectralAnalysisModule />}
          {activeMod === "sensitivity" && (
            <SensitivityAnalysisModule seedContext={sensitivityContext} />
          )}
          {activeMod === "results" && <ResultsExplorerModule />}
          {activeMod === "temporal" && <TemporalAnalysisModule />}
          {activeMod === "experiments" && <ExperimentManagerModule />}
        </main>
      </div>
    </div>
  );
}
