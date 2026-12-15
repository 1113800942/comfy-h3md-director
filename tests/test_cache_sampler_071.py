"""0.7.1: the sampler is part of the segment cache key (12-15: er_sde and euler shared one resume folder)."""
import functools
import inspect
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import h3md_fixtures  # noqa: E402,F401
import comfy.samplers as S  # noqa: E402
import h3md_cache as C  # noqa: E402
import h3md_loop as L  # noqa: E402

sig = C.sampler_signature


class SamplerSignature(unittest.TestCase):
    def test_every_core_sampler_differs_and_is_stable(self):
        got = {n: sig(S.sampler_object(n)) for n in S.SAMPLER_NAMES}
        self.assertEqual(len(set(got.values())), len(got))
        for n, v in got.items():   # a fresh object of the same sampler: same key
            self.assertEqual(v, sig(S.sampler_object(n)), n)

    def test_options_count(self):
        self.assertNotEqual(sig(S.ksampler("euler")), sig(S.ksampler("euler", {"s_churn": 0.5})))
        self.assertNotEqual(sig(S.ksampler("er_sde", {"s_noise": 1.0})), sig(S.ksampler("er_sde", {"s_noise": 0.9})))

    def test_wrapped_samplers(self):
        def wrap(inner, amount):
            def fn(model, x, sigmas, **kw):
                return inner, amount
            return S.KSAMPLER(fn, {"wrapped": inner})
        e, r = S.sampler_object("euler"), S.sampler_object("er_sde")
        self.assertEqual(sig(wrap(e, 1)), sig(wrap(S.sampler_object("euler"), 1)))
        self.assertNotEqual(sig(wrap(e, 1)), sig(wrap(r, 1)))
        self.assertNotEqual(sig(wrap(e, 1)), sig(wrap(e, 2)))
        p = S.KSAMPLER(functools.partial(e.sampler_function, s_churn=0.1))
        self.assertNotEqual(sig(p), sig(e))

    def test_unknown_object_never_stops_a_run(self):
        for x in (None, object(), "x"):
            self.assertTrue(sig(x))

    def test_run_folder_differs(self):
        base = lambda n: C.split_settings({"sampler_name": sig(S.sampler_object(n))})[0]
        self.assertNotEqual(base("euler"), base("er_sde"))

    def test_loop_uses_it(self):
        self.assertIn("C.sampler_signature(sampler)", inspect.getsource(L))


if __name__ == "__main__":
    unittest.main()
