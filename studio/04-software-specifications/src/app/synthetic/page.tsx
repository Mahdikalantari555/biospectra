"use client";
import { useEffect, useMemo, useState } from "react";
import { AlgoPicker, InvSettingsForm, SrfSelect } from "@/components/forms";
import { Badge, Btn, Card, Field, JobsPanel, Notice, Num, PageHeader, ParamTable, Plot, Sel, Td, Th, useJobs } from "@/components/ui";
import { api, fmt, useWorkspace } from "@/lib/client";
import { Algorithm, ALGORITHMS } from "@/lib/prosail/settings";
import type { SyntheticConfig, SyntheticResult, Sampling } from "@/lib/prosail/synthetic";
import { ParamKey, SPEC } from "@/lib/prosail/params";

const COLORS = ["#0f766e", "#b45309", "#6d28d9", "#be123c", "#1d4ed8"];

export default function SyntheticLab() {
  const [ws, setWs] = useWorkspace();
  const [n, setN] = useState(60);
  const [sampling, setSampling] = useState<Sampling>("lhs");
  const [seed, setSeed] = useState(42);
  const [algos, setAlgos] = useState<Algorithm[]>(["nls", "hybrid"]);
  const [retr, setRetr] = useState<"same" | "physical">("same");
  const [tol, setTol] = useState(0.1);
  const [mode, setMode] = useState<"interactive" | "background">("interactive");
  const [res, setRes] = useState<SyntheticResult | null>(null);
  const [expId, setExpId] = useState<number | null>(null);
  const [pending, setPending] = useState<number | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [param, setParam] = useState<ParamKey>("Cw");
  const { jobs, reload } = useJobs();

  const config = (): SyntheticConfig => ({ cfg: ws.cfg, n, sampling, seed, noise: ws.noise, algorithms: algos, settings: { ...ws.settings, seed }, retrievalBounds: retr, successTol: tol, step: ws.step });

  const run = async () => {
    setErr("");
    setBusy(true);
    setRes(null);
    try {
      if (mode === "interactive") {
        setRes(await api<SyntheticResult>("/api/compute", { op: "synthetic", synthetic: config(), srfId: ws.srfId }));
        setExpId(null);
      } else {
        const r = await api<{ jobId: number; experimentId: number }>("/api/jobs", { type: "synthetic", config: config(), srfId: ws.srfId, name: `Synthetic n=${n} ${sampling} seed=${seed}` });
        setPending(r.experimentId);
        reload();
      }
    } catch (e) {
      setErr((e as Error).message);
    }
    setBusy(false);
  };

  // when a background job finishes → load result
  useEffect(() => {
    if (!pending) return;
    const j = jobs.find((x) => x.experimentId === pending);
    if (j?.status === "done") {
      api<any>(`/api/experiments/${pending}?result=1`).then((e) => {
        setRes(e.result);
        setExpId(pending);
        setPending(null);
      });
    } else if (j && ["failed", "cancelled"].includes(j.status)) setPending(null);
  }, [jobs, pending]);

  const save = async () => {
    if (!res) return;
    const r = await api<{ id: number }>("/api/experiments", { name: `Synthetic n=${res.truth.length} ${res.config.sampling}`, kind: "synthetic", config: res.config, result: res, seed: res.config.seed, srfId: ws.srfId });
    setExpId(r.id);
  };

  const freeKeys = res?.freeKeys ?? [];
  const pj = freeKeys.indexOf(param);

  const scatter = useMemo(() => {
    if (!res || pj < 0) return [];
    const t = res.truth.map((r) => r[pj]);
    const lo = Math.min(...t);
    const hi = Math.max(...t);
    return [
      { x: [lo, hi], y: [lo, hi], mode: "lines", line: { color: "#94a3b8", dash: "dash" }, name: "1:1", hoverinfo: "skip" },
      ...Object.entries(res.perAlgo).map(([a, v], i) => ({ x: t, y: v.est.map((e) => e[pj]), mode: "markers", type: "scatter", name: a, marker: { size: 6, color: COLORS[i % 5], opacity: 0.75 } })),
    ];
  }, [res, pj]);

  const decouple = useMemo(() => {
    if (!res || !freeKeys.includes("Cw")) return [];
    const j = freeKeys.indexOf("Cw");
    return Object.entries(res.perAlgo).map(([a, v], i) => ({
      x: v.rmseSpectral,
      y: v.est.map((e, s) => Math.abs(e[j] - res.truth[s][j]) / Math.max(res.truth[s][j], 1e-9) * 100),
      mode: "markers",
      name: a,
      marker: { size: 6, color: COLORS[i % 5], opacity: 0.75 },
    }));
  }, [res, freeKeys]);

  return (
    <div>
      <PageHeader
        title="Synthetic Lab"
        subtitle="Generate PROSAIL spectra with known parameters, add noise, invert with several algorithms and score the retrieval against the truth."
        fa="تولید داده مصنوعی با نمونه‌گیری Random / Grid / Latin Hypercube، افزودن نویز و مقایسه الگوریتم‌ها با مقادیر واقعی."
      />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <Card title="1 · Parameters: sampling ranges / fixed values">
          <ParamTable cfg={ws.cfg} onChange={(cfg) => setWs({ cfg })} />
          <p className="mt-2 text-[11px] text-slate-500">Bounded → uniform sampling in [min,max]; Prior → truncated normal(μ,σ); Fixed → constant. In the inversion, Fixed parameters are known; the others are retrieved.</p>
        </Card>
        <div className="space-y-4">
          <Card title="2 · Experiment design">
            <div className="grid grid-cols-2 gap-2">
              <Field label="Samples n">
                <Num value={n} onChange={(v) => setN(Math.max(2, Math.round(v)))} />
              </Field>
              <Field label="Sampling">
                <Sel value={sampling} onChange={setSampling} options={[{ value: "lhs", label: "Latin Hypercube" }, { value: "random", label: "Random" }, { value: "grid", label: "Grid" }]} />
              </Field>
              <Field label="Seed">
                <Num value={seed} onChange={(v) => setSeed(Math.round(v))} />
              </Field>
              <Field label="Success tolerance (× range)">
                <Num value={tol} step={0.01} onChange={setTol} />
              </Field>
              <Field label="Noise σ abs (reflectance)">
                <Num value={ws.noise.abs} step={0.001} onChange={(v) => setWs({ noise: { ...ws.noise, abs: Math.max(0, v) } })} />
              </Field>
              <Field label="Noise σ rel (multiplicative)">
                <Num value={ws.noise.rel} step={0.005} onChange={(v) => setWs({ noise: { ...ws.noise, rel: Math.max(0, v) } })} />
              </Field>
              <Field label="Retrieval bounds">
                <Sel value={retr} onChange={setRetr} options={[{ value: "same", label: "Same as sampling range" }, { value: "physical", label: "Full physical range (harder)" }]} />
              </Field>
              <Field label="Wavelength stride (nm)">
                <Num value={ws.step} onChange={(v) => setWs({ step: Math.max(1, Math.round(v)) })} />
              </Field>
            </div>
            <div className="mt-2">
              <SrfSelect value={ws.srfId} onChange={(srfId) => setWs({ srfId })} />
            </div>
          </Card>
          <Card title="3 · Algorithms & settings">
            <AlgoPicker value={algos} onChange={setAlgos} />
            <details className="mt-3">
              <summary className="cursor-pointer text-[12px] font-medium text-slate-600">Objective, regularisation, LUT, optimiser settings</summary>
              <div className="mt-2">
                <InvSettingsForm s={ws.settings} onChange={(settings) => setWs({ settings })} />
              </div>
            </details>
            <div className="mt-3 flex items-center gap-2">
              <Sel value={mode} onChange={setMode} options={[{ value: "interactive", label: "Interactive (small, n×algos ≤ 400)" }, { value: "background", label: "Background job (progress, cancel, resume)" }]} />
              <Btn variant="primary" onClick={run} disabled={busy || !algos.length || !!pending} className="shrink-0">
                {busy || pending ? "Running…" : "Run experiment"}
              </Btn>
            </div>
            {err && <div className="mt-2"><Notice tone="red">{err}</Notice></div>}
          </Card>
          <Card title="Background jobs">
            <JobsPanel jobs={jobs} reload={reload} filter={(j) => j.type === "synthetic"} />
          </Card>
        </div>
      </div>

      {res && (
        <div className="mt-5 space-y-4">
          <Card
            title={`Evaluation — ${res.truth.length} samples · checksum ${res.checksum}`}
            right={
              <div className="flex items-center gap-2">
                {expId ? <Badge tone="green">saved as experiment #{expId}</Badge> : <Btn onClick={save}>Save as experiment</Btn>}
              </div>
            }
          >
            <div className="overflow-x-auto">
              <table className="w-full border-collapse">
                <thead>
                  <tr>
                    <Th>Algorithm</Th>
                    <Th>Param</Th>
                    <Th>MAE</Th>
                    <Th>RMSE</Th>
                    <Th>Bias</Th>
                    <Th>Rel. err %</Th>
                    <Th>R²</Th>
                    <Th>Success rate</Th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(res.perAlgo).flatMap(([a, v]) =>
                    v.metrics.map((m, i) => (
                      <tr key={a + m.key} className={m.key === "Cw" ? "bg-teal-50" : ""}>
                        <Td className="font-sans">{i === 0 ? ALGORITHMS.find((x) => x.id === a)?.label : ""}</Td>
                        <Td className="font-sans font-medium">{m.key === "Cw" ? "Cw (EWT)" : m.key}</Td>
                        <Td>{fmt(m.mae, 4)}</Td>
                        <Td>{fmt(m.rmse, 4)}</Td>
                        <Td>{fmt(m.bias, 4)}</Td>
                        <Td>{fmt(m.relErrPct, 1)}</Td>
                        <Td>{fmt(m.r2, 3)}</Td>
                        <Td>{(m.successRate * 100).toFixed(0)} %</Td>
                      </tr>
                    )),
                  )}
                </tbody>
              </table>
            </div>
            <table className="mt-3 w-full max-w-xl border-collapse">
              <thead>
                <tr>
                  <Th>Algorithm</Th>
                  <Th>ms / sample</Th>
                  <Th>model evals</Th>
                  <Th>mean spectral RMSE</Th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(res.perAlgo).map(([a, v]) => (
                  <tr key={a}>
                    <Td className="font-sans">{a}</Td>
                    <Td>{fmt(v.meanMsPerSample, 2)}</Td>
                    <Td>{fmt(v.meanEval, 0)}</Td>
                    <Td>{fmt(v.meanSpectralRmse, 5)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="True vs retrieved" right={<Sel className="!w-32" value={param} onChange={(v) => setParam(v as ParamKey)} options={freeKeys.map((k) => ({ value: k, label: k }))} />}>
              <Plot data={scatter} layout={{ xaxis: { title: { text: `true ${param} (${SPEC[param].unit})` } }, yaxis: { title: { text: `retrieved ${param}` } } }} height={360} />
            </Card>
            <Card title="Spectral fit vs EWT error — low RMSE ≠ accurate EWT">
              <Plot data={decouple} layout={{ xaxis: { title: { text: "spectral RMSE (reflectance)" }, type: "log" }, yaxis: { title: { text: "EWT relative error (%)" }, type: "log" } }} height={360} />
              <p className="text-[11.5px] text-slate-500">Samples with a near-perfect spectral fit can still carry large EWT errors (equifinality). Quantify with Sensitivity → profile likelihood/identifiability.</p>
            </Card>
          </div>
          {res.examples.length > 0 && (
            <Card title="Example spectra (observed with noise vs fitted)">
              <Plot
                data={res.examples.slice(0, 3).flatMap((ex, i) => [
                  { x: res.bandIds, y: ex.obs, mode: "markers", name: `obs #${i + 1}`, marker: { size: 8, color: COLORS[i] } },
                  ...Object.entries(ex.fit).map(([a, f]) => ({ x: res.bandIds, y: f, mode: "lines", name: `${a} fit #${i + 1}`, line: { color: COLORS[i], dash: a === "nls" ? "solid" : "dot", width: 1.2 } })),
                ])}
                layout={{ yaxis: { title: { text: "reflectance" } } }}
                height={320}
              />
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
