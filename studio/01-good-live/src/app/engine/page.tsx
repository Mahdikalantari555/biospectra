"use client";
import { useEffect, useMemo, useState } from "react";
import { Cpu, Play, CheckCircle2, XCircle, FileCode2 } from "lucide-react";
import { prosail, DEFAULT_PARAMS, FULL_WAVELENGTHS } from "@/lib/prosail";
import { Panel, Stat, downloadFile } from "@/components/ui";
import { SpectralChart } from "@/components/SpectralChart";

export default function EnginePage() {
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  const [cross, setCross] = useState<{ rmse: number; maxAbs: number; meanBias: number } | null>(null);
  const [running, setRunning] = useState(false);
  const [pySpec, setPySpec] = useState<number[] | null>(null);

  useEffect(() => {
    fetch("/api/engine").then((r) => r.json()).then(setHealth).catch(() => setHealth({ ok: false }));
  }, []);

  const tsSpec = useMemo(() => Array.from(prosail(DEFAULT_PARAMS, FULL_WAVELENGTHS).rsot), []);

  const runCrosscheck = async () => {
    setRunning(true);
    const res = await fetch("/api/engine", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "crosscheck", params: DEFAULT_PARAMS, wavelengths: FULL_WAVELENGTHS, tsSpectrum: tsSpec }),
    });
    const d = await res.json();
    if (d.ok) {
      setCross({ rmse: d.rmse, maxAbs: d.maxAbs, meanBias: d.meanBias });
      setPySpec(d.python);
    }
    setRunning(false);
  };

  const runPyInvert = async () => {
    const res = await fetch("/api/engine", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        action: "invert",
        observed: tsSpec.filter((_, i) => i % 21 === 0),
        wavelengths: FULL_WAVELENGTHS.filter((_, i) => i % 21 === 0),
        freeParams: ["Cab", "LAI", "Cw", "Cm"],
        fixed: DEFAULT_PARAMS,
        init: { Cab: 20, LAI: 2, Cw: 0.05, Cm: 0.03 },
      }),
    });
    const d = await res.json();
    if (d.ok) {
      setCross({ rmse: d.rmse, maxAbs: 0, meanBias: 0 });
      setPySpec(null);
      alert(`Python/scipy inversion: Cab=${d.params.Cab.toFixed(1)} LAI=${d.params.LAI.toFixed(2)} Cw=${d.params.Cw.toFixed(3)} Cm=${d.params.Cm.toFixed(3)} RMSE=${d.rmse.toFixed(5)} (nfev=${d.nfev})`);
    }
  };

  return (
    <div className="space-y-4">
      <div className="grid lg:grid-cols-2 gap-4">
        <Panel title="Python engine status" sub="Reference prosail + scipy, bridged via Next.js API" right={<Cpu size={16} style={{ color: "var(--accent)" }} />}>
          {health ? (
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                {health.ok ? <CheckCircle2 size={16} style={{ color: "var(--accent)" }} /> : <XCircle size={16} style={{ color: "var(--red)" }} />}
                <span className="text-[13px]">{health.ok ? "Engine online" : "Engine offline — TypeScript core remains fully functional"}</span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <Stat label="prosail package" value={health.hasProsail ? "installed" : "missing"} />
                <Stat label="Python" value={String(health.python ?? "—")} />
                <Stat label="numpy" value={String(health.numpy ?? "—")} />
                <Stat label="scipy" value={String(health.scipy ?? "—")} />
              </div>
              <div className="flex gap-2">
                <button className="btn" onClick={runCrosscheck} disabled={running || !health.ok}>
                  <Play size={13} /> {running ? "Running…" : "Cross-validate TS ↔ Python"}
                </button>
                <button className="btn" onClick={runPyInvert} disabled={!health.ok}>
                  <Play size={13} /> Python/scipy inversion demo
                </button>
              </div>
            </div>
          ) : <div className="text-[12.5px] py-6" style={{ color: "var(--faint)" }}>Probing engine…</div>}
        </Panel>

        <Panel title="Cross-validation" sub="TypeScript core vs reference Python prosail (PROSPECT-D)">
          {cross ? (
            <>
              <div className="grid grid-cols-3 gap-2 mb-3">
                <Stat label="RMSE" value={cross.rmse.toExponential(2)} accent />
                <Stat label="Max |Δ|" value={cross.maxAbs.toExponential(2)} />
                <Stat label="Mean bias" value={cross.meanBias.toExponential(2)} />
              </div>
              <SpectralChart
                wavelengths={FULL_WAVELENGTHS}
                series={[
                  { label: "TypeScript", color: "#34d399", data: tsSpec },
                  ...(pySpec ? [{ label: "Python", color: "#60a5fa", data: pySpec, dashed: true }] : []),
                ]}
                height={190}
                xRange={[400, 2500]}
              />
            </>
          ) : (
            <div className="text-[12.5px] py-10 text-center" style={{ color: "var(--faint)" }}>
              Run cross-validation to compare both engines on the default canopy.
            </div>
          )}
        </Panel>
      </div>

      <div className="grid lg:grid-cols-2 gap-4">
        <Panel title="Model equations" sub="What the engine computes">
          <div className="space-y-3 text-[12.5px] leading-relaxed" style={{ color: "var(--muted)" }}>
            <p><span className="mono" style={{ color: "var(--accent)" }}>Leaf (PROSPECT-D).</span> Total absorption k(λ) = Σ cᵢ·kᵢ(λ)/N over chlorophyll, carotenoids, anthocyanins, brown pigments, water and dry matter. Plate transmittance τ = (1−k)e^(−k) + k²E₁(k); single-layer R, T from Allen et al. interface optics; N layers stacked with Stokes equations.</p>
            <p><span className="mono" style={{ color: "var(--accent)" }}>Canopy (SAILh).</span> Four-stream solution with Campbell ellipsoidal LIDF, volume-scattering phase functions, hotspot correction (Verhoef), soil interaction and all reflectance factors. Sentinel-2 bands integrate the spectrum over Gaussian SRFs.</p>
            <p><span className="mono" style={{ color: "var(--accent)" }}>Inversion.</span> LUT grid search with Bayesian posterior uncertainty, Levenberg–Marquardt, Adam, random search and differential evolution — all with bounded parameters and full convergence traces.</p>
          </div>
        </Panel>
        <Panel title="Desktop packaging (Tauri)" sub="Architecture is Tauri-ready">
          <div className="space-y-3 text-[12.5px] leading-relaxed" style={{ color: "var(--muted)" }}>
            <p>The TypeScript core (<span className="mono">src/lib/prosail.ts</span>) is dependency-free and runs entirely on CPU — it can be embedded directly in a Tauri WebView with no server. The Python engine is an optional sidecar (<span className="mono">python/prosail_engine.py</span>) invoked through a JSON stdin/stdout protocol, which maps cleanly onto Tauri's sidecar commands.</p>
            <p>Experiment storage uses PostgreSQL in this deployment; for desktop, swap Drizzle's <span className="mono">node-postgres</span> driver for SQLite (<span className="mono">drizzle-orm/better-sqlite3</span>) — the schema is identical.</p>
            <div className="flex gap-2">
              <button className="btn" onClick={() => downloadFile("prosail_engine.py", ENGINE_SNIPPET, "text/x-python")}>
                <FileCode2 size={13} /> Download engine source
              </button>
            </div>
          </div>
        </Panel>
      </div>
    </div>
  );
}

const ENGINE_SNIPPET = `# PROSAIL Inversion Studio — Python engine (see python/prosail_engine.py in repo)
# JSON stdin/stdout protocol: {"action": "forward|invert|sensitivity|crosscheck|health", ...}
# Uses the reference 'prosail' package (PROSPECT-D + FourSAILh) and scipy least_squares.
print("See python/prosail_engine.py in the project repository.")
`;
