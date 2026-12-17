"use client";
import { useMemo, useState } from "react";
import PlotlyChart from "@/components/PlotlyChart";
import { SPEC_MAP, type ParamKey } from "@/lib/prosail/types";
import { Play, Loader2, Download } from "lucide-react";

type Algo = "nlls" | "de" | "da" | "lut" | "hybrid";
const ALGOS: { id: Algo; label: string }[] = [
  { id: "nlls", label: "NLLS (Nelder-Mead)" },
  { id: "de", label: "Differential Evolution" },
  { id: "da", label: "Dual Annealing" },
  { id: "lut", label: "LUT" },
  { id: "hybrid", label: "Hybrid (LUT+NLLS)" },
];

interface RunData {
  truth: Record<string, number>[];
  noisy: number[][];
  results: Record<string, { metrics: Record<string, { mae: number; rmse: number; bias: number; relErr: number; successRate: number }>; meanRmse: number; details: { truth: number[]; est: number[] }[] }>;
  freeKeys: string[];
}

export default function SyntheticLab() {
  const [n, setN] = useState(24);
  const [method, setMethod] = useState<"random" | "grid" | "lhs">("lhs");
  const [seed, setSeed] = useState(42);
  const [noise, setNoise] = useState(0.005);
  const [freeKeys, setFreeKeys] = useState<ParamKey[]>(["Cw", "Cab", "LAI", "Cm"]);
  const [ranges, setRanges] = useState<Record<string, { min: number; max: number }>>({
    Cw: { min: 0.005, max: 0.05 }, Cab: { min: 10, max: 80 }, LAI: { min: 1, max: 6 }, Cm: { min: 0.003, max: 0.02 },
  });
  const [algos, setAlgos] = useState<Algo[]>(["hybrid", "nlls", "lut"]);
  const [running, setRunning] = useState(false);
  const [data, setData] = useState<RunData | null>(null);
  const [focusParam, setFocusParam] = useState<ParamKey>("Cw");

  const toggle = (k: ParamKey) =>
    setFreeKeys((f) => (f.includes(k) ? f.filter((x) => x !== k) : [...f, k]));
  const toggleAlgo = (a: Algo) =>
    setAlgos((f) => (f.includes(a) ? f.filter((x) => x !== a) : [...f, a]));

  const run = async () => {
    setRunning(true);
    try {
      const res = await fetch("/api/synthetic/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ n, method, seed, noiseSigma: noise, freeKeys, ranges, algorithms: algos, maxIter: 250, lutSize: 2000 }),
      });
      const j = await res.json();
      setData(j);
    } finally { setRunning(false); }
  };

  const scatter = useMemo(() => {
    if (!data) return null;
    const algo = algos[0];
    const r = data.results[algo];
    if (!r) return null;
    const m = r.metrics[focusParam];
    return { m, algo };
  }, [data, algos, focusParam]);

  const downloadCSV = () => {
    if (!data) return;
    const algo = algos[0];
    const rows = ["sample," + data.freeKeys.join(",")];
    data.truth.forEach((t, i) => rows.push([i, ...data.freeKeys.map((k) => t[k])].join(",")));
    const blob = new Blob([rows.join("\n")], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `synthetic-truth-${algo}.csv`;
    a.click();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-extrabold text-white">آزمایشگاه مصنوعی <span className="text-slate-500 text-sm font-medium">Synthetic Lab</span></h1>
          <p className="text-[12px] text-slate-400 mt-0.5">تولید داده با PROSAIL، افزودن نویز، وارون‌سازی و ارزیابی بازیابی با مقادیر واقعی</p>
        </div>
        <div className="flex gap-2">
          <button className="btn" onClick={downloadCSV} disabled={!data}><Download size={14} /> CSV</button>
          <button className="btn btn-primary" onClick={run} disabled={running || freeKeys.length === 0}>
            {running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} اجرای آزمایش
          </button>
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        <div className="panel p-3 space-y-3">
          <div className="panel-hd !border-0 !p-0">تنظیمات نمونه‌گیری</div>
          <div className="grid grid-cols-2 gap-2">
            <div><span className="lbl">تعداد نمونه</span><input type="number" className="inp mono" value={n} onChange={(e) => setN(Number(e.target.value))} /></div>
            <div><span className="lbl">Seed</span><input type="number" className="inp mono" value={seed} onChange={(e) => setSeed(Number(e.target.value))} /></div>
          </div>
          <div><span className="lbl">روش نمونه‌گیری</span>
            <select className="sel" value={method} onChange={(e) => setMethod(e.target.value as typeof method)}>
              <option value="random">Random</option><option value="grid">Grid</option><option value="lhs">Latin Hypercube</option>
            </select>
          </div>
          <div>
            <div className="flex justify-between"><span className="lbl">نویز σ</span><span className="mono text-[11px] text-cyan-300">{noise.toFixed(4)}</span></div>
            <input type="range" min={0} max={0.02} step={0.001} value={noise} onChange={(e) => setNoise(Number(e.target.value))} className="w-full" />
          </div>
          <div>
            <span className="lbl">پارامترهای آزاد (Free)</span>
            <div className="flex flex-wrap gap-1.5">
              {(Object.keys(SPEC_MAP) as ParamKey[]).map((k) => (
                <button key={k} onClick={() => toggle(k)} className={`tag mono cursor-pointer ${freeKeys.includes(k) ? "!bg-cyan-500/20 !text-cyan-300 !border-cyan-500/50" : ""}`}>
                  {k}
                </button>
              ))}
            </div>
          </div>
          <div className="space-y-1.5">
            {freeKeys.map((k) => (
              <div key={k} className="grid grid-cols-[52px_1fr_1fr] gap-1.5 items-center text-[11px]">
                <span className="mono text-slate-300">{k}</span>
                <input type="number" step="any" className="inp !py-1 mono !text-[11px]" value={ranges[k]?.min ?? SPEC_MAP[k].min}
                  onChange={(e) => setRanges((r) => ({ ...r, [k]: { min: Number(e.target.value), max: r[k]?.max ?? SPEC_MAP[k].max } }))} />
                <input type="number" step="any" className="inp !py-1 mono !text-[11px]" value={ranges[k]?.max ?? SPEC_MAP[k].max}
                  onChange={(e) => setRanges((r) => ({ ...r, [k]: { min: r[k]?.min ?? SPEC_MAP[k].min, max: Number(e.target.value) } }))} />
              </div>
            ))}
          </div>
          <div>
            <span className="lbl">الگوریتم‌ها</span>
            <div className="flex flex-wrap gap-1.5">
              {ALGOS.map((a) => (
                <button key={a.id} onClick={() => toggleAlgo(a.id)} className={`tag cursor-pointer ${algos.includes(a.id) ? "!bg-lime-500/20 !text-lime-300 !border-lime-500/50" : ""}`}>
                  {a.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="lg:col-span-2 space-y-4">
          <div className="panel">
            <div className="panel-hd flex items-center justify-between">
              <span>مقایسه الگوریتم‌ها — معیارهای بازیابی</span>
              <span className="tag">MAE • RMSE • Bias • RelErr • Success</span>
            </div>
            <div className="p-3 overflow-x-auto">
              {!data && <div className="text-center text-slate-500 text-sm py-10">هنوز اجرا نشده است — تنظیمات را انتخاب و «اجرای آزمایش» را بزنید.</div>}
              {data && (
                <table className="w-full text-[12px]">
                  <thead>
                    <tr className="text-slate-500 border-b border-[#22314f]">
                      <th className="text-right py-2">الگوریتم</th>
                      {data.freeKeys.map((k) => <th key={k} className="text-center mono">{k} MAE / RMSE</th>)}
                      <th className="text-center">میانگین RMSE طیفی</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(data.results).map(([algo, r]) => (
                      <tr key={algo} className="border-b border-[#1e293b]">
                        <td className="py-2 font-bold text-slate-200">{algo.toUpperCase()}</td>
                        {data.freeKeys.map((k) => {
                          const m = r.metrics[k];
                          return <td key={k} className="text-center mono">{m.mae.toFixed(4)} / {m.rmse.toFixed(4)}</td>;
                        })}
                        <td className="text-center mono text-cyan-300">{r.meanRmse.toFixed(5)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>

          <div className="grid md:grid-cols-2 gap-4">
            <div className="panel">
              <div className="panel-hd flex items-center justify-between">
                <span>واقعی vs بازیابی‌شده</span>
                <select className="sel !w-auto !py-1 !text-[11px]" value={focusParam} onChange={(e) => setFocusParam(e.target.value as ParamKey)}>
                  {data?.freeKeys.map((k) => <option key={k} value={k}>{k}</option>)}
                </select>
              </div>
              <div className="p-2">
                {data && scatter ? (
                  <PlotlyChart id="syn-scatter" height={280}
                    data={[
                      { x: data.truth.map((t) => t[focusParam]), y: data.truth.map((t) => t[focusParam]), type: "scatter", mode: "lines", name: "خط ۱:۱", line: { color: "#64748b", dash: "dash" } },
                      { x: data.truth.map((t) => t[focusParam]), y: data.results[algos[0]]?.details?.[data.freeKeys.indexOf(focusParam)]?.est ?? [], type: "scatter", mode: "markers", name: algos[0].toUpperCase(), marker: { color: "#22d3ee", size: 8 } },
                    ]}
                    layout={{ xaxis: { title: `واقعی ${focusParam}` }, yaxis: { title: `بازیابی ${focusParam}` } }} />
                ) : <div className="text-center text-slate-600 text-xs py-16">بدون داده</div>}
              </div>
            </div>
            <div className="panel">
              <div className="panel-hd">طیف نمونه اول (نویزی)</div>
              <div className="p-2">
                {data ? (
                  <PlotlyChart id="syn-spec" height={280}
                    data={[{ x: ["B2","B3","B4","B5","B6","B7","B8","B8A","B11","B12"], y: data.noisy[0], type: "scatter", mode: "lines+markers", name: "مشاهده (نویزی)", line: { color: "#a3e635" } }]}
                    layout={{ yaxis: { title: "Reflectance" } }} />
                ) : <div className="text-center text-slate-600 text-xs py-16">بدون داده</div>}
              </div>
            </div>
          </div>

          {data && scatter && (
            <div className="panel p-3 grid grid-cols-2 md:grid-cols-5 gap-2 text-center">
              {[
                { l: "MAE", v: scatter.m.mae.toFixed(4) },
                { l: "RMSE", v: scatter.m.rmse.toFixed(4) },
                { l: "Bias", v: scatter.m.bias.toFixed(4) },
                { l: "RelErr", v: (scatter.m.relErr * 100).toFixed(1) + "%" },
                { l: "Success (≤20%)", v: (scatter.m.successRate * 100).toFixed(0) + "%" },
              ].map((k) => (
                <div key={k.l} className="rounded-lg border border-[#22314f] bg-[#0b1526] p-2">
                  <div className="text-[10px] text-slate-500">{k.l} • {focusParam}</div>
                  <div className="mono font-bold text-cyan-300">{k.v}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
