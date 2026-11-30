// 0.6.7 RH: the browser zip reader (web/js/h3md_zip.js) unpacks every example plan exactly like Python's zipfile.
// Run: node tests/test_zip_reader.mjs  (Node 20+: Blob, DecompressionStream, fs.openAsBlob)
import { openAsBlob } from "node:fs";
import { readdirSync } from "node:fs";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { readZipIndex, readZipEntry } from "../web/js/h3md_zip.js";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const zips = ["example_plans", "example_workflows"].flatMap((d) =>
  readdirSync(path.join(root, d)).filter((n) => n.endsWith(".zip")).map((n) => path.join(root, d, n)));
const py = process.env.H3MD_PY || "python";
let pass = 0, fail = 0;
for (const z of zips) {
  // reference: name -> sha256 from Python's zipfile
  const ref = JSON.parse(execFileSync(py, ["-c",
    "import sys,zipfile,hashlib,json;z=zipfile.ZipFile(sys.argv[1]);" +
    "print(json.dumps({n:hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist() if not n.endswith('/')}))", z],
    { encoding: "utf-8", maxBuffer: 1 << 26 }));
  const blob = await openAsBlob(z);
  const entries = await readZipIndex(blob);
  const got = {};
  for (const e of entries) {
    const b = await readZipEntry(blob, e);
    got[e.name] = createHash("sha256").update(Buffer.from(await b.arrayBuffer())).digest("hex");
  }
  const same = JSON.stringify(Object.keys(ref).sort()) === JSON.stringify(Object.keys(got).sort())
    && Object.keys(ref).every((k) => ref[k] === got[k]);
  if (same) pass++; else { fail++; console.log("MISMATCH", path.basename(z)); }
}
console.log(`${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
