"use client";

import { useEffect, useMemo, useState } from "react";
import { LineChart, type LineSeries } from "@/components/charts";
import { Empty, Panel, ScanBar, Seg, Slider, Stat } from "@/components/ui";
import { engine, fmt, fmtTime, PARAM_KEYS, PARAM_META, type ParamKey } from "@/lib/science";
import { saveExperiment, type LabConfig, type OptResult } from "./shared";

const COLORS = ["var(--c1)", "var(--c2)", "var(--c3)", "var(--c4)", "var(--c5)", "var(--c6)"];

function midpoint(cfg: LabConfig): Record<ParamKey, number> {
  return Object.fromEntries(PARAM_KEYS.map((k) => [k, (cfg.priors[k][0] + cfg.priors[k][1]) / 2])) as Record<ParamKey, number>;
}

function randomPrior(cfg: LabConfig): Record<ParamKey, number> {
  return Object.fromEntries(
    PARAM_KEYS.map((k) => {
      const [lo, hi] = cfg.priors[k];
      return [k, lo + Math.random() * (hi - lo)];
    }),
  ) as Record<ParamKey, number>;
}

export function SyntheticOptimizer({
  cfg,
  startInit,
  onError,
}: {
  cfg: LabConfig;
  startInit: Record<ParamKey, number> | null;
  onError: (m: string | null) => void;
}) {
  const [start, setStart] = useState<Record<ParamKey, number>>(() => startInit ?? midpoint(cfg));
  const [maxIter, setMaxIter] = useState(25);
  const [res, setRes] = useState<OptResult | null>(null);
  const [running, setRunning] = useState(false);
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [fps, setFps] = useState(4);
  const [saved, setSaved] = useState(false);

  const frames = res?.trace.length ?? 0;

  useEffect(() => {
    if (!playing || frames === 0) return;
    const t = setInterval(() => {
      setFrame((f) => {
        if (f >= frames - 1) {
          setPlaying(false);
          return f;
        }
        return f + 1;
      });
    }, 1000 / fps);
    return () => clearInterval(t);
  }, [playing, fps, frames]);

  const run = async () => {
    setRunning(true);
    setPlaying(false);
    setSaved(false);
    onError(null);
    try {
      const r = await engine<OptResult>("optimize", {
        truth: cfg.params,
        start,
        snr: cfg.snr,
        sensor: cfg.sensor,
        geo: cfg.geo,
        soil: cfg.soil,
        priors: cfg.priors,
        seed: cfg.seed,
        maxIter,
      });
      setRes(r);
      setFrame(0);
      setPlaying(true);
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setRunning(false);
    }
  };

  const onSave = async () => {
    if (!res) return;
    try {
      await saveExperiment({
        kind: "optimizer",
        name: `LM optimiser · ${res.trace.length - 1} iterations · SNR ${cfg.snr}`,
        config: { ...cfg, start, maxIter },
        result: { final: res.final, truth: res.truth, final_cost: res.final_cost, rmse_final: res.rmse_final, time_s: res.time_s, iterations: res.trace.length - 1 },
        seed: cfg.seed,
        durationMs: Math.round(res.time_s * 1000),
      });
      setSaved(true);
    } catch (e) {
      onError((e as Error).message);
    }
  };

  const current = res && res.trace[Math.min(frame, frames - 1)];
  const keys = PARAM_KEYS as readonly ParamKey[];

  const normalise = (vals: number[]) => vals.map((v, j) => {
    const [lo, hi] = res!.priors[j];
    return (v - lo) / (hi - lo || 1);
  });

  const costSeries = useMemo<LineSeries[]>(() => {
    if (!res) return [];
    const upto = res.trace.slice(0, frame + 1);
    return [{ name: "Cost ½‖R−Obs‖²", x: upto.map((t) => t.iter), y: upto.map((t) => t.cost), color: "var(--c2)", dots: true, width: 2, area: true }];
  }, [res, frame]);

  const pathSeries = useMemo<LineSeries[]>(() => {
    if (!res) return [];
    const upto = res.trace.slice(0, frame + 1);
    return keys.map((k, j) => ({
      name: PARAM_META[k].label,
      x: upto.map((t) => t.iter),
      y: upto.map((t) => normalise(t.params)[j]),
      color: COLORS[j],
      width: 2,
    }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [res, frame]);

  const fitSeries = useMemo<LineSeries[]>(() => {
    if (!res || !current) return [];
    return [
      { name: "Observed", x: res.centres, y: res.obs, color: "var(--ink-2)", dots: true, noLine: true, width: 1.5 },
      { name: "Truth (clean)", x: res.centres, y: res.clean, color: "var(--ink)", dashed: true, width: 1.4 },
      { name: "Start model", x: res.centres, y: res.trace[0].model, color: "var(--c3)", dashed: true, width: 1.2, opacity: 0.6 },
      { name: `Iteration ${current.iter}`, x: res.centres, y: current.model, color: "var(--c2)", width: 2.6, area: false },
    ];
  }, [res, current]);

  const dist = current && res ? Math.sqrt(
    keys.reduce((acc, k, j) => {
      const [lo, hi] = res.priors[j];
      const d = (current.params[j] - res.truth[j]) / (hi - lo || 1);
      return acc + d * d;
    }, 0) / keys.length,
  ) : null;

  const rmse = current && res ? Math.sqrt(current.model.reduce((a, v, i) => a + (v - res.obs[i]) ** 2, 0) / current.model.length) : null;

  return (
    <div className="space-y-5">
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Panel
          eyebrow="Initial guess"
          title="Starting point for the optimiser"
          actions={
            <div className="flex flex-wrap gap-2">
              <button className="btn btn-ghost btn-sm" onClick={() => setStart(midpoint(cfg))}>Prior midpoint</button>
              <button className="btn btn-ghost btn-sm" onClick={() => setStart(randomPrior(cfg))}>Random draw</button>
              <button className="btn btn-ghost btn-sm" onClick={() => setStart(cfg.params)}>= Scenario truth</button>
            </div>
          }
        >
          <div className="grid gap-x-6 gap-y-4 md:grid-cols-2">
            {PARAM_KEYS.map((k) => (
              <Slider
                key={k}
                label={`${PARAM_META[k].label} start`}
                value={start[k]}
                min={cfg.priors[k][0]}
                max={cfg.priors[k][1]}
                step={(cfg.priors[k][1] - cfg.priors[k][0]) / 400}
                decimals={PARAM_META[k].decimals}
                unit={PARAM_META[k].unit}
                color={COLORS[PARAM_KEYS.indexOf(k)]}
                onChange={(v) => setStart((s) => ({ ...s, [k]: v }))}
              />
            ))}
          </div>
        </Panel>

        <Panel eyebrow="Solver" title="Run optimisation">
          <div className="space-y-4">
            <Slider label="Maximum iterations" value={maxIter} min={5} max={60} step={1} decimals={0} onChange={setMaxIter} />
            <p className="text-[11.5px] leading-relaxed" style={{ color: "var(--ink-3)" }}>
              Projected Levenberg–Marquardt with a finite-difference Jacobian through the full PROSAIL model. Bounds are enforced by projection onto the prior box; damping adapts to the step quality.
            </p>
            <div className="flex flex-wrap gap-2">
              <button className="btn btn-primary flex-1" onClick={run} disabled={running}>
                {running ? "Optimising…" : "Run optimiser"}
              </button>
              <button className="btn" onClick={onSave} disabled={!res || saved}>
                {saved ? "Saved ✓" : "Save"}
              </button>
            </div>
            {running && <ScanBar label="Forward-modelling Jacobians…" />}
          </div>
        </Panel>
      </div>

      {!res && !running && (
        <Empty title="No trajectory yet">
          Choose a starting point, then run the optimiser. The trajectory plays back iteration by iteration so you can see how the spectral fit and each parameter converge.
        </Empty>
      )}

      {res && current && (
        <>
          <Panel
            eyebrow="Playback"
            title={`Iteration ${current.iter} of ${frames - 1}`}
            actions={
              <div className="flex flex-wrap items-center gap-2">
                <Seg
                  size="sm"
                  value={fps}
                  onChange={setFps}
                  options={[
                    { value: 2, label: "0.5×" },
                    { value: 4, label: "1×" },
                    { value: 10, label: "2.5×" },
                  ]}
                />
                <button className="btn btn-sm" onClick={() => setFrame(0)} aria-label="Restart">⏮</button>
                <button className="btn btn-sm" onClick={() => setFrame((f) => Math.max(0, f - 1))} aria-label="Step back">◀</button>
                <button className="btn btn-primary btn-sm" style={{ minWidth: 84 }} onClick={() => {
                  if (frame >= frames - 1) setFrame(0);
                  setPlaying((p) => !p);
                }}>
                  {playing ? "❚❚ Pause" : "▶ Play"}
                </button>
                <button className="btn btn-sm" onClick={() => setFrame((f) => Math.min(frames - 1, f + 1))} aria-label="Step forward">▶</button>
              </div>
            }
          >
            <input
              type="range"
              className="slider"
              min={0}
              max={Math.max(0, frames - 1)}
              step={1}
              value={frame}
              onChange={(e) => {
                setPlaying(false);
                setFrame(Number(e.target.value));
              }}
              style={{ ["--fill" as string]: `${(frame / Math.max(1, frames - 1)) * 100}%` }}
              aria-label="Iteration scrubber"
            />
            <div className="mt-2 flex justify-between text-[10.5px]" style={{ color: "var(--ink-3)" }}>
              <span>start</span>
              <span>converged in {fmtTime(res.time_s)}</span>
            </div>
          </Panel>

          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Iteration" value={current.iter} sub={`of ${frames - 1} max`} />
            <Stat label="Cost" value={current.cost.toExponential(2)} sub={`final ${res.final_cost.toExponential(2)}`} tone="warm" />
            <Stat label="Spectral RMSE" value={fmt(rmse, 4)} sub="model − observation" tone="accent" />
            <Stat label="Distance to truth" value={fmt(dist, 3)} sub="RMS of prior-normalised error" tone={dist !== null && dist < 0.05 ? "ok" : "default"} />
          </div>

          <div className="grid gap-5 xl:grid-cols-2">
            <Panel eyebrow="Spectral fit" title="Model vs observation">
              <LineChart
                height={300}
                xLabel="Band centre (nm)"
                yLabel="Reflectance"
                xFormat={(v) => v.toFixed(0)}
                yFormat={(v) => v.toFixed(3)}
                series={fitSeries}
              />
            </Panel>
            <Panel eyebrow="Objective" title="Cost reduction (log scale)">
              <LineChart
                height={300}
                xLabel="Iteration"
                logY
                yFormat={(v) => v.toExponential(0)}
                xFormat={(v) => v.toFixed(0)}
                xDomain={[0, Math.max(1, frames - 1)]}
                series={costSeries}
              />
            </Panel>
          </div>

          <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
            <Panel eyebrow="Convergence" title="Parameter paths in prior-normalised space">
              <LineChart
                height={300}
                xLabel="Iteration"
                yLabel="position in prior"
                xDomain={[0, Math.max(1, frames - 1)]}
                yDomain={[-0.02, 1.02]}
                yFormat={(v) => v.toFixed(1)}
                xFormat={(v) => v.toFixed(0)}
                series={pathSeries}
              />
            </Panel>
            <Panel eyebrow="State" title="Current estimate vs truth">
              <div className="space-y-3.5">
                {keys.map((k, j) => {
                  const [lo, hi] = res.priors[j];
                  const span = hi - lo || 1;
                  const cur = (current.params[j] - lo) / span;
                  const st = (res.start[j] - lo) / span;
                  const tr = (res.truth[j] - lo) / span;
                  const fin = (res.final[j] - lo) / span;
                  return (
                    <div key={k}>
                      <div className="mb-1 flex items-baseline justify-between text-[12px]">
                        <span className="font-semibold">{PARAM_META[k].label}</span>
                        <span className="num" style={{ color: COLORS[j] }}>
                          {current.params[j].toFixed(PARAM_META[k].decimals)}
                          <span style={{ color: "var(--ink-3)" }}> → {res.truth[j].toFixed(PARAM_META[k].decimals)}</span>
                        </span>
                      </div>
                      <div className="relative h-2.5 rounded-full" style={{ background: "var(--line)" }}>
                        <div
                          className="absolute top-1/2 h-4 w-[2px] -translate-y-1/2 rounded"
                          style={{ left: `${tr * 100}%`, background: "var(--ink)" }}
                          title="truth"
                        />
                        <div
                          className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border"
                          style={{ left: `${st * 100}%`, borderColor: "var(--ink-3)", background: "transparent" }}
                          title="start"
                        />
                        <div
                          className="absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full transition-[left] duration-200"
                          style={{ left: `${Math.min(1, Math.max(0, cur)) * 100}%`, background: COLORS[j], boxShadow: `0 0 0 4px color-mix(in oklab, ${COLORS[j]} 25%, transparent)` }}
                          title="current"
                        />
                      </div>
                      <div className="num mt-1 flex justify-between text-[10px]" style={{ color: "var(--ink-3)" }}>
                        <span>{lo}</span>
                        <span>final {res.final[j].toFixed(PARAM_META[k].decimals)} ({(Math.abs(fin - tr) * 100).toFixed(1)}% of range from truth)</span>
                        <span>{hi}</span>
                      </div>
                    </div>
                  );
                })}
                <div className="flex flex-wrap gap-x-4 gap-y-1 pt-1 text-[10.5px]" style={{ color: "var(--ink-3)" }}>
                  <span className="flex items-center gap-1.5"><span className="inline-block h-3 w-[2px]" style={{ background: "var(--ink)" }} /> truth</span>
                  <span className="flex items-center gap-1.5"><span className="inline-block h-2.5 w-2.5 rounded-full border" style={{ borderColor: "var(--ink-3)" }} /> start</span>
                  <span className="flex items-center gap-1.5"><span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: "var(--c1)" }} /> current</span>
                </div>
              </div>
            </Panel>
          </div>
        </>
      )}
    </div>
  );
}
