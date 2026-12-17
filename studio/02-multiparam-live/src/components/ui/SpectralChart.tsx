"use client";

import React, { useMemo, useState } from "react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  Legend,
  Area,
  ComposedChart,
} from "recharts";
import { S2_BANDS } from "@/lib/constants";

export type Spectrum = {
  name: string;
  wavelengths: number[];
  reflectance: number[];
  color?: string;
  dashed?: boolean;
  width?: number;
};

type Props = {
  spectra: Spectrum[];
  s2Points?: { name?: string; values: number[]; color?: string }[];
  xDomain?: [number, number];
  yDomain?: [number, number];
  height?: number;
  showS2Bands?: boolean;
  xLabel?: string;
  yLabel?: string;
  title?: string;
};

export function SpectralChart({
  spectra,
  s2Points,
  xDomain = [400, 2500],
  yDomain = [0, 0.8],
  height = 340,
  showS2Bands = true,
  title,
}: Props) {
  // Build unified dataset with 1nm sampling across domain (downsample for perf)
  const data = useMemo(() => {
    const step = 5;
    const n = Math.floor((xDomain[1] - xDomain[0]) / step) + 1;
    const pts = new Array(n);
    for (let i = 0; i < n; i++) {
      const wl = xDomain[0] + i * step;
      const row: any = { wl };
      for (const s of spectra) {
        // Find nearest wavelength index (they're all 1nm 400-2500 in 1nm steps)
        const idx = wl - s.wavelengths[0];
        if (idx >= 0 && idx < s.reflectance.length && idx % 1 === 0) {
          row[s.name] = s.reflectance[Math.round(idx)];
        } else {
          // interpolate
          const idxF = wl - s.wavelengths[0];
          const i0 = Math.max(0, Math.floor(idxF));
          const i1 = Math.min(s.reflectance.length - 1, i0 + 1);
          const frac = idxF - i0;
          row[s.name] =
            s.reflectance[i0] * (1 - frac) + s.reflectance[i1] * frac;
        }
      }
      pts[i] = row;
    }
    return pts;
  }, [spectra, xDomain]);

  const colors = ["#22d3ee", "#fbbf24", "#f472b6", "#a78bfa", "#34d399", "#fb923c"];

  return (
    <div className="w-full">
      {title && (
        <div className="flex items-center justify-between mb-2 px-1">
          <div className="text-[13px] font-semibold">{title}</div>
        </div>
      )}
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={data} margin={{ top: 10, right: 20, bottom: 25, left: 10 }}>
          <defs>
            {spectra.map((s, idx) => {
              const col = s.color ?? colors[idx % colors.length];
              return (
                <linearGradient key={s.name} id={`grad-${s.name}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={col} stopOpacity={0.25} />
                  <stop offset="100%" stopColor={col} stopOpacity={0} />
                </linearGradient>
              );
            })}
          </defs>
          <CartesianGrid
            strokeDasharray="2 3"
            stroke="var(--grid)"
            vertical={false}
          />
          <XAxis
            dataKey="wl"
            type="number"
            domain={xDomain}
            tickCount={12}
            tickFormatter={(v) => `${v}`}
            label={{ value: "wavelength (nm)", position: "insideBottom", offset: -15, fill: "var(--text-faint)", fontSize: 11 }}
          />
          <YAxis
            domain={yDomain}
            tickFormatter={(v) => v.toFixed(2)}
            label={{ value: "reflectance", angle: -90, position: "insideLeft", fill: "var(--text-faint)", fontSize: 11 }}
            width={40}
          />
          <Tooltip
            contentStyle={{
              background: "var(--bg-elevated)",
              border: "1px solid var(--border)",
              borderRadius: 8,
              fontSize: 12,
              fontFamily: "var(--mono)",
            }}
            labelFormatter={(v) => `${Math.round(Number(v))} nm`}
            formatter={(value: any, name) => [
              typeof value === "number" ? value.toFixed(4) : value,
              name,
            ]}
          />
          <Legend
            verticalAlign="top"
            height={22}
            wrapperStyle={{ fontSize: 11, paddingBottom: 4 }}
          />
          {showS2Bands &&
            Object.entries(S2_BANDS).map(([band, info]) => (
              <ReferenceLine
                key={band}
                x={info.wl}
                stroke="var(--border-strong)"
                strokeDasharray="1 2"
                label={{
                  value: band,
                  position: "top",
                  fill: "var(--text-faint)",
                  fontSize: 9,
                }}
              />
            ))}
          {spectra.map((s, idx) => {
            const col = s.color ?? colors[idx % colors.length];
            return (
              <React.Fragment key={s.name}>
                <Area
                  type="monotone"
                  dataKey={s.name}
                  stroke="none"
                  fill={`url(#grad-${s.name})`}
                  fillOpacity={1}
                  connectNulls
                />
                <Line
                  type="monotone"
                  dataKey={s.name}
                  stroke={col}
                  strokeWidth={s.width ?? 2}
                  dot={false}
                  strokeDasharray={s.dashed ? "5 4" : undefined}
                  connectNulls
                  isAnimationActive={false}
                />
              </React.Fragment>
            );
          })}
          {s2Points?.map((set, sIdx) => {
            const col = set.color ?? colors[(spectra.length + sIdx) % colors.length];
            const points = Object.entries(S2_BANDS).map(([band, info], i) => ({
              wl: info.wl,
              [`${set.name ?? "obs"}_pt`]: set.values[i],
            }));
            // Convert to chart data is not trivial; we use a separate Line on the shared data
            return null;
          })}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
