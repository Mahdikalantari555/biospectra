"use client";
import type { ReactNode } from "react";
import { PARAM_DEFS, type ProsailParams } from "@/lib/prosail";

export function Panel({ title, sub, right, children, className = "" }: {
  title: string; sub?: string; right?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={`panel p-4 fade-up ${className}`}>
      <header className="flex items-start gap-3 mb-3">
        <div className="min-w-0">
          <h2 className="panel-title">{title}</h2>
          {sub && <p className="text-[11.5px] mt-0.5" style={{ color: "var(--faint)" }}>{sub}</p>}
        </div>
        {right && <div className="ml-auto flex items-center gap-2 shrink-0">{right}</div>}
      </header>
      {children}
    </section>
  );
}

export function SliderRow({ k, value, onChange, disabled }: {
  k: keyof ProsailParams; value: number; onChange: (v: number) => void; disabled?: boolean;
}) {
  const d = PARAM_DEFS[k];
  return (
    <div className={disabled ? "opacity-40 pointer-events-none" : ""}>
      <div className="flex items-baseline gap-2">
        <label className="mono text-[11px] font-medium" style={{ color: "var(--text)" }}>{d.label}</label>
        <span className="text-[10px]" style={{ color: "var(--faint)" }}>{d.unit}</span>
        <span className="mono ml-auto text-[11.5px]" style={{ color: "var(--accent)" }}>
          {value < 0.01 && value > 0 ? value.toFixed(3) : value < 1 ? value.toFixed(2) : value.toFixed(1)}
        </span>
      </div>
      <input
        type="range" min={d.min} max={d.max} step={d.step} value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))}
        aria-label={d.label}
      />
      <div className="flex justify-between mono text-[9px]" style={{ color: "var(--faint)" }}>
        <span>{d.min}</span><span>{d.max}</span>
      </div>
    </div>
  );
}

export function Stat({ label, value, unit, accent }: { label: string; value: string; unit?: string; accent?: boolean }) {
  return (
    <div className="panel-flat px-3 py-2.5">
      <div className="panel-title !text-[9.5px]">{label}</div>
      <div className="mono text-[17px] font-medium mt-0.5" style={{ color: accent ? "var(--accent)" : "var(--text)" }}>
        {value}
        {unit && <span className="text-[10.5px] ml-1" style={{ color: "var(--faint)" }}>{unit}</span>}
      </div>
    </div>
  );
}

export function ProgressBar({ frac, label }: { frac: number; label?: string }) {
  return (
    <div>
      <div className="flex justify-between mono text-[10.5px] mb-1.5" style={{ color: "var(--muted)" }}>
        <span>{label ?? "Processing"}</span><span>{Math.round(frac * 100)}%</span>
      </div>
      <div className="h-[5px] rounded-full overflow-hidden" style={{ background: "var(--border-soft)" }}>
        <div
          className="h-full rounded-full transition-all duration-150"
          style={{ width: `${Math.round(frac * 100)}%`, background: "linear-gradient(90deg, var(--accent), var(--accent-2))" }}
        />
      </div>
    </div>
  );
}

export function fmt(n: number, digits = 3): string {
  if (!Number.isFinite(n)) return "—";
  return n.toFixed(digits);
}

export function downloadFile(name: string, content: string, type = "application/json") {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = name; a.click();
  URL.revokeObjectURL(url);
}
