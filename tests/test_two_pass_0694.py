"""0.6.94: H3MD's own two-pass engine (h3md_two_pass) and upscaler module (h3md_upscaler) replace the bundled
Luna-H3-Sampler.  rho / w_min / w_max have no effect any more, an upscaler is required.

(The bit-for-bit comparison with the old engine was made during development - 27 cases, checklist 0.6.94; the old
engine is not in the package, so it cannot be repeated here.)
"""
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))

from h3md_fixtures import FakeVAE, NEAREST, av_latent, empty_cond, sampler, tiny_h3_model  # noqa: E402  (CPU first)

import torch  # noqa: E402

import comfy.nested_tensor  # noqa: E402

import h3md_cache as C  # noqa: E402
import h3md_sampler as S  # noqa: E402
import h3md_two_pass as TP  # noqa: E402
import h3md_upscaler as UPS  # noqa: E402

SIG = torch.tensor([1.0, 0.95, 0.9, 0.8, 0.6, 0.3, 0.0])   # 4 low + 2 high


def run(latent, **kw):
    node = S.H3MDSampler()
    args = dict(seed=7, cfg=1.0, transition_step=4, lowres_scale=0.5, upscaler_model=NEAREST, highres_tiling=False)
    args.update(kw)
    out = node.sample(tiny_h3_model(), empty_cond(), empty_cond(), FakeVAE(), latent, sampler("euler"), SIG, **args)
    return node, out[0]


def same(a, b):
    return all(torch.equal(x, y) for x, y in zip(a["samples"].unbind(), b["samples"].unbind()))


class Package(unittest.TestCase):
    def test_bundled_engine_is_gone(self):
        self.assertFalse((ROOT / "h3md_luna").exists())
        self.assertFalse((ROOT / "tests" / "h3_harness.py").exists())
        for path in ROOT.glob("*.py"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("import luna", text, path.name)
            self.assertNotIn("h3md_luna import", text, path.name)

    def test_caches_stay_valid(self):
        # the values the caches were written with up to 0.6.93
        self.assertEqual(S.ENGINE, "luna-c5c67294")
        self.assertEqual(C.H3MD_CACHE_VERSION, "luna-20261029")

    def test_no_effect_widgets_hidden(self):
        js = (ROOT / "web" / "js" / "h3md_hide_widgets.js").read_text(encoding="utf-8")
        self.assertIn('NO_EFFECT_SAMPLER_WIDGETS = ["rho", "w_min", "w_max"]', js)
        for node in ("H3MDLoopSampler: LOOP_HIDDEN", "H3MDLoopSampler2: LOOP_HIDDEN",
                     "H3MDSampler: NO_EFFECT_SAMPLER_WIDGETS"):
            self.assertIn(node, js)
        refmod = (ROOT / "web" / "js" / "h3md_director_refmod_ui.js").read_text(encoding="utf-8")
        self.assertIn("hideWidgets(node, LOOP_HIDDEN)", refmod)
        spec = S.H3MDSampler.INPUT_TYPES()["required"]   # the slots stay, so old workflows keep their positions
        names = list(spec)
        self.assertEqual(names[names.index("lowres_scale") + 1:names.index("upscaler_model") + 1],
                         ["rho", "w_min", "w_max", "upscaler_model"])


class SamplerNode(unittest.TestCase):
    def test_upscaler_required(self):
        with self.assertRaises(ValueError) as cm:
            run(av_latent(t=7, h=8, w=8), upscaler_model="none")
        text = str(cm.exception)
        self.assertIn("no latent upscaler chosen", text)
        self.assertIn("models/latent_upscale_models", text)

    def test_rho_has_no_effect(self):
        _, plain = run(av_latent(t=7, h=8, w=8, seed=3))
        with self.assertLogs("H3MD", level="WARNING") as logs:
            _, blended = run(av_latent(t=7, h=8, w=8, seed=3), rho=0.7, w_min=0.2, w_max=0.9)
        self.assertTrue(same(plain, blended))
        self.assertTrue(any("rho = 0.7 is ignored" in line for line in logs.output))

    def test_kept_rows_come_back_exactly(self):
        vmask = torch.ones(1, 1, 7, 8, 8)
        vmask[:, :, :2] = 0
        latent = av_latent(t=7, h=8, w=8, video_mask=vmask, seed=4)
        amask = latent["noise_mask"].unbind()[1]
        amask[:] = 0                                              # a locked song
        latent["noise_mask"] = comfy.nested_tensor.NestedTensor([vmask, amask])
        video_in, audio_in = latent["samples"].unbind()
        _, out = run(latent)
        video, audio = out["samples"].unbind()
        self.assertTrue(torch.equal(video[:, :, :2], video_in[:, :, :2].to(video)))
        self.assertTrue(torch.equal(audio, audio_in.to(audio)))
        self.assertFalse(torch.equal(video[:, :, 2:], video_in[:, :, 2:].to(video)))

    def test_same_seed_same_result(self):
        _, a = run(av_latent(t=7, h=8, w=8, seed=5))
        _, b = run(av_latent(t=7, h=8, w=8, seed=5))
        _, c = run(av_latent(t=7, h=8, w=8, seed=5), seed=8)
        self.assertTrue(same(a, b))
        self.assertFalse(same(a, c))


class Engine(unittest.TestCase):
    def call(self, latent, **kw):
        def lift(z0, hw, latent_format, mask):
            return latent_format.process_out(UPS.upscale(latent_format.process_in(z0), hw, NEAREST)).to(z0)
        args = dict(low_model=tiny_h3_model(), positive=empty_cond(), negative=empty_cond(), latent_image=latent,
                    sampler_low=sampler("euler"), sampler_high=sampler("euler"), sigmas_low=SIG[:5].clone(),
                    sigmas_high=SIG[4:].clone(), seed=7, cfg=1.0, lowres_scale=0.5, upscale=lift)
        args.update(kw)
        return TP.two_pass(**args)

    def test_low_grid(self):
        self.assertEqual(TP.low_grid(68, 120, 0.5), (34, 60))
        self.assertEqual(TP.low_grid(6, 10, 0.75), (4, 8))
        self.assertEqual(TP.low_grid(2, 2, 0.25), (2, 2))

    def test_saved_low_res_pass_is_reused_as_it_is(self):
        class Store:
            saved, loads = None, 0

            def load_pass1(self):
                self.loads += 1
                return self.saved

            def save_pass1(self, x0, state):
                self.saved = (x0, state)

        store = Store()
        first, _ = self.call(av_latent(t=7, h=8, w=8, seed=6), store=store)
        self.assertIsNotNone(store.saved)

        real = TP.sample_pass
        calls = []

        def spy(model, noise, latent, masks, nested, pos, neg, cfg, smp, sigmas, seed, on_x0=None):
            calls.append(int(sigmas.numel()) - 1)
            return real(model, noise, latent, masks, nested, pos, neg, cfg, smp, sigmas, seed, on_x0=on_x0)

        TP.sample_pass = spy
        try:
            second, _ = self.call(av_latent(t=7, h=8, w=8, seed=6), store=store)
        finally:
            TP.sample_pass = real
        self.assertEqual(calls, [2])                 # only the high-res pass ran
        self.assertTrue(same(first, second))

    def test_low_only_stops_after_the_low_res_pass(self):
        full, low_full = self.call(av_latent(t=7, h=8, w=8, seed=6))
        take, low_take = self.call(av_latent(t=7, h=8, w=8, seed=6), low_only=True)
        self.assertEqual(tuple(take["samples"].unbind()[0].shape), (1, 24, 7, 8, 8))
        self.assertFalse(same(full, take))
        self.assertTrue(torch.equal(low_full["samples"].unbind()[0], low_take["samples"].unbind()[0]))

    def test_schedule_checks(self):
        for bad in (dict(sigmas_low=torch.tensor([1.0])), dict(sigmas_low=torch.tensor([0.5, 0.8])),
                    dict(sigmas_low=torch.tensor([1.0, 0.0])), dict(lowres_scale=0.1)):
            with self.assertRaises(TP.EngineError):
                self.call(av_latent(t=7, h=8, w=8), **bad)
        # a low-res schedule that ends at 0 is allowed for the official Remake recipe only
        self.call(av_latent(t=7, h=8, w=8), sigmas_low=torch.linspace(1, 0, 7), remake_low_complete=True)

    def test_errors_carry_h3md_prefix(self):
        with self.assertRaises(TP.EngineError) as cm:
            self.call(av_latent(t=7, h=8, w=8), lowres_scale=0.1)
        self.assertTrue(str(cm.exception).startswith("[H3MD Sampler]"))


class Upscaler(unittest.TestCase):
    def net(self, **kw):
        cfg = dict(in_channels=24, channels=32, in_blocks=3, out_blocks=2, dropout=0.1, attn=False, temporal_every=2,
                   temporal_kernel=5)
        cfg.update(kw)
        net = UPS.LatentResizer3D(**cfg)
        gen = torch.Generator().manual_seed(1)
        with torch.no_grad():
            for p in net.parameters():
                p.normal_(std=0.05, generator=gen)
        return cfg, net

    def test_layout_read_from_the_checkpoint(self):
        for kw in ({}, dict(attn=True), dict(temporal_every=0), dict(temporal_every=1, in_blocks=2, out_blocks=4),
                   dict(temporal_every=3, temporal_kernel=3, in_blocks=5, out_blocks=5, attn=True)):
            cfg, net = self.net(**kw)
            self.assertEqual(UPS._layout(net.state_dict()), cfg, kw)

    def test_not_an_upscaler(self):
        with self.assertRaises(UPS.UpscalerError):
            UPS._layout({"conv_in.weight": torch.zeros(8, 3, 3, 3)})
        cfg, net = self.net()
        sd = dict(net.state_dict())
        sd["extra.weight"] = torch.zeros(1)
        with self.assertRaises(UPS.UpscalerError):
            UPS._layout(sd)

    def test_runs_and_keeps_shape_dtype(self):
        cfg, net = self.net()
        UPS._networks["unit"] = net.train(False)
        try:
            z = torch.randn(1, 24, 7, 4, 6, dtype=torch.bfloat16)
            out = UPS.upscale(z, (8, 12), "unit")
            self.assertEqual(tuple(out.shape), (1, 24, 7, 8, 12))
            self.assertEqual(out.dtype, z.dtype)
            self.assertIs(UPS.upscale(z, (4, 6), "unit"), z)      # nothing to do
            self.assertTrue(UPS.forget("unit"))
            self.assertFalse(UPS.forget("unit"))
        finally:
            UPS._networks.pop("unit", None)

    def test_missing_file_says_where_to_get_one(self):
        with self.assertRaises(UPS.UpscalerError) as cm:
            UPS.upscale(torch.zeros(1, 24, 2, 4, 4), (8, 8), "no_such_upscaler.safetensors")
        self.assertIn("huggingface.co", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
