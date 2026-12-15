#!/usr/bin/env node
// 0.7.1: the editor's alignedUp/alignedDown must match h3md_director.aligned_up/aligned_down for
// millisecond-rounded durations (124 frames = 5.167 s must stay 124, not 141).
import { pathToFileURL, fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const M = await import(pathToFileURL(join(here, "..", "web", "js", "h3md_plan.js")).href);

let failed = 0;
let passed = 0;
function check(name, cond, detail) {
  if (cond) { passed++; console.log("ok  " + name); }
  else { failed++; console.log("FAIL " + name + (detail ? " :: " + detail : "")); }
}

for (const n of [22, 124, 158, 175, 192, 209, 226, 243]) {
  const f = Math.round((n / 24) * 1000) / 1000 * 24;
  check(`alignedUp ${n}`, M.alignedUp(f) === n, `${f} -> ${M.alignedUp(f)}`);
  check(`alignedDown ${n}`, M.alignedDown(f) === n, `${f} -> ${M.alignedDown(f)}`);
}
check("alignedUp 124.05 -> 141", M.alignedUp(124.05) === 141);
check("alignedDown 157.95 -> 141", M.alignedDown(157.95) === 141);

console.log("");
console.log(`${passed} passed, ${failed} failed`);
if (failed) process.exit(1);
