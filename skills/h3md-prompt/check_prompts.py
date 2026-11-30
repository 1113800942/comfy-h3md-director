# -*- coding: utf-8 -*-
"""Machine part of the required plan check (SKILL.md section 13b).

Usage:  python check_prompts.py <PLAN_...zip | plan.json> [--task dance|fight|none]

Checks every segment prompt against the rules that can be checked by a script
(official H3 six-field format, H3MD timing, and the task skill's must-haves).
The rest of the check (framing, moves, meaning) is still done by reading.
Exit code 0 = no problems found.
"""
import json
import re
import sys
import zipfile

FIELDS = ["subject_definitions:", "summary:", "retention_analysis:", "detailed_description:",
          "overall_soundscape:", "non_diegetic_music:"]
EMPTY_WORDS = ("cinematic", "beautiful", "continuing from", "previous shot", "previous segment")


def check_prompt(prompt, length_frames, fps=24, task="none", locked_audio=False):
    p = prompt or ""
    probs = []
    if not p.strip():
        return ["empty prompt"]
    pos = [p.find(f) for f in FIELDS]
    if -1 in pos or pos != sorted(pos):
        return ["the six fields are missing or out of order"]
    defs, summ, ret, desc, sound, music = (p[pos[i]:(pos[i + 1] if i < 5 else len(p))] for i in range(6))
    if not re.search(r"summary:\s*\n?\s*\[[a-z ]+(\s\+\s[a-z ]+)*\]", summ):
        probs.append("summary does not start with a [task type] prefix")
    labels = set(re.findall(r"<(?:Subject|Picture|Video|Audio) \d+>", p))
    for lab in sorted(labels):
        if lab.startswith(("<Subject", "<Audio")):
            if lab not in defs:
                probs.append(f"{lab} has no definition line")
            if lab not in ret:
                probs.append(f"{lab} has no retention line")
    if re.search(r"^\s*<Picture \d+>\s*\(", ret, re.M):
        probs.append("check: a <Picture N> has its own retention line (only for first/last/key frames)")
    times = [int(m[0]) * 60 + float(m[1]) for m in re.findall(r"At (\d\d):(\d\d(?:\.\d+)?)", desc)]
    dur = length_frames / float(fps)
    if times != sorted(times):
        probs.append(f"times out of order: {times}")
    if any(t >= dur for t in times):
        probs.append(f"a time is past the shot end ({dur:.2f} s): {times}")
    shots = re.findall(r"\[Shot (\d+)\]", desc)
    if shots and shots != [str(i + 1) for i in range(len(shots))]:
        probs.append(f"shot numbers not 1..N: {shots}")
    if len(shots) > 1:
        probs.append("check by reading: every [Shot N>1] must be a real cut with new information")
    words = len(desc.split())
    if words < 350:
        probs.append(f"note: detailed_description has {words} words (official guide: 350-500)")
    low = p.lower()
    for w in EMPTY_WORDS:
        if w in low:
            probs.append(f"word '{w}'")
    if locked_audio:
        if "fully_copy" not in ret and "partially_copy" not in ret:
            probs.append("locked audio without fully_copy / partially_copy")
        if "only" not in sound.lower():
            probs.append("locked full audio: overall_soundscape should say the copied track is the only sound")
    if task == "dance":
        if "without slow motion" not in low:
            probs.append("dance: 'without slow motion' missing")
        if "hit-stop" not in low and "freeze" not in low:
            probs.append("dance: no hit-stop freeze on a beat")
        if "bpm" not in music.lower():
            probs.append("dance: non_diegetic_music has no BPM (measure it from the song)")
    return probs


def load_plan(path):
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            return json.loads(z.read("plan.json"))
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    task = "none"
    if "--task" in argv:
        task = argv[argv.index("--task") + 1]
    plan = load_plan(argv[0])
    fps = plan.get("fps", 24)
    bad = 0
    for k, seg in enumerate(plan.get("segments") or []):
        locked = any((a or {}).get("mode") == "locked" for a in seg.get("audios") or [])
        probs = check_prompt(seg.get("prompt", ""), seg.get("length", 0), fps, task, locked)
        hard = [x for x in probs if not x.startswith(("note:", "check"))]
        bad += len(hard)
        print(f"segment {k + 1}: " + ("OK" if not probs else ""))
        for x in probs:
            print("   -", x)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
