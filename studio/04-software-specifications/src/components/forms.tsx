"use client";
import { useEffect, useState } from "react";
import { Field, Num, Sel } from "@/components/ui";
import { ALGORITHMS, Algorithm, InvSettings } from "@/lib/prosail/settings";
import { api } from "@/lib/client";

export function InvSettingsForm({ s, onChange, showAlgorithm = false }: { s: InvSettings; onChange: (s: InvSettings) => void; showAlgorithm?: boolean }) {
  const set = (p: Partial<InvSettings>) => onChange({ ...s, ...p });
  return (
    <div className="grid grid-cols-2 gap-2">
      {showAlgorithm && (
        <div className="col-span-2">
          <Field label="Algorithm">
            <Sel value={s.algorithm} onChange={(v) => set({ algorithm: v })} options={ALGORITHMS.map((a) => ({ value: a.id, label: a.label }))} />
          </Field>
        </div>
      )}
      <Field label="Objective">
        <Sel value={s.cost} onChange={(v) => set({ cost: v })} options={[{ value: "rmse", label: "Spectral RMSE (MSE)" }, { value: "wls", label: "Weighted least squares" }]} />
      </Field>
      <Field label="Regularisation λ (priors)" hint="MAP weight of Prior-mode params">
        <Num value={s.lambda} onChange={(v) => set({ lambda: Math.max(0, v) })} />
      </Field>
      <Field label="Assumed noise σ abs" hint="weights + uncertainty">
        <Num value={s.noiseAbs} onChange={(v) => set({ noiseAbs: Math.max(1e-5, v) })} step={0.001} />
      </Field>
      <Field label="Assumed noise σ rel">
        <Num value={s.noiseRel} onChange={(v) => set({ noiseRel: Math.max(0, v) })} step={0.005} />
      </Field>
      <Field label="Max iterations">
        <Num value={s.maxIter} onChange={(v) => set({ maxIter: Math.max(5, Math.round(v)) })} />
      </Field>
      <Field label="Multi-start / LUT candidates">
        <Num value={s.multiStart} onChange={(v) => set({ multiStart: Math.max(1, Math.round(v)) })} />
      </Field>
      <Field label="LUT size">
        <Num value={s.lutSize} onChange={(v) => set({ lutSize: Math.min(100000, Math.max(200, Math.round(v))) })} />
      </Field>
      <Field label="LUT top-k average">
        <Num value={s.lutTopK} onChange={(v) => set({ lutTopK: Math.max(1, Math.round(v)) })} />
      </Field>
      <Field label="DE population × n">
        <Num value={s.popMult} onChange={(v) => set({ popMult: Math.max(4, Math.round(v)) })} />
      </Field>
      <Field label="Seed">
        <Num value={s.seed} onChange={(v) => set({ seed: Math.round(v) })} />
      </Field>
      <label className="col-span-2 flex items-center gap-2 text-[12px] text-slate-600">
        <input type="checkbox" checked={s.polish} onChange={(e) => set({ polish: e.target.checked })} /> DE: polish with local NLS
      </label>
    </div>
  );
}

export function AlgoPicker({ value, onChange }: { value: Algorithm[]; onChange: (a: Algorithm[]) => void }) {
  return (
    <div className="space-y-1">
      {ALGORITHMS.map((a) => (
        <label key={a.id} className="flex items-center gap-2 text-[12.5px]">
          <input type="checkbox" checked={value.includes(a.id)} onChange={(e) => onChange(e.target.checked ? [...value, a.id] : value.filter((x) => x !== a.id))} />
          {a.label}
        </label>
      ))}
    </div>
  );
}

export function SrfSelect({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const [opts, setOpts] = useState<{ value: string; label: string }[]>([{ value: "builtin-approx", label: "Sentinel-2A analytic SRF (approximation)" }]);
  useEffect(() => {
    api<{ srf: { id: string; name: string }[] }>("/api/settings")
      .then((r) => setOpts(r.srf.map((x) => ({ value: x.id, label: x.name }))))
      .catch(() => {});
  }, []);
  return (
    <Field label="Spectral response (SRF)">
      <Sel value={value} onChange={onChange} options={opts} />
    </Field>
  );
}
