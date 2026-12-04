"""0.6.92 (GitHub request 2026-12-01 + user rules 12-01 20:51-21:04): the full run builds the high-res pass on the
low-res take the user approved (same seed), in segmented and window mode; trial and rerun are one rule (a listed part
locks its tail to the next part when that part exists).

CPU, tiny real H3 model (h3md_fixtures), the fake encoder of test_rerun.py and a fake sampler that uses the real progress
store (pass1.pt) like the engine does.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import test_rerun as TR  # noqa: E402  (h3md_fixtures first, CPU)

import torch  # noqa: E402

import h3md_director as D  # noqa: E402
import h3md_loop as L  # noqa: E402
import h3md_progress as P  # noqa: E402
import h3md_sampler as S  # noqa: E402
from h3md_fixtures import FakeVAE, av_latent, empty_cond, sampler, tiny_h3_model  # noqa: E402


class TakeSampler:
    """Like the engine: pass 1 comes from the progress store when it holds one, else it is 'sampled' (from the seed)
    and saved.  The final latent depends on the low-res result + the seed only."""
    calls = []
    INPUT_TYPES = S.H3MDSampler.INPUT_TYPES

    def __init__(self):
        self.last_lowres = None
        self.last_tiling = None
        self.last_steps = []
        self.last_anchor = None

    def sample(self, low_res_model=None, latent_image=None, seed=0, h3md_low_res_prefix=None,
               h3md_low_res_suffix=None, h3md_progress=None, h3md_low_only=False, h3md_high_free_tail=None, **kw):
        v, a = TR.streams(latent_image)
        nm = latent_image.get("noise_mask")
        vm, am = nm.unbind() if nm is not None else (torch.ones_like(v[:, :1, :, :1, :1]), torch.ones_like(a))
        cached = h3md_progress.load_pass1() if h3md_progress is not None else None
        if cached is not None:
            low = cached[0].clone()
        else:
            g = torch.Generator().manual_seed(int(seed) % (2 ** 31))
            low = torch.randn((1, 24, v.shape[2], 4, 4), generator=g)
            if h3md_progress is not None:
                h3md_progress.save_pass1(low.clone(), torch.zeros(1))
        if h3md_low_res_prefix is not None:
            low[:, :, :h3md_low_res_prefix.shape[2]] = h3md_low_res_prefix
        if h3md_low_res_suffix is not None:
            low[:, :, -h3md_low_res_suffix.shape[2]:] = h3md_low_res_suffix
        g2 = torch.Generator().manual_seed((int(seed) + 1) % (2 ** 31))
        hv = low.mean() + torch.randn(v.shape, generator=g2)
        v2 = torch.where(vm == 0, v, hv)
        a2 = torch.where(am == 0, a, torch.randn(a.shape, generator=g2))
        self.last_lowres = low
        TakeSampler.calls.append({"seed": int(seed), "reused": cached is not None, "low_only": bool(h3md_low_only),
                                  "suffix": h3md_low_res_suffix is not None, "free_tail": h3md_high_free_tail})
        return ({"samples": D._nested((v2, a2))},)


PIX = {"continue_lowres_prefix": "pixel_reencode"}


class TakeTests(unittest.TestCase):
    run_loop = TR.LoopRerunTests.run_loop
    cache_dir = TR.LoopRerunTests.cache_dir

    def setUp(self):
        TR.LoopRerunTests.setUp(self)
        from unittest.mock import patch
        TakeSampler.calls = []
        p = patch.object(L.S, "H3MDSampler", TakeSampler)
        p.start()
        self.patches.append(p)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def calls(self):
        out, TakeSampler.calls = TakeSampler.calls, []
        return out

    def man(self, k):
        with open(os.path.join(self.cache_dir(), f"seg_{k:03d}.json"), encoding="utf-8") as f:
            return json.load(f)

    # -- the GitHub case ------------------------------------------------------------------------------------------
    def test_full_run_builds_on_the_low_res_trials(self):
        plan = TR.make_plan(4)
        self.run_loop(plan, segments_to_run="1-4 lowres")
        trial = self.calls()
        self.assertEqual([c["low_only"] for c in trial], [True] * 4)
        self.assertFalse(any(c["reused"] for c in trial))
        self.run_loop(plan)                                          # full run
        full = self.calls()
        self.assertEqual([c["reused"] for c in full], [True] * 4)   # low-res pass skipped everywhere
        self.assertEqual([c["low_only"] for c in full], [False] * 4)
        self.assertEqual([c["seed"] for c in full], [c["seed"] for c in trial])   # the approved takes' seeds
        self.assertFalse(any(self.man(k)["low_only"] for k in range(4)))
        self.run_loop(plan)                                          # and then everything is finished
        self.assertEqual(self.calls(), [])

    def test_window_mode_too(self):
        import h3md_window as WIN
        plan = TR.make_plan(3)
        plan["windowMode"] = WIN.normalize_window_mode(True)
        self.run_loop(plan, segments_to_run="1-3 lowres")
        trial = self.calls()
        self.run_loop(plan)
        full = self.calls()
        self.assertEqual([c["reused"] for c in full], [True] * 3)
        self.assertEqual([c["seed"] for c in full], [c["seed"] for c in trial])

    def test_changed_part_and_the_parts_continuing_from_it_render_low_again(self):
        plan = TR.make_plan(5)
        plan["segments"][4]["overlapIn"] = 0                         # 5 starts after a hard cut
        self.run_loop(plan, segments_to_run="1-5 lowres")
        trial = self.calls()
        plan2 = TR.make_plan(5)
        plan2["segments"][4]["overlapIn"] = 0
        plan2["segments"][2]["prompt"] = "changed"
        self.run_loop(plan2)
        full = self.calls()
        self.assertEqual([c["reused"] for c in full], [True, True, False, False, True])
        self.assertEqual(full[2]["seed"], trial[2]["seed"])          # same seed: only the prompt change shows

    # -- trial = rerun: lock the tail when the next part exists ---------------------------------------------------
    def test_low_res_reroll_in_the_middle_keeps_the_rest(self):
        plan = TR.make_plan(4)
        self.run_loop(plan, segments_to_run="1-4 lowres")
        trial = self.calls()
        self.run_loop(plan, segments_to_run="2 lowres")              # a new take of part 2 only
        again = self.calls()
        self.assertEqual(len(again), 1)
        self.assertNotEqual(again[0]["seed"], trial[1]["seed"])      # new seed
        self.assertTrue(again[0]["suffix"])                          # tail locked to part 3 (a low-res take)
        self.assertIsNotNone(again[0]["free_tail"])
        self.run_loop(plan)                                          # full run: all four low-res takes still fit
        full = self.calls()
        self.assertEqual([c["reused"] for c in full], [True] * 4)
        self.assertEqual(full[1]["seed"], again[0]["seed"])          # the take the user approved last
        self.assertEqual([full[k]["seed"] for k in (0, 2, 3)], [trial[k]["seed"] for k in (0, 2, 3)])

    def test_full_trial_builds_on_the_existing_low_res_take(self):
        plan = TR.make_plan(3)
        self.run_loop(plan, segments_to_run="1-3 lowres")
        trial = self.calls()
        self.run_loop(plan, segments_to_run="2")                     # trial with low-res only OFF
        c = self.calls()
        self.assertEqual(len(c), 2)                                  # part 1 is needed in full quality too
        self.assertTrue(all(x["reused"] and not x["low_only"] for x in c))   # both on their low-res takes
        self.assertEqual([x["seed"] for x in c], [trial[0]["seed"], trial[1]["seed"]])
        self.assertTrue(c[1]["suffix"])                              # part 3 exists (low-res take): low-res lock,
        self.assertIsNotNone(c[1]["free_tail"])                      # high-res tail free

    def test_reroll_before_finished_parts_then_full_run(self):
        plan = TR.make_plan(4)
        self.run_loop(plan)                                          # a finished video
        self.calls()
        self.run_loop(plan, segments_to_run="2 lowres")              # new low-res take of part 2
        again = self.calls()
        self.assertEqual(len(again), 1)
        self.assertTrue(again[0]["suffix"])                          # locked to the finished part 3
        self.assertIsNone(again[0]["free_tail"])
        self.run_loop(plan)
        full = self.calls()
        self.assertEqual(len(full), 1)                               # only part 2: high-res on the new take,
        self.assertTrue(full[0]["reused"])                           # tail locked to the finished part 3
        self.assertTrue(full[0]["suffix"])
        self.assertEqual(full[0]["seed"], again[0]["seed"])

    def test_other_carry_mode_reuses_only_parts_that_start_fresh(self):
        plan = TR.make_plan(3)
        self.run_loop(plan, segments_to_run="1-3 lowres", drift=PIX)
        self.calls()
        self.run_loop(plan, drift=PIX)
        # without the native low-res carry a continuation's low-res pass depends on the high-res picture before it
        self.assertEqual([c["reused"] for c in self.calls()], [True, False, False])

    def test_cache_off_and_old_caches(self):
        plan = TR.make_plan(3)
        self.run_loop(plan, segments_to_run="1-3 lowres")
        self.calls()
        for k in range(3):                                           # a cache written before 0.6.92
            meta = os.path.join(self.cache_dir(), f"seg_{k:03d}_progress", "meta.json")
            if os.path.exists(meta):
                os.remove(meta)
        self.run_loop(plan)
        self.assertEqual([c["reused"] for c in self.calls()], [False] * 3)


class EngineTailTests(unittest.TestCase):
    def test_high_free_tail_locks_only_the_low_grid(self):
        model, vae = tiny_h3_model(), FakeVAE()
        t, tt = D.video_tokens(TR.SEG_LEN), D.video_tokens(TR.OV)
        latent = av_latent(t=t, h=8, w=8, seed=1)
        prev = av_latent(t=t, h=8, w=8, seed=2)
        nxt = av_latent(t=t, h=8, w=8, seed=3)
        lat, info = D.continue_latent(latent, prev, TR.OV, True, None, next_latent=nxt, tail_overlap=TR.OV)
        model, _ = D.install_drift(model, t, TR.streams(lat)[1].shape[-1], info["video_tokens"], 2, 0.6)
        low_tail = torch.full((1, 24, tt, 4, 4), 0.125)
        node = S.H3MDSampler()
        out = node.sample(model, empty_cond(), empty_cond(), vae, lat, sampler("euler"), TR.SIG, seed=7, cfg=1.0,
                          transition_step=4, lowres_scale=0.5, rho=0.0, w_min=0.5, w_max=1.0, upscaler_model="fixture_nearest",
                          highres_tiling=False, h3md_capture_lowres=True, h3md_low_res_suffix=low_tail,
                          h3md_high_free_tail=(tt, D.audio_tokens(TR.OV)))[0]
        v, _ = TR.streams(out)
        self.assertTrue(torch.equal(node.last_lowres[:, :, -tt:], low_tail))              # low-res tail locked
        self.assertFalse(torch.equal(v[:, :, -tt:], TR.streams(nxt)[0][:, :, :tt].to(v)))  # high-res tail free
        self.assertTrue(torch.equal(v[:, :, :tt], TR.streams(prev)[0][:, :, -tt:].to(v)))   # head still exact


class StoreTests(unittest.TestCase):
    def test_take_decision(self):
        with tempfile.TemporaryDirectory() as d:
            take = {"sig": "s", "head": "cut", "seed": 1, "tail": "t", "take": "t"}
            st = P.ProgressStore(d, "A", low={"reuse": False, "take": take})
            st.save_pass1(torch.ones(2), torch.zeros(2))
            self.assertEqual(P.read_meta(d)["low"], take)
            st = P.ProgressStore(d, "B", low={"reuse": True, "take": take})   # other key, same take: kept
            self.assertIsNotNone(st.load_pass1())
            self.assertEqual(P.read_meta(d)["low"], take)
            st = P.ProgressStore(d, "B", low={"reuse": False, "take": dict(take, seed=2, take="u", tail="u")})
            self.assertIsNone(st.load_pass1())                                   # a new take: the old one goes
            self.assertIsNone(P.read_meta(d)["low"])

    def test_crash_resume_keeps_steps(self):
        with tempfile.TemporaryDirectory() as d:
            take = {"sig": "s", "head": "cut", "seed": 1, "tail": "t", "take": "t"}
            st = P.ProgressStore(d, "A", low={"reuse": False, "take": take})
            st.save_step("low_res", 2, torch.ones(2), 7)
            st = P.ProgressStore(d, "A", low={"reuse": False, "take": dict(take, take="t2", tail="t")})
            self.assertIsNotNone(st.resume("low_res", 7))                          # same render: resumed


class PlannerTests(unittest.TestCase):
    def test_listed_part_with_a_next_part_goes_the_locked_way(self):
        class Cache:
            def manifest(self, k):
                return {"frames": 56, "lowres": True, "low_only": True}
        segs = [{"length": 56, "overlapIn": 0 if k == 0 else 8} for k in range(4)]
        stop, rerun, line = L.plan_segments_to_run("2 lowres".split()[0], segs, Cache(), True, low_ok=True)
        self.assertEqual((stop, rerun), (4, [1]))                    # every later part exists: whole video kept
        self.assertIn("tail locked to the next segment: 2", line)


if __name__ == "__main__":
    unittest.main()
