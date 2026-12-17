"use client";

import { useState, type FormEvent } from "react";
import { Check, NumberField, Panel } from "@/components/ui";
import type { SceneRow } from "./types";

export function SceneLibrary({
  scenes,
  selected,
  setSelected,
  activeId,
  onActive,
  onRefresh,
  onError,
  busy,
  setBusy,
}: {
  scenes: SceneRow[];
  selected: string[];
  setSelected: (ids: string[]) => void;
  activeId: string | null;
  onActive: (id: string) => void;
  onRefresh: () => Promise<void>;
  onError: (m: string | null) => void;
  busy: string | null;
  setBusy: (m: string | null) => void;
}) {
  const [showUpload, setShowUpload] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [meta, setMeta] = useState({ name: "", date: new Date().toISOString().slice(0, 10), sza: 30, vza: 5, raa: 20 });

  const toggle = (id: string) =>
    setSelected(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);

  const generateDemo = async () => {
    setBusy("Generating demo time series with PROSAIL…");
    onError(null);
    try {
      const r = await fetch("/api/scenes/demo", { method: "POST" });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Demo generation failed");
      await onRefresh();
      setSelected((d.scenes as SceneRow[]).map((s) => s.id));
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const upload = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!file) {
      onError("Choose a GeoTIFF file first");
      return;
    }
    setBusy(`Registering ${file.name}…`);
    onError(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("name", meta.name || file.name.replace(/\.tiff?$/i, ""));
      fd.append("date", meta.date);
      fd.append("sza", String(meta.sza));
      fd.append("vza", String(meta.vza));
      fd.append("raa", String(meta.raa));
      const r = await fetch("/api/scenes", { method: "POST", body: fd });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Upload failed");
      await onRefresh();
      setSelected([...selected, d.scene.id]);
      setFile(null);
      setShowUpload(false);
    } catch (e) {
      onError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const remove = async (id: string) => {
    if (!confirm("Remove this scene from the library?")) return;
    await fetch(`/api/scenes/${id}`, { method: "DELETE" });
    setSelected(selected.filter((x) => x !== id));
    await onRefresh();
  };

  return (
    <Panel
      eyebrow="Module 01 · Data"
      title="Scene library"
      tick
      actions={
        <div className="flex gap-1.5">
          <button className="btn btn-ghost btn-sm" onClick={() => setSelected(scenes.map((s) => s.id))} disabled={!scenes.length}>All</button>
          <button className="btn btn-ghost btn-sm" onClick={() => setSelected([])} disabled={!selected.length}>None</button>
        </div>
      }
    >
      <div className="space-y-3">
        <div className="grid grid-cols-2 gap-2">
          <button className="btn btn-sm" onClick={generateDemo} disabled={!!busy}>
            Demo time series
          </button>
          <button className="btn btn-sm" onClick={() => setShowUpload((s) => !s)} disabled={!!busy}>
            {showUpload ? "Close upload" : "Upload GeoTIFF"}
          </button>
        </div>

        {busy && (
          <div className="fade-in rounded-lg px-3 py-2 text-[11.5px]" style={{ background: "var(--accent-soft)", color: "var(--ink)" }}>
            <span className="dot mr-2 align-middle" /> {busy}
          </div>
        )}

        {showUpload && (
          <form onSubmit={upload} className="fade-in space-y-3 rounded-xl p-3" style={{ background: "var(--bg-2)", border: "1px solid var(--line)" }}>
            <label className="block">
              <span className="label-sm mb-1 block">Sentinel-2 GeoTIFF (10 bands: B2 B3 B4 B5 B6 B7 B8 B8A B11 B12)</span>
              <input
                type="file"
                accept=".tif,.tiff,image/tiff"
                className="block w-full text-[11.5px]"
                style={{ color: "var(--ink-2)" }}
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="col-span-2 block">
                <span className="label-sm mb-1 block">Scene name</span>
                <input className="input" style={{ fontFamily: "var(--font-sans)" }} value={meta.name} onChange={(e) => setMeta({ ...meta, name: e.target.value })} placeholder="Optional" />
              </label>
              <label className="block">
                <span className="label-sm mb-1 block">Acquisition date</span>
                <input className="input" type="date" value={meta.date} onChange={(e) => setMeta({ ...meta, date: e.target.value })} />
              </label>
              <NumberField label="Solar zenith" unit="°" value={meta.sza} step={0.5} onChange={(v) => setMeta({ ...meta, sza: v })} />
              <NumberField label="View zenith" unit="°" value={meta.vza} step={0.5} onChange={(v) => setMeta({ ...meta, vza: v })} />
              <NumberField label="Rel. azimuth" unit="°" value={meta.raa} step={1} onChange={(v) => setMeta({ ...meta, raa: v })} />
            </div>
            <button className="btn btn-primary w-full" type="submit" disabled={!file || !!busy}>Register scene</button>
            <p className="text-[10.5px] leading-relaxed" style={{ color: "var(--ink-3)" }}>
              Reflectance is read as integer DN ÷ 10000 (L2A convention) or as floats in 0–1. Georeferencing comes from the GeoTIFF ModelTiepoint / ModelPixelScale tags.
            </p>
          </form>
        )}

        {scenes.length === 0 && (
          <div className="rounded-xl border border-dashed px-4 py-8 text-center text-[12.5px]" style={{ borderColor: "var(--line-2)", color: "var(--ink-2)" }}>
            No scenes yet. Generate the demo time series to explore multi-temporal inversion, or upload your own Sentinel-2 GeoTIFF.
          </div>
        )}

        <ul className="space-y-2">
          {scenes.map((s) => {
            const on = selected.includes(s.id);
            const active = activeId === s.id;
            return (
              <li
                key={s.id}
                className="group rounded-xl px-3 py-2.5 transition-colors"
                style={{
                  background: active ? "var(--panel-3)" : "var(--bg-2)",
                  border: `1px solid ${active ? "var(--accent)" : "var(--line)"}`,
                }}
              >
                <div className="flex items-start gap-3">
                  <div className="pt-0.5">
                    <Check checked={on} onChange={() => toggle(s.id)} label="" />
                  </div>
                  <button type="button" className="min-w-0 flex-1 text-left" onClick={() => onActive(s.id)}>
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-[12.5px] font-semibold">{s.name}</span>
                      <span className="num shrink-0 text-[10.5px]" style={{ color: "var(--accent)" }}>{s.date}</span>
                    </div>
                    <div className="num mt-1 flex flex-wrap gap-x-3 text-[10.5px]" style={{ color: "var(--ink-3)" }}>
                      <span>{s.width}×{s.height} px</span>
                      <span>{s.pixelSizeX} m</span>
                      <span>EPSG:{s.epsg ?? "?"}</span>
                      <span>θs {s.sza.toFixed(0)}° · θv {s.vza.toFixed(0)}°</span>
                    </div>
                  </button>
                </div>
                <div className="mt-1.5 flex justify-end">
                  <button
                    type="button"
                    className="text-[10.5px] opacity-60 transition-opacity hover:opacity-100"
                    style={{ color: "var(--danger)" }}
                    onClick={() => remove(s.id)}
                  >
                    remove
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      </div>
    </Panel>
  );
}
