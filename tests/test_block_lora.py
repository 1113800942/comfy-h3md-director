"""0.6.7 per-block LoRA tables (H3MD Director Advance): plan format, run-group breaks, deltas, cache keys."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import h3md_fixtures  # noqa: E402,F401
import h3md_block_lora as BL  # noqa: E402
import h3md_cache as C  # noqa: E402
import h3md_director as D  # noqa: E402

DANCE = {"low": [{"lora": "dance.safetensors", "strength": 0.9}], "high": [{"lora": "dance.safetensors", "strength": 0.45}]}
ORBIT = {"low": [{"lora": "orbit.safetensors", "strength": 0.8}], "high": []}


def _plan(window=True, tables=(None, None, None), overlaps=(0, 0, 0)):
    segs = []
    for i, t in enumerate(tables):
        s = {"length": 243, "overlapIn": overlaps[i], "prompt": f"Duration: 10.12 s (243 frames).\\n\\nshot {i}"}
        if t is not None:
            s["loras"] = t
        segs.append(s)
    raw = {"version": 1, "fps": 24, "width": 1088, "height": 1920, "segments": segs, "media": {}}
    if window:
        raw["windowMode"] = {"length": 243, "highLength": 175, "highOverlap": 22}
    return raw


def test_normalize_forms():
    a = BL.normalize(DANCE, 1)
    assert a["low"][0] == {"lora": "dance.safetensors", "strength": 0.9, "on": True}
    b = BL.normalize([{"lora": "x.safetensors", "strength": 0.8, "pass": "both"},
                      {"lora": "y.safetensors", "strength": 0.5, "pass": "high"}], 1)   # GitHub issue form
    assert [r["lora"] for r in b["low"]] == ["x.safetensors"]
    assert [r["lora"] for r in b["high"]] == ["x.safetensors", "y.safetensors"]
    assert BL.normalize(None) is None


def test_old_plans_unchanged():
    plan = D.parse_plan(_plan(True), 1088, 1920, True)
    assert all("loras" not in s for s in plan["segments"])
    assert len(plan["segments"]) == 1          # one group, as before


def test_window_group_breaks_on_lora_change():
    plan = D.parse_plan(_plan(True, (DANCE, DANCE, ORBIT)), 1088, 1920, True)
    segs = plan["segments"]
    assert len(segs) == 2, [s.get("shotRange") for s in segs]
    assert segs[0]["shotRange"] == [0, 1] and segs[1]["shotRange"] == [2, 2]
    assert BL.signature(segs[0]["loras"]) == BL.signature(BL.normalize(DANCE))
    assert any("uses other LoRAs" in n for n in plan["notes"])


def test_same_table_stays_one_group():
    plan = D.parse_plan(_plan(True, (DANCE, DANCE, DANCE)), 1088, 1920, True)
    assert len(plan["segments"]) == 1


def test_segment_mode_keeps_tables():
    plan = D.parse_plan(_plan(False, (DANCE, None, ORBIT)), 1088, 1920, True)
    assert "loras" in plan["segments"][0] and "loras" not in plan["segments"][1]


def test_delta_turns_panel_into_table():
    panel = [{"lora": "combat_renamed.safetensors", "name": "combat.safetensors", "strength": 0.7},
             {"lora": "vbvr.safetensors", "strength": 1.0}]
    wanted = [{"lora": "combat.safetensors", "strength": 0.5},       # official name -> the renamed file
              {"lora": "vbvr.safetensors", "strength": 1.0, "on": False},
              {"lora": "orbit.safetensors", "strength": 0.8}]
    d = dict(BL.delta(panel, wanted))
    assert d == {"combat_renamed.safetensors": -0.2, "vbvr.safetensors": -1.0, "orbit.safetensors": 0.8}, d
    assert BL.delta(panel, [{"lora": "combat_renamed.safetensors", "strength": 0.7},
                            {"lora": "vbvr.safetensors", "strength": 1.0}]) == []
    # override semantics: film LoRAs the shot does not list keep the film value
    assert BL.delta(panel, [{"lora": "orbit.safetensors", "strength": 0.8}]) == [("orbit.safetensors", 0.8)]


def test_off_row_counts_and_empty_table_is_film():
    off = BL.normalize({"low": [{"lora": "vbvr.safetensors", "strength": 1.0, "on": False}]})
    assert BL.signature(off) != BL.signature(None)
    assert BL.normalize({"low": [], "high": []}) is None
    plan = D.parse_plan(_plan(True, (None, {"low": [], "high": []}, None)), 1088, 1920, True)
    assert len(plan["segments"]) == 1


def test_cache_signature_only_for_tables():
    p_old = D.parse_plan(_plan(False), 1088, 1920, True)
    assert "loras" not in C.segment_signature(p_old, 0)
    p_new = D.parse_plan(_plan(False, (DANCE, None, None)), 1088, 1920, True)
    assert "loras" in C.segment_signature(p_new, 0) and "loras" not in C.segment_signature(p_new, 1)
    p_new2 = D.parse_plan(_plan(False, (ORBIT, None, None)), 1088, 1920, True)
    assert C.segment_signature(p_new, 0) != C.segment_signature(p_new2, 0)
    assert C.segment_signature(p_new, 1) == C.segment_signature(p_new2, 1)


def test_segment_sig():
    assert BL.segment_sig({"low": [1]}, {}) == {"low": [1]}
    s = BL.segment_sig({"low": [1]}, {"loras": BL.normalize(ORBIT)})
    assert s["low"] == [1] and s["block_low"] == [("orbit.safetensors", 0.8)] and s["block_high"] == []


def test_trigger_from_metadata():
    assert BL.trigger_from_metadata({"modelspec.trigger_phrase": " h3dnc "}) == "h3dnc"
    assert BL.trigger_from_metadata({"ss_tag_frequency": "{...}"}) is None   # caption tags are not triggers


def test_safetensors_header(tmp_path):
    import json as _j
    import struct
    head = _j.dumps({"__metadata__": {"trigger_words": "orbit cam"}}).encode()
    p = tmp_path / "x.safetensors"
    p.write_bytes(struct.pack("<Q", len(head)) + head)
    assert BL.trigger_from_metadata(BL._metadata(str(p))) == "orbit cam"


def test_initial_plan_package(tmp_path, monkeypatch):
    """0.6.7: H3MD Initial Plan -> output/H3MD_plans/<name>_initial_plan_<date>_<NNN>.zip with plan.json,
    initial_plan.json (blocks with their media + ON LoRAs) and README_for_AI.md; never overwritten."""
    import json as _j
    import zipfile
    import folder_paths
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "bg.png").write_bytes(b"\x89PNG fake")
    monkeypatch.setattr(folder_paths, "get_output_directory", lambda: str(tmp_path / "out"))
    monkeypatch.setattr(folder_paths, "get_input_directory", lambda: str(tmp_path / "in"))
    plan = {"version": 1, "fps": 24, "width": 1088, "height": 1920, "globalPrompt": "r64",
            "media": {"images": [{"id": "bg", "file": "bg.png"}], "videos": [], "audios": []},
            "segments": [{"length": 124, "overlapIn": 0, "prompt": "dance", "images": ["bg"]},
                         {"length": 124, "overlapIn": 0, "prompt": "orbit", "loras": ORBIT}]}
    body = {"name": "my film", "plan": plan, "blocks": [
        {"block": 1, "existingPrompt": "dance", "images": ["bg"], "loras": {"low": [], "high": []}, "changes": None},
        {"block": 2, "existingPrompt": "orbit", "images": [], "loras": {"low": [{"lora": "orbit.safetensors", "strength": 0.8}],
                                                             "high": []}, "changes": ORBIT}]}
    r1 = BL.save_initial_plan(body)
    r2 = BL.save_initial_plan(body)
    assert os.path.basename(r1["path"]).startswith("INIT_my_film_") and r1["path"].endswith("_001.zip")
    assert r2["path"].endswith("_002.zip")
    with zipfile.ZipFile(r1["path"]) as z:
        names = z.namelist()
        assert "initial_plan.json" in names and "README_for_AI.md" in names and "plan.json" in names
        assert any(n.endswith("bg.png") for n in names)
        ini = _j.loads(z.read("initial_plan.json"))
        packed = _j.loads(z.read("plan.json"))
    # 0.6.7 (user 22:39): the initial plan is clean - no prompt text anywhere (old prompts could be left over)
    assert all(s.get("prompt", "") == "" for s in packed["segments"])
    assert all("existingPrompt" not in b and "note" not in b for b in ini["blocks"])
    assert plan["segments"][0]["prompt"] == "dance"   # the Director's own plan is not touched
    assert ini["blocks"][1]["changes"] == ORBIT and "orbit.safetensors" in ini["loraInfo"]
    assert ini["loraInfo"]["orbit.safetensors"].get("missing") is True   # not installed here: listed, not fatal
    # 0.6.91: the same package goes back to the page for the browser download (RunningHub: the saved copy is out of reach)
    with open(r1["path"], "rb") as f:
        assert r1["_data"] == f.read()


def test_hidden_row_is_off_and_kept():
    import h3md_block_lora as BL
    out = BL.normalize({"low": [{"lora": "a.safetensors", "strength": 0.7, "on": True, "hidden": True}], "high": []})
    assert out["low"][0]["on"] is False and out["low"][0]["hidden"] is True

