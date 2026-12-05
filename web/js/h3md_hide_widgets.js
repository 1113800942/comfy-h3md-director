// H3MD - pure helper (no ComfyUI imports) for h3md_hide_widgets_ext.js; also used by the node tests.
// 2026-10-18: the Loop's `delete_cache` widget is hidden, NOT removed: it stays in node.widgets and keeps its
// serialize flag, so widgets_values keeps the same length/positions and old workflows load unchanged. The backend
// ignores it (the Loop never deletes its cache before the video is saved; H3MD Save Video Interp does).

// 0.6.94: rho / w_min / w_max are hidden the same way. They set the pixel-route blend of the old bundled engine, which
// H3MD's workflows never switched on (rho 0); H3MD's own engine has no such blend and the backend ignores them.
export const NO_EFFECT_SAMPLER_WIDGETS = ["rho", "w_min", "w_max"];
export const LOOP_HIDDEN = ["delete_cache", ...NO_EFFECT_SAMPLER_WIDGETS];

export const HIDDEN_WIDGETS = {
  H3MDLoopSampler: LOOP_HIDDEN,    // legacy node
  H3MDLoopSampler2: LOOP_HIDDEN,   // "H3MD Loop Sampler" main node
  H3MDSampler: NO_EFFECT_SAMPLER_WIDGETS,
  H3MDDepthControl: ["sam3_enabled"],   // 2026-10-27 sam3box: ignored by the backend; the per-video SAM3 box in the Director decides
  H3MDMotionControl: ["sam3_enabled"],  // 2026-11-04 pose-exp: same as H3MD Depth Control
  // H3MDLoopOptions: handled by h3md_options_view.js since 2026-10-27 (basic / advanced view, recommended values)
};

// hides the named widgets of `node` in place; returns the names that were hidden
export function hideWidgets(node, names) {
  const done = [];
  for (const w of node?.widgets ?? []) {
    if (!w || !names.includes(w.name)) continue;
    w.hidden = true;  // the ComfyUI frontend's own visibility flag (core extensions hide widgets the same way)
    done.push(w.name);
  }
  return done;
}
