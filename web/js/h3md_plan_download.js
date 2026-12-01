// H3MD 0.6.91 - plan packages (INIT_ / PLAN_) handed to the user's own computer as a browser download.
// On RunningHub (and similar clouds) the machine that builds the package is not the user's computer and cannot see
// the media the user uploaded: before, the INIT_ zip stayed on that machine (no way to get it) and both packages
// listed the user's pictures / music as "not found".  Now the zip comes back in the button's answer, the page adds
// every medium the server could not pack by reading it through ComfyUI's own /view (the user's storage on RunningHub,
// models/input locally), and the browser saves the zip.  Locally nothing is missing, so the zip is saved unchanged.
import { api } from "../../scripts/api.js";
import { readZipIndex, readZipEntry, readZipText, writeZip } from "./h3md_zip.js";

function splitInputPath(file) {
  const f = String(file || "").replace(/\\/g, "/").replace(/^\/+/, "");
  const i = f.lastIndexOf("/");
  return i < 0 ? { subfolder: "", filename: f } : { subfolder: f.slice(0, i), filename: f.slice(i + 1) };
}

async function fetchInput(file) {
  const { subfolder, filename } = splitInputPath(file);
  if (!filename) return null;
  try {
    const r = await api.fetchApi(`/view?filename=${encodeURIComponent(filename)}&subfolder=${encodeURIComponent(subfolder)}&type=input`);
    if (!r.ok) return null;
    const b = await r.blob();
    return b.size ? b : null;
  } catch {
    return null;
  }
}

/** Adds the media the server could not pack (manifest "missing") from the user's input storage.
 *  -> {blob, added: [file], stillMissing: [file]} */
export async function fillMissingMedia(zipBlob) {
  const index = await readZipIndex(zipBlob);
  const manEntry = index.find((e) => e.name === "manifest.json");
  if (!manEntry) return { blob: zipBlob, added: [], stillMissing: [] };
  const manifest = JSON.parse(await readZipText(zipBlob, manEntry));
  const want = (manifest.media || []).filter((e) => !e.included && e.missing && manifest.with_media !== false);
  if (!want.length) return { blob: zipBlob, added: [], stillMissing: [] };
  const used = new Set(index.map((e) => e.name.toLowerCase()));
  const extra = [], added = [], stillMissing = [];
  for (const e of want) {
    const data = await fetchInput(e.file);
    if (!data) { stillMissing.push(e.file); continue; }
    const base = splitInputPath(e.file).filename;
    const dot = base.lastIndexOf(".");
    const stem = dot > 0 ? base.slice(0, dot) : base, ext = dot > 0 ? base.slice(dot) : "";
    let name = `media/${base}`, k = 2;
    while (used.has(name.toLowerCase())) name = `media/${stem}_${k++}${ext}`;
    used.add(name.toLowerCase());
    extra.push({ name, data });
    e.included = true; e.zip = name; e.bytes = data.size;
    delete e.missing;
    added.push(e.file);
  }
  if (!added.length) return { blob: zipBlob, added, stillMissing };
  const out = [];
  for (const ent of index) {
    out.push(ent.name === "manifest.json" ? { name: ent.name, data: JSON.stringify(manifest, null, 2) }
      : { name: ent.name, data: await readZipEntry(zipBlob, ent) });
  }
  return { blob: await writeZip([...out, ...extra]), added, stillMissing };
}

/** The browser's download of a blob. */
export function saveBlob(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 30000);
}

/** File name from a Content-Disposition header (filename*=UTF-8''...), or the fallback. */
export function dispositionName(res, fallback) {
  const cd = res.headers.get("Content-Disposition") || "";
  const m = String(cd).match(/filename\*=UTF-8''([^;]+)/);
  return m ? decodeURIComponent(m[1]) : fallback;
}
