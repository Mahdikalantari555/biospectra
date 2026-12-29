/* Headless run of the full experiment campaign; writes results JSON. */
import { runCampaign } from "../src/experiments/index";
import { writeFileSync } from "node:fs";

const t0 = Date.now();
let lastPhase = "";
const results = await runCampaign((e) => {
  if (e.id !== lastPhase) {
    console.log(`[${((Date.now() - t0) / 1000).toFixed(1)}s] ${e.id}: ${e.labelFa}`);
    lastPhase = e.id;
  }
});
console.log(`\nTotal campaign time: ${(results.timingMs / 1000).toFixed(1)} s`);

console.log("\n=== E1 reference validation ===");
console.log("allPass:", results.e1.allPass, "| worst leaf RMSE:", results.e1.worstLeafRMSE.toExponential(2),
  "| worst canopy RMSE:", results.e1.worstCanopyRMSE.toExponential(2),
  "| worst stream mean:", results.e1.worstStreamMean.toExponential(2));
console.log("physics:", results.e1.physics.map(p => `${p.id}:${p.pass ? "OK" : "FAIL"}`).join(" "));

console.log("\n=== E2 leaf recovery (n=" + results.e2.nTruth + ", LUT=" + results.e2.lutSize + ") ===");
for (const p of results.e2.perParam) console.log(`  ${p.key.padEnd(8)} RMSE=${p.rmse.toPrecision(3)} ${p.unit}  R²=${p.r2.toFixed(3)}  bias=${p.bias.toPrecision(2)}`);
console.log("  mean spectral RMSE:", results.e2.meanSpectralRMSE.toPrecision(3));

console.log("\n=== E3 growth stages ===");
for (const s of results.e3.stages) console.log(`  ${s.id.padEnd(14)} LAI=${s.LAI} NDVI=${s.indices.NDVI.toFixed(3)} B8=${s.bands.B8.toFixed(3)} B11=${s.bands.B11.toFixed(3)} NDMI=${s.indices.NDMI.toFixed(3)}`);
console.log("  checks:", JSON.stringify(results.e3.checks));

console.log("\n=== E4 sugarcane vs generic ===");
for (const s of results.e4.stages) {
  console.log(`  ${s.nameFa}: truth LAI=${s.truth.LAI} Cw=${s.truth.Cw}`);
  console.log(`     generic: LAI=${s.generic.LAI} Cw=${s.generic.Cw} fit=${s.generic.fitRMSE.toPrecision(3)}`);
  console.log(`     aware:   LAI=${s.aware.LAI} Cw=${s.aware.Cw} fit=${s.aware.fitRMSE.toPrecision(3)}`);
}
console.log("  summary:", JSON.stringify(results.e4.summary, null, 1));

console.log("\n=== E5 rows ablation ===");
console.log("  anisotropy B8 %: on=", results.e5.anisotropyPct.on.toFixed(2), " off=", results.e5.anisotropyPct.off.toFixed(2));
for (const c of results.e5.inversion) console.log(`  ${c.view}: truthLAI=${c.truthLAI} generic=${c.genericLAI.toFixed(2)} (bias ${c.genericBias >= 0 ? "+" : ""}${c.genericBias.toFixed(2)}) aware=${c.awareLAI.toFixed(2)} (bias ${c.awareBias >= 0 ? "+" : ""}${c.awareBias.toFixed(2)})`);

console.log("\n=== E6 weed ablation ===");
for (const l of results.e6.levels) console.log(`  weedLAI=${l.weedLAI}: ΔB8=${l.dB8Pct.toFixed(2)}% ΔB11=${l.dB11Pct.toFixed(2)}% ΔNDVI=${l.dNDVI.toFixed(4)} ΔNDMI=${l.dNDMI.toFixed(4)}`);
for (const c of results.e6.inversion) console.log(`  weed=${c.weedLAI}: truthLAI=${c.truthLAI} → est=${c.estLAI.toFixed(2)} (bias ${c.bias >= 0 ? "+" : ""}${c.bias.toFixed(2)})`);

console.log("\n=== E7 identifiability ===");
console.log("  max sensitivity per band:");
results.e7.bands.forEach((b, i) => {
  const row = results.e7.sensMatrix[i];
  const jmax = row.indexOf(Math.max(...row));
  console.log(`    ${b.padEnd(4)} → ${results.e7.sensParams[jmax].key} (${row[jmax].toFixed(3)})`);
});
for (const p of results.e7.profiles) console.log(`  profile ${p.key.padEnd(14)} minCost=${p.minCost.toPrecision(3)} contrast=${p.contrast.toPrecision(3)}`);

console.log("\n=== E8 EWT inversion (n=" + results.e8.nTruth + ") ===");
for (const p of results.e8.perParam) console.log(`  ${p.key.padEnd(14)} RMSE=${String(p.rmse.toPrecision(3)).padEnd(9)} R²=${p.r2.toFixed(3)} bias=${String(p.bias.toPrecision(2)).padEnd(9)} cov90=${p.coverage90Pct.toFixed(0)}% CIw=${p.meanCIWidth.toPrecision(3)}`);
console.log("  mean ESS:", results.e8.ess);

writeFileSync(new URL("./data/results.json", import.meta.url), JSON.stringify(results));
console.log("\nSaved tools/data/results.json (" + (JSON.stringify(results).length / 1024).toFixed(0) + " KB)");
