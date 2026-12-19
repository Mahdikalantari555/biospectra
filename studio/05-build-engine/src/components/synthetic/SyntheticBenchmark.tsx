"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { BarChart, LineChart, ScatterChart, type LineSeries } from "@/components/charts";
import { Check, Empty, Panel, ScanBar, Seg, Slider, Stat } from "@/components/ui";
import { ALGO_META, engine, fmt, fmtTime, PARAM_KEYS, PARAM_META, type ParamKey } from "@/lib/science";
import { saveExperiment, type LabConfig, type SynthResult } from "./shared";

export interface BenchSettings {
  nLut: number;
  nTest: number;
  k: number;
  algorithms: string[];
  name: string;
}

export const DEFAULT_BENCH: BenchSettings = {
  nLut: 2000,
  nTest: 60,
  k: 5,
  algorithms: ["knn", "ridge", "lmhyb"],
  name: "",
};

const ALL_ALGOS = ["knn", "ridge", "lmhyb"] as const;

export function SyntheticBenchmark({
  cfg,
  settings,
  onSettings,
  onError,
  onPriors,
}: {
  cfg: LabConfig;
  settings: BenchSettings;
  onSettings: (s: BenchSettings) => void;
  onError: (m: string | null) => void;
  onPriors: (k: ParamKey, pr: [number, number]) => void;
}) {
  const [res, setRes] = useState<SynthResult | null>(null);
  const [running, setRunning] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [scatterKey, setScatterKey] = useState<ParamKey>("lai");
  const [showPriors, setShowPriors] = useState(false);
  const [saved, setSaved] = useState<string | null>(null);
  const [lastRunMs, setLastRunMs] = useState<number | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const set = (patch: Partial<BenchSettings>) => onSettings({ ...settings, ...patch });

  const run = async () => {
    if (settings.algorithms.length === 0) {
      onError("Select at least one algorithm");
      return;
    }
    setRunning(true);
    setElapsed(0);
    setSaved(null);
    onError(null);
    const t0 = performance.now();
    timer.current = setInterval(() => setElapsed((performance.now() - t0) / 1000), 200);
    try {
      const r = await engine<SynthResult>("synthetic", {
        nLut: settings.nLut,
        nTest: settings.nTest,
        k: settings.k,
        algorithms: settings.algorithms,
        seed: cfg.seed,
        snr: cfg.snr,
        sensor: cfg.sensor,
        geo: cfg.geo,
        soil: cfg.soil,
        priors: cfg.priors,
      });
      setRes(r);
      setLastRunMs(performance.now() - t0);
    } catch (e) {
      onError((e as Error).message);
    } finally {
      if (timer.current) clearInterval(timer.current);
      setRunning(false);
    }
  };

  const algos = useMemo(() => (res ? Object.keys(res.results) : []), [res]);

  const onSave = async () => {
    if (!res) return;
    try {
      const name = settings.name.trim() || `Benchmark · ${res.sensor.toUpperCase()} · LUT ${settings.nLut} · SNR ${cfg.snr}`;
      const { experiment } = await saveExperiment({
        kind: "synthetic",
        name,
        config: { ...cfg, bench: settings },
        result: res,
        seed: cfg.seed,
        durationMs: lastRunMs ?? undefined,
      });
      setSaved(experiment.id);
    } catch (e) {
      onError((e as Error).message);
    }
  };

  const toggleAlgo = (a: string) => {
    const has = settings.algorithms.includes(a);
    const next = has ? settings.algorithms.filter((x) => x !== a) : [...settings.algorithms, a];
    set({ algorithms: ALL_ALGOS.filter((x) => next.includes(x)) });
  };

  return (
    <div className="space-y-5">
      <Panel
        eyebrow="Experiment design"
        title="Benchmark configuration"
        actions={
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShowPriors((s) => !s)}>
              {showPriors ? "Hide" : "Edit"} prior ranges
            </button>
            {res && (
              <button type="button" className="btn btn-sm" onClick={onSave} disabled={!!saved}>
                {saved ? "Saved to experiments ✓" : "Save experiment"}
              </button>
            )}
            <button type="button" className="btn btn-primary" onClick={run} disabled={running}>
              {running ? "Running…" : res ? "Re-run benchmark" : "Run benchmark"}
            </button>
          </div>
        }
      >
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
          <div className="space-y-4">
            <Slider label="LUT size (training spectra)" value={settings.nLut} min={500} max={6000} step={100} decimals={0} unit="spectra" onChange={(v) => set({ nLut: v })} hint="Latin hypercube" />
            <Slider label="Test population" value={settings.nTest} min={20} max={200} step={5} decimals={0} unit="scenes" onChange={(v) => set({ nTest: v })} hint="independent draws" />
            <Slider label="k neighbours (k-NN)" value={settings.k} min={1} max={15} step={1} decimals={0} onChange={(v) => set({ k: v })} />
          </div>
          <div className="space-y-4">
            <div>
              <div className="label-sm mb-2">Algorithms</div>
              <div className="space-y-2.5">
                {ALL_ALGOS.map((a) => (
                  <div key={a} className="flex items-start gap-3">
                    <Check checked={settings.algorithms.includes(a)} onChange={() => toggleAlgo(a)} label={<span className="font-semibold">{ALGO_META[a].label}</span>} />
                    <span className="-mt-0.5 text-[11.5px] leading-snug" style={{ color: "var(--ink-3)" }}>{ALGO_META[a].desc}</span>
                  </div>
                ))}
              </div>
            </div>
            <label className="block">
              <span className="label-sm mb-1 block">Experiment name (optional)</span>
              <input className="input" style={{ fontFamily: "var(--font-sans)" }} value={settings.name} placeholder="e.g. SNR 50 robustness study" onChange={(e) => set({ name: e.target.value })} />
            </label>
          </div>
        </div>

        {showPriors && (
          <div className="fade-in mt-5 overflow-x-auto">
            <table className="table-sci">
              <thead>
                <tr>
                  <th className="lbl">Parameter</th>
                  <th>Prior min</th>
                  <th>Prior max</th>
                  <th className="lbl">Unit</th>
                </tr>
              </thead>
              <tbody>
                {PARAM_KEYS.map((k) => (
                  <PriorRow key={k} k={k} cfg={cfg} onChange={(pr) => onPriors(k, pr)} />
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-[11.5px]" style={{ color: "var(--ink-3)" }}>
              Priors define both the LUT sampling domain and the test population. Scenario sliders show the same ranges as markers.
            </p>
          </div>
        )}
      </Panel>

      {running && (
        <Panel eyebrow="Engine" title="Running LUT generation, emulator training and physics-based refinement">
          <ScanBar />
          <div className="num mt-3 flex justify-between text-[12px]" style={{ color: "var(--ink-2)" }}>
            <span>
              Forward-modelling {settings.nLut} LUT spectra + {settings.nTest} test scenes
              {settings.algorithms.includes("lmhyb") ? ` · LM refinement ×${settings.nTest}` : ""}
            </span>
            <span>{elapsed.toFixed(1)} s</span>
          </div>
        </Panel>
      )}

      {!res && !running && (
        <Empty title="No benchmark yet">
          Configure the LUT size, test population and algorithms, then run the benchmark. Every retrieval is scored against the known generating parameters.
        </Empty>
      )}

      {res && <BenchResults res={res} cfg={cfg} algos={algos} scatterKey={scatterKey} setScatterKey={setScatterKey} />}
    </div>
  );
}

function PriorRow({ k, cfg, onChange }: { k: ParamKey; cfg: LabConfig; onChange: (pr: [number, number]) => void }) {
  const [lo, hi] = cfg.priors[k];
  const m = PARAM_META[k];
  return (
    <tr>
      <td className="lbl font-semibold">{m.label}</td>
      <td>
        <input className="input" style={{ width: 110 }} type="number" step={m.step} value={lo} onChange={(e) => onChange([Number(e.target.value), hi])} />
      </td>
      <td>
        <input className="input" style={{ width: 110 }} type="number" step={m.step} value={hi} onChange={(e) => onChange([lo, Number(e.target.value)])} />
      </td>
      <td className="lbl" style={{ color: "var(--ink-3)" }}>{m.unit}</td>
    </tr>
  );
}

function BenchResults({
  res,
  cfg,
  algos,
  scatterKey,
  setScatterKey,
}: {
  res: SynthResult;
  cfg: LabConfig;
  algos: string[];
  scatterKey: ParamKey;
  setScatterKey: (k: ParamKey) => void;
}) {
  const keys = res.keys as ParamKey[];
  const pri = res.priors;
  const scatterIdx = keys.indexOf(scatterKey);

  const fitSeries = useMemo(() => {
    const series: LineSeries[] = [
      { name: "Observed (noisy)", x: res.centres, y: res.obs[0], color: "var(--ink-2)", dots: true, noLine: true, width: 1.5 },
      { name: "Truth (clean)", x: res.centres, y: res.truth_band, color: "var(--ink)", dashed: true, width: 1.6 },
    ];
    for (const a of algos) {
      series.push({ name: ALGO_META[a]?.short ?? a, x: res.centres, y: res.fits[a].bands, color: ALGO_META[a]?.color ?? "var(--c1)", width: 2 });
    }
    return series;
  }, [res, algos]);

  return (
    <div className="space-y-5 fade-in">
      <div className="grid gap-3 md:grid-cols-3">
        {algos.map((a) => {
          const r = res.results[a];
          const m = r.metrics;
          return (
            <Stat
              key={a}
              label={ALGO_META[a]?.label ?? a}
              value={fmt(m._mean_nrmse, 3)}
              unit="NRMSE"
              sub={`mean R² ${fmt(m._mean_r2, 3)} · ${fmtTime(r.time_s)} total · ${r.time_per_sample_ms.toFixed(1)} ms / scene`}
              tone={a === "knn" ? "warm" : a === "ridge" ? "accent" : "default"}
            />
          );
        })}
      </div>

      <Panel eyebrow="Accuracy" title="Retrieval error per parameter" actions={<span className="badge">{res.timing.n_test} scenes · LUT {res.timing.n_lut} · SNR {res.snr}</span>}>
        <div className="overflow-x-auto">
          <table className="table-sci">
            <thead>
              <tr>
                <th className="lbl">Parameter</th>
                {algos.map((a) => (
                  <th key={a} className="lbl" style={{ color: ALGO_META[a]?.color }}>
                    {ALGO_META[a]?.short}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {keys.map((k) => (
                <tr key={k}>
                  <td className="lbl font-semibold" style={{ color: "var(--ink)" }}>
                    {PARAM_META[k].label}
                    <span className="ml-2 font-normal" style={{ color: "var(--ink-3)" }}>{PARAM_META[k].unit}</span>
                  </td>
                  {algos.map((a) => {
                    const mm = res.results[a].metrics[k];
                    const width = Math.min(100, mm.nrmse * 100 * 2.5);
                    return (
                      <td key={a} style={{ minWidth: 200 }}>
                        <div className="flex items-center gap-3">
                          <div className="w-16 text-right">{mm.nrmse.toFixed(3)}</div>
                          <div className="h-1.5 flex-1 overflow-hidden rounded-full" style={{ background: "var(--line)" }}>
                            <div className="h-full rounded-full transition-all duration-700" style={{ width: `${width}%`, background: ALGO_META[a]?.color }} />
                          </div>
                        </div>
                        <div className="mt-1 text-[10.5px]" style={{ color: "var(--ink-3)" }}>
                          RMSE {mm.rmse.toPrecision(3)} · R² {mm.r2.toFixed(2)} · bias {mm.bias.toPrecision(2)}
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-[11.5px]" style={{ color: "var(--ink-3)" }}>
          NRMSE = RMSE normalised by the prior range, so parameters with different units are directly comparable (0 = perfect, 1 ≈ guessing the prior mean).
        </p>
      </Panel>

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel
          eyebrow="Calibration"
          title="Truth vs retrieved"
          actions={
            <Seg
              size="sm"
              value={scatterKey}
              onChange={setScatterKey}
              options={keys.map((k) => ({ value: k, label: PARAM_META[k].label }))}
            />
          }
        >
          <ScatterChart
            height={300}
            domain={[pri[scatterIdx][0], pri[scatterIdx][1]]}
            unit={PARAM_META[scatterKey].unit}
            series={algos.map((a) => ({
              name: ALGO_META[a]?.label ?? a,
              x: res.truth.map((r) => r[scatterIdx]),
              y: res.results[a].pred.map((r) => r[scatterIdx]),
              color: ALGO_META[a]?.color ?? "var(--c1)",
            }))}
          />
        </Panel>

        <Panel eyebrow="Data efficiency" title="Learning curve · how inversion error scales with LUT size">
          <LineChart
            height={300}
            xLabel="LUT size (spectra)"
            yLabel="mean NRMSE"
            logY={false}
            yFormat={(v) => v.toFixed(2)}
            xFormat={(v) => v.toFixed(0)}
            series={[
              { name: "LUT k-NN", x: res.learning.sizes, y: res.learning.knn, color: "var(--c2)", dots: true, width: 2 },
              { name: "PCA ridge", x: res.learning.sizes, y: res.learning.ridge, color: "var(--c1)", dots: true, width: 2 },
            ]}
            xTickCount={4}
          />
          <p className="mt-3 text-[11.5px]" style={{ color: "var(--ink-3)" }}>
            Nested LUT subsets of the same Latin-hypercube design. Flattening curves indicate that the look-up table is already dense enough for the prior volume.
          </p>
        </Panel>
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Panel eyebrow="Spectral fit" title={`Scene #1 · band-space reconstruction`}>
          <LineChart
            height={300}
            xLabel="Band centre (nm)"
            yLabel="Reflectance"
            xFormat={(v) => v.toFixed(0)}
            yFormat={(v) => v.toFixed(3)}
            series={fitSeries}
          />
        </Panel>
        <Panel eyebrow="Cost" title="Mean time per scene">
          <BarChart
            height={300}
            yFormat={(v) => `${v.toFixed(v < 10 ? 1 : 0)} ms`}
            yLabel="ms per scene"
            data={algos.map((a) => ({
              label: ALGO_META[a]?.short ?? a,
              value: res.results[a].time_per_sample_ms,
              color: ALGO_META[a]?.color ?? "var(--c1)",
            }))}
          />
          <div className="mt-3 space-y-1.5 text-[11.5px]" style={{ color: "var(--ink-3)" }}>
            <div>LUT generation: {fmtTime(res.timing.lut_s)} {res.timing.lut_cache_hit ? "(cached)" : ""}</div>
            <div>Total benchmark: {fmtTime(res.timing.total_s)}</div>
          </div>
        </Panel>
      </div>
    </div>
  );
}
