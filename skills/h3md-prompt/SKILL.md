---
name: h3md-prompt
description: "Write shot prompts for the H3MD Director ComfyUI nodes (H3MD Director / Director + RefMod / H3MD Loop Sampler): official MiniMax H3 prompt format plus H3MD rules - 5+17n lengths, 22/39-frame overlaps, autosplit, RefMod, depth/SAM3 motion copy, locked audio, long-video stability. For plain MiniMax H3 without H3MD, use the official h3-prompt-writing skill instead."
---

# H3MD shot prompts

中文版：[SKILL.zh-CN.md](SKILL.zh-CN.md)

## Scope
- **Use this skill only for H3MD**: prompts that go into the shots of H3MD Director (or Director + RefMod) and run
  through the H3MD Loop Sampler.
- **Plain H3** (official API, MiniMax Hub, ComfyUI's built-in H3 nodes, single clips): use the official
  [`h3-prompt-writing`](https://github.com/MiniMax-AI/MiniMax-H3) skill instead
  (`npx skills add https://github.com/MiniMax-AI/MiniMax-H3 --skill h3-prompt-writing`). Do not carry the H3MD-only
  rules below (automatic Continuity sentence, autosplit, RefMod, depth/SAM3, tag numbering, globalPrompt) over to
  plain H3.
- Not sure which one? Ask first: "Is this for H3MD or plain H3?"

Every shot in H3MD Director is one independent H3 generation (a long shot is split automatically into continued
segments, see section 2). So every shot prompt is a complete, valid official H3 prompt (same format as
`h3-prompt-writing`), plus H3MD's own timeline, tag and seam rules. Install `h3-prompt-writing` alongside this skill:
it has the full format details; below are the essentials.

## 0. Check before writing
- Total length and number of shots follow the scene; do not split evenly.
- What each shot has attached: pictures (up to 9), videos (up to 3), audio (up to 3), RefMods; which video has depth on,
  which audio is locked.
- **Look at every reference photo first**: plain / grey studio background? what expression? is a floor visible? The
  model copies all of these (section 9).
- For every seam: hard cut (overlapIn 0) or continuation (22 or 39 frames).
- **Don't make life hard**: the simpler the set, the steadier the video. No mirrors, glass reflections, wooden floors,
  tiles, stripes, grids or water reflections - textures like these come out different in every segment. Describe one
  solid, untextured floor (e.g. "seamless polished cream marble in one solid color").

## 1. Choose the format (official spec)
### Any reference media → full-reference format, six fields in this order
```
subject_definitions:
summary:
retention_analysis:
detailed_description:
overall_soundscape:
non_diegetic_music:
```
- `subject_definitions`: one line per tracked item; definitions and traits only, no timing, no camera. A picture that
  only defines a person, outfit or location goes inside `<Subject N>` ("`<Subject 1>` is the woman in `<Picture 1>` ..."),
  not on its own line. `<Picture N>` gets its own line only as a first frame, keyframe, last frame or composition
  anchor. `<Video N>` means the source of the whole structure (motion, camera, cutting, edit); people or objects reused
  from it are still `<Subject N>`. Voice reference: "`<Audio 1>` is the voice-timbre reference for `<Subject 1>` (S1)."
- `summary`: one short English paragraph starting with the task type, combinable with ` + `: `keyframe completion`,
  `reference generation`, `video editing`, `video continuation`, `audio reuse`, `audio reference`. No new tags here.
  A video that only gives motion or camera is `reference generation`, not `video continuation`.
- `retention_analysis`: one line per tag. Visual: `fully_preserved`, `partially_preserved`, `attribute_transfer`,
  `weak_reference`; audio: `fully_copy`, `partially_copy`, `reference`, `weak_reference`. Format:
  `<Subject 1> (appears in [Shot 1], [Shot 2]): fully_preserved - ...`. No (Sx) here.
- `detailed_description`: one or two sentences of style first, then `[Shot 1] ...`. For every shot: composition, the
  people's look and position, location and light, action and changes, camera (type, size, speed), the sound at that
  moment, and where each reference applies. Usually 350-500 English words.
- `overall_soundscape`: ambience and physical sounds for the whole clip. `non_diegetic_music`: score only the audience
  hears (instruments, tempo, dynamics), or `N/A`. Don't repeat dialogue or lyrics in these two.

### No reference media at all → base format (T2VA / I2VA / FL2VA / L2VA)
- Fields: `integrated_multimodal_description`, `overall_soundscape`, `non_diegetic_music`.
- I2VA starts with: `For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.`,
  a blank line, then the fields. FL2VA / L2VA use the alignment sentences from `h3-prompt-writing` (seconds with two
  decimals).

### General
- Body in English. Dialogue, lyrics and on-screen text stay in their language: `<d>[Mandarin] ...</d>`. Inaudible:
  `[unclear]`.
- Speakers keep stable labels (S1), (S2)... in order of first speech; a reference subject speaking is `<Subject N> (S1)`.
- Concrete visual and sound detail; no empty words like cinematic or beautiful.
- Few lighting adjectives (glowing, radiant, dramatic light, shimmering) and no "the light grows brighter": a long video
  amplifies them segment by segment. Write the light as a fixed state ("the lighting stays the same from start to end").

## 2. Timeline and length
- Lengths are **5+17n frames** at 24 fps (Director snaps them): 124 f ≈ 5.17 s, 226 f ≈ 9.42 s, 294 f ≈ 12.25 s,
  362 f ≈ 15.08 s, 396 f = 16.5 s, 719 f ≈ 29.96 s. Pick the nearest 5+17n for the scene.
- `[Shot 1]` has no time; later ones are `[Shot N] At MM:SS.mmm, ...`, in the shot's own time, never source timecode.
  The last one must be inside the shot length.
- A continued shot's length includes the overlap, which is trimmed in the final video, so **new content = length −
  overlapIn** (22 f ≈ 0.92 s, 39 f ≈ 1.63 s). Plan the total with the new content.
- With a reference video, the shot length follows it (trimStart to the end, rounded up to 5+17n, plus the overlap when
  continued). **The storyboard total must not exceed the reference video's frame count**: extra frames have no motion to
  follow (take the largest 5+17n that fits).
- Few shots; no choppy cutting.

### Autosplit (on by default)
- A shot over the VRAM token budget is split automatically into equal continued segments (each 5+17n, 39-frame
  overlaps), with cut points moved to quiet moments of the reference video. No manual splitting.
- **Every part gets the whole shot prompt** (continued parts get the Continuity sentence in front). So:
  - Long shot **with** a reference video (motion copy): the video gives the motion part by part; write the prompt as
    one continuous take in a steady state. Stable over 16 segments.
  - Long shot **without** a reference video: don't write events in order ("walks to the sea, then sits, finally looks
    back") or `[Shot 2] At 00:20` cuts - later parts would replay the start. Write **steady, loopable states** ("she
    walks slowly along the water's edge, the camera tracks beside her at walking pace"). Need a story order? Make
    several shots, each with its own prompt.
  - One continuous camera take per shot (`[Shot 1]` only), no sub-shots.

### Window mode (0.4.0 CCW: the Director's "Seamless long video" switch)
- Write the plan as usual: shots, continued shots (`overlapIn` 22/39) and hard cuts (`overlapIn` 0). With the switch on
  (plan `"windowMode": {"length": 243, "overlap": 22, "highLength": 175, "highOverlap": 22}`) H3MD joins continued
  shots into one timeline sampled in one run (no seams) and keeps hard cuts as clean cuts. A group runs up to about
  60 s (30 s with less than 40 GB RAM) and ends at the last hard cut that fits; a continuous take longer than that
  gets a note saying where to add a hard cut. (`"windowMode": true` means the same values.)
- Low-res windows are chained (接续窗口): each window continues from the one before it instead of being averaged with
  it, so big changes inside a take (a spin, a back view turning to the front, running past changing scenery) no longer
  dissolve where windows overlap (tested 11-08). Still give every big change a time, so only one window plays it.
- Switched off automatically in window mode: autosplit, depth / pose control (the video stays a normal reference video;
  also off in motion copy) and RefMods (identity comes from the reference pictures).
- Times before the actions (**required** in window mode for every shot without a reference video, long or short, after a
  hard cut or continued): give **every** action and sung line its time from the shot's start, in `detailed_description`, in the usual
  form `At 00:07.9 she sings: <d>[English] ...</d>.` or as `[8s] she raises one hand, then lowers it.` H3MD gives each
  one to exactly one window (about 8–10 s) and tells that window when it happens, so nothing is played or sung twice;
  windows without one are told to carry on without new gestures. Only the sentence right after the time belongs to it;
  the rest of the text is shared by the whole shot. Keep actions about 8 s apart. Without times every window gets the
  whole shot text and can play it again from the first action, in the full run and above all in a redraw of later
  seconds. Ranges such as `0-8s:` are not read as times. A continued shot needs its own times even when
  it is short: a window can cover two or three shots, and an untimed earlier shot puts all its actions first. A steady
  state (she keeps singing, the camera stays still) is not an action: write it in the shared description, without a
  time. The Director shows a warning for a long shot without times (it does not stop the run).
- Continued shots: start with "The same ... continues without a cut", repeat the state the previous shot ends in, and
  give every new action and every camera change a time (`[3s] she gradually slows down ...`), described as gradual.
  Tested 11-08: an untimed "she slows down, stops at the railing and turns toward the sea, the camera settling into a
  medium shot" came out as a hard cut, and the next window played it again (double image).
- Place and light: write them in full, in the same words, in every shot of a take, continued shots included. Each
  window knows only its own shot's text: a continued shot that said only "the same boardwalk" got a different pier
  (weathered wood, string lights), dissolving into it over about a second (tested 11-08).
- Summary sentences with "then / after / finally" are left out of the window prompts automatically; better still,
  write the summary as what stays the same.
- Reference pictures follow the windows automatically: a window carries only the pictures its own text names.
- Dialogue and lyrics always in `<d>[English] ...</d>` (tested: plain text gave unintelligible speech).
- Outfit not shown in any reference picture: write it in full (cut, neckline, sleeves, length, fabric, colour, and
  "opaque, not see-through") in the same words in every shot's subject definition. Across a hard cut nothing but the
  text and pictures carries over (tested 11-08: "a flowing light-blue summer dress" became a strappy dress with a sheer
  lace waist before the cut and a puff-sleeve dress after it). For a strict outfit, add a picture of it.
- The `Duration:` line is rewritten by H3MD (each window gets its own length).
- `"preview": true` renders the low-res pass only (motion and framing; a later full run reuses it).
  `"redraw": [[4, 8]]` re-renders only seconds 4–8 of a finished run with a new seed; everything else stays identical.
  In the workflow the node H3MD Redraw / Preview (between the Director and the Loop, Ctrl+B to un-bypass) sets both:
  `preview` on/off, `redraw` as seconds on the whole video (`20-24`, `1:12-1:15`). A few bad seconds: redraw them
  instead of re-running the group; clear `redraw` to keep the take you like. Before a redraw you may edit the shot's
  prompt or add a picture (e.g. a still of the outfit from a shot where it came out right, "only the dress, not the pose
  or background"); only the redrawn seconds use the edit. The range does not have to match the times in the prompt: each
  window that touches it gets the actions of its own seconds. A finished long shot without times: add them first
  (`At 00:08.000 ...` or `[8s] ...`, not `[8s cut]`), then redraw. Not with a redraw: size, length, hard-cut positions, the
  locked song.
- An outfit only in text gets re-imagined after every hard cut (buttons, straps, fabric change). Describe it in full in
  every shot, say what it does NOT have ("no buttons, no zipper"), and keep another person's clothing words (e.g.
  "button-up shirt") out of sentences about her.
- With interpolation on (48 / 60 fps) hard cuts stay clean (no blended frame between two shots).
- A hard cut inside one shot (`[7s cut] [Shot 2] ...`) also works, but a separate shot with `overlapIn` 0 is simpler.

## 3. Seams: hard cut or continuation
- `overlapIn = 0`, hard cut: generated independently, joined end to end. Use it when the scene or background changes.
- `overlapIn = 22 / 39`, continuation: the new shot starts with the last 22/39 frames of the previous shot's final
  latent. Use it when one camera take or one action continues.
- H3MD always prepends `Continuity: the first X seconds are carried over unchanged ...` to a continued shot. So don't
  write "continuing from the previous shot", and don't point at the previous segment with `<Video N>` or
  `video continuation` - it is not a reference asset.
- But in a manually continued shot, `[Shot 1]` must describe **the exact end state of the previous shot** in plain
  English: position, pose, facing, outfit, light, camera and the ongoing action. The overlap seconds keep that state;
  the new action starts after the overlap.
- No visual crossfade; crossfade is for audio only.

## 4. Reference tags (numbered from the shot's media order)
- Order: all pictures `<Picture 1..>`; then each video - a video with its own sound on gets its `<Audio j>` before its
  `<Video k>`; then separate audio files.
- `<Video N>` and `<Audio N>` are numbered separately; different numbers can come from the same video.
- **A video with depth on gets no `<Video N>` number** (section 6); later videos move up.
- Dropping media on a shot only attaches it. Insert tags with the tag buttons under the prompt or by typing @, so the
  numbers match the backend.
- **Check what each `<Picture N>` actually shows in this shot before writing its role** (the tag buttons show
  thumbnails; ask if unsure). Map person, outfit and location to the picture that really contains them; don't use a
  fixed template like "`<Picture 1>` is the person, `<Picture 2>` is the face". A location picture: say it is the set of
  the whole shot, unchanged from the first frame to the last.
- Person swap: the reference video gives motion and position, the person becomes `<Subject N>`, `attribute_transfer`. <!-- Several people with the Remake engine: section 12d. --> Several people: `skills/h3md-multiswap-ref2va`.
- **Motion copy (TARA): write what the guide video really shows** (0.4.4, measured 11-09). The prompt must match the
  guide; a dance-only template ("locked-off, dances in <scene>, the place stays the same") on a guide whose camera
  moves made the second window jump back to the scene words.
  - Camera: as in the guide. Fixed camera → `A locked-off shot matching the framing of <Video 1>.` Moving camera
    (tracking, panning, following a runner) → `One continuous tracking shot that moves exactly like the camera of <Video 1>.`
  - Surroundings: keep the guide's, or name a new setting.
    Keep (steadiest; best for a moving camera): `The surroundings are the ones in <Video 1> and pass by exactly as in <Video 1>, in the same order and at the same moments, as one continuous route; nothing in the background jumps, resets or repeats.`
    with `<Video 1>: attribute_transfer - its motion, timing, camera movement and surroundings are kept; only the person is replaced by <Subject 1>.`
    New setting: say what it is and that it stays one place. With a fixed camera this is safe; with a moving camera
    in window mode a small jump can show where two windows hand over (tested), so prefer keeping the guide's.
  - Cuts in the guide: write each one at the guide's time as `[9.1s cut] ...` (what the new shot shows); window mode
    breaks the windows there. Only a guide without cuts gets "one continuous shot".
  - Motion: `<Subject 1> moves exactly like the person in <Video 1>: every step, arm swing, head turn and expression in order and at matching times.`
    "dance" / "on the beat" only when the guide is a dance.

## 5. RefMod (H3MD Director + RefMod)
- Write `<RefMod j>` (`RefMod j` works too, any case). At run time it becomes its real `<Picture k>` / `<Video k>` /
  `<Audio k>`. Only the word "RefMod" is replaced; `Ref 1` or a bare `<Video 2>` is not.
- j is its order in the shot's RefMod row (drag to reorder), not the "Ref N" on the media strip.
- Without a set position, RefMods go after the shot's own pictures or videos; dropped onto a picture or video, a RefMod
  takes that slot and the rest move down.
- Unused RefMods are ignored. Example: `<Subject 1> is the woman in the navy satin gown from <RefMod 1>, an identity reference. Her facial identity, hairstyle, and gown are preserved throughout.`

## 6. Motion copy: depth and SAM3
- At most one depth video per shot. **A video with depth on only drives the depth ControlNet (low-res pass only); it is
  not sent to the model as a `<Video N>` reference and takes no `<Video N>` number** (automatic). Reason, measured: as a
  reference, the white-on-black SAM3 silhouette made the model copy a black background or a grey studio into the
  picture. Exception: if that video's own sound is also used as `<Audio>`, it keeps its `<Video N>` (with a warning).
- So **don't mention `<Video N>` and don't write attribute_transfer**. Describe the shot itself instead:
  `One continuous take: the dancer's whole body stays in view from head to heels and a smooth camera follows her; no cuts, zooms or reframing are added.`
- Describe location, floor and light fully - the background has no reference. Add:
  `The <location> stays fully visible around her in every frame, and the background never turns black, grey or plain.`
- ControlNet gives the motion; describe only its character (`dances the samba with relaxed, rhythmic energy`), not
  beat by beat.
- The SAM3 prompt (e.g. `person`) goes only in the video's sam3Prompt field, **not into the H3 prompt**.
- A depth video on the Loop without `H3MD Depth Control` connected stops before the run with an error.

## 7. Audio
- Audio modes: reference (an `<Audio N>` reference), locked (hard-copied as this shot's soundtrack), none. At most one
  locked per shot.
- A locked **audio file** still has its `<Audio N>` tag: use `fully_copy` or `partially_copy` and say in the shot where
  it plays. One song across several hard-cut shots: each shot's offset = its start second in the final video
  (autosplit parts handle themselves).
- A locked **video sound** gets no `<Audio>` tag (locking and sound reference are exclusive). Describe the sound in
  plain words, matching the locked track (sung lyrics copied into `<d>` so the lips match).
- Lyrics unknown, or no lip sync wanted: say she does not sing - `she does not sing; her lips stay softly closed`.
  Never invent lyrics.
- Timbre-only reference: don't bring the source audio's lines in.

## 8. Global prompt
- `globalPrompt` is added in front of **every** shot prompt (continued shots also get the Continuity sentence first).
  It lands above `subject_definitions:`, so leave it empty, or use it only for LoRA trigger words and one tag-free style
  sentence. Style is steadier at the start of each shot's `detailed_description`.

## 9. Reference photos (what gets copied, measured)
- **Background**: a plain or grey studio background pulls the video into a grey studio (even without depth). Use
  photos with a real location, or cut the person out onto a blurred version of the target location (keep the photo's
  pixel size).
- **Floor**: full-body photos preferably without a visible floor; describe the floor only in text, one kind.
- **Expression**: a wide toothy grin in the photo becomes a frozen grin in every frame. Use a softer photo, or say
  "identity from the photo, expression not":
  `Her face keeps the exact facial identity of <Picture 2> from every angle, but with a soft, relaxed expression instead of the photo's wide smile`,
  plus `a gentle, relaxed expression` in the subject definition and
  `only a soft closed-lip smile now and then; she never laughs or grins widely` in the action.
- **Color**: saturated, over-sharp photos get more saturated over a long video. Prefer slightly muted photos.
- Re-rendering some segments with a new reference photo: keep the same pixel size and the same storyboard total, or
  autosplit changes and the cache no longer matches.

## 10. Long videos of real people
- Few turns and spins; small, slow movements that follow the music or singing. With many turns, identity drifts after
  about a minute.
- A scenic location, not an empty studio; simple, bright, one floor.
- Attach her photo to every shot (picture or RefMod) to define `<Subject 1>`, retention `fully_preserved`; describe the
  subject fully in every shot, not relying on the previous one.
- One-take single-scene long videos (motion copy, long takes): set Loop Options `lowres_anchor` to 1 (needs
  `continue_lowres_prefix = native_lowres_carry`). Each segment's low-res result is pulled back to the color statistics
  of the shot's first segment, so colors don't deepen and faces don't age. Leave it 0 for stories whose colors should
  change; after a hard cut the new shot's first segment becomes the reference.
- 1080p medium close-ups (face about 1/5 of the frame height) are sharp straight out; no face refine needed. Small,
  distant faces are not rescued by face refine either: fix them with framing (see 10b).

## 10b. Singing, framing and camera (measured on a 160 s music video)
- **Sing only in medium and close shots.** In a wide shot the face is too small to show lips, so H3 inserts a
  front close-up of her singing by itself: a hard cut, or a translucent double exposure (a big face floating over the
  scene). "One continuous shot, no cuts" does not stop it. In wide shots write `She does not sing in this shot; her
  lips stay softly closed`, and let the song play as a voice-over.
- **Face size decides sharpness.** At 1920×1088 a knees-up shot gives a face of about 110 px (soft, blotchy skin; face
  refine cannot rescue it). Waist-up or closer, or a portrait 1088×1920 frame, gives 200+ px and a clear face. Where a
  face would be small, show her from behind, in profile far away, or in details (hair, hands, gown).
- **Where the face must be read, design the shot for a face of about 1/5 of the frame height (measured 11-13).** Same
  shot, same seed, same references, only the framing changed from medium-wide to medium close-up: the face went from
  about 100 px (under 1/10 of the frame height) to about 260 px (about 1/5) and was clear with face refine off, at the
  same render time. Nothing done afterwards to the small face was enough: standard face refine, Plus stitching,
  enlarge-and-redraw, other restore models (VOSR2 / SeedVR2) only moved it from "very soft" to "just watchable"; the
  doubled eyes and soft hair stayed, and it cost extra time. So:
  - Singing, speaking, acting with the face: medium close-up or closer, with the framing spelled out, e.g.
    `Medium close-up locked-off shot, framed from the chest up: the head and shoulders of <Subject 1> fill the frame and her face takes up about one fifth of the frame height.`
  - Wide shots only where the face need not be read (establishing, from behind, silhouette), short, placed between
    medium close-ups, or joined to one by a push-in / pull-out.
  - A music video is mostly medium close-ups; plan the framing first, then the content.
- **Give the character one face close-up plus one half-body outfit photo, and state each picture's role correctly.**
  e.g. `<Subject 1> is the woman shown in <Picture 2> and <Picture 3>. <Picture 2> is her identity and outfit reference. <Picture 3> is a close-up portrait of the face of <Subject 1>.`
  Never say the subject is in the location picture (the original Water plan did). Better references with the framing
  unchanged raised sharpness only about 17%, which does not solve it; and more reference pictures are slower (a 15 s
  segment went from about 9.5 to 14-15 minutes), so attach only what is needed.
- **The face close-up photo only in medium and close shots.** Attached to a wide shot, the model may copy the photo as
  a shot of its own (its framing and its background).
- **Timed lyrics need one segment per shot.** Write `At 00:07.3 she sings: <d>[English] ...</d>` in the shot's own
  time and keep each singing shot ≤ about 500 frames (one segment), or split it into shots with their own prompts;
  autosplit would replay the timings from 0 in every part.
- **Lock the camera when a large foreground ground is in view.** A moving camera over a big meadow makes the grass
  ripple like waves. Write `The camera is locked off on a tripod and does not move at all; the ground stays perfectly
  still and only she, her gown and her hair move.` Keep camera moves for sky, clouds and distant shots.
- **No "slowly" words for motion.** slowly / very slowly / unhurried / slow waves turn into slow motion. Write `at a
  natural, relaxed pace in real time` and add `All motion plays at natural real-time speed, not slow motion.`
  Calm comes from the music and the framing.
- **Reference images must match the output orientation.** A landscape location picture in a portrait video comes back
  as a letterboxed strip with dark bars. Make a portrait version (extend sky above and clouds below) for portrait runs.
- **Stock-watermark ghosts.** Large snowfields sometimes show a faint yellow, blocky "watermark" patch; it depends on
  the seed: re-render that segment with a new seed.

## 10c. Instrumental parts, "no X" wording, reference images (measured on a 3-minute single take)
- **Intro, interlude and outro get their own segment, and that prompt never mentions singing.** A line like "she does
  not sing from 0 to 12.7 s" inside a singing segment does not hold: the model sees "a singer + music" and moves her
  lips with the music. As separate segments the 12 s intro and 14 s outro kept the mouth closed the whole time.
  Write the instrumental segment like this:
  - `<Audio 1> is an instrumental passage of the song's music, with no singing voice; <Subject 1> only listens to it and does not sing.`
  - summary `... listening silently to <Audio 1> ...`; retention `it is instrumental here, so her lips stay closed.`
  - non_diegetic_music: the instruments, `no singing voice`; overall_soundscape without her voice.
  - give her something concrete to do: a closed-mouth smile, slow breathing, closing and opening her eyes, looking far away.
- **A few instrumental seconds before the first sung line** (inside a singing segment): add `From 00:00.0 to
  00:02.1 <Audio 1> is purely instrumental, with no singing voice at all, so she is only listening ...`, together with
  the split above.
- **"no X" does nothing.** H3 is CFG-distilled: negative prompts have no effect, and `no shine, no oil, no gloss` in
  the positive prompt changes nothing either. Leave the thing out instead (see "When there is a reference photo" below).
- **Do not retouch the reference photo locally** (de-shine, local colour fixes). A retouched photo carried a yellow
  edge and an orange background patch into the whole video; the original photo did not. Re-generate the photo instead.
- **Yellow patches / colour casts: check the reference image first, then the seed.**
- **Seeds: fix the seed only for A/B tests (change one thing); use a random seed for real runs.**
- **When there is a reference photo, do not describe the person, the light or the colours - let the picture carry
  them.** Measured on the same reference and seed: a prompt that described her face, "no makeup ... visible pores on
  her forehead, nose and cheeks", "true-to-life skin texture", "music-video footage" and "light falls on her face and
  hands" gave a sweaty, glossy face and oily hands although the photo was matte; the same shot with `<Subject 1> is the
  woman shown in <Picture 1>.`, the place as "the room shown in `<Picture 1>`" and no light / colour / style words came
  out as matte as the photo. Write only what the picture cannot show: camera, framing, action, timing, sound. Skin and
  texture words make the model *render* skin, and that is where the shine comes from. (A satin dress still shines:
  that is the fabric.)
- **Skin shine also depends on the LoRA mix.** On the same photo and seed, moving to the FL2V turbo 4-step v1.2 768p
  LoRA, Enhancer 0.55 (low-res), realism-people 0.6 (high-res) and the cinematic LoRA on both passes removed most of the
  shine; the bare prompt above removed the rest. Test the LoRA mix on segment 1 before a long run.

## 11. Before running
- Run only segment 1 first (Loop `stop_after = 1`); when happy set it back to 0 - segment 1 comes from the cache.
- Bad segments don't need a full rerun: `rerun_segments` = `8-10, 13-14` (counted from 1). Their heads continue the
  segment before, their tails lock to the next segment's old head, the rest comes from the cache (`resume_from_cache`
  on).

## 12. Output format
One block per shot, in order:
1. A label line above the block (**not pasted into the prompt box**):
   `Shot N — length f / s · overlapIn X (new content Y s) · hard cut / continued · tags: <Picture 1>=… · locked audio offset …`
2. Below it, the complete prompt ready to paste (full-reference or base format).

End with one line: number of shots, total generated frames, total new content length.

## 12b. Importable plan file (H3MD v0.2.0+)
After the prompts, also give the whole plan as ONE JSON code block that the user saves as `<name>.json` and opens with
**Import plan…** in the Director (no copy-paste per shot). Format (`docs/plan_format.md` in the repo):

```json
{
  "version": 1, "fps": 24, "width": 704, "height": 1280, "globalPrompt": "",
  "media": {"images": [{"id": "eve", "file": "eve.png"}], "videos": [],
            "audios": [{"id": "song", "file": "song.mp3"}]},
  "segments": [
    {"length": 294, "overlapIn": 0, "images": ["eve"],
     "audios": [{"id": "song", "mode": "locked", "offset": 0.0}], "prompt": "Duration: 12.25 s (294 frames).\n\nsubject_definitions: ..."},
    {"length": 362, "overlapIn": 39, "images": ["eve"],
     "audios": [{"id": "song", "mode": "locked", "offset": 10.625}], "prompt": "Duration: 15.08 s (362 frames).\n\n..."}
  ]
}
```
- `file` = the file name the user has (or will upload) in ComfyUI's `input/` folder; `id` = a short name used by the shots.
- `length` 5+17n; `overlapIn` 0 for the first shot and hard cuts, 39 to continue.
- Locked song: `offset` = previous offset + (previous length − this overlapIn) / 24.
- `prompt` = the complete prompt text of that shot (newlines as `\n`), exactly what would be pasted.
- Valid JSON only (double quotes, no comments, no trailing commas). The Director lists any problem it finds
  (lengths, overlaps, tags without media, missing files) instead of fixing it.

## 12c. Importable plan .zip with the pictures and songs (preferred when you can write files)
A bare `.json` imports only the plan: the user still has to upload every picture and song and the file names must
match. When you can create files (and the user gave you the pictures / songs, or you made them), deliver ONE `.zip`
instead; **Import plan…** unpacks the media to `input/H3MD_plans/<name>/` and points the plan at them, one click:

```
<name>.zip
├─ manifest.json   {"format": "h3md-plan", "plan_version": 1, "name": "<name>", "width": W, "height": H, "fps": 24,
│                   "with_media": true,
│                   "media": [{"kind": "images", "id": "eve", "file": "eve.png", "included": true, "zip": "media/eve.png"},
│                             {"kind": "audios", "id": "song", "file": "song.mp3", "included": true, "zip": "media/song.mp3"}]}
├─ plan.json       the plan from 12b (same ids; "file" = the plain file name, e.g. "eve.png")
└─ media/          eve.png, song.mp3, ... (flat: no sub-folders)
```
- One `media` entry per picture / video / song of `plan.json`; `file` in the manifest = `file` in `plan.json`; `zip` =
  `media/` + the file's name inside the zip. File names unique, no sub-folders, no names starting with a dot.
- Allowed media: png jpg jpeg webp bmp gif tif · mp4 mov webm mkv avi m4v · wav mp3 flac ogg m4a aac opus. Anything
  else in the zip is ignored and listed as a problem.
- Do **not** add `workflow.json` / `settings.json`: then the import offers "Plan only", which replaces the plan and
  keeps the user's own workflow settings (LoRAs, strengths, seed). Only H3MD's **Export plan** writes a workflow.
- Before zipping, check: lengths 5+17n, overlaps right, every `<Picture N>` / `<Audio N>` has its media, every media
  file is really in `media/`. The Director lists anything wrong after import.
- Python (standard library only):
  ```python
  import json, os, zipfile
  def make_plan_zip(plan, media_paths, out_zip, name):      # media_paths: {"eve.png": "/path/to/eve.png", ...}
      kinds = {"images": plan["media"].get("images", []), "videos": plan["media"].get("videos", []),
               "audios": plan["media"].get("audios", [])}
      man = {"format": "h3md-plan", "plan_version": 1, "name": name, "width": plan["width"],
             "height": plan["height"], "fps": plan.get("fps", 24), "with_media": True, "media": []}
      with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
          for kind, items in kinds.items():
              for it in items:
                  base = os.path.basename(it["file"])
                  z.write(media_paths[base], "media/" + base)
                  man["media"].append({"kind": kind, "id": it["id"], "file": it["file"],
                                       "included": True, "zip": "media/" + base})
          z.writestr("plan.json", json.dumps(plan, ensure_ascii=False, indent=2))
          z.writestr("manifest.json", json.dumps(man, ensure_ascii=False, indent=2))
  ```
- No way to create files (chat only)? Give the 12b `.json` block and list the files the user must upload to `input/`
  under exactly those names.
- Example of a full pack (exported by H3MD, with a workflow): `plans/H3MD_demo_eve_mv.zip` on
  huggingface.co/yj0942/H3MD-Director.

## 12d. Multi-person swap

Multi-person swap now uses `skills/h3md-multiswap-ref2va` (0.7.1). This keyframe route is commented out below and no longer used for this job.

<!-- 0.7.1: keyframe route kept for reference, not used
## 12d. Multi-person swap (Remake): the agent paints the keyframes, the Director makes the video

Use this when people in a real video are to be replaced by the user's characters (H3MD 0.5.0+, `swapEngine:
"remake"`). The Director makes the video; **you make the keyframes and the prompt and hand over a plan .zip (or a
picture list)**. Remake follows the keyframes: a person moved, resized or swapped wrongly in a keyframe moves the video
with it. Every keyframe must pass the self-check in step 5; redraw failures, never hand them over. Do not use TARA,
depth or H3 mask repaint for this.

**Local users: use the keyframe workflow (0.6.0).** `example_workflows/H3MD_Keyframe_MultiSwap_0.6.0.json`, two
groups:
1. **Keyframe Export**: H3MD Keyframe Prepare (numbering, cuts, moments - at least one keyframe in every shot)
   + H3MD Keyframe Export write `KF_<name>_<date>_<no>.zip`.
   - **Cast panel**: Prepare guesses who gets which picture; the user checks it and drags lines from a picture to the
     numbered people. **One picture can take several numbers**: when the tracker split one person into two numbers
     (after a cut, a turn, a crossing), the user drags a second line from the same picture and both numbers become one
     person. Numbers with no line stay as they are (passers-by). The user's lines are final.
   - Prepare never picks a frame where the people are too dark to read (a blackout, a strobe): it takes the nearest
     lit frame. It puts keyframes only where the picture needs one: the start, each shot cut, a person coming in or
     back, people changing places, one large clear one per person.
2. An agent reads the package with **the H3MD keyframe skill (`skills/h3md-keyframe`)** and answers with a `.h3kf`
   (or `.json`) holding one MiniMax H3 Image prompt per keyframe.
3. **Keyframe Import**: Import (button) -> Recast (H3 Image, ~25 s a keyframe) -> Compare (original | new). The Redo
   node redoes single keyframes. Assemble writes `PLAN_<name>_<date>_<no>.zip` for this Director.

Character descriptions are optional: the agent writing the keyframe prompts describes each character from the picture,
head to toe, and **asks the user** for what the picture does not show but a keyframe needs (a half-body picture:
trousers and shoes). If you are asked to write those keyframe prompts, follow `skills/h3md-keyframe`.

**What works:** fixed or steady camera (stage, dance, brief occlusion with faces soon visible again), 1 to 5 people,
a GPU with 16 GB or more. **Not perfect:** crowded close-ups with people crossing, faces right at the lens, people
walking in and out - someone may be swapped wrong. **Out of scope:** music videos with edited-in effects (clothes
changing between frames, a face morphing into another person). The routes below are for agents painting keyframes themselves.

**Two routes** - pick the one you can do; the other steps are shared.
- **Route A: you can run code** (Claude Code, Codex, Cursor, or a local ComfyUI): crop -> edit -> paste back ->
  colour-match. The composition cannot change; far shots with small people and crowded frames work. **Prefer A.**
- **Route B: you can only chat and generate images** - use **ChatGPT** (its image model is the gpt-image the Remake author uses; Grok failed our test: it redrew everyone, swapped the wrong people and the characters did not match): the whole frame goes to the image
  editor. Whole-frame edits often enlarge or move people, or add / drop one, so route B has stricter rules for picking
  frames and checking (steps 2, 4, 5). The user gives you the source frames (or has a route-A agent extract them).

**Real people**: online editors (Grok, GPT-image, Doubao ...) usually refuse to edit photos of real people, and almost
always refuse famous ones. Use footage you have the right to use; real-people footage needs route A with a local
editor. Never use this to pass someone off as a real person.

**Image editor**: locally MiniMax H3 Image (the keyframe workflow) or another editor that takes two or more images
(source frame + character pictures) and can keep or set the output size; in a chat, ChatGPT (route B).

### 1. Who is who: number by position, the number never changes
- The user names people by position, e.g. "picture 1 replaces the 2nd from the left". Number the performers **left to
  right at the first frame where all of them are clearly visible**; that number is the person's identity for the whole
  video, even after they change places.
- Write one line on each performer's look (hat, hair, clothes) to recognise them later. If two look alike or you are not
  sure who is who, stop and ask.
- Character pictures: one clear full or half-body picture each; write down each character's look, down to shoes and legwear,
  plus what she does not wear ("no socks, no boots") when the original wears them.

### 2. Pick the keyframe moments
- Watch the whole clip; list the cuts (scene detection + your own eyes), and per shot where each numbered person is,
  who enters, leaves, turns or changes places.
- **Every replaced person needs at least one large, clear keyframe** (mid shot, face clearly visible, front or three-quarter). Someone only seen small, at the back or half hidden gives the model no face, and the video drifts back towards the original performer (measured: with only small pictures of David, his singing shots got a European face).
- **One per shot**; **one more** where people change places, enter, or turn from back to front; **at most about 6 s**
  between two.
- Each autosplit part (up to 345 frames, ~14 s) uses at most **4** of its own, so 2-3 per 14 s is enough.
- Pick a frame where the people to replace are **clearly visible**: not blurred, not mostly cut by the frame edge, not
  mostly hidden behind someone.
- **No keyframe on a close-up**: when only the person from the thighs up is in frame and they fill most of it, the crop
  is nearly the whole frame and the editor shrinks or moves them (full-body people are fine however tall). Paint the **mid shot** before it instead (person 1/4 to 1/2 of the frame
  height): a mid-shot keyframe carries the identity into the close-up that follows (measured).
- **Route B only**: when the people to replace are small (under ~1/5 of the frame height), a whole-frame edit easily
  adds, drops or enlarges people. Skip such far shots (the next mid-shot keyframe carries them) or have a route-A agent
  paint that one.
- For each keyframe write down: source time (s), frame number (= time x 24), each person's number and place, who is
  replaced.

### 3. Take the source frame at the output's aspect
- Use **the source frame itself** (not a thumbnail or a screenshot).
- Centre-crop it to the output's aspect, then scale to the output size: portrait **960x1664**, landscape **1664x960**
  (or 2560x1472) - the same cover crop Remake applies to the source. Example, a 1080x1920 portrait source: cut 24 px top
  and bottom -> 1080x1872 -> scale to 960x1664. A keyframe at another aspect gets stretched by Remake.
- Route B: the user gives you these frames; your result must have the same size.

### 4. Paint the keyframe
**Route A (code): one person at a time, only their region changes.**
1. Box the person (full body) and grow it: +45% of the box width left and right, +12% of its height on top, +8% below;
   not narrower than 1:2; clip to the frame.
2. Crop it, scale to ~1.6 MP (sides multiples of 32), send it with the character picture to the editor (template below).
3. Scale the result back to the crop size; **colour-match** it: on the ring around the person (the crop minus the
   person's box) take each channel's mean and standard deviation before and after, and shift the whole result to the
   source's; paste it back with an ~8% feather on the sides that are inside the frame.
4. Several people in one frame: one after the other, each crop taken from the already pasted frame (never all crops from
   the source frame: the originals next to her would be pasted back).
5. Everything outside the crops is pixel-identical to the source, so the composition cannot change.

**Route B (chat only): whole frame, one at a time.**
1. Send one source frame + the character pictures it needs; ask for an output of exactly the same size.
2. Many people to replace, or a first result with a wrong person: switch to **one person per edit**, feeding the result
   back for the next one.
3. Check every result at once (step 5); regenerate failures (new seed, or a more precise position in the prompt).

**Prompt template for the editor** (image 1 = the frame or the crop, image 2+ = character pictures):
> Use image 1 as the base. Keep its composition, camera, background, light, colours and sharpness, and every person's
> position, size, pose, motion, facing and occlusion exactly as they are. Only replace [position + look, e.g. the man
> second from the left in a white cap and white tracksuit] in image 1 with [character look, e.g. the woman in image 2:
> long wavy blonde hair, white ribbed tank top, black jeans, white sneakers]; she keeps his stance and motion, and what
> was hidden stays hidden. Everyone else and the background stay unchanged. No beautifying, no colour grading, no
> filter; a realistic photo like image 1.

For a route-A crop start with "Image 1 is part of a photo; replace the [...] in the middle of image 1 with ...".

### 5. Self-check (every keyframe, both routes)
Compare the keyframe with the source frame side by side, or flip between them overlaid:
- [ ] Size equals the output size (960x1664 or 1664x960).
- [ ] Same number of people: nobody added, nobody missing.
- [ ] Every person in the same place and at the same size (top of head, feet, left and right edges line up); background,
      floor, sky and buildings have not moved.
- [ ] The clothes are entirely the character's: no jacket, coat or hat of the original performer is left (measured: a keyframe that kept the performer's jacket made the video keep it too).
- [ ] The right person replaced by the right character; face, hair and clothes match the character picture.
- [ ] People not replaced are unchanged: face, hat, glasses, clothes (a common error: the character's hat or clothes
      painted onto the neighbour).
- [ ] Hands and faces intact, no extra fingers, no visible seams; colour and brightness match the source (no lighter
      or tinted patch).
Any failure: redraw that keyframe (route A: only the failed crop).

### 6. The prompt (one for the whole clip, six fields, Remake style)
Inside Remake `<Picture N>` is the N-th keyframe of the part, not a character picture, so **never bind a Subject to a
Picture number**. Define each Subject by look and by the performer it replaces; say the pictures are redrawn frames:
- `subject_definitions`: `<Video 1> is the source video with 5 performers: it supplies the motion, gestures, head and
  lip movement, poses, positions, place changes, timing, the camera, the surroundings, the lighting and the
  soundtrack.` / `The <Picture> images are redrawn frames of this same run: each shows the people at that moment with
  their final look, in the positions and poses they hold then; together they fix who is who as the performers change
  places, leave and come back, and in close-ups.` / `<Subject 1> is a woman with long wavy blonde hair in a white ribbed
  tank top, black jeans and white sneakers; this subject replaces performer #2, who first appears at 0.0 s on the left of the frame.` (one line per character). **Give every Subject an ethnicity, a rough age and a face** (face shape, eyes, skin, beard or not), not only hair and clothes, e.g. `<Subject 3> is an East Asian man in his late twenties with a clean-shaven face, dark almond-shaped eyes and short black hair ...` (measured: with only "short black hair, black T-shirt" the East Asian character came out European)
- `summary`: `The target video is an edited version of <Video 1>. [video editing + reference generation + audio reuse]
  Recast 3 of the 5 performers with a fixed mapping the whole time, numbered in order of first appearance: ...; the
  other performers stay themselves, with their own faces, hair and outfits.`
- `retention_analysis`: `<Video 1>: partially_preserved - motion, posture, lip and jaw movement, timing, camera,
  framing, scene, lighting and colour grade are retained; the face, hair and outfit of the recast performers are not
  carried over.`; per Subject `fully_preserved - ..., identical in every moment, including close-ups and group shots.`;
  `Source audio: fully_copy - the original soundtrack and its synchronisation are kept.`
- `detailed_description`: one continuous take matching `<Video 1>` (source cuts written as `[Ns cut]` at the source's
  times), the performers in order of first appearance, each recast person moves exactly like their performer and
  keeps their own face, hair and clothes in every frame; five fingers per hand.
- `overall_soundscape`: `Keep the source soundtrack; do not invent dialogue.`; `non_diegetic_music`: the music of
  `<Video 1>` unchanged.

### 7. Hand over
- **Route A: a plan .zip** (section 12c) with the source video and the keyframes in `media/`: `"swapEngine": "remake"`,
  `"autoSplit": true`, the output size, one segment `{"length": 5+17n (not past the source's end), "overlapIn": 0,
  "videos": [{"id": "src", "trimStart": <s>, "useSoundtrack": false, "depth": false}], "audioMode": "locked",
  "locked": {"source": "video:src", "offset": 0}, "keyframes": [{"image": "kf1", "at": <s>}, ...], "prompt": "..."}`.
  Keyframe images are listed in `media.images` only, not in the segment's `images`; `at` = seconds from the segment
  start (= source time - trimStart); the character pictures are not needed (Remake does not read them).
- **Route B: a list**: per keyframe the file name, the source time (s) and who was replaced, plus the prompt from step
  6. The user turns on "Remake 换人" in the Director, adds the pictures to its keyframe list with their times and pastes
  the prompt - or gives the list to a route-A agent to pack.
- Ask the user to run only the first part, low-res, in the example workflow `H3MD Director Remake.json`, and
  to look at it before the whole clip.
-->

## 13. Self-check before output
- [ ] It really is an H3MD task (otherwise use `h3-prompt-writing`).
- [ ] Format and field order right; field names exact.
- [ ] Times start at 0; the last shot time is inside the length; in continued shots new action starts after the overlap.
- [ ] Lengths are 5+17n; total counted as length − overlap; motion copy total within the reference video.
- [ ] Motion copy: camera, surroundings and cuts match the guide (fixed / tracking; the guide's surroundings or a named new setting; the guide's cuts written as `[Ns cut]` at its times).
- [ ] Long shots that will autosplit describe a steady state, no ordered events or sub-shots.
- [ ] An outfit that no picture shows is written in full, word for word the same in every shot (fabric opaque).
- [ ] Window mode: **every** line and action of **every** shot without a reference video, short continued shots included, timed from the shot's start (`At 00:07.9 ...` or `[8s] ...`), about 8 s apart; dialogue / lyrics in `<d>[English] ...</d>`; the summary says what stays the same.
- [ ] Tag numbers match the shot's media order; depth videos have no `<Video N>`; RefMods written `<RefMod j>`; no
      undefined tags.
- [ ] Each `<Picture N>`'s role (person / outfit / location) matches the actual picture; no plain / grey photo
      backgrounds, or replaced with a blurred location.
- [ ] Expression stated (not the photo's grin); no pile of lighting adjectives; light written as fixed.
- [ ] Simple set: no mirrors, wooden floors, tiles, stripes; one solid floor; "background never turns black or grey".
- [ ] Every shot has composition, positions, location and light, action, camera and sound; dialogue and lyrics in
      `<d>` in their own language; unknown lyrics → she does not sing.
- [ ] Singing only in medium / close shots; wide shots say she does not sing; face photo only in medium / close shots.
- [ ] Shots where the face must be read are medium close-ups or closer (face about 1/5 of the frame height, 200+ px at
      1080p) with the framing written out; wide shots are short and not relied on for the face; no small face left for
      face refine to fix.
- [ ] Locked camera where a large ground is in view; no "slowly" words; reference images match the output orientation.
- [ ] With a reference photo: no face / skin / makeup / light / colour / style description - only camera, action,
      timing and sound.
- [ ] Intro / interlude / outro are their own segments with no singing in the prompt; no "no X" wording; the reference
      photo is the original (no local retouching).
- [ ] When the user wants to import: one valid plan JSON block whose lengths, overlaps, offsets and prompts match the shots above.
- [ ] Plan .zip: `manifest.json` + `plan.json` + flat `media/` with every picture / song the plan names, no `workflow.json`.

## 13b. Required check before handing over any plan package (hard gate)

A plan package (`PLAN_...zip`, every revision included) is **not handed over** until all of this is done. No
writing from memory or by feel; the package is checked, then delivered.

1. **Read the three skills, item by item**: the official H3 format (`h3-prompt-writing`), this skill, and the task's
   own skill (dance: `h3-dance-director`; fight: the fight director skill; <!-- keyframes: `h3md-keyframe`; --> multi-person swap: `h3md-multiswap-ref2va`; motion copy:
   `h3md-motion-copy`). Go through each prompt against each one.
2. **Things that were missed before - check each by hand**:
   - summary starts with the `[task type]` prefix; every `<Subject N>` / `<Audio N>` has a definition line and a
     retention line; a picture that only defines a subject has no line of its own.
   - A locked full song (`fully_copy`) is the whole audio: the soundscape says it is the only sound (no birds,
     footsteps); if the song has vocals, say whether the person sings or not.
   - A `[Shot N]` only where the camera really cuts to something new; same framing = one shot with timed actions.
   - Camera in the official words (static shot, arc shot with small amplitude at slow speed, ...).
   - Framing written so it cannot drift: shot size, where the frame cuts the body (feet in or out), face size.
   - Dance: BPM **measured from the song**, actions on the real beat times, hit-stop freezes, "without slow motion",
     the full outfit including the lower half.
3. **Run the script** on the finished package and fix until it exits 0:
   `python skills/h3md-prompt/check_prompts.py PLAN_xxx.zip --task dance --shots 1` (`--task fight` / `none`;
   `--shots` = the segments the task skill applies to). Then import it once (`h3md_plan_io.import_plan` or the
   Director's Import plan) - 0 problems and no prompt format issues. The Director's import checks only the official
   H3 format and the H3MD rules (the same as the script without `--task`); task skills are the writer's own check.
4. **Hand over with the check table**: skill → item → result / what was changed. An item not met (for example the
   350-500 word guide) is named in the table, never left out.
5. Found a problem after a run? It was a check that should have caught it: add it to step 2 and to the script.

## 14. Ref Splice — ONLY when the user uses the H3MD Ref Splice node (0.6.2)

**Read this part only when the user uses the `H3MD Ref Splice` node (cut several moves out of one reference video
and put them in a new order). In every other case ignore this part completely.** It adds to sections 1–13 and
replaces none of them.

The node is operated by hand on its own editor (player, source track, edit track, cast panel); it writes the times,
lengths, overlaps, tags, who-is-who and the plan package itself. Help the user with the editor first. Only when the
user asks you to write the edit, give the text for the node's `edit` box:
```
clip 4.0-6.0
gap 1.5: he drops onto one knee with one hand on the floor, then stands back up
clip 0.0-2.0
gap 1
clip 8.0-9.75
```
- A clip has no words: the move plays exactly as in the source (words there would fight the reference and are ignored). A new move goes in a transition.
- Times = seconds of the SOURCE video; clips in the user's order, repeats allowed; start and end with a clip; never
  two gaps in a row. Optional lines: `style:`, `scene:`, `sound:`, `music:`, `subject:` (only to override the
  node's own who-is-who).
- Transitions (measured): just join = `gap 1` with **no words** (a short dissolve inside the shot); one simple move
  (kneel, crouch, clap, shout, fall and get up) = about `gap 1.5: <the move>`; two moves ≈ 2.5–3 s; a dialogue beat =
  `gap <s>: <what happens, lines in <d>…</d>>`. A transition with words is always its own shot without the reference
  video (inside the reference the model copied the placeholder and ignored the words, 2026-11-23). Write the words in
  English as one full sentence with who does it and where they end up (the next move's first pose). Never write
  "natural transition", "smooth", "no pause". Moves can land 0.3–0.5 s early.
- If you cannot see the video, ask the user where each move starts and ends (the node's player shows the time).

### 14b. Rewriting a Ref Splice package (the AI step)

The node writes working prompts, but it cannot see the video: it does not know who lies on the floor, which way the
camera looks or what a picture shows. When the user hands you a package `<name>_<date>_<NNN>.zip` from the node,
rewrite its prompts from what is really on screen. The people work is the same as in<!-- the keyframe skill
(h3md-keyframe 2b-5) --> the multi-person swap skill (`skills/h3md-multiswap-ref2va`, layer 1): describe the characters from their pictures, ask for what the pictures do not show, bind each
character to its place.

**1. Check the package first.** `ai/edit.json` (the moves cut from the source, every transition with the user's
intent, the segment table with times, `cast` = which picture replaces which tracked person), `ai/stills/`
(`transition_N_before/after.jpg`, `person_K.jpg` for every replaced person), `media/*.png` (the character pictures),
`media/*.mp4` (the spliced video), `plan.json`. If something is missing, stop and tell the user what and how to fix it
("run Ref Splice again"). Several tracked numbers can belong to one picture (the tracker split one person, or boxed
only a leg in a close-up): they are the same person.

**2. The characters - describe them, ask for what the pictures do not show.** Look at every picture; never reuse a
description from an earlier package. A `subject:` line the user wrote is right - use it and only add what it lacks.
Compare what the video shows of each replaced person (the stills, a close-up of the legs, the back in a turn, the feet)
with what the picture shows. A half-body picture has no trousers or shoes, a front picture no back: **ask the user -
all characters in one message - and wait.** Never invent them, or the source person's own come back. Ask only about
what the video shows. Then fix **one sentence per character**, head to toe: face, age, hair, every garment, the shoes,
and what they do not have ("bare hands", "no hat"). The same sentence goes into every segment.

**3. Who is who.** One `<Subject N>` per character, with its sentence, tied to the person it replaces by **place, role
and build** as seen in the stills ("takes the place of the smaller fighter who starts on the left"), not by that
person's clothes - naming the source clothes invites them back. In a frame with several similar people, name the
place every time. Everyone else in one sentence ("Everyone else in <Video 1> keeps their own look"); no Subject per
bystander. Left and right are the sides of the image.

**4. Video segments** (with `<Video 1>`): six sections; `<Video 1>` is `attribute_transfer` when people are replaced
("its moves, timing, camera and place are kept; only <Subject 1> and <Subject 2> are new"), else `fully_preserved`; the
scene, camera and positions as in the stills; the moves as `[Ns] The fight follows <Video 1> exactly: <what happens>`
- what really happens, read from the video, not guessed. A segment with carried frames first says the state they hold
(the end of the segment before), not "continuing from the previous shot".

**5. Transition segments** (`text only`, no video): six sections with the pictures (base format when there are none);
open with the carried state (`transition_N_before.jpg`), then ONE English sentence at `[1.62s]`: who does what, how
everyone else moves, and the pose they end in (`transition_N_after.jpg`, so the next move starts cleanly). The user's
intent may be in Chinese - translate it into that sentence. About 1.5 s per simple move; never "natural / smooth / no
pause". Describe poses you see; do not invent motion the user did not ask for.

**6. Times** only as `[Ns]` or `At 00:12.0`, counted from the segment's own start (the Director moves them when it
splits a segment). Keep lengths, overlaps, media ids and order; leave `globalPrompt` empty (import keeps the
workflow's trigger words).

**7. Check before you answer**, segment by segment, against the stills and the video:
- every character the same sentence everywhere; trousers / shoes written whenever the legs or feet show;
- no source clothing word on a replaced person; the right Subject at the right place;
- each transition: carried state, one sentence, end pose that matches the next move;
- times inside each segment, after its carried frames.
If you are not sure about something, ask instead of guessing.

**8. Answer**: a new package `<name>_ai_<date>_<NNN>.zip` (manifest + plan + `media/`, no `ai/` folder, never
overwrite) in `input/H3MD_plans/<name>_ai_<date>_<NNN>/`, checked with `h3md_plan_io.import_plan` (no problems); give
the user the full path. They drag it into the Director and run the low-res preview first. If you cannot make files,
give the rewritten prompts segment by segment for the user to paste into the Director.

Known limit (tell the user when it applies): the plain reference swap can let the source person come back for about a
second in a wild move with the face hidden (low on the floor); another seed rarely helps - cut that move shorter<!-- or use
the multi-person swap (Remake) -->.

## 15. Advance - ONLY for an initial plan from the `H3MD Director Advance` node (0.6.7)

**Read this part only when the user hands you an initial plan (`INIT_<name>_<date>_<NNN>.zip`, `"type":
"h3md_initial_plan"`) or a plan whose shots carry `loras`. In every other case ignore this part completely** - the
normal rules above (trigger words in `globalPrompt`, keep the workflow's global prompt) stay as they are.

The user has already split the film into rough **blocks** on the Advance Director and set each block's LoRAs and
strengths there. Do not ask them for LoRA names or per-block LoRAs - they are in the file.

**1. Read the initial plan.** `film` = the Control Panel's LoRA lists (the film table). `blocks[k].loras` = what block k
really uses (low / high pass, strength, `changed` = differs from the film table); `blocks[k].changes` = the block's
own changes (this is what goes into the plan). Media ids, `globalPrompt` and the user's message = what the block should show. The
initial plan carries **no prompt text** on purpose (an old one could be left over from an earlier plan): write
every shot new; ask when a block's content is not clear. (Older packages may still have `note` = the old prompt:
ignore it.) **Changing an existing plan is not this part:** the user exports it from the Director (Export plan ->
`PLAN_` package with all prompts); change only the shots they name, keep every other shot exactly as it is, and
hand back a new `PLAN_` package (next number). `loraInfo[name]` = sha256 and the trigger words found in the file (or none).

**2. Trigger words.** Use `loraInfo[name].trigger`. The file name may also carry them (some users write the trigger
and the recommended strength into the name). For a LoRA with none: look it up (search its sha256 on Civitai, or the
name). Then list **in one message** the LoRAs still unknown and ask the user to paste each trigger or say "it has
none"; wait for the answer before writing the plan. Do not ask about strengths - they are set.

**3. Write the plan (normal rules 1-13 for every shot), plus:**
- Every shot made from block k gets `"loras": <blocks[k].changes>` (copy it unchanged; `null` / missing = no key).
  Splitting a block into several shots: each shot carries the same `loras`.
- Each shot's trigger words go **at the start of that shot's prompt** (the triggers of every LoRA that is on in
  that shot). Do not put them in `globalPrompt` (it reaches every shot); keep the user's `globalPrompt` as it is.
- Where the LoRAs change between two shots the Director starts a new sampling run there. A style LoRA change
  (e.g. photo-real to anime) needs a **hard cut** (`overlapIn` 0). A motion / camera LoRA change may continue
  (`overlapIn` 22 or 39), then the continued shot must be longer than its overlap.
- No continuous take (shots joined without a hard cut) longer than about **30 s**: put a hard cut (new angle, new
  framing) at least every ~30 s, so small-RAM machines can split there without a seam.
- Do not invent LoRAs, change strengths or add LoRAs the user did not set.

**4. Before handing it over:** every shot of a block carries its block's `loras`; every LoRA that is on in a shot has
its trigger in that shot's prompt (or the user said it has none); hard cut at every style-LoRA change; no take
over ~30 s without a hard cut; continued shots longer than their overlap.
