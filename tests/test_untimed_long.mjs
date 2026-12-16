#!/usr/bin/env node
// 0.7.3: the editor's untimedLongShot must give the same answer as h3md_window.untimed_long_shot (prompts on stdin:
// [[prompt, length, window, hasVideo, expected], ...]; without stdin the built-in cases run), and validatePlan shows it.
import { pathToFileURL, fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { readFileSync } from "node:fs";

const here = dirname(fileURLToPath(import.meta.url));
const M = await import(pathToFileURL(join(here, "..", "web", "js", "h3md_plan.js")).href);
let failed = 0, passed = 0;
const check = (name, cond) => { if (cond) { passed++; } else { failed++; console.log("FAIL " + name); } };
const body = (t) => `summary:\nA woman.\n\ndetailed_description:\n${t}\n\noverall_soundscape:\nwind.`;
const U = body("She walks. Then she sits down."), T = body("[1s] She walks. [12s] She sits down.");
const cases = process.argv[2] ? JSON.parse(readFileSync(process.argv[2], "utf8")) : [
  [U, 719, 243, false, true], [T, 719, 243, false, false], [U, 243, 243, false, false], [U, 719, 0, false, false],
  [U, 719, 243, true, false], [body("0-8s: she walks."), 719, 243, false, true], ["[8s] she sits.", 719, 243, false, true],
  [body("At 00:12.7 she sings."), 719, 243, false, false], [body("[8s stage] <Subject 1>."), 719, 243, false, false]];
cases.forEach(([p, n, w, v, want], i) => check(`case ${i}`, M.untimedLongShot(p, n, w, v) === want));
const plan = (prompt, win) => ({ version: 1, width: 1920, height: 1088, media: {}, segments: [{ length: 719, overlapIn: 0, prompt }], ...(win ? { windowMode: win } : {}) });
const hints = (p) => M.validatePlan(p).warnings.filter((x) => /no times before the actions/.test(x.msg)).length;
check("editor warns", hints(plan(U, { length: 243 })) === 1 && hints(plan(U, true)) === 1);
check("editor quiet", hints(plan(T, { length: 243 })) === 0 && hints(plan(U, null)) === 0);
check("plan stays valid", M.validatePlan(plan(U, true)).errors.length === 0);
console.log(`${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
