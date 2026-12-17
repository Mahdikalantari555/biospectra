import path from "path";
import fs from "fs";
import { generateDemoScene, readMeta, guessBandMap, writeTiff } from "../src/lib/raster";
import { runRasterJob, defaultMask } from "../src/lib/rasterjob";
import { DEFAULT_SETTINGS } from "../src/lib/prosail/inversion";
import { defaultConfig } from "../src/lib/prosail/params";
(async () => {
  const f = "/tmp/rt/demo.tif";
  generateDemoScene(f, 1);
  const m = await readMeta(f);
  console.log(m.width, m.height, m.bandCount, m.crs, m.originX, m.originY, m.resX, m.nodata, m.bandInfo.map(b=>b.description).join(","));
  const g = guessBandMap(m.bandInfo, m.bandCount);
  console.log(g);
  const mask = { ...defaultMask(), sclBand: g.sclBand, nodata: 0 };
  const t = Date.now();
  const r = await runRasterJob(1, { id: 1, filePath: f, width: m.width, height: m.height, originX: m.originX, originY: m.originY, resX: m.resX, resY: m.resY, geo: m.geo, crs: m.crs },
    { rasterId: 1, bandMap: g.map, scale: 1e-4, offset: 0, mask, roi: { type: "none" }, aggregate: 1, geometry: { tts: 32, tto: 0, psi: 0 }, cfg: defaultConfig(), settings: { ...DEFAULT_SETTINGS, algorithm: "hybrid" }, step: 5, withSigma: true, tileRows: 16 },
    undefined, "/tmp/rt/out", { progress: async () => {}, cancelled: async () => false, checkpoint: async () => {} });
  console.log(Date.now() - t, "ms", JSON.stringify(r.summary).slice(0, 700), r.errors);
  const m2 = await readMeta("/tmp/rt/out/retrieval.tif");
  console.log(m2.width, m2.height, m2.bandCount, m2.crs, m2.originX, m2.originY, m2.resX, m2.nodata, m2.bandInfo.map(b=>b.description).join(","));
})();
