"use client";
import { useEffect, useState } from "react";
import { Plus, Trash2, RefreshCw, Save } from "lucide-react";

interface Exp { id: number; name: string; mode: string; lab: string; modelVersion: string; srf: string; seed: number; outputPath: string; createdAt: string }

export default function ExperimentsPage() {
  const [list, setList] = useState<Exp[]>([]);
  const [name, setName] = useState("آزمایش EWT — Hybrid");
  const [mode, setMode] = useState("hybrid");
  const [lab, setLab] = useState("synthetic");
  const [seed, setSeed] = useState(42);
  const [msg, setMsg] = useState("");

  const load = async () => {
    const res = await fetch("/api/experiments");
    const j = await res.json();
    setList(j.experiments ?? []);
  };
  useEffect(() => { load(); }, []);

  const create = async () => {
    setMsg("در حال ذخیره…");
    const res = await fetch("/api/experiments", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, mode, lab, seed, config: { algorithm: "hybrid", weighted: false } }),
    });
    const j = await res.json();
    setMsg(`ذخیره شد: #${j.experiment?.id} — ${j.experiment?.name}`);
    load();
  };

  const remove = async (id: number) => {
    await fetch(`/api/experiments?id=${id}`, { method: "DELETE" });
    load();
  };

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-extrabold text-white">مدیریت آزمایش‌ها <span className="text-slate-500 text-sm font-medium">Experiment Manager</span></h1>
        <p className="text-[12px] text-slate-400 mt-0.5">ذخیره‌سازی Project-based / SQLite / Hybrid • نسخه مدل، SRF، Seed و مسیر خروجی‌ها</p>
      </div>

      <div className="grid lg:grid-cols-3 gap-4 items-start">
        <div className="panel p-3 space-y-2.5">
          <div className="panel-hd !border-0 !p-0">آزمایش جدید</div>
          <div><span className="lbl">نام آزمایش</span><input className="inp" value={name} onChange={(e) => setName(e.target.value)} /></div>
          <div className="grid grid-cols-2 gap-2">
            <div><span className="lbl">روش ذخیره‌سازی</span>
              <select className="sel" value={mode} onChange={(e) => setMode(e.target.value)}>
                <option value="project">Project-based</option>
                <option value="sqlite">SQLite</option>
                <option value="hybrid">Hybrid (پیش‌فرض)</option>
              </select>
            </div>
            <div><span className="lbl">محیط</span>
              <select className="sel" value={lab} onChange={(e) => setLab(e.target.value)}>
                <option value="synthetic">Synthetic Lab</option>
                <option value="satellite">Satellite Lab</option>
                <option value="workbench">Workbench</option>
              </select>
            </div>
          </div>
          <div><span className="lbl">Seed</span><input type="number" className="inp mono" value={seed} onChange={(e) => setSeed(Number(e.target.value))} /></div>
          <div className="text-[11px] text-slate-500 leading-relaxed">
            نسخه مدل: <span className="mono text-slate-300">PROSAIL-5.0-ts</span> • SRF: <span className="mono text-slate-300">ESA Sentinel-2 Gaussian</span> • مسیر خروجی: <span className="mono text-slate-300">/outputs</span>
          </div>
          <button className="btn btn-primary w-full justify-center" onClick={create}><Save size={14} /> ذخیره آزمایش</button>
          {msg && <div className="text-[11px] text-cyan-300">{msg}</div>}
        </div>

        <div className="lg:col-span-2 panel">
          <div className="panel-hd flex items-center justify-between">
            <span>آزمایش‌های ذخیره‌شده ({list.length})</span>
            <button className="btn !py-1 !px-2 !text-[11px]" onClick={load}><RefreshCw size={12} /> به‌روزرسانی</button>
          </div>
          <div className="p-3 space-y-2">
            {list.length === 0 && <div className="text-center text-slate-500 text-sm py-8">هنوز آزمایشی ذخیره نشده است.</div>}
            {list.map((e) => (
              <div key={e.id} className="rounded-xl border border-[#22314f] bg-[#0b1526] p-3 flex flex-wrap items-center gap-3">
                <div className="flex-1 min-w-[200px]">
                  <div className="font-bold text-sm text-white">#{e.id} — {e.name}</div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    {e.lab} • {e.mode} • Seed {e.seed} • {new Date(e.createdAt).toLocaleString("fa-IR")}
                  </div>
                  <div className="flex gap-1.5 mt-1.5">
                    <span className="tag mono">{e.modelVersion}</span>
                    <span className="tag">{e.srf}</span>
                    <span className="tag mono">{e.outputPath}</span>
                  </div>
                </div>
                <button className="btn !py-1.5 !px-2.5 !text-[11px] !border-rose-500/40 !text-rose-300" onClick={() => remove(e.id)}>
                  <Trash2 size={12} /> حذف
                </button>
              </div>
            ))}
          </div>
          <div className="px-3 pb-3 text-[11px] text-slate-500 flex items-center gap-1.5">
            <Plus size={12} /> حالت‌های پردازش: Interactive (تک‌پیکسل/کوچک) و Background (رستر/LUT/چندتاریخ) با نمایش پیشرفت، شمارنده پیکسل، لغو و Checkpoint.
          </div>
        </div>
      </div>
    </div>
  );
}
