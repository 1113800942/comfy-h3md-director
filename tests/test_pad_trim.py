"""Pad-then-trim (exp/hires-ref-crop, 2026-12-07): a shot that follows its reference video is rounded up to 5+17n,
its guide padded with the last frame, and the added frames are cut off the output again - so a plan of hard-cut
segments of any length plays exactly as long as its source.  Not where the next segment continues from it."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import h3md_fixtures  # noqa: E402,F401
import torch  # noqa: E402
import h3md_director as D  # noqa: E402
import h3md_loop as L  # noqa: E402

FPS = 24


def plan(spans, overlaps=None, dur=30.03, auto=False):
    segs = []
    for j, (s, n) in enumerate(spans):
        segs.append({"length": 5, "overlapIn": (overlaps or [0] * len(spans))[j], "images": [],
                     "videos": [{"id": "src", "trimStart": s / FPS, "useDuration": n / FPS, "useSoundtrack": False}],
                     "audios": [], "audioMode": "none", "prompt": f"part {j}"})
    return {"version": 1, "fps": FPS, "width": 960, "height": 1664, "autoSplit": auto,
            "media": {"images": [], "videos": [{"id": "src", "file": "x.mp4", "duration": dur, "hasAudio": False}],
                      "audios": []}, "segments": segs}


class Director(unittest.TestCase):
    def test_any_length_hard_cuts_sum_to_source(self):
        spans = [(0, 144), (144, 91), (235, 103), (338, 124), (462, 141), (603, 117)]
        out = D.parse_plan(plan(spans), 960, 1664)
        kept = [s["length"] - s.get("_padTail", 0) for s in out["segments"]]
        self.assertEqual(kept, [n for _s, n in spans])
        self.assertEqual(sum(kept), 720)
        for s in out["segments"]:
            self.assertEqual((s["length"] - 5) % 17, 0)
            self.assertLess(s.get("_padTail", 0), 17)

    def test_aligned_length_has_no_pad(self):
        out = D.parse_plan(plan([(0, 141)]), 960, 1664)
        self.assertNotIn("_padTail", out["segments"][0])

    def test_no_trim_where_the_next_segment_continues(self):
        out = D.parse_plan(plan([(0, 100), (61, 100)], overlaps=[0, 39]), 960, 1664)
        self.assertNotIn("_padTail", out["segments"][0])

    def test_last_part_of_a_split_shot_keeps_its_pad(self):
        out = D.parse_plan(plan([(0, 700)], auto=True), 960, 1664, budget=250000,
                           sizes={("videos", "src"): (1080, 1920)})
        segs = out["segments"]
        self.assertGreater(len(segs), 1)
        for s in segs[:-1]:
            self.assertNotIn("_padTail", s)
        new = segs[0]["length"] + sum(s["length"] - s["overlapIn"] for s in segs[1:])
        self.assertEqual(new - segs[-1].get("_padTail", 0), 700)


class Loop(unittest.TestCase):
    def test_cut_tail_tensor(self):
        x = torch.arange(10).view(10, 1, 1, 1).float()
        self.assertEqual(L.cut_tail(x, 3).shape[0], 7)
        self.assertTrue(torch.equal(L.cut_tail(x, 0), x))
        with self.assertRaises(ValueError):
            L.cut_tail(x, 10)

    def test_out_frames(self):
        self.assertEqual(L.out_frames({"length": 158, "_padTail": 3}), 155)
        self.assertEqual(L.out_frames({"length": 158}), 158)
        self.assertEqual(L.out_frames({"length": 300, "groupParts": [{"seg": {}}, {"seg": {"_padTail": 5}}]}), 295)

    def test_chunked_frames_cut(self):
        clip = L.CLIP_TOKENS
        lat = torch.zeros(1, 24, 2 + 2 * clip, 2, 2)
        dec = lambda vae, l: torch.zeros(((l.shape[2] - 2) // clip) * L.CLIP_FRAMES + 5, 8, 8, 3)  # noqa: E731
        cf = L.ChunkedFrames(None, lat, decode=dec)
        n = cf.n
        L.cut_tail(cf, 4)
        self.assertEqual(cf.shape[0], n - 4)
        self.assertEqual(cf[0:cf.n].shape[0], n - 4)


if __name__ == "__main__":
    unittest.main()
