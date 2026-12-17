"use client";
import { useEffect, useRef } from "react";

declare global { interface Window { Plotly: unknown } }

export default function PlotlyChart({
  data, layout, height = 320, id,
}: {
  data: unknown[];
  layout?: Record<string, unknown>;
  height?: number;
  id: string;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!(window as unknown as { Plotly?: unknown }).Plotly) {
        const s = document.createElement("script");
        s.src = "https://cdn.plot.ly/plotly-2.35.2.min.js";
        s.async = true;
        document.head.appendChild(s);
        await new Promise<void>((res) => { s.onload = () => res(); });
      }
      if (cancelled || !ref.current) return;
      const Plotly = (window as unknown as { Plotly: { react: (el: HTMLElement, d: unknown[], l: unknown, c?: unknown) => void } }).Plotly;
      Plotly.react(ref.current, data, {
        paper_bgcolor: "transparent",
        plot_bgcolor: "transparent",
        font: { color: "#94a3b8", family: "Vazirmatn, sans-serif", size: 11 },
        margin: { l: 48, r: 16, t: 28, b: 40 },
        xaxis: { gridcolor: "#1e293b", zerolinecolor: "#334155" },
        yaxis: { gridcolor: "#1e293b", zerolinecolor: "#334155" },
        legend: { orientation: "h", y: -0.18 },
        ...layout,
      }, { responsive: true, displaylogo: false });
    })();
    return () => { cancelled = true; };
  }, [JSON.stringify(data), JSON.stringify(layout)]);

  return <div ref={ref} id={id} style={{ height, width: "100%" }} />;
}
