"use client";
import { useEffect, useState } from "react";
import { Badge, Btn, Card, JobsPanel, Notice, PageHeader, Td, Th, useJobs } from "@/components/ui";
import { api } from "@/lib/client";

export default function Experiments() {
  const { jobs, reload } = useJobs();
  const [list, setList] = useState<any[]>([]);
  const [sel, setSel] = useState<any>(null);
  const [notes, setNotes] = useState("");
  const [mode, setMode] = useState("hybrid");
  const [msg, setMsg] = useState("");

  const load = async () => {
    setList(await api<any[]>("/api/experiments"));
    setMode((await api<any>("/api/settings")).storageMode);
  };
  useEffect(() => {
    load().catch((e) => setMsg(e.message));
  }, []);
  useEffect(() => {
    if (jobs.some((j) => j.status === "done")) load().catch(() => {});
  }, [jobs.map((j) => j.status).join()]); // eslint-disable-line

  const open = async (id: number) => {
    const e = await api<any>(`/api/experiments/${id}`);
    setSel(e);
    setNotes(e.notes ?? "");
  };
  const repro = async () => {
    try {
      await api(`/api/experiments/${sel.id}`, {});
      reload();
      setMsg("Re-run queued with the stored configuration and seed. When finished, compare the checksums below.");
    } catch (e) {
      setMsg((e as Error).message);
    }
  };
  const children = sel ? list.filter((x) => x.reproducedFrom === sel.id) : [];

  return (
    <div>
      <PageHeader title="Experiment Manager" subtitle="Every run stores configuration, model version, SRF, seed and output path. Re-run an experiment and verify bit-identical results via the result checksum." fa="ذخیره‌سازی Project-based / Database / Hybrid، بازتولید آزمایش‌ها با Seed و checksum، مدیریت پردازش‌ها (لغو، ادامه از Checkpoint)." />
      {msg && <div className="mb-3"><Notice tone="blue">{msg}</Notice></div>}
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_420px]">
        <div className="space-y-4">
          <Card title={`Experiments (${list.length})`} right={<div className="flex items-center gap-1 text-[12px]">storage: {["project", "database", "hybrid"].map((m) => <Btn key={m} variant={mode === m ? "primary" : "default"} className="!px-2 !py-0.5 capitalize" onClick={async () => { await api("/api/settings", { storageMode: m }); setMode(m); }}>{m}</Btn>)}</div>}>
            <div className="max-h-[520px] overflow-auto">
              <table className="w-full border-collapse">
                <thead><tr><Th>#</Th><Th>Name</Th><Th>Kind</Th><Th>Status</Th><Th>Storage</Th><Th>Seed</Th><Th>Checksum</Th><Th>Created</Th></tr></thead>
                <tbody>
                  {list.map((e) => (
                    <tr key={e.id} onClick={() => open(e.id)} className={`cursor-pointer hover:bg-slate-50 ${sel?.id === e.id ? "bg-teal-50" : ""}`}>
                      <Td>{e.id}</Td><Td className="font-sans">{e.name}{e.reproducedFrom ? <span className="text-slate-400"> ↺#{e.reproducedFrom}</span> : null}</Td><Td>{e.kind}</Td>
                      <Td><Badge tone={e.status === "done" ? "green" : e.status === "failed" ? "red" : "amber"}>{e.status}</Badge></Td><Td>{e.storageMode}</Td><Td>{e.seed ?? "–"}</Td><Td>{e.checksum ?? "–"}</Td><Td className="text-[11px]">{String(e.createdAt).slice(0, 16).replace("T", " ")}</Td>
                    </tr>
                  ))}
                  {!list.length && <tr><Td>No experiments yet — run the Synthetic Lab or Satellite Lab.</Td></tr>}
                </tbody>
              </table>
            </div>
          </Card>
          <Card title="Processing jobs (interactive results are stored directly; background jobs listed here)">
            <JobsPanel jobs={jobs} reload={reload} />
          </Card>
        </div>
        <div>
          {sel ? (
            <Card title={`Experiment #${sel.id}`} right={<Btn variant="danger" onClick={async () => { await api(`/api/experiments/${sel.id}`, undefined, "DELETE"); setSel(null); load(); }}>Delete</Btn>}>
              <dl className="grid grid-cols-[100px_1fr] gap-y-1 text-[12px]">
                <dt className="text-slate-500">Name</dt><dd>{sel.name}</dd>
                <dt className="text-slate-500">Model</dt><dd className="font-mono text-[11px]">{sel.modelVersion}</dd>
                <dt className="text-slate-500">SRF</dt><dd>{sel.srfId}</dd>
                <dt className="text-slate-500">Seed</dt><dd>{sel.seed ?? "–"}</dd>
                <dt className="text-slate-500">Storage</dt><dd>{sel.storageMode} {sel.projectPath ? `· ${sel.projectPath}` : ""}</dd>
                <dt className="text-slate-500">Outputs</dt><dd className="break-all">{sel.outputPath ?? "–"}</dd>
                <dt className="text-slate-500">Checksum</dt><dd className="font-mono">{sel.checksum ?? "–"}</dd>
              </dl>
              {(sel.kind === "synthetic" || sel.kind === "raster") && sel.config && <Btn className="mt-3 w-full" onClick={repro}>Reproduce (re-run with same config & seed)</Btn>}
              {children.length > 0 && (
                <div className="mt-2 space-y-1">
                  {children.map((c) => (
                    <Notice key={c.id} tone={c.status !== "done" ? "amber" : c.checksum === sel.checksum ? "blue" : "red"}>
                      Reproduction #{c.id}: {c.status !== "done" ? c.status : c.checksum === sel.checksum ? `✔ identical checksum ${c.checksum}` : `✘ checksum differs (${c.checksum} vs ${sel.checksum})`}
                    </Notice>
                  ))}
                </div>
              )}
              <div className="mt-3">
                <div className="mb-0.5 text-[11px] font-semibold uppercase text-slate-500">Notes</div>
                <textarea className="h-20 w-full rounded border border-slate-300 p-1.5 text-[12px]" value={notes} onChange={(e) => setNotes(e.target.value)} />
                <Btn className="mt-1" onClick={async () => { await api(`/api/experiments/${sel.id}`, { notes }, "PATCH"); setMsg("Notes saved."); load(); }}>Save notes</Btn>
              </div>
              <details className="mt-3"><summary className="cursor-pointer text-[12px] font-medium">Configuration (JSON)</summary><pre className="mt-1 max-h-72 overflow-auto rounded bg-slate-50 p-2 text-[10.5px]">{JSON.stringify(sel.config, null, 1)}</pre></details>
              <details className="mt-2"><summary className="cursor-pointer text-[12px] font-medium">Summary (JSON)</summary><pre className="mt-1 max-h-72 overflow-auto rounded bg-slate-50 p-2 text-[10.5px]">{JSON.stringify(sel.summary, null, 1)}</pre></details>
            </Card>
          ) : <Notice tone="blue">Select an experiment to see provenance, configuration and reproducibility checks.</Notice>}
        </div>
      </div>
    </div>
  );
}
