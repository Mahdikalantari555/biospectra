import React from "react";
import { cn } from "../utils/cn";

export function Card({ title, subtitle, icon, actions, children, className, glow }: {
  title?: React.ReactNode; subtitle?: React.ReactNode; icon?: React.ReactNode;
  actions?: React.ReactNode; children: React.ReactNode; className?: string; glow?: boolean;
}) {
  return (
    <section className={cn("card card-hover", glow && "shadow-[0_0_40px_-12px_rgba(74,222,128,0.25)]", className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-line/70 px-4 py-3 sm:px-5">
          <div className="flex items-center gap-2.5">
            {icon && <span className="text-brand">{icon}</span>}
            <div>
              <h3 className="text-[15px] font-bold text-ink">{title}</h3>
              {subtitle && <p className="mt-0.5 text-[11.5px] leading-5 text-muted">{subtitle}</p>}
            </div>
          </div>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className="px-4 py-4 sm:px-5">{children}</div>
    </section>
  );
}

export function Badge({ tone = "info", children, className }: {
  tone?: "pass" | "warn" | "fail" | "info" | "brand" | "neutral";
  children: React.ReactNode; className?: string;
}) {
  const tones = {
    pass: "bg-emerald-500/12 text-emerald-300 border-emerald-500/30",
    warn: "bg-amber-500/12 text-amber-300 border-amber-500/30",
    fail: "bg-rose-500/12 text-rose-300 border-rose-500/30",
    info: "bg-sky-500/12 text-sky-300 border-sky-500/30",
    brand: "bg-lime-500/12 text-lime-300 border-lime-500/30",
    neutral: "bg-slate-500/10 text-slate-300 border-slate-500/25",
  };
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium", tones[tone], className)}>
      {children}
    </span>
  );
}

export function Stat({ label, value, unit, sub, tone = "brand", big }: {
  label: React.ReactNode; value: React.ReactNode; unit?: string; sub?: React.ReactNode;
  tone?: "brand" | "sky" | "amber" | "rose" | "violet" | "ink" | "lime"; big?: boolean;
}) {
  const colors = {
    brand: "text-brand", sky: "text-sky", amber: "text-amber", rose: "text-rose",
    violet: "text-violet", ink: "text-ink", lime: "text-lime",
  };
  return (
    <div className="rounded-xl border border-line bg-panel2/60 px-3.5 py-3">
      <div className="text-[11px] text-muted">{label}</div>
      <div className={cn("num mt-1 font-bold leading-none", colors[tone], big ? "text-[26px]" : "text-[20px]")}>
        {value}
        {unit && <span className="mr-1 text-[11px] font-normal text-muted" dir="ltr"> {unit}</span>}
      </div>
      {sub && <div className="mt-1.5 text-[10.5px] leading-4 text-faint">{sub}</div>}
    </div>
  );
}

export function Toggle({ checked, onChange, label, hint }: {
  checked: boolean; onChange: (v: boolean) => void; label: React.ReactNode; hint?: string;
}) {
  return (
    <button
      type="button"
      onClick={() => onChange(!checked)}
      className="group flex w-full items-center justify-between gap-3 rounded-lg px-1 py-1.5 text-right hover:bg-panel3/50"
      title={hint}
    >
      <span className={cn("text-[12.5px] transition-colors", checked ? "text-ink" : "text-muted")}>{label}</span>
      <span className={cn("relative h-[18px] w-8 shrink-0 rounded-full border transition-colors", checked ? "border-brand/60 bg-brand/25" : "border-line2 bg-panel2")}>
        <span className={cn("absolute top-[2px] h-[12px] w-[12px] rounded-full transition-all", checked ? "right-[17px] bg-brand" : "right-[3px] bg-faint")} />
      </span>
    </button>
  );
}

export function Slider({ label, value, min, max, step, onChange, unit, digits = 2, color = "", hint }: {
  label: React.ReactNode; value: number; min: number; max: number; step: number;
  onChange: (v: number) => void; unit?: string; digits?: number; color?: string; hint?: string;
}) {
  return (
    <div className="px-1 py-1" title={hint}>
      <div className="mb-1 flex items-baseline justify-between gap-2">
        <span className="text-[12px] text-muted">{label}</span>
        <span className="num text-[12px] font-semibold text-ink">
          {value.toFixed(digits)}
          {unit && <span className="mr-0.5 text-[10px] font-normal text-faint">{unit}</span>}
        </span>
      </div>
      <input
        type="range" className={cn("w-full", color)}
        min={min} max={max} step={step} value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))}
      />
    </div>
  );
}

export function Progress({ frac, label }: { frac: number; label?: string }) {
  return (
    <div className="w-full">
      {label && <div className="mb-1 flex justify-between text-[11px] text-muted"><span>{label}</span><span className="num">{Math.round(frac * 100)}٪</span></div>}
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-panel2">
        <div className="h-full rounded-full bg-gradient-to-l from-brand to-lime transition-all duration-200" style={{ width: `${Math.min(100, Math.max(2, frac * 100))}%` }} />
      </div>
    </div>
  );
}

export function Th({ children, className, colSpan, rowSpan, align, dir }: { children?: React.ReactNode; className?: string; colSpan?: number; rowSpan?: number; align?: "center" | "right"; dir?: "ltr" | "rtl" }) {
  return <th colSpan={colSpan} rowSpan={rowSpan} dir={dir} className={cn("whitespace-nowrap border-b border-line px-2.5 py-2 text-right text-[11.5px] font-semibold text-muted", align === "center" && "text-center", className)}>{children}</th>;
}
export function Td({ children, className, mono, colSpan, dir }: { children?: React.ReactNode; className?: string; mono?: boolean; colSpan?: number; dir?: "ltr" | "rtl" }) {
  return <td colSpan={colSpan} dir={dir} className={cn("whitespace-nowrap border-b border-line/50 px-2.5 py-1.5 text-[12px] text-ink/90", mono && "num", className)}>{children}</td>;
}

export function Group({ title, children, defaultOpen = true, color = "text-brand" }: {
  title: React.ReactNode; children: React.ReactNode; defaultOpen?: boolean; color?: string;
}) {
  const [open, setOpen] = React.useState(defaultOpen);
  return (
    <div className="overflow-hidden rounded-xl border border-line bg-panel/60">
      <button className="flex w-full items-center justify-between px-3.5 py-2.5 text-right hover:bg-panel3/40" onClick={() => setOpen(!open)}>
        <span className={cn("text-[13px] font-bold", color)}>{title}</span>
        <span className={cn("text-faint transition-transform", open ? "rotate-180" : "")}>▾</span>
      </button>
      {open && <div className="border-t border-line/60 px-2.5 py-2">{children}</div>}
    </div>
  );
}

export function Chip({ active, onClick, children, color }: {
  active?: boolean; onClick?: () => void; children: React.ReactNode; color?: string;
}) {
  return (
    <button
      type="button" onClick={onClick}
      className={cn(
        "rounded-full border px-3 py-1 text-[11.5px] font-medium transition-all",
        active ? "border-brand/60 bg-brand/15 text-brand" : "border-line bg-panel2/60 text-muted hover:border-line2 hover:text-ink",
      )}
      style={active && color ? { borderColor: color, color, background: color + "1f" } : undefined}
    >
      {children}
    </button>
  );
}

export function Note({ children, tone = "info" }: { children: React.ReactNode; tone?: "info" | "warn" | "good" }) {
  const tones = {
    info: "border-sky-500/25 bg-sky-500/6 text-sky-100/90",
    warn: "border-amber-500/25 bg-amber-500/6 text-amber-100/90",
    good: "border-emerald-500/25 bg-emerald-500/6 text-emerald-100/90",
  };
  return <div className={cn("rounded-lg border px-3.5 py-2.5 text-[12px] leading-6", tones[tone])}>{children}</div>;
}

export function Verdict({ pass, label }: { pass: boolean; label?: string }) {
  return (
    <Badge tone={pass ? "pass" : "fail"}>
      <span className="text-[12px]">{pass ? "✓" : "✗"}</span>
      {label ?? (pass ? "PASS" : "FAIL")}
    </Badge>
  );
}
