"use client";
import { useEffect, useState } from "react";
import { Trash2, Download, RefreshCw, Database } from "lucide-react";
import { Panel, downloadFile } from "@/components/ui";

interface Exp {
  id: string; name: string; kind: string; params: unknown; results: unknown;
  notes: string; createdAt: string;
}

export default function ExperimentsPage() {
  const [rows, setRows] = useState<Exp[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState("all");

  const load = () => {
    setLoading(true);
    fetch("/api/experiments").then((r) => r.json()).then((d) => { setRows(Array.isArray(d) ? d : []); setLoading(false); }).catch(() => setLoading(false));
  };
  useEffect(load, []);

  const remove = async (id: string) => {
    await fetch(`/api/experiments/${id}`, { method: "DELETE" });
    load();
  };

  const shown = filter === "all" ? rows : rows.filter((r) => r.kind === filter);

  return (
    <div className="space-y-4">
      <Panel
        title="Experiment manager" sub="Every inversion stored with full parameters, seed and results (PostgreSQL)"
        right={
          <div className="flex gap-1">
            {["all", "synthetic", "satellite"].map((f) => (
              <button key={f} className={`tab-btn ${filter === f ? "active" : ""}`} onClick={() => setFilter(f)}>{f}</button>
            ))}
            <button className="btn !py-1 !px-2.5 !text-[11px]" onClick={load}><RefreshCw size={12} /></button>
          </div>
        }
      >
        {loading ? (
          <div className="text-[12.5px] py-10 text-center" style={{ color: "var(--faint)" }}>Loading experiments…</div>
        ) : shown.length === 0 ? (
          <div className="flex flex-col items-center gap-2 py-12" style={{ color: "var(--faint)" }}>
            <Database size={26} />
            <p className="text-[12.5px]">No experiments stored yet.</p>
            <p className="text-[11.5px]">Run an inversion in the Synthetic or Satellite Lab and click “Save”.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="data">
              <thead>
                <tr><th>Name</th><th>Kind</th><th>RMSE</th><th>Created</th><th>Actions</th></tr>
              </thead>
              <tbody>
                {shown.map((r) => {
                  const rmse = (r.results as { rmse?: number } | null)?.rmse;
                  return (
                    <tr key={r.id}>
                      <td className="font-medium">{r.name}</td>
                      <td><span className="chip">{r.kind}</span></td>
                      <td className="mono">{rmse !== undefined ? rmse.toFixed(5) : "—"}</td>
                      <td className="mono text-[11px]" style={{ color: "var(--muted)" }}>{new Date(r.createdAt).toLocaleString()}</td>
                      <td>
                        <div className="flex gap-1.5">
                          <button
                            className="btn !py-1 !px-2 !text-[11px]"
                            onClick={() => downloadFile(`${r.name.replace(/\s+/g, "_")}.json`, JSON.stringify(r, null, 2))}
                          >
                            <Download size={12} /> JSON
                          </button>
                          <button className="btn btn-danger !py-1 !px-2 !text-[11px]" onClick={() => remove(r.id)}>
                            <Trash2 size={12} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel title="Reproducibility bundle" sub="What is stored per experiment">
        <div className="grid md:grid-cols-3 gap-3 text-[12px] leading-relaxed" style={{ color: "var(--muted)" }}>
          <div className="panel-flat p-3">
            <div className="panel-title mb-1">Parameters</div>
            Ground-truth canopy, free-parameter set, starting guess, noise σ, random seed, algorithm and band mode.
          </div>
          <div className="panel-flat p-3">
            <div className="panel-title mb-1">Results</div>
            Retrieved parameters, spectral RMSE, function-evaluation count and the full optimization trace.
          </div>
          <div className="panel-flat p-3">
            <div className="panel-title mb-1">Provenance</div>
            Engine versions (TypeScript core + Python/scipy bridge), timestamps and experiment UUID.
          </div>
        </div>
      </Panel>
    </div>
  );
}
