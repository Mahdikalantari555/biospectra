"use client";
import { useEffect, useState } from "react";
import PlotlyChart from "@/components/PlotlyChart";
import ParamEditor from "@/components/ParamEditor";
import { defaultConstraints, DEFAULT_PARAMS, SENTINEL2_BANDS, type ConstraintSet, type InversionAlgorithm } from "@/lib/prosail/types";
import { forwardSpectrum } from "@/lib/prosail/srf";
import { Play, Loader2, RotateCcw } from "lucide-react";

interface InvResult {
  params: Record<string, number>;
  rmse: number; cost: number; nfev: number; success: boolean; message: string;
  history: { iter: number; cost: number }[];
  freeParams: string[];
  pred: number[];
  paramStd: Record<string, number>;
  corrMatrix: number[][];
  conditionNumber: number;
  elapsedMs: number;
}

export default function Workbench() {
  const [constraints, setConstraints] = useState<ConstraintSet>(() => {
    const c = defaultConstraints();
    c.Cw = { mode: "bounded", min: 0.005, max: 0.05, prior: 0.02, priorWeight: 0 };
    c.Cab = { mode: "bounded", min: 10, max: 80, prior: 40, priorWeight: 0 };
    c.LAI = { mode: "bounded", min: 1, max: 6, prior: 3, priorWeight: 0 };
    c.Cm = { mode: "prior", min: 0.003, max: 0.02, prior: 0.008, priorWeight: 0.5 };
    return c;
  });
  const [algo, setAlgo] = useState<InversionAlgorithm>("hybrid");
  const [weighted, setWeighted] = useState(false);
  const [maxIter, setMaxIter] = useState(250);
  const [seed, setSeed] = useState(42);
  const [lutSize, setLutSize] = useState(2000);
  const [obs, setObs] = useState<number[]>([]);
  const [result, setResult] = useState<InvResult | null>(null);
  const [running, setRunning] = useState(false);
  const [truthSpec, setTruthSpec] = useState<{ wl: number[]; refl: number[]; bands: number[] } | null>(null);

  // default observation = forward of defaults
  useEffect(() => {
    const s = forwardSpectrum(DEFAULT_PARAMS);
    setObs(s.bands);
    setTruthSpec(s);
  }, []);

  const runInvert = async () => {
    setRunning(true);
    try {
      const res = await fetch("/api/prosail/invert", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ obs, config: { algorithm: algo, constraints, weighted, regularization: 0, maxIter, seed, lutSize } }),
      });
      setResult(await res.json());
    } finally { setRunning(false); }
  };

  const resetObs = () => {
    const s = forwardSpectrum(DEFAULT_PARAMS);
    setObs(s.bands); setTruthSpec(s); setResult(null);
  };

  const freeCount = Object.values(constraints).filter((c) => c.mode !== "fixed").length;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-extrabold text-white">میز کار وارون‌سازی <span className="text-slate-500 text-sm font-medium">Inversion Workbench</span></h1>
          <p className="text-[12px] text-slate-400 mt-0.5">پارامترها و قیود (چپ) • طیف و تاریخچه بهینه‌سازی (مرکز) • الگوریتم و نتایج (راست)</p>
        </div>
        <div className="flex gap-2">
          <button className="btn" onClick={resetObs}><RotateCcw size={14} /> طیف مرجع</button>
          <button className="btn btn-primary" onClick={runInvert} disabled={running}>
            {running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} اجرای وارون‌سازی
          </button>
        </div>
      </div>

      <div className="grid xl:grid-cols-[300px_1fr_300px] gap-4 items-start">
        {/* LEFT: params */}
        <div className="panel p-3">
          <div className="panel-hd !border-0 !p-0">پارامترها، محدوده‌ها و قیود</div>
          <div className="text-[11px] text-slate-500 mb-2">حالت هر پارامتر: Fixed / Bounded / Prior-constrained</div>
          <ParamEditor constraints={constraints} onChange={setConstraints} compact />
        </div>

        {/* CENTER: spectrum + history */}
        <div className="space-y-4">
          <div className="panel">
            <div className="panel-hd flex items-center justify-between">
              <span>طیف مشاهده‌شده vs مدل بازیابی‌شده</span>
              <span className="tag">۱۰ باند Sentinel-2</span>
            </div>
            <div className="p-2">
              <PlotlyChart id="wb-spec" height={300}
                data={[
                  { x: SENTINEL2_BANDS.map((b) => b.id), y: obs, type: "scatter", mode: "lines+markers", name: "مشاهده (Obs)", line: { color: "#22d3ee", width: 2.5 }, marker: { size: 8 } },
                  ...(result ? [{ x: SENTINEL2_BANDS.map((b) => b.id), y: result.pred, type: "scatter", mode: "lines+markers", name: "مدل (Pred)", line: { color: "#a3e635", width: 2, dash: "dash" as const }, marker: { size: 7 } }] : []),
                ]}
                layout={{ yaxis: { title: "Reflectance", range: [0, 0.55] } }} />
            </div>
            <div className="px-3 pb-3 grid grid-cols-5 gap-1.5">
              {SENTINEL2_BANDS.map((b, i) => (
                <div key={b.id} className="rounded-lg border border-[#22314f] bg-[#0b1526] p-1.5 text-center">
                  <div className="text-[9px] text-slate-500 mono">{b.id}</div>
                  <input type="number" step={0.001} min={0} max={1} value={obs[i]?.toFixed(4) ?? ""}
                    onChange={(e) => setObs((o) => o.map((v, j) => (j === i ? Number(e.target.value) : v)))}
                    className="w-full bg-transparent text-center mono text-[11px] text-cyan-300 outline-none" />
                </div>
              ))}
            </div>
          </div>

          <div className="panel">
            <div className="panel-hd">تاریخچه بهینه‌سازی (Cost vs Iteration)</div>
            <div className="p-2">
              {result ? (
                <PlotlyChart id="wb-hist" height={220}
                  data={[{ x: result.history.map((h) => h.iter), y: result.history.map((h) => h.cost), type: "scatter", mode: "lines", name: "Cost", line: { color: "#f59e0b", width: 2 } }]}
                  layout={{ xaxis: { title: "Iteration" }, yaxis: { title: "Cost (WLS + Prior)" } }} />
              ) : <div className="text-center text-slate-600 text-xs py-14">پس از اجرای وارون‌سازی نمایش داده می‌شود</div>}
            </div>
          </div>

          {truthSpec && (
            <div className="panel">
              <div className="panel-hd">طیف پیوسته مرجع (۴۰۰–۲۵۰۰ نانومتر)</div>
              <div className="p-2">
                <PlotlyChart id="wb-cont" height={200}
                  data={[{ x: truthSpec.wl, y: truthSpec.refl, type: "scatter", mode: "lines", name: "PROSAIL", line: { color: "#22d3ee", width: 1.5 } }]}
                  layout={{ xaxis: { title: "nm" }, yaxis: { title: "Reflectance" } }} />
              </div>
            </div>
          )}
        </div>

        {/* RIGHT: algorithm + results */}
        <div className="space-y-4">
          <div className="panel p-3 space-y-2.5">
            <div className="panel-hd !border-0 !p-0">الگوریتم و تنظیمات</div>
            <div>
              <span className="lbl">الگوریتم</span>
              <select className="sel" value={algo} onChange={(e) => setAlgo(e.target.value as InversionAlgorithm)}>
                <option value="nlls">Bounded NLLS (Nelder-Mead)</option>
                <option value="de">Differential Evolution</option>
                <option value="da">Dual Annealing</option>
                <option value="lut">LUT-based</option>
                <option value="hybrid">Hybrid (LUT + NLLS)</option>
              </select>
            </div>
            <label className="flex items-center gap-2 text-[12px] text-slate-300">
              <input type="checkbox" checked={weighted} onChange={(e) => setWeighted(e.target.checked)} />
              Weighted Least Squares (تأکید بر SWIR/لبه قرمز)
            </label>
            <div className="grid grid-cols-2 gap-2">
              <div><span className="lbl">Max Iter</span><input type="number" className="inp mono" value={maxIter} onChange={(e) => setMaxIter(Number(e.target.value))} /></div>
              <div><span className="lbl">Seed</span><input type="number" className="inp mono" value={seed} onChange={(e) => setSeed(Number(e.target.value))} /></div>
            </div>
            <div><span className="lbl">اندازه LUT</span><input type="number" className="inp mono" value={lutSize} onChange={(e) => setLutSize(Number(e.target.value))} /></div>
            <div className="text-[11px] text-slate-500">پارامترهای آزاد: <b className="text-cyan-300 mono">{freeCount}</b> • تابع هدف: RMSE طیفی + WLS + Regularization</div>
          </div>

          <div className="panel p-3">
            <div className="panel-hd !border-0 !p-0">نتایج وارون‌سازی</div>
            {!result && <div className="text-[12px] text-slate-500 py-6 text-center">هنوز نتیجه‌ای نیست.</div>}
            {result && (
              <div className="space-y-2">
                <div className="grid grid-cols-2 gap-2 text-center">
                  <div className="rounded-lg border border-[#22314f] bg-[#0b1526] p-2">
                    <div className="text-[10px] text-slate-500">RMSE طیفی</div>
                    <div className="mono font-extrabold text-cyan-300">{result.rmse.toFixed(5)}</div>
                  </div>
                  <div className="rounded-lg border border-[#22314f] bg-[#0b1526] p-2">
                    <div className="text-[10px] text-slate-500">NFE (forward runs)</div>
                    <div className="mono font-extrabold text-lime-300">{result.nfev}</div>
                  </div>
                </div>
                <div className="text-[11px] text-slate-400">{result.message} • {result.elapsedMs}ms</div>
                <div className="space-y-1">
                  {result.freeParams.map((k) => (
                    <div key={k} className="flex items-center justify-between rounded-lg border border-[#22314f] bg-[#0b1526] px-2 py-1.5 text-[12px]">
                      <span className="mono font-bold text-slate-200">{k}</span>
                      <span className="mono text-cyan-300">{Number(result.params[k]).toFixed(4)}</span>
                      <span className="mono text-[10px] text-amber-300">±{result.paramStd[k]?.toFixed(4) ?? "—"}</span>
                    </div>
                  ))}
                </div>
                <div className="text-[11px] text-slate-500">
                  شرطی‌بودن ژاکوبین κ ≈ <span className="mono text-slate-300">{result.conditionNumber.toFixed(1)}</span>
                  <br />عدم‌قطعیت از (JᵀJ)⁻¹σ² — مستقل از RMSE گزارش می‌شود.
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
