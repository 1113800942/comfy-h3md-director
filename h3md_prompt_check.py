# -*- coding: utf-8 -*-
"""Prompt format check on plan import (0.6.7).

Only the two layers every user shares:
  1. the official MiniMax H3 prompt format (h3-prompt-writing: six fields / base fields, labels, shot times)
  2. the H3MD Director rules (skills/h3md-prompt: times from the shot start, inside the shot length, locked audio)
Task skills (dance, fight, ...) are NOT checked here: the Director cannot know which ones the writer had, so the
writer checks those before handing the plan over.

Nothing is changed or blocked; the import dialog lists the findings and offers a message to give back to the AI.
"""
from __future__ import annotations

import re

try:
    from . import h3md_window as WIN
except ImportError:   # loaded as a plain module (tests, the skill's check tool)
    import h3md_window as WIN

FULL_FIELDS = ("subject_definitions:", "summary:", "retention_analysis:", "detailed_description:",
               "overall_soundscape:", "non_diegetic_music:")
BASE_FIELDS = ("integrated_multimodal_description:", "overall_soundscape:", "non_diegetic_music:")
CONT_WORDS = ("continuing from the previous", "continues from the previous", "previous shot", "previous segment",
              "previous clip")
LABEL_RE = re.compile(r"<(Subject|Picture|Video|Audio) (\d+)>")
TIME_RE = re.compile(r"\bAt (\d{1,2}):(\d{2}(?:\.\d+)?)")
SHOT_RE = re.compile(r"\[Shot (\d+)\]")
# the task type tag: "[reference generation + audio reuse]" - normally first; the Remake style (Keyframe Assemble)
# puts it after "The target video is an edited version of <Video 1>.", so it may stand anywhere in the summary
PREFIX_RE = re.compile(r"\[[a-z][a-z \-]*(?:\s*\+\s*[a-z][a-z \-]*)*\]")
CUT_RE = re.compile(r"\[Shot (\d+)\]\s*At (\d{1,2}):(\d{2}(?:\.\d+)?)")


def _fields(p: str, names) -> dict | None:
    pos = [p.find(n) for n in names]
    if -1 in pos or pos != sorted(pos):
        return None
    out = {}
    for i, n in enumerate(names):
        end = pos[i + 1] if i + 1 < len(names) else len(p)
        out[n[:-1]] = p[pos[i] + len(n):end]
    return out


def window_length(plan: dict) -> int:
    """Frames of one low-res window when the plan has seamless long video (window mode) on, else 0."""
    wm = WIN.normalize_window_mode(plan.get("windowMode")) if isinstance(plan, dict) else None
    return int(wm["length"]) if wm else 0


def check_segment(seg: dict, fps: int = 24, window_len: int = 0) -> list:
    """Findings for one shot: [{"code", "msg" (English), "args"}].  An empty prompt is not reported (plans may be filled in later).
    window_len: window_length(plan); 0 = the plan is not in window mode."""
    p = str(seg.get("prompt") or "")
    if not p.strip():
        return []
    out = []

    def add(code, msg, **args):
        out.append({"code": code, "msg": msg, "args": args})

    has_media = bool(seg.get("images") or seg.get("videos") or seg.get("audios") or seg.get("refmods"))
    full = _fields(p, FULL_FIELDS)
    base = _fields(p, BASE_FIELDS) if full is None else None
    # ---- layer 1: official H3 format
    if full is None and base is None:
        want = "the six fields subject_definitions / summary / retention_analysis / detailed_description / " \
               "overall_soundscape / non_diegetic_music" if has_media else \
               "integrated_multimodal_description / overall_soundscape / non_diegetic_music"
        add("fmt_missing", f"[H3 format] not in the official H3 format: needs {want}, in this order",
            full=bool(has_media))
        body = p
    elif full is not None:
        if not PREFIX_RE.search(full["summary"]):
            add("no_prefix", "[H3 format] summary has no task type in square brackets, "
                "e.g. [reference generation + audio reuse]")
        used = {f"<{k} {n}>" for k, n in LABEL_RE.findall(p)}
        for lab in sorted(used):
            if lab.startswith(("<Subject", "<Audio")):
                if lab not in full["subject_definitions"]:
                    add("no_def", f"[H3 format] {lab} is used but has no line in subject_definitions", label=lab)
                if lab not in full["retention_analysis"]:
                    add("no_ret", f"[H3 format] {lab} has no line in retention_analysis", label=lab)
        body = full["detailed_description"]
    else:
        body = base["integrated_multimodal_description"]
    shots = [int(x) for x in SHOT_RE.findall(body)]
    if shots and shots != list(range(1, len(shots) + 1)):
        add("shot_numbers", f"[H3 format] shots are not numbered [Shot 1], [Shot 2], ... in order (found {shots})",
            found=", ".join(str(s) for s in shots))
    m1 = re.search(r"\[Shot 1\]\s*At \d", body)
    if m1:
        add("shot1_time", "[H3 format] [Shot 1] must not have a time; only later shots start with 'At MM:SS.mmm'")
    for m in re.finditer(r"\[Shot (\d+)\](?!\s*At \d)", body):
        if int(m.group(1)) > 1:
            add("shot_no_time", f"[H3 format] [Shot {m.group(1)}] does not start with its cut time 'At MM:SS.mmm'",
                n=int(m.group(1)))
    # ---- layer 2: H3MD Director rules
    # every "At MM:SS" must lie inside this shot; the cut times of [Shot 2..N] must rise (a separate lyrics
    # timeline after the action timeline is fine, so plain "At" times are not checked for order)
    times = [int(a) * 60 + float(b) for a, b in TIME_RE.findall(body)]
    cuts = [int(a) * 60 + float(b) for _, a, b in CUT_RE.findall(body)]
    length = seg.get("length")
    if any(b <= a for a, b in zip(cuts, cuts[1:])):
        tl = ", ".join(f"{t:.2f}" for t in cuts)
        add("times_order", f"[H3MD] the cut times of the shots do not rise: {tl} s", times=tl)
    if isinstance(length, int) and length > 0:
        dur = length / float(fps or 24)
        late = [t for t in times if t >= dur]
        if late:
            add("time_late", f"[H3MD] time {late[0]:.2f} s is past the end of this shot ({dur:.2f} s); "
                "times count from the start of this shot", t=f"{late[0]:.2f}", dur=f"{dur:.2f}")
    if window_len and isinstance(length, int) and not seg.get("windowPrompts") \
            and WIN.untimed_long_shot(p, length, window_len, bool(seg.get("videos"))):   # 0.7.3
        add("untimed_long", f"[H3MD] {WIN.UNTIMED_LONG}")
    low = p.lower()
    if int(seg.get("overlapIn") or 0) > 0:
        for w in CONT_WORDS:
            if w in low:
                add("cont_words", f"[H3MD] continued shot says '{w}': H3MD adds the continuity sentence itself; "
                    "describe the carried-over state in plain words instead", words=w)
                break
    locked = [a for a in seg.get("audios") or [] if isinstance(a, dict) and a.get("mode") == "locked"]
    if locked and full is not None and "<Audio" in full["retention_analysis"] \
            and "fully_copy" not in full["retention_analysis"] and "partially_copy" not in full["retention_analysis"]:
        add("locked_no_copy", "[H3MD] the shot has a locked audio file, but retention_analysis has no fully_copy / partially_copy")
    return out


def check_plan_prompts(plan: dict) -> list:
    """[{"shot": n, "msg": text}, ...] for the whole plan."""
    res = []
    fps = int(plan.get("fps") or 24)
    win = window_length(plan)
    for i, s in enumerate(plan.get("segments") or [], 1):
        if isinstance(s, dict):
            res += [dict(f, shot=i) for f in check_segment(s, fps, win)]
    return res


def ai_message(findings: list, plan_name: str = "") -> str:
    """Text the user copies back to the AI that wrote the plan."""
    if not findings:
        return ""
    lines = [f"The H3MD Director found prompt format problems in the plan {plan_name or ''}".rstrip() + ".",
             "Please rewrite the prompts of the shots below so they follow (1) the official MiniMax H3 prompt "
             "format (h3-prompt-writing) and (2) the H3MD Director prompt rules (ComfyUI-H3MD-Director, "
             "skills/h3md-prompt/SKILL.md), plus any task skill you used (dance, fight, ...). "
             "Keep everything else in the plan unchanged and return it as a NEW plan package.",
             "Name it PLAN_<name>_<today as YYYYMMDD>_<NNN>.zip, where NNN is one higher than the highest number "
             "already used for this name (other packages may have been made since this one, e.g. ..._003 and "
             "..._004 may already exist). Never reuse an existing package name and never overwrite an old package.",
             ""]
    lines += [f"- shot {f['shot']}: {f['msg']}" for f in findings]
    return "\n".join(lines)
