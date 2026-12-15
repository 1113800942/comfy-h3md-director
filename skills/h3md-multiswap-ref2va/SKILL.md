---
name: h3md-multiswap-ref2va
description: "Write a no-keyframe Ref2VA multi-person swap for the H3MD Director: reference pictures plus the source video, no Remake, no keyframes, no character-swap LoRA. Ships with the Director (0.7.1+); the Director's multi-person swap method."
---

# H3MD multi-person swap (Ref2VA, no keyframes)

中文版：[SKILL.zh-CN.md](SKILL.zh-CN.md)

**Formal since H3MD 0.7.1 (2026-12-14).** Multi-person swap in the Director uses this skill; the Director prompt skill only points here. The keyframe route (section 12d, `skills/h3md-keyframe`) stays in the package, commented out, and is no longer used for this job.

Read this only for that swap. It does not change the Director skill's section 10c.

## Three filters, in order

Use them one at a time. Do not blend them. Finish and check a layer before the next. A later layer may only add. It may not delete or rewrite an earlier layer.

1. Official six-section. For each reference person, write what that picture actually shows: hair color checked on the picture, and the facial features and clothes that are visible. Put that in the definition, the retention line, and the first clear appearance. After that, `<Subject N>` only. The video owns motion, camera, and timing. `fully_preserved` keeps only features written in the definition. Ethnicity is not a required field. Section 10c's "do not describe the person" does not apply here.
2. Director, for this measurement: length 5+17n and no longer than 243 frames, so autosplit does not turn the shot into 39-frame continuations. `useDuration` = frames/24. Audio locked on that cut (`trimStart` 0, `useSoundtrack` false, no `<Audio>` tag). Window mode off, no interpolation, no face refine. Sampler held from the passing runs: `er_sde`, beta, 12 steps, extra_steps 0, transition_step 8, LoRA `minimax_h3_ref2v_turbo_8step_v1.0_768p` at 1.0 on both passes, Motion Repair V2 at 0.5, `ref_image_size` match, seed 864976375178418. This layer does not rewrite layer 1. A different seed or sampler is a new test.
3. Swap. The source person is only a pointer: the biggest visible difference, plus at most one or two more if that is what separates them. Do not write that source person's face. Stop once the pointer separates them.

   Every person visible at frame 0 is named by `<Subject N>` in the first sentence of `detailed_description`. No collective phrase ("the others", "everyone else") anywhere in the prompt text: a body that is not named keeps the source person. This is the swap-specific form of layer 1's rule that every person on screen is defined. Tested on one clip with the same seed: a person covered only by a collective phrase got the new clothes but kept the source face and hair; naming that person in this sentence, with nothing else changed, fixed it. A segment prompt starts from the last passing prompt, read from its output video, and changes only what the cut needs.
   Check: `node tools/check-prompt.mjs --prompt <file> --base <last passing .mp4>`. It must pass before the plan is exported; on FAIL, rewrite and rerun. The prompt file starts with `# frame0: Subject …`, checked against the frame-0 image. The script checks text only: it does not know whether the right person is named.

"Do not write the face" is layer 3 and applies only to the source person. The reference picture's face is layer 1.

The stack lowers how often the known mistakes happen. It is not a guarantee. A seed can still be a bad fit, and a finished frame can still show a leftover. If one person stays the original, the swap fails, at any length.

## Length

Several 5+17n segments, each at most 243 frames, each with its own prompt. Hard join (`overlapIn` 0). Not one 719-frame or 736-frame shot.

A continuous shot may be cut in the middle, the way the author's pack does: the next segment repeats 1–4 source frames, and those frames are deleted on assembly. The seam is then checked on the picture, person by person, on the last frame before and the first frame after. In a 30 s test, sampled frames on both sides of the cut were compared person by person and matched (by eye only); the assembled seam has not been checked separately.

A prompt that has not been run is a candidate, not a rule.

## Not a rule yet

Do not write these as rules: reference-sheet faces colliding; distance, blur, or "medium shot" as the reason a head stayed; adding differences for look-alike source people and naming who stands where at a handover. That 8s pass changed both at once and was not split.
