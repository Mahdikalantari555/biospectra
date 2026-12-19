"use client";

import React from "react";
import { PARAM_META } from "@/lib/store";
import { cn } from "@/lib/utils";

type Props = {
  name: string;
  value: number;
  onChange: (v: number) => void;
  disabled?: boolean;
  showDescription?: boolean;
  size?: "sm" | "md";
  fixedDigits?: number;
};

export function ParameterSlider({
  name,
  value,
  onChange,
  disabled = false,
  showDescription = false,
  size = "md",
  fixedDigits,
}: Props) {
  const meta = PARAM_META[name];
  if (!meta) return null;
  const step = meta.step;
  const digits =
    fixedDigits ?? (step < 0.01 ? 4 : step < 0.1 ? 3 : step < 1 ? 2 : 1);

  const pct = ((value - meta.min) / (meta.max - meta.min)) * 100;

  return (
    <div className={cn("group", disabled && "opacity-40 pointer-events-none")}>
      <div className="flex items-baseline justify-between mb-1">
        <div className="flex items-baseline gap-1.5 min-w-0">
          <span className="text-[12px] font-semibold tracking-tight">
            {meta.label}
          </span>
          {meta.unit && (
            <span className="text-[10px] text-[var(--text-faint)]">
              {meta.unit}
            </span>
          )}
        </div>
        <input
          type="number"
          value={Number(value).toFixed(digits)}
          step={step}
          min={meta.min}
          max={meta.max}
          onChange={(e) => {
            const v = parseFloat(e.target.value);
            if (!isNaN(v))
              onChange(Math.max(meta.min, Math.min(meta.max, v)));
          }}
          className="bg-transparent text-right text-[11px] mono font-semibold w-16 outline-none border-b border-transparent focus:border-[var(--accent)] text-[var(--accent)]"
        />
      </div>
      <div className="relative">
        <div className="absolute inset-0 flex items-center pointer-events-none">
          <div
            className="h-[3px] rounded-l bg-gradient-to-r from-cyan-500/70 to-cyan-400/90"
            style={{ width: `${pct}%` }}
          />
        </div>
        <input
          type="range"
          min={meta.min}
          max={meta.max}
          step={step}
          value={value}
          onChange={(e) => onChange(parseFloat(e.target.value))}
          disabled={disabled}
          className="slider relative z-10"
          style={size === "sm" ? { height: 3 } : undefined}
        />
      </div>
      {showDescription && (
        <div className="text-[10px] text-[var(--text-faint)] mt-0.5 leading-tight">
          {meta.description}
        </div>
      )}
    </div>
  );
}
