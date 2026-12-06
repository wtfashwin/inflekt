// Parity check: web/rules.js must give the same answers as pipeline/rules.py.
// Usage: node tests/rules_parity.mjs <cases.json>
//   cases.json = {model, cases: [{metrics, params, expected}]}, written by tests/test_parity.py
// With no argument it checks every company in web/data/jcurve.json at default thresholds.
import { readFileSync } from "node:fs";
import { evaluate } from "../web/rules.js";

const KEYS = ["stage", "status", "tone", "confidence", "tests_left", "close", "score", "band", "flagged", "price", "sweet_spot"];

const file = process.argv[2];
let model;
let cases;
if (file) {
  ({ model, cases } = JSON.parse(readFileSync(file, "utf8")));
} else {
  const data = JSON.parse(readFileSync(new URL("../web/data/jcurve.json", import.meta.url), "utf8"));
  model = data.model;
  cases = data.companies.map((c) => ({ id: c.symbol, metrics: c.metrics, params: {}, expected: c.py }));
}

let failures = 0;
cases.forEach((tc, i) => {
  const got = evaluate(model, tc.metrics, tc.params);
  for (const key of KEYS) {
    if (!(key in tc.expected)) continue;
    const a = JSON.stringify(got[key]);
    const b = JSON.stringify(tc.expected[key]);
    if (a !== b) {
      failures += 1;
      if (failures <= 10) console.error(`case ${tc.id ?? i} ${key}: js=${a} py=${b}`);
    }
  }
});
console.log(`${cases.length} cases, ${failures} mismatches`);
process.exit(failures ? 1 : 0);
