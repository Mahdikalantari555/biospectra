"use client";
import { useEffect, useState } from "react";
import PlotlyChart from "@/components/PlotlyChart";
import { Play, Loader2 } from "lucide-react";

interface SceneData {
  stats: { ewt: { mean: number; std: number }; lai: { mean: number; std: number }; rmse: { mean: number } };
  result: { ewt: number[][] };
}

export default function TemporalAnalysis() {
  const [dates, setDates] = useState<string[]>(["2024-04-15", "2024-05-20", "2024-06-25", "2024-07-30", "2024-08-25"]);
  const [running, setRunning] = useState(false);
  const [series, setSeries] = useState<{ date: string; ewt: number; lai: number; rmse: number }[]>([]);

  const run = async () => {
    setRunning(true);
    try {
      const out: { date: string; ewt: number; lai: number; rmse: number }[] = [];
      for (let i = 0; i < dates.length; i++) {
        const res = await fetch("/api/raster/scene", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ width: 48, height: 48, seed: 42 + i * 13, lutSize: 2000, freeKeys: ["Cw", "Cab", "LAI", "Cm"] }),
        });
        const j = (await res.json()) as SceneData;
        out.push({ date: dates[i], ewt: j.stats.ewt.mean, lai: j.stats.lai.mean, rmse: j.stats.rmse.mean });
      }
      setSeries(out);
    } finally { setRunning(false); }
  };

  useEffect(() => { run(); }, []);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-extrabold text-white">تحلیل زمانی <span className="text-slate-500 text-sm font-medium">Temporal Analysis</span></h1>
          <p className="text-[12px] text-slate-400 mt-0.5">وارون‌سازی مستقل هر تاریخ (بدون منظم‌سازی زمانی در نسخه اول) • سری زمانی EWT/LAI و نقشه تغییرات</p>
        </div>
        <button className="btn btn-primary" onClick={run} disabled={running}>
          {running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} پردازش چندتاریخه
        </button>
      </div>

      <div className="panel p-3">
        <div className="panel-hd !border-0 !p-0">تاریخ‌های تصویربرداری</div>
        <div className="flex flex-wrap gap-2 mt-2">
          {dates.map((d, i) => (
            <div key={i} className="flex items-center gap-1">
              <input type="date" className="inp !w-auto mono !text-[12px]" value={d} onChange={(e) => setDates((ds) => ds.map((x, j) => (j === i ? e.target.value : x)))} />
              {i < dates.length - 1 && <span className="text-slate-600">←</span>}
            </div>
          ))}
        </div>
      </div>

      {series.length > 0 && (
        <div className="space-y-4">
          <div className="grid lg:grid-cols-2 gap-4">
            <div className="panel">
              <div className="panel-hd">سری زمانی EWT (میانگین صحنه)</div>
              <div className="p-2">
                <PlotlyChart id="temp-ewt" height={280}
                  data={[{ x: series.map((s) => s.date), y: series.map((s) => s.ewt), type: "scatter", mode: "lines+markers", name: "EWT", line: { color: "#22d3ee", width: 2.5 }, marker: { size: 9 } }]}
                  layout={{ xaxis: { title: "تاریخ" }, yaxis: { title: "EWT (g/cm²)" } }} />
              </div>
            </div>
            <div className="panel">
              <div className="panel-hd">سری زمانی LAI و RMSE</div>
              <div className="p-2">
                <PlotlyChart id="temp-lai" height={280}
                  data={[
                    { x: series.map((s) => s.date), y: series.map((s) => s.lai), type: "scatter", mode: "lines+markers", name: "LAI", line: { color: "#a3e635", width: 2.5 } },
                    { x: series.map((s) => s.date), y: series.map((s) => s.rmse), type: "scatter", mode: "lines+markers", name: "RMSE", yaxis: "y2", line: { color: "#f59e0b", width: 2 } },
                  ]}
                  layout={{ yaxis: { title: "LAI" }, yaxis2: { title: "RMSE", overlaying: "y", side: "right" } }} />
              </div>
            </div>
          </div>
          <div className="panel p-3">
            <div className="panel-hd !border-0 !p-0">جدول سری زمانی</div>
            <div className="overflow-x-auto mt-2">
              <table className="w-full text-[12px]">
                <thead><tr className="text-slate-500 border-b border-[#22314f]"><th className="text-right py-1.5">تاریخ</th><th>EWT میانگین</th><th>LAI میانگین</th><th>RMSE میانگین</th><th>ΔEWT نسبت به تاریخ قبل</th></tr></thead>
                <tbody>
                  {series.map((s, i) => (
                    <tr key={s.date} className="border-b border-[#1e293b] mono">
                      <td className="py-1.5">{s.date}</td>
                      <td className="text-center text-cyan-300">{s.ewt.toFixed(4)}</td>
                      <td className="text-center">{s.lai.toFixed(2)}</td>
                      <td className="text-center">{s.rmse.toFixed(5)}</td>
                      <td className="text-center">{i === 0 ? "—" : (s.ewt - series[i - 1].ewt >= 0 ? "+" : "") + (s.ewt - series[i - 1].ewt).toFixed(4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="text-[11px] text-slate-500 mt-2">در نسخه اول هر تاریخ مستقل وارون‌سازی می‌شود؛ منظم‌سازی زمانی به توسعه‌های بعدی موکول شده است.</div>
          </div>
        </div>
      )}
    </div>
  );
}
