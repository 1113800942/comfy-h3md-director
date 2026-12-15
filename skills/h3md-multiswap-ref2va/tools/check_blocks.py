"""Gate check for a person-swap plan: every block of text the Director will really send, not only the prompt you wrote.

    python check_blocks.py <PLAN_...zip | plan.json> [--pack <ComfyUI-H3MD-Director folder>] [--show]

A long shot is cut by the Director: low-res windows (243 frames), high-res windows (175) and auto-split parts whose
length depends on the GPU's memory.  Each block is encoded alone, so each must say who is on screen and what they look
like.  This cuts every segment all those ways (parts for small to large cards) and fails if a block lacks a person.
Text only: whether the times and places match the picture is still checked by eye on the source frames.
Plain Python, no ComfyUI needed.  Exit code 0 = pass."""
import json
import os
import re
import sys
import zipfile

PART_CAPS = (141, 175, 243, 362)      # longest auto-split part: small card ... large card
COLLECTIVE = ("the others", "everyone else", "everybody else", "the rest of them", "the rest of the group")
HAIR = re.compile(r"\b(hair|bald|shaved head|bun|braids?|ponytail)\b", re.I)
FACE = re.compile(r"\b(face|faced|eyes?|eyebrows?|skin|beard|clean-shaven|moustache|freckles)\b", re.I)
CLOTHES = re.compile(r"\bwearing\b|\b(shirt|dress|jacket|coat|suit|blouse|sweater|polo|top|robe|uniform)\b", re.I)
STAMP = re.compile(r"At about (\d+(?:\.\d+)?) s into this part")


def load(path):
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            return json.loads(z.read("plan.json"))
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def blocks(W, AS, length, overlap, window_mode=None):
    """[(name, a, b, lo, hi)] of every way the Director can cut a shot of `length` frames."""
    out = [("whole shot", 0, length, 0, length)]
    wm = W.normalize_window_mode(window_mode or True)
    for name, ln, ov, chain in (("low-res window", wm["length"], wm["overlap"], True),
                                ("high-res window", wm["highLength"], wm["highOverlap"], False)):
        wins, spans = W.window_spans(length, ln, ov, (), chain)
        out += [(f"{name} {i}/{len(wins)}", a, b, lo, hi) for i, ((a, b), (lo, hi)) in enumerate(zip(wins, spans), 1)]
    for cap in PART_CAPS:
        if length <= cap:
            continue
        contents = AS.plan_parts(length - overlap, overlap, cap)
        if not contents:
            continue
        start = 0
        for j, c in enumerate(contents):
            ov = overlap if j == 0 else AS.AUTO_OVERLAP
            a, b = start, start + ov + c
            out.append((f"part {j + 1}/{len(contents)} (cards that take {cap} f)", a, b, a if j == 0 else a + ov, b))
            start = b - AS.AUTO_OVERLAP
    return out


def check_segment(W, AS, seg, window_mode, show=False):
    PR, fails = W.PR, []
    prompt, length = seg.get("prompt") or "", int(seg["length"])
    parts = W.split_timed_prompt(prompt)
    stages = list(getattr(parts, "stages", ()) or ())
    look = PR.looks(prompt)
    if not look:
        return ["no replaced person found: subject_definitions needs '<Subject N> is ... from <Picture N>, wearing ...'"], 0
    if not stages:
        return ["no [Ns stage] marks: the Director cannot tell each block who is on screen"], 0
    if stages[0][0] > 0:
        fails.append(f"the first stage mark is at {stages[0][0]:g} s; it must be [0s stage]")
    for n, t in look.items():
        miss = [w for w, rx in (("hair", HAIR), ("face", FACE), ("clothes", CLOTHES)) if not rx.search(t)]
        if miss:
            fails.append(f"<Subject {n}> definition does not say: {', '.join(miss)}")
        if not any(n in PR.people(s, look) for _, s in stages):
            fails.append(f"<Subject {n}> is in no stage mark")
    for sec, text in parts[3]:
        held = [s for t, s in stages if t <= sec]
        off = [n for n in PR.people(text, look) if n not in PR.people(held[-1] if held else "", look)]
        if off:
            fails.append(f"action at {sec:g} s names {off}, who the stage in force does not put on screen")
    low = prompt.lower()
    fails += [f"collective wording '{p}': name the people" for p in COLLECTIVE if p in low]
    if stages[-1][0] * W.FPS >= length:
        fails.append(f"stage mark at {stages[-1][0]:g} s is after the end of the shot")
    count = 0
    for name, a, b, lo, hi in blocks(W, AS, length, int(seg.get("overlapIn") or 0), window_mode):
        count += 1
        body = W.timed_window_prompt(prompt, a, b, lo, hi)[0].split("detailed_description:", 1)[-1]
        body = re.split(r"\n\s*(?:overall_soundscape|non_diegetic_music)\s*:", body)[0].strip()
        where = f"{name}, {a / W.FPS:.1f}-{b / W.FPS:.1f} s"
        if show:
            print(f"\n--- {where}\n{body}")
        held = [s for s in stages if s[0] * W.FPS <= a + 0.5] or stages[:1]
        need = PR.people(held[-1][1], look)
        first = re.split(r"\.(?:\s|$)", body)[0]
        lost = [n for n in need if f"<Subject {n}>" not in first]
        if lost:
            fails.append(f"{where}: the opening sentence does not name {lost}")
        inside = list(need)
        for t, s in stages:
            if a < t * W.FPS < b:
                inside += [n for n in PR.people(s, look) if n not in inside]
        for n in inside:
            at = body.find(f"<Subject {n}>")
            if at < 0:
                fails.append(f"{where}: <Subject {n}> is on screen but not in the text")
            elif look[n] not in body[at:at + len(look[n]) + 20] and f"<Subject {n}> is {look[n]}" not in body:
                fails.append(f"{where}: <Subject {n}> appears without hair / face / clothes")
        bad = [x for x in STAMP.findall(body) if float(x) > (b - a) / W.FPS + 0.05]
        if bad:
            fails.append(f"{where}: times after the block's end: {bad}")
        if PR.has_stage(body) or W.TIME_MARK.search(body):
            fails.append(f"{where}: a time mark was left in the text")
    return fails, count


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    here = os.path.dirname(os.path.abspath(__file__))
    pack = argv[argv.index("--pack") + 1] if "--pack" in argv else os.path.abspath(os.path.join(here, "..", "..", ".."))
    if not os.path.exists(os.path.join(pack, "h3md_presence.py")):
        print(f"H3MD Director 0.7.1+ not found in {pack}: pass --pack <custom_nodes/ComfyUI-H3MD-Director>")
        return 2
    sys.path.insert(0, pack)
    import h3md_autosplit as AS
    import h3md_window as W
    plan, bad = load(argv[0]), 0
    for k, seg in enumerate(plan.get("segments") or [], 1):
        fails, count = check_segment(W, AS, seg, plan.get("windowMode"), "--show" in argv)
        bad += len(fails)
        print(f"segment {k}: {int(seg['length'])} frames, {count} blocks checked, " + ("OK" if not fails else f"{len(fails)} problem(s)"))
        for f in fails:
            print("  FAIL", f)
    print("RESULT:", "PASS (text only; check times and places on the source frames)" if not bad else f"FAIL ({bad})")
    return 1 if bad else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
