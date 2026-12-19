"use client";
import { useState } from "react";
import { InvSettingsForm } from "@/components/forms";
import { Badge, Btn, Card, Notice, Num, Field, PageHeader, ParamTable, Plot, Sel, Td, Th, VectorEditor } from "@/components/ui";
import { api, fmt, useWorkspace } from "@/lib/client";
import { ParamKey } from "@/lib/prosail/params";

const COLORS = ["#0f766e", "#b45309", "#6d28d9", "#be123c", "#1d4ed8", "#4d7c0f", "#0e7490", "#a21caf"];

export default function SensitivityPage() {
  const [ws, setWs] = useWorkspace();
  const [data, setData] = useState<any>(null);
  const [prof, setProf] = useState<any>(null);
  const [ms, setMs] = useState<any>(null);
  const [en, setEn] = useState<any>(null);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const [pkey, setPkey] = useState<ParamKey>("Cw");
  const [n, setN] = useState(30);
  const [elastic, setElastic] = useState(false);

  const call = async (label: string, body: any, set: (x: any) => void) => {
    setBusy(label);
    setErr("");
    try {
      set(await api("/api/compute", { cfg: ws.cfg, settings: ws.settings, srfId: ws.srfId, step: ws.step, params: ws.point, noise: ws.noise, ...body }));
    } catch (e) {
      setErr((e as Error).message);
    }
    setBusy("");
  };
  const free = (Object.keys(ws.cfg) as ParamKey[]).filter((k) => ws.cfg[k].mode !== "fixed");
  const s = data?.sens;
  const id = data?.ident;

  return (
    <div>
      <PageHeader
        title="Sensitivity Analysis"
        subtitle="Numerical-derivative spectral sensitivity, Sentinel-2 band sensitivity, correlations, identifiability and uncertainty (Jacobian, profile likelihood, multi-start, ensemble)."
        fa="خطای طیفی پایین به‌تنهایی به معنی تخمین دقیق EWT نیست؛ عدم‌قطعیت پارامترها مستقل از RMSE گزارش می‌شود."
      />
      {err && <Notice tone="red">{err}</Notice>}
      <div className="grid gap-4 xl:grid-cols-[minmax(0,400px)_minmax(0,1fr)]">
        <div className="space-y-4">
          <Card title="Operating point">
            <VectorEditor v={ws.point} onChange={(point) => setWs({ point })} />
          </Card>
          <Card title="Free parameters & ranges"><ParamTable cfg={ws.cfg} onChange={(cfg) => setWs({ cfg })} compact groups={["leaf", "canopy", "soil"]} /></Card>
          <Card title="Noise model & settings">
            <div className="mb-2 grid grid-cols-2 gap-2">
              <Field label="Observation noise σ abs"><Num value={ws.noise.abs} step={0.001} onChange={(v) => setWs({ noise: { ...ws.noise, abs: Math.max(0, v) }, settings: { ...ws.settings, noiseAbs: Math.max(1e-4, v) } })} /></Field>
              <Field label="σ rel"><Num value={ws.noise.rel} step={0.005} onChange={(v) => setWs({ noise: { ...ws.noise, rel: Math.max(0, v) }, settings: { ...ws.settings, noiseRel: Math.max(0, v) } })} /></Field>
            </div>
            <InvSettingsForm s={ws.settings} onChange={(settings) => setWs({ settings })} />
          </Card>
        </div>
        <div className="space-y-4">
          <Card title="Sensitivity + identifiability (Jacobian)" right={<Btn variant="primary" disabled={!!busy} onClick={() => call("sens", { op: "sensitivity" }, setData)}>{busy === "sens" ? "Computing…" : "Run analysis"}</Btn>}>
            {!s && <p className="text-[13px] text-slate-500">Press “Run analysis” to compute derivatives of the forward model with respect to {free.join(", ")}.</p>}
            {s && (
              <>
                <div className="mb-2 flex items-center gap-3 text-[12px]">
                  <label className="flex items-center gap-1"><input type="checkbox" checked={elastic} onChange={(e) => setElastic(e.target.checked)} /> relative sensitivity (elasticity (p/ρ)·∂ρ/∂p)</label>
                </div>
                <Plot data={s.keys.map((k: string, i: number) => ({ x: s.wl, y: elastic ? s.elasticity[k] : s.spectral[k], mode: "lines", name: k, line: { color: COLORS[i % 8], width: 1.4 } }))} layout={{ xaxis: { title: { text: "wavelength (nm)" } }, yaxis: { title: { text: elastic ? "elasticity" : "Δρ over full parameter range" } } }} height={330} />
                <Plot data={s.keys.map((k: string, i: number) => ({ type: "bar", x: s.bandIds, y: elastic ? s.bandElasticity[k] : s.band[k], name: k, marker: { color: COLORS[i % 8] } }))} layout={{ barmode: "group", title: { text: "Sensitivity in Sentinel-2 bands", font: { size: 12 } }, yaxis: { title: { text: elastic ? "elasticity" : "Δρ / range" } } }} height={300} />
                <div className="grid gap-3 md:grid-cols-2">
                  <Plot data={[{ type: "heatmap", z: s.spectralCorr, x: s.keys, y: s.keys, zmin: -1, zmax: 1, colorscale: "RdBu", reversescale: true }]} layout={{ title: { text: "Sensitivity-curve correlation (spectral)", font: { size: 12 } }, yaxis: { autorange: "reversed" } }} height={300} />
                  {id && <Plot data={[{ type: "heatmap", z: id.posteriorCorr, x: id.keys, y: id.keys, zmin: -1, zmax: 1, colorscale: "RdBu", reversescale: true }]} layout={{ title: { text: "Parameter-estimate correlation (Jacobian, S2 bands)", font: { size: 12 } }, yaxis: { autorange: "reversed" } }} height={300} />}
                </div>
                {id && (
                  <>
                    <table className="mt-2 w-full border-collapse">
                      <thead><tr><Th>Param</Th><Th>σ (units)</Th><Th>σ / range</Th><Th>collinearity γ</Th><Th>peak λ (nm)</Th><Th>Identifiability</Th></tr></thead>
                      <tbody>
                        {id.keys.map((k: string, i: number) => (
                          <tr key={k} className={k === "Cw" ? "bg-teal-50" : ""}>
                            <Td className="font-sans font-medium">{k}</Td><Td>{fmt(id.sigma[i], 4)}</Td><Td>{fmt(id.relSigma[i], 3)}</Td><Td>{fmt(id.gamma[i], 1)}</Td><Td>{s.peakWl[k]}</Td>
                            <Td className="font-sans"><Badge tone={id.verdict[i] === "identifiable" ? "green" : id.verdict[i] === "weak" ? "amber" : "red"}>{id.verdict[i]}</Badge></Td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <p className="mt-2 text-[11.5px] text-slate-500">Rank {id.rank}/{id.keys.length} · condition number {fmt(id.cond, 1)} · collinearity index (all) {fmt(id.collinearityAll, 1)} · eigenvalues {id.eigen.map((e: number) => e.toExponential(1)).join(", ")}. {id.note}</p>
                  </>
                )}
              </>
            )}
          </Card>

          <Card title="Profile likelihood" right={<div className="flex items-center gap-2"><Sel className="!w-24" value={pkey} onChange={(v) => setPkey(v as ParamKey)} options={free.map((k) => ({ value: k, label: k }))} /><Btn variant="primary" disabled={!!busy} onClick={() => call("prof", { op: "profile", key: pkey }, setProf)}>{busy === "prof" ? "Profiling…" : "Run profile"}</Btn></div>}>
            {!prof && <p className="text-[13px] text-slate-500">Fixes the parameter on a grid and re-optimises all others; the 95 % interval is where Δχ² ≤ 3.84. A flat profile = not identifiable even if the spectral fit is perfect.</p>}
            {prof && prof.profiles.map((p: any) => (
              <div key={p.key}>
                <Plot data={[{ x: p.grid, y: p.chi2, mode: "lines+markers", name: "Δχ²", line: { color: "#0f766e" } }, { x: [p.grid[0], p.grid[p.grid.length - 1]], y: [3.84, 3.84], mode: "lines", line: { color: "#be123c", dash: "dash" }, name: "95 % (3.84)" }, { x: [ws.point[p.key as ParamKey], ws.point[p.key as ParamKey]], y: [0, 10], mode: "lines", line: { color: "#94a3b8", dash: "dot" }, name: "operating point" }]} layout={{ xaxis: { title: { text: p.key } }, yaxis: { title: { text: "Δχ²" }, range: [0, 12] } }} height={280} />
                <p className="text-[12px]">Best {p.key} = <b>{fmt(p.best, 4)}</b> · 95 % CI [{fmt(p.ci95[0], 4)}, {fmt(p.ci95[1], 4)}] ({(p.ciFraction * 100).toFixed(0)} % of range) {p.flat && <Badge tone="red">flat profile</Badge>}</p>
              </div>
            ))}
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Multi-start (LM from random starts)" right={<Btn disabled={!!busy} onClick={() => call("ms", { op: "multistart", n }, setMs)}>{busy === "ms" ? "…" : "Run"}</Btn>}>
              <div className="mb-2 w-28"><Field label="Starts / members"><Num value={n} onChange={(v) => setN(Math.min(100, Math.max(5, Math.round(v))))} /></Field></div>
              {ms && (
                <>
                  <p className="text-[12px]">{ms.nNear}/{ms.nStarts} starts reach the optimum (Δχ² &lt; 3.84).</p>
                  <table className="w-full border-collapse"><thead><tr><Th>Param</Th><Th>p5</Th><Th>median</Th><Th>p95</Th><Th>sd</Th></tr></thead>
                    <tbody>{ms.nearStats.map((x: any) => <tr key={x.key}><Td className="font-sans">{x.key}</Td><Td>{fmt(x.p5, 4)}</Td><Td>{fmt(x.p50, 4)}</Td><Td>{fmt(x.p95, 4)}</Td><Td>{fmt(x.sd, 4)}</Td></tr>)}</tbody></table>
                  <p className="mt-1 text-[11px] text-slate-500">Spread among equally good solutions reveals equifinality.</p>
                </>
              )}
            </Card>
            <Card title="Noise ensemble (Monte-Carlo)" right={<Btn disabled={!!busy} onClick={() => call("en", { op: "ensemble", n }, setEn)}>{busy === "en" ? "…" : "Run"}</Btn>}>
              {en ? (
                <table className="w-full border-collapse"><thead><tr><Th>Param</Th><Th>mean</Th><Th>sd</Th><Th>p5</Th><Th>p95</Th></tr></thead>
                  <tbody>{en.stats.map((x: any) => <tr key={x.key}><Td className="font-sans">{x.key}</Td><Td>{fmt(x.mean, 4)}</Td><Td>{fmt(x.sd, 4)}</Td><Td>{fmt(x.p5, 4)}</Td><Td>{fmt(x.p95, 4)}</Td></tr>)}</tbody></table>
              ) : <p className="text-[12.5px] text-slate-500">Perturbs the noise-free spectrum with the assumed noise and re-inverts (hybrid) to give an empirical posterior spread.</p>}
            </Card>
          </div>
        </div>
      </div>
    </div>
  );
}
