"use client";
import { useMemo, useState } from "react";
import { Play, Save, RotateCcw, Crosshair, TrendingUp, GitCompareArrows, CalendarRange } from "lucide-react";
import {
  prosail, addNoise, DEFAULT_PARAMS, PRESETS, PARAM_DEFS, FULL_WAVELENGTHS, S2_BANDS,
  type ProsailParams,
} from "@/lib/prosail";
import {
  ALGORITHMS, invertLM, invertAdam, invertRandom, invertDE, invertLutHybrid,
  sensitivityOAT, jacobianSensitivity, type InversionResult, type ParamKey,
} from "@/lib/inversion";
import { SpectralChart } from "@/components/SpectralChart";
import { LineChart, BarChart } from "@/components/charts";
import { Panel, SliderRow, Stat, ProgressBar, fmt, downloadFile } from "@/components/ui";

const FREE_DEFAULT: ParamKey[] = ["Cab", "LAI", "Cw", "Cm"];
const ALGO_COLORS: Record<string, string> = { "LUT+LM": "#60a5fa", LM: "#34d399", Adam: "#fbbf24", Random: "#a78bfa", DE: "#f87171" };
const DOYS = [110, 140, 170, 200, 230, 260];

export default function SyntheticPage() {
  const [truth, setTruth] = useState<ProsailParams>({ ...DEFAULT_PARAMS, ...PRESETS.wheat.params });
  const [free, setFree] = useState<ParamKey[]>(FREE_DEFAULT);
  const [init, setInit] = useState<Partial<ProsailParams>>({ Cab: 25, LAI: 2, Cw: 0.04, Cm: 0.03 });
  const [noise, setNoise] = useState(0.003);
  const [seed, setSeed] = useState(42);
  const [algo, setAlgo] = useState("LM");
  const [bandMode, setBandMode] = useState<"full" | "s2">("full");
  const [logY, setLogY] = useState(false);
  const [result, setResult] = useState<InversionResult | null>(null);
  const [compare, setCompare] = useState<InversionResult[]>([]);
  const [running, setRunning] = useState(false);
  const [animN, setAnimN] = useState(0);
  const [sensParam, setSensParam] = useState<ParamKey>("Cab");
  const [saved, setSaved] = useState("");
  const [tab, setTab] = useState<"invert" | "compare" | "sens" | "temporal">("invert");

  const wavelengths = bandMode === "full" ? FULL_WAVELENGTHS : S2_BANDS.map((b) => b.center);
  const observed = useMemo(() => {
    const clean = Array.from(prosail(truth, wavelengths).rsot);
    return addNoise(clean, noise, seed);
  }, [truth, wavelengths, noise, seed]);

  const modeled = result ? result.modeled : observed;
  const residuals = useMemo(() => observed.map((o, i) => o - modeled[i]), [observed, modeled]);

  const runInversion = (key: string) => {
    const req = { observed, wavelengths, freeParams: free, fixed: truth, init, seed };
    let res: InversionResult;
    if (key === "LUT") res = invertLutHybrid(req);
    else if (key === "LM") res = invertLM(req);
    else if (key === "Adam") res = invertAdam(req);
    else if (key === "Random") res = invertRandom(req);
    else res = invertDE(req);
    setResult(res);
    setAnimN(0);
    // animate trace reveal
    const total = res.trace.length;
    let n = 0;
    const step = Math.max(1, Math.floor(total / 24));
    const iv = setInterval(() => {
      n += step;
      setAnimN(Math.min(n, total));
      if (n >= total) clearInterval(iv);
    }, 40);
  };

  const runAll = () => {
    setRunning(true);
    setTimeout(() => {
      const req = { observed, wavelengths, freeParams: free, fixed: truth, init, seed };
      const results = Object.keys(ALGORITHMS).map((key) => {
        if (key === "LUT") return invertLutHybrid(req);
        if (key === "LM") return invertLM(req);
        if (key === "Adam") return invertAdam(req);
        if (key === "Random") return invertRandom(req);
        return invertDE(req);
      });
      setCompare(results);
      setRunning(false);
    }, 30);
  };

  const sens = useMemo(() => {
    const d = PARAM_DEFS[sensParam];
    const vals = Array.from({ length: 13 }, (_, i) => d.min + ((d.max - d.min) * i) / 12);
    return sensitivityOAT(truth, wavelengths, sensParam, vals);
  }, [truth, wavelengths, sensParam]);

  const jac = useMemo(() => jacobianSensitivity(truth, wavelengths, free), [truth, wavelengths, free]);

  const temporal = useMemo(() => {
    // phenology: logistic growth for Cab/LAI, water stress dip for Cw
    return DOYS.map((doy) => {
      const t = (doy - 110) / 150;
      const growth = 1 / (1 + Math.exp(-(t - 0.35) * 8));
      const sen = t > 0.75 ? 1 - (t - 0.75) * 1.6 : 1;
      return {
        doy,
        Cab: Math.max(5, truth.Cab * (0.35 + 0.65 * growth) * sen),
        LAI: Math.max(0.3, truth.LAI * (0.25 + 0.75 * growth) * (t > 0.8 ? 1 - (t - 0.8) * 1.2 : 1)),
        Cw: truth.Cw * (0.6 + 0.4 * Math.sin(t * Math.PI)),
      };
    });
  }, [truth]);

  const saveExperiment = async () => {
    const res = await fetch("/api/experiments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: `Synthetic · ${algo} · ${bandMode === "full" ? "hyperspectral" : "Sentinel-2"} · seed ${seed}`,
        kind: "synthetic",
        params: { truth, free, init, noise, seed, algorithm: algo, bandMode },
        results: result ? { retrieved: result.params, rmse: result.rmse, nfev: result.nfev, trace: result.trace } : null,
        notes: "",
      }),
    });
    const row = await res.json();
    setSaved(row.id ? `Saved · ${row.id.slice(0, 8)}` : "Save failed");
    setTimeout(() => setSaved(""), 3000);
  };

  const exportJSON = () => {
    downloadFile("prosail-experiment.json", JSON.stringify({
      truth, free, init, noise, seed, algorithm: algo, bandMode,
      observed, result: result ? { params: result.params, rmse: result.rmse, trace: result.trace } : null,
    }, null, 2));
  };

  const toggleFree = (k: ParamKey) =>
    setFree((f) => (f.includes(k) ? f.filter((x) => x !== k) : [...f, k]));

  return (
    <div className="space-y-4">
      <div className="grid xl:grid-cols-[300px_1fr_340px] gap-4 items-start">
        {/* ── Forward model controls ── */}
        <Panel title="Forward model" sub="Ground-truth canopy (PROSPECT-D + SAILh)" right={
          <button className="btn !py-1 !px-2 !text-[11px]" onClick={() => setTruth({ ...DEFAULT_PARAMS })} aria-label="Reset">
            <RotateCcw size={12} />
          </button>
        }>
          <div className="flex flex-wrap gap-1.5 mb-3">
            {Object.entries(PRESETS).map(([k, p]) => (
              <button key={k} className="chip hover:border-[var(--accent)]" onClick={() => setTruth({ ...DEFAULT_PARAMS, ...p.params })}>
                {p.label}
              </button>
            ))}
          </div>
          <div className="space-y-1 max-h-[520px] overflow-y-auto pr-1">
            {(Object.keys(PARAM_DEFS) as ParamKey[]).map((k) => (
              <SliderRow key={k} k={k} value={truth[k]} onChange={(v) => setTruth({ ...truth, [k]: v })} />
            ))}
          </div>
        </Panel>

        {/* ── Spectrum ── */}
        <Panel
          title="Canopy spectrum" sub="Observed (truth + noise) vs retrieved model"
          right={
            <div className="flex gap-1">
              <button className={`tab-btn ${bandMode === "full" ? "active" : ""}`} onClick={() => setBandMode("full")}>400–2500 nm</button>
              <button className={`tab-btn ${bandMode === "s2" ? "active" : ""}`} onClick={() => setBandMode("s2")}>Sentinel-2</button>
              <button className={`tab-btn ${logY ? "active" : ""}`} onClick={() => setLogY(!logY)}>log</button>
            </div>
          }
        >
          <SpectralChart
            wavelengths={wavelengths}
            series={[
              { label: "Observed", color: "#e4ede7", data: observed, width: 1.6 },
              ...(result ? [{ label: `Retrieved (${result.algorithm})`, color: "#34d399", data: result.modeled, width: 1.8 }] : []),
            ]}
            height={300}
            logY={logY}
            showBands={bandMode === "s2"}
            residuals={result ? residuals : undefined}
            xRange={bandMode === "full" ? [400, 2500] : [450, 2250]}
          />
          <div className="grid grid-cols-4 gap-2 mt-3">
            <Stat label="Noise σ" value={noise.toFixed(3)} />
            <Stat label="Seed" value={String(seed)} />
            <Stat label="Bands" value={String(wavelengths.length)} />
            <Stat label="Free params" value={String(free.length)} />
          </div>
          <div className="grid grid-cols-2 gap-3 mt-3">
            <div>
              <label className="panel-title">Noise σ</label>
              <input type="range" min={0} max={0.02} step={0.001} value={noise} onChange={(e) => setNoise(parseFloat(e.target.value))} />
            </div>
            <div>
              <label className="panel-title">Seed</label>
              <input className="input mono !py-1.5" type="number" value={seed} onChange={(e) => setSeed(parseInt(e.target.value) || 0)} />
            </div>
          </div>
        </Panel>

        {/* ── Inversion setup ── */}
        <Panel title="Inversion setup" sub="Select free parameters & starting guess">
          <div className="panel-title mb-1.5">Free parameters</div>
          <div className="flex flex-wrap gap-1.5 mb-3">
            {(Object.keys(PARAM_DEFS) as ParamKey[]).map((k) => (
              <button
                key={k}
                className={`chip ${free.includes(k) ? "chip-accent" : ""}`}
                onClick={() => toggleFree(k)}
              >
                {k}
              </button>
            ))}
          </div>
          <div className="panel-title mb-1.5">Starting guess (init)</div>
          <div className="space-y-1 mb-3">
            {free.map((k) => (
              <SliderRow key={k} k={k} value={init[k] ?? truth[k]} onChange={(v) => setInit({ ...init, [k]: v })} />
            ))}
          </div>
          <div className="panel-title mb-1.5">Algorithm</div>
          <div className="grid grid-cols-2 gap-1.5 mb-3">
            {Object.entries(ALGORITHMS).map(([k, a]) => (
              <button key={k} className={`tab-btn text-left ${algo === k ? "active" : ""}`} onClick={() => setAlgo(k)}>
                {a.label}
              </button>
            ))}
          </div>
          <button className="btn btn-primary w-full justify-center" onClick={() => runInversion(algo)} disabled={free.length === 0}>
            <Play size={14} /> Run inversion
          </button>
          <button className="btn w-full justify-center mt-2" onClick={runAll} disabled={running || free.length === 0}>
            <GitCompareArrows size={14} /> {running ? "Running…" : "Compare all algorithms"}
          </button>
          {running && <div className="mt-3"><ProgressBar frac={0.5} label="Inverting" /></div>}
          <div className="flex gap-2 mt-3">
            <button className="btn flex-1 justify-center" onClick={saveExperiment} disabled={!result}>
              <Save size={13} /> Save
            </button>
            <button className="btn flex-1 justify-center" onClick={exportJSON}>Export JSON</button>
          </div>
          {saved && <div className="mono text-[10.5px] mt-2" style={{ color: "var(--accent)" }}>{saved}</div>}
        </Panel>
      </div>

      {/* ── Tabs: results ── */}
      <div className="flex gap-1 flex-wrap">
        {([
          ["invert", "Retrieval result", Crosshair],
          ["compare", "Algorithm comparison", GitCompareArrows],
          ["sens", "Sensitivity analysis", TrendingUp],
          ["temporal", "Multi-temporal phenology", CalendarRange],
        ] as const).map(([k, label, Icon]) => (
          <button key={k} className={`tab-btn flex items-center gap-1.5 ${tab === k ? "active" : ""}`} onClick={() => setTab(k)}>
            <Icon size={13} /> {label}
          </button>
        ))}
      </div>

      {tab === "invert" && (
        <div className="grid lg:grid-cols-2 gap-4">
          <Panel title="Convergence" sub={result ? `${result.algorithm} · ${result.nfev} function evaluations` : "Run an inversion to see the optimization trace"}>
            {result ? (
              <LineChart
                traces={[{ label: `${result.algorithm} RMSE`, color: ALGO_COLORS[result.algorithm] ?? "#34d399", points: result.trace.slice(0, animN).map((t) => ({ x: t.iter, y: t.rmse })) }]}
                height={200} logY
              />
            ) : <div className="text-[12.5px] py-10 text-center" style={{ color: "var(--faint)" }}>No retrieval yet.</div>}
          </Panel>
          <Panel title="Retrieved vs truth" sub="Parameter recovery accuracy">
            {result ? (
              <table className="data">
                <thead><tr><th>Param</th><th>Truth</th><th>Retrieved</th><th>Error</th><th>Rel. err</th></tr></thead>
                <tbody>
                  {free.map((k) => {
                    const t = truth[k], r = result.params[k];
                    const err = r - t;
                    const rel = t !== 0 ? (err / t) * 100 : 0;
                    return (
                      <tr key={k}>
                        <td className="mono">{k}</td>
                        <td className="mono">{fmt(t, 3)}</td>
                        <td className="mono" style={{ color: "var(--accent)" }}>{fmt(r, 3)}</td>
                        <td className="mono" style={{ color: Math.abs(err) > Math.abs(t) * 0.2 ? "var(--red)" : "var(--text)" }}>{fmt(err, 3)}</td>
                        <td className="mono">{fmt(rel, 1)}%</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            ) : <div className="text-[12.5px] py-10 text-center" style={{ color: "var(--faint)" }}>No retrieval yet.</div>}
            {result && (
              <div className="grid grid-cols-3 gap-2 mt-3">
                <Stat label="Spectral RMSE" value={fmt(result.rmse, 4)} accent />
                <Stat label="Converged" value={result.converged ? "yes" : "—"} />
                <Stat label="nfev" value={String(result.nfev)} />
              </div>
            )}
          </Panel>
        </div>
      )}

      {tab === "compare" && (
        <Panel title="Multi-algorithm comparison" sub="Same observation, same free parameters — five solvers">
          {compare.length === 0 ? (
            <div className="text-[12.5px] py-10 text-center" style={{ color: "var(--faint)" }}>Click “Compare all algorithms” to benchmark LUT, LM, Adam, Random and DE.</div>
          ) : (
            <>
              <table className="data">
                <thead>
                  <tr><th>Algorithm</th><th>RMSE</th>{free.map((k) => <th key={k}>{k} err</th>)}<th>nfev</th></tr>
                </thead>
                <tbody>
                  {[...compare].sort((a, b) => a.rmse - b.rmse).map((r) => (
                    <tr key={r.algorithm}>
                      <td><span className="chip" style={{ color: ALGO_COLORS[r.algorithm], borderColor: ALGO_COLORS[r.algorithm] }}>{r.algorithm}</span></td>
                      <td className="mono" style={{ color: "var(--accent)" }}>{fmt(r.rmse, 5)}</td>
                      {free.map((k) => <td key={k} className="mono">{fmt(r.params[k] - truth[k], 3)}</td>)}
                      <td className="mono">{r.nfev}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="mt-4">
                <LineChart
                  traces={compare.map((r) => ({
                    label: r.algorithm, color: ALGO_COLORS[r.algorithm],
                    points: r.trace.map((t) => ({ x: t.iter, y: t.rmse })),
                  }))}
                  height={190} logY
                />
              </div>
            </>
          )}
        </Panel>
      )}

      {tab === "sens" && (
        <div className="grid lg:grid-cols-2 gap-4">
          <Panel title="One-at-a-time sensitivity" sub={`Spectral RMSE vs ${sensParam} (all else fixed)`}
            right={
              <select className="select !w-auto !py-1 !text-[11px]" value={sensParam} onChange={(e) => setSensParam(e.target.value as ParamKey)}>
                {(Object.keys(PARAM_DEFS) as ParamKey[]).map((k) => <option key={k} value={k}>{k}</option>)}
              </select>
            }>
            <LineChart
              traces={[{ label: `${sensParam} → ΔRMSE`, color: "#34d399", points: sens.map((s) => ({ x: s.value, y: s.rmse })) }]}
              height={210}
            />
          </Panel>
          <Panel title="Jacobian identifiability" sub="Normalized sensitivity ‖∂R/∂p‖·Δp per free parameter">
            <BarChart items={jac.map((j) => ({ label: j.param, value: j.normalized }))} height={210} />
            <p className="text-[11px] mt-3" style={{ color: "var(--faint)" }}>
              Higher bars = stronger spectral signature = better constrained by the observation.
              Cab and LAI dominate in the visible/NIR; Cw and Cm require SWIR bands.
            </p>
          </Panel>
        </div>
      )}

      {tab === "temporal" && (
        <div className="grid lg:grid-cols-2 gap-4">
          <Panel title="Phenology trajectories" sub="Cab, LAI, Cw over the growing season (DOY)">
            <LineChart
              traces={[
                { label: "Cab", color: "#34d399", points: temporal.map((t) => ({ x: t.doy, y: t.Cab })) },
                { label: "LAI ×10", color: "#60a5fa", points: temporal.map((t) => ({ x: t.doy, y: t.LAI * 10 })) },
                { label: "Cw ×1000", color: "#fbbf24", points: temporal.map((t) => ({ x: t.doy, y: t.Cw * 1000 })) },
              ]}
              height={220} yLabel="scaled"
            />
          </Panel>
          <Panel title="Seasonal spectra" sub="Canopy SDR at each DOY">
            <SpectralChart
              wavelengths={FULL_WAVELENGTHS}
              series={temporal.map((t, i) => ({
                label: `DOY ${t.doy}`,
                color: ["#f87171", "#fb923c", "#fbbf24", "#34d399", "#2dd4bf", "#60a5fa"][i],
                data: Array.from(prosail({ ...truth, Cab: t.Cab, LAI: t.LAI, Cw: t.Cw }, FULL_WAVELENGTHS).rsot),
              }))}
              height={220}
              xRange={[400, 2500]}
            />
          </Panel>
        </div>
      )}
    </div>
  );
}
