# -*- coding: utf-8 -*-
"""Machine part of the required plan check (SKILL.md section 13b).

Usage:  python check_prompts.py <PLAN_...zip | plan.json> [--task dance|fight|none] [--shots 1,3]

Layer 1 + 2 (official H3 format, H3MD rules) are the same checks the Director runs on Import plan
(h3md_prompt_check.py in the node folder). --task adds the must-haves of the task skill the writer used.
The rest of the check (framing, moves, meaning) is still done by reading. Exit code 0 = no problems found.
"""
import json
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
import h3md_prompt_check as PC  # noqa: E402


def task_checks(prompt, task, locked):
    p = prompt or ""
    low = p.lower()
    out = []
    music = p.split("non_diegetic_music:")[-1].lower() if "non_diegetic_music:" in p else ""
    sound = p.split("overall_soundscape:")[-1].split("non_diegetic_music:")[0].lower() if "overall_soundscape:" in p else ""
    if locked and "fully_copy" in p and "only" not in sound:
        out.append("locked full song: overall_soundscape should say the copied track is the only sound")
    if task == "dance":
        if "without slow motion" not in low:
            out.append("dance: 'without slow motion' missing")
        if "hit-stop" not in low and "freeze" not in low:
            out.append("dance: no hit-stop freeze on a beat")
        if "bpm" not in music:
            out.append("dance: non_diegetic_music has no BPM (measure it from the song)")
    desc = p.split("detailed_description:")[-1].split("overall_soundscape:")[0] if "detailed_description:" in p else ""
    if desc and len(desc.split()) < 350:
        out.append(f"note: detailed_description has {len(desc.split())} words (official guide: 350-500)")
    if len(re.findall(r"\[Shot \d+\]", desc)) > 1:
        out.append("check by reading: every [Shot N>1] must be a real cut with new information")
    return out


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
    task = argv[argv.index("--task") + 1] if "--task" in argv else "none"
    # --shots 1,3: the task skill applies only to these segments (e.g. only shot 1 is the dance)
    only = {int(x) for x in argv[argv.index("--shots") + 1].split(",")} if "--shots" in argv else None
    plan = load_plan(argv[0])
    fps = int(plan.get("fps") or 24)
    win = PC.window_length(plan)
    bad = 0
    for k, seg in enumerate(plan.get("segments") or [], 1):
        locked = any(isinstance(a, dict) and a.get("mode") == "locked" for a in seg.get("audios") or [])
        t = task if only is None or k in only else "none"
        probs = [x["msg"] for x in PC.check_segment(seg, fps, win)] + task_checks(seg.get("prompt", ""), t, locked)
        bad += sum(1 for x in probs if not x.startswith(("note:", "check by reading")))
        print(f"segment {k}: " + ("OK" if not probs else ""))
        for x in probs:
            print("   -", x)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
