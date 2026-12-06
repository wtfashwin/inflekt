// Parity check: web/metrics.js derive() must match pipeline/metrics.py derive().
// Usage: node tests/metrics_parity.mjs <cases.json>   cases = [{raw, expected}]
import { readFileSync } from "node:fs";
import { derive } from "../web/metrics.js";

const cases = JSON.parse(readFileSync(process.argv[2], "utf8"));
let failures = 0;
cases.forEach((tc, i) => {
  const got = derive(tc.raw);
  for (const [key, want] of Object.entries(tc.expected)) {
    if (JSON.stringify(got[key]) !== JSON.stringify(want)) {
      failures += 1;
      if (failures <= 10) console.error(`case ${i} ${key}: js=${JSON.stringify(got[key])} py=${JSON.stringify(want)}`);
    }
  }
  const extra = Object.keys(got).filter((k) => !(k in tc.expected));
  if (extra.length) {
    failures += 1;
    console.error(`case ${i}: js-only keys ${extra}`);
  }
});
console.log(`${cases.length} cases, ${failures} mismatches`);
process.exit(failures ? 1 : 0);
