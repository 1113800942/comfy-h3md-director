"""exp/hires-ref-crop (2026-12-07): encode reuse - the same reference picture is VAE-encoded once, and the same
segment encode (same plan, files, CLIP / VAE) is not run twice.  Results must equal a fresh encode."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import torch  # noqa: E402
import h3md_encode_cache as EC  # noqa: E402


class FakeVAE:
    def __init__(self):
        self.calls = 0

    def encode(self, x):
        self.calls += 1
        return (x.mean(-1, keepdim=True) * 3 + 1).permute(3, 0, 1, 2).unsqueeze(0)

    def spacial_compression_encode(self):
        return 16


class FakeEncoder:
    def __init__(self):
        self.calls = 0

    def encode(self, plan, k, clip, vae, audio_vae, size):
        self.calls += 1
        seg = plan["segments"][k]
        pics = [vae.encode(plan["_pics"][i]) for i in seg["images"]]
        video = vae.encode(torch.ones(9, 8, 8, 3) * k)
        cond = [[torch.full((1, 4, 2), float(len(seg["prompt"]))), {"minimax_refs": [{"latent": p} for p in pics]
                                                                     + [{"latent": video}]}]]
        return cond, cond, {"samples": torch.zeros(1, 2)}, seg["prompt"], "[]", 10, 0, 8, 8, None


def pic(v):
    return torch.full((1, 8, 8, 3), float(v))


class Images(unittest.TestCase):
    def setUp(self):
        EC.clear()

    def test_same_picture_encoded_once(self):
        vae = FakeVAE()
        m = EC.memo_vae(vae)
        a = m.encode(pic(0.5))
        b = EC.memo_vae(vae).encode(pic(0.5))
        self.assertEqual(vae.calls, 1)
        self.assertTrue(torch.equal(a, b))
        self.assertTrue(torch.equal(b, vae.encode(pic(0.5))))   # equals a fresh encode

    def test_other_picture_or_vae_encoded_again(self):
        vae, other = FakeVAE(), FakeVAE()
        EC.memo_vae(vae).encode(pic(0.5))
        EC.memo_vae(vae).encode(pic(0.6))
        EC.memo_vae(other).encode(pic(0.5))
        self.assertEqual((vae.calls, other.calls), (2, 1))

    def test_videos_never_stored(self):
        vae = FakeVAE()
        m = EC.memo_vae(vae)
        m.encode(torch.ones(9, 8, 8, 3))
        m.encode(torch.ones(9, 8, 8, 3))
        self.assertEqual(vae.calls, 2)

    def test_stored_latent_is_a_copy(self):
        vae = FakeVAE()
        a = EC.memo_vae(vae).encode(pic(0.5))
        a.add_(100)
        self.assertFalse(torch.equal(a, EC.memo_vae(vae).encode(pic(0.5))))

    def test_attributes_pass_through(self):
        self.assertEqual(EC.memo_vae(FakeVAE()).spacial_compression_encode(), 16)


class Segments(unittest.TestCase):
    def setUp(self):
        EC.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.file = os.path.join(self.tmp.name, "p1.png")
        with open(self.file, "wb") as f:
            f.write(b"x")
        self.clip, self.vae, self.avae = object(), FakeVAE(), object()

    def tearDown(self):
        self.tmp.cleanup()

    def plan(self, prompt="hello"):
        return {"media": {"images": [{"id": "p1", "file": self.file}]},
                "segments": [{"prompt": prompt, "images": [0, 1]}, {"prompt": prompt + " two", "images": [0, 1]}]}

    def run_enc(self, enc, plan, k):
        pics = {"_pics": [pic(0.5), pic(0.7)]}
        return EC.encode_segment(enc, dict(plan, **pics) if False else _with_pics(plan, pics), k, self.clip,
                                 self.vae, self.avae, "match", lambda p: p, f"segment {k + 1}")

    def test_pictures_shared_between_segments(self):
        enc = FakeEncoder()
        self.run_enc(enc, self.plan(), 0)
        n = self.vae.calls
        self.run_enc(enc, self.plan(), 1)
        self.assertEqual(self.vae.calls - n, 1)            # only segment 2's own video, both pictures from the store

    def test_same_segment_not_encoded_twice_and_equal(self):
        enc = FakeEncoder()
        a = self.run_enc(enc, self.plan(), 0)
        b = self.run_enc(enc, self.plan(), 0)
        self.assertEqual(enc.calls, 1)
        self.assertTrue(torch.equal(a[0][0][0], b[0][0][0]))
        for ra, rb in zip(a[0][0][1]["minimax_refs"], b[0][0][1]["minimax_refs"]):
            self.assertTrue(torch.equal(ra["latent"], rb["latent"]))
        b[0][0][0].add_(5)                                   # a caller changing its copy ...
        c = self.run_enc(enc, self.plan(), 0)
        self.assertTrue(torch.equal(a[0][0][0], c[0][0][0]))  # ... does not change the store

    def test_changed_prompt_encodes_again(self):
        enc = FakeEncoder()
        self.run_enc(enc, self.plan("a"), 0)
        self.run_enc(enc, self.plan("b"), 0)
        self.assertEqual(enc.calls, 2)

    def test_changed_file_encodes_again(self):
        enc = FakeEncoder()
        self.run_enc(enc, self.plan(), 0)
        time.sleep(0.02)
        with open(self.file, "wb") as f:
            f.write(b"xy")
        self.run_enc(enc, self.plan(), 0)
        self.assertEqual(enc.calls, 2)

    def test_other_clip_encodes_again(self):
        enc = FakeEncoder()
        self.run_enc(enc, self.plan(), 0)
        self.clip = object()
        self.run_enc(enc, self.plan(), 0)
        self.assertEqual(enc.calls, 2)

    def test_plan_with_tensor_not_cached(self):
        enc = FakeEncoder()
        p = self.plan()
        p["segments"][0]["override"] = torch.zeros(1)
        self.run_enc(enc, p, 0)
        self.run_enc(enc, p, 0)
        self.assertEqual(enc.calls, 2)

    def test_switch_off(self):
        enc = FakeEncoder()
        EC.ENABLED = False
        try:
            self.run_enc(enc, self.plan(), 0)
            self.run_enc(enc, self.plan(), 0)
        finally:
            EC.ENABLED = True
        self.assertEqual(enc.calls, 2)


class Timing(unittest.TestCase):
    def test_timed_clip_passes_results_through(self):
        class Clip:
            patcher = None
            name = "c"

            def tokenize(self, text, **kw):
                return {"t": text, **kw}

            def encode_from_tokens_scheduled(self, tokens):
                return [[torch.ones(1, 2, 3), {"x": tokens["t"]}]]
        t = {}
        c = EC.TimedClip(Clip(), t)
        out = c.encode_from_tokens_scheduled(c.tokenize("hi", minimax_ref_items=[1]))
        self.assertEqual(out[0][1]["x"], "hi")
        self.assertEqual(c.name, "c")
        self.assertEqual(t["calls"], 1)
        self.assertIn("load", t)
        self.assertIn("tokenize", t)


def _with_pics(plan, pics):
    """The fake encoder reads its pictures from the plan dict; keep them out of the JSON key (as files are)."""
    class P(dict):
        pass
    p = P(plan)
    p.__dict__.update(pics)
    return _PicPlan(plan, pics["_pics"])


class _PicPlan(dict):
    def __init__(self, plan, pics):
        super().__init__(plan)
        self._p = pics

    def __getitem__(self, key):
        if key == "_pics":
            return self._p
        return super().__getitem__(key)


if __name__ == "__main__":
    unittest.main()
