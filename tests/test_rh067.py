# -*- coding: utf-8 -*-
"""0.6.7 RH: Import plan uploads media through /upload/image and only checks the plan on the server;
save nodes report the video like ComfyUI's Save Video."""
import io
import json
import os
import zipfile

import h3md_plan_io as IO
import h3md_stream_save as S

EX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "example_plans")


def _zip(name):
    z = zipfile.ZipFile(os.path.join(EX, name))
    plan = json.loads(z.read("plan.json"))
    man = json.loads(z.read("manifest.json")) if "manifest.json" in z.namelist() else {}
    media = [n for n in z.namelist() if n.startswith("media/") and not n.endswith("/")]
    return z, plan, man, media


def test_check_uploaded_matches_server_import(tmp_path):
    name = "H3MD_multiswap_3dancers_0.6.0_plan.zip"
    z, plan, man, media = _zip(name)
    # old route: unpack on this machine
    old = IO.import_plan(open(os.path.join(EX, name), "rb").read(), str(tmp_path / "a"), name)
    # new route: the browser uploaded each file; RunningHub renamed them to numbers
    uploaded = {os.path.basename(m).lower(): f"H3MD_plans/x/{k:04d}{os.path.splitext(m)[1]}" for k, m in enumerate(media)}
    new = IO.check_uploaded({"filename": name, "plan": plan, "manifest": man, "uploaded": uploaded, "ignored": []},
                            str(tmp_path / "b"))
    assert new["ok"] and new["problems"] == [], new["problems"]   # uploaded files count as present
    assert new["prompt_check"] == old["prompt_check"]
    po, pn = json.loads(old["plan_json"]), json.loads(new["plan_json"])
    files_old = [it["file"] for k in IO.KINDS for it in po["media"].get(k) or []]
    files_new = [it["file"] for k in IO.KINDS for it in pn["media"].get(k) or []]
    assert len(files_old) == len(files_new)
    assert all(f.startswith("H3MD_plans/x/") for f in files_new)
    # the same zip member ended up behind the same plan entry
    back = {v: k for k, v in uploaded.items()}
    assert [back[f] for f in files_new] == [os.path.basename(f).lower() for f in files_old]
    assert new["folder"] == "H3MD_plans/x"


def test_check_uploaded_reports_missing_and_rejects_bad_paths(tmp_path):
    z, plan, man, media = _zip("H3MD_multiswap_3dancers_0.6.0_plan.zip")
    out = IO.check_uploaded({"filename": "p.zip", "plan": plan, "manifest": man, "uploaded": {}}, str(tmp_path))
    assert any(p.startswith("missing file:") for p in out["problems"])
    try:
        IO.check_uploaded({"plan": plan, "uploaded": {"a.png": "../evil.png"}}, str(tmp_path))
        assert False, "bad path accepted"
    except ValueError:
        pass


def test_standard_ui_like_save_video():
    ui = S.standard_ui({"h3md_cache_dir": ["c"]}, "H3MD_00001_.mp4", "video", "output", "video/h264-mp4")
    assert ui["images"] == [{"filename": "H3MD_00001_.mp4", "subfolder": "video", "type": "output"}]
    assert ui["animated"] == [True] and ui["h3md_cache_dir"] == ["c"]
    # outside output/temp (custom folder) or a png sequence: nothing to report
    assert "images" not in S.standard_ui({}, "x.mp4", None, "output", "video/h264-mp4")
    assert "images" not in S.standard_ui({}, "seq", "video", "output", "image/png-sequence")
