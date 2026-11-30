// H3MD Resolution (0.6.7): ratio buttons / custom ratio / custom size, size (short side, long side, megapixels),
// snap (off / 8 / 16 / 32 / 64) and a preview box.  The settings live in the hidden 'state' widget (JSON), so they
// are saved with the workflow.  Layout after the AspectRatio node of ComfyUI-Dehypnotic (MIT, (c) 2026 Dehypnotic);
// own code.  setResolutionFromPlan() is called by Import plan (through the Control Panel's setPanelsSize).
import { app } from "../../scripts/app.js";
import { L, onLocaleChange } from "./h3md_i18n.js";

export const RES_NODE = "H3MDResolution";
const SNAPS = [1, 8, 16, 32, 64];
const DEFAULT = {
  mode: "preset", ratio: "16:9", size_mode: "mp", value_min: 1088, value_max: 1920, value_mp: 2.1,
  ratio_w: 4, ratio_h: 3, dims_w: 1920, dims_h: 1088, snap: 32, slots: ["16:9", "3:2", "1:1"], from_plan: false,
};
const PRESETS = [
  ["1:1", "SQUARE", "方形"], ["4:3", "STANDARD", "标准"], ["3:2", "CLASSIC", "经典"],
  ["16:9", "WIDESCREEN", "宽屏"], ["21:9", "ULTRAWIDE", "超宽"], ["3:4", "PORTRAIT", "竖版"],
  ["2:3", "PHOTO", "照片"], ["9:16", "MOBILE", "手机"], ["9:21", "VERTICAL", "长竖屏"],
];

// ------------------------------------------------------------------ the same maths as h3md_resolution.py
const num = (v, d) => (Number.isFinite(Number(v)) && v !== "" && v !== null ? Number(v) : d);
function parseRatio(t) {
  const m = String(t || "").split(" ")[0].split(":").map(Number);
  return m.length === 2 && m[0] > 0 && m[1] > 0 ? m : [16, 9];
}
const snapTo = (v, s) => Math.max(64, Math.floor(v / s + 0.5) * s);
// each tab has its own snap (like the original): snap_preset / snap_ratio / snap_dims, else the old shared 'snap'
const snapOf = (s, mode = s.mode) => { const v = Number(s["snap_" + mode] ?? s.snap); return SNAPS.includes(v) ? v : 32; };
// and its own size values: presets use value_<min|max|mp>, custom ratio ratio_value_<...> (else the preset value)
const valKey = (mode, sm) => (mode === "ratio" ? "ratio_value_" : "value_") + sm;
const valOf = (s, sm) => num(s[valKey(s.mode, sm)] ?? s["value_" + sm], DEFAULT["value_" + sm]);
// '1024*1.5', '(1920+64)/2': digits, + - * / ( ) and dots only (own small parser, no eval)
export function calc(text) {
  const t = String(text ?? "").replace(/\s+/g, "");
  if (!t || t.length > 64 || !/^[0-9+\-*/().]+$/.test(t)) return NaN;
  let i = 0;
  const expr = () => { let v = term(); while (t[i] === "+" || t[i] === "-") { const o = t[i++]; const r = term(); v = o === "+" ? v + r : v - r; } return v; };
  const term = () => { let v = fac(); while (t[i] === "*" || t[i] === "/") { const o = t[i++]; const r = fac(); v = o === "*" ? v * r : v / r; } return v; };
  const fac = () => {
    if (t[i] === "-") { i++; return -fac(); }
    if (t[i] === "(") { i++; const v = expr(); if (t[i++] !== ")") return NaN; return v; }
    const rest = t.slice(i);
    const m = rest.match(/^\d*\.?\d+/) || rest.match(/^\d+\.?/);
    if (!m) return NaN;
    i += m[0].length; return Number(m[0]);
  };
  const v = expr();
  return i === t.length && Number.isFinite(v) ? v : NaN;
}
function sizeFromRatio(r, sm, v) {
  if (sm === "min") return r >= 1 ? [v * r, v] : [v, v / r];
  if (sm === "max") return r >= 1 ? [v, v / r] : [v * r, v];
  const w = Math.sqrt(Math.max(0.01, v) * 1e6 * r);
  return [w, w / r];
}
export function computeSize(st) {
  const s = { ...DEFAULT, ...(st || {}) };
  const snap = snapOf(s);
  let w, h;
  if (s.mode === "dims") { w = num(s.dims_w, 1920); h = num(s.dims_h, 1088); }
  else {
    let [rw, rh] = s.mode === "ratio" ? [num(s.ratio_w, 4), num(s.ratio_h, 3)] : parseRatio(s.ratio);
    if (!(rw > 0 && rh > 0)) [rw, rh] = [4, 3];
    const sm = ["min", "max", "mp"].includes(s.size_mode) ? s.size_mode : "mp";
    [w, h] = sizeFromRatio(rw / rh, sm, valOf(s, sm));
  }
  w = Math.min(8192, snapTo(w, snap)); h = Math.min(8192, snapTo(h, snap));
  return [w, h];
}

// ------------------------------------------------------------------ styles
const CSS = `
.h3res{display:flex;flex-direction:column;gap:7px;padding:8px;background:#1b1b1b;border:1px solid #333;border-radius:8px;color:#ddd;font:11px sans-serif;box-sizing:border-box}
.h3res .tabs,.h3res .grid,.h3res .slots,.h3res .sm{display:grid;gap:5px}
.h3res .tabs{grid-template-columns:1fr 1fr 1fr}.h3res .grid{grid-template-columns:repeat(3,1fr)}
.h3res .slots{grid-template-columns:repeat(3,1fr)}.h3res .sm{grid-template-columns:repeat(3,1fr)}
.h3res button{background:#262626;color:#ddd;border:1px solid #3c3c3c;border-radius:5px;padding:5px 2px;cursor:pointer;font:600 11px sans-serif;line-height:1.15}
.h3res button:hover{border-color:#5a5a5a}.h3res button.on{background:#0f8f68;border-color:#16b07f;color:#fff}
.h3res .grid button.on{background:#123d31;border-color:#18b07f;color:#7ff0c4}
.h3res .grid small{display:block;font-weight:400;font-size:9px;opacity:.75;margin-top:1px;letter-spacing:.03em}
.h3res .lab{font-size:9px;color:#999;letter-spacing:.06em;text-transform:uppercase;margin-bottom:3px}
.h3res .row{display:flex;flex-wrap:wrap;gap:8px;align-items:flex-end}.h3res .swap{padding:4px 7px;font-size:13px}.h3res .row>div{min-width:0}
.h3res .stepper{display:flex;align-items:center;background:#262626;border:1px solid #3c3c3c;border-radius:5px;flex:1}
.h3res .stepper button{border:none;background:none;font-size:14px;padding:3px 9px}
.h3res .stepper input{flex:1;min-width:0;width:40px;background:none;border:none;color:#3fe0a6;text-align:center;font:600 13px sans-serif}
.h3res .snaps{display:flex;gap:3px}.h3res .snaps button{padding:5px 4px;min-width:22px;flex:1}
.h3res .pair{display:flex;gap:6px;align-items:center}.h3res .pair input{flex:1;min-width:0;background:#262626;border:1px solid #3c3c3c;border-radius:5px;color:#fff;padding:5px;font:600 12px sans-serif;text-align:center}
.h3res .prev{background:#202020;border:1px solid #333;border-radius:6px;padding:10px 6px 8px;display:flex;flex-direction:column;align-items:center;gap:6px}
.h3res .box{border:2px solid #18b07f;background:rgba(24,176,127,.12);border-radius:2px}
.h3res .dim{color:#3fe0a6;font:700 13px sans-serif}.h3res .sub{color:#8a9;font-size:10px}.h3res .plan{color:#ffcc66;font-size:10px}
`;
function injectCss() { if (!document.getElementById("h3res-css")) { const s = document.createElement("style"); s.id = "h3res-css"; s.textContent = CSS; document.head.append(s); } }
function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "style") Object.assign(e.style, v);
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...kids.flat().filter((x) => x != null && x !== false));
  return e;
}

// h3md_director: max(32, int(round(v / 32.0)) * 32) - Python rounds halves to the even number
function r32(v) { const x = v / 32, f = Math.floor(x), d = x - f; const n = d > 0.5 || (d === 0.5 && f % 2) ? f + 1 : f; return Math.max(32, n * 32); }
function feedsPanel(node) {
  const g = app.graph;
  return (node.outputs || []).some((o) => (o.links || []).some((id) => {
    const link = g?.links?.[id] ?? g?.links?.get?.(id);
    return link && g.getNodeById(link.target_id)?.type === "H3MDControlPanel";
  }));
}

class ResolutionUI {
  constructor(node) {
    this.node = node;
    this.w = node.widgets?.find((x) => x.name === "state");
    if (this.w) { this.w.hidden = true; this.w.computeSize = () => [0, -4]; }
    // the DOM widget's root is stretched to the widget area by ComfyUI, so it can never tell the content's height:
    // the panel is an inner box with its natural height, watched by a ResizeObserver (same fix as the Control Panel).
    // The node then follows the content: taller / shorter when the width changes or another tab is opened.
    this.root = el("div", { style: { width: "100%", boxSizing: "border-box" } });
    this.inner = el("div", { class: "h3res" });
    this.root.append(this.inner);
    for (const ev of ["pointerdown", "wheel"]) this.root.addEventListener(ev, (e) => e.stopPropagation(), { passive: true });
    this.widget = node.addDOMWidget("h3md_resolution_ui", "h3md_resolution_ui", this.root, {
      serialize: false, getValue: () => undefined, setValue: () => {},
      getMinHeight: () => this.minH || 420, getMaxHeight: () => this.minH || 420,
    });
    if (typeof ResizeObserver !== "undefined") new ResizeObserver(() => this.fit()).observe(this.inner);
    onLocaleChange(() => this.render());
    this.render();
  }
  get state() {
    let s = {};
    try { s = JSON.parse(this.w?.value || "{}"); } catch { /* broken -> defaults */ }
    return { ...DEFAULT, ...s };
  }
  set(patch, byHand = true) {
    const s = { ...this.state, ...patch };
    if (byHand) s.from_plan = false;          // a change by hand wins over the imported size
    if (this.w) { this.w.value = JSON.stringify(s); this.w.callback?.(this.w.value); }
    this.node.setDirtyCanvas?.(true, true);
    this.render();
  }
  fit() {
    if (this.fitQueued) return;
    this.fitQueued = true;
    requestAnimationFrame(() => {
      this.fitQueued = false;
      const h = this.inner.offsetHeight;
      if (!h) return;                      // hidden right now: the ResizeObserver calls again when it is shown
      const need = Math.ceil(h) + 6;
      const changed = need !== this.minH;
      this.minH = need;
      const size = this.node.computeSize?.();
      if (size && this.node.setSize && (changed || Math.abs((this.node.size?.[1] || 0) - size[1]) > 1)) {
        this.node.setSize([this.node.size[0], size[1]]);
      }
      this.node.setDirtyCanvas?.(true, true);
    });
  }
  ratioButton(r, en, zh, s) {
    return el("button", { class: s.mode === "preset" && s.ratio === r ? "on" : null, onclick: () => this.set({ mode: "preset", ratio: r }) },
      r, el("small", {}, L(en, zh)));
  }
  slot(i, s) {
    const r = s.slots?.[i] || DEFAULT.slots[i];
    const b = el("button", { class: s.mode === "preset" && s.ratio === r ? "on" : null,
      title: L("double-click to set your own ratio (e.g. 5:4)", "双击设成你自己的比例（例如 5:4）"),
      onclick: () => this.set({ mode: "preset", ratio: r }),
      ondblclick: (e) => {
        e.stopPropagation();
        const inp = el("input", { value: r, style: { width: "100%", background: "#111", color: "#fff", border: "1px solid #16b07f", borderRadius: "4px", textAlign: "center", font: "600 11px sans-serif" } });
        const done = () => {
          const v = inp.value.trim().replace(/[x×/]/i, ":");
          if (/^\d+(\.\d+)?:\d+(\.\d+)?$/.test(v)) { const slots = [...(this.state.slots || DEFAULT.slots)]; slots[i] = v; this.set({ slots, mode: "preset", ratio: v }); }
          else this.render();
        };
        inp.addEventListener("keydown", (ev) => { ev.stopPropagation(); if (ev.key === "Enter") inp.blur(); if (ev.key === "Escape") this.render(); });
        inp.addEventListener("blur", done);
        b.replaceWith(inp); inp.focus(); inp.select();
      } }, r);
    return b;
  }
  sizeRow(s) {
    const sm = ["min", "max", "mp"].includes(s.size_mode) ? s.size_mode : "mp";
    const key = valKey(s.mode, sm), snap = snapOf(s);
    const v = valOf(s, sm);
    if (sm !== "mp") return this.sizeRowPx(s, sm, key, snap, v);
    // megapixels: steps of 0.1, 0.1 - 67.1 (8192 x 8192), one decimal - as the original
    const clampMp = (x) => Math.max(0.1, Math.min(67.1, Number(x.toFixed(1))));
    const inp = el("input", { value: String(clampMp(v)), onkeydown: (e) => { e.stopPropagation(); if (e.key === "Enter") e.target.blur(); },
      oninput: (e) => { const x = calc(e.target.value); if (x > 0) this.livePreview({ [key]: x }); },
      onchange: (e) => { const x = calc(e.target.value); if (x > 0) this.set({ [key]: clampMp(x) }); else this.render(); } });
    const step = 0.1;
    const bump = (d) => this.set({ [key]: clampMp(v + d) });
    const label = sm === "mp" ? L("target area (MP)", "画面大小（百万像素）") : sm === "min" ? L("short side (px)", "短边（像素）") : L("long side (px)", "长边（像素）");
    return [
      el("div", { class: "sm" }, ...[["min", L("MIN", "短边")], ["max", L("MAX", "长边")], ["mp", L("MEGAPIXELS", "像素量")]]
        .map(([k, t]) => el("button", { class: sm === k ? "on" : null, onclick: () => this.set({ size_mode: k }) }, t))),
      el("div", { class: "row" },
        el("div", { style: { flex: "1 1 110px" } }, el("div", { class: "lab" }, label),
          el("div", { class: "stepper" }, el("button", { onclick: () => bump(-step) }, "−"), inp, el("button", { onclick: () => bump(step) }, "+"))),
        this.snapEl(s)),
    ];
  }
  // short / long side in pixels: a stepper that moves by the snap and always shows a snapped number
  sizeRowPx(s, sm, key, snap, v) {
    const label = sm === "min" ? L("short side (px)", "短边（像素）") : L("long side (px)", "长边（像素）");
    return [
      el("div", { class: "sm" }, ...[["min", L("MIN", "短边")], ["max", L("MAX", "长边")], ["mp", L("MEGAPIXELS", "像素量")]]
        .map(([k, t]) => el("button", { class: sm === k ? "on" : null, onclick: () => this.set({ size_mode: k }) }, t))),
      el("div", { class: "row" },
        el("div", { style: { flex: "1 1 110px" } }, el("div", { class: "lab" }, label), this.pxStepper(key, v, snap)),
        this.snapEl(s)),
    ];
  }
  // like the original's spinner: step = the snap, the result is rounded to the snap, 64 - 8192
  pxStepper(key, v, snap) {
    const step = Math.max(1, snap);
    const fix = (x) => Math.max(64, Math.min(8192, Math.round(x / step) * step));
    const cur = fix(v);
    const inp = el("input", { value: String(cur), onkeydown: (e) => { e.stopPropagation(); if (e.key === "Enter") e.target.blur(); },
      oninput: (e) => { const x = calc(e.target.value); if (x > 0) this.livePreview({ [key]: x }); },
      onchange: (e) => { const x = calc(e.target.value); if (x > 0) this.set({ [key]: fix(x) }); else this.render(); } });
    const bump = (d) => this.set({ [key]: fix(cur + d) });
    return el("div", { class: "stepper", title: L(`steps of ${step} px (the snap)`, `每次 ${step} 像素（对齐倍数）`) },
      el("button", { onclick: () => bump(-step) }, "−"), inp, el("button", { onclick: () => bump(step) }, "+"));
  }
  snapEl(s) {
    const cur = snapOf(s);
    return el("div", { style: { flex: "1 1 150px" } }, el("div", { class: "lab" }, L("snap", "对齐倍数")),
      el("div", { class: "snaps" }, ...SNAPS.map((n) => el("button", { class: cur === n ? "on" : null,
        title: n === 1 ? L("no rounding", "不对齐") : L(`width and height are multiples of ${n}`, `宽高取 ${n} 的倍数`),
        onclick: () => this.setSnap(n) }, n === 1 ? L("OFF", "关") : String(n)))));
  }
  // a new snap also snaps the stored pixel sizes, so the boxes show what comes out
  setSnap(n) {
    const s = this.state, p = { ["snap_" + s.mode]: n };
    const keys = s.mode === "dims" ? ["dims_w", "dims_h"] : [valKey(s.mode, "min"), valKey(s.mode, "max")];
    for (const k of keys) {
      const v = num(s[k] ?? s[k.replace("ratio_", "")], DEFAULT[k.replace("ratio_", "")] ?? 1024);
      p[k] = Math.max(64, Math.min(8192, Math.round(v / Math.max(1, n)) * Math.max(1, n)));
    }
    this.set(p);
  }
  // while typing: only the preview follows (the value is stored when the box is left / Enter)
  livePreview(patch) {
    if (!this.prevEl) return;
    const nu = this.preview({ ...this.state, ...patch });
    this.prevEl.replaceWith(nu);
    this.prevEl = nu;
  }
  pair(a, b, keyA, keyB, sep) {
    const mk = (k, v) => el("input", { value: String(v), onkeydown: (e) => e.stopPropagation(),
      onchange: (e) => { const x = Number(e.target.value); if (x > 0) this.set({ [k]: x }); else this.render(); } });
    return el("div", { class: "pair" }, mk(keyA, a), el("span", {}, sep), mk(keyB, b));
  }
  preview(s) {
    const [w, h] = computeSize(s);
    const box = 110, k = box / Math.max(w, h);
    const node = this.node;
    // the ratio as people say it: exact when small (4:3), else the nearest common one (1920x1088 = 30:17 -> ~16:9)
    const r = w / h, g = (a, b) => (b ? g(b, a % b) : a), d = g(w, h);
    const COMMON = ["1:1", "5:4", "4:3", "3:2", "16:10", "16:9", "2:1", "21:9", "4:5", "3:4", "2:3", "10:16", "9:16", "1:2", "9:21"];
    const near = COMMON.map((t) => { const [a, b] = t.split(":").map(Number); return [t, Math.abs(Math.log(r / (a / b)))]; })
      .sort((x, y) => x[1] - y[1])[0];
    const exact = w / d <= 21 && h / d <= 21 ? `${w / d}:${h / d}` : near[1] < 0.02 ? `≈${near[0]}` : `≈${(r >= 1 ? r : 1 / r).toFixed(2)}:1`;
    return el("div", { class: "prev" },
      el("div", { class: "box", style: { width: `${Math.max(8, Math.round(w * k))}px`, height: `${Math.max(8, Math.round(h * k))}px` } }),
      el("div", { class: "dim" }, `${w} × ${h}`),
      el("div", { class: "sub" }, `${exact} · ${(w * h / 1e6).toFixed(1)} MP`),
      // 0.6.7 (user 23:02): MiniMax H3 needs multiples of 32 - the Director rounds every size to 32, so with
      // off / 8 / 16 the size that runs is not the one shown here: say so
      feedsPanel(node) && (w % 32 || h % 32) ? el("div", { class: "plan" },   // r32 = the Director's round() (Python: halves to even)
        L(`H3MD rounds to multiples of 32: runs at ${r32(w)} × ${r32(h)}`,
          `H3MD 会取 32 的倍数：实际按 ${r32(w)} × ${r32(h)} 跑`)) : null,
      s.from_plan ? el("div", { class: "plan", title: L("set by Import plan; change anything here to use your own size", "由导入的计划包设定；在这里改任何一项就按你改的") },
        L("from the imported plan", "来自导入的计划包")) : null);
  }
  render() {
    injectCss();
    const s = this.state;
    const tab = (m, en, zh) => el("button", { class: s.mode === m ? "on" : null, onclick: () => this.set({ mode: m }) }, L(en, zh));
    const body = [];
    if (s.mode === "preset") {
      body.push(el("div", { class: "grid" }, ...PRESETS.map(([r, en, zh]) => this.ratioButton(r, en, zh, s))));
      body.push(el("div", { class: "slots" }, this.slot(0, s), this.slot(1, s), this.slot(2, s)));
      body.push(...this.sizeRow(s));
    } else if (s.mode === "ratio") {
      body.push(el("div", {}, el("div", { class: "lab" }, L("ratio (width : height)", "比例（宽 : 高）")), this.pair(s.ratio_w, s.ratio_h, "ratio_w", "ratio_h", ":")));
      body.push(...this.sizeRow(s));
    } else {
      const sn = snapOf(s);
      body.push(el("div", { class: "row" },
        el("div", { style: { flex: "1 1 100px" } }, el("div", { class: "lab" }, L("width (px)", "宽（像素）")), this.pxStepper("dims_w", num(s.dims_w, 1920), sn)),
        el("button", { class: "swap", title: L("swap width and height", "宽高互换"), onclick: () => this.set({ dims_w: s.dims_h, dims_h: s.dims_w }) }, "⇄"),
        el("div", { style: { flex: "1 1 100px" } }, el("div", { class: "lab" }, L("height (px)", "高（像素）")), this.pxStepper("dims_h", num(s.dims_h, 1088), sn))));
      body.push(el("div", { class: "row" }, el("div", { style: { flex: "1" } }), this.snapEl(s)));
    }
    this.inner.replaceChildren(
      el("div", { class: "tabs" }, tab("preset", "PRESETS", "预设"), tab("ratio", "CUSTOM RATIO", "自定比例"), tab("dims", "CUSTOM DIMS", "自定尺寸")),
      ...body, (this.prevEl = this.preview(s)));
    this.fit();
  }
  fromPlan(w, h) {
    const s = this.state;
    let snap = snapOf(s, "dims");
    if (w % snap || h % snap) snap = [64, 32, 16, 8, 1].find((n) => !(w % n) && !(h % n));
    const [cw, ch] = computeSize(s);
    if (s.mode === "dims" && cw === w && ch === h && snapOf(s) === snap) return false;
    this.set({ mode: "dims", dims_w: w, dims_h: h, snap_dims: snap, from_plan: true }, false);
    return true;
  }
}

/** Import plan: every H3MD Resolution node that feeds an H3MD Control Panel takes the plan's size. -> count */
export function setResolutionFromPlan(w, h) {
  w = Math.round(Number(w) || 0); h = Math.round(Number(h) || 0);
  if (w < 64 || h < 64) return 0;
  const g = app.graph;
  let n = 0;
  for (const node of g?._nodes || []) {
    if (node.type !== RES_NODE || node.mode === 2 || node.mode === 4 || !node.__h3res) continue;
    if (feedsPanel(node) && node.__h3res.fromPlan(w, h)) n++;
  }
  return n;
}

app.registerExtension({
  name: "H3MD.Resolution",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name !== RES_NODE) return;
    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const r = created?.apply(this, arguments);
      try { this.__h3res = new ResolutionUI(this); } catch (e) { console.error("[H3MD] resolution node failed", e); }
      if (!this.size || this.size[0] < 280) this.setSize?.([300, this.size?.[1] || 460]);
      return r;
    };
    // 0.6.7 (user 22:59): the node can be resized (the original is fixed): never narrower than its buttons need;
    // narrower than one row -> the snap buttons wrap under the size box instead of running out of the node
    const MIN_W = 270;
    const resize = nodeType.prototype.onResize;
    nodeType.prototype.onResize = function (size) {
      if (size && size[0] < MIN_W) size[0] = MIN_W;
      return resize?.apply(this, arguments);
    };
    const conn = nodeType.prototype.onConnectionsChange;
    nodeType.prototype.onConnectionsChange = function () {
      const r = conn?.apply(this, arguments);
      try { this.__h3res?.render(); } catch { /* ignore */ }   // the 32-note depends on what the outputs feed
      return r;
    };
    const configure = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function () {
      const r = configure?.apply(this, arguments);
      try { this.__h3res?.render(); } catch { /* ignore */ }   // a loaded workflow: draw its saved settings
      return r;
    };
  },
});
