---
name: h3md-multiswap-ref2va
description: "Write a no-keyframe Ref2VA multi-person swap for the H3MD Director: reference pictures plus the source video, no Remake, no keyframes, no character-swap LoRA. Ships with the Director (0.7.1+); the Director's multi-person swap method."
---

# H3MD multi-person swap (Ref2VA, no keyframes)

中文版：[SKILL.zh-CN.md](SKILL.zh-CN.md)

**Formal since H3MD 0.7.1 (2026-12-14).** Multi-person swap in the Director uses this skill; the Director prompt skill only points here. The keyframe route (section 12d, `skills/h3md-keyframe`) stays in the package, commented out, and is no longer used for this job.

Read this only for that swap. It does not change the Director skill's section 10c.

## Settle these with the user first

Before writing the plan, ask for whatever the user has not said yet:

- **Who replaces whom.** If the user names the pairs, use exactly those. If the user says it does not matter, choose the pairs yourself and show them. Either way a pair is locked once made: the same dancer is the same `<Subject N>` from the first appearance to the last frame, also after crossing, being hidden, leaving and coming back, and after a real cut.
- **What the reference picture does not show but the video will.** With a half-length picture ask about the lower body: trousers or skirt, color, shoes and socks. Ask about the back if it is seen. If it is left open, the new person can keep the source person's clothes there. Write the answer into that person's definition next to what the picture shows. Do not invent it.

## Three filters, in order

Use them one at a time. Do not blend them. Finish and check a layer before the next. A later layer may only add. It may not delete or rewrite an earlier layer.

1. Official six-section. For each reference person, write what that picture actually shows: hair color checked on the picture, and the facial features and clothes that are visible. Put that in the definition, the retention line, and the first clear appearance. After that, `<Subject N>` only. The video owns motion, camera, and timing. `fully_preserved` keeps only features written in the definition. Ethnicity is not a required field. Section 10c's "do not describe the person" does not apply here.
2. Director. Window mode on (Seamless long video, plan `"windowMode": true`). Length 5+17n. `useDuration` = frames/24. Audio locked on that cut (`trimStart` 0, `useSoundtrack` false, no `<Audio>` tag). All reference pictures on the segment. No interpolation, no face refine. How to cut and how to mark who is on screen: see "Length" and "Who is on screen" below. This layer does not rewrite layer 1.

   Sampling is the usual H3MD setup: `euler`, simple, 8 steps, H3MD Sigma Refiner `extra_steps` 1 (0.7 to 0, cosine), `transition_step` 6 (6 low-res + 3 high-res), speed LoRA `minimax_h3_fl2v_turbo_4step_v1.2_768p`, `ref_image_size` match. LoRAs: in the Control Panel click High motion first, then switch off every LoRA row, low-res and high-res. Only the two speed LoRAs in the model subgraph stay, both at 1.0 (High motion sets this; Balanced would set the high-res one to 0.5). Do not leave the Balanced style's own rows on: same clip, prompt and seed with Balanced as it is (Combat, VBVR, Enhancer, Realism, LMS on, high-res speed LoRA 0.5) kept the identities, but positions and gestures left the source and one person had a trace of the source beard. Which of those rows does it was not split.
3. Swap. The source person is only a pointer: the biggest visible difference, plus at most one or two more if that is what separates them. Do not write that source person's face. Stop once the pointer separates them.

   Every person visible at frame 0 is named by `<Subject N>` in the `[0s stage]` sentence (in a prompt without stage marks: in the first sentence of `detailed_description`). No collective phrase ("the others", "everyone else") anywhere in the prompt text: a body that is not named keeps the source person. This is the swap-specific form of layer 1's rule that every person on screen is defined. Tested on one clip with the same seed: a person covered only by a collective phrase got the new clothes but kept the source face and hair; naming that person in this sentence, with nothing else changed, fixed it. Later entrances: "Who is on screen" below. A segment prompt starts from the last passing prompt, read from its output video, and changes only what the cut needs.
   Check: `node tools/check-prompt.mjs --prompt <file> --base <last passing .mp4>`. It must pass before the plan is exported; on FAIL, rewrite and rerun. The prompt file starts with `# frame0: Subject …`, checked against the frame-0 image. Then run the block check on the finished plan: `python tools/check_blocks.py <PLAN_...zip>` (outside the Director's folder add `--pack <ComfyUI-H3MD-Director folder>`). It cuts the plan every way the Director can and fails if a block does not say who is on screen and what they look like. Both must pass. Both read text only: they do not know whether the right person is named at the right time.

"Do not write the face" is layer 3 and applies only to the source person. The reference picture's face is layer 1.

The stack lowers how often the known mistakes happen. It is not a guarantee. A seed can still be a bad fit, and a finished frame can still show a leftover. If one person stays the original, the swap fails, at any length.

## Length

One continuous source shot = one segment, however long. Do not cut it by hand and do not cut it because someone walks in or out: the Director cuts it into overlapping windows itself, and the joins come out smooth. A real cut in the source = a new segment (`overlapIn` 0) with its own prompt.

Not any more: hand-cut segments of at most 243 frames, hard-joined with a few repeated frames. In a 30 s test that way all three joins jumped, although the source was continuous there.

## Who is on screen

The Director cuts a long shot into blocks (windows, or automatic parts whose length depends on the graphics card), and each block is encoded with its own text only. A person who is not named and described in a block can turn back into the source person there. So mark in `detailed_description` who is on screen from when:

- `[0s stage] <Subject 2> is on screen left, with <Subject 4> at the right edge and <Subject 3> in the center background.` Seconds count from the start of the segment.
- A stage sentence names every person visible from that moment, each with a place. It holds until the next stage mark. Write a new one whenever somebody enters, leaves or comes back, also if only a head or a hand is visible.
- Do not repeat looks in it. The Director adds each person's looks from the definitions at the start of every block, and again when somebody comes in or returns.
- Single actions get a plain mark: `[6.5s] <Subject 2> points at <Subject 4>.`
- Read the times off the source frames, one frame in every 6, not from memory.
- A shot in which nobody moves still needs `[0s stage]`; that is enough for every block.

Passed on one clip (15.8 s, five people, one seed, 768x1344) with three sampling setups (12 steps er_sde; 6+3 euler with the ref2v speed LoRA; the setup above with Motion Repair V2 at 0.5 also on): at 24 checked times every visible person was the right one and no join jumped. Other clips, seeds and sizes have not been run.

A prompt that has not been run is a candidate, not a rule.

## Not a rule yet

Do not write these as rules: reference-sheet faces colliding; distance, blur, or "medium shot" as the reason a head stayed; adding differences for look-alike source people. Stage marks and the Director giving each high-res window its own text came in together; which of the two did more was not split.
