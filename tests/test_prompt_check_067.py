# -*- coding: utf-8 -*-
"""0.6.7 prompt format check on plan import (official H3 + H3MD layers only)."""
import h3md_prompt_check as PC

GOOD = """subject_definitions:
<Subject 1> is the man in <Picture 1>.
<Audio 1> is the song track.

summary:
[reference generation + audio reuse] <Subject 1> dances in a park.

retention_analysis:
<Subject 1> (appears in [Shot 1]): fully_preserved - face and clothes kept.
<Audio 1>: fully_copy - reused as the complete audio.

detailed_description:
Live-action footage. [Shot 1] A static medium shot of <Subject 1>. At 00:02.000 he claps. [Shot 2] At 00:03.500, the camera cuts to a close-up.

overall_soundscape:
The copied <Audio 1> track only.

non_diegetic_music:
<Audio 1> is reused as the complete score.
"""

SEG = {"length": 124, "overlapIn": 0, "images": ["a"], "audios": [{"id": "s", "mode": "locked"}]}


def msgs(s):
    return [f["msg"] for f in PC.check_segment(s)]


def seg(prompt, **kw):
    d = dict(SEG, prompt=prompt)
    d.update(kw)
    return d


def test_good_prompt_passes():
    assert msgs(seg(GOOD)) == []


def test_empty_prompt_not_reported():
    assert msgs(seg("")) == []


def test_free_text_flagged():
    out = msgs(seg("a man dances in a park"))
    assert len(out) == 1 and "official H3 format" in out[0] and "six fields" in out[0]


def test_base_format_without_media_ok():
    p = "integrated_multimodal_description: [Shot 1] A man waves.\n\noverall_soundscape: wind.\n\nnon_diegetic_music: N/A"
    assert msgs({"length": 124, "overlapIn": 0, "prompt": p}) == []


def test_old_plan_002_style_issues():
    p = GOOD.replace("[reference generation + audio reuse] ", "").replace("<Audio 1> is the song track.\n", "")
    out = " | ".join(msgs(seg(p)))
    assert "task type in square brackets" in out and "<Audio 1> is used but has no line in subject_definitions" in out


def test_times():
    p = GOOD.replace("At 00:02.000", "At 00:06.000")   # past 124 f = 5.17 s
    assert any("past the end" in x for x in msgs(seg(p)))
    p1 = GOOD.replace("the camera cuts to a close-up.", "the camera cuts to a close-up. [Shot 3] At 00:01.000, a wide shot.")
    assert any("do not rise" in x for x in msgs(seg(p1)))
    # a separate lyrics timeline after the actions is fine
    p4 = GOOD.replace("At 00:02.000 he claps.", "At 00:02.000 he claps. At 00:01.000 he sings.")
    assert not any("rise" in x for x in msgs(seg(p4)))
    p2 = GOOD.replace("[Shot 1] A static", "[Shot 1] At 00:00.500 A static")
    assert any("[Shot 1] must not have a time" in x for x in msgs(seg(p2)))
    p3 = GOOD.replace("[Shot 2] At 00:03.500, the camera", "[Shot 2] The camera")
    assert any("does not start with its cut time" in x for x in msgs(seg(p3)))


def test_continuation_words_and_locked_audio():
    p = GOOD.replace("Live-action footage.", "Continuing from the previous shot, live-action footage.")
    assert any("continuity sentence" in x for x in msgs(seg(p, overlapIn=39)))
    assert not any("continuity sentence" in x for x in msgs(seg(p, overlapIn=0)))
    p2 = GOOD.replace("fully_copy", "reference")
    assert any("fully_copy" in x for x in msgs(seg(p2)))


def test_plan_and_message():
    plan = {"fps": 24, "segments": [seg(GOOD), seg("free text")]}
    f = PC.check_plan_prompts(plan)
    assert [x["shot"] for x in f] == [2]
    msg = PC.ai_message(f, "PLAN_X_20261129_001")
    assert "PLAN_X_20261129_001" in msg and "h3-prompt-writing" in msg and "- shot 2:" in msg
    assert "NEW plan package" in msg and "one higher than the highest number" in msg and "never overwrite" in msg
    assert PC.ai_message([]) == ""
    assert f[0]["code"] == "fmt_missing" and f[0]["args"] == {"full": True}


def test_remake_style_prefix_ok():
    p = GOOD.replace("[reference generation + audio reuse] <Subject 1>", "The target video is an edited version of <Video 1>. [video editing + reference generation + audio reuse] <Subject 1>")
    assert not any("task type" in x for x in msgs(seg(p)))
