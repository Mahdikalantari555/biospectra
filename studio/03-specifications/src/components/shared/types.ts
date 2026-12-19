import type { ProsailParams } from "@/lib/prosail/constants";

export type StudioModule =
  | "dashboard"
  | "synthetic"
  | "workbench"
  | "satellite"
  | "spectral"
  | "sensitivity"
  | "results"
  | "temporal"
  | "experiments";

export interface SceneRecord {
  id: number;
  projectId: number;
  name: string;
  acquisitionDate: string;
  crs: string;
  width: number;
  height: number;
  pixelSizeX: number;
  pixelSizeY: number;
  affineTransformJson: number[];
  bandCount: number;
  bandMappingJson: Record<string, number>;
  resolutionPolicy: string;
  noDataValue: number;
  hasMask: boolean;
  maskStatsJson: {
    totalPixels?: number;
    validPixels?: number;
    cloudPixels?: number;
    shadowPixels?: number;
    noDataPixels?: number;
  };
  filePath: string;
  isBuiltInSample: boolean;
  previewStatsJson: {
    bandMins?: number[];
    bandMaxs?: number[];
    bandMeans?: number[];
    scaleHint?: string;
  };
}

export interface ExperimentRecord {
  id: number;
  projectId: number;
  name: string;
  mode: string;
  status: string;
  algorithm: string;
  objective: string;
  seed: number;
  modelVersion: string;
  srfVersion: string;
  configJson: Record<string, unknown>;
  summaryMetricsJson: Record<string, unknown>;
  notes: string;
  outputPath: string;
  createdAt: string;
}

export interface JobRecord {
  id: number;
  experimentId: number;
  sceneId: number | null;
  jobType: string;
  executionMode: string;
  status: string;
  totalUnits: number;
  processedUnits: number;
  validUnits: number;
  failedUnits: number;
  checkpointTileIndex: number;
  roiJson: Record<string, unknown> | null;
  configJson: Record<string, unknown>;
  outputMapsJson: Record<string, unknown>;
  errorLogJson: string[];
  updatedAt: string;
}

export interface RasterOutputRecord {
  id: number;
  jobId: number;
  sceneId: number;
  parameterName: string;
  acquisitionDate: string;
  filePath: string;
  minVal: number;
  maxVal: number;
  meanVal: number;
  stdVal: number;
  validPixelCount: number;
  createdAt: string;
}

export interface PixelProbeContext {
  sourceLabel: string;
  observedBands: number[];
  paramsHint?: Partial<ProsailParams>;
  pixelCoords?: { x: number; y: number; geoX: number; geoY: number; crs: string };
}
