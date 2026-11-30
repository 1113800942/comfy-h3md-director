// H3MD 0.6.7 - H3MD Director Advance: LoRA table per shot (block) + initial-plan export.
// The film table is the Control Panel's two LoRA lists (lora_low / lora_high).  A shot stores only its CHANGES
// (segment "loras": {low: [{lora, strength, on}], high: [...]}, see h3md_block_lora.py): a value equal to the film
// table is not stored, so a later change of the film table reaches every shot that did not change that LoRA.
// Changed values are highlighted.  A new shot starts with the previous shot's changes.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

export const ADVANCE_CLASS = "H3MDDirectorAdvance";
const PASSES = ["low", "high"];
const PASS_LABEL = { low: "低清 low-res", high: "高清 high-res" };
let installedPromise = null;

const num = (x, d = 1) => (Number.isFinite(Number(x)) ? Number(x) : d);
const r6 = (x) => Math.round(num(x, 0) * 1e6) / 1e6;

function graphNodes() {
  const out = [];
  const walk = (g) => {
    for (const n of g?._nodes ?? g?.nodes ?? []) {
      out.push(n);
      if (n?.subgraph) walk(n.subgraph);
    }
  };
  walk(app.graph);
  for (const sg of app.graph?.subgraphs?.values?.() ?? []) walk(sg);
  return out;
}

/** The film table: {low: [{key, lora, on, strength}], high: [...]} from the (first) H3MD Control Panel. */
export function filmTable() {
  const panel = graphNodes().find((n) => (n.comfyClass || n.type) === "H3MDControlPanel");
  const out = { low: [], high: [], found: !!panel };
  if (!panel) return out;
  for (const w of PASSES) {
    const wd = panel.widgets?.find((x) => x.name === `lora_${w}`);
    try {
      const rows = JSON.parse(wd?.value || "[]");
      out[w] = (Array.isArray(rows) ? rows : []).filter((r) => r && r.lora)
        .map((r) => ({ key: r.key ?? null, lora: String(r.lora), on: r.on !== false, strength: r6(r.strength ?? 1) }));
    } catch { /* invalid list: treated as empty */ }
  }
  return out;
}

function installedLoras() {
  if (!installedPromise) {
    installedPromise = api.fetchApi("/h3md/control_panel/presets").then((r) => r.json()).then((j) => j.loras || [])
      .catch(() => []);
  }
  return installedPromise;
}

const filmValue = (row) => (row && row.on ? r6(row.strength) : 0);
const ownMap = (s, w) => {
  const m = new Map();
  for (const r of s?.loras?.[w] || []) m.set(r.lora, r.on === false ? 0 : r6(r.strength ?? 1));
  return m;
};

/** Effective rows of one shot and pass: [{lora, value, film, own (bool), extra (not in film table)}]. */
export function effectiveRows(s, w, film = filmTable()) {
  const own = ownMap(s, w);
  const rows = film[w].map((f) => {
    const fv = filmValue(f);
    const has = own.has(f.lora);
    return { lora: f.lora, film: fv, filmStrength: r6(f.strength), value: has ? own.get(f.lora) : fv, own: has, extra: false };
  });
  for (const [lora, v] of own) if (!film[w].some((f) => f.lora === lora)) rows.push({ lora, film: 0, filmStrength: 1, value: v, own: true, extra: true });
  return rows;
}

/** Store one value for a shot: equal to the film value -> the change is removed. */
export function setShotValue(s, w, lora, value, film = filmTable()) {
  const f = film[w].find((x) => x.lora === lora);
  const fv = f ? filmValue(f) : null;
  const list = (s.loras?.[w] || []).filter((r) => r.lora !== lora);
  const sameAsFilm = fv !== null ? r6(value) === fv : r6(value) === 0;   // an added LoRA switched off = nothing
  if (!sameAsFilm) {
    list.push(value === 0 ? { lora, strength: f ? r6(f.strength) : 1, on: false } : { lora, strength: r6(value), on: true });
  }
  const lo = w === "low" ? list : (s.loras?.low || []);
  const hi = w === "high" ? list : (s.loras?.high || []);
  if (!lo.length && !hi.length) delete s.loras;
  else s.loras = { low: lo, high: hi };
}

export function removeShotValue(s, w, lora) {
  if (!s.loras) return;
  const list = (s.loras[w] || []).filter((r) => r.lora !== lora);
  s.loras = { ...s.loras, [w]: list };
  if (!(s.loras.low || []).length && !(s.loras.high || []).length) delete s.loras;
}

export function changeCount(s) {
  return (s?.loras?.low || []).length + (s?.loras?.high || []).length;
}

/** A new shot (inserted after shot i) starts with shot i's changes. */
export function inheritFrom(plan, from, to) {
  const src = plan?.segments?.[from];
  const dst = plan?.segments?.[to];
  if (!src || !dst || dst === src) return;
  if (src.loras) dst.loras = JSON.parse(JSON.stringify(src.loras));
  else delete dst.loras;
}

export function injectBlockLoraStyles() {
  if (document.getElementById("h3md-blora-css")) return;
  const st = document.createElement("style");
  st.id = "h3md-blora-css";
  st.textContent = `
.h3md-blora{border:1px solid #444;border-radius:6px;margin:6px 0;padding:4px 6px;}
.h3md-blora>summary{cursor:pointer;font-size:12px;}
.h3md-blora .cols{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:4px;}
.h3md-blora table{width:100%;border-collapse:collapse;font-size:11px;}
.h3md-blora td{padding:1px 3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:200px;}
.h3md-blora tr.own td{background:rgba(255,160,0,.22);}
.h3md-blora tr.own td.nm{font-weight:600;}
.h3md-blora input[type=number]{width:56px;}
.h3md-blora .badge{background:#d08000;color:#000;border-radius:8px;padding:0 6px;margin-left:6px;font-size:11px;}
.h3md-blora .hint{opacity:.7;font-size:11px;}`;
  document.head.appendChild(st);
}

/** The LoRA section of one shot card.  h = the editor's DOM helper; commit(full) = the editor's commit. */
export function renderShotLoras(editor, s, i, h) {
  injectBlockLoraStyles();
  const film = filmTable();
  const open = (editor.bloraOpen || (editor.bloraOpen = {}))[i] ?? changeCount(s) > 0;
  const n = changeCount(s);
  const box = h("details", { class: "h3md-blora", open: open ? true : null });
  box.addEventListener("toggle", () => { editor.bloraOpen[i] = box.open; });
  box.append(h("summary", {}, "LoRA 本镜头 (this shot)",
    n ? h("span", { class: "badge", title: "values this shot changed (highlighted)" }, `${n} changed 改动`) : h("span", { class: "hint" }, "  = film table 跟全片一样")));
  if (!film.found) {
    box.append(h("div", { class: "hint" }, "No H3MD Control Panel in this workflow: the film table is empty; a shot can only add LoRAs. 工作流里没有总控台。"));
  }
  const cols = h("div", { class: "cols" });
  for (const w of PASSES) {
    const rows = effectiveRows(s, w, film);
    const tb = h("table", {});
    for (const r of rows) {
      const tr = h("tr", { class: r.own ? "own" : null, title: r.own ? `this shot: ${r.value || "off"} · film table: ${r.film || "off"}` : "same as the film table" });
      const on = h("input", { type: "checkbox", checked: r.value !== 0 ? true : null,
        onchange: (e) => { setShotValue(s, w, r.lora, e.target.checked ? (r.film || r.filmStrength || 1) : 0, film); editor.commit(); } });
      const st = h("input", { type: "number", step: 0.05, value: r.value || r.filmStrength, disabled: r.value === 0 ? true : null,
        onchange: (e) => { setShotValue(s, w, r.lora, r6(e.target.value), film); editor.commit(); } });
      const reset = r.own ? h("button", { title: r.extra ? "remove from this shot" : "back to the film table 恢复全片设置",
        onclick: () => { removeShotValue(s, w, r.lora); editor.commit(); } }, r.extra ? "✕" : "↺") : null;
      tr.append(h("td", {}, on), h("td", { class: "nm", title: r.lora }, r.lora), h("td", {}, st), h("td", {}, reset));
      tb.append(tr);
    }
    const add = h("select", { title: "add a LoRA to this shot only 只给这个镜头加",
      onchange: (e) => { if (e.target.value) { setShotValue(s, w, e.target.value, 1, film); editor.commit(); } } },
      h("option", { value: "" }, "+ add LoRA 加 LoRA"));
    installedLoras().then((names) => {
      const have = new Set(rows.map((r) => r.lora));
      for (const nm of names) if (!have.has(nm)) add.append(h("option", { value: nm }, nm));
    });
    cols.append(h("div", {}, h("div", { class: "hint" }, PASS_LABEL[w]), tb, add));
  }
  box.append(cols);
  return box;
}

/** Initial plan for the user's AI: blocks with their resolved LoRAs (+ sha256 / trigger words found locally). */
export async function exportInitialPlan(editor) {
  const plan = editor.plan || {};
  const film = filmTable();
  const blocks = (plan.segments || []).map((s, i) => ({
    block: i + 1,
    note: s.prompt || "",
    images: s.images || [], videos: s.videos || [], audios: s.audios || [],
    loras: Object.fromEntries(PASSES.map((w) => [w, effectiveRows(s, w, film).filter((r) => r.value !== 0)
      .map((r) => ({ lora: r.lora, strength: r.value, changed: r.own }))])),
    changes: s.loras || null,
  }));
  const body = { type: "h3md_initial_plan", version: 1, film: { low: film.low, high: film.high },
    globalPrompt: plan.globalPrompt || "", media: plan.media || {}, blocks };
  const res = await api.fetchApi("/h3md/block_lora/initial_plan", { method: "POST", body: JSON.stringify(body) });
  const j = await res.json();
  if (!res.ok || j.error) throw new Error(j.error || res.statusText);
  return j;   // {path, unknown_triggers: [names]}
}
