"use client";
import { useState } from "react";
import PlotlyChart from "@/components/PlotlyChart";
import { DEFAULT_PARAMS, SENTINEL2_BANDS, type ParamKey } from "@/lib/prosail/types";
import { Play, Loader2 } from "lucide-react";

interface SensItem { param: string; label: string; unit: string; derivatives: number[]; normalized: number[]; meanAbs: number; maxAbs: number; bandOfMax: number }
interface Ident { free: string[]; corr: number[][]; std: number[]; condition: number; vif: number[]; identifiable: boolean; notes: string[] }
interface Data { sens: SensItem[]; ident: Ident; profile: { value: number; rmse: number }[]; profileKey: string; ensemble: { param: string; mean: number; std: number; p5: number; p95: number; samples: number[] }[]; multi: { params: Record<string, number>; rmse: number }[] }

export default function SensitivityPage() {
  const [keys, setKeys] = useState<ParamKey[]>(["Cw", "Cab", "LAI", "Cm", "N"]);
  const [withEnsemble, setWithEnsemble] = useState(false);
  const [withMulti, setWithMulti] = useState(false);
  const [running, setRunning] = useState(false);
  const [data, setData] = useState<Data | null>(null);

  const toggle = (k: ParamKey) => setKeys((f) => (f.includes(k) ? f.filter((x) => x !== k) : [...f, k]));

  const run = async () => {
    setRunning(true);
    try {
      const res = await fetch("/api/sensitivity", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ base: DEFAULT_PARAMS, keys, withEnsemble, withMulti, seed: 42, rmse: 0.005 }),
      });
      setData(await res.json());
    } finally { setRunning(false); }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-extrabold text-white">حساسیت و عدم‌قطعیت <span className="text-slate-500 text-sm font-medium">Sensitivity & Uncertainty</span></h1>
          <p className="text-[12px] text-slate-400 mt-0.5">مشتق عددی، ماتریس همبستگی، قابلیت شناسایی، Profile Likelihood، Multi-start و Ensemble</p>
        </div>
        <button className="btn btn-primary" onClick={run} disabled={running}>
          {running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} محاسبه تحلیل
        </button>
      </div>

      <div className="panel p-3 flex flex-wrap items-center gap-3">
        <span className="text-[12px] text-slate-400">پارامترها:</span>
        {(["Cw", "Cab", "Car", "Cm", "LAI", "N", "ALA"] as ParamKey[]).map((k) => (
          <button key={k} onClick={() => toggle(k)} className={`tag mono cursor-pointer ${keys.includes(k) ? "!bg-cyan-500/20 !text-cyan-300 !border-cyan-500/50" : ""}`}>{k}</button>
        ))}
        <label className="flex items-center gap-1.5 text-[12px] text-slate-300"><input type="checkbox" checked={withEnsemble} onChange={(e) => setWithEnsemble(e.target.checked)} /> Ensemble</label>
        <label className="flex items-center gap-1.5 text-[12px] text-slate-300"><input type="checkbox" checked={withMulti} onChange={(e) => setWithMulti(e.target.checked)} /> Multi-start</label>
      </div>

      {!data && <div className="panel p-10 text-center text-slate-500 text-sm">برای مشاهده حساسیت طیفی، همبستگی و عدم‌قطعیت، «محاسبه تحلیل» را اجرا کنید.</div>}

      {data && (
        <div className="space-y-4">
          <div className="grid lg:grid-cols-2 gap-4">
            <div className="panel">
              <div className="panel-hd">حساسیت طیفی dR/dp (به‌ازای هر باند)</div>
              <div className="p-2">
                <PlotlyChart id="sens-deriv" height={300}
                  data={data.sens.map((s) => ({
                    x: SENTINEL2_BANDS.map((b) => b.id), y: s.derivatives, type: "scatter", mode: "lines+markers",
                    name: s.param, line: { width: 2 }, marker: { size: 6 },
                  }))}
                  layout={{ yaxis: { title: "dR/dp" } }} />
              </div>
            </div>
            <div className="panel">
              <div className="panel-hd">حساسیت نرمال‌شده (dR/R)/(dp/p)</div>
              <div className="p-2">
                <PlotlyChart id="sens-norm" height={300}
                  data={data.sens.map((s) => ({ x: SENTINEL2_BANDS.map((b) => b.id), y: s.normalized, type: "scatter", mode: "lines+markers", name: s.param, line: { width: 2 } }))}
                  layout={{ yaxis: { title: "Normalized sensitivity" } }} />
              </div>
            </div>
          </div>

          <div className="grid lg:grid-cols-2 gap-4">
            <div className="panel">
              <div className="panel-hd">ماتریس همبستگی پارامترها (از ژاکوبین)</div>
              <div className="p-2">
                <PlotlyChart id="sens-corr" height={300}
                  data={[{ z: data.ident.corr, x: data.ident.free, y: data.ident.free, type: "heatmap", colorscale: "RdBu", zmid: 0, text: data.ident.corr.map((r) => r.map((v) => v.toFixed(2))), texttemplate: "%{text}", showscale: true }]}
                  layout={{ xaxis: { title: "" }, yaxis: { title: "" } }} />
              </div>
            </div>
            <div className="panel p-3">
              <div className="panel-hd !border-0 !p-0">قابلیت شناسایی (Identifiability)</div>
              <div className="mt-2 space-y-2 text-[12px]">
                <div className="flex justify-between rounded-lg border border-[#22314f] bg-[#0b1526] p-2">
                  <span className="text-slate-400">عدد شرطی κ</span><span className="mono font-bold text-cyan-300">{data.ident.condition.toFixed(1)}</span>
                </div>
                <div className="flex justify-between rounded-lg border border-[#22314f] bg-[#0b1526] p-2">
                  <span className="text-slate-400">وضعیت</span>
                  <span className={`font-bold ${data.ident.identifiable ? "text-lime-300" : "text-amber-300"}`}>{data.ident.identifiable ? "شناسایی‌پذیر" : "همبستگی بالا — احتیاط"}</span>
                </div>
                {data.ident.free.map((k, i) => (
                  <div key={k} className="flex justify-between rounded-lg border border-[#22314f] bg-[#0b1526] p-2 mono">
                    <span className="text-slate-300">{k}</span>
                    <span>σ={data.ident.std[i].toFixed(4)} • VIF={data.ident.vif[i].toFixed(1)}</span>
                  </div>
                ))}
                <div className="space-y-1">
                  {data.ident.notes.map((n, i) => <div key={i} className="text-[11px] text-amber-300/90">• {n}</div>)}
                </div>
                <div className="text-[11px] text-slate-500 leading-relaxed">
                  نکته: RMSE پایین به‌تنهایی تضمین دقت EWT نیست. σ از (JᵀJ)⁻¹σ² محاسبه شده و مستقل از RMSE گزارش می‌شود.
                </div>
              </div>
            </div>
          </div>

          <div className="grid lg:grid-cols-2 gap-4">
            <div className="panel">
              <div className="panel-hd">Profile Likelihood — {data.profileKey}</div>
              <div className="p-2">
                <PlotlyChart id="sens-prof" height={260}
                  data={[{ x: data.profile.map((p) => p.value), y: data.profile.map((p) => p.rmse), type: "scatter", mode: "lines+markers", name: "RMSE", line: { color: "#f59e0b", width: 2.5 } }]}
                  layout={{ xaxis: { title: data.profileKey }, yaxis: { title: "RMSE" } }} />
              </div>
            </div>
            <div className="panel p-3">
              <div className="panel-hd !border-0 !p-0">جدول حساسیت</div>
              <div className="overflow-x-auto mt-2">
                <table className="w-full text-[12px]">
                  <thead><tr className="text-slate-500 border-b border-[#22314f]"><th className="text-right py-1.5">پارامتر</th><th>میانگین |dR/dp|</th><th>بیشینه</th><th>باند حساس</th></tr></thead>
                  <tbody>
                    {data.sens.map((s) => (
                      <tr key={s.param} className="border-b border-[#1e293b] mono">
                        <td className="py-1.5 font-bold text-slate-200">{s.param} <span className="text-slate-500 font-normal">[{s.unit}]</span></td>
                        <td className="text-center">{s.meanAbs.toFixed(4)}</td>
                        <td className="text-center">{s.maxAbs.toFixed(4)}</td>
                        <td className="text-center text-cyan-300">{SENTINEL2_BANDS[s.bandOfMax]?.id}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {data.ensemble.length > 0 && (
            <div className="panel p-3">
              <div className="panel-hd !border-0 !p-0">Ensemble (نویز + وارون‌سازی مکرر)</div>
              <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-2 mt-2">
                {data.ensemble.map((e) => (
                  <div key={e.param} className="rounded-lg border border-[#22314f] bg-[#0b1526] p-2.5 text-[12px]">
                    <div className="font-bold text-slate-200 mono">{e.param}</div>
                    <div className="mono text-slate-400 mt-1">mean={e.mean.toFixed(4)} • σ={e.std.toFixed(4)}</div>
                    <div className="mono text-slate-500">P5={e.p5.toFixed(4)} • P95={e.p95.toFixed(4)}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
          {data.multi.length > 0 && (
            <div className="panel p-3">
              <div className="panel-hd !border-0 !p-0">Multi-start (بهترین جواب‌ها)</div>
              <div className="overflow-x-auto mt-2">
                <table className="w-full text-[12px] mono">
                  <thead><tr className="text-slate-500 border-b border-[#22314f]"><th className="text-right py-1.5">#</th>{data.ident.free.map((k) => <th key={k}>{k}</th>)}<th>RMSE</th></tr></thead>
                  <tbody>
                    {data.multi.map((m, i) => (
                      <tr key={i} className="border-b border-[#1e293b]">
                        <td className="py-1.5">{i + 1}</td>
                        {data.ident.free.map((k) => <td key={k} className="text-center">{Number(m.params[k]).toFixed(4)}</td>)}
                        <td className="text-center text-cyan-300">{m.rmse.toFixed(5)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
