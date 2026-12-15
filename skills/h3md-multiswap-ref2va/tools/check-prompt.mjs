// Gate check for a person-swap prompt file. Run it after every draft; fix and rerun until it passes.
//
//   node <base>/tools/check-prompt.mjs --prompt <prompt.txt> [--base <passing.mp4 | passing.txt>]
//
// The prompt file starts with comment lines (beginning with '#') that are not sent to the model.
// One of them must list who is visible at frame 0, checked by eye against the frame-0 image:
//
//   # frame0: Subject 2, Subject 4, Subject 3, Subject 5, Subject 1
//
// FAIL (exit 1):
//   - no "# frame0:" line;
//   - the [0s stage] sentence (without stage marks: the first sentence) of detailed_description misses any
//     <Subject N> from that line;
//   - a collective phrase ("the others", "everyone else", ...) anywhere in the prompt text.
// REPORT only (no fail): with --base, every sentence that differs from the last passing prompt,
//   so each change can be justified. A base .mp4 is read from the prompt embedded by ComfyUI.
//
// This is a text check: necessary, not sufficient. It cannot tell whether a named person is the
// right one or whether the description matches the picture.
import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';

// Fixed list. Add a phrase here whenever a new collective wording slips through.
const COLLECTIVE = ['the others', 'everyone else'];

// --key value pairs only. ffprobe comes from --ffprobe or PATH (needed only for a .mp4 --base).
const args = {};
const argv = process.argv.slice(2);
for (let i = 0; i < argv.length; i += 1) if (argv[i].startsWith('--')) args[argv[i].slice(2)] = argv[i + 1], i += 1;
if (typeof args.prompt !== 'string') {
  console.error('usage: node check-prompt.mjs --prompt <prompt.txt> [--base <passing.mp4 | passing.txt>]');
  process.exit(2);
}

const raw = readFileSync(args.prompt, 'utf8').replace(/^﻿/u, '');
const lines = raw.split(/\r?\n/u);
const header = lines.filter((l) => l.startsWith('#'));
const text = lines.filter((l) => !l.startsWith('#')).join('\n').trim();
const fails = [];

const frame0Line = header.find((l) => /^#\s*frame0\s*:/iu.test(l));
let frame0 = [];
if (!frame0Line) fails.push('no "# frame0:" header line listing who is visible at frame 0');
else frame0 = [...frame0Line.matchAll(/Subject\s*(\d+)/giu)].map((m) => Number(m[1]));
if (frame0Line && frame0.length === 0) fails.push('"# frame0:" line names no Subject');

const dd = text.split(/detailed_description:\s*/u)[1];
let first = '';
if (!dd) fails.push('no detailed_description section');
else {
  const stage0 = dd.match(/\[0(?:\.0+)?s stage\]\s*/iu);
  if (!stage0 && /\[\d+(?:\.\d+)?s stage\]/iu.test(dd)) fails.push('stage marks without a [0s stage] sentence');
  first = (stage0 ? dd.slice(stage0.index + stage0[0].length) : dd).trim().split(/\.(?:\s|$)/u)[0];
  const named = new Set([...first.matchAll(/<Subject (\d+)>/gu)].map((m) => Number(m[1])));
  const missing = frame0.filter((n) => !named.has(n));
  if (missing.length) fails.push(`${stage0 ? '[0s stage]' : 'first'} sentence of detailed_description does not name: ${missing.map((n) => `<Subject ${n}>`).join(', ')}`);
}

const lower = text.toLowerCase();
for (const p of COLLECTIVE) {
  let i = lower.indexOf(p);
  while (i !== -1) {
    fails.push(`collective phrase "${p}": ...${text.slice(Math.max(0, i - 50), i + p.length + 20).replace(/\s+/gu, ' ')}...`);
    i = lower.indexOf(p, i + 1);
  }
}

if (typeof args.base === 'string') {
  let baseText;
  if (/\.(mp4|mov|webm|mkv)$/iu.test(args.base)) {
    const ffprobe = typeof args.ffprobe === 'string' ? args.ffprobe : 'ffprobe';
    const out = execFileSync(ffprobe, ['-v', 'error', '-show_entries', 'format_tags=prompt', '-of', 'json', args.base], { encoding: 'utf8' });
    const graph = JSON.parse(JSON.parse(out).format.tags.prompt);
    const node = Object.values(graph).find((n) => n.inputs && typeof n.inputs.plan_json === 'string');
    if (!node) throw new Error('base video has no H3MD plan_json in its embedded prompt');
    baseText = JSON.parse(node.inputs.plan_json).segments[0].prompt.trim();
  } else {
    baseText = readFileSync(args.base, 'utf8').split(/\r?\n/u).filter((l) => !l.startsWith('#')).join('\n').trim();
  }
  const sha = createHash('sha256').update(baseText).digest('hex').slice(0, 16);
  const split = (t) => t.split(/(?<=\.)\s+|\n+/u).map((s) => s.trim()).filter(Boolean);
  const a = split(baseText), b = split(text);
  const sa = new Set(a), sb = new Set(b);
  console.log(`BASE ${args.base}  sha256:${sha}`);
  const removed = a.filter((s) => !sb.has(s)), added = b.filter((s) => !sa.has(s));
  if (!removed.length && !added.length) console.log('  no sentence differs from base');
  for (const s of removed) console.log(`  - ${s}`);
  for (const s of added) console.log(`  + ${s}`);
  console.log('  Every +/- line above needs a reason (cut time, duration, shot content). Unexplained changes go back.');
  console.log('');
}

console.log(`PROMPT ${args.prompt}`);
console.log(`  frame0: ${frame0.map((n) => `<Subject ${n}>`).join(', ') || '(none)'}`);
console.log(`  frame-0 sentence: ${first.slice(0, 160)}${first.length > 160 ? '...' : ''}`);
if (fails.length) {
  for (const f of fails) console.log(`  FAIL ${f}`);
  console.log(`RESULT: FAIL (${fails.length}). Rewrite and rerun until it passes.`);
  process.exit(1);
}
console.log('RESULT: PASS (text gate only; still check the frame0 list against the frame-0 image).');
