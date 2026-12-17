import { runSelfTests } from "../src/lib/prosail/selftest";
runSelfTests().then((r) => { for (const t of r) console.log(t.pass ? "PASS" : "FAIL", "|", t.name, "|", t.detail); process.exit(r.every((t) => t.pass) ? 0 : 1); });
