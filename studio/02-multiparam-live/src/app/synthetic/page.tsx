"use client";

import React, { useEffect, useMemo, useState, useCallback } from "react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  Legend,
  ScatterChart,
  Scatter,
  Cell,
  ZAxis,
  BarChart,
  Bar,
  Cell as BCell,
} from "recharts";
import { Play, RotateCcw, FlaskConical, Target, Sparkles, BarChart3, LineChart as LineIcon, Download, Copy, Activity } from "lucide-react";
import { ParameterSlider } from "@/components/ui/ParameterSlider";
import { PARAM_META, RETRIEVAL_PARAMS } from "@/lib/store";
import { S2_BANDS, S2_BAND_ORDER, PARAM_COLORS, PARAM_RANGES } from "@/lib/constants";
import { cn, fmt } from "@/lib/utils";

type ForwardResult = {
  wavelengths: number[];
  reflectance: number[];
  rho_leaf: number[];
  tau_leaf: number[];
  s2_reflectance: number[];
  s2_bands: string[];
  params: Record<string, number>;
};

type InversionResult = {
  x: number[];
  x_std?: number[];
  rmse?: number;
  rmse_solution?: number;
  y_mod: number[];
  reflectance_full?: number[];
  n_iter?: number;
  elapsed?: number;
  method: string;
  param_names: string[];
};

const METHOD_INFO: Record<string, { label: string; blurb: string; color: string; icon: any }> = {
  lut: { label: "LUT", blurb: "Look-Up Table (nearest neighbors)", color: "#06b6d4", icon: "▦" },
  optim: { label: "Optimization", blurb: "Nelder-Mead nonlinear least squares", color: "#f59e0b", icon: "⚙" },
  rf: { label: "Random Forest", blurb: "ML regressor trained on LUT", color: "#a855f7", icon: "★" },
  hybrid: { label: "Hybrid", blurb: "RF seed + NM refinement", color: "#10b981", icon: "⟡" },
};

const GROUPS: Array<{ key: "leaf" | "canopy" | "soil" | "geometry"; title: string; params: string[] }> = [
  { key: "leaf", title: "Leaf optics", params: ["N", "Cab", "Car", "Cbrown", "Cw", "Cm"] },
  { key: "canopy", title: "Canopy structure", params: ["LAI", "ALA", "hot"] },
  { key: "soil", title: "Soil background", params: ["psoil"] },
  { key: "geometry", title: "Illumination / view", params: ["sza", "oza", "rAA", "skyl"] },
];

const DEFAULT_PARAMS: Record<string, number> = Object.fromEntries(
  Object.entries(PARAM_META).map(([k, v]) => [k, v.default])
);

export default function SyntheticLab() {
  const [params, setParams] = useState<Record<string, number>>({ ...DEFAULT_PARAMS });
  const [showLeaf, setShowLeaf] = useState(false);
  const [forward, setForward] = useState<ForwardResult | null>(null);
  const [loadingForward, setLoadingForward] = useState(false);
  const [noiseLevel, setNoiseLevel] = useState(0.003);
  const [observedSpectrum, setObservedSpectrum] = useState<number[] | null>(null);
  const [observedNoise, setObservedNoise] = useState(0);
  const [inversions, setInversions] = useState<Record<string, InversionResult | null>>({});
  const [running, setRunning] = useState<Record<string, boolean>>({});
  const [sensitivityData, setSensitivityData] = useState<any>(null);
  const [evalResults, setEvalResults] = useState<Record<string, any>>({});
  const [tab, setTab] = useState<"forward" | "invert" | "sensitivity" | "compare">("forward");

  const updateParam = useCallback((name: string, v: number) => {
    setParams((p) => ({ ...p, [name]: v }));
  }, []);

  const runForward = useCallback(async () => {
    setLoadingForward(true);
    try {
      const r = await fetch("/api/prosail/forward", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ params }),
      });
      const data = await r.json();
      setForward(data.result);
    } finally {
      setLoadingForward(false);
    }
  }, [params]);

  // Auto-run forward when parameters change (debounced)
  useEffect(() => {
    const h = setTimeout(() => runForward(), 180);
    return () => clearTimeout(h);
  }, [params, runForward]);

  // Generate "observed" from forward + optional noise
  const generateObserved = useCallback(() => {
    if (!forward) return;
    const sigma = noiseLevel;
    const noise = forward.s2_reflectance.map(() =>
      sigma * (Math.random() * 2 - 1) * 1.5
    );
    const obs = forward.s2_reflectance.map((v, i) =>
      Math.max(0, Math.min(0.9, v + noise[i]))
    );
    setObservedSpectrum(obs);
    setObservedNoise(sigma);
    setInversions({});
  }, [forward, noiseLevel]);

  const runInversion = useCallback(
    async (method: string, kwargs: any = {}) => {
      if (!observedSpectrum) return;
      setRunning((r) => ({ ...r, [method]: true }));
      try {
        const r = await fetch("/api/prosail/invert", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ y_obs: observedSpectrum, method, kwargs }),
        });
        const data = await r.json();
        setInversions((inv) => ({ ...inv, [method]: { ...data.result, method } }));
      } finally {
        setRunning((r) => ({ ...r, [method]: false }));
      }
    },
    [observedSpectrum]
  );

  const runAllInversions = useCallback(() => {
    runInversion("lut", { k: 30 });
    runInversion("optim", { max_iter: 120 });
    runInversion("rf", {});
    runInversion("hybrid", {});
  }, [runInversion]);

  const runSensitivity = useCallback(async () => {
    const r = await fetch("/api/prosail/sensitivity", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ n: 2000 }) });
    const d = await r.json();
    setSensitivityData(d.result);
  }, []);

  const runEvaluation = useCallback(async (method: string) => {
    const r = await fetch("/api/prosail/evaluate", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ method, n: 50, kwargs: method === "lut" ? { k: 25 } : { max_iter: 80 } }) });
    const d = await r.json();
    setEvalResults((p) => ({ ...p, [method]: d.result }));
  }, []);

  useEffect(() => {
    runSensitivity();
  }, [runSensitivity]);

  // Chart data for full spectrum
  const spectrumData = useMemo(() => {
    if (!forward) return [];
    const step = 5;
    const n = Math.floor((2500 - 400) / step) + 1;
    const arr: any[] = [];
    for (let i = 0; i < n; i++) {
      const wl = 400 + i * step;
      const idx = wl - 400;
      const row: any = { wl };
      row.canopy = forward.reflectance[idx];
      if (showLeaf) {
        row.leaf_r = forward.rho_leaf[idx];
        row.leaf_t = forward.tau_leaf[idx];
      }
      arr.push(row);
    }
    return arr;
  }, [forward, showLeaf]);

  // S2 band data (discrete)
  const s2Data = useMemo(() => {
    if (!forward) return [];
    return S2_BAND_ORDER.map((b) => {
      const idx = forward.s2_bands.indexOf(b);
      const v = forward.s2_reflectance[idx];
      const obs = observedSpectrum?.[idx];
      return {
        band: b,
        wl: S2_BANDS[b].wl,
        model: v,
        observed: obs,
        color: S2_BANDS[b].color,
      };
    });
  }, [forward, observedSpectrum]);

  // Inversion chart: compare methods vs truth
  const inversionChartData = useMemo(() => {
    if (!forward) return [];
    const step = 5;
    const n = Math.floor((2500 - 400) / step) + 1;
    const arr: any[] = [];
    for (let i = 0; i < n; i++) {
      const wl = 400 + i * step;
      const idx = wl - 400;
      const row: any = { wl, truth: forward.reflectance[idx] };
      for (const [m, res] of Object.entries(inversions)) {
        if (res?.reflectance_full) row[m] = res.reflectance_full[idx];
      }
      arr.push(row);
    }
    return arr;
  }, [forward, inversions]);

  // Per-method, per-parameter bar chart of (est - true)
  const paramErrorData = useMemo(() => {
    if (!forward) return [];
    return RETRIEVAL_PARAMS.map((p) => {
      const true_v = forward.params[p];
      const row: any = { param: p, true: true_v };
      for (const [m, res] of Object.entries(inversions)) {
        if (!res) continue;
        const idx = res.param_names.indexOf(p);
        if (idx >= 0) row[m] = res.x[idx];
      }
      return row;
    });
  }, [forward, inversions]);

  const methodKeys = Object.keys(METHOD_INFO);

  const residualBarData = useMemo(() => {
    if (!observedSpectrum || !forward) return [];
    return S2_BAND_ORDER.map((b) => {
      const idx = forward.s2_bands.indexOf(b);
      const obs = observedSpectrum[idx];
      const row: any = { band: b };
      for (const [m, res] of Object.entries(inversions)) {
        if (!res) continue;
        row[m] = res.y_mod[idx] - obs;
      }
      return row;
    });
  }, [inversions, observedSpectrum, forward]);

  return (
    <div className="p-5 flex flex-col gap-4">
      {/* Tabs */}
      <div className="flex items-center border-b gap-1">
        {[
          { k: "forward", label: "Forward Simulation", icon: FlaskConical },
          { k: "invert", label: "Inversion", icon: Target },
          { k: "sensitivity", label: "Sensitivity Analysis", icon: Sparkles },
          { k: "compare", label: "Algorithm Benchmark", icon: BarChart3 },
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.k}
              onClick={() => setTab(t.k as any)}
              className={cn("tab-btn flex items-center gap-1.5", tab === t.k && "active")}
            >
              <Icon size={14} /> {t.label}
            </button>
          );
        })}
      </div>

      {tab === "forward" && (
        <div className="grid grid-cols-12 gap-4 fade-in">
          {/* Parameter panel */}
          <div className="col-span-3 flex flex-col gap-3">
            <div className="panel p-4 space-y-4">
              <div className="flex items-center justify-between">
                <div className="text-[13px] font-bold flex items-center gap-2">
                  <Activity size={15} className="text-cyan-400" />
                  Biophysical Parameters
                </div>
                <button
                  onClick={() => setParams({ ...DEFAULT_PARAMS })}
                  className="btn btn-ghost p-1.5"
                  title="Reset to defaults"
                >
                  <RotateCcw size={13} />
                </button>
              </div>
              {GROUPS.map((g) => (
                <div key={g.key}>
                  <div className="label mb-2">{g.title}</div>
                  <div className="space-y-3">
                    {g.params.map((p) => (
                      <ParameterSlider
                        key={p}
                        name={p}
                        value={params[p] ?? DEFAULT_PARAMS[p]}
                        onChange={(v) => updateParam(p, v)}
                        size="sm"
                      />
                    ))}
                  </div>
                </div>
              ))}
              <label className="flex items-center gap-2 text-[12px] text-[var(--text-muted)] pt-2 border-t">
                <input
                  type="checkbox"
                  checked={showLeaf}
                  onChange={(e) => setShowLeaf(e.target.checked)}
                  className="accent-cyan-500"
                />
                Show leaf R / T
              </label>
            </div>

            <div className="panel p-4">
              <div className="label mb-2">Observation noise</div>
              <ParameterSlider
                name="sza" // reuse component with custom values? Actually just build inline
                value={0}
                onChange={() => {}}
                disabled
              />
              <div />
              <div className="flex items-center gap-3 mt-1">
                <input
                  type="range"
                  min={0}
                  max={0.02}
                  step={0.001}
                  value={noiseLevel}
                  onChange={(e) => setNoiseLevel(parseFloat(e.target.value))}
                  className="slider flex-1"
                />
                <span className="mono text-[11px] w-10 text-right">
                  σ = {noiseLevel.toFixed(3)}
                </span>
              </div>
              <button
                onClick={generateObserved}
                disabled={!forward}
                className="btn btn-primary w-full mt-3 justify-center"
              >
                <Sparkles size={14} />
                Generate synthetic observation
              </button>
              {observedSpectrum && (
                <div className="text-[10px] text-[var(--text-faint)] mt-2 text-center">
                  Synthetic S2 observation (σ = {observedNoise.toFixed(3)}) ready
                </div>
              )}
            </div>
          </div>

          {/* Spectra panel */}
          <div className="col-span-9 flex flex-col gap-4">
            <div className="panel p-4">
              <div className="flex items-center justify-between mb-2">
                <div>
                  <div className="text-[13px] font-bold">Canopy reflectance spectrum</div>
                  <div className="text-[11px] text-[var(--text-faint)]">
                    PROSPECT-5 + 4SAIL · 400–2500 nm @ 1 nm resolution
                  </div>
                </div>
                <div className="flex items-center gap-2 text-[11px]">
                  {loadingForward && (
                    <span className="text-[var(--text-faint)] mono">
                      computing...
                    </span>
                  )}
                  <div className="pulse-dot" />
                  <span className="mono text-[var(--text-muted)]">LIVE</span>
                </div>
              </div>
              <ResponsiveContainer width="100%" height={320}>
                <LineChart data={spectrumData} margin={{ top: 10, right: 20, bottom: 25, left: 10 }}>
                  <CartesianGrid strokeDasharray="2 3" stroke="var(--grid)" vertical={false} />
                  <XAxis
                    dataKey="wl"
                    type="number"
                    domain={[400, 2500]}
                    tickCount={12}
                    label={{ value: "wavelength (nm)", position: "insideBottom", offset: -15, fill: "var(--text-faint)", fontSize: 11 }}
                  />
                  <YAxis
                    domain={[0, 0.7]}
                    tickFormatter={(v) => v.toFixed(2)}
                    label={{ value: "reflectance", angle: -90, position: "insideLeft", fill: "var(--text-faint)", fontSize: 11 }}
                    width={40}
                  />
                  <Tooltip
                    contentStyle={{
                      background: "var(--bg-elevated)",
                      border: "1px solid var(--border)",
                      borderRadius: 8,
                      fontSize: 11,
                      fontFamily: "var(--mono)",
                    }}
                    labelFormatter={(v) => `${Math.round(Number(v))} nm`}
                  />
                  <Legend verticalAlign="top" height={22} wrapperStyle={{ fontSize: 11 }} />
                  {Object.entries(S2_BANDS).map(([band, info]) => (
                    <ReferenceLine key={band} x={info.wl} stroke="var(--border-strong)" strokeDasharray="1 2" />
                  ))}
                  <Line
                    type="monotone"
                    dataKey="canopy"
                    name="Canopy BRF"
                    stroke="#22d3ee"
                    strokeWidth={2.2}
                    dot={false}
                    isAnimationActive={false}
                  />
                  {showLeaf && (
                    <>
                      <Line
                        type="monotone"
                        dataKey="leaf_r"
                        name="Leaf reflectance"
                        stroke="#fbbf24"
                        strokeWidth={1.5}
                        strokeDasharray="3 3"
                        dot={false}
                        isAnimationActive={false}
                      />
                      <Line
                        type="monotone"
                        dataKey="leaf_t"
                        name="Leaf transmittance"
                        stroke="#f472b6"
                        strokeWidth={1.5}
                        strokeDasharray="3 3"
                        dot={false}
                        isAnimationActive={false}
                      />
                    </>
                  )}
                </LineChart>
              </ResponsiveContainer>
            </div>

            {/* S2 band reflectances */}
            <div className="panel p-4">
              <div className="flex items-center justify-between mb-2">
                <div>
                  <div className="text-[13px] font-bold">Sentinel-2 band reflectances</div>
                  <div className="text-[11px] text-[var(--text-faint)]">
                    Convolved with Gaussian spectral response functions
                  </div>
                </div>
                {observedSpectrum && (
                  <div className="flex gap-2 text-[11px]">
                    <span className="chip">With synthetic noise σ={observedNoise.toFixed(3)}</span>
                  </div>
                )}
              </div>
              <ResponsiveContainer width="100%" height={180}>
                <LineChart data={s2Data} margin={{ top: 10, right: 20, bottom: 25, left: 10 }}>
                  <CartesianGrid strokeDasharray="2 3" stroke="var(--grid)" vertical={false} />
                  <XAxis dataKey="wl" type="number" domain={[420, 2300]} tickFormatter={(v) => {
                    const b = Object.entries(S2_BANDS).find(([, x]) => x.wl === v);
                    return b ? b[0] : "";
                  }}
                    label={{ value: "Sentinel-2 band", position: "insideBottom", offset: -15, fill: "var(--text-faint)", fontSize: 11 }}
                  />
                  <YAxis domain={[0, 0.6]} tickFormatter={(v) => v.toFixed(2)} width={35} label={{ value: "ρ", angle: -90, position: "insideLeft", fill: "var(--text-faint)", fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{ background: "var(--bg-elevated)", border: "1px solid var(--border)", borderRadius: 8, fontSize: 11, fontFamily: "var(--mono)" }}
                    labelFormatter={(v) => {
                      const b = Object.entries(S2_BANDS).find(([, x]) => x.wl === v);
                      return `${b?.[0] ?? v} (${Math.round(Number(v))} nm)`;
                    }}
                    formatter={(v: any) => (typeof v === 'number' ? v.toFixed(4) : v)}
                  />
                  <Line type="monotone" dataKey="model" name="Modeled" stroke="#22d3ee" strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
                  {observedSpectrum && (
                    <Line type="monotone" dataKey="observed" name="Observed (noisy)" stroke="#f97316" strokeWidth={2} strokeDasharray="4 3" dot={{ r: 4, fill: "#f97316" }} isAnimationActive={false} />
                  )}
                </LineChart>
              </ResponsiveContainer>

              {/* Vegetation indices */}
              {forward && (
                <div className="grid grid-cols-4 gap-2 mt-3">
                  {(() => {
                    const b4 = forward.s2_reflectance[2];
                    const b8 = forward.s2_reflectance[6];
                    const b11 = forward.s2_reflectance[8];
                    const b12 = forward.s2_reflectance[9];
                    const ndvi = (b8 - b4) / (b8 + b4 + 1e-9);
                    const ndwi = (b8 - b11) / (b8 + b11 + 1e-9);
                    const ndbi = (b11 - b8) / (b11 + b8 + 1e-9);
                    const msavi = 0.5 * (2 * b8 + 1 - Math.sqrt(Math.pow(2 * b8 + 1, 2) - 8 * (b8 - b4)));
                    const indices = [
                      { n: "NDVI", v: ndvi, info: "Greenness" },
                      { n: "NDWI", v: ndwi, info: "Water content" },
                      { n: "MSAVI", v: msavi, info: "Soil-adjusted LAI" },
                      { n: "NDBI", v: ndbi, info: "Built/soil" },
                    ];
                    return indices.map((ind) => (
                      <div key={ind.n} className="metric-tile">
                        <div className="metric-label">{ind.n}</div>
                        <div className="metric-value" style={{ fontSize: 18 }}>{ind.v.toFixed(3)}</div>
                        <div className="text-[10px] text-[var(--text-faint)] mt-0.5">{ind.info}</div>
                      </div>
                    ));
                  })()}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {tab === "invert" && (
        <div className="grid grid-cols-12 gap-4 fade-in">
          <div className="col-span-12 flex items-center justify-between">
            <div>
              <div className="text-[15px] font-bold flex items-center gap-2">
                <Target size={18} className="text-cyan-400" />
                Inversion: retrieve biophysical parameters from reflectance
              </div>
              <div className="text-[12px] text-[var(--text-faint)]">
                {observedSpectrum
                  ? "Synthetic observation ready. Run one or more inversion methods."
                  : "Go to the Forward Simulation tab and generate a synthetic observation first."}
              </div>
            </div>
            <div className="flex items-center gap-2">
              {!observedSpectrum && forward && (
                <button className="btn" onClick={generateObserved}>
                  <Sparkles size={14} /> Generate observation first
                </button>
              )}
              <button
                className="btn btn-primary"
                onClick={runAllInversions}
                disabled={!observedSpectrum}
              >
                <Play size={14} /> Run all methods
              </button>
            </div>
          </div>

          {/* Method cards */}
          <div className="col-span-12 grid grid-cols-4 gap-3">
            {Object.entries(METHOD_INFO).map(([m, info]) => {
              const res = inversions[m];
              const isRunning = running[m];
              return (
                <div key={m} className="panel p-4 flex flex-col gap-2">
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="flex items-center gap-2">
                        <span
                          className="text-lg"
                          style={{ color: info.color }}
                        >
                          {info.icon}
                        </span>
                        <div className="text-[13px] font-bold">{info.label}</div>
                      </div>
                      <div className="text-[10px] text-[var(--text-faint)]">
                        {info.blurb}
                      </div>
                    </div>
                    <button
                      className="btn btn-primary py-1 px-2 text-xs"
                      disabled={!observedSpectrum || isRunning}
                      onClick={() => runInversion(m, m === "lut" ? { k: 30 } : m === "optim" ? { max_iter: 120 } : {})}
                    >
                      {isRunning ? "..." : res ? "Re-run" : "Run"}
                    </button>
                  </div>
                  {res ? (
                    <div className="mt-1 space-y-1.5">
                      {res.param_names.map((p, i) => {
                        const true_val = forward?.params[p];
                        const est = res.x[i];
                        const lo = PARAM_RANGES[p][0];
                        const hi = PARAM_RANGES[p][1];
                        const pct = ((est - lo) / (hi - lo)) * 100;
                        const truePct = true_val !== undefined ? ((true_val - lo) / (hi - lo)) * 100 : undefined;
                        return (
                          <div key={p}>
                            <div className="flex items-center justify-between text-[11px]">
                              <span className="text-[var(--text-muted)]">{p}</span>
                              <span className="mono font-semibold" style={{ color: info.color }}>
                                {fmt(est, 3)}
                                {true_val !== undefined && (
                                  <span className="text-[var(--text-faint)] ml-1.5 text-[10px]">
                                    (true: {fmt(true_val, 2)})
                                  </span>
                                )}
                              </span>
                            </div>
                            <div className="h-1.5 bg-[var(--border)] rounded mt-0.5 relative">
                              <div
                                className="absolute top-0 left-0 h-full rounded"
                                style={{
                                  width: `${pct}%`,
                                  background: info.color,
                                  opacity: 0.5,
                                }}
                              />
                              {truePct !== undefined && (
                                <div
                                  className="absolute top-[-2px] w-0.5 h-3 bg-emerald-400"
                                  style={{ left: `${truePct}%` }}
                                />
                              )}
                            </div>
                          </div>
                        );
                      })}
                      <div className="flex items-center justify-between pt-1.5 mt-1.5 border-t text-[10px]">
                        <span className="text-[var(--text-faint)]">RMSE</span>
                        <span className="mono font-semibold" style={{ color: info.color }}>
                          {fmt(res.rmse_solution ?? res.rmse ?? 0, 4)}
                        </span>
                      </div>
                      {res.elapsed !== undefined && (
                        <div className="flex items-center justify-between text-[10px]">
                          <span className="text-[var(--text-faint)]">Time</span>
                          <span className="mono">{(res.elapsed * 1000).toFixed(0)} ms</span>
                        </div>
                      )}
                      {res.n_iter !== undefined && (
                        <div className="flex items-center justify-between text-[10px]">
                          <span className="text-[var(--text-faint)]">Iterations</span>
                          <span className="mono">{res.n_iter}</span>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="text-[11px] text-[var(--text-faint)] italic mt-2">
                      {isRunning ? "Running..." : "Not run yet"}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Retrieved spectra vs truth */}
          <div className="col-span-8 panel p-4">
            <div className="text-[13px] font-bold mb-1">Fitted reflectance vs. true canopy</div>
            <div className="text-[11px] text-[var(--text-faint)] mb-2">
              Full-resolution (400–2500 nm) comparison
            </div>
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={inversionChartData} margin={{ top: 10, right: 20, bottom: 20, left: 10 }}>
                <CartesianGrid strokeDasharray="2 3" stroke="var(--grid)" vertical={false} />
                <XAxis dataKey="wl" type="number" domain={[400, 2500]} label={{ value: "nm", position: "insideBottom", offset: -10, fill: "var(--text-faint)", fontSize: 10 }} />
                <YAxis domain={[0, 0.7]} tickFormatter={(v) => v.toFixed(2)} width={35} />
                <Tooltip
                  contentStyle={{ background: "var(--bg-elevated)", border: "1px solid var(--border)", borderRadius: 8, fontSize: 11, fontFamily: "var(--mono)" }}
                  labelFormatter={(v) => `${Math.round(Number(v))} nm`}
                  formatter={(v: any) => typeof v === "number" ? v.toFixed(4) : v}
                />
                <Legend verticalAlign="top" height={20} wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="truth" name="True" stroke="#22d3ee" strokeWidth={2.5} dot={false} isAnimationActive={false} />
                {Object.entries(inversions).map(([m, res]) =>
                  res?.reflectance_full ? (
                    <Line
                      key={m}
                      type="monotone"
                      dataKey={m}
                      name={METHOD_INFO[m].label}
                      stroke={METHOD_INFO[m].color}
                      strokeWidth={1.6}
                      strokeDasharray={m === "lut" ? "5 4" : undefined}
                      dot={false}
                      isAnimationActive={false}
                    />
                  ) : null
                )}
              </LineChart>
            </ResponsiveContainer>
          </div>

          {/* S2 residual chart */}
          <div className="col-span-4 panel p-4">
            <div className="text-[13px] font-bold mb-1">S2 residuals by band</div>
            <div className="text-[11px] text-[var(--text-faint)] mb-2">
              Modeled minus observed (noisy)
            </div>
            <ResponsiveContainer width="100%" height={280}>
              <BarChart
                data={residualBarData}
                margin={{ top: 10, right: 10, bottom: 20, left: 0 }}
              >
                <CartesianGrid strokeDasharray="2 3" stroke="var(--grid)" vertical={false} />
                <XAxis dataKey="band" tick={{ fontSize: 9 }} />
                <YAxis tickFormatter={(v) => v.toFixed(2)} width={35} />
                <Tooltip
                  contentStyle={{ background: "var(--bg-elevated)", border: "1px solid var(--border)", borderRadius: 8, fontSize: 10, fontFamily: "var(--mono)" }}
                  formatter={(v: any) => typeof v === "number" ? v.toFixed(4) : v}
                />
                <ReferenceLine y={0} stroke="var(--border-strong)" />
                {Object.keys(inversions).map((m) => (
                  <Bar key={m} dataKey={m} fill={METHOD_INFO[m].color} />
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {tab === "sensitivity" && (
        <div className="grid grid-cols-12 gap-4 fade-in">
          <div className="col-span-7 panel p-4">
            <div className="text-[13px] font-bold mb-1">Total sensitivity (first-order)</div>
            <div className="text-[11px] text-[var(--text-faint)] mb-3">
              Fraction of S2 reflectance variance explained by each parameter (ANOVA on LUT).
            </div>
            {sensitivityData && (
              <ResponsiveContainer width="100%" height={380}>
                <BarChart
                  data={sensitivityData.param_names.map((p: string, i: number) => ({
                    param: p,
                    sensitivity: sensitivityData.total[i],
                    fill: PARAM_COLORS[p] ?? "#888",
                  }))}
                  margin={{ top: 10, right: 20, bottom: 30, left: 20 }}
                  layout="vertical"
                >
                  <CartesianGrid strokeDasharray="2 3" stroke="var(--grid)" horizontal={false} />
                  <XAxis type="number" domain={[0, 0.5]} tickFormatter={(v) => v.toFixed(2)} label={{ value: "Sensitivity index", position: "insideBottom", offset: -10, fill: "var(--text-faint)", fontSize: 11 }} />
                  <YAxis type="category" dataKey="param" width={50} tick={{ fontSize: 12 }} />
                  <Tooltip
                    cursor={{ fill: "var(--bg-subtle)" }}
                    contentStyle={{ background: "var(--bg-elevated)", border: "1px solid var(--border)", borderRadius: 8, fontSize: 11 }}
                  />
                  <Bar dataKey="sensitivity" radius={[0, 4, 4, 0]}>
                    {sensitivityData.param_names.map((p: string, i: number) => (
                      <BCell key={p} fill={PARAM_COLORS[p] ?? "#888"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
          <div className="col-span-5 panel p-4">
            <div className="text-[13px] font-bold mb-1">Per-band sensitivity</div>
            <div className="text-[11px] text-[var(--text-faint)] mb-3">
              Which parameters matter at which Sentinel-2 bands.
            </div>
            {sensitivityData && (
              <ResponsiveContainer width="100%" height={380}>
                <BarChart
                  data={S2_BAND_ORDER.map((b, i) => {
                    const row: any = { band: b };
                    sensitivityData.param_names.forEach((p: string, j: number) => {
                      row[p] = sensitivityData.per_band[j][i];
                    });
                    return row;
                  })}
                  margin={{ top: 10, right: 10, bottom: 20, left: 0 }}
                >
                  <CartesianGrid strokeDasharray="2 3" stroke="var(--grid)" vertical={false} />
                  <XAxis dataKey="band" tick={{ fontSize: 9 }} />
                  <YAxis tickFormatter={(v) => v.toFixed(2)} width={30} />
                  <Tooltip
                    contentStyle={{ background: "var(--bg-elevated)", border: "1px solid var(--border)", borderRadius: 8, fontSize: 10 }}
                  />
                  <Legend wrapperStyle={{ fontSize: 10 }} />
                  {sensitivityData.param_names.map((p: string) => (
                    <Bar key={p} dataKey={p} stackId="a" fill={PARAM_COLORS[p] ?? "#888"} />
                  ))}
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
          <div className="col-span-12 panel p-4">
            <div className="text-[12px] font-semibold mb-1 text-[var(--text-muted)]">
              Interpretation
            </div>
            <div className="grid grid-cols-3 gap-3 text-[11.5px] leading-relaxed text-[var(--text-muted)]">
              <div>
                <b className="text-[color:var(--text)]">LAI</b> dominates the near-infrared
                plateau (B6–B8a) through multiple scattering, and also governs canopy
                shadow in the red.
              </div>
              <div>
                <b className="text-[color:var(--text)]">Cab</b> controls the visible band
                depth (B2, B3, B4, B5) — retrieval is most robust in the red and red-edge.
              </div>
              <div>
                <b className="text-[color:var(--text)]">Cw</b> (EWT) is concentrated in
                SWIR bands (B11, B12) and to a lesser extent B8a, with sensitivity to
                canopy water content.
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === "compare" && (
        <div className="grid grid-cols-12 gap-4 fade-in">
          <div className="col-span-12 flex items-center justify-between">
            <div>
              <div className="text-[15px] font-bold flex items-center gap-2">
                <BarChart3 size={18} className="text-cyan-400" />
                Algorithm Benchmark
              </div>
              <div className="text-[12px] text-[var(--text-faint)]">
                Compare inversion methods against ground truth (N=50, synthetic noise σ=0.003).
              </div>
            </div>
            <div className="flex gap-2">
              {Object.keys(METHOD_INFO).map((m) => (
                <button
                  key={m}
                  className={cn("btn text-xs", evalResults[m] ? "btn-ghost" : "btn-primary")}
                  onClick={() => runEvaluation(m)}
                  disabled={!!evalResults[m]}
                >
                  {evalResults[m] ? "✓ " : ""}Benchmark {METHOD_INFO[m].label}
                </button>
              ))}
            </div>
          </div>

          <div className="col-span-12 panel p-4">
            <div className="text-[13px] font-bold mb-2">RMSE by parameter & method</div>
            <div className="grid grid-cols-6 gap-3">
              {RETRIEVAL_PARAMS.map((p) => (
                <div key={p} className="panel-subtle p-3">
                  <div className="text-[11px] font-bold text-[var(--text-muted)] mb-2">{p}</div>
                  <div className="space-y-1.5">
                    {Object.keys(METHOD_INFO).map((m) => {
                      const info = METHOD_INFO[m];
                      const ev = evalResults[m];
                      const rmse = ev?.metrics?.find((x: any) => x.param === p)?.rmse;
                      const r2 = ev?.metrics?.find((x: any) => x.param === p)?.r2;
                      return (
                        <div key={m} className="flex items-center justify-between text-[11px]">
                          <span style={{ color: info.color }} className="font-semibold">
                            {info.label}
                          </span>
                          <span className="mono">
                            {rmse !== undefined ? (
                              <>
                                {rmse.toFixed(3)}
                                <span className="text-[var(--text-faint)] ml-1">
                                  (R²={r2.toFixed(2)})
                                </span>
                              </>
                            ) : (
                              <span className="text-[var(--text-faint)]">—</span>
                            )}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="col-span-12 panel p-4">
            <div className="text-[13px] font-bold mb-2">Summary</div>
            <div className="grid grid-cols-4 gap-3">
              {Object.entries(METHOD_INFO).map(([m, info]) => {
                const ev = evalResults[m];
                return (
                  <div key={m} className="metric-tile" style={{ borderLeft: `3px solid ${info.color}` }}>
                    <div className="metric-label">{info.label}</div>
                    <div className="metric-value">
                      {ev ? fmt(ev.mean_rmse_spectral, 4) : "—"}
                    </div>
                    <div className="text-[10px] text-[var(--text-faint)] mt-0.5">
                      mean spectral RMSE
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="col-span-12 panel p-4 text-[11.5px] text-[var(--text-muted)] leading-relaxed">
            <b className="text-[var(--text)]">Method notes:</b>{" "}
            <b>LUT</b> inversion is fast and robust for large tables (here 4000 samples)
            but limited by table density. <b>Nelder-Mead</b> optimization converges to
            lower RMSE but can get trapped in local minima; seeding with{" "}
            <b>RF</b> (the hybrid approach) gives speed + accuracy. The RF regressor gives
            instant predictions but is biased by LUT sampling and cannot extrapolate.
          </div>
        </div>
      )}
    </div>
  );
}
