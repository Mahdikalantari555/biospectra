import { ForwardModel } from "../src/lib/prosail/model";
import { PARAM_KEYS, defaultVector, ParamVector } from "../src/lib/prosail/params";
import ref from "../src/lib/prosail/reference.json";
const m = new ForwardModel({ step: 1 });
for (const c of ref as any[]) {
  const p = c.params;
  const v: ParamVector = { ...defaultVector(), N: p.n, Cab: p.cab, Car: p.car, Canth: p.ant, Cbrown: p.cbrown, Cw: p.cw, Cm: p.cm, LAI: p.lai, ALA: p.lidfa, hspot: p.hspot, tts: p.tts, tto: p.tto, psi: p.psi, psoil: p.psoil, bsoil: p.rsoil };
  const s = m.spectrum(PARAM_KEYS.map((k) => v[k]), 25);
  let maxd = 0, rel = 0;
  s.rsot.forEach((x, i) => { const d = Math.abs(x - c.rsot[i]); if (d > maxd) maxd = d; rel = Math.max(rel, d / Math.max(1e-3, c.rsot[i])); });
  console.log("max abs diff", maxd.toExponential(2), "max rel", rel.toExponential(2), "sample", s.rsot[10].toFixed(4), c.rsot[10].toFixed(4));
}
