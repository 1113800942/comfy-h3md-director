// H3MD 0.6.7 - H3MD Director Advance: LoRA table per shot (block) + initial-plan export.
// The film table is the Control Panel's two LoRA lists (lora_low / lora_high).  A shot stores only its CHANGES
// (segment "loras": {low: [{lora, strength, on}], high: [...]}, see h3md_block_lora.py): a value equal to the film
// table is not stored, so a later change of the film table reaches every shot that did not change that LoRA.
// Changed values are highlighted.  A new shot starts with the previous shot's changes.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { L, onLocaleChange } from "./h3md_i18n.js";
import { pickLora } from "./h3md_lora_pick.js";
import { fillMissingMedia, saveBlob, dispositionName } from "./h3md_plan_download.js";
import { readZipIndex, readZipText } from "./h3md_zip.js";

export const ADVANCE_CLASS = "H3MDDirectorAdvance";
const PASSES = ["low", "high"];
const PASS_LABEL = new Proxy({}, { get: (_, k) => (k === "low" ? L("low-res", "低清") : L("high-res", "高清")) });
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
const hiddenSet = (s, w) => new Set((s?.loras?.[w] || []).filter((r) => r.hidden).map((r) => r.lora));

/** Effective rows of one shot and pass: [{lora, value, film, own (bool), extra (not in film table)}]. */
export function effectiveRows(s, w, film = filmTable()) {
  const own = ownMap(s, w);
  const hid = hiddenSet(s, w);
  const rows = film[w].map((f) => {
    const fv = filmValue(f);
    const has = own.has(f.lora);
    return { lora: f.lora, film: fv, filmStrength: r6(f.strength), value: has ? own.get(f.lora) : fv, own: has, extra: false,
      hidden: hid.has(f.lora) };
  });
  for (const [lora, v] of own) if (!film[w].some((f) => f.lora === lora)) rows.push({ lora, film: 0, filmStrength: 1, value: v, own: true, extra: true });
  return rows;
}

/** Store one value for a shot: equal to the film value -> the change is removed. */
export function setShotValue(s, w, lora, value, film = filmTable()) {
  const f = film[w].find((x) => x.lora === lora);
  const fv = f ? filmValue(f) : null;
  const prev = (s.loras?.[w] || []).find((r) => r.lora === lora);
  const list = (s.loras?.[w] || []).filter((r) => r.lora !== lora);
  // a value equal to the film table is no change (it follows the film table again); a LoRA added to this shot stays
  // listed when unticked (unticked = not used)
  const sameAsFilm = fv !== null && r6(value) === fv;
  if (!sameAsFilm) {
    list.push(value === 0 ? { lora, strength: f ? r6(f.strength) : r6(prev?.strength ?? 1), on: false } : { lora, strength: r6(value), on: true });
  }
  const lo = w === "low" ? list : (s.loras?.low || []);
  const hi = w === "high" ? list : (s.loras?.high || []);
  if (!lo.length && !hi.length) delete s.loras;
  else s.loras = { low: lo, high: hi };
}

/** The x of a row: only this shot changes. A LoRA added to this shot is dropped; a film LoRA is switched off here and
 *  hidden (the film table and the other shots keep it; "+ add LoRA" or "Reset all" brings it back). */
export function removeRow(s, w, lora, film = filmTable()) {
  const f = film[w].find((x) => x.lora === lora);
  if (!f) { removeShotValue(s, w, lora); return; }
  const list = (s.loras?.[w] || []).filter((r) => r.lora !== lora);
  list.push({ lora, strength: r6(f.strength), on: false, hidden: true });
  s.loras = { low: w === "low" ? list : (s.loras?.low || []), high: w === "high" ? list : (s.loras?.high || []) };
}

/** "+ add LoRA": a hidden film LoRA comes back with the film's setting; any other LoRA is added at strength 1. */
export function addRow(s, w, lora, film = filmTable()) {
  if (film[w].some((x) => x.lora === lora)) removeShotValue(s, w, lora);
  else setShotValue(s, w, lora, 1, film);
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
.h3md-blora .head{display:flex;align-items:center;gap:6px;font-size:12px;}
.h3md-blora .head .sp{flex:1}
.h3md-blora .head button{font-size:11px;padding:1px 6px;}
.h3md-blora .cols{display:grid;grid-template-columns:repeat(2,max-content);gap:32px;margin-top:4px;}
.h3md-blora table{border-collapse:collapse;font-size:11px;table-layout:fixed;}
.h3md-blora td{padding:1px 3px;white-space:nowrap;}
.h3md-blora td.cb{width:18px;}
.h3md-blora td.del{width:16px;padding:0 1px;}
.h3md-blora td.del button{font-size:11px;line-height:1;padding:0 3px;min-width:0;background:none;border:none;color:#bbb;cursor:pointer;}
.h3md-blora td.del button:hover{color:#ff7a7a;}
.h3md-blora td.nm{width:255px;max-width:255px;overflow:hidden;text-overflow:ellipsis;}
.h3md-blora td.st{width:96px;}
.h3md-blora tr.own td{background:rgba(255,160,0,.28);}
.h3md-blora tr.own td.nm{font-weight:600;}
.h3md-blora input[type=number]{width:90px;}
.h3md-blora select{max-width:375px;font-size:11px;}
.h3md-blora .badge{background:#d08000;color:#000;border-radius:8px;padding:0 6px;font-size:11px;}
.h3md-blora .hint{opacity:.7;font-size:11px;}`;
  document.head.appendChild(st);
}

/** The LoRA table of one shot (always shown): x = remove from this shot, tick = used, the strength box, rows that
 *  differ from the film table in orange.  "Reset all" in the header puts the whole shot back on the film table. */
export function renderShotLoras(editor, s, i, h) {
  injectBlockLoraStyles();
  const film = filmTable();
  const n = changeCount(s);
  const box = h("div", { class: "h3md-blora" });
  box.append(h("div", { class: "head" }, h("b", {}, L("LoRAs of this shot", "本镜头 LoRA")),
    n ? h("span", { class: "badge", title: L("rows that differ from the film table (orange)", "跟全片总表不同的行（橙色）") }, L(`${n} changed`, `${n} 处不同`))
      : h("span", { class: "hint" }, L("= film table", "= 跟全片一样")),
    h("span", { class: "sp" }),
    n ? h("button", { title: L("put this whole shot back on the film table", "整段恢复成全片设置"),
      onclick: () => { delete s.loras; editor.commit(); } }, L("Reset all", "全部恢复")) : null));
  if (!film.found) {
    box.append(h("div", { class: "hint" }, L("No H3MD Control Panel in this workflow: the film table is empty.", "工作流里没有总控台，全片表是空的。")));
  }
  const cols = h("div", { class: "cols" });
  for (const w of PASSES) {
    const rows = effectiveRows(s, w, film);
    const tb = h("table", {});
    for (const r of rows) {
      if (r.hidden) continue;
      const off = L("off", "不用");
      const tip = `${r.lora}\n${r.own ? L(`this shot: ${r.value || off} · film: ${r.film || off}`, `本段：${r.value || off} · 全片：${r.film || off}`) : L("same as the film table", "跟全片一样")}`;
      const tr = h("tr", { class: r.own ? "own" : null, title: tip });
      const shown = r.value || (r.own && s.loras?.[w]?.find((x) => x.lora === r.lora)?.strength) || r.filmStrength;
      const on = h("input", { type: "checkbox", checked: r.value !== 0 ? true : null,
        onchange: (e) => { setShotValue(s, w, r.lora, e.target.checked ? r6(shown || 1) : 0, film); editor.commit(); } });
      const st = h("input", { type: "number", step: 0.05, value: shown, disabled: r.value === 0 ? true : null,
        onchange: (e) => { setShotValue(s, w, r.lora, r6(e.target.value), film); editor.commit(); } });
      const del = h("button", { title: L("remove from this shot (the film table and other shots keep it)", "从这个镜头删掉（全片表和其他镜头不受影响）"),
        onclick: () => { removeRow(s, w, r.lora, film); editor.commit(); } }, "×");
      tr.append(h("td", { class: "del" }, del), h("td", { class: "cb" }, on), h("td", { class: "nm" }, r.lora), h("td", { class: "st" }, st));
      tb.append(tr);
    }
    const add = h("select", { title: L("add a LoRA to this shot only (better: add it to the film table first)", "只给这个镜头加（最好先加进全片总表）"),
      onchange: (e) => { if (e.target.value) { addRow(s, w, e.target.value, film); editor.commit(); } } },
      h("option", { value: "" }, L("+ add LoRA", "+ 加 LoRA")));
    installedLoras().then((names) => {
      if (!names.length) {
        // 0.6.91: no LoRA list from the server (RunningHub and other clouds): the platform's LoRA library (or a typed
        // file name) instead of an empty dropdown
        const hidden = rows.filter((r) => r.hidden).map((r) => r.lora);
        add.replaceWith(h("button", { title: L("add a LoRA to this shot only: choose it from the LoRA library", "只给这个镜头加：从 LoRA 库里选"),
          onclick: async () => {
            const nm = await pickLora("");
            if (nm) { addRow(s, w, nm, filmTable()); editor.commit(); }
          } }, L("+ add LoRA", "+ 加 LoRA")));
        // a film LoRA taken off this shot stays reachable without a list
        for (const nm of hidden) {
          tb.after(h("button", { class: "hint", title: L("put it back on this shot", "放回这个镜头"),
            onclick: () => { addRow(s, w, nm, filmTable()); editor.commit(); } }, L(`+ ${nm}`, `+ ${nm}`)));
        }
        return;
      }
      const have = new Set(rows.filter((r) => !r.hidden).map((r) => r.lora));
      for (const nm of names) if (!have.has(nm)) add.append(h("option", { value: nm }, nm));
    });
    cols.append(h("div", {}, h("div", { class: "hint" }, PASS_LABEL[w]), tb, add));
  }
  box.append(cols);
  return box;
}

/** Initial plan for the user's AI: each block with its own media and the LoRAs that are ON (+ strengths); the
 *  backend adds sha256 / trigger words found locally and packs plan.json + media into one zip. */
export async function exportInitialPlan(editor, name) {
  const plan = editor.plan || {};
  const film = filmTable();
  const blocks = (plan.segments || []).map((s, i) => ({
    block: i + 1,
    images: s.images || [], videos: (s.videos || []).map((v) => (typeof v === "string" ? v : v.id)),
    audios: (s.audios || []).map((a) => (typeof a === "string" ? a : a.id)),
    loras: Object.fromEntries(PASSES.map((w) => [w, effectiveRows(s, w, film).filter((r) => r.value !== 0)
      .map((r) => ({ lora: r.lora, strength: r.value }))])),
    changes: s.loras || null,
  }));
  // 0.6.91: download: true -> the zip comes back in the answer and the browser saves it (on RunningHub the copy saved
  // on the server stays on a machine the user cannot reach); media the server could not see are added from the
  // user's own storage first
  const body = { name: name || "H3MD", globalPrompt: plan.globalPrompt || "", plan, blocks, download: true };
  const res = await api.fetchApi("/h3md/block_lora/initial_plan", { method: "POST", body: JSON.stringify(body) });
  const ctype = res.headers.get("Content-Type") || "";
  if (!res.ok || !ctype.includes("zip")) {   // an error, or an older backend that only saves on the server
    const j = await res.json().catch(() => ({}));
    if (!res.ok || j.error) throw new Error(j.error || res.statusText);
    return j;   // {path, unknown_triggers, not_packed, missing}
  }
  const zip = await res.blob();
  const fileName = dispositionName(res, `INIT_${body.name}.zip`);
  let j = {};
  try { j = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(res.headers.get("X-H3MD-Info") || ""), (c) => c.charCodeAt(0)))); }
  catch { /* header removed on the way: worked out from the package below */ }
  const filled = await fillMissingMedia(zip);
  if (!j.path) j = { path: fileName, ...(await infoFromZip(filled.blob)) };
  j.not_packed = (j.not_packed || filled.stillMissing).filter((f) => !filled.added.includes(f));
  j.added = filled.added;
  j.downloaded = fileName;
  saveBlob(filled.blob, fileName);
  return j;   // {path, downloaded, added, unknown_triggers, not_packed, missing}
}

async function infoFromZip(blob) {
  const index = await readZipIndex(blob);
  const ent = index.find((e) => e.name === "initial_plan.json");
  const ini = ent ? JSON.parse(await readZipText(blob, ent)) : {};
  const info = ini.loraInfo || {};
  return {
    unknown_triggers: Object.keys(info).filter((n) => !info[n]?.trigger && !info[n]?.missing).sort(),
    missing: Object.keys(info).filter((n) => info[n]?.missing).sort(),
  };
}

// ------------------------------------------------------------------ H3MD Initial Plan node (like the keyframe export)
export const INITIAL_CLASS = "H3MDInitialPlan";

function linkedDirector(node) {
  const g = node.graph || app.graph;
  const inp = (node.inputs || []).find((x) => x.name === "plan");
  const link = inp?.link != null ? (g.links?.get?.(inp.link) ?? g.links?.[inp.link]) : null;
  const src = link ? g.getNodeById?.(link.origin_id) : null;
  if (src?.__h3md) return src;
  const all = graphNodes().filter((n) => (n.comfyClass || n.type) === ADVANCE_CLASS && n.__h3md);
  return all.length === 1 ? all[0] : null;
}

function mountInitialPlan(node) {
  const el = (tag, attrs = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "style") Object.assign(e.style, v);
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else e.setAttribute(k, v);
    }
    e.append(...kids.filter((x) => x != null));
    return e;
  };
  const root = el("div", { style: { display: "flex", flexDirection: "column", gap: "6px", padding: "4px", fontSize: "12px", color: "#ddd" } });
  const intro = () => L("Connect to the Advance Director's plan output; set each block's media and LoRAs, then click (no need to run the workflow).",
    "连到 Advance 导演台的 plan 输出。设好每段的素材和 LoRA 后点按钮，不用运行工作流。");
  const msg = el("div", { style: { fontSize: "11px", opacity: "0.85", whiteSpace: "pre-wrap" } }, intro());
  let shown = false;   // msg shows a result (not the intro)
  const pathBox = el("input", { type: "text", readonly: "readonly", placeholder: L("the full path shows here after saving", "保存后这里显示完整路径"),
    style: { flex: "1", minWidth: "0", background: "#1e1e1e", color: "#ddd", border: "1px solid #444", borderRadius: "3px", fontSize: "11px", padding: "3px 5px" } });
  // 0.6.7 (user 23:10): no Copy button - the button copies the path itself as soon as the package is saved
  const copyPath = async (text) => {
    try { await navigator.clipboard.writeText(text); return true; } catch { /* no clipboard permission: fall back */ }
    try { pathBox.focus(); pathBox.select(); return document.execCommand("copy"); } catch { return false; }
  };
  const go = el("button", { style: { padding: "5px", fontWeight: "bold" }, title: L("saves the package, downloads it to your computer and copies its full path", "保存计划包、下载到你的电脑，并把完整路径复制好"), onclick: async () => {
    const dir = linkedDirector(node);
    if (!dir) { shown = true; msg.textContent = L("No Advance Director found: connect its plan output to this node.", "找不到 Advance 导演台：把它的 plan 输出连到这个节点。"); return; }
    const name = node.widgets?.find((w) => w.name === "name")?.value || "H3MD";
    go.disabled = true; go.textContent = "…";
    try {
      const j = await exportInitialPlan(dir.__h3md, name);
      pathBox.value = j.path;
      const copied = await copyPath(j.path);
      const lines = j.downloaded
        // 0.6.91: the package is also a browser download (on a cloud platform that copy is the one to use)
        ? [L(`Downloaded ${j.downloaded} (your browser's download folder) - give that zip to your AI.`,
            `已下载 ${j.downloaded}（浏览器的下载文件夹），把这个 zip 交给 AI。`),
          copied ? L("On your own computer the path above is copied too (same package).", "在自己电脑上跑时，上面的路径也已复制（同一个包）。") : null]
          .filter(Boolean)
        : [copied ? L("Saved, and the path is copied - paste it to your AI.", "已保存，路径已复制，直接粘贴给 AI。")
          : L("Saved - copy the path above and give the zip to your AI.", "已保存，复制上面的路径，把 zip 交给 AI。")];
      if ((j.added || []).length) lines.push(L(`Media added from your uploads: ${j.added.length}`, `从你上传的素材里补进了 ${j.added.length} 个`));
      if ((j.unknown_triggers || []).length) lines.push(L("No trigger words found on this computer (the AI looks them up or asks you): ", "本机没找到触发词（AI 会去查或问你）：") + j.unknown_triggers.join(", "));
      if ((j.not_packed || []).length) lines.push(L("Media not found: ", "没找到的素材：") + j.not_packed.join(", "));
      if ((j.missing || []).length) lines.push(L("Not installed in models/loras: ", "models/loras 里没有：") + j.missing.join(", "));
      shown = true; msg.textContent = lines.join("\n");
    } catch (e) { shown = true; msg.textContent = L("Failed: ", "失败：") + (e.message || e); }
    go.disabled = false; go.textContent = L("Make initial plan", "生成初始计划");
  } }, L("Make initial plan", "生成初始计划"));
  onLocaleChange(() => {
    go.textContent = L("Make initial plan", "生成初始计划");
    pathBox.placeholder = L("the full path shows here after saving", "保存后这里显示完整路径");
    if (!shown) msg.textContent = intro();
  });
  root.append(go, el("div", { style: { display: "flex", gap: "4px" } }, pathBox), msg);
  for (const ev of ["pointerdown", "wheel"]) root.addEventListener(ev, (e) => e.stopPropagation(), { passive: true });
  node.addDOMWidget("h3md_initial_plan_ui", "h3md_initial_plan_ui", root, { serialize: false, getMinHeight: () => 130 });
  if (node.size[0] < 420) node.setSize([420, Math.max(node.size[1], 220)]);
}

app.registerExtension({
  name: "H3MD.InitialPlan",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name !== INITIAL_CLASS) return;
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const r = created?.apply(this, arguments);
      try { mountInitialPlan(this); } catch (e) { console.error("[H3MD] initial plan node failed", e); }
      return r;
    };
  },
});
