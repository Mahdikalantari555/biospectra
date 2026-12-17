"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { BarChart, Heatmap, LineChart } from "@/components/charts";
import { Panel, Stat, ScanBar } from "@/components/ui";
import { engine, fmt, PARAM_KEYS, PARAM_META, type ParamKey } from "@/lib/science";
import { KEY_LABEL, type LabConfig, type SensResult } from "./shared";

const COLORS = ["var(--c1)", "var(--c2)", "var(--c3)", "var(--c4)", "var(--c5)", "var(--c6)"];

export function SyntheticSensitivity({ cfg, onError }: { cfg: LabConfig; onError: (m: string | null) => void }) {
  const [res, setRes] = useState<SensResult | null>(null);
  const [busy, setBusy] = useState(false);
  const seq = useRef(0);
  const key = useMemo(
    () => JSON.stringify([cfg.params, cfg.geo, cfg.soil, cfg.sensor, cfg.priors]),
    [cfg.params, cfg.geo, cfg.soil, cfg.sensor, cfg.priors],
  );

  useEffect(() => {
    const id = ++seq.current;
    const t = setTimeout(async () => {
      setBusy(true);
      try {
        const r = await engine<SensResult>("sensitivity", {
          params: cfg.params,
          geo: cfg.geo,
          soil: cfg.soil,
          sensor: cfg.sensor,
          priors: cfg.priors,
        });
        if (id === seq.current) {
          setRes(r);
          onError(null);
        }
      } catch (e) {
        if (id === seq.current) onError((e as Error).message);
      } finally {
        if (id === seq.current) setBusy(false);
      }
    }, 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const derived = useMemo(() => {
    if (!res) return null;
    const idx = res.keys.map((k) => res.sensitivity_index[k]);
    const top = res.keys[idx.indexOf(Math.max(...idx))];
    let worst = { a: 0, b: 1, v: 0 };
    res.corr.forEach((row, i) =>
      row.forEach((v, j) => {
        if (j > i && Math.abs(v) > Math.abs(worst.v)) worst = { a: i, b: j, v };
      }),
    );
    return { top, worst };
  }, [res]);

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Condition number" value={res ? fmt(res.condition_number, 1) : "—"} sub="κ of normalised Jacobian (lower = better conditioned)" tone={res && res.condition_number > 100 ? "warm" : "accent"} />
        <Stat label="Most sensitive" value={derived ? KEY_LABEL[derived.top] : "—"} sub="largest spectral response across its prior" />
        <Stat
          label="Strongest trade-off"
          value={derived && res ? `${res.labels[derived.worst.a]}–${res.labels[derived.worst.b]}` : "—"}
          sub={derived ? `correlation r = ${derived.worst.v.toFixed(2)} (confounded in reflectance)` : ""}
          tone="warm"
        />
        <Stat label="Sweep bands" value={res ? res.sweep_bands.join(" · ") : "—"} sub="bands used for response curves" />
      </div>

      {busy && !res && <ScanBar label="Differentiating PROSAIL around the scenario…" />}

      {res && (
        <>
          <Panel
            eyebrow="Module 02a · Spectral range effect"
            title="ΔReflectance across each parameter's full prior range"
            actions={busy ? <span className="badge badge-accent">updating</span> : null}
          >
            <LineChart
              height={330}
              xLabel="Wavelength (nm)"
              yLabel="ΔR (max − min)"
              xDomain={[400, 2500]}
              xFormat={(v) => v.toFixed(0)}
              yFormat={(v) => v.toFixed(2)}
              series={res.keys.map((k, i) => ({
                name: `${KEY_LABEL[k]}`,
                x: res.wl,
                y: res.range_effect[k],
                color: COLORS[i],
                width: 1.8,
              }))}
            />
            <p className="mt-3 text-[11.5px] leading-relaxed" style={{ color: "var(--ink-3)" }}>
              Each curve is the spectral change produced by sweeping one parameter from its prior minimum to maximum while holding the others at the scenario value. Wavelengths with large |ΔR| are where that parameter is observable; overlapping curves indicate parameters that compete for the same spectral signal.
            </p>
          </Panel>

          <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
            <Panel eyebrow="Module 02b · Global sensitivity" title="Normalised Jacobian strength">
              <BarChart
                height={250}
                yFormat={(v) => v.toFixed(2)}
                yLabel="relative ‖∂R/∂u‖"
                data={res.keys.map((k, i) => ({
                  label: KEY_LABEL[k],
                  value: res.sensitivity_index[k],
                  color: COLORS[i],
                }))}
              />
              <p className="mt-3 text-[11.5px] leading-relaxed" style={{ color: "var(--ink-3)" }}>
                Sensitivity is the L2 norm of the band-level Jacobian with respect to the normalised prior coordinate, scaled to the most sensitive parameter.
              </p>
            </Panel>
            <Panel eyebrow="Module 02c · Identifiability" title="Parameter correlation (Jacobian columns)">
              <Heatmap matrix={res.corr} labels={res.labels} cellSize={50} />
              <p className="mt-3 text-[11.5px] leading-relaxed" style={{ color: "var(--ink-3)" }}>
                Off-diagonal values near ±1 mean two parameters change the observed spectrum in nearly the same way, so a retrieval cannot separate them without additional information or a prior.
              </p>
            </Panel>
          </div>

          <Panel eyebrow="Module 02d · Response curves" title="Band response across each parameter's prior">
            <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
              {res.keys.map((k: ParamKey) => (
                <div key={k} className="panel-flat p-3">
                  <div className="mb-2 flex items-baseline justify-between">
                    <span className="text-[13px] font-semibold">{PARAM_META[k].label}</span>
                    <span className="num text-[10.5px]" style={{ color: "var(--ink-3)" }}>{PARAM_META[k].unit}</span>
                  </div>
                  <LineChart
                    height={190}
                    legend
                    xLabel={PARAM_META[k].label}
                    yFormat={(v) => v.toFixed(2)}
                    xFormat={(v) => (Math.abs(v) < 0.1 ? v.toFixed(3) : v.toFixed(1))}
                    series={res.sweep_bands.map((b, j) => ({
                      name: b,
                      x: res.responses[k].x,
                      y: res.responses[k].y[b],
                      color: ["var(--c1)", "var(--c2)", "var(--c5)"][j % 3],
                      dots: true,
                      width: 1.8,
                    }))}
                    yTickCount={4}
                    xTickCount={4}
                  />
                  <div className="mt-1 text-[11px]" style={{ color: "var(--ink-3)" }}>
                    Relative sensitivity {(res.sensitivity_index[k] * 100).toFixed(0)}%
                  </div>
                </div>
              ))}
            </div>
          </Panel>
        </>
      )}
    </div>
  );
}
