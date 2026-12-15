// H3MD Control Panel (v0.3): style buttons, low/high LoRA tables, "which segments" hint + auto-clear.
// 2026-11-15: fourth style remake, visible label 「多人互换」; drives plan.swapEngine, does not auto-wire remake_model.
// The LoRA lists live in two hidden STRING widgets (lora_low / lora_high, JSON); the style in a hidden combo.
import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";
import { sageStatus, sageHelp } from "./h3md_speed_patches.js";
import { L, onLocaleChange } from "./h3md_i18n.js";
import { setResolutionFromPlan } from "./h3md_resolution_ui.js";
import { pickLora, pickButton } from "./h3md_lora_pick.js";

const NODE = "H3MDControlPanel";
export const REMAKE_STYLE = "remake";
export const STYLE_ORDER = ["balanced", "high_motion", "motion_copy", "remake"];
// 0.7.1: no button for remake (multi-person swap = any style with the LoRA rows off or only Motion Repair on, see skills/h3md-multiswap-ref2va); the value stays so that
// workflows saved with it still open and run
export const SHOWN_STYLES = STYLE_ORDER.filter((s) => s !== REMAKE_STYLE);
const STYLE_LABEL_EN = { balanced: "Balanced", high_motion: "High motion", motion_copy: "Motion copy", remake: "Multi-person swap" };
const STYLE_LABEL_ZH = { balanced: "均衡", high_motion: "高动态", motion_copy: "动作复刻", remake: "多人互换" };
const STYLE_LABEL = new Proxy({}, { get: (_, k) => L(STYLE_LABEL_EN[k], STYLE_LABEL_ZH[k]) });
const STYLE_TIP_EN = {
  balanced: "drama, walking, running, dancing (default)",
  high_motion: "fights, gunfights, charges",
  motion_copy: "dance / motion transfer from a reference video",
  remake: "Low-res pass on the Remake model, high-res on the usual base (both stay on). The workflow's Remake model node is wired and switched on by this style, off by the others; keyframes are kept. No download.",
};
const STYLE_TIP_ZH = {
  balanced: "文戏、走路、跑步、跳舞（默认）",
  high_motion: "打斗、枪战、冲锋",
  motion_copy: "照参考视频复刻舞蹈 / 动作",
  remake: "多人互换：低清用 Remake 换人模型，高清照常用主模型（两个都要开，不冲突）。工作流里的 Remake 换人模型节点已接好，选这个风格会自动打开；切回其他风格会自动关闭它，关键帧仍保留。不会自动下载模型。",
};
const STYLE_TIP = new Proxy({}, { get: (_, k) => L(STYLE_TIP_EN[k], STYLE_TIP_ZH[k]) });
export function appliesLoraPresets(style) { return !!style; }   // 0.5.91: multi-person swap too (LMS only)
let presetCache = null;
async function presets() {
  if (presetCache) return presetCache;
  try { presetCache = await (await api.fetchApi("/h3md/control_panel/presets")).json(); }
  catch (e) { console.error("[H3MD] control panel presets", e); presetCache = { presets: {}, loras: [], installed: {} }; }
  return presetCache;
}

const W = (node, name) => node.widgets?.find((w) => w.name === name);
const rowsOf = (node, which) => { try { const r = JSON.parse(W(node, `lora_${which}`)?.value || "[]"); return Array.isArray(r) ? r : []; } catch { return []; } };
const setRows = (node, which, rows) => { const w = W(node, `lora_${which}`); if (w) { w.value = JSON.stringify(rows); w.callback?.(w.value); } node.setDirtyCanvas?.(true, true); };

// same rule as h3md_control_panel.apply_style: recommended rows follow the style, the user's own rows stay
function applyStyle(rows, style, which, P) {
  const rec = {};
  for (const r of P.presets?.[style]?.[which] || []) rec[r.key] = r;
  const out = [], seen = new Set(), removed = new Set(P.removed || ["dasiwa", "turbo"]);
  for (const r of rows) {
    if (r.key && removed.has(r.key)) continue;   // 0.3.4: Dasiwa / 10ErosMax rows removed (speed LoRA = model-area 768)
    if (r.key && rec[r.key]) { out.push(recRow({ ...r, on: rec[r.key].on, strength: rec[r.key].strength }, P)); seen.add(r.key); }
    else out.push({ ...r });
  }
  for (const [k, r] of Object.entries(rec)) if (!seen.has(k)) out.push(recRow({ ...r }, P));
  return out;
}
// 0.6.6: the recommended LoRAs are optional.  A recommended row points at the file found for it on this machine (the
// official name, or the user's renamed copy the server recognised by sha256); when there is none it shows the official
// name, switched OFF ("not downloaded") - never an error.
const notDownloaded = (r, P) => !!r.key && P?.installed?.[r.key] === false;
function recRow(r, P) {
  if (!r.key || !P?.info?.[r.key]) return r;
  const found = P.found?.[r.key];
  return found ? { ...r, lora: found } : { ...r, lora: P.info[r.key].file, on: false };
}
// rows of a saved workflow: the same rule, applied when the panel is drawn (returns true when something changed)
function tidyRows(node, P) {
  if (!P?.info) return false;
  let any = false;
  for (const which of ["low", "high"]) {
    const rows = rowsOf(node, which);
    const next = rows.map((r) => recRow(r, P));
    if (JSON.stringify(next) !== JSON.stringify(rows)) { setRows(node, which, next); any = true; }
  }
  return any;
}

// 0.3.4: the style buttons also set the HIGH-res 768 turbo (bypass) loader in the model subgraph
// (drama 0.5 / high motion 1.0 / motion copy 0.5, from /h3md/control_panel/presets).  That loader is found by its
// property h3md_role = "turbo768_high" (set in the example workflow), else by a title with "768" and 高清 / high.
function allGraphs() {
  const out = [], seen = new Set();
  const add = (g) => { if (g && !seen.has(g)) { seen.add(g); out.push(g); } };
  add(app.graph);
  for (const g of app.graph?.subgraphs?.values?.() || []) add(g);
  for (const g of app.graph?._subgraphs?.values?.() || []) add(g);
  return out;
}
export function turboHighLoaders() {
  const hits = [];
  for (const g of allGraphs()) for (const n of g._nodes || g.nodes || []) {
    if (n.type !== "H3MDLowVRAMLoraLoader" || n.mode === 4 || n.mode === 2) continue;
    const role = n.properties?.h3md_role, t = String(n.title || "");
    if (role === "turbo768_high" || (!role && /768/.test(t) && /高清|high/i.test(t))) hits.push(n);
  }
  return hits;
}
// 0.3.4: the "motion copy" style switches the simple workflow's third-party TARA nodes on (TARA LoRA + BFS TARA
// alignment, found by property h3md_role = tara_lora / tara_temporal) and bypasses "Sage low-res" (h3md_role sage_low,
// Sage stops TARA); every other style switches them back (TARA off, Sage low-res follows Sage high-res).  Without
// ComfyUI-BFSNodes or the TARA LoRA nothing is switched on (a missing node would stop the run) - a note says why.
const TARA_NODE = "BFSMiniMaxH3NativeTemporal";
const TARA_LORA = "minimax_h3_motion_transfer_tara_v1.0_ref2va.safetensors";
function roleNodes(role, titleRe) {
  const hits = [];
  for (const g of allGraphs()) for (const n of g._nodes || g.nodes || []) {
    const r = n.properties?.h3md_role;
    if (r === role || (!r && titleRe && titleRe.test(String(n.title || "")))) hits.push(n);
  }
  return hits;
}
function setMode(n, mode) { if (n.mode !== mode) { n.mode = mode; n.setDirtyCanvas?.(true, true); n.graph?.setDirtyCanvas?.(true, true); } }
// 0.5.0: the Remake loader (property h3md_role = remake_model, wired to the Loop's remake_model) is on only for the
// 多人互换 style; bypassed it sends nothing, so other styles never load the Remake model.  A file that is not in the
// loader's list stays off (a missing model would stop the run) - a note says why.
export function remakeSwitch(style) {
  const nodes = roleNodes("remake_model");
  if (!nodes.length) return "";
  const want = style === REMAKE_STYLE;
  let missing = false;
  for (const n of nodes) {
    const w = n.widgets?.find((x) => x.name === "unet_name") || n.widgets?.[0];
    const vals = w?.options?.values;
    const ok = !Array.isArray(vals) || !vals.length || vals.includes(w.value);
    if (want && !ok) missing = true;
    setMode(n, want && ok ? 0 : 4);
  }
  return missing ? L("Remake model not found (put viggle_remake_swap_pruned_int8_convrot.safetensors in models/diffusion_models, see Hugging Face Viggle/Viggle-Remake): the Remake model node stays off",
    "Remake 模型没找到（viggle_remake_swap_pruned_int8_convrot.safetensors 放 models/diffusion_models，见 Hugging Face Viggle/Viggle-Remake）：换人模型节点保持关闭") : "";
}
export function taraSwitch(style, P) {
  const lora = roleNodes("tara_lora"), temporal = roleNodes("tara_temporal");
  const sageLow = roleNodes("sage_low", /Sage.*(低清|low)/i), sageHigh = roleNodes("sage_high", /Sage.*(高清|high)/i);
  if (!lora.length && !temporal.length) return "";   // workflow without the TARA nodes: nothing to do
  const LG = globalThis.LiteGraph || window.LiteGraph;
  const hasNode = !!LG?.registered_node_types?.[TARA_NODE];
  const hasLora = !(P?.loras?.length) || P.loras.includes(TARA_LORA);
  const want = style === "motion_copy";
  if (want && (!hasNode || !hasLora)) {
    for (const n of [...lora, ...temporal]) setMode(n, 4);
    return !hasNode ? L("TARA motion copy needs the third-party ComfyUI-BFSNodes (Manager -> Install missing nodes); not installed: the TARA nodes stay off",
        "TARA 动作复刻需要第三方 ComfyUI-BFSNodes（Manager → 安装缺失节点），没装：TARA 节点保持关闭")
      : L("TARA LoRA not downloaded (minimax_h3_motion_transfer_tara_v1.0_ref2va): the TARA nodes stay off",
        "TARA LoRA 未下载（minimax_h3_motion_transfer_tara_v1.0_ref2va）：TARA 节点保持关闭");
  }
  for (const n of [...lora, ...temporal]) setMode(n, want ? 0 : 4);
  const highMode = sageHigh.length ? sageHigh[0].mode : 0;
  for (const n of sageLow) setMode(n, want ? 4 : highMode);
  return want ? L("Motion copy: TARA on, Sage low-res bypassed (the source video is <Video 1>, depth unticked; motion_transfer: is added at the front at queue time when the prompt has none)",
    "动作复刻：TARA 已打开，Sage 低清已旁路（原片当 <Video 1>、不勾 depth；提示词里没写 motion_transfer: 的话，排队时自动加在最前面）") : "";
}


// 0.4.6: motion copy needs the TARA trigger `motion_transfer:` at the start of every prompt.  When the panel's style is
// motion copy and the plan has no trigger (global or shot prompts), the Director's plan_json goes to the server with
// it added to the global prompt - at queue time only (the workflow and the editor keep the user's text).
export const MOTION_TRIGGER = "motion_transfer:";
export function withMotionTrigger(planText) {
  let plan;
  try { plan = typeof planText === "string" ? JSON.parse(planText) : planText; } catch { return planText; }
  if (!plan || typeof plan !== "object" || Array.isArray(plan)) return planText;
  const texts = [plan.globalPrompt, ...(Array.isArray(plan.segments) ? plan.segments.map((s) => s?.prompt) : [])];
  if (texts.some((t) => String(t || "").includes(MOTION_TRIGGER))) return planText;
  const g = String(plan.globalPrompt || "").trim();
  plan.globalPrompt = g ? `${MOTION_TRIGGER}\n${g}` : MOTION_TRIGGER;
  return typeof planText === "string" ? JSON.stringify(plan) : plan;
}
export function injectMotionTrigger(output) {
  if (!output || typeof output !== "object") return 0;
  const entries = Object.values(output);
  if (!entries.some((n) => n?.class_type === NODE && n.inputs?.style === "motion_copy")) return 0;
  let n = 0;
  for (const node of entries) {
    if (!String(node?.class_type || "").startsWith("H3MDDirector") || typeof node.inputs?.plan_json !== "string") continue;
    const next = withMotionTrigger(node.inputs.plan_json);
    if (next !== node.inputs.plan_json) { node.inputs.plan_json = next; n++; }
  }
  return n;
}

// Drive plan.swapEngine from the control-panel style (same rules as h3md_plan.setRemake).
// Keyframes are never stripped. Other styles delete swapEngine so Remake cannot stay armed.
export function applyRemakeForStyle(plan, style) {
  if (!plan || typeof plan !== "object" || Array.isArray(plan)) return plan;
  if (style === REMAKE_STYLE) {
    plan.swapEngine = "remake";
    if (plan.windowMode !== undefined) delete plan.windowMode;
  } else {
    delete plan.swapEngine;
  }
  return plan;
}
export function injectRemakeEngine(output) {
  if (!output || typeof output !== "object") return 0;
  const entries = Object.values(output);
  const panels = entries.filter((n) => n?.class_type === NODE);
  if (!panels.length) return 0;   // no panel: leave the Director plan as written
  const want = panels.some((n) => n.inputs?.style === REMAKE_STYLE);
  let n = 0;
  for (const node of entries) {
    if (!String(node?.class_type || "").startsWith("H3MDDirector") || typeof node.inputs?.plan_json !== "string") continue;
    let plan;
    try { plan = JSON.parse(node.inputs.plan_json); } catch { continue; }
    if (!plan || typeof plan !== "object" || Array.isArray(plan)) continue;
    const had = plan.swapEngine === "remake";
    const hadWin = plan.windowMode !== undefined;
    applyRemakeForStyle(plan, want ? REMAKE_STYLE : "balanced");
    const has = plan.swapEngine === "remake";
    if (had !== has || (has && hadWin)) {
      node.inputs.plan_json = JSON.stringify(plan);
      n++;
    }
  }
  return n;
}
function directorNodes() {
  const hits = [];
  for (const g of allGraphs()) for (const n of g._nodes || g.nodes || []) {
    if (String(n.type || "").startsWith("H3MDDirector")) hits.push(n);
  }
  return hits;
}
function syncPlanRemake(on) {
  for (const n of directorNodes()) {
    const ed = n.__h3md;
    if (ed && ed.plan) {
      applyRemakeForStyle(ed.plan, on ? REMAKE_STYLE : "balanced");
      ed.commit();
      continue;
    }
    const w = n.widgets?.find((x) => x.name === "plan_json");
    if (!w || typeof w.value !== "string" || !String(w.value).trim()) continue;
    try {
      const plan = JSON.parse(w.value);
      if (!plan || typeof plan !== "object" || Array.isArray(plan)) continue;
      applyRemakeForStyle(plan, on ? REMAKE_STYLE : "balanced");
      w.value = JSON.stringify(plan, null, 2);
      w.callback?.(w.value);
    } catch { /* leave a broken plan for the Director to report */ }
  }
}
// 0.5.91 (user 00:54): Import plan -> the Control Panel takes the plan's width / height (a portrait plan imported
// into a landscape panel ran at the wrong size). Returns the number of panels changed.
export function setPanelsSize(w, h) {
  w = Math.round(Number(w) || 0); h = Math.round(Number(h) || 0);
  if (w < 64 || h < 64) return 0;
  // 0.6.7: an H3MD Resolution node feeding the panel takes the plan's size too (its preview follows)
  let n = 0;
  try { n += setResolutionFromPlan(w, h); } catch (err) { console.warn("[H3MD] resolution node size", err); }
  for (const node of app.graph?._nodes || []) {
    if (node.type !== NODE || node.mode === 2 || node.mode === 4) continue;
    const ww = W(node, "width"), hw = W(node, "height");
    if (!ww || !hw || (ww.value === w && hw.value === h)) continue;
    ww.value = w; ww.callback?.(w);
    hw.value = h; hw.callback?.(h);
    node.setDirtyCanvas?.(true, true);
    n++;
  }
  return n;
}
// Director checkbox -> control panel style, without rewriting the plan a second time.
export function setPanelsFromRemake(on) {
  for (const n of app.graph?._nodes || []) {
    if (n.type !== NODE || n.mode === 2 || n.mode === 4) continue;
    const p = n.__h3mdPanel;
    if (!p) continue;
    const cur = W(n, "style")?.value || "balanced";
    if (on) {
      if (cur !== REMAKE_STYLE) p.setStyle(REMAKE_STYLE, "plan");
    } else if (cur === REMAKE_STYLE) {
      p.setStyle(p.styleBeforeRemake || "balanced", "plan");
    }
  }
}
// 0.6.6 redraw row: usable only while the Director's Seamless long video switch is on (plan.windowMode; the
// multi-person swap style drops it).  true / false, or null when no Director plan can be read (row left usable).
function seamlessOn() {
  let seen = false;
  for (const n of directorNodes()) {
    try {
      let plan = n.__h3md?.plan;
      if (!plan) {
        const text = n.widgets?.find((x) => x.name === "plan_json")?.value;
        if (typeof text !== "string" || !text.trim()) continue;
        plan = JSON.parse(text);
      }
      if (!plan || typeof plan !== "object" || Array.isArray(plan)) continue;
      seen = true;
      if (plan.windowMode && plan.swapEngine !== "remake") return true;
    } catch { /* a broken plan is the Director's to report */ }
  }
  return seen ? false : null;
}
// 0.6.6: the workflow has an enabled H3MD Sage Attention node (usually inside the Models & speed subgraph, out of
// sight) - the panel says so when SageAttention is not installed, since that is why the run is slower
function sageNodeOn() {
  for (const g of allGraphs()) for (const n of g._nodes || g.nodes || []) {
    if (n.type === "H3MDSageAttention" && n.mode !== 4 && n.mode !== 2) return true;
  }
  return false;
}
function planWantsRemake() {
  return directorNodes().some((n) => {
    try {
      if (n.__h3md?.plan) return n.__h3md.plan.swapEngine === "remake";
      const text = n.widgets?.find((x) => x.name === "plan_json")?.value;
      if (typeof text !== "string" || !text.trim()) return false;
      const plan = JSON.parse(text);
      return plan && typeof plan === "object" && plan.swapEngine === "remake";
    } catch { return false; }
  });
}

function ensureStyleChoices(node) {
  const w = W(node, "style");
  if (!w) return;
  const vals = STYLE_ORDER.slice();
  if (w.options) {
    if (Array.isArray(w.options.values)) w.options.values = vals;
    else if (Array.isArray(w.options)) { /* some builds store the list on options itself */ w.options.values = vals; }
  }
  if (Array.isArray(w.values)) w.values = vals;
}

function setTurboHigh(v) {
  if (typeof v !== "number") return;
  for (const n of turboHighLoaders()) {
    const w = n.widgets?.find((x) => x.name === "strength_model");
    if (w) { w.value = v; w.callback?.(v); n.setDirtyCanvas?.(true, true); }
  }
}

// "3, 6-7, 9" -> [3,6,7,9] (1-based) or null when the writing is wrong; "" -> []
export function parseSegments(text) {
  let raw = String(text || "").trim();
  if (!raw) return [];
  for (const [a, b] of [["，", ","], ["、", ","], ["；", ","], [";", ","], ["～", "-"], ["~", "-"], ["–", "-"], ["—", "-"], ["到", "-"]]) raw = raw.split(a).join(b);
  const out = new Set();
  for (let part of raw.replace(/\s+/g, ",").split(",")) {
    part = part.trim();
    if (!part) continue;
    const m = part.match(/^(\d+)(?:-(\d+))?$/);
    if (!m) return null;
    let lo = Number(m[1]), hi = Number(m[2] ?? m[1]);
    if (lo > hi) [lo, hi] = [hi, lo];
    if (lo < 1) return null;
    for (let k = lo; k <= hi; k++) out.add(k);
  }
  return [...out].sort((a, b) => a - b);
}

// segments the Loop will run = the Director's auto-split result (numbered as in the log), or null if unknown yet
function totalSegments() {
  for (const n of app.graph?._nodes || []) {
    const a = n.__h3md?.as;
    if (a && a.ok && Number.isFinite(Number(a.segments))) return Number(a.segments);
  }
  return null;
}

// 0.4.5 试镜: what each number means (from the Director's preview): [{n, shots:[a,b], start, end, after}] or null
function trialParts() {
  for (const n of app.graph?._nodes || []) {
    const a = n.__h3md?.as;
    if (a && a.ok && Array.isArray(a.trial)) return a.trial;
  }
  return null;
}
const mmss = (t) => `${Math.floor(t / 60)}:${String(Math.round(t % 60)).padStart(2, "0")}`;
const shotsZh = (p) => { const w = L("shot", "镜头"), ws = L("shots", "镜头"); return p.shots[0] === p.shots[1] ? `${w} ${p.shots[0]}` : `${ws} ${p.shots[0]}–${p.shots[1]}`; };
const partZh = (p) => L(`${shotsZh(p)} (${mmss(p.start)}–${mmss(p.end)})`, `${shotsZh(p)}（${mmss(p.start)}–${mmss(p.end)}）`);

function hintText(text, total = totalSegments()) {
  const parts = trialParts();
  if (parts) total = parts.length;
  const s = parseSegments(text);
  const all = total ? L(`${total} segment(s)`, `共 ${total} 段`) : "";
  if (s === null) return { bad: true, t: L("cannot read it - e.g.  2   1-2   3, 6-7, 9", "写法有误 —— 例  2   1-2   3, 6-7, 9") };
  if (total && s.length && s[s.length - 1] > total)
    return { bad: true, t: L(`out of range: only ${total} trial part(s)`, `超出范围：本片只有 ${total} 段试镜`) };
  if (parts) {
    if (!s.length) return { bad: false, t: L(`Empty = the whole video (${parts.length} trial parts; click a part below to run only that one)`, `试镜空着 = 出整片（共 ${parts.length} 段试镜，点下面的段落只跑那一段）`) };
    return { bad: false, set: true, t: L(`⚠ Trial: only ${s.map((k) => partZh(parts[k - 1])).join(", ")}. Clear the box to render everything`, `⚠ 试镜中：只跑 ${s.map((k) => partZh(parts[k - 1])).join("、")}。要出整片请清空`) };
  }
  if (!s.length) return { bad: false, t: L(`Run all: cached segments are reused${all ? " (" + all + ")" : ""}`, `全部跑完：有缓存的段直接用${all ? "（" + all + "）" : ""}`) };
  return { bad: false, set: true, t: L(`⚠ Trial: only segment(s) ${s.join(", ")}${all ? " (" + all + ")" : ""}, cached ones again too. Clear the box to run everything`, `⚠ 试镜中：只跑第 ${s.join("、")} 段${all ? "（" + all + "）" : ""}，有缓存的也重新生成。要出整片请清空`) };
}

// a wrong "which segments" box blocks the queue (instead of failing after the models are loaded)
export function panelProblems() {
  const out = [];
  for (const n of app.graph?._nodes || []) {
    if (n.type !== NODE || n.mode === 2 || n.mode === 4) continue;
    const h = hintText(W(n, "segments_to_run")?.value);
    if (h.bad) out.push(h.t);
  }
  return out;
}

const loraOption = (n) => el("option", { value: n }, n.replace(/\.safetensors$/i, ""));

function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null) continue;
    if (k === "style") Object.assign(e.style, v);
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k in e && typeof v !== "string") e[k] = v;
    else e.setAttribute(k, v);
  }
  for (const c of kids.flat()) if (c != null) e.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return e;
}

const CSS = `
.h3mdcp{font:12px sans-serif;color:#ddd;display:flex;flex-direction:column;gap:6px;padding:2px 2px 6px}
.h3mdcp .field{display:flex;align-items:center;gap:6px;padding:0 4px}.h3mdcp .field label{width:78px;flex:none;color:#bcd;font-size:11px}
.h3mdcp .field input{flex:1;min-width:0;background:#1e1e1e;color:#ddd;border:1px solid #444;border-radius:3px;font-size:12px;padding:3px 5px}
.h3mdcp .field.off{opacity:.45}.h3mdcp .field.off input{cursor:not-allowed}
.h3mdcp .hint{font-size:11px;color:#9ab;padding:0 4px;display:flex;align-items:center;gap:6px}.h3mdcp .hint.bad{color:#fff;background:#8a2a2a;border-radius:4px;padding:4px 6px}
.h3mdcp .hint.set{color:#1a1a1a;background:#f0a020;border-radius:4px;padding:4px 6px;font-weight:bold}
.h3mdcp .trials{display:flex;flex-wrap:wrap;gap:4px;padding:2px 4px}.h3mdcp .trials button{font-size:11px;padding:2px 7px;border:1px solid #556;border-radius:10px;background:#2a3540;color:#cde;cursor:pointer}.h3mdcp .trials button.on{background:#f0a020;color:#111;border-color:#f0a020;font-weight:bold}
.h3mdcp .hint button{margin-left:auto;font-size:11px;padding:1px 6px;border:1px solid #333;border-radius:4px;background:#fff3;color:inherit;cursor:pointer}
.h3mdcp .styles{display:flex;gap:4px}.h3mdcp .styles button{flex:1;padding:5px 2px;border:1px solid #555;border-radius:5px;background:#2a2a2a;color:#ccc;cursor:pointer;font-size:11px}
.h3mdcp .styles button.on{background:#2f5d8a;border-color:#4a8bd0;color:#fff}
.h3mdcp .taranote{margin:4px 0 2px;padding:4px 6px;border-radius:5px;background:rgba(80,120,60,.25);border:1px solid #6a8f50;color:#dfe9d6;font-size:11px;line-height:1.4}
.h3mdcp .box{border:1px solid #444;border-radius:6px;padding:4px}.h3mdcp .head{display:flex;align-items:center;gap:6px;margin-bottom:3px}
.h3mdcp .head b{flex:1}.h3mdcp .head button,.h3mdcp .add{font-size:11px;padding:2px 6px;border:1px solid #555;border-radius:4px;background:#2a2a2a;color:#ccc;cursor:pointer}
.h3mdcp .row{display:flex;align-items:center;gap:4px;margin:2px 0}.h3mdcp .row select{flex:1;min-width:0;background:#1e1e1e;color:#ddd;border:1px solid #444;border-radius:3px;font-size:11px}
.h3mdcp .row .h3md-lora-pick{flex:1;min-width:0;background:#1e1e1e;color:#ddd;border:1px solid #444;border-radius:3px;font-size:11px;padding:1px 4px}
.h3mdcp .row input[type=number]{width:52px;background:#1e1e1e;color:#ddd;border:1px solid #444;border-radius:3px;font-size:11px}
.h3mdcp .row.off select,.h3mdcp .row.off input[type=number]{opacity:.45}.h3mdcp .row .x{cursor:pointer;color:#999;padding:0 3px}
.h3mdcp .row.missing select{border-style:dashed;color:#999}.h3mdcp .row .nd{font-size:10px;color:#9aa;white-space:nowrap;text-decoration:none;border:1px solid #556;border-radius:8px;padding:0 5px}.h3mdcp a.nd:hover{color:#cde;border-color:#8ab}
.h3mdcp .skipnote{margin:2px 0;padding:4px 6px;border-radius:5px;background:rgba(120,120,120,.2);border:1px solid #667;color:#ccd;font-size:11px;line-height:1.4}.h3mdcp .rec{font-size:10px;color:#7a9;width:10px}`;
function injectCss() { if (document.getElementById("h3mdcp-css")) return; document.head.append(el("style", { id: "h3mdcp-css" }, CSS)); }

class Panel {
  constructor(node) {
    this.node = node;
    this.root = el("div", { class: "h3mdcp" });
    // 0.6.7: the content lives in its own box with its natural height, watched by a ResizeObserver: whenever the
    // content changes size OR becomes visible again (another workflow tab / list shown and back, node scrolled into
    // view, presets arriving late) the node is fitted again.  Before, fit() measured only right after a render and gave
    // up after 3 s when the panel was hidden, so the node could stay shorter than its lists (rows cut off at the bottom)
    this.inner = el("div", { class: "h3mdcp-inner" });
    this.root.append(this.inner);
    if (typeof ResizeObserver !== "undefined") new ResizeObserver(() => this.fit()).observe(this.inner);
    for (const ev of ["pointerdown", "wheel"]) this.root.addEventListener(ev, (e) => e.stopPropagation(), { passive: true });
    this.widget = node.addDOMWidget("h3md_panel_ui", "h3md_panel_ui", this.root, {
      serialize: false, hideOnZoom: false, getValue: () => undefined, setValue: () => {},
      getMinHeight: () => this.minH || 360, getMaxHeight: () => this.minH || 360,
    });
    this.widget.serialize = false;
    this.styleBeforeRemake = "balanced";
    ensureStyleChoices(node);
    // 0.6.6: the trial box and the new redraw box are drawn by the panel (redraw one row above trial); their widgets
    // stay as the stored values, in the declared order, so saved workflows keep loading
    for (const n of ["style", "lora_low", "lora_high", "segments_to_run", "redraw", "trial_low_only"]) { const w = W(node, n); if (w) w.hidden = true; }
    const seg = W(node, "segments_to_run");
    if (seg) seg.label = L("trial", "试镜");
    if (seg) { const cb = seg.callback; seg.callback = (...a) => { const r = cb?.apply(seg, a); this.render(); return r; }; }
    const interp = W(node, "interpolate");
    if (interp) { const cb = interp.callback; interp.callback = (...a) => { const r = cb?.apply(interp, a); this.syncFps(); return r; }; }
    this.syncFps();
    presets().then(() => this.render());
    sageStatus().then((s) => { this.sage = s; this.render(); });
    onLocaleChange(() => { if (seg) seg.label = L("trial", "试镜"); this.render(); });   // 0.6.7: follow ComfyUI's language
    this.render();
  }

  // 0.6.6: one grey line when SageAttention is not installed (optional, the run works without it), with the steps
  sageEl() {
    const s = this.sage;
    if (!s || s.active !== false || !sageNodeOn()) return [];
    const box = el("div", { class: "skipnote" }, el("span", {}, "⚡ " + L(s.status_en, s.status_zh) + " "),
      el("a", { href: "#", style: { color: "#9cf" }, onclick: (e) => { e.preventDefault(); this.sageOpen = !this.sageOpen; this.render(); } }, this.sageOpen ? L("Hide", "收起") : L("How to install", "怎么装")));
    if (this.sageOpen) box.append(el("div", { style: { marginTop: "4px", userSelect: "text", whiteSpace: "pre-wrap" } }, L(s.how_en, s.how_zh) || ""));
    return [box];
  }

  syncFps() {
    const on = !!W(this.node, "interpolate")?.value, fps = W(this.node, "fps");
    if (fps) { fps.disabled = !on; if (!on) fps.value = 24; }
    this.node.setDirtyCanvas?.(true, true);
  }

  setStyle(style, origin) {
    const P = presetCache || {};
    const sw = W(this.node, "style");
    const cur = sw?.value || "balanced";
    if (style === REMAKE_STYLE && cur !== REMAKE_STYLE) this.styleBeforeRemake = (cur && cur !== REMAKE_STYLE) ? cur : "balanced";
    if (sw) { sw.value = style; sw.callback?.(style); }
    // 多人互换 leaves the current LoRA lists and high-res 768 turbo as they were (high-res schedule unchanged).
    if (appliesLoraPresets(style)) {
      for (const which of ["low", "high"]) setRows(this.node, which, applyStyle(rowsOf(this.node, which), style, which, P));
      setTurboHigh(P.turbo_high?.[style]);
    }
    this.taraNote = taraSwitch(style, P);
    const rmNote = remakeSwitch(style);
    this.remakeNote = style === REMAKE_STYLE ? [STYLE_TIP.remake, rmNote].filter(Boolean).join(" · ") : "";
    if (origin !== "plan") syncPlanRemake(style === REMAKE_STYLE);
    this.render();
  }

  table(which) {
    const P = presetCache || { loras: [] };
    const rows = rowsOf(this.node, which);
    const installed = new Set(P.loras || []);
    const style = W(this.node, "style")?.value || "balanced";
    const box = el("div", { class: "box" },
      el("div", { class: "head" }, el("b", {}, which === "low" ? L("Low-res pass LoRAs", "低清 LoRA") : L("High-res pass LoRAs", "高清 LoRA")),
        el("button", { title: L("back to the recommended values of the selected style (your own rows stay)", "恢复所选风格的推荐值（你自己加的行保留）"),
          onclick: () => { setRows(this.node, which, applyStyle(rows, style, which, P)); this.render(); } }, L("Reset", "恢复推荐"))));
    rows.forEach((r, i) => {
      const optional = notDownloaded(r, P);
      const missing = optional || ((!r.key || !P.info?.[r.key]) && P.loras?.length && !installed.has(r.lora));
      const info = optional ? P.info?.[r.key] : null;
      const upd = (patch) => { const rs = rowsOf(this.node, which); rs[i] = { ...rs[i], ...patch }; setRows(this.node, which, rs); this.render(); };
      // 0.6.91: no LoRA list from the server (RunningHub and other clouds): a button that opens the platform's LoRA
      // library (or asks for the file name) instead of an empty dropdown that did nothing
      const listed = (P.loras || []).length > 0;
      const sel = listed ? el("select", { title: r.lora + (optional ? "\n" + L("not downloaded - optional, the run works without it", "未下载（可选推荐，没有也能跑）") : missing ? "\n" + L("not found in models/loras, skipped when run", "找不到这个文件，运行时会跳过") : ""), onchange: (e) => upd({ lora: e.target.value, key: null }) })
        : pickButton(el, r.lora, (name) => upd({ lora: name, key: null }), { style: { minWidth: "0", flex: "1" } });
      if (listed) {
        // 0.4.3: only this row's LoRA at first; the full list (every file in models/loras - hundreds, times 16-18 rows =
        // thousands of <option>s, ~76 ms per panel re-render) is filled in when this dropdown is opened or focused
        sel.append(loraOption(r.lora));
        sel.value = r.lora;
        const fill = () => {
          if (sel.dataset.full) return;
          sel.dataset.full = "1";
          sel.replaceChildren(...[...new Set([r.lora, ...(P.loras || [])])].map(loraOption));
          sel.value = r.lora;
        };
        sel.addEventListener("pointerdown", fill);
        sel.addEventListener("focus", fill);
      }
      box.append(el("div", { class: `row${r.on ? "" : " off"}${missing ? " missing" : ""}` },
        el("span", { class: "rec", title: r.key ? L("recommended (follows the style buttons)", "推荐（跟着风格按钮变）") : L("your own LoRA", "你自己加的 LoRA") }, r.key ? "★" : ""),
        el("input", { type: "checkbox", checked: !!r.on, onchange: (e) => upd({ on: e.target.checked }) }),
        sel,
        ...(optional ? [el("a", { class: "nd", href: info?.url || null, target: "_blank", rel: "noopener", title: L(`optional, not downloaded: ${info?.file || r.lora}\nclick for the download page; the run works without it`, `可选推荐，没下载：${info?.file || r.lora}\n点这里打开下载页；没有也能跑`) }, L("optional", "未下载·可选"))]
          : missing ? [el("span", { class: "nd", title: L("file not found, skipped when run", "找不到这个文件，运行时会跳过") }, L("not found", "找不到"))] : []),
        el("input", { type: "number", step: "0.05", value: String(r.strength), onchange: (e) => upd({ strength: Number(e.target.value) || 0 }) }),
        el("span", { class: "x", title: L("remove this row", "删除这一行"), onclick: () => { const rs = rowsOf(this.node, which); rs.splice(i, 1); setRows(this.node, which, rs); this.render(); } }, "✕")));
    });
    box.append(el("button", { class: "add", onclick: async () => {
      let rs = rowsOf(this.node, which);
      let first = (P.loras || []).find((n) => !rs.some((r) => r.lora === n)) || (P.loras || [])[0] || "";
      if (!first) {   // 0.6.91: no list from the server: the platform's LoRA library (RunningHub) or a typed name
        first = await pickLora("");
        if (!first) return;
        rs = rowsOf(this.node, which);   // re-read: the rows may have changed while the library was open
      }
      rs.push({ key: null, lora: first, on: true, strength: 1.0 });
      setRows(this.node, which, rs); this.render();
    } }, L("+ Add LoRA", "＋ 添加 LoRA")));
    return box;
  }

  // 0.6.6: one labelled text box bound to a hidden widget (value kept in the widget, so it is saved with the workflow)
  fieldRow(label, name, placeholder, tip, off) {
    const w = W(this.node, name);
    const inp = el("input", { type: "text", placeholder, title: tip, disabled: off ? true : null,
      onchange: (e) => { const v = e.target.value.trim(); if (w) { w.value = v; w.callback?.(v); } this.render(); } });
    inp.value = String(w?.value ?? "");
    return el("div", { class: `field${off ? " off" : ""}`, title: tip }, el("label", {}, label), inp);
  }
  redrawEls() {
    const on = seamlessOn();
    this.seamless = on;
    const off = on === false, w = W(this.node, "redraw"), v = String(w?.value ?? "").trim();
    const tip = L("Redraw: render chosen seconds of a finished run again with a new seed; everything else stays exactly as it was. Write the time on the whole video, e.g. 4-8 or 4-8, 1:12-1:15. Run the whole video once first; every run tries a new seed - clear the box when you like it. Only with Seamless long video on the Director.",
      "重画：把成片里的某几秒用新种子再画一遍，其余一帧不动。写成片上的时间，如 4-8 或 4-8, 1:12-1:15。先完整跑过一次才能重画；每运行一次换一个新种子，满意后清空。只在导演台开了「无接缝长视频」时可用。");
    const out = [this.fieldRow(L("redraw", "重画"), "redraw", off ? L("Seamless long video is off on the Director: not available", "导演台没开「无接缝长视频」，这一栏不可用") : L("empty = no redraw; e.g. 4-8 or 4-8, 1:12-1:15 (seconds on the video)", "空 = 不重画；例 4-8 或 4-8, 1:12-1:15（成片上的秒数）"), tip, off)];
    if (v && !off) {
      const box = el("div", { class: "hint set" }, el("span", {}, L(`↑ ⚠ Redraw: only ${v} s, the rest stays; a new seed each run. Clear the box when you like it`, `↑ ⚠ 重画中：只重画 ${v} 秒，其余不动，每次运行换新种子。满意后请清空`)));
      box.append(el("button", { title: L("clear the redraw box", "清空重画框"), onclick: () => { if (w) { w.value = ""; w.callback?.(""); } this.render(); } }, L("Clear", "清空")));
      out.push(box);
    } else if (v && off) {
      out.push(el("div", { class: "hint" }, el("span", {}, L(`↑ ${v} is filled in but Seamless long video is off: this run ignores it`, `↑ 填着 ${v}，但没开「无接缝长视频」，这次运行会忽略它`))));
    }
    return out;
  }

  // 0.6.7: "只跑低清" checkbox, one row above the trial box (bound to the hidden trial_low_only widget)
  lowOnlyEl() {
    const w = W(this.node, "trial_low_only");
    if (!w) return null;   // older node definition
    const tip = L("Off (default): the trial parts run low-res + high-res. On: they stop after the low-res pass (quick look; saved as *_lowres). With seamless long video the full run later reuses that low-res pass and only adds the high-res pass.",
      "不勾（默认）：试镜的段低清、高清都跑；勾上：只跑低清就停（快速看一眼，存成 *_lowres）。开着无接缝长视频时，之后出整片会直接接着用这次的低清结果，只补跑高清。");
    // 0.6.7 (user 21:59): in the left label column, left-aligned with "redraw" / "trial", the words right after the box
    // (not the .field row: its input rule stretched the checkbox to the middle and pushed the words to the far right)
    const cb = el("input", { type: "checkbox", checked: !!w.value, title: tip,
      style: { flex: "none", width: "14px", height: "14px", margin: "0", cursor: "pointer", accentColor: "#ffffff",
        outline: "1px solid #ffffff", outlineOffset: "-1px", borderRadius: "2px" },
      onchange: (e) => { w.value = !!e.target.checked; w.callback?.(w.value); this.render(); } });
    const has = !!String(W(this.node, "segments_to_run")?.value ?? "").trim();
    return el("label", { title: tip, style: { display: "flex", alignItems: "center", justifyContent: "flex-start", gap: "5px",
      padding: "0 4px", margin: "2px 0", color: "#ffffff", fontSize: "12px", cursor: "pointer" } }, cb,   // white, always full strength (user 21:59)
      el("span", {}, L("trial: low-res only", "试镜只跑低清") + (w.value && !has ? L(" (no effect while the trial box is empty)", "（试镜框空着时不起作用）") : "")));
  }

  // hint under the "which segments" box: grey = run all; orange banner + Clear = only some segments are set (kept
  // after the run on purpose, so the same segment can be generated again); red = wrong / out of range
  hintEl(h) {
    const cls = `hint trialhint${h.bad ? " bad" : h.set ? " set" : ""}`;
    const box = el("div", { class: cls }, el("span", {}, "↑ " + h.t));
    if (h.set || h.bad) box.append(el("button", { title: L("clear the box: run everything (cached segments reused)", "清空：出整片（有缓存的直接用）"),
      onclick: () => { const w = W(this.node, "segments_to_run"); if (w) { w.value = ""; w.callback?.(""); } this.render(); } }, L("Clear", "清空")));
    return box;
  }

  // 0.4.5 试镜: one button per part (click = only this part; shift-click = add / remove)
  trialsEl() {
    const parts = trialParts();
    const box = el("div", { class: "trials" });
    if (!parts || parts.length < 2) return box;
    const sel = parseSegments(W(this.node, "segments_to_run")?.value) || [];
    for (const p of parts) {
      box.append(el("button", { class: sel.includes(p.n) ? "on" : null, title: L(`trial ${p.n}: ${partZh(p)}${p.after === "continue" ? " (continues the long take of the part before: that one is used / rendered first)" : ""}`, `试镜 ${p.n}：${partZh(p)}${p.after === "continue" ? "（接着上一段的长镜头，会先用 / 先补跑上一段）" : ""}`),
        onclick: (e) => {
          const w = W(this.node, "segments_to_run"); if (!w) return;
          let cur = parseSegments(w.value) || [];
          cur = e.shiftKey ? (cur.includes(p.n) ? cur.filter((k) => k !== p.n) : [...cur, p.n].sort((a, b) => a - b)) : (cur.length === 1 && cur[0] === p.n ? [] : [p.n]);
          w.value = cur.join(", "); w.callback?.(w.value); this.render();
        } }, `${L("trial", "试镜")} ${p.n} · ${shotsZh(p)} · ${mmss(p.start)}–${mmss(p.end)}`));
    }
    return box;
  }

  // cheap refresh of the hint line only (the Director's auto-split count arrives later / changes)
  updateHint() {
    if (seamlessOn() !== this.seamless) { this.render(); return; }   // 0.6.6: the redraw row follows the Director's switch
    const old = this.root.querySelector(".hint.trialhint");
    if (!old) return;
    const h = hintText(W(this.node, "segments_to_run")?.value);
    let changed = false;
    if (old.firstChild?.textContent !== "↑ " + h.t) { old.replaceWith(this.hintEl(h)); changed = true; }
    const sig = JSON.stringify(trialParts()) + (W(this.node, "segments_to_run")?.value || "");
    if (sig !== this.trialSig) { this.trialSig = sig; this.root.querySelector(".trials")?.replaceWith(this.trialsEl()); changed = true; }
    // 0.5.91 (user 15:18): after Import plan the trial buttons (试镜 1-4) arrive here, a second later - the panel grew
    // but the node kept its old height, so the last LoRA rows hung out below it until another style was clicked
    if (changed) this.fit();
  }

  render() {
    injectCss();
    tidyRows(this.node, presetCache);
    const h = hintText(W(this.node, "segments_to_run")?.value);
    const style = W(this.node, "style")?.value || "balanced";
    this.inner.replaceChildren(
      ...this.redrawEls(),
      ...[this.lowOnlyEl()].filter(Boolean),
      this.fieldRow(L("trial", "试镜"), "segments_to_run", L("empty = the whole video; e.g. 2 or 1-2 or 3, 6-7", "空 = 出整片；例 2 或 1-2 或 3, 6-7"),
        L("Trial: render only these parts; empty = the whole video (cached parts reused). With Seamless long video a part is one of the buttons under the box. The box keeps its value (orange banner) until you clear it.",
          "试镜：只跑填的这几段；空 = 出整片（有缓存的直接用）。开了无接缝长视频时，段 = 框下面那排按钮。框里的值会保留（橙色提示），出整片请清空。"), false),
      this.hintEl(h),
      this.trialsEl(),
      el("div", { class: "styles" }, ...SHOWN_STYLES.map((s) =>
        el("button", { class: s === style ? "on" : "", title: STYLE_TIP[s], onclick: () => this.setStyle(s) }, STYLE_LABEL[s]))),
      ...(this.taraNote ? [el("div", { class: "taranote" }, this.taraNote)] : []),
      ...(this.remakeNote ? [el("div", { class: "taranote" }, this.remakeNote)] : []),
      ...(this.skipNote ? [el("div", { class: "skipnote" }, this.skipNote)] : []),
      ...this.sageEl(),
      this.table("low"), this.table("high"));
    this.fit();
  }

  // the node grows / shrinks with the LoRA tables (+ / ✕ rows), keeping its width
  fit() {
    if (this.fitQueued) return;   // several changes in one frame -> one fit
    this.fitQueued = true;
    requestAnimationFrame(() => {
      this.fitQueued = false;
      // the inner box has the content's natural height (the root is stretched to the widget area, so it never
      // shrinks); 0 = hidden right now: the ResizeObserver calls fit() again when it is shown
      const h = this.inner.offsetHeight;
      if (!h) return;
      const need = Math.ceil(h) + 14;
      const grew = need !== this.minH;
      this.minH = need;
      const size = this.node.computeSize?.();
      // the content changed, or the node is shorter than its content (a plan import / a restored layout changed it
      // behind our back); a node the user made taller is left alone
      if (size && this.node.setSize && (grew || (this.node.size?.[1] || 0) < size[1] - 1)) {
        this.node.setSize([this.node.size[0], size[1]]);
      }
      this.node.setDirtyCanvas?.(true, true);
    });
  }
}

app.registerExtension({
  name: "H3MD.ControlPanel",
  setup() {
    setInterval(() => { for (const n of app.graph?._nodes || []) if (n.type === NODE) n.__h3mdPanel?.updateHint(); }, 1000);
    const g2p = app.graphToPrompt;   // 0.4.6: add the TARA trigger to the outgoing plan (see withMotionTrigger)
    if (typeof g2p === "function") {
      app.graphToPrompt = async function (...args) {
        const r = await g2p.apply(app, args);
        try {
          if (injectRemakeEngine(r?.output)) console.info("[H3MD] plan.swapEngine synced from the control-panel style remake");
          if (injectMotionTrigger(r?.output)) console.info("[H3MD] motion_transfer: added to the plan's global prompt (motion copy style)");
        }
        catch (e) { console.warn("[H3MD] motion trigger", e); }
        return r;
      };
    }
    const original = app.queuePrompt;
    const queue = typeof original === "function" ? (...args) => original.apply(app, args) : null;
    if (queue) {
      app.queuePrompt = async function (...args) {
        const bad = panelProblems();
        if (bad.length) {
          const msg = L("H3MD Control Panel · trial: ", "H3MD 总控台 · 试镜：") + bad[0];
          try { app.extensionManager?.toast?.add?.({ severity: "error", summary: "H3MD", detail: msg, life: 6000 }); }
          catch { /* older frontend */ }
          console.warn("[H3MD]", msg);
          return false;
        }
        return queue(...args);
      };
    }
    // (v0.3: the box is NOT cleared after a run - the same segment can be generated again; it shows an orange banner)
  },
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name !== NODE) return;
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const r = created?.apply(this, arguments);
      this.__h3mdPanel = new Panel(this);
      if (!this.size || this.size[0] < 360) this.setSize?.([400, this.size?.[1] || 600]);
      return r;
    };
    // 0.6.6: the run skipped LoRA rows whose file is not there (optional recommendations) - say which, once per run
    const executed = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (out) {
      const r = executed?.apply(this, arguments);
      const p = this.__h3mdPanel, sk = out?.h3md_panel?.[0]?.skipped;
      if (p && Array.isArray(sk)) {
        const names = sk.map((n) => n.replace(/\.safetensors$/i, ""));
        const note = sk.length ? L(`The last run skipped ${sk.length} optional LoRA(s) that are not downloaded (the video was made as usual): ${names.join(", ")}`, `上次运行跳过了 ${sk.length} 个没下载的可选 LoRA，照常出片：${names.join("、")}`) : "";
        if (note !== (p.skipNote || "")) { p.skipNote = note; p.render(); }
      }
      return r;
    };
    const configure = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const r = configure?.apply(this, arguments);
      queueMicrotask(() => {
        ensureStyleChoices(this);
        const p = this.__h3mdPanel;
        if (p && planWantsRemake() && (W(this, "style")?.value || "balanced") !== REMAKE_STYLE) p.setStyle(REMAKE_STYLE, "plan");
        p?.syncFps(); p?.render();
      });
      return r;
    };
  },
});
