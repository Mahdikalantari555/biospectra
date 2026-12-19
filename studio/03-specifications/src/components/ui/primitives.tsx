"use client";

import React from "react";
import { cn } from "@/lib/utils";

export function Panel({
  className,
  children,
}: {
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div
      className={cn(
        "rounded-lg border border-slate-200/90 bg-white shadow-[0_1px_2px_rgba(15,23,42,0.04)]",
        className
      )}
    >
      {children}
    </div>
  );
}

export function PanelHeader({
  title,
  subtitle,
  action,
  className,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex items-center justify-between gap-3 border-b border-slate-100 px-4 py-3",
        className
      )}
    >
      <div className="min-w-0">
        <h3 className="truncate text-sm font-semibold text-slate-900">{title}</h3>
        {subtitle && (
          <p className="mt-0.5 truncate text-[11px] text-slate-500">{subtitle}</p>
        )}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}

export function Button({
  variant = "default",
  size = "md",
  className,
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "default" | "outline" | "ghost" | "danger" | "secondary";
  size?: "sm" | "md" | "lg";
}) {
  const styles = {
    default:
      "bg-teal-700 text-white hover:bg-teal-800 border border-teal-800/30 shadow-xs",
    secondary:
      "bg-slate-800 text-white hover:bg-slate-900 border border-slate-900/20",
    outline:
      "bg-white text-slate-700 border border-slate-300 hover:bg-slate-50 hover:text-slate-900",
    ghost: "text-slate-600 hover:bg-slate-100 hover:text-slate-900 border border-transparent",
    danger:
      "bg-rose-600 text-white hover:bg-rose-700 border border-rose-700/20",
  }[variant];

  const sizes = {
    sm: "h-7 px-2.5 text-xs gap-1.5 rounded-md",
    md: "h-8.5 px-3.5 text-xs font-medium gap-1.5 rounded-md",
    lg: "h-10 px-4 text-sm font-medium gap-2 rounded-md",
  }[size];

  return (
    <button
      className={cn(
        "inline-flex cursor-pointer items-center justify-center whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        styles,
        sizes,
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export function Badge({
  tone = "slate",
  className,
  children,
}: {
  tone?: "slate" | "teal" | "blue" | "amber" | "rose" | "emerald";
  className?: string;
  children: React.ReactNode;
}) {
  const map = {
    slate: "bg-slate-100 text-slate-700 border-slate-200",
    teal: "bg-teal-50 text-teal-800 border-teal-200",
    blue: "bg-blue-50 text-blue-800 border-blue-200",
    amber: "bg-amber-50 text-amber-800 border-amber-200",
    rose: "bg-rose-50 text-rose-800 border-rose-200",
    emerald: "bg-emerald-50 text-emerald-800 border-emerald-200",
  }[tone];

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] font-medium whitespace-nowrap",
        map,
        className
      )}
    >
      {children}
    </span>
  );
}

export function Input({
  className,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        "h-8 w-full rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600 disabled:bg-slate-100",
        className
      )}
      {...props}
    />
  );
}

export function Select({
  className,
  children,
  ...props
}: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cn(
        "h-8 w-full cursor-pointer rounded-md border border-slate-300 bg-white px-2 text-xs text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-1 focus:ring-teal-600",
        className
      )}
      {...props}
    >
      {children}
    </select>
  );
}

export function MetricTile({
  label,
  value,
  unit,
  sublabel,
  tone = "slate",
}: {
  label: string;
  value: string;
  unit?: string;
  sublabel?: string;
  tone?: "slate" | "teal" | "blue" | "amber" | "rose";
}) {
  const accent = {
    slate: "border-t-slate-400",
    teal: "border-t-teal-600",
    blue: "border-t-blue-600",
    amber: "border-t-amber-600",
    rose: "border-t-rose-600",
  }[tone];

  return (
    <div
      className={cn(
        "rounded-lg border border-slate-200/90 border-t-2 bg-white px-3.5 py-2.5 shadow-[0_1px_2px_rgba(15,23,42,0.03)]",
        accent
      )}
    >
      <div className="text-[11px] font-medium text-slate-500">{label}</div>
      <div className="mt-1 flex items-baseline gap-1.5" dir="ltr">
        <span className="font-mono text-lg font-semibold tracking-tight text-slate-900 tabular-nums">
          {value}
        </span>
        {unit && <span className="font-mono text-[10px] text-slate-500">{unit}</span>}
      </div>
      {sublabel && (
        <div className="mt-0.5 truncate text-[10px] text-slate-400">{sublabel}</div>
      )}
    </div>
  );
}
