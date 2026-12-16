# -*- coding: utf-8 -*-
"""0.7.3: hint for a window-mode shot longer than one window without timed actions (rendering untouched)."""
import json

import h3md_fixtures  # noqa: F401
import h3md_director as D
import h3md_prompt_check as PC
import h3md_window as WIN

HEAD = "subject_definitions:\n<Subject 1> is a woman.\n\nsummary:\n[reference generation] A woman.\n\n" \
       "retention_analysis:\n<Subject 1>: fully_preserved.\n\ndetailed_description:\n"
TAIL = "\n\noverall_soundscape:\nwind.\n\nnon_diegetic_music:\nN/A"
UNTIMED = HEAD + "She walks. Then she sits down. Finally she dances." + TAIL
TIMED = HEAD + "A park. [1s] She walks. [12s] She sits down. [22s] She dances." + TAIL
RANGES = HEAD + "0-8s: she walks. 8-16s: she sits down." + TAIL
CLOCK = HEAD + "[Shot 1] She walks. [Shot 2] At 00:12.000, she sits down." + TAIL
OUTSIDE = UNTIMED.replace("wind.", "[8s] wind.")
KEY = "without timed actions"


def plan(prompt, length=719, window=True, **seg):
    p = {"version": 1, "width": 1920, "height": 1088, "segments": [dict({"length": length, "overlapIn": 0, "prompt": prompt}, **seg)],
         "media": {"images": [], "videos": [{"id": "v", "file": "v.mp4", "duration": 29.958, "hasAudio": False}], "audios": []}}
    if window:
        p["windowMode"] = window
    return p


def noted(p):
    return [n for n in D.parse_plan(json.dumps(p))["notes"] if KEY in n]


def checked(p):
    return [f for f in PC.check_plan_prompts(p) if f["code"] == "untimed_long"]


def test_long_untimed_shot_is_pointed_out_once_everywhere():
    for text in (UNTIMED, RANGES, OUTSIDE):
        assert len(noted(plan(text))) == 1 and len(checked(plan(text))) == 1
    parsed = D.parse_plan(json.dumps(plan(UNTIMED)))
    info = D.build_plan_info(parsed, probe_audio=lambda f: False, exists=lambda f: True)
    assert KEY in info.split("WARNINGS")[1].split("INFO")[0]
    assert "[8s]" in PC.ai_message(checked(plan(UNTIMED)))


def test_quiet_when_it_does_not_apply():
    for p in (plan(TIMED), plan(CLOCK), plan(UNTIMED, length=243), plan(UNTIMED, window=None),
              plan(UNTIMED, videos=[{"id": "v"}]),
              plan(UNTIMED, windowPrompts=[{"at": 0, "prompt": "a"}, {"at": 10, "prompt": "b"}])):
        assert not noted(p) and not checked(p)


def test_words_keep_their_own_message():
    notes = D.parse_plan(json.dumps(plan(HEAD + "From 3 to 9 seconds she walks." + TAIL)))["notes"]
    assert any("times written in words" in n for n in notes) and not any(KEY in n for n in notes)


def test_plan_itself_unchanged(monkeypatch):
    a = D.parse_plan(json.dumps(plan(UNTIMED)))
    monkeypatch.setattr(WIN, "untimed_long_shot", lambda *x: False)
    b = D.parse_plan(json.dumps(plan(UNTIMED)))
    a.pop("notes"), b.pop("notes")
    assert a == b
