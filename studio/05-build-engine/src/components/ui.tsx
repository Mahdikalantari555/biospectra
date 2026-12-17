"use client";

import { useId, type CSSProperties, type ReactNode } from "react";

export function Panel({
  title,
  eyebrow,
  actions,
  children,
  className = "",
  bodyClassName = "",
  tick = false,
  style,
}: {
  title?: ReactNode;
  eyebrow?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
  tick?: boolean;
  style?: CSSProperties;
}) {
  return (
    <section className={`panel fade-in ${tick ? "tick-corners" : ""} ${className}`} style={style}>
      {(title || actions || eyebrow) && (
        <header className="flex flex-wrap items-start justify-between gap-3 px-4 pt-4">
          <div className="min-w-0">
            {eyebrow && <div className="eyebrow mb-1">{eyebrow}</div>}
            {title && <h2 className="text-[14.5px] font-semibold tracking-tight">{title}</h2>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={`px-4 pb-4 ${title || actions ? "pt-3" : "pt-4"} ${bodyClassName}`}>{children}</div>
    </section>
  );
}

export function Slider({
  label,
  value,
  min,
  max,
  step,
  onChange,
  unit,
  decimals = 2,
  disabled,
  hint,
  color,
  range,
}: {
  label: ReactNode;
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (v: number) => void;
  unit?: string;
  decimals?: number;
  disabled?: boolean;
  hint?: string;
  color?: string;
  range?: [number, number];
}) {
  const pct = ((value - min) / (max - min || 1)) * 100;
  const id = useId();
  return (
    <div className="group">
      <div className="mb-1 flex items-baseline justify-between gap-2">
        <label htmlFor={id} className="text-[12.5px] font-medium" style={{ color: "var(--ink)" }}>
          {label}
        </label>
        <div className="num flex items-baseline gap-1 text-[12.5px]" style={{ color: color || "var(--accent)" }}>
          <span>{Number.isFinite(value) ? value.toFixed(decimals) : "—"}</span>
          {unit && <span className="text-[10.5px]" style={{ color: "var(--ink-3)" }}>{unit}</span>}
        </div>
      </div>
      <input
        id={id}
        type="range"
        className="slider"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        style={{ ["--fill" as string]: `${Math.max(0, Math.min(100, pct))}%` }}
        onChange={(e) => onChange(Number(e.target.value))}
      />
      {(hint || range) && (
        <div className="num mt-0.5 flex justify-between text-[10px]" style={{ color: "var(--ink-3)" }}>
          <span>{range ? range[0].toFixed(decimals) : min}</span>
          {hint && <span className="hidden xl:inline">{hint}</span>}
          <span>{range ? range[1].toFixed(decimals) : max}</span>
        </div>
      )}
    </div>
  );
}

export function NumberField({
  label,
  value,
  onChange,
  step = 1,
  min,
  max,
  unit,
  width,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  step?: number;
  min?: number;
  max?: number;
  unit?: string;
  width?: string;
}) {
  return (
    <label className="block" style={{ width }}>
      <span className="label-sm mb-1 block">
        {label}
        {unit ? <span style={{ color: "var(--ink-3)" }}> · {unit}</span> : null}
      </span>
      <input
        className="input"
        type="number"
        value={Number.isFinite(value) ? value : ""}
        step={step}
        min={min}
        max={max}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </label>
  );
}

export function Seg<T extends string | number>({
  options,
  value,
  onChange,
  size = "md",
  className = "",
}: {
  options: { value: T; label: ReactNode }[];
  value: T;
  onChange: (v: T) => void;
  size?: "sm" | "md";
  className?: string;
}) {
  return (
    <div className={`seg ${className}`} role="tablist">
      {options.map((o) => (
        <button
          key={String(o.value)}
          type="button"
          role="tab"
          aria-selected={o.value === value}
          onClick={() => onChange(o.value)}
          style={size === "sm" ? { height: 24, fontSize: 11.5, padding: "0 8px" } : undefined}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Check({
  checked,
  onChange,
  label,
  disabled,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: ReactNode;
  disabled?: boolean;
}) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-[12.5px]" style={{ color: disabled ? "var(--ink-3)" : "var(--ink)" }}>
      <input
        type="checkbox"
        className="check"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>{label}</span>
    </label>
  );
}

export function Stat({
  label,
  value,
  unit,
  sub,
  tone = "default",
}: {
  label: ReactNode;
  value: ReactNode;
  unit?: ReactNode;
  sub?: ReactNode;
  tone?: "default" | "accent" | "warm" | "danger" | "ok";
}) {
  const color =
    tone === "accent" ? "var(--accent)" : tone === "warm" ? "var(--accent-2)" : tone === "danger" ? "var(--danger)" : tone === "ok" ? "var(--ok)" : "var(--ink)";
  return (
    <div className="panel-flat px-3.5 py-3">
      <div className="eyebrow" style={{ fontSize: 9.5 }}>{label}</div>
      <div className="num mt-1.5 flex items-baseline gap-1.5">
        <span className="text-[22px] font-semibold leading-none" style={{ color }}>{value}</span>
        {unit && <span className="text-[11px]" style={{ color: "var(--ink-3)" }}>{unit}</span>}
      </div>
      {sub && <div className="mt-1.5 text-[11px]" style={{ color: "var(--ink-2)" }}>{sub}</div>}
    </div>
  );
}

export function ScanBar({ label }: { label?: string }) {
  return (
    <div className="fade-in">
      {label && <div className="mb-2 text-[12px]" style={{ color: "var(--ink-2)" }}>{label}</div>}
      <div className="scan" />
    </div>
  );
}

export function ErrorBanner({ message, onClose }: { message: string; onClose?: () => void }) {
  return (
    <div
      role="alert"
      className="fade-in flex items-start justify-between gap-3 rounded-xl px-4 py-3 text-[12.5px]"
      style={{ background: "var(--danger-soft)", border: "1px solid color-mix(in oklab, var(--danger) 40%, transparent)", color: "var(--ink)" }}
    >
      <span className="leading-relaxed">{message}</span>
      {onClose && (
        <button type="button" className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Dismiss">
          ✕
        </button>
      )}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="grid place-items-center rounded-xl border border-dashed px-6 py-12 text-center" style={{ borderColor: "var(--line-2)" }}>
      <div>
        <div className="text-[14px] font-semibold">{title}</div>
        {children && <div className="mt-1.5 text-[12.5px]" style={{ color: "var(--ink-2)" }}>{children}</div>}
      </div>
    </div>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="mono rounded px-1.5 py-0.5 text-[10.5px]" style={{ border: "1px solid var(--line-2)", color: "var(--ink-2)", background: "var(--bg-2)" }}>
      {children}
    </kbd>
  );
}
