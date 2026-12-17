"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { Empty, ErrorBanner, Panel, Seg, Stat } from "@/components/ui";
import { ALGO_META, apiJson, fmt, fmtTime, PARAM_KEYS, PARAM_META } from "@/lib/science";

interface ExpRow {
  id: string;
  kind: "synthetic" | "satellite" | "optimizer";
  name: string;
  notes: string;
  seed: number | null;
  durationMs: number | null;
  configHash: string;
  engineVersion: string;
  summary: Record<string, unknown>;
  createdAt: string;
}

interface ExpFull extends ExpRow {
  config: Record<string, unknown>;
}

const KIND_LABEL: Record<string, string> = { synthetic: "Synthetic", satellite: "Satellite", optimizer: "Optimiser" };

export function ExperimentsView() {
  const [rows, setRows] = useState<ExpRow[] | null>(null);
  const [kind, setKind] = useState<"all" | "synthetic" | "satellite" | "optimizer">("all");
  const [picked, setPicked] = useState<string[]>([]);
  const [full, setFull] = useState<Record<string, ExpFull>>({});
  const [error, setError] = useState<string | null>(null);
  const [openJson, setOpenJson] = useState<string | null>(null);

  const load = async () => {
    try {
      const d = await apiJson<{ experiments: ExpRow[] }>("/api/experiments");
      setRows(d.experiments);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    picked.forEach((id) => {
      if (full[id]) return;
      apiJson<{ experiment: ExpFull }>(`/api/experiments/${id}`)
        .then((d) => setFull((f) => ({ ...f, [id]: d.experiment })))
        .catch((e: Error) => setError(e.message));
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [picked]);

  const filtered = useMemo(() => (rows ?? []).filter((r) => kind === "all" || r.kind === kind), [rows, kind]);

  const togglePick = (id: string) => {
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length >= 2 ? [p[1], id] : [...p, id]));
  };

  const remove = async (id: string) => {
    if (!confirm("Delete this experiment record? Result GeoTIFFs on disk are kept.")) return;
    await apiJson(`/api/experiments/${id}`, { method: "DELETE" });
    setPicked((p) => p.filter((x) => x !== id));
    load();
  };

  const counts = useMemo(() => {
    const c = { synthetic: 0, satellite: 0, optimizer: 0 };
    (rows ?? []).forEach((r) => (c[r.kind] = (c[r.kind] ?? 0) + 1));
    return c;
  }, [rows]);

  const compare = picked.length === 2 && full[picked[0]] && full[picked[1]] ? [full[picked[0]], full[picked[1]]] : null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="eyebrow mb-1.5">Reproducibility ledger</div>
          <h1 className="text-[22px] font-semibold tracking-tight md:text-[26px]">Experiments</h1>
          <p className="mt-1.5 max-w-3xl text-[13px] leading-relaxed" style={{ color: "var(--ink-2)" }}>
            Every archived run stores its exact configuration, random seed, engine version and a configuration hash. Reopen any experiment in its laboratory to reproduce it, or select two to compare.
          </p>
        </div>
        <Seg
          value={kind}
          onChange={setKind}
          options={[
            { value: "all", label: `All (${rows?.length ?? 0})` },
            { value: "synthetic", label: `Synthetic (${counts.synthetic})` },
            { value: "satellite", label: `Satellite (${counts.satellite})` },
            { value: "optimizer", label: `Optimiser (${counts.optimizer})` },
          ]}
        />
      </div>

      {error && <ErrorBanner message={error} onClose={() => setError(null)} />}

      {compare && <Comparison a={compare[0]} b={compare[1]} onClear={() => setPicked([])} />}

      {rows === null && (
        <div className="grid gap-4 md:grid-cols-2">
          {[0, 1].map((i) => (
            <div key={i} className="panel h-36 animate-pulse" />
          ))}
        </div>
      )}

      {rows !== null && filtered.length === 0 && (
        <Empty title="No experiments archived yet">
          Run a benchmark, optimiser trajectory or satellite inversion and choose “Save” or “Archive” to add it here.
        </Empty>
      )}

      <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
        {filtered.map((r) => {
          const on = picked.includes(r.id);
          const order = picked.indexOf(r.id);
          return (
            <article
              key={r.id}
              className="panel fade-in flex flex-col p-4"
              style={{ borderColor: on ? "var(--accent)" : undefined, boxShadow: on ? "0 0 0 1px var(--accent) inset, var(--shadow)" : undefined }}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`badge ${r.kind === "satellite" ? "badge-warm" : "badge-accent"}`}>{KIND_LABEL[r.kind] ?? r.kind}</span>
                    {order >= 0 && <span className="badge">compare {order === 0 ? "A" : "B"}</span>}
                  </div>
                  <h3 className="mt-2 truncate text-[14.5px] font-semibold">{r.name}</h3>
                  <div className="num mt-1 text-[10.5px]" style={{ color: "var(--ink-3)" }}>
                    {new Date(r.createdAt).toLocaleString()} · {r.id.slice(0, 8)}
                  </div>
                </div>
                <button className="btn btn-ghost btn-sm" onClick={() => togglePick(r.id)} aria-pressed={on}>
                  {on ? "Unselect" : "Compare"}
                </button>
              </div>

              <div className="mt-3 grid grid-cols-3 gap-2 text-[11px]">
                <Mini label="Seed" value={r.seed ?? "—"} />
                <Mini label="Runtime" value={fmtTime((r.durationMs ?? 0) / 1000)} />
                <Mini label="Config" value={r.configHash} />
              </div>

              <Summary row={r} />

              <div className="mt-auto flex flex-wrap items-center gap-2 pt-4">
                <Link className="btn btn-sm btn-primary" href={r.kind === "satellite" ? `/satellite?exp=${r.id}` : `/synthetic?exp=${r.id}`}>
                  Reproduce ↗
                </Link>
                <button className="btn btn-sm" onClick={() => setOpenJson(openJson === r.id ? null : r.id)}>
                  {openJson === r.id ? "Hide config" : "Config JSON"}
                </button>
                <button className="btn btn-ghost btn-sm ml-auto" style={{ color: "var(--danger)" }} onClick={() => remove(r.id)}>
                  Delete
                </button>
              </div>
              {openJson === r.id && <ConfigJson id={r.id} full={full} setFull={setFull} />}
            </article>
          );
        })}
      </div>
    </div>
  );
}

function Mini({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="panel-flat px-2.5 py-2">
      <div className="eyebrow" style={{ fontSize: 9 }}>{label}</div>
      <div className="num mt-0.5 truncate text-[12px]" style={{ color: "var(--ink)" }}>{value}</div>
    </div>
  );
}

function Summary({ row }: { row: ExpRow }) {
  const s = row.summary as Record<string, unknown>;
  if (row.kind === "synthetic") {
    const algos = (s.algorithms as Record<string, { meanNrmse: number; meanR2: number; timeS: number }>) ?? {};
    return (
      <div className="mt-3 space-y-1.5">
        {Object.entries(algos).map(([a, v]) => (
          <div key={a} className="flex items-center justify-between text-[12px]">
            <span className="flex items-center gap-2" style={{ color: "var(--ink-2)" }}>
              <span className="inline-block h-2 w-2 rounded-full" style={{ background: ALGO_META[a]?.color }} />
              {ALGO_META[a]?.label ?? a}
            </span>
            <span className="num" style={{ color: "var(--ink)" }}>
              NRMSE {fmt(v.meanNrmse, 3)} · R² {fmt(v.meanR2, 2)}
            </span>
          </div>
        ))}
      </div>
    );
  }
  if (row.kind === "optimizer") {
    return (
      <div className="mt-3 text-[12px]" style={{ color: "var(--ink-2)" }}>
        Final cost <span className="num" style={{ color: "var(--ink)" }}>{fmt(s.final_cost as number, 3)}</span> · iterations <span className="num" style={{ color: "var(--ink)" }}>{String(s.iterations ?? "—")}</span>
      </div>
    );
  }
  const scenes = (s.scenes as { date: string; validFraction: number }[]) ?? [];
  return (
    <div className="mt-3 text-[12px]" style={{ color: "var(--ink-2)" }}>
      {scenes.length} scenes · {scenes.map((x) => x.date).join(" → ")} · valid {scenes.length ? (scenes.reduce((a, x) => a + x.validFraction, 0) / scenes.length * 100).toFixed(0) : "—"}%
    </div>
  );
}

function ConfigJson({ id, full, setFull }: { id: string; full: Record<string, ExpFull>; setFull: (f: (p: Record<string, ExpFull>) => Record<string, ExpFull>) => void }) {
  useEffect(() => {
    if (full[id]) return;
    apiJson<{ experiment: ExpFull }>(`/api/experiments/${id}`).then((d) => setFull((f) => ({ ...f, [id]: d.experiment }))).catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);
  const e = full[id];
  return (
    <pre className="num fade-in mt-3 max-h-64 overflow-auto rounded-lg p-3 text-[10.5px] leading-relaxed" style={{ background: "var(--bg-2)", border: "1px solid var(--line)", color: "var(--ink-2)" }}>
      {e ? JSON.stringify(e.config, null, 2) : "loading…"}
    </pre>
  );
}

function Comparison({ a, b, onClear }: { a: ExpFull; b: ExpFull; onClear: () => void }) {
  const bothSynth = a.kind !== "satellite" && b.kind !== "satellite";
  const sa = a.summary as Record<string, unknown>;
  const sb = b.summary as Record<string, unknown>;
  const algoA = (sa.algorithms as Record<string, { meanNrmse: number; meanR2: number; timeS: number; perParam: Record<string, { rmse: number; r2: number; bias: number; nrmse: number }> }>) ?? {};
  const algoB = (sb.algorithms as typeof algoA) ?? {};
  const algos = Array.from(new Set([...Object.keys(algoA), ...Object.keys(algoB)]));

  return (
    <Panel
      eyebrow="Comparison"
      title={`${a.name}  vs  ${b.name}`}
      actions={<button className="btn btn-ghost btn-sm" onClick={onClear}>Clear selection</button>}
    >
      {!bothSynth ? (
        <div className="grid gap-4 md:grid-cols-2">
          {[a, b].map((x) => (
            <div key={x.id} className="panel-flat p-3 text-[12.5px]">
              <div className="eyebrow mb-2">{KIND_LABEL[x.kind]} · {x.configHash}</div>
              <pre className="num max-h-40 overflow-auto text-[10.5px]" style={{ color: "var(--ink-2)" }}>{JSON.stringify(x.summary, null, 2).slice(0, 1400)}</pre>
            </div>
          ))}
        </div>
      ) : (
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-2">
            {algos.map((alg) => {
              const va = algoA[alg];
              const vb = algoB[alg];
              const d = va && vb ? vb.meanNrmse - va.meanNrmse : null;
              return (
                <Stat
                  key={alg}
                  label={ALGO_META[alg]?.label ?? alg}
                  value={`${fmt(va?.meanNrmse, 3)} → ${fmt(vb?.meanNrmse, 3)}`}
                  unit="NRMSE"
                  sub={d === null ? "present in one run only" : `Δ ${d > 0 ? "+" : ""}${d.toFixed(3)} (B − A) · lower is better`}
                  tone={d !== null && d < 0 ? "ok" : d !== null && d > 0 ? "danger" : "default"}
                />
              );
            })}
          </div>
          <div className="overflow-x-auto">
            <table className="table-sci">
              <thead>
                <tr>
                  <th className="lbl">Algorithm · parameter</th>
                  <th>NRMSE A</th>
                  <th>NRMSE B</th>
                  <th>Δ NRMSE</th>
                  <th>R² A</th>
                  <th>R² B</th>
                </tr>
              </thead>
              <tbody>
                {algos.flatMap((alg) =>
                  PARAM_KEYS.map((k) => {
                    const pa = algoA[alg]?.perParam?.[k];
                    const pb = algoB[alg]?.perParam?.[k];
                    const d = pa && pb ? pb.nrmse - pa.nrmse : null;
                    return (
                      <tr key={`${alg}-${k}`}>
                        <td className="lbl">
                          <span style={{ color: ALGO_META[alg]?.color }}>{ALGO_META[alg]?.short ?? alg}</span>{" "}
                          <span style={{ color: "var(--ink-2)" }}>· {PARAM_META[k].label}</span>
                        </td>
                        <td>{fmt(pa?.nrmse, 3)}</td>
                        <td>{fmt(pb?.nrmse, 3)}</td>
                        <td style={{ color: d === null ? undefined : d < 0 ? "var(--ok)" : d > 0 ? "var(--danger)" : undefined }}>
                          {d === null ? "—" : `${d > 0 ? "+" : ""}${d.toFixed(3)}`}
                        </td>
                        <td>{fmt(pa?.r2, 2)}</td>
                        <td>{fmt(pb?.r2, 2)}</td>
                      </tr>
                    );
                  }),
                )}
              </tbody>
            </table>
          </div>
          <p className="text-[11.5px]" style={{ color: "var(--ink-3)" }}>
            Runs with identical configuration hashes are bit-reproducible; different hashes show exactly which settings changed (see Config JSON).
          </p>
        </div>
      )}
    </Panel>
  );
}
