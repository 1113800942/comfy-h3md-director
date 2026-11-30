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

FULL_FIELDS = ("subject_definitions:", "summary:", "retention_analysis:", "detailed_description:",
               "overall_soundscape:", "non_diegetic_music:")
BASE_FIELDS = ("integrated_multimodal_description:", "overall_soundscape:", "non_diegetic_music:")
CONT_WORDS = ("continuing from the previous", "continues from the previous", "previous shot", "previous segment",
              "previous clip")
LABEL_RE = re.compile(r"<(Subject|Picture|Video|Audio) (\d+)>")
TIME_RE = re.compile(r"\bAt (\d{1,2}):(\d{2}(?:\.\d+)?)")
SHOT_RE = re.compile(r"\[Shot (\d+)\]")
PREFIX_RE = re.compile(r"summary:\s*\[[A-Za-z][A-Za-z \-]*(?:\s*\+\s*[A-Za-z][A-Za-z \-]*)*\]")


def _fields(p: str, names) -> dict | None:
    pos = [p.find(n) for n in names]
    if -1 in pos or pos != sorted(pos):
        return None
    out = {}
    for i, n in enumerate(names):
        end = pos[i + 1] if i + 1 < len(names) else len(p)
        out[n[:-1]] = p[pos[i] + len(n):end]
    return out


def check_segment(seg: dict, fps: int = 24) -> list:
    """Findings for one shot (strings).  An empty prompt is not reported (plans may be filled in later)."""
    p = str(seg.get("prompt") or "")
    if not p.strip():
        return []
    out = []
    has_media = bool(seg.get("images") or seg.get("videos") or seg.get("audios") or seg.get("refmods"))
    full = _fields(p, FULL_FIELDS)
    base = _fields(p, BASE_FIELDS) if full is None else None
    # ---- layer 1: official H3 format
    if full is None and base is None:
        want = "the six fields subject_definitions / summary / retention_analysis / detailed_description / " \
               "overall_soundscape / non_diegetic_music" if has_media else \
               "integrated_multimodal_description / overall_soundscape / non_diegetic_music"
        out.append(f"[H3 format] not in the official H3 format: needs {want}, in this order")
        body = p
    elif full is not None:
        if not PREFIX_RE.search("summary:" + full["summary"].lstrip()):
            out.append("[H3 format] summary does not start with a task type in square brackets, "
                       "e.g. [reference generation + audio reuse]")
        used = {f"<{k} {n}>" for k, n in LABEL_RE.findall(p)}
        for lab in sorted(used):
            if lab.startswith(("<Subject", "<Audio")):
                if lab not in full["subject_definitions"]:
                    out.append(f"[H3 format] {lab} is used but has no line in subject_definitions")
                if lab not in full["retention_analysis"]:
                    out.append(f"[H3 format] {lab} has no line in retention_analysis")
        body = full["detailed_description"]
    else:
        body = base["integrated_multimodal_description"]
    shots = [int(x) for x in SHOT_RE.findall(body)]
    if shots and shots != list(range(1, len(shots) + 1)):
        out.append(f"[H3 format] shots are not numbered [Shot 1], [Shot 2], ... in order (found {shots})")
    m1 = re.search(r"\[Shot 1\]\s*At \d", body)
    if m1:
        out.append("[H3 format] [Shot 1] must not have a time; only later shots start with 'At MM:SS.mmm'")
    for m in re.finditer(r"\[Shot (\d+)\](?!\s*At \d)", body):
        if int(m.group(1)) > 1:
            out.append(f"[H3 format] [Shot {m.group(1)}] does not start with its cut time 'At MM:SS.mmm'")
    # ---- layer 2: H3MD Director rules
    times = [int(a) * 60 + float(b) for a, b in TIME_RE.findall(body)]
    length = seg.get("length")
    if times and times != sorted(times):
        out.append(f"[H3MD] times are not in order: {', '.join(f'{t:.2f}' for t in times)} s")
    if isinstance(length, int) and length > 0:
        dur = length / float(fps or 24)
        late = [t for t in times if t >= dur]
        if late:
            out.append(f"[H3MD] time {late[0]:.2f} s is past the end of this shot ({dur:.2f} s); "
                       "times count from the start of this shot")
    low = p.lower()
    if int(seg.get("overlapIn") or 0) > 0:
        for w in CONT_WORDS:
            if w in low:
                out.append(f"[H3MD] continued shot says '{w}': H3MD adds the continuity sentence itself; "
                           "describe the carried-over state in plain words instead")
                break
    locked = [a for a in seg.get("audios") or [] if isinstance(a, dict) and a.get("mode") == "locked"]
    if locked and full is not None and "<Audio" in full["retention_analysis"] \
            and "fully_copy" not in full["retention_analysis"] and "partially_copy" not in full["retention_analysis"]:
        out.append("[H3MD] the shot has a locked audio file, but retention_analysis has no fully_copy / partially_copy")
    return out


def check_plan_prompts(plan: dict) -> list:
    """[{"shot": n, "msg": text}, ...] for the whole plan."""
    res = []
    fps = int(plan.get("fps") or 24)
    for i, s in enumerate(plan.get("segments") or [], 1):
        if isinstance(s, dict):
            res += [{"shot": i, "msg": m} for m in check_segment(s, fps)]
    return res


def ai_message(findings: list, plan_name: str = "") -> str:
    """Text the user copies back to the AI that wrote the plan."""
    if not findings:
        return ""
    lines = [f"The H3MD Director found prompt format problems in the plan {plan_name or ''}".rstrip() + ".",
             "Please rewrite the prompts of the shots below so they follow (1) the official MiniMax H3 prompt "
             "format (h3-prompt-writing) and (2) the H3MD Director prompt rules (ComfyUI-H3MD-Director, "
             "skills/h3md-prompt/SKILL.md), plus any task skill you used (dance, fight, ...). "
             "Keep everything else in the plan unchanged and return it as a new PLAN_ package with the next number.",
             ""]
    lines += [f"- shot {f['shot']}: {f['msg']}" for f in findings]
    return "\n".join(lines)
