import { ForwardModel } from "../src/lib/prosail/model";
import { defaultVector, toArray } from "../src/lib/prosail/params";
const m = new ForwardModel({ step: 5 });
const v = toArray(defaultVector());
const out = new Float64Array(10);
m.bands(v, out);
let t = performance.now();
for (let i = 0; i < 3000; i++) { v[5] = 0.01 + i * 1e-6; m.bands(v, out); }
console.log("us/eval", ((performance.now() - t) / 3000 * 1000).toFixed(1));
