// 0.6.7 language rule: every H3MD text on screen is in ONE language.  English is the base; Chinese is shown when
// ComfyUI's language setting (Comfy.Locale) is Chinese.  Use L("English", "中文") for each text - never both in one.
import { app } from "../../scripts/app.js";

export function locale() {
  let l = "";
  try { l = app.extensionManager?.setting?.get?.("Comfy.Locale") || app.ui?.settings?.getSettingValue?.("Comfy.Locale") || ""; } catch { /* ignore */ }
  if (!l) { try { l = localStorage.getItem("Comfy.Settings.Comfy.Locale") || ""; } catch { /* ignore */ } }
  if (!l) l = navigator.language || "en";
  return String(l).replace(/"/g, "").toLowerCase().startsWith("zh") ? "zh" : "en";
}

export const isZh = () => locale() === "zh";

/** the text in the current language */
export function L(en, zh) { return isZh() ? zh : en; }

const listeners = new Set();
let last = null;
/** fn() is called after the ComfyUI language changes (checked every 1.5 s) */
export function onLocaleChange(fn) {
  listeners.add(fn);
  if (last === null) {
    last = locale();
    setInterval(() => {
      const now = locale();
      if (now !== last) { last = now; for (const f of listeners) { try { f(now); } catch (e) { console.warn("[H3MD] locale", e); } } }
    }, 1500);
  }
  return () => listeners.delete(fn);
}
