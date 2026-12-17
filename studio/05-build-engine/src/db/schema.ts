import {
  doublePrecision,
  integer,
  jsonb,
  pgTable,
  text,
  timestamp,
  uuid,
} from "drizzle-orm/pg-core";

/**
 * Sentinel-2 style multiband scenes registered in the Satellite Laboratory.
 * The raster itself lives on disk under data/scenes; the row stores georeferencing
 * and acquisition geometry needed by the inversion engine.
 */
export const scenes = pgTable("scenes", {
  id: uuid("id").defaultRandom().primaryKey(),
  name: text("name").notNull(),
  date: text("date").notNull(),
  filePath: text("file_path").notNull(),
  source: text("source").notNull().default("upload"),
  sza: doublePrecision("sza").notNull().default(30),
  vza: doublePrecision("vza").notNull().default(5),
  raa: doublePrecision("raa").notNull().default(20),
  width: integer("width").notNull(),
  height: integer("height").notNull(),
  bands: integer("bands").notNull(),
  epsg: integer("epsg"),
  x0: doublePrecision("x0").notNull(),
  y0: doublePrecision("y0").notNull(),
  pixelSizeX: doublePrecision("pixel_size_x").notNull(),
  pixelSizeY: doublePrecision("pixel_size_y").notNull(),
  createdAt: timestamp("created_at", { withTimezone: true }).defaultNow().notNull(),
});

/**
 * Reproducible experiment records. `config` is the exact request that produced the
 * result (including seed and engine version), `summary` holds the headline metrics.
 */
export const experiments = pgTable("experiments", {
  id: uuid("id").defaultRandom().primaryKey(),
  kind: text("kind").notNull(),
  name: text("name").notNull(),
  notes: text("notes").notNull().default(""),
  config: jsonb("config").notNull(),
  summary: jsonb("summary").notNull(),
  configHash: text("config_hash").notNull(),
  engineVersion: text("engine_version").notNull(),
  seed: integer("seed"),
  durationMs: integer("duration_ms"),
  createdAt: timestamp("created_at", { withTimezone: true }).defaultNow().notNull(),
});
