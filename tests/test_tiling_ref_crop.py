"""exp/hires-ref-crop (2026-12-07): in the high-res strips a time- and shape-aligned reference video is cropped to the
part that matches the strip; its rows keep the whole reference's positions.  CPU checks with core's own PackedLayout
and a tiny real H3 network."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import h3md_fixtures as FX  # noqa: E402
import torch  # noqa: E402
import h3md_tiled_hires as T  # noqa: E402
from comfy.ldm.minimax.model import PackedLayout  # noqa: E402

TT, H, W = 3, 24, 16          # target latent: 3 frames, 24 x 16 (portrait)
AXIS = 3                      # strips along H


def refs(guide_t=TT, gh=36, gw=24, image=True, audio=False):
    g = torch.randn(1, 24, guide_t, gh, gw, generator=torch.Generator().manual_seed(1))
    guide = {"kind": "video_audio" if audio else "video", "latent": g, "latent_t": guide_t,
             "latent_h": gh, "latent_w": gw, "ref_audio_t": 5 if audio else 0}
    if audio:
        guide["audio_latent"] = torch.randn(1, 32, 2, 5)
    out = []
    if image:
        p = torch.randn(1, 24, 1, 10, 8, generator=torch.Generator().manual_seed(2))
        out.append({"kind": "image", "latent": p, "latent_t": 1, "latent_h": 10, "latent_w": 8, "ref_audio_t": 0})
    out.append(guide)
    return out


def payload(rs):
    return {"refs": rs, "cond_video_latents": [r["latent"] for r in rs if "latent" in r]}


class Gate(unittest.TestCase):
    def test_aligned_video_is_cropped(self):
        self.assertIsNone(T.ref_crop_reason(refs(image=False)[0], TT, (H, W)))

    def test_not_time_aligned_kept_whole(self):
        self.assertIn("time-aligned", T.ref_crop_reason(refs(guide_t=5, image=False)[0], TT, (H, W)))

    def test_other_aspect_kept_whole(self):
        self.assertIn("aspect", T.ref_crop_reason(refs(gh=24, gw=24, image=False)[0], TT, (H, W)))

    def test_images_never_cropped(self):
        self.assertIsNotNone(T.ref_crop_reason(refs()[0], TT, (H, W)))


class Spans(unittest.TestCase):
    def test_spans_cover_reference_and_are_even(self):
        spans = T.tile_spans(H, 4, 4)
        got = [T.ref_span(H, 36, s, e, 4) for s, e, _ in spans]
        self.assertEqual(got[0][0], 0)
        self.assertEqual(got[-1][1], 36)
        for (a, b), (c, d) in zip(got, got[1:]):
            self.assertLessEqual(c, b)          # no gap between neighbours
        for a, b in got:
            self.assertEqual(a % 2, 0)
            self.assertTrue(b % 2 == 0 or b == 36)
            self.assertLess(b - a, 36)          # really smaller than the whole reference


class Layout(unittest.TestCase):
    def check(self, rs_list, axis=AXIS):
        pay = payload(rs_list)
        spans = T.tile_spans(H if axis == 3 else W, 3, 4)
        hw = (H, W)
        for s, e, _ in spans:
            tp = T.tile_payload(pay, axis, s, e, hw, target_t=TT, overlap=4)
            crops = tp.pop("_h3md_ref_crops")
            tp.pop("_h3md_ref_notes")
            th, tw = (e - s, W) if axis == 3 else (H, e - s)
            sig = (7, TT, th, tw, 9)
            lay = T.tile_layout_with_full_positions(tp, sig, (H, W), axis, s, e,
                                                    full_refs=pay["refs"] if crops else None, ref_crops=crops)
            T.check_tile_layout(lay, tp)
            full = PackedLayout(7, TT, H, W, 9, refs=pay["refs"])
            ref_f = [(a, b) for a, b, k in full.segments if k == "ref_img"]
            ref_t = [(a, b) for a, b, k in lay.segments if k == "ref_img"]
            self.assertEqual(len(ref_f), len(ref_t))
            for (fa, fb), (ta, tb), c in zip(ref_f, ref_t, crops or [None] * len(ref_f)):
                fpos = full.position_ids[fa:fb]
                tpos = lay.position_ids[ta:tb]
                if c is None:
                    self.assertTrue(torch.equal(fpos, tpos))
                    continue
                vt, rh, rw, a, b = c
                grid = fpos.reshape(vt, (rh + 1) // 2, (rw + 1) // 2, 3)
                want = grid[:, a // 2:(b + 1) // 2] if axis == 3 else grid[:, :, a // 2:(b + 1) // 2]
                self.assertTrue(torch.equal(want.reshape(-1, 3), tpos))
            # everything that is not a reference keeps the old positions
            old = T.tile_layout_with_full_positions(T.tile_payload(dict(pay, refs=pay["refs"]), axis, s, e, hw),
                                                    sig, (H, W), axis, s, e)
            for (oa, ob, k), (na, nb, k2) in zip(old.segments, lay.segments):
                self.assertEqual(k, k2)
                if k in ("text", "video", "audio", "cond", "cond_audio", "ref_audio"):
                    self.assertTrue(torch.equal(old.position_ids[oa:ob], lay.position_ids[na:nb]), k)

    def test_image_plus_guide(self):
        self.check(refs())

    def test_guide_with_soundtrack(self):
        self.check(refs(audio=True))

    def test_width_axis(self):
        self.check(refs(), axis=4)

    def test_unaligned_guide_unchanged(self):
        self.check(refs(guide_t=5))


class Planner(unittest.TestCase):
    def test_planner_counts_cropped_rows(self):
        conds = {"positive": [{"cross_attn": torch.zeros(1, 7, 8), "minimax_refs": refs()}]}
        c = T.croppable_ref_videos(conds, None, (1, 24, TT, H, W))
        self.assertEqual(len(c), 1)
        whole = c[0][3]
        strip = max(T.ref_strip_rows(c[0], AXIS, H, s, e, 4) for s, e, _ in T.tile_spans(H, 4, 4))
        self.assertLess(strip, whole)

    def test_planner_skips_unaligned(self):
        conds = {"positive": [{"cross_attn": torch.zeros(1, 7, 8), "minimax_refs": refs(guide_t=5)}]}
        self.assertEqual(T.croppable_ref_videos(conds, None, (1, 24, TT, H, W)), [])


class Forward(unittest.TestCase):
    """Plumbing: with the crop forced to the whole reference, the strip forward must equal the old one exactly."""

    def run_joint(self, rs):
        patcher = FX.tiny_h3_model()
        net = patcher.model.diffusion_model
        spans = T.tile_spans(H, 3, 4)
        state = T._JointState()
        state.joint = {"axis": AXIS, "spans": spans, "windows": T.joint_windows(spans), "hw": (H, W), "overlap": 4}
        g = torch.Generator().manual_seed(3)
        video = torch.randn(1, 24, TT, H, W, generator=g)
        audio = torch.randn(1, 32, 2, FX.audio_length(TT), generator=g)
        ctx = torch.randn(1, 7, FX.TEXT_WIDTH, generator=g)
        t = torch.tensor([500.0])

        def ex(x, ts, c, to, minimax_payload=None, **kw):
            return net._forward(x, ts, c, to, minimax_payload=minimax_payload, **kw)
        with torch.no_grad():
            return T._joint_forward(state, ex, [video, audio], t, ctx, {}, minimax_payload=payload(rs))[0]

    def test_whole_crop_equals_old(self):
        old_flag, old_span = T.REF_CROP, T.ref_span
        try:
            T.REF_CROP = False
            a = self.run_joint(refs())
            T.REF_CROP = True
            T.ref_span = lambda tl, rl, s, e, ov: (0, rl)
            b = self.run_joint(refs())
        finally:
            T.REF_CROP, T.ref_span = old_flag, old_span
        self.assertTrue(torch.allclose(a, b, atol=1e-6), (a - b).abs().max())

    def test_cropped_runs(self):
        out = self.run_joint(refs())
        self.assertEqual(tuple(out.shape), (1, 24, TT, H, W))
        self.assertTrue(torch.isfinite(out).all())


if __name__ == "__main__":
    unittest.main()
