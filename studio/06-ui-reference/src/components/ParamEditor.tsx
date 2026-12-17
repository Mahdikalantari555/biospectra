"use client";
import { PARAM_SPECS, type ConstraintSet, type ParamKey } from "@/lib/prosail/types";

export default function ParamEditor({
  constraints, onChange, compact = false,
}: {
  constraints: ConstraintSet;
  onChange: (c: ConstraintSet) => void;
  compact?: boolean;
}) {
  const set = (k: ParamKey, patch: Partial<ConstraintSet[ParamKey]>) =>
    onChange({ ...constraints, [k]: { ...constraints[k], ...patch } });

  return (
    <div className="space-y-2">
      {PARAM_SPECS.map((s) => {
        const c = constraints[s.key];
        return (
          <div key={s.key} className={`rounded-lg border border-[#22314f] bg-[#0b1526] ${compact ? "p-2" : "p-2.5"}`}>
            <div className="flex items-center justify-between gap-2">
              <div className="text-xs">
                <span className="font-bold text-slate-200 mono">{s.label}</span>
                <span className="text-slate-500 mr-1.5">{s.labelFa}</span>
                <span className="text-[10px] text-slate-600">{s.unit}</span>
              </div>
              <select
                className="sel !w-auto !py-1 !px-2 !text-[11px]"
                value={c.mode}
                onChange={(e) => set(s.key, { mode: e.target.value as ConstraintSet[ParamKey]["mode"] })}
              >
                <option value="fixed">ثابت Fixed</option>
                <option value="bounded">کران‌دار Bounded</option>
                <option value="prior">پیشین Prior</option>
              </select>
            </div>
            {c.mode !== "fixed" && (
              <div className="grid grid-cols-3 gap-1.5 mt-2">
                <div>
                  <span className="lbl">min</span>
                  <input type="number" step={s.step} className="inp !py-1 !text-[11px] mono" value={c.min}
                    onChange={(e) => set(s.key, { min: Number(e.target.value) })} />
                </div>
                <div>
                  <span className="lbl">max</span>
                  <input type="number" step={s.step} className="inp !py-1 !text-[11px] mono" value={c.max}
                    onChange={(e) => set(s.key, { max: Number(e.target.value) })} />
                </div>
                <div>
                  <span className="lbl">prior</span>
                  <input type="number" step={s.step} className="inp !py-1 !text-[11px] mono" value={c.prior}
                    onChange={(e) => set(s.key, { prior: Number(e.target.value) })} />
                </div>
              </div>
            )}
            {c.mode === "fixed" && (
              <div className="mt-2 flex items-center gap-2">
                <input type="range" min={s.min} max={s.max} step={s.step} value={c.prior}
                  onChange={(e) => set(s.key, { prior: Number(e.target.value) })} className="flex-1" />
                <span className="mono text-[11px] text-cyan-300 w-16 text-left">{c.prior}</span>
              </div>
            )}
            {c.mode === "prior" && (
              <div className="mt-1.5 flex items-center gap-2">
                <span className="lbl !mb-0">وزن منظم‌سازی</span>
                <input type="number" step={0.1} min={0} className="inp !py-1 !text-[11px] mono !w-20" value={c.priorWeight}
                  onChange={(e) => set(s.key, { priorWeight: Number(e.target.value) })} />
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
