import { pgTable, serial, text, jsonb, timestamp, integer, doublePrecision } from "drizzle-orm/pg-core";

export const experiments = pgTable("experiments", {
  id: serial("id").primaryKey(),
  name: text("name").notNull(),
  mode: text("mode").notNull().default("hybrid"), // project | sqlite | hybrid
  lab: text("lab").notNull().default("synthetic"), // synthetic | satellite | workbench
  config: jsonb("config").notNull().default({}),
  modelVersion: text("model_version").notNull().default("PROSAIL-5.0-ts"),
  srf: text("srf").notNull().default("ESA Sentinel-2 Gaussian SRF"),
  seed: integer("seed").notNull().default(42),
  outputPath: text("output_path").notNull().default("/outputs"),
  createdAt: timestamp("created_at").defaultNow().notNull(),
  updatedAt: timestamp("updated_at").defaultNow().notNull(),
});

export const runs = pgTable("runs", {
  id: serial("id").primaryKey(),
  experimentId: integer("experiment_id").references(() => experiments.id),
  algorithm: text("algorithm").notNull(),
  status: text("status").notNull().default("completed"), // running | completed | failed | cancelled
  progress: doublePrecision("progress").notNull().default(0),
  metrics: jsonb("metrics").notNull().default({}),
  result: jsonb("result").notNull().default({}),
  nfev: integer("nfev").notNull().default(0),
  rmse: doublePrecision("rmse"),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

export const rasterJobs = pgTable("raster_jobs", {
  id: serial("id").primaryKey(),
  name: text("name").notNull(),
  crs: text("crs").notNull().default("EPSG:32639"),
  width: integer("width").notNull().default(64),
  height: integer("height").notNull().default(64),
  bands: jsonb("bands").notNull().default([]),
  stats: jsonb("stats").notNull().default({}),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});
