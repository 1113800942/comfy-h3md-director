"""0.6.91 (GitHub request 2026-11-30): 试镜 low-res only keeps the parts it continues from in low-res.

Before: "5 lowres" after low-res trials of 1-5 rendered 1-4 low + high (cache off), or - cache on - gave the
low-res trial takes of 1-4 the finished key, so the next full run spliced them in as finished segments.
Now: earlier low-res trial takes are reused as they are (never relabelled), a part with no usable take is rendered
low-res only, and a full run never takes a low-res trial take.

CPU, tiny real H3 model (h3md_fixtures), the same fake encoder / sampler as test_rerun.py.
"""
import json
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import test_rerun as TR  # noqa: E402  (h3md_fixtures first, CPU)

import h3md_loop as L  # noqa: E402


def low_flags():
    return [bool(c.get("low_only")) for c in TR.FakeSampler.calls]


class LowOnlySampler(TR.FakeSampler):
    def sample(self, *a, **kw):
        low = kw.pop("h3md_low_only", False)
        out = super().sample(*a, **kw)
        TR.FakeSampler.calls[-1]["low_only"] = bool(low)
        return out


class TrialLowChainTests(unittest.TestCase):
    # the loop harness of test_rerun.py, without inheriting (and re-running) its tests
    run_loop = TR.LoopRerunTests.run_loop
    cache_dir = TR.LoopRerunTests.cache_dir

    def setUp(self):
        TR.LoopRerunTests.setUp(self)
        from unittest.mock import patch
        p = patch.object(L.S, "H3MDSampler", LowOnlySampler)
        p.start()
        self.patches.append(p)

    def tearDown(self):
        for p in reversed(self.patches):   # last patch first, so every patched name gets its original back
            p.stop()
        self.tmp.cleanup()

    def man(self, k):
        with open(os.path.join(self.cache_dir(), f"seg_{k:03d}.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_trial_chain_stays_low(self):
        plan = TR.make_plan(4)
        self.run_loop(plan, segments_to_run="1-3 lowres")
        self.assertEqual(low_flags(), [True, True, True])          # all three low-res only
        self.assertTrue(all(self.man(k)["low_only"] for k in range(3)))

        TR.FakeSampler.calls = []                                   # change part 3, try it again low-res only
        plan2 = TR.make_plan(4)
        plan2["segments"][2]["prompt"] = "changed"
        self.run_loop(plan2, segments_to_run="3 lowres")
        self.assertEqual(low_flags(), [True])                       # parts 1-2 from the cache, only part 3 runs
        self.assertTrue(self.man(0)["low_only"] and self.man(1)["low_only"])   # never relabelled as finished
        self.assertTrue(self.man(2)["low_only"])

        TR.FakeSampler.calls = []                                   # the full run never takes a low-res trial take
        self.run_loop(plan2)
        self.assertEqual(low_flags(), [False, False, False, False])
        self.assertFalse(any(self.man(k)["low_only"] for k in range(4)))

    def test_missing_parts_before_rendered_low(self):
        plan = TR.make_plan(4)
        self.run_loop(plan, segments_to_run="3 lowres")             # nothing cached: 1-2 are needed, low-res only
        self.assertEqual(low_flags(), [True, True, True])

    def test_finished_parts_before_are_kept(self):
        plan = TR.make_plan(4)
        self.run_loop(plan)                                         # a finished video
        TR.FakeSampler.calls = []
        plan2 = TR.make_plan(4)
        plan2["segments"][2]["prompt"] = "changed"
        self.run_loop(plan2, segments_to_run="3 lowres")
        self.assertEqual(low_flags(), [True])                       # finished 1-2 reused, part 3 low-res only
        self.assertFalse(self.man(0)["low_only"] or self.man(1)["low_only"])

    def test_cache_off_still_low(self):
        plan = TR.make_plan(4)
        self.run_loop(plan, segments_to_run="1-3 lowres")
        TR.FakeSampler.calls = []
        self.run_loop(plan, segments_to_run="3 lowres", resume_from_cache=False)
        self.assertEqual(low_flags(), [True, True, True])           # cache not read, but nothing goes high-res


class OldManifestTests(unittest.TestCase):
    def test_old_trial_take_detected(self):
        old_trial = {"frames": 56, "report": {"steps": {"low_res": {"steps": 4}}}}
        finished = {"frames": 56, "report": {"steps": {"low_res": {"steps": 4}, "high_res": {"steps": 2}}}}
        self.assertTrue(L.is_low_only(old_trial))
        self.assertFalse(L.is_low_only(finished))
        self.assertTrue(L.is_low_only({"low_only": True}))
        self.assertFalse(L.is_low_only(None))

    def test_planners_skip_low_takes_in_full_runs(self):
        class Cache:
            def manifest(self, k):
                return {"frames": 56, "lowres": True, "content": f"c{k}", "made_with": "s", "low_only": k < 2}
        segs = [{"length": 56, "overlapIn": 0 if k == 0 else 8} for k in range(4)]
        stop, rerun, _ = L.plan_segments_to_run("3", segs, Cache(), True)
        self.assertEqual((stop, rerun), (4, [0, 1, 2]))             # full trial: low takes 1-2 rendered again
        stop, rerun, _ = L.plan_segments_to_run("3", segs, Cache(), True, low_ok=True)
        self.assertEqual((stop, rerun), (4, [2]))                   # low-res trial: they are reused


if __name__ == "__main__":
    unittest.main()
