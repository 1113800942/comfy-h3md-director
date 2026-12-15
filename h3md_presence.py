"""Who is on screen: person-swap prompts cut into blocks (0.7.1, 2026-12-14).

A long shot is cut into blocks by the Director: auto-split parts (by tokens, so the cuts depend on the GPU), low-res
windows (243 frames) and high-res windows (175 frames).  Each block is encoded with its own text only.  A swap keeps a
person only where the text says who he is, at the place he appears (run 2026-12-14 H3MD_00361: the opening list had
every face, the later sentences only '<Subject 1>' - the high-res windows drew the source face again).

The writer marks who is on screen, once per change, in detailed_description:
    [0s stage] <Subject 2> is on the left, facing <Subject 4>; <Subject 1> is behind them on the right.
A stage mark holds until the next one.  Its text runs to the next mark.  Everyone it names is on screen, nobody else.

Interface (pure text, no torch / ComfyUI):
    has_stage(prompt)            is this a stage prompt (no stage mark = nothing in this module runs)
    take_stages(body, marks)     body without the stage marks + [(seconds, text)]
    looks(prompt)                {subject number: 'a young man with short black hair ..., wearing ...'}
    compose(...)                 the detailed_description body of one block
    fix_video_seconds(text, s)   '<Video 1> is the complete 15.8-second ...' -> the block's own length
"""
from __future__ import annotations

import re

STAGE_MARK = re.compile(r"\[\s*(\d+(?:\.\d+)?)\s*s\s+stage\s*\]", re.I)
SUBJECT = re.compile(r"<Subject (\d+)>")
_PICTURES = re.compile(r"\s*(?:\b(?:from|shown in|in|of)\s+)?<Picture \d+>(?:\s*\([^)]*\))?"
                       r"(?:\s*(?:,|and)\s*<Picture \d+>(?:\s*\([^)]*\))?)*")
_VIDEO_SECONDS = re.compile(r"(<Video \d+> is the complete )\d+(?:\.\d+)?(-second)")
STEADY = "The same people stay in view and keep moving as in the reference through this part."


def has_stage(prompt) -> bool:
    return bool(STAGE_MARK.search(prompt or ""))


def take_stages(body: str, other_mark):
    """(body without stage marks and their text, [(seconds, text)] in time order).  other_mark = the regex of the
    action / cut marks: a stage text also ends there."""
    marks = list(STAGE_MARK.finditer(body))
    ends = sorted([m.start() for m in marks] + [m.start() for m in other_mark.finditer(body)] + [len(body)])
    stages, out, at = [], [], 0
    for m in marks:
        end = next(e for e in ends if e >= m.end())
        text = " ".join(body[m.end():end].split())
        if text:
            stages.append((float(m.group(1)), text))
        out.append(body[at:m.start()])
        at = end
    out.append(body[at:])
    return "".join(out), sorted(stages, key=lambda s: s[0])


def looks(prompt: str) -> dict:
    """Appearance of every replaced person, from the subject_definitions lines that name a <Picture N>."""
    out = {}
    head = re.search(r"(?ms)^\s*subject_definitions\s*:(.*?)(?=^\s*(?:summary|retention_analysis|detailed_description)\s*:)",
                     prompt or "")
    for line in (head.group(1) if head else "").splitlines():
        m = re.match(r"\s*<Subject (\d+)>\s+is\s+(.*)", line)
        if not m or "<Picture " not in line:
            continue
        text = re.split(r",?\s*\breplacing\b|;", m.group(2), maxsplit=1)[0]
        text = re.sub(r"\s+,", ",", " ".join(_PICTURES.sub("", text).split())).strip(" .,")
        if text:
            out[int(m.group(1))] = text
    return out


def people(text: str, look: dict) -> list:
    """Replaced people named in a text, in order, once each."""
    out = []
    for x in SUBJECT.findall(text or ""):
        if int(x) in look and int(x) not in out:
            out.append(int(x))
    return out


def describe(text: str, look: dict, seen: set) -> str:
    """Write each person's appearance behind his first mention, unless he is already in `seen` (updated)."""
    tail = []
    for n in people(text, look):
        if n in seen:
            continue
        seen.add(n)
        tag = f"<Subject {n}>"
        m = re.search(re.escape(tag) + r"(?!['’]s)", text)
        if m is None:                       # only "<Subject 5>'s hand": say who it is in a sentence of its own
            tail.append(f"{tag} is {look[n]}.")
            continue
        nxt = text[m.end():m.end() + 1]
        text = text[:m.end()] + f", {look[n]}" + ("" if nxt in ".,;:" else ",") + text[m.end():]
    return " ".join([text] + tail)


def _low(t: str) -> str:
    return t[:1].lower() + t[1:]


def compose(stages, acts, look, common, shot, a, b, lo, hi, origin=0, fps=24):
    """Body of the block of frames [a, b).  Opens with the stage in force at its first frame, then the shared text,
    then in time order every later stage change of the WHOLE block and the actions of its own span [lo, hi) (an action
    belongs to one block, who is on screen to all).  Times count from the block's first frame.  A person is described
    where he first appears in the block and again when he comes back.  (body, number of actions)"""
    start = max(a, origin)
    frame = lambda sec: origin + sec * fps   # noqa: E731
    held = [s for s in stages if frame(s[0]) <= start + 0.5]
    first = held[-1] if held else stages[0]
    seen = set()
    out = [describe(first[1], look, seen)]
    on = set(people(first[1], look))
    out += [x for x in (common, shot) if x]
    later = [(frame(s), 0, t) for s, t in stages if start + 0.5 < frame(s) < b]
    mine = [(frame(s), 1, t) for s, t in acts if lo <= frame(s) < hi and t]
    for f, kind, text in sorted(later + mine, key=lambda e: (e[0], e[1])):
        if kind == 0:
            on = set(people(text, look))
            seen &= on                      # whoever left is described again when he is back
        out.append(f"At about {max(0.0, (f - a) / fps):.1f} s into this part, {_low(describe(text, look, seen))}")
    if not later and not mine:
        out.append(STEADY)
    return " ".join(out), len(mine)


def fix_video_seconds(text: str, seconds: float) -> str:
    return _VIDEO_SECONDS.sub(lambda m: f"{m.group(1)}{seconds:.3f}{m.group(2)}", text or "")
