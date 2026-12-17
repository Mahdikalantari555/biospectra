"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { LineChart, type Marker } from "@/components/charts";
import { ErrorBanner, NumberField, Panel, Seg, Slider, Stat } from "@/components/ui";
import { engine, fmt, fmtParam, PARAM_KEYS, PARAM_META, type ParamKey, apiJson } from "@/lib/science";
import { DEFAULT_LAB, type LabConfig, type SimResult, DEFAULT_PRIORS } from "./shared";
import { SyntheticSensitivity } from "./SyntheticSensitivity";
import { SyntheticBenchmark, type BenchSettings, DEFAULT_BENCH } from "./SyntheticBenchmark";
import { SyntheticOptimizer } from "./SyntheticOptimizer";

type Mode = "forward" | "sensitivity" | "benchmark" | "optimizer";

const MODES: { value: Mode; label: string }[] = [
  { value: "forward", label: "Forward model" },
  { value: "sensitivity", label: "Sensitivity" },
  { value: "benchmark", label: "Inversion benchmark" },
  { value: "optimizer", label: "Optimiser" },
];

const MODE_TEXT: Record<Mode, { eyebrow: string; title: string; desc: string }> = {
  forward: {
    eyebrow: "Module 01 · Forward",
    title: "PROSAIL canopy reflectance",
    desc: "Live PROSPECT-D leaf optics coupled to 4SAIL canopy radiative transfer. Adjust the ground truth state; the spectrum updates in real time.",
  },
  sensitivity: {
    eyebrow: "Module 02 · Sensitivity",
    title: "Spectral sensitivity & identifiability",
    desc: "How strongly each parameter moves the spectrum across its prior range, which bands carry the information, and where parameters trade off against each other.",
  },
  benchmark: {
    eyebrow: "Module 03 · Inversion",
    title: "Multi-algorithm inversion benchmark",
    desc: "Simulate a synthetic test population with known truth, add calibrated noise, and compare retrieval algorithms on accuracy, bias, uncertainty and cost.",
  },
  optimizer: {
    eyebrow: "Module 04 · Optimisation",
    title: "Levenberg–Marquardt trajectory",
    desc: "Watch a bounded Gauss–Newton/LM optimiser fit the PROSAIL forward model to a noisy observation, iteration by iteration, from any starting point.",
  },
};

function mergeConfig(c: Partial<LabConfig> | undefined): LabConfig {
  if (!c) return DEFAULT_LAB;
  return {
    ...DEFAULT_LAB,
    ...c,
    params: { ...DEFAULT_LAB.params, ...(c.params || {}) } as LabConfig["params"],
    geo: { ...DEFAULT_LAB.geo, ...(c.geo || {}) },
    soil: { ...DEFAULT_LAB.soil, ...(c.soil || {}) },
    priors: { ...DEFAULT_PRIORS, ...(c.priors || {}) } as LabConfig["priors"],
  };
}

export function SyntheticLab() {
  const [cfg, setCfg] = useState<LabConfig>(DEFAULT_LAB);
  const [mode, setMode] = useState<Mode>("forward");
  const [bench, setBench] = useState<BenchSettings>(DEFAULT_BENCH);
  const [loaded, setLoaded] = useState<{ id: string; name: string; hash: string; createdAt: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadedOptStart, setLoadedOptStart] = useState<Record<ParamKey, number> | null>(null);

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("exp");
    if (!id) return;
    apiJson<{ experiment: { id: string; name: string; configHash: string; createdAt: string; kind: string; config: { config: LabConfig & { bench?: BenchSettings; start?: Record<ParamKey, number> } } } }>(
      `/api/experiments/${id}`,
    )
      .then(({ experiment }) => {
        const c = experiment.config?.config as (LabConfig & { bench?: BenchSettings; start?: Record<ParamKey, number> }) | undefined;
        if (!c) return;
        setCfg(mergeConfig(c));
        if (c.bench) setBench({ ...DEFAULT_BENCH, ...c.bench });
        if (c.start) setLoadedOptStart(c.start);
        setMode(experiment.kind === "optimizer" ? "optimizer" : "benchmark");
        setLoaded({ id: experiment.id, name: experiment.name, hash: experiment.configHash, createdAt: experiment.createdAt });
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  const setParam = useCallback((k: ParamKey, v: number) => setCfg((c) => ({ ...c, params: { ...c.params, [k]: v } })), []);

  const randomise = () => {
    const params = { ...cfg.params };
    for (const k of PARAM_KEYS) {
      const [lo, hi] = cfg.priors[k];
      params[k] = lo + Math.random() * (hi - lo);
      params[k] = Number(params[k].toFixed(PARAM_META[k].decimals + 1));
    }
    setCfg((c) => ({ ...c, params }));
  };

  const resetAll = () => {
    setCfg(DEFAULT_LAB);
    setLoaded(null);
  };

  const meta = MODE_TEXT[mode];

  return (
    <div className="grid gap-5 xl:grid-cols-[320px_minmax(0,1fr)]">
      <aside className="space-y-4 xl:sticky xl:top-[78px] xl:self-start xl:max-h-[calc(100vh-96px)] xl:overflow-y-auto xl:pr-1">
        <Panel eyebrow="Ground truth" title="Scenario parameters" tick actions={<button className="btn btn-ghost btn-sm" onClick={resetAll}>Reset</button>}>
          <div className="space-y-4">
            {PARAM_KEYS.map((k) => (
              <Slider
                key={k}
                label={
                  <span>
                    {PARAM_META[k].label}{" "}
                    <span className="font-normal" style={{ color: "var(--ink-3)" }}>· {PARAM_META[k].name}</span>
                  </span>
                }
                value={cfg.params[k]}
                min={PARAM_META[k].min}
                max={PARAM_META[k].max}
                step={PARAM_META[k].step}
                decimals={PARAM_META[k].decimals}
                unit={PARAM_META[k].unit}
                range={cfg.priors[k]}
                color={`var(--c${(PARAM_KEYS.indexOf(k) % 6) + 1})`}
                onChange={(v) => setParam(k, v)}
              />
            ))}
          </div>
          <button type="button" className="btn mt-4 w-full" onClick={randomise}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <rect x="3" y="3" width="18" height="18" rx="3" />
              <circle cx="8" cy="8" r="1.2" fill="currentColor" />
              <circle cx="16" cy="16" r="1.2" fill="currentColor" />
              <circle cx="12" cy="12" r="1.2" fill="currentColor" />
            </svg>
            Draw random scene from priors
          </button>
        </Panel>

        <Panel eyebrow="Acquisition" title="Geometry, sensor & noise">
          <div className="space-y-4">
            <Slider label="Solar zenith θs" value={cfg.geo.tts} min={0} max={70} step={0.5} decimals={1} unit="°" onChange={(v) => setCfg((c) => ({ ...c, geo: { ...c.geo, tts: v } }))} />
            <Slider label="View zenith θv" value={cfg.geo.tto} min={0} max={60} step={0.5} decimals={1} unit="°" onChange={(v) => setCfg((c) => ({ ...c, geo: { ...c.geo, tto: v } }))} />
            <Slider label="Relative azimuth ψ" value={cfg.geo.psi} min={0} max={180} step={1} decimals={0} unit="°" onChange={(v) => setCfg((c) => ({ ...c, geo: { ...c.geo, psi: v } }))} />
            <Slider label="Soil brightness rsoil" value={cfg.soil.rsoil} min={0.2} max={2} step={0.05} decimals={2} onChange={(v) => setCfg((c) => ({ ...c, soil: { ...c.soil, rsoil: v } }))} />
            <Slider label="Soil moisture (dry→wet mix)" value={cfg.soil.psoil} min={0} max={1} step={0.01} decimals={2} onChange={(v) => setCfg((c) => ({ ...c, soil: { ...c.soil, psoil: v } }))} />
            <Slider label="Signal-to-noise (mean refl / σ)" value={cfg.snr} min={10} max={300} step={5} decimals={0} onChange={(v) => setCfg((c) => ({ ...c, snr: v }))} hint="SNR" />
            <div>
              <div className="label-sm mb-1.5">Sensor band model</div>
              <Seg
                value={cfg.sensor}
                onChange={(v) => setCfg((c) => ({ ...c, sensor: v }))}
                options={[
                  { value: "s2", label: "Sentinel-2 · 10 bands" },
                  { value: "hyper", label: "Hyperspectral · 10 nm" },
                ]}
              />
            </div>
            <NumberField label="Random seed (LUT, test population, noise)" value={cfg.seed} step={1} min={0} onChange={(v) => setCfg((c) => ({ ...c, seed: Math.max(0, Math.round(v)) }))} />
          </div>
        </Panel>
      </aside>

      <section className="min-w-0 space-y-5">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="min-w-0">
            <div className="eyebrow mb-1.5">{meta.eyebrow}</div>
            <h1 className="text-[22px] font-semibold tracking-tight md:text-[26px]">{meta.title}</h1>
            <p className="mt-1.5 max-w-3xl text-[13px] leading-relaxed" style={{ color: "var(--ink-2)" }}>{meta.desc}</p>
          </div>
          <Seg value={mode} onChange={setMode} options={MODES} />
        </div>

        {loaded && (
          <div className="fade-in flex flex-wrap items-center justify-between gap-2 rounded-xl px-4 py-2.5 text-[12px]" style={{ background: "var(--accent-soft)", border: "1px solid color-mix(in oklab, var(--accent) 35%, transparent)" }}>
            <span>
              Reproducing experiment <strong>{loaded.name}</strong>{" "}
              <span className="num" style={{ color: "var(--ink-3)" }}>· config {loaded.hash} · {new Date(loaded.createdAt).toLocaleString()}</span>
            </span>
            <button className="btn btn-ghost btn-sm" onClick={() => setLoaded(null)}>Dismiss</button>
          </div>
        )}
        {error && <ErrorBanner message={error} onClose={() => setError(null)} />}

        {mode === "forward" && <ForwardView cfg={cfg} onError={setError} />}
        {mode === "sensitivity" && <SyntheticSensitivity cfg={cfg} onError={setError} />}
        {mode === "benchmark" && (
          <SyntheticBenchmark
            cfg={cfg}
            settings={bench}
            onSettings={setBench}
            onError={setError}
            onPriors={(k, pr) => {
              if (!(pr[1] > pr[0])) {
                setError(`Prior for ${PARAM_META[k].label}: max must exceed min`);
                return;
              }
              setError(null);
              setCfg((c) => ({ ...c, priors: { ...c.priors, [k]: pr } }));
            }}
          />
        )}
        {mode === "optimizer" && (
          <SyntheticOptimizer cfg={cfg} startInit={loadedOptStart} onError={setError} />
        )}
      </section>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Forward model view                                                  */
/* ------------------------------------------------------------------ */
function at(wl: number[], v: number[], nm: number): number {
  let best = 0;
  let bd = Infinity;
  for (let i = 0; i < wl.length; i++) {
    const d = Math.abs(wl[i] - nm);
    if (d < bd) {
      bd = d;
      best = i;
    }
  }
  return v[best];
}

function reipOf(wl: number[], v: number[]): number | null {
  // Red-edge inflection point: wavelength of maximum first derivative in 680–760 nm.
  let best = -Infinity;
  let wlBest: number | null = null;
  for (let i = 1; i < wl.length; i++) {
    if (wl[i] < 680 || wl[i] > 760) continue;
    const d = (v[i] - v[i - 1]) / (wl[i] - wl[i - 1]);
    if (d > best) {
      best = d;
      wlBest = (wl[i] + wl[i - 1]) / 2;
    }
  }
  return wlBest;
}

function ForwardView({ cfg, onError }: { cfg: LabConfig; onError: (m: string | null) => void }) {
  const [sim, setSim] = useState<SimResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [latency, setLatency] = useState<number | null>(null);
  const seq = useRef(0);

  const key = useMemo(() => JSON.stringify([cfg.params, cfg.geo, cfg.soil, cfg.sensor]), [cfg.params, cfg.geo, cfg.soil, cfg.sensor]);

  useEffect(() => {
    const id = ++seq.current;
    const t = setTimeout(async () => {
      setBusy(true);
      const t0 = performance.now();
      try {
        const res = await engine<SimResult>("simulate", {
          params: cfg.params,
          geo: cfg.geo,
          soil: cfg.soil,
          sensor: cfg.sensor,
        });
        if (id === seq.current) {
          setSim(res);
          setLatency(performance.now() - t0);
          onError(null);
        }
      } catch (e) {
        if (id === seq.current) onError((e as Error).message);
      } finally {
        if (id === seq.current) setBusy(false);
      }
    }, 90);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const indices = useMemo(() => {
    if (!sim) return null;
    const { wl, refl } = sim;
    const r665 = at(wl, refl, 665);
    const r842 = at(wl, refl, 842);
    const r720 = at(wl, refl, 720);
    const r790 = at(wl, refl, 790);
    const r550 = at(wl, refl, 550);
    const ndvi = (r842 - r665) / (r842 + r665);
    const ndre = (r790 - r720) / (r790 + r720);
    return { ndvi, ndre, reip: reipOf(wl, refl), r550, r842 };
  }, [sim]);

  const markers: Marker[] = [
    { x: 550, label: "green peak", color: "var(--c6)" },
    { x: 680, label: "chl absorption", color: "var(--c2)" },
    { x: 1450, label: "H₂O", color: "var(--c5)" },
    { x: 1940, label: "H₂O", color: "var(--c5)" },
  ];

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="NDVI" value={fmt(indices?.ndvi, 3)} sub={`R842 ${fmt(indices?.r842, 3)} · R665 ${fmt(at(sim?.wl ?? [], sim?.refl ?? [], 665), 3)}`} tone="accent" />
        <Stat label="NDRE" value={fmt(indices?.ndre, 3)} sub="(R790 − R720)/(R790 + R720)" tone="warm" />
        <Stat label="Red-edge inflection" value={indices?.reip ? indices.reip.toFixed(1) : "—"} unit="nm" sub="max dR/dλ within 680–760 nm" />
        <Stat label="Green peak" value={fmt(indices?.r550, 3)} sub="reflectance at 550 nm" />
      </div>

      <Panel
        eyebrow="Spectrum · 400–2500 nm"
        title="Top-of-canopy directional reflectance"
        actions={
          <span className="badge">
            <span className={`dot ${busy ? "" : ""}`} style={{ background: busy ? "var(--accent-2)" : "var(--ok)" }} />
            {busy ? "computing" : latency ? `live · ${latency.toFixed(0)} ms` : "idle"}
          </span>
        }
      >
        <LineChart
          height={340}
          xLabel="Wavelength (nm)"
          yLabel="Reflectance"
          xDomain={[400, 2500]}
          yDomain={[0, Math.max(0.2, Math.min(1, Math.max(...(sim?.refl ?? [0.5])) * 1.12))]}
          yFormat={(v) => v.toFixed(2)}
          xFormat={(v) => v.toFixed(0)}
          verticalMarkers={markers}
          series={
            sim
              ? [
                  { name: "PROSAIL spectrum", x: sim.wl, y: sim.refl, color: "var(--c1)", area: true, width: 2.2 },
                  { name: `${sim.sensor === "s2" ? "Sentinel-2 band" : "10 nm band"} response`, x: sim.centres, y: sim.band_values, color: "var(--c2)", dots: true, noLine: true },
                ]
              : []
          }
          emptyText="Computing spectrum…"
        />
        <p className="mt-3 text-[11.5px] leading-relaxed" style={{ color: "var(--ink-3)" }}>
          Dots show band-integrated values after spectral response convolution (Gaussian Sentinel-2 SRF approximations, or 10 nm top-hat bins). Fixed model settings: Car = 8 µg cm⁻², Cbrown = 0, anthocyanin = 0, hot-spot = 0.05, soil mix as above.
        </p>
      </Panel>

      {sim && (
        <Panel eyebrow="Band-level output" title="Convolved reflectance by band">
          <div className="overflow-x-auto">
            <table className="table-sci">
              <thead>
                <tr>
                  <th className="lbl">Band</th>
                  <th>Centre (nm)</th>
                  <th>Reflectance</th>
                  <th className="lbl">Relative level</th>
                </tr>
              </thead>
              <tbody>
                {sim.bands.map((b, i) => {
                  const v = sim.band_values[i];
                  const maxV = Math.max(...sim.band_values, 0.01);
                  return (
                    <tr key={b}>
                      <td className="lbl">{sim.sensor === "s2" ? b : `${sim.centres[i]}`}</td>
                      <td>{sim.centres[i].toFixed(0)}</td>
                      <td>{v.toFixed(4)}</td>
                      <td className="lbl">
                        <div className="h-1.5 w-40 overflow-hidden rounded-full" style={{ background: "var(--line)" }}>
                          <div className="h-full rounded-full" style={{ width: `${(v / maxV) * 100}%`, background: "linear-gradient(90deg, var(--c1), var(--c2))" }} />
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Panel>
      )}

      <div className="grid gap-4 md:grid-cols-3">
        {PARAM_KEYS.map((k) => (
          <div key={k} className="panel-flat px-3.5 py-3 text-[12px]" style={{ color: "var(--ink-2)" }}>
            <div className="flex items-baseline justify-between">
              <span className="font-semibold" style={{ color: "var(--ink)" }}>{PARAM_META[k].label}</span>
              <span className="num" style={{ color: "var(--ink-3)" }}>{PARAM_META[k].unit}</span>
            </div>
            <div className="mt-1 leading-relaxed">{PARAM_META[k].desc}</div>
            <div className="num mt-2 text-[15px]" style={{ color: "var(--accent)" }}>{fmtParam(k, cfg.params[k])}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
