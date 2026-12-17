import {
  pgTable,
  serial,
  text,
  integer,
  doublePrecision,
  boolean,
  timestamp,
  jsonb,
} from "drizzle-orm/pg-core";

export const projects = pgTable("projects", {
  id: serial("id").primaryKey(),
  name: text("name").notNull(),
  description: text("description").notNull().default(""),
  storageMode: text("storage_mode").notNull().default("hybrid"), // hybrid | project | sqlite_equivalent
  modelVersion: text("model_version").notNull().default("PROSPECT-5B + 4SAIL v1.0"),
  srfVersion: text("srf_version").notNull().default("ESA S2A-MSI SRF v3.2"),
  defaultSeed: integer("default_seed").notNull().default(42),
  createdAt: timestamp("created_at").defaultNow().notNull(),
  updatedAt: timestamp("updated_at").defaultNow().notNull(),
});

export const experiments = pgTable("experiments", {
  id: serial("id").primaryKey(),
  projectId: integer("project_id")
    .notNull()
    .references(() => projects.id, { onDelete: "cascade" }),
  name: text("name").notNull(),
  mode: text("mode").notNull(), // synthetic | workbench | satellite | temporal
  status: text("status").notNull().default("completed"), // draft | running | paused | completed | failed | cancelled
  algorithm: text("algorithm").notNull(), // bounded_nls | de | dual_annealing | lut | hybrid
  objective: text("objective").notNull().default("rmse"), // rmse | wls | regularized
  seed: integer("seed").notNull().default(42),
  modelVersion: text("model_version").notNull().default("PROSPECT-5B + 4SAIL v1.0"),
  srfVersion: text("srf_version").notNull().default("ESA S2A-MSI SRF v3.2"),
  configJson: jsonb("config_json").$type<Record<string, unknown>>().notNull().default({}),
  summaryMetricsJson: jsonb("summary_metrics_json")
    .$type<Record<string, unknown>>()
    .notNull()
    .default({}),
  notes: text("notes").notNull().default(""),
  outputPath: text("output_path").notNull().default(""),
  createdAt: timestamp("created_at").defaultNow().notNull(),
  updatedAt: timestamp("updated_at").defaultNow().notNull(),
});

export const syntheticDatasets = pgTable("synthetic_datasets", {
  id: serial("id").primaryKey(),
  projectId: integer("project_id")
    .notNull()
    .references(() => projects.id, { onDelete: "cascade" }),
  name: text("name").notNull(),
  samplingMethod: text("sampling_method").notNull(), // random | grid | lhs
  sampleCount: integer("sample_count").notNull(),
  noiseStd: doublePrecision("noise_std").notNull().default(0.005),
  noiseMode: text("noise_mode").notNull().default("additive"), // additive | mixed
  seed: integer("seed").notNull().default(42),
  parameterBoundsJson: jsonb("parameter_bounds_json")
    .$type<Record<string, unknown>>()
    .notNull()
    .default({}),
  fixedParamsJson: jsonb("fixed_params_json")
    .$type<Record<string, unknown>>()
    .notNull()
    .default({}),
  recordsJson: jsonb("records_json").$type<unknown[]>().notNull().default([]),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

export const satelliteScenes = pgTable("satellite_scenes", {
  id: serial("id").primaryKey(),
  projectId: integer("project_id")
    .notNull()
    .references(() => projects.id, { onDelete: "cascade" }),
  name: text("name").notNull(),
  acquisitionDate: text("acquisition_date").notNull(), // YYYY-MM-DD
  crs: text("crs").notNull().default("EPSG:32639"),
  width: integer("width").notNull(),
  height: integer("height").notNull(),
  pixelSizeX: doublePrecision("pixel_size_x").notNull().default(20),
  pixelSizeY: doublePrecision("pixel_size_y").notNull().default(20),
  affineTransformJson: jsonb("affine_transform_json")
    .$type<number[]>()
    .notNull()
    .default([20, 0, 560000, 0, -20, 3615000]),
  bandCount: integer("band_count").notNull(),
  bandMappingJson: jsonb("band_mapping_json")
    .$type<Record<string, number>>()
    .notNull()
    .default({}),
  resolutionPolicy: text("resolution_policy").notNull().default("use_20m_common"), // use_20m_common | bilinear_10m | psf_aggregate
  noDataValue: doublePrecision("no_data_value").notNull().default(-9999),
  hasMask: boolean("has_mask").notNull().default(false),
  maskStatsJson: jsonb("mask_stats_json")
    .$type<Record<string, unknown>>()
    .notNull()
    .default({}),
  filePath: text("file_path").notNull(),
  isBuiltInSample: boolean("is_built_in_sample").notNull().default(false),
  previewStatsJson: jsonb("preview_stats_json")
    .$type<Record<string, unknown>>()
    .notNull()
    .default({}),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

export const inversionJobs = pgTable("inversion_jobs", {
  id: serial("id").primaryKey(),
  experimentId: integer("experiment_id")
    .notNull()
    .references(() => experiments.id, { onDelete: "cascade" }),
  sceneId: integer("scene_id").references(() => satelliteScenes.id, {
    onDelete: "set null",
  }),
  jobType: text("job_type").notNull(), // lut | synthetic_benchmark | raster | temporal | uncertainty
  executionMode: text("execution_mode").notNull().default("background"), // interactive | background
  status: text("status").notNull().default("queued"), // queued | running | paused | completed | cancelled | failed
  totalUnits: integer("total_units").notNull().default(0),
  processedUnits: integer("processed_units").notNull().default(0),
  validUnits: integer("valid_units").notNull().default(0),
  failedUnits: integer("failed_units").notNull().default(0),
  checkpointTileIndex: integer("checkpoint_tile_index").notNull().default(0),
  checkpointDataJson: jsonb("checkpoint_data_json")
    .$type<Record<string, unknown>>()
    .notNull()
    .default({}),
  roiJson: jsonb("roi_json").$type<Record<string, unknown> | null>(),
  configJson: jsonb("config_json").$type<Record<string, unknown>>().notNull().default({}),
  outputMapsJson: jsonb("output_maps_json")
    .$type<Record<string, unknown>>()
    .notNull()
    .default({}),
  errorLogJson: jsonb("error_log_json").$type<string[]>().notNull().default([]),
  startedAt: timestamp("started_at").defaultNow(),
  completedAt: timestamp("completed_at"),
  updatedAt: timestamp("updated_at").defaultNow().notNull(),
});

export const rasterOutputs = pgTable("raster_outputs", {
  id: serial("id").primaryKey(),
  jobId: integer("job_id")
    .notNull()
    .references(() => inversionJobs.id, { onDelete: "cascade" }),
  sceneId: integer("scene_id")
    .notNull()
    .references(() => satelliteScenes.id, { onDelete: "cascade" }),
  parameterName: text("parameter_name").notNull(), // Cw | LAI | Cab | Cm | RMSE | Cw_uncertainty
  acquisitionDate: text("acquisition_date").notNull(),
  filePath: text("file_path").notNull(),
  minVal: doublePrecision("min_val").notNull().default(0),
  maxVal: doublePrecision("max_val").notNull().default(0),
  meanVal: doublePrecision("mean_val").notNull().default(0),
  stdVal: doublePrecision("std_val").notNull().default(0),
  validPixelCount: integer("valid_pixel_count").notNull().default(0),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

export const lutCaches = pgTable("lut_caches", {
  id: serial("id").primaryKey(),
  name: text("name").notNull(),
  samplingMethod: text("sampling_method").notNull().default("lhs"),
  entryCount: integer("entry_count").notNull(),
  seed: integer("seed").notNull().default(42),
  modelVersion: text("model_version").notNull().default("PROSPECT-5B + 4SAIL v1.0"),
  srfVersion: text("srf_version").notNull().default("ESA S2A-MSI SRF v3.2"),
  boundsHash: text("bounds_hash").notNull(),
  boundsJson: jsonb("bounds_json").$type<Record<string, unknown>>().notNull().default({}),
  filePath: text("file_path").notNull(),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});
