// Settings, SRF sets and experiment persistence (Project-based | Database | Hybrid).
import fs from "fs";
import path from "path";
import { eq } from "drizzle-orm";
import { db } from "@/db";
import { experiments, settings, srfSets } from "@/db/schema";
import { MODEL_VERSION } from "@/lib/prosail/params";
import { SrfSet, builtinSrf } from "@/lib/prosail/srf";
import { DATA_DIR, ensureDir } from "@/lib/raster";

export type StorageMode = "project" | "database" | "hybrid";

export async function getSetting<T>(key: string, def: T): Promise<T> {
  const rows = await db.select().from(settings).where(eq(settings.key, key));
  return rows.length ? (rows[0].value as T) : def;
}
export async function setSetting(key: string, value: unknown) {
  await db.insert(settings).values({ key, value }).onConflictDoUpdate({ target: settings.key, set: { value } });
}
export const getStorageMode = () => getSetting<StorageMode>("storageMode", "hybrid");

export async function getSrf(id?: string | null): Promise<SrfSet> {
  if (id && id.startsWith("db:")) {
    const rows = await db.select().from(srfSets).where(eq(srfSets.id, parseInt(id.slice(3), 10)));
    if (rows.length) return { ...(rows[0].data as SrfSet), id };
  }
  return builtinSrf();
}

const projectDir = (id: number) => path.join(DATA_DIR, "projects", `exp-${id}`);

export async function createExperiment(o: { name: string; kind: string; config: unknown; seed?: number; srfId?: string; reproducedFrom?: number | null; notes?: string }) {
  const mode = await getStorageMode();
  const [row] = await db
    .insert(experiments)
    .values({
      name: o.name,
      kind: o.kind,
      status: "running",
      storageMode: mode,
      modelVersion: MODEL_VERSION,
      srfId: o.srfId ?? "builtin-approx",
      seed: o.seed ?? null,
      config: mode === "project" ? null : (o.config as object),
      reproducedFrom: o.reproducedFrom ?? null,
      notes: o.notes ?? null,
    })
    .returning();
  if (mode !== "database") {
    const dir = projectDir(row.id);
    ensureDir(dir);
    fs.writeFileSync(path.join(dir, "experiment.json"), JSON.stringify({ id: row.id, name: o.name, kind: o.kind, modelVersion: MODEL_VERSION, srfId: o.srfId ?? "builtin-approx", seed: o.seed, config: o.config, createdAt: row.createdAt }, null, 2));
    await db.update(experiments).set({ projectPath: dir }).where(eq(experiments.id, row.id));
  }
  return row;
}

export async function completeExperiment(id: number, o: { status?: string; summary?: unknown; result?: unknown; checksum?: string; outputPath?: string }) {
  const [row] = await db.select().from(experiments).where(eq(experiments.id, id));
  if (!row) return;
  const mode = row.storageMode as StorageMode;
  const dir = projectDir(id);
  const set: Partial<typeof experiments.$inferInsert> = { status: o.status ?? "done", checksum: o.checksum, outputPath: o.outputPath, updatedAt: new Date() };
  if (mode === "database") {
    set.summary = (o.summary ?? null) as object | null;
    set.result = (o.result ?? null) as object | null;
  } else {
    ensureDir(dir);
    if (mode === "hybrid") set.summary = (o.summary ?? null) as object | null;
    else fs.writeFileSync(path.join(dir, "summary.json"), JSON.stringify(o.summary ?? null));
    if (o.result !== undefined) fs.writeFileSync(path.join(dir, "result.json"), JSON.stringify(o.result));
    if (mode === "hybrid") fs.writeFileSync(path.join(dir, "summary.json"), JSON.stringify(o.summary ?? null));
  }
  await db.update(experiments).set(set).where(eq(experiments.id, id));
}

export async function loadExperiment(id: number, withResult = false) {
  const [row] = await db.select().from(experiments).where(eq(experiments.id, id));
  if (!row) return null;
  const dir = row.projectPath ?? projectDir(id);
  const readJson = (f: string) => {
    const p = path.join(dir, f);
    return fs.existsSync(p) ? JSON.parse(fs.readFileSync(p, "utf8")) : null;
  };
  let config = row.config;
  let summary = row.summary;
  let result = row.result;
  if (row.storageMode === "project") {
    config = readJson("experiment.json")?.config ?? null;
    summary = readJson("summary.json");
  }
  if (withResult && row.storageMode !== "database") result = readJson("result.json");
  return { ...row, config, summary, result: withResult ? result : undefined, hasResult: row.storageMode === "database" ? !!row.result : fs.existsSync(path.join(dir, "result.json")) };
}
