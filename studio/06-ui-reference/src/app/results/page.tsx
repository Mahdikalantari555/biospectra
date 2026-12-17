"use client";
import { useEffect, useState } from "react";
import HeatmapCanvas from "@/components/HeatmapCanvas";
import PlotlyChart from "@/components/PlotlyChart";
import { Play, Loader2 } from "lucide-react";

interface SceneData {
  result: { ewt: number[][]; lai: number[][]; cab: number[][]; cm: number[][]; rmse: number[][] };
  truth: { Cw: number[][]; LAI: number[][] };
  stats: { ewt: { min: number; max: number; mean: number; std: number }; rmse: { min: number; max: number; mean: number; std: number } };
}

export default function ResultsExplorer() {
  const [seed, setSeed] = useState(42);
  const [running, setRunning] = useState(false);
  const [data, setData] = useState<SceneData | null>(null);
  const [sel, setSel] = useState<{ x: number; y: number } | null>(null);

  const load = async () => {
    setRunning(true);
    try {
      const res = await fetch("/api/raster/scene", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ width: 64, height: 64, seed, lutSize: 3000, freeKeys: ["Cw", "Cab", "LAI", "Cm"] }),
      });
      setData(await res.json());
    } finally { setRunning(false); }
  };

  useEffect(() => { load(); }, []);

  const scatter = data && sel ? { t: data.truth.Cw[sel.y][sel.x], e: data.result.ewt[sel.y][sel.x] } : null;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-extrabold text-white">کاوشگر نتایج <span className="text-slate-500 text-sm font-medium">Results Explorer</span></h1>
          <p className="text-[12px] text-slate-400 mt-0.5">نقشه‌های مکانی EWT/LAI/Cab/Cm/RMSE • انتخاب پیکسل و به‌روزرسانی طیف و وارون‌سازی</p>
        </div>
        <div className="flex gap-2 items-center">
          <input type="number" className="inp !w-24 mono" value={seed} onChange={(e) => setSeed(Number(e.target.value))} />
          <button className="btn btn-primary" onClick={load} disabled={running}>
            {running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} بارگذاری صحنه
          </button>
        </div>
      </div>

      {running && !data && <div className="panel p-10 text-center text-slate-500">در حال پردازش…</div>}
      {data && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            {[
              { l: "EWT میانگین", v: data.stats.ewt.mean.toFixed(4), u: "g/cm²" },
              { l: "EWT بازه", v: `${data.stats.ewt.min.toFixed(3)}–${data.stats.ewt.max.toFixed(3)}`, u: "g/cm²" },
              { l: "RMSE میانگین", v: data.stats.rmse.mean.toFixed(5), u: "reflectance" },
              { l: "پیکسل انتخاب‌شده", v: sel ? `(${sel.x}, ${sel.y})` : "—", u: "" },
            ].map((k) => (
              <div key={k.l} className="panel p-3">
                <div className="text-[11px] text-slate-500">{k.l}</div>
                <div className="kpi-num !text-lg">{k.v} <span className="text-[10px] text-slate-500">{k.u}</span></div>
              </div>
            ))}
          </div>

          <div className="grid lg:grid-cols-2 gap-4">
            <div className="panel p-3">
              <HeatmapCanvas data={data.result.ewt} title="نقشه EWT" unit="g/cm²" selected={sel} onPick={(x, y) => setSel({ x, y })} />
            </div>
            <div className="panel p-3">
              <HeatmapCanvas data={data.result.rmse} title="نقشه RMSE" selected={sel} />
            </div>
          </div>
          <div className="grid lg:grid-cols-2 gap-4">
            <div className="panel p-3"><HeatmapCanvas data={data.result.lai} title="نقشه LAI" unit="m²/m²" /></div>
            <div className="panel p-3"><HeatmapCanvas data={data.result.cab} title="نقشه Cab" unit="µg/cm²" /></div>
          </div>

          <div className="grid lg:grid-cols-2 gap-4">
            <div className="panel">
              <div className="panel-hd">مقایسه واقعی vs بازیابی (پیکسل انتخاب‌شده)</div>
              <div className="p-2">
                {scatter ? (
                  <PlotlyChart id="res-scatter" height={260}
                    data={[
                      { x: [scatter.t], y: [scatter.t], type: "scatter", mode: "lines", name: "۱:۱", line: { color: "#64748b", dash: "dash" } },
                      { x: [scatter.t], y: [scatter.e], type: "scatter", mode: "markers", name: "بازیابی", marker: { color: "#22d3ee", size: 14 } },
                    ]}
                    layout={{ xaxis: { title: "EWT واقعی" }, yaxis: { title: "EWT بازیابی" } }} />
                ) : <div className="text-center text-slate-600 text-xs py-14">پیکسلی را از نقشه انتخاب کنید</div>}
              </div>
            </div>
            <div className="panel">
              <div className="panel-hd">توزیع EWT روی صحنه</div>
              <div className="p-2">
                <PlotlyChart id="res-hist" height={260}
                  data={[{ x: data.result.ewt.flat(), type: "histogram", name: "EWT", marker: { color: "#22d3ee" } }]}
                  layout={{ xaxis: { title: "EWT (g/cm²)" }, yaxis: { title: "تعداد پیکسل" } }} />
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
