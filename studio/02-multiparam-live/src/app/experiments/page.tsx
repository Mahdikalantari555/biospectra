"use client";

import React, { useState } from "react";
import { Database, Save, Copy, Trash2, FlaskConical, Satellite, Calendar, Play } from "lucide-react";
import { cn } from "@/lib/utils";

type Experiment = {
  id: string;
  name: string;
  type: "synthetic" | "satellite";
  date: string;
  notes: string;
  method: string;
  params?: Record<string, number>;
  metrics?: { rmse: number; r2?: number };
};

const SAMPLE_EXPERIMENTS: Experiment[] = [
  {
    id: "exp-001",
    name: "Wheat canopy – LUT validation",
    type: "synthetic",
    date: "2026-01-14",
    notes: "Default vegetation, σ=0.003 noise, 30-NN LUT inversion",
    method: "LUT (4000 samples)",
    metrics: { rmse: 0.011, r2: 0.92 },
    params: { Cab: 45, Cw: 0.018, LAI: 3.1 },
  },
  {
    id: "exp-002",
    name: "Mixed agriculture – RF",
    type: "synthetic",
    date: "2026-01-15",
    notes: "Random forest 250 trees, trained on 8000-sample LUT",
    method: "Random Forest",
    metrics: { rmse: 0.014, r2: 0.88 },
  },
  {
    id: "exp-003",
    name: "Deciduous forest scene",
    type: "satellite",
    date: "2026-01-17",
    notes: "Sentinel-2 tile T31TCJ, ROI over dense forest",
    method: "Hybrid (RF + NM)",
    params: { Cab: 52, Cw: 0.023, LAI: 4.6 },
  },
];

export default function ExperimentsPage() {
  const [experiments, setExperiments] = useState<Experiment[]>(SAMPLE_EXPERIMENTS);
  const [selected, setSelected] = useState<string | null>("exp-001");

  return (
    <div className="p-5 grid grid-cols-12 gap-4">
      <div className="col-span-5 panel p-4 flex flex-col gap-2">
        <div className="flex items-center justify-between mb-1">
          <div className="text-[13px] font-bold flex items-center gap-2">
            <Database size={15} className="text-cyan-400" />
            Experiment Library
          </div>
          <button className="btn text-xs">
            <Save size={12} /> Save current
          </button>
        </div>
        <div className="text-[11px] text-[var(--text-faint)] mb-2">
          Saved parameter sets, inversion configurations, and results.
        </div>
        <div className="space-y-1.5">
          {experiments.map((e) => (
            <button
              key={e.id}
              onClick={() => setSelected(e.id)}
              className={cn(
                "w-full text-left p-3 rounded-lg border transition-colors",
                selected === e.id
                  ? "bg-cyan-500/10 border-cyan-500/40"
                  : "border-[var(--border)] hover:bg-white/5"
              )}
            >
              <div className="flex items-start justify-between">
                <div className="flex items-center gap-2">
                  {e.type === "synthetic" ? (
                    <FlaskConical size={14} className="text-cyan-400" />
                  ) : (
                    <Satellite size={14} className="text-emerald-400" />
                  )}
                  <div className="text-[13px] font-semibold leading-tight">{e.name}</div>
                </div>
                <span className="mono text-[10px] text-[var(--text-faint)]">{e.id}</span>
              </div>
              <div className="flex items-center gap-2 mt-1.5 text-[10px] text-[var(--text-faint)]">
                <Calendar size={10} /> {e.date}
                <span>·</span>
                <span className="chip" style={{ padding: "1px 6px" }}>{e.method}</span>
              </div>
              <div className="text-[11px] text-[var(--text-muted)] mt-1 line-clamp-1">
                {e.notes}
              </div>
              {e.metrics && (
                <div className="flex gap-3 mt-1.5 text-[10.5px]">
                  <span>
                    spectral RMSE: <b className="mono text-cyan-300">{e.metrics.rmse.toFixed(4)}</b>
                  </span>
                  {e.metrics.r2 !== undefined && (
                    <span>
                      R²: <b className="mono text-emerald-300">{e.metrics.r2.toFixed(2)}</b>
                    </span>
                  )}
                </div>
              )}
            </button>
          ))}
        </div>
      </div>

      <div className="col-span-7 flex flex-col gap-3">
        {selected ? (
          <ExpDetail exp={experiments.find((e) => e.id === selected)!} />
        ) : (
          <div className="panel p-10 text-center text-[var(--text-faint)]">
            Select an experiment on the left.
          </div>
        )}
      </div>
    </div>
  );
}

function ExpDetail({ exp }: { exp: Experiment }) {
  return (
    <>
      <div className="panel p-5">
        <div className="flex items-start justify-between">
          <div>
            <div className="flex items-center gap-2">
              {exp.type === "synthetic" ? (
                <FlaskConical size={18} className="text-cyan-400" />
              ) : (
                <Satellite size={18} className="text-emerald-400" />
              )}
              <h2 className="text-[18px] font-bold tracking-tight">{exp.name}</h2>
            </div>
            <div className="text-[12px] text-[var(--text-faint)] mt-1">
              Created {exp.date} · {exp.method}
            </div>
            <p className="text-[13px] text-[var(--text-muted)] mt-3 max-w-xl leading-relaxed">
              {exp.notes}
            </p>
          </div>
          <div className="flex gap-2">
            <button className="btn text-xs"><Copy size={12} /> Duplicate</button>
            <button className="btn text-xs"><Play size={12} /> Reproduce</button>
            <button className="btn text-xs text-red-400"><Trash2 size={12} /></button>
          </div>
        </div>
      </div>

      {exp.params && (
        <div className="panel p-4">
          <div className="text-[13px] font-bold mb-3">Retrieved parameters</div>
          <div className="grid grid-cols-3 gap-3">
            {Object.entries(exp.params).map(([k, v]) => (
              <div key={k} className="metric-tile">
                <div className="metric-label">{k}</div>
                <div className="metric-value" style={{ fontSize: 20 }}>
                  {typeof v === "number" ? v.toFixed(3) : v}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {exp.metrics && (
        <div className="panel p-4">
          <div className="text-[13px] font-bold mb-3">Performance metrics</div>
          <div className="grid grid-cols-2 gap-3">
            <div className="metric-tile">
              <div className="metric-label">Spectral RMSE</div>
              <div className="metric-value text-cyan-300">{exp.metrics.rmse.toFixed(4)}</div>
              <div className="text-[10px] text-[var(--text-faint)] mt-0.5">reflectance units</div>
            </div>
            <div className="metric-tile">
              <div className="metric-label">R² (overall)</div>
              <div className="metric-value text-emerald-300">{exp.metrics.r2?.toFixed(3) ?? "—"}</div>
              <div className="text-[10px] text-[var(--text-faint)] mt-0.5">
                coefficient of determination
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="panel p-4 text-[11.5px] text-[var(--text-faint)] leading-relaxed">
        <div className="text-[12px] font-semibold text-[var(--text)] mb-1">Reproducibility</div>
        Experiments store the full biophysical parameter vector, noise model, inversion
        method, and PROSAIL configuration. Re-running an experiment re-invokes the Python
        engine with the same seed and LUT configuration to guarantee bitwise-identical
        results.
      </div>
    </>
  );
}
