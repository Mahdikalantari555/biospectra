"use client";
import React, { useEffect, useRef, useState } from "react";
import { PARAM_SPECS, ParamConfigSet, ParamKey, ParamMode, ParamVector, SPEC } from "@/lib/prosail/params";
import { api, fmt, usePoll } from "@/lib/client";

export function PageHeader({ title, subtitle, fa }: { title: string; subtitle: string; fa?: string }) {
  return (
    <header className="mb-5 border-b border-slate-300 pb-3">
      <h1 className="text-xl font-semibold tracking-tight text-slate-900">{title}</h1>
      <p className="mt-0.5 text-sm text-slate-600">{subtitle}</p>
      {fa && (
        <p dir="rtl" lang="fa" className="mt-1 text-[13px] leading-6 text-slate-500">
          {fa}
        </p>
      )}
    </header>
  );
}

export function Card({ title, right, children, className = "" }: { title?: React.ReactNode; right?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <section className={`rounded-md border border-slate-300 bg-white ${className}`}>
      {title && (
        <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-3 py-1.5">
          <h2 className="text-[11px] font-semibold uppercase tracking-wider text-slate-600">{title}</h2>
          {right}
        </div>
      )}
      <div className="p-3">{children}</div>
    </section>
  );
}

export function Btn({ variant = "default", className = "", ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "default" | "primary" | "danger" | "ghost" }) {
  const v = {
    default: "border-slate-300 bg-white text-slate-800 hover:bg-slate-100",
    primary: "border-teal-700 bg-teal-700 text-white hover:bg-teal-800",
    danger: "border-rose-300 bg-white text-rose-700 hover:bg-rose-50",
    ghost: "border-transparent text-slate-700 hover:bg-slate-100",
  }[variant];
  return <button {...p} className={`inline-flex items-center justify-center gap-1 rounded border px-3 py-1.5 text-[13px] font-medium transition disabled:cursor-not-allowed disabled:opacity-50 ${v} ${className}`} />;
}

export function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <label className="block text-[12px] text-slate-600">
      <span className="mb-0.5 block font-medium">{label}</span>
      {children}
      {hint && <span className="mt-0.5 block text-[11px] text-slate-400">{hint}</span>}
    </label>
  );
}

const inputCls = "w-full rounded border border-slate-300 bg-white px-2 py-1 font-mono text-[12.5px] text-slate-900 focus:border-teal-600 focus:outline-none";

export function Num({ value, onChange, step, min, max, className = "", disabled }: { value: number; onChange: (v: number) => void; step?: number | string; min?: number; max?: number; className?: string; disabled?: boolean }) {
  const [txt, setTxt] = useState(String(value));
  const last = useRef(value);
  useEffect(() => {
    if (value !== last.current) {
      last.current = value;
      setTxt(String(value));
    }
  }, [value]);
  return (
    <input
      type="number"
      disabled={disabled}
      className={`${inputCls} ${className}`}
      value={txt}
      step={step ?? "any"}
      min={min}
      max={max}
      onChange={(e) => {
        setTxt(e.target.value);
        const v = parseFloat(e.target.value);
        if (Number.isFinite(v)) {
          last.current = v;
          onChange(v);
        }
      }}
    />
  );
}

export function Sel<T extends string>({ value, onChange, options, className = "" }: { value: T; onChange: (v: T) => void; options: { value: T; label: string }[]; className?: string }) {
  return (
    <select className={`${inputCls} ${className}`} value={value} onChange={(e) => onChange(e.target.value as T)}>
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </select>
  );
}

export function Badge({ children, tone = "slate" }: { children: React.ReactNode; tone?: "slate" | "green" | "red" | "amber" | "blue" }) {
  const t = { slate: "bg-slate-100 text-slate-700", green: "bg-emerald-100 text-emerald-800", red: "bg-rose-100 text-rose-800", amber: "bg-amber-100 text-amber-800", blue: "bg-sky-100 text-sky-800" }[tone];
  return <span className={`inline-block rounded px-1.5 py-0.5 text-[11px] font-medium ${t}`}>{children}</span>;
}

export function Notice({ children, tone = "amber" }: { children: React.ReactNode; tone?: "amber" | "blue" | "red" }) {
  const t = { amber: "border-amber-300 bg-amber-50 text-amber-900", blue: "border-sky-300 bg-sky-50 text-sky-900", red: "border-rose-300 bg-rose-50 text-rose-900" }[tone];
  return <div className={`rounded border px-3 py-2 text-[12.5px] leading-5 ${t}`}>{children}</div>;
}

export function Progress({ value }: { value: number }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded bg-slate-200">
      <div className="h-full bg-teal-600 transition-all" style={{ width: `${Math.round(Math.min(1, Math.max(0, value)) * 100)}%` }} />
    </div>
  );
}

export function Th({ children, className = "" }: { children?: React.ReactNode; className?: string }) {
  return <th className={`border-b border-slate-300 bg-slate-50 px-2 py-1 text-left text-[11px] font-semibold uppercase tracking-wide text-slate-600 ${className}`}>{children}</th>;
}
export function Td({ children, className = "" }: { children?: React.ReactNode; className?: string }) {
  return <td className={`border-b border-slate-100 px-2 py-1 font-mono text-[12px] text-slate-800 ${className}`}>{children}</td>;
}

// ---------------------------------------------------------------- Plotly wrapper
export function Plot({ data, layout, height = 320, onClick }: { data: any[]; layout?: any; height?: number; onClick?: (e: any) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const onClickRef = useRef(onClick);
  onClickRef.current = onClick;
  useEffect(() => {
    let alive = true;
    const el = ref.current;
    import("plotly.js-dist-min").then((m) => {
      if (!alive || !el) return;
      const P = (m as any).default ?? m;
      P.react(
        el,
        data,
        {
          margin: { l: 56, r: 14, t: 28, b: 44 },
          font: { size: 11, family: "ui-sans-serif, system-ui" },
          paper_bgcolor: "rgba(0,0,0,0)",
          plot_bgcolor: "#fff",
          legend: { orientation: "h", y: -0.22 },
          height,
          ...layout,
        },
        { responsive: true, displaylogo: false },
      );
      (el as any).removeAllListeners?.("plotly_click");
      (el as any).on?.("plotly_click", (e: any) => onClickRef.current?.(e));
    });
    return () => {
      alive = false;
    };
  }, [data, layout, height]);
  useEffect(() => {
    const el = ref.current;
    return () => {
      import("plotly.js-dist-min").then((m) => ((m as any).default ?? m).purge(el));
    };
  }, []);
  return <div ref={ref} style={{ width: "100%", height }} />;
}

// ---------------------------------------------------------------- parameter configuration table
export function ParamTable({ cfg, onChange, groups = ["leaf", "canopy", "soil", "geometry"], compact = false, allowModes = true }: { cfg: ParamConfigSet; onChange: (c: ParamConfigSet) => void; groups?: string[]; compact?: boolean; allowModes?: boolean }) {
  const set = (k: ParamKey, patch: Partial<ParamConfigSet[ParamKey]>) => onChange({ ...cfg, [k]: { ...cfg[k], ...patch } });
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left">
        <thead>
          <tr>
            <Th>Parameter</Th>
            <Th>Mode</Th>
            <Th>{allowModes ? "Value / init" : "Value"}</Th>
            <Th>Min</Th>
            <Th>Max</Th>
            {!compact && <Th>Prior μ</Th>}
            {!compact && <Th>Prior σ</Th>}
          </tr>
        </thead>
        <tbody>
          {PARAM_SPECS.filter((s) => groups.includes(s.group)).map((s) => {
            const c = cfg[s.key];
            const free = c.mode !== "fixed";
            return (
              <tr key={s.key} className={free ? "bg-teal-50/40" : ""}>
                <Td className="whitespace-nowrap font-sans">
                  <div className="font-medium">{s.label}</div>
                  <div className="text-[10px] text-slate-400">
                    {s.unit} · [{s.min}, {s.max}]
                  </div>
                </Td>
                <Td>
                  <select className="rounded border border-slate-300 bg-white px-1 py-0.5 text-[12px]" value={c.mode} onChange={(e) => set(s.key, { mode: e.target.value as ParamMode })}>
                    <option value="fixed">Fixed</option>
                    <option value="bounded">Bounded</option>
                    <option value="prior">Prior</option>
                  </select>
                </Td>
                <Td className="w-24">
                  <Num value={c.value} onChange={(v) => set(s.key, { value: v })} step={(s.max - s.min) / 100} />
                </Td>
                <Td className="w-24">
                  <Num value={c.min} disabled={!free} onChange={(v) => set(s.key, { min: v })} step={(s.max - s.min) / 100} />
                </Td>
                <Td className="w-24">
                  <Num value={c.max} disabled={!free} onChange={(v) => set(s.key, { max: v })} step={(s.max - s.min) / 100} />
                </Td>
                {!compact && (
                  <Td className="w-24">
                    <Num value={c.priorMean} disabled={c.mode !== "prior"} onChange={(v) => set(s.key, { priorMean: v })} />
                  </Td>
                )}
                {!compact && (
                  <Td className="w-24">
                    <Num value={c.priorSd} disabled={c.mode !== "prior"} onChange={(v) => set(s.key, { priorSd: v })} />
                  </Td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function VectorEditor({ v, onChange, groups = ["leaf", "canopy", "soil", "geometry"] }: { v: ParamVector; onChange: (v: ParamVector) => void; groups?: string[] }) {
  return (
    <div className="grid grid-cols-2 gap-x-3 gap-y-2 sm:grid-cols-3">
      {PARAM_SPECS.filter((s) => groups.includes(s.group)).map((s) => (
        <Field key={s.key} label={`${s.key} (${s.unit})`}>
          <Num value={v[s.key]} min={s.min} max={s.max} step={(s.max - s.min) / 200} onChange={(x) => onChange({ ...v, [s.key]: Math.min(s.max, Math.max(s.min, x)) })} />
        </Field>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- jobs
export interface JobRow {
  id: number;
  type: string;
  label: string;
  status: string;
  processed: number;
  total: number;
  failed: number;
  progress: number;
  message: string;
  errors: string[] | null;
  experimentId: number | null;
  summary: any;
  createdAt: string;
  checkpoint: { present: boolean } | null;
}

export function useJobs(active = true) {
  const [jobs, setJobs] = useState<JobRow[]>([]);
  const load = async () => setJobs(await api<JobRow[]>("/api/jobs"));
  useEffect(() => {
    load().catch(() => {});
  }, []);
  const busy = jobs.some((j) => j.status === "running" || j.status === "queued");
  usePoll(load, 1200, active && busy);
  return { jobs, reload: load, busy };
}

export function JobsPanel({ jobs, reload, filter }: { jobs: JobRow[]; reload: () => Promise<void>; filter?: (j: JobRow) => boolean }) {
  const list = jobs.filter(filter ?? (() => true)).slice(0, 8);
  const act = async (id: number, action: "cancel" | "resume") => {
    await api(`/api/jobs/${id}`, { action });
    setTimeout(reload, 300);
  };
  if (!list.length) return <p className="text-[12px] text-slate-500">No jobs yet.</p>;
  return (
    <div className="space-y-2">
      {list.map((j) => (
        <div key={j.id} className="rounded border border-slate-200 p-2">
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0 truncate text-[12.5px] font-medium">
              #{j.id} · {j.label}
            </div>
            <div className="flex items-center gap-1">
              <Badge tone={j.status === "done" ? "green" : j.status === "failed" ? "red" : j.status === "running" ? "blue" : "amber"}>{j.status}</Badge>
              {(j.status === "running" || j.status === "queued") && (
                <Btn variant="danger" className="!px-2 !py-0.5 text-[11px]" onClick={() => act(j.id, "cancel")}>
                  Cancel
                </Btn>
              )}
              {(j.status === "cancelled" || j.status === "interrupted" || j.status === "failed") && (
                <Btn className="!px-2 !py-0.5 text-[11px]" onClick={() => act(j.id, "resume")}>
                  Resume
                </Btn>
              )}
            </div>
          </div>
          <div className="mt-1">
            <Progress value={j.status === "done" ? 1 : j.progress} />
          </div>
          <div className="mt-0.5 flex justify-between text-[11px] text-slate-500">
            <span>{j.message}</span>
            <span className="font-mono">
              {j.processed}/{j.total || "?"} {j.failed ? `· ${j.failed} failed` : ""}
            </span>
          </div>
          {j.errors && j.errors.length > 0 && <pre className="mt-1 max-h-20 overflow-auto rounded bg-rose-50 p-1 text-[10.5px] text-rose-800">{j.errors.slice(0, 5).join("\n")}</pre>}
        </div>
      ))}
    </div>
  );
}

export function ResultTable({ keys, values, sigma, truth }: { keys: ParamKey[]; values: Record<string, number>; sigma?: Partial<Record<ParamKey, number>>; truth?: Partial<Record<ParamKey, number>> }) {
  return (
    <table className="w-full border-collapse">
      <thead>
        <tr>
          <Th>Param</Th>
          <Th>Retrieved</Th>
          <Th>σ (Jacobian)</Th>
          {truth && <Th>True</Th>}
          {truth && <Th>Δ</Th>}
        </tr>
      </thead>
      <tbody>
        {keys.map((k) => (
          <tr key={k}>
            <Td className="font-sans font-medium">{k}</Td>
            <Td>{fmt(values[k], 4)}</Td>
            <Td>{sigma && Number.isFinite(sigma[k]) ? fmt(sigma[k]!, 4) : "∞"}</Td>
            {truth && <Td>{fmt(truth[k], 4)}</Td>}
            {truth && <Td>{fmt(values[k] - (truth[k] ?? NaN), 4)}</Td>}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
export { SPEC };
