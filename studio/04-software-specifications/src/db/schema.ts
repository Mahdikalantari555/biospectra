import { doublePrecision, integer, jsonb, pgTable, real, serial, text, timestamp } from "drizzle-orm/pg-core";

/** key/value application settings (e.g. storage mode) */
export const settings = pgTable("settings", {
  key: text("key").primaryKey(),
  value: jsonb("value").notNull(),
});

/** Experiment registry: configuration, provenance (model version, SRF, seed) and results according to the storage mode */
export const experiments = pgTable("experiments", {
  id: serial("id").primaryKey(),
  name: text("name").notNull(),
  kind: text("kind").notNull(), // synthetic | raster | workbench | analysis
  status: text("status").notNull().default("created"),
  storageMode: text("storage_mode").notNull().default("hybrid"),
  modelVersion: text("model_version").notNull(),
  srfId: text("srf_id").notNull().default("builtin-approx"),
  seed: integer("seed"),
  config: jsonb("config"),
  summary: jsonb("summary"),
  result: jsonb("result"),
  projectPath: text("project_path"),
  outputPath: text("output_path"),
  checksum: text("checksum"),
  reproducedFrom: integer("reproduced_from"),
  notes: text("notes"),
  createdAt: timestamp("created_at").defaultNow().notNull(),
  updatedAt: timestamp("updated_at").defaultNow().notNull(),
});

/** Background / interactive processing jobs with progress, errors and checkpoints */
export const jobs = pgTable("jobs", {
  id: serial("id").primaryKey(),
  experimentId: integer("experiment_id"),
  type: text("type").notNull(), // synthetic | raster
  label: text("label").notNull().default(""),
  status: text("status").notNull().default("queued"), // queued | running | done | failed | cancelled | interrupted
  mode: text("mode").notNull().default("background"),
  processed: integer("processed").notNull().default(0),
  total: integer("total").notNull().default(0),
  failed: integer("failed").notNull().default(0),
  progress: real("progress").notNull().default(0),
  message: text("message").notNull().default(""),
  errors: jsonb("errors"),
  config: jsonb("config"),
  checkpoint: jsonb("checkpoint"),
  summary: jsonb("summary"),
  outputDir: text("output_dir"),
  startedAt: timestamp("started_at"),
  finishedAt: timestamp("finished_at"),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

/** Uploaded multiband GeoTIFFs (one row per acquisition date) */
export const rasters = pgTable("rasters", {
  id: serial("id").primaryKey(),
  name: text("name").notNull(),
  filePath: text("file_path").notNull(),
  acquisitionDate: text("acquisition_date"),
  width: integer("width").notNull(),
  height: integer("height").notNull(),
  bandCount: integer("band_count").notNull(),
  crs: text("crs"),
  resX: doublePrecision("res_x"),
  resY: doublePrecision("res_y"),
  originX: doublePrecision("origin_x"),
  originY: doublePrecision("origin_y"),
  nodata: doublePrecision("nodata"),
  bandInfo: jsonb("band_info"),
  geo: jsonb("geo"),
  isDemo: integer("is_demo").notNull().default(0),
  truthPath: text("truth_path"),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

/** Spectral response function sets (built-in approximation or uploaded official ESA SRF) */
export const srfSets = pgTable("srf_sets", {
  id: serial("id").primaryKey(),
  name: text("name").notNull(),
  source: text("source").notNull(),
  data: jsonb("data").notNull(),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});
