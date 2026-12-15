"""0.6.2 H3MD Ref Splice: script parsing, timeline (short dissolve transitions, long transitions -> text shots carried
by 39 frames), prompts with the right times, the Director accepts the plan, and an end-to-end splice of a small
synthetic video (frames, dissolve, audio, files)."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import h3md_fixtures  # noqa: E402,F401
import h3md_director as D  # noqa: E402
import h3md_ref_splice as S  # noqa: E402

BASIC = """subject: <Subject 1> is the fighter in black.
subject: <Subject 2> is the man in armour.
style: Realistic fight.
scene: A wide shot of an arena.
clip 4.0-6.0: they trade kicks
gap 1.5: <Subject 1> drops onto one knee, then stands up
clip 0-2: a low kick
gap 1
clip 8-9.75: a flip kick
"""


class Parse(unittest.TestCase):
    def test_items_and_keys(self):
        s = S.parse_script(BASIC)
        self.assertEqual([i["kind"] for i in s["items"]], ["clip", "gap", "clip", "gap", "clip"])
        self.assertEqual(len(s["subject"]), 2)
        self.assertEqual(s["items"][1]["sec"], 1.5)
        self.assertEqual(s["items"][3]["text"], "")
        # 22:49: words on a move are dropped (a move plays as in the source) and the report says so
        self.assertEqual(s["items"][0]["text"], "")
        self.assertTrue(any("words on a move ignored" in n for n in s["notes"]))
        self.assertEqual(S.parse_time("1:05.5"), 65.5)

    def test_errors(self):
        for bad in ("hello", "subject: x", "clip 2-2.1", "gap 1"):
            with self.assertRaises(S.SpliceError, msg=bad):
                S.parse_script(bad)

    def test_tidy(self):
        # 22:09: a reorder left every transition at the end - tidied, not refused
        s = S.parse_script("clip 8-10\nclip 6-8\nclip 0-2\ngap 1\ngap 1\n")
        self.assertEqual([i["kind"] for i in s["items"]], ["clip", "clip", "clip"])
        self.assertEqual(len(s["notes"]), 2)
        s = S.parse_script("gap 1\nclip 0-2\ngap 1\ngap 2\nclip 3-4")
        self.assertEqual([(i["kind"], i.get("sec")) for i in s["items"]], [("clip", None), ("gap", 1.0), ("clip", None)])


# the same edit with no words on the 1.5 s transition: an empty transition stays inside the shot
BASIC_EMPTY = BASIC.replace("gap 1.5: <Subject 1> drops onto one knee, then stands up", "gap 1.5")


class Timeline(unittest.TestCase):
    def test_empty_short_transitions_stay_in_one_shot(self):
        tl = S.build_timeline(S.parse_script(BASIC_EMPTY), 10.0)
        self.assertEqual(len(tl["shots"]), 1)
        s = tl["shots"][0]
        self.assertEqual(s["frames"], 48 + 36 + 48 + 24 + 42)
        self.assertEqual(s["length"], 209)
        self.assertEqual(len(tl["ops"]), s["frames"] + S.END_PAD)   # rounding up never runs past the video
        gap = tl["ops"][48:84]
        self.assertTrue(all(o[0] == "src" and abs(o[1] - (6.0 - 1 / 24)) < 1e-9 for o in gap[:4]))  # HOLD
        self.assertTrue(all(o[0] == "mix" for o in gap[4:-4]))       # then a dissolve
        self.assertEqual(gap[-4:], [("src", 0.0)] * 4)              # HOLD of the next first frame
        ws = [o[3] for o in gap[4:-4]]
        self.assertTrue(all(a < b for a, b in zip(ws, ws[1:])) and 0 < ws[0] and ws[-1] < 1)

    def test_words_make_a_text_shot(self):
        # 11-23: a transition with words is its own shot WITHOUT the reference video (the model copied the
        # placeholder inside a video shot); the stills between them are not a dissolve
        tl = S.build_timeline(S.parse_script(BASIC), 10.0)
        self.assertEqual([s["kind"] for s in tl["shots"]], ["video", "text", "video"])
        a, t, b = tl["shots"]
        self.assertEqual((a["overlap"], t["overlap"], b["overlap"]), (0, 39, 39))
        self.assertEqual((a["frames"], t["frames"], b["frames"]), (48, 36, 48 + 24 + 42))
        self.assertEqual(t["length"], 73)          # 39 + 36 = 75 -> nearest 5+17n (73), not 90: no long pause
        self.assertEqual(b["ref_start"], 48 + 39)
        held = tl["ops"][48:87]
        self.assertTrue(all(o[0] == "src" for o in held))
        self.assertEqual(held[0], ("src", 6.0 - 1 / 24))
        self.assertEqual(held[-1], ("src", 0.0))
        self.assertTrue(any(o[0] == "mix" for o in tl["ops"][87:]))   # the empty 1 s link is still a dissolve

    def test_long_transition_becomes_a_text_shot(self):
        sc = BASIC.replace("gap 1.5:", "gap 4:")
        tl = S.build_timeline(S.parse_script(sc), 10.0)
        kinds = [s["kind"] for s in tl["shots"]]
        self.assertEqual(kinds, ["video", "text", "video"])
        a, t, b = tl["shots"]
        self.assertEqual((a["overlap"], t["overlap"], b["overlap"]), (0, 39, 39))
        self.assertEqual(a["frames"], 48)
        self.assertEqual(t["frames"], 96)
        self.assertEqual(t["length"], 141)         # 39 + 96 = 135 -> nearest 5+17n
        # the next video shot starts after 39 still frames: its carried frames read them
        self.assertEqual(b["ref_start"], 48 + 39)
        self.assertTrue(all(o[0] == "src" for o in tl["ops"][48:87]))
        self.assertEqual(tl["ops"][b["ref_start"]], ("src", 0.0))

    def test_clip_past_the_end(self):
        with self.assertRaises(S.SpliceError):
            S.build_timeline(S.parse_script("clip 0-12"), 10.0)


class Prompts(unittest.TestCase):
    def test_times_and_tags(self):
        sc = S.parse_script(BASIC_EMPTY)
        tl = S.build_timeline(sc, 10.0)
        plan = S.build_plan(sc, tl, "t", "H3MD_plans/t/t.mp4", True, [])
        p = plan["segments"][0]["prompt"]
        # time marks the Director moves with auto-split / window mode
        self.assertIn("[0s] The people move exactly as in <Video 1>.", p)
        self.assertIn("[3.5s] The people move exactly as in <Video 1>.", p)
        self.assertIn("[6.5s] The people move exactly as in <Video 1>.", p)
        self.assertNotIn("[2s]", p)                                  # an empty transition gets no words
        self.assertNotIn("From ", p)
        self.assertIn("<Audio 1> is the sound of <Video 1>", p)
        for w in ("natural", "do not stop", "no pause"):
            self.assertNotIn(w, p.lower())
        for k in ("subject_definitions:", "summary:", "retention_analysis:", "detailed_description:",
                  "overall_soundscape:", "non_diegetic_music:"):
            self.assertIn(k, p)
        v = plan["segments"][0]["videos"][0]
        self.assertEqual((v["trimStart"], v["useDuration"], v["useSoundtrack"]), (0.0, round(198 / 24, 6), True))
        self.assertEqual(plan["globalPrompt"], "")                  # import keeps the workflow's trigger words

    def test_text_shot_has_no_video_tags(self):
        sc = S.parse_script(BASIC.replace("gap 1.5:", "gap 4:"))
        tl = S.build_timeline(sc, 10.0)
        plan = S.build_plan(sc, tl, "t", "H3MD_plans/t/t.mp4", True, ["pics/hero.png"])
        txt = plan["segments"][1]
        self.assertEqual(txt["videos"], [])
        self.assertNotIn("<Video", txt["prompt"])
        self.assertNotIn("<Audio", txt["prompt"])
        self.assertIn("[1.62s] <Subject 1> drops onto one knee", txt["prompt"])
        third = plan["segments"][2]
        self.assertEqual(third["overlapIn"], 39)
        self.assertIn("For the first 1.62 seconds it holds the end of the previous moment", third["prompt"])
        self.assertIn("[1.62s] The people move exactly as in <Video 1>.", third["prompt"])
        self.assertEqual(third["videos"][0]["trimStart"], round(87 / 24, 6))

    def test_text_shot_without_pictures_uses_base_format(self):
        sc = S.parse_script(BASIC.replace("gap 1.5:", "gap 4:"))
        tl = S.build_timeline(sc, 10.0)
        plan = S.build_plan(sc, tl, "t", "H3MD_plans/t/t.mp4", True, [])
        p = plan["segments"][1]["prompt"]
        self.assertTrue(p.startswith("integrated_multimodal_description:"))
        self.assertNotIn("<Subject", p)


class DirectorAccepts(unittest.TestCase):
    def test_parse_plan(self):
        for sc_text in (BASIC, BASIC.replace("gap 1.5:", "gap 4:")):
            sc = S.parse_script(sc_text)
            tl = S.build_timeline(sc, 10.0)
            plan = S.build_plan(sc, tl, "t", "H3MD_plans/t/t.mp4", True, [])
            S.check_plan(plan)
            p = D.parse_plan(json.dumps(plan))
            for seg, shot in zip(p["segments"], tl["shots"]):
                self.assertEqual(seg["length"], shot["length"])     # the Director computes the same lengths
            for seg, shot in zip(p["segments"], tl["shots"]):
                if shot["kind"] == "video":
                    self.assertAlmostEqual(D.video_window_origin(seg["videos"][0], seg) * 24,
                                           shot["ref_start"] - shot["overlap"], places=3)


def _synthetic_video(path, seconds=10, fps=30, w=64, h=48):
    """frame k is a flat grey of level k (so a frame's time can be read back), with a 440 Hz tone"""
    import av
    with av.open(path, "w") as c:
        vs = c.add_stream("libx264", rate=fps)
        vs.width, vs.height, vs.pix_fmt = w, h, "yuv420p"
        vs.options = {"crf": "0", "preset": "veryfast"}
        a = c.add_stream("aac", rate=48000)
        a.layout = "stereo"
        for k in range(seconds * fps):
            img = np.full((h, w, 3), min(255, k), np.uint8)
            for p in vs.encode(av.VideoFrame.from_ndarray(img, format="rgb24")):
                c.mux(p)
        for p in vs.encode():
            c.mux(p)
        t = np.arange(seconds * 48000) / 48000.0
        tone = (0.2 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        st = np.stack([tone, tone])
        for i in range(0, st.shape[1], 1024):
            fr = av.AudioFrame.from_ndarray(np.ascontiguousarray(st[:, i:i + 1024]), format="fltp", layout="stereo")
            fr.sample_rate, fr.pts = 48000, i
            for p in a.encode(fr):
                c.mux(p)
        for p in a.encode():
            c.mux(p)


class EndToEnd(unittest.TestCase):
    def test_export_package(self):
        import zipfile
        import h3md_plan_io as IO
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "src.mp4")
            _synthetic_video(src, seconds=10, fps=30, w=64, h=48)
            out = os.path.join(d, "output", "H3MD_plans")
            pic = os.path.join(d, "hero.png")
            from PIL import Image
            Image.new("RGB", (32, 48), (200, 50, 50)).save(pic)
            subj = S.subject_lines({"people": [{"first": 0.0, "side": "left"}, {"first": 0.0, "side": "right"}]},
                                   [(1, 2)])
            res = S.export(src, BASIC.replace("subject:", "#subject:"), out, "my_splice", {1: pic}, subj)
            self.assertTrue(res["stem"].startswith("PLAN_my_splice_") and res["stem"].endswith("_001"))
            self.assertTrue(os.path.isfile(res["zip"]) and os.path.isfile(res["preview"]))
            info = S.probe(res["preview"])
            self.assertAlmostEqual(info["duration"] * 24, 48 + 39 + 114 + S.END_PAD, delta=1.5)
            self.assertTrue(info["has_audio"])
            import av
            with av.open(res["preview"]) as c:
                lv = [float(f.to_ndarray(format="rgb24").mean()) for f in c.decode(c.streams.video[0])]
            self.assertAlmostEqual(lv[0], 120, delta=3)            # clip 4.0 s at 30 fps = level 120
            self.assertAlmostEqual(lv[47], 30 * (6 - 1 / 24), delta=3)
            self.assertAlmostEqual(lv[87], 0, delta=3)             # clip 0-2 starts after 39 still frames
            self.assertAlmostEqual(lv[60], 30 * (6 - 1 / 24), delta=3)   # still of the move's last frame
            self.assertAlmostEqual(lv[80], 0, delta=3)             # still of the next move's first frame
            with zipfile.ZipFile(res["zip"]) as z:
                names = set(z.namelist())
            self.assertIn("manifest.json", names)
            self.assertIn(f"media/{res['stem']}.mp4", names)
            self.assertIn(f"media/{res['stem']}_picture1.png", names)
            # 11-23: the AI part - what was cut, joined and meant, plus stills around each transition
            self.assertIn("ai/edit.json", names)
            self.assertIn("ai/stills/transition_1_before.jpg", names)
            self.assertIn("ai/stills/transition_2_after.jpg", names)
            with zipfile.ZipFile(res["zip"]) as z:
                ed = json.loads(z.read("ai/edit.json"))
            self.assertEqual([i["kind"] for i in ed["edit"]], ["move", "transition", "move", "transition", "move"])
            self.assertEqual(ed["edit"][1]["intent"], "<Subject 1> drops onto one knee, then stands up")
            self.assertTrue(ed["edit"][1]["own_shot"] and not ed["edit"][3]["own_shot"])
            self.assertEqual([s["kind"][:4] for s in ed["segments"]], ["vide", "text", "vide"])
            self.assertEqual(ed["segments"][1]["events"][0]["at"], 1.62)
            p0 = res["plan"]["segments"][0]["prompt"]
            self.assertIn("<Subject 1> is the person in <Picture 1>", p0)
            self.assertIn("takes the place of the person first seen on the right", p0)
            self.assertIn("Everyone else in <Video 1> keeps their own look", p0)
            self.assertNotIn("<Subject 2>", p0)                   # bystanders get no Subject of their own
            # the Director's own importer unpacks it and finds every file
            inp = os.path.join(d, "input")
            os.makedirs(inp)
            with open(res["zip"], "rb") as f:
                imp = IO.import_plan(f.read(), inp, os.path.basename(res["zip"]))
            self.assertEqual(imp["problems"], [])
            unpacked = os.listdir(os.path.join(inp, *json.loads(imp["plan_json"])["media"]["videos"][0]["file"].split("/")[:-1]))
            self.assertFalse(any(f.endswith(".json") or f.startswith("transition") for f in unpacked), unpacked)
            iplan = json.loads(imp["plan_json"])
            files = [it["file"] for it in iplan["media"]["videos"] + iplan["media"]["images"]]
            for f in files:
                self.assertTrue(os.path.isfile(os.path.join(inp, f)), f)
            S.check_plan(iplan)
            # a second run never overwrites the first
            res2 = S.export(src, BASIC, out, "my_splice")
            self.assertTrue(res2["stem"].endswith("_002"))

    def test_draft_and_text(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "src.mp4")
            _synthetic_video(src, seconds=6, fps=30, w=64, h=48)
            draft = S.draft_script(src, 6.0)
            sc = S.parse_script(draft)
            clips = [i for i in sc["items"] if i["kind"] == "clip"]
            self.assertEqual(clips[0]["a"], 0.0)
            self.assertLessEqual(clips[-1]["b"], 6.0)
            S.build_timeline(sc, 6.0)
            again = S.parse_script(S.edit_to_text(S.parse_script(BASIC)))
            self.assertEqual([(i["kind"], i.get("a"), i.get("sec")) for i in again["items"]],
                             [(i["kind"], i.get("a"), i.get("sec")) for i in S.parse_script(BASIC)["items"]])

    def test_chinese_transition_hint(self):
        self.assertTrue(S.has_cjk("鼓掌") and not S.has_cjk("he claps twice"))
        sc = S.parse_script("clip 0-2\ngap 1.5: 鼓掌\nclip 3-5")
        tl = S.build_timeline(sc, 10.0)
        rep = S.report(sc, tl, S.build_plan(sc, tl, "t", "t.mp4", False, []), [])
        self.assertIn("not in English - fine when an AI rewrites", rep)

    def test_out_target(self):
        f, n = S.out_target("H3MD_plans/my splice", "/tmp/out")
        self.assertTrue(f.replace("\\", "/").endswith("/tmp/out/H3MD_plans") and n == "my_splice")
        with self.assertRaises(S.SpliceError):
            S.out_target("../../etc/x", "/tmp/out")
        with self.assertRaises(S.SpliceError):   # 0.7.2: an absolute folder only when H3MD may use it
            S.out_target("/plans_elsewhere/abc", "/tmp/out")


if __name__ == "__main__":
    unittest.main()
