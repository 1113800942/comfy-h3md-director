// H3MD 0.6.91 - choosing a LoRA when ComfyUI's LoRA list is empty (cloud platforms).
// RunningHub does not list its LoRA files to ComfyUI (models/loras comes back empty), so the Control Panel and
// Advance dropdowns had nothing to offer.  RunningHub's own front end opens its model library for a LoRA widget
// through window.parent.handleOpenResourceModal("choice", "LORA") and hands the picked file name to
// window.currentPickCKPTNode.onLoRASelect(versionId, name) - the same calls are used here, so a click opens the
// RunningHub LoRA library and the picked name goes into the row.  Elsewhere (another platform with an empty list)
// the file name is typed in (what RunningHub's staff patched into 0.6.9).  Local ComfyUI keeps its dropdown.
import { L } from "./h3md_i18n.js";

/** RunningHub's model-library window, or null (not on RunningHub / not reachable). */
function rhShell() {
  try {
    const shell = window.parent;
    if (shell && shell !== window && typeof shell.handleOpenResourceModal === "function") return shell;
  } catch { /* another origin: not RunningHub's shell */ }
  return null;
}

export const hasModelLibrary = () => rhShell() !== null;

/** Ask for one LoRA: RunningHub's library when there is one, else a typed file name.  Resolves to the file name, or
 *  null when nothing was chosen (the library window gives no signal when it is closed without a pick, so that
 *  promise just stays open - nothing waits on it). */
export function pickLora(current = "") {
  const shell = rhShell();
  if (shell) {
    return new Promise((resolve) => {
      const target = {
        onLoRASelect: (_versionId, name) => resolve(String(name || "").trim() || null),
        onCKPTSelect: () => resolve(null),
      };
      window.currentPickCKPTNode = target;
      try {
        shell.handleOpenResourceModal("choice", "LORA");
      } catch (e) {
        console.warn("[H3MD] model library did not open", e);
        resolve(typed(current));
      }
    });
  }
  return Promise.resolve(typed(current));
}

function typed(current) {
  const v = window.prompt(L("LoRA file name (as it is on this server, e.g. name.safetensors)",
    "LoRA 文件名（照这台服务器上的写，例如 name.safetensors）"), current || "");
  const name = String(v || "").trim();
  return name || null;
}

/** Button that shows a LoRA name and opens the picker on click (used instead of an empty dropdown). */
export function pickButton(el, name, onPicked, opts = {}) {
  const tip = hasModelLibrary() ? L("click to choose from the LoRA library", "点一下，从 LoRA 库里选")
    : L("click to type the LoRA file name", "点一下，输入 LoRA 文件名");
  return el("button", {
    class: opts.class || "h3md-lora-pick",
    title: (name ? name + "\n" : "") + tip,
    style: Object.assign({ textAlign: "left", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
      cursor: "pointer" }, opts.style || {}),
    onclick: async (e) => {
      e?.preventDefault?.();
      const picked = await pickLora(name);
      if (picked && picked !== name) onPicked(picked);
    },
  }, name || opts.empty || L("choose…", "选择…"));
}
