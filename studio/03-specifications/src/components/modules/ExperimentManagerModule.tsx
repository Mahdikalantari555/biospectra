"use client";

import React, { useEffect, useState } from "react";
import { Database, Download, FolderArchive, Trash2 } from "lucide-react";
import { Badge, Button, Panel, PanelHeader } from "@/components/ui/primitives";
import type { ExperimentRecord } from "@/components/shared/types";
import { ALGORITHM_META, type InversionAlgorithm } from "@/lib/prosail/constants";
import { formatDateFa } from "@/lib/utils";

interface ProjectMeta {
  id: number;
  name: string;
  description: string;
  storageMode: "hybrid" | "project" | "sqlite_equivalent";
  modelVersion: string;
  srfVersion: string;
  defaultSeed: number;
}

export function ExperimentManagerModule() {
  const [project, setProject] = useState<ProjectMeta | null>(null);
  const [experiments, setExperiments] = useState<ExperimentRecord[]>([]);
  const [selectedExp, setSelectedExp] = useState<ExperimentRecord | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  async function loadAll() {
    const res = await fetch("/api/experiments");
    const data = await res.json();
    if (data.project) setProject(data.project);
    if (Array.isArray(data.experiments)) {
      setExperiments(data.experiments);
      if (!selectedExp && data.experiments[0]) setSelectedExp(data.experiments[0]);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function changeStorageMode(mode: "hybrid" | "project" | "sqlite_equivalent") {
    const res = await fetch("/api/experiments", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ storageMode: mode }),
    });
    if (res.ok) {
      setMsg(`روش ذخیره‌سازی پروژه به «${mode}» تغییر یافت.`);
      loadAll();
    }
  }

  async function deleteExperiment(id: number) {
    const res = await fetch(`/api/experiments/${id}`, { method: "DELETE" });
    if (res.ok) {
      setMsg(`آزمایش #${id} حذف شد.`);
      if (selectedExp?.id === id) setSelectedExp(null);
      loadAll();
    }
  }

  function exportManifest(exp: ExperimentRecord) {
    const blob = new Blob([JSON.stringify(exp, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `prosail_experiment_${exp.id}_seed_${exp.seed}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-4">
      {/* Storage Architecture Switcher */}
      <Panel>
        <PanelHeader
          title="پیکربندی ذخیره‌سازی و بازتولید آزمایش‌ها"
          subtitle="پشتیبانی از سه روش Project-based، پایگاه داده و Hybrid (پیش‌فرض)"
          action={<FolderArchive className="h-4 w-4 text-teal-700" />}
        />
        <div className="grid grid-cols-1 gap-3 p-4 md:grid-cols-3">
          {[
            {
              id: "project" as const,
              title: "Project-based",
              desc: "ذخیره فایل‌های JSON و GeoTIFF در پوشه‌های پروژه محلی (.data/outputs/)",
            },
            {
              id: "sqlite_equivalent" as const,
              title: "Database (SQLite-compatible)",
              desc: "متمرکزسازی کامل متادیتا، تنظیمات، Seed و نتایج آزمایش‌ها در پایگاه داده",
            },
            {
              id: "hybrid" as const,
              title: "Hybrid (پیش‌فرض پیشنهادی)",
              desc: "فراداده و تاریخچه در پایگاه داده + رسترهای GeoTIFF و LUT روی دیسک محلی",
            },
          ].map((opt) => {
            const active = project?.storageMode === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                onClick={() => changeStorageMode(opt.id)}
                className={`cursor-pointer rounded-lg border p-3 text-right transition ${
                  active
                    ? "border-teal-700 bg-teal-50/70 ring-1 ring-teal-600/30"
                    : "border-slate-200 bg-white hover:bg-slate-50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs font-semibold text-slate-900">
                    {opt.title}
                  </span>
                  {active && <Badge tone="teal">فعال</Badge>}
                </div>
                <p className="mt-1 text-[11px] leading-5 text-slate-600">{opt.desc}</p>
              </button>
            );
          })}
        </div>
        {msg && (
          <div className="border-t border-teal-100 bg-teal-50/70 px-4 py-2 text-xs text-teal-900">
            {msg}
          </div>
        )}
      </Panel>

      {/* Experiments Table & Reproducibility Manifest */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Panel className="lg:col-span-7">
          <PanelHeader
            title={`تاریخچه آزمایش‌ها (${experiments.length})`}
            subtitle="ثبت نسخه مدل، نسخه SRF، Seed و مسیر خروجی برای هر آزمایش"
            action={<Database className="h-4 w-4 text-slate-500" />}
          />
          <div className="overflow-x-auto">
            <table className="w-full text-right text-xs">
              <thead className="border-b border-slate-100 bg-slate-50 text-[11px] text-slate-600">
                <tr>
                  <th className="px-3 py-2">#</th>
                  <th className="px-3 py-2">نام</th>
                  <th className="px-2 py-2">نوع</th>
                  <th className="px-2 py-2">الگوریتم</th>
                  <th className="px-2 py-2">Seed</th>
                  <th className="px-2 py-2">عملیات</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {experiments.map((exp) => (
                  <tr
                    key={exp.id}
                    onClick={() => setSelectedExp(exp)}
                    className={`cursor-pointer ${
                      selectedExp?.id === exp.id ? "bg-teal-50/60" : "hover:bg-slate-50"
                    }`}
                  >
                    <td className="px-3 py-2 font-mono text-[11px]">#{exp.id}</td>
                    <td className="px-3 py-2 font-medium text-slate-800">{exp.name}</td>
                    <td className="px-2 py-2">
                      <Badge tone={exp.mode === "synthetic" ? "blue" : "teal"}>
                        {exp.mode}
                      </Badge>
                    </td>
                    <td className="px-2 py-2 font-mono text-[10px]" dir="ltr">
                      {ALGORITHM_META[exp.algorithm as InversionAlgorithm]?.labelEn ?? exp.algorithm}
                    </td>
                    <td className="px-2 py-2 font-mono text-[11px]">{exp.seed}</td>
                    <td className="px-2 py-2" onClick={(e) => e.stopPropagation()}>
                      <div className="flex items-center gap-1">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => exportManifest(exp)}
                          title="Export reproducibility JSON"
                        >
                          <Download className="h-3.5 w-3.5" />
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => deleteExperiment(exp.id)}
                          title="Delete experiment"
                        >
                          <Trash2 className="h-3.5 w-3.5 text-rose-600" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>

        <Panel className="lg:col-span-5">
          <PanelHeader
            title="مانیفست بازتولید آزمایش (Reproducibility Manifest)"
            subtitle={selectedExp ? `Experiment #${selectedExp.id}` : "یک آزمایش انتخاب کنید"}
            action={
              selectedExp && (
                <Button size="sm" variant="outline" onClick={() => exportManifest(selectedExp)}>
                  <Download className="h-3 w-3" /> JSON
                </Button>
              )
            }
          />
          <div className="space-y-3 p-4 text-xs">
            {selectedExp ? (
              <>
                <div className="grid grid-cols-2 gap-2 rounded border border-slate-200 bg-slate-50 p-2.5 font-mono text-[10px]" dir="ltr">
                  <div>
                    <div className="text-slate-400">Model Version</div>
                    <div className="font-semibold text-slate-800">{selectedExp.modelVersion}</div>
                  </div>
                  <div>
                    <div className="text-slate-400">SRF Version</div>
                    <div className="font-semibold text-slate-800">{selectedExp.srfVersion}</div>
                  </div>
                  <div>
                    <div className="text-slate-400">Seed / Objective</div>
                    <div className="font-semibold text-slate-800">
                      {selectedExp.seed} / {selectedExp.objective}
                    </div>
                  </div>
                  <div>
                    <div className="text-slate-400">Created At</div>
                    <div className="font-semibold text-slate-800">
                      {formatDateFa(selectedExp.createdAt)}
                    </div>
                  </div>
                  <div className="col-span-2">
                    <div className="text-slate-400">Output Path</div>
                    <div className="truncate font-semibold text-teal-800">
                      {selectedExp.outputPath || "database://experiments"}
                    </div>
                  </div>
                </div>
                <div>
                  <div className="mb-1 text-[11px] font-medium text-slate-600">
                    خلاصه تنظیمات و معیارها (JSON)
                  </div>
                  <pre
                    dir="ltr"
                    className="max-h-72 overflow-auto rounded border border-slate-200 bg-slate-900 p-3 font-mono text-[10px] leading-4 text-slate-100"
                  >
                    {JSON.stringify(
                      {
                        config: selectedExp.configJson,
                        metrics: selectedExp.summaryMetricsJson,
                      },
                      null,
                      2
                    )}
                  </pre>
                </div>
              </>
            ) : (
              <div className="py-12 text-center text-slate-400">
                آزمایشی برای نمایش مانیفست انتخاب نشده است.
              </div>
            )}
          </div>
        </Panel>
      </div>
    </div>
  );
}
