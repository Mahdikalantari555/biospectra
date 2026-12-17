/* SSR smoke test: render every page once to catch runtime errors. */
import React from "react";
import { renderToString } from "react-dom/server";
import { AppProvider } from "../src/state";
import Overview from "../src/pages/Overview";
import Forward from "../src/pages/Forward";
import Validation from "../src/pages/Validation";
import Experiments from "../src/pages/Experiments";
import Inversion from "../src/pages/Inversion";
import Stages from "../src/pages/Stages";
import Docs from "../src/pages/Docs";

const pages: [string, React.ComponentType<Record<string, unknown>>][] = [
  ["Overview", Overview as React.ComponentType<Record<string, unknown>>],
  ["Forward", Forward],
  ["Validation", Validation],
  ["Experiments", Experiments],
  ["Inversion", Inversion],
  ["Stages", Stages],
  ["Docs", Docs],
];

let failed = 0;
for (const [name, P] of pages) {
  try {
    const props = name === "Overview" ? { go: () => undefined } : {};
    const html = renderToString(React.createElement(AppProvider, null, React.createElement(P, props)));
    console.log(`  PASS ${name.padEnd(12)} ${html.length} chars`);
  } catch (e) {
    failed++;
    console.log(`  FAIL ${name}: ${e}`);
  }
}
console.log(failed === 0 ? "ALL PAGES RENDER OK ✅" : `${failed} PAGE(S) FAILED ❌`);
process.exit(failed === 0 ? 0 : 1);
