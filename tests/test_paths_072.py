"""0.7.2: typed paths of the keyframe nodes and Ref Splice stay inside the folders H3MD may use (Registry review)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import h3md_fixtures  # noqa: E402,F401
import folder_paths  # noqa: E402
import h3md_keyframe as K  # noqa: E402
import h3md_keyframe_nodes as N  # noqa: E402
import h3md_paths as P  # noqa: E402
import h3md_ref_splice as S  # noqa: E402


class TypedPaths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = os.path.realpath(self.tmp.name)
        self.dirs = {n: os.path.join(root, n) for n in ("input", "output", "temp", "output_other", "secret", "extra")}
        for d in self.dirs.values():
            os.makedirs(d)
            for f in ("a.mp4", "a.json", "a.txt"):
                Path(d, f).write_text("x", encoding="utf-8")
        self.patches = [mock.patch.object(folder_paths, f"get_{n}_directory", lambda n=n: self.dirs[n])
                        for n in ("input", "output", "temp")]
        self.patches.append(mock.patch.object(P, "folders", lambda: [self.dirs["extra"]]))
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def f(self, d, n):
        return os.path.join(self.dirs[d], n)

    def test_allowed(self):
        self.assertTrue(os.path.samefile(N.resolve_video("a.mp4"), self.f("input", "a.mp4")))
        for d in ("input", "output", "extra"):
            self.assertEqual(N.resolve_video(self.f(d, "a.mp4")), self.f(d, "a.mp4"))
        self.assertTrue(os.path.samefile(N.H3MDKeyframeImport._path("a.json"), self.f("input", "a.json")))

    def test_refused(self):
        for bad in (self.f("secret", "a.mp4"), "../secret/a.mp4"):
            with self.assertRaises(K.KeyframeError):
                N.resolve_video(bad)
        for bad in (self.f("secret", "a.json"), "../secret/a.json", self.f("input", "a.txt")):
            with self.assertRaises(K.KeyframeError):
                N.H3MDKeyframeImport._path(bad)

    def test_splice_prefix(self):
        out = self.dirs["output"]
        for good in ("plans/x", "x", os.path.join(out, "x"), self.f("extra", "x")):
            S.out_target(good, out)
        for bad in ("../output_other/x", "../../x", self.f("secret", "x"), self.f("output_other", "x")):
            with self.assertRaises(S.SpliceError):
                S.out_target(bad, out)


if __name__ == "__main__":
    unittest.main()
