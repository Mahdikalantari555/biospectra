"use client";

import React, { useEffect, useRef } from "react";
import type { Config, Data, Layout } from "plotly.js";

interface PlotlyChartProps {
  data: Data[];
  layout?: Partial<Layout>;
  config?: Partial<Config>;
  height?: number;
  className?: string;
}

type PlotlyModule = {
  newPlot: (
    root: HTMLElement,
    data: Data[],
    layout?: Partial<Layout>,
    config?: Partial<Config>
  ) => Promise<void>;
  react: (
    root: HTMLElement,
    data: Data[],
    layout?: Partial<Layout>,
    config?: Partial<Config>
  ) => Promise<void>;
  purge: (root: HTMLElement) => void;
  Plots: { resize: (root: HTMLElement) => void };
};

let plotlyPromise: Promise<PlotlyModule> | null = null;
function loadPlotly(): Promise<PlotlyModule> {
  if (!plotlyPromise) {
    plotlyPromise = import("plotly.js-dist-min").then(
      (mod) => (mod.default ?? mod) as unknown as PlotlyModule
    );
  }
  return plotlyPromise;
}

export function PlotlyChart({
  data,
  layout,
  config,
  height = 290,
  className = "",
}: PlotlyChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const initializedRef = useRef(false);

  useEffect(() => {
    let cancelled = false;
    const el = containerRef.current;
    if (!el) return;

    const mergedLayout: Partial<Layout> = {
      autosize: true,
      height,
      margin: { t: 28, r: 18, b: 42, l: 52 },
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "#fbfcfd",
      font: {
        family: "IBM Plex Mono, Vazirmatn, monospace",
        size: 11,
        color: "#334155",
      },
      xaxis: {
        gridcolor: "#e6edf3",
        zerolinecolor: "#cbd5e1",
        linecolor: "#cbd5e1",
        ...(layout?.xaxis ?? {}),
      },
      yaxis: {
        gridcolor: "#e6edf3",
        zerolinecolor: "#cbd5e1",
        linecolor: "#cbd5e1",
        ...(layout?.yaxis ?? {}),
      },
      legend: {
        orientation: "h",
        y: 1.13,
        x: 0,
        font: { size: 10 },
        ...(layout?.legend ?? {}),
      },
      ...layout,
    };

    const mergedConfig: Partial<Config> = {
      displaylogo: false,
      responsive: true,
      modeBarButtonsToRemove: [
        "select2d",
        "lasso2d",
        "autoScale2d",
        "hoverClosestCartesian",
        "hoverCompareCartesian",
      ],
      ...config,
    };

    loadPlotly().then((Plotly) => {
      if (cancelled || !containerRef.current) return;
      if (initializedRef.current) {
        Plotly.react(containerRef.current, data, mergedLayout, mergedConfig);
      } else {
        Plotly.newPlot(containerRef.current, data, mergedLayout, mergedConfig);
        initializedRef.current = true;
      }
    });

    const ro = new ResizeObserver(() => {
      if (containerRef.current && initializedRef.current) {
        loadPlotly().then((Plotly) => {
          if (containerRef.current) Plotly.Plots.resize(containerRef.current);
        });
      }
    });
    ro.observe(el);

    return () => {
      cancelled = true;
      ro.disconnect();
    };
  }, [data, layout, config, height]);

  useEffect(() => {
    const el = containerRef.current;
    return () => {
      if (el) {
        loadPlotly().then((Plotly) => {
          try {
            Plotly.purge(el);
          } catch {
            // ignore unmount purge edge cases
          }
        });
      }
      initializedRef.current = false;
    };
  }, []);

  return (
    <div
      ref={containerRef}
      dir="ltr"
      className={`w-full overflow-hidden ${className}`}
      style={{ minHeight: height }}
    />
  );
}
