"""0.7.1 person swap: every block the Director cuts says who is on screen and what they look like (h3md_presence)."""
import importlib.util
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
import h3md_autosplit as AS  # noqa: E402
import h3md_presence as PR  # noqa: E402
import h3md_window as W  # noqa: E402

_p = os.path.join(ROOT, "skills", "h3md-multiswap-ref2va", "tools", "check_blocks.py")
_s = importlib.util.spec_from_file_location("check_blocks", _p)
CB = importlib.util.module_from_spec(_s)
_s.loader.exec_module(CB)

HAIR = ["black", "brown", "red", "grey", "blond"]


def prompt(n, body):
    defs = "\n".join(f"<Subject {i}> is a person with {HAIR[i - 1]} hair, dark eyes and light skin from <Picture {i}>, "
                     f"wearing a shirt number {i} and white shoes, replacing the man in <Video 1> - tall." for i in range(1, n + 1))
    return (f"subject_definitions:\n{defs}\n<Subject 9> is the hall from <Video 1>.\n<Video 1> is the complete "
            f"30.000-second source segment at 24 fps.\n\nsummary:\n[video editing] Replace them.\n\nretention_analysis:\n"
            f"<Subject 1>: fully_preserved.\n\ndetailed_description:\n{body}\n\noverall_soundscape:\nN/A.\n\n"
            f"non_diegetic_music:\nN/A.")


STILL = prompt(5, "One handheld shot. [0s stage] <Subject 1>, <Subject 2>, <Subject 3>, <Subject 4> and <Subject 5> "
                  "stand in a row and sing.")
MOVE = prompt(3, "[0s stage] <Subject 1> is on the left, facing <Subject 2>. [4s] <Subject 1> waves. "
                 "[8s stage] <Subject 2> is alone in the middle. [12s stage] <Subject 2> is on the left and "
                 "<Subject 1> and <Subject 3> are on the right.")


def body(p, a, b, lo=None, hi=None):
    t, n = W.timed_window_prompt(p, a, b, a if lo is None else lo, b if hi is None else hi)
    return t.split("detailed_description:")[1].split("overall_soundscape")[0].strip(), n, t


class Presence(unittest.TestCase):
    def test_looks(self):
        look = PR.looks(STILL)
        self.assertEqual(sorted(look), [1, 2, 3, 4, 5])          # not the hall
        self.assertEqual(look[1], "a person with black hair, dark eyes and light skin, wearing a shirt number 1 and white shoes")

    def test_still_long_take_every_cut(self):
        """30 s, nobody moves, one sentence at the start: every block still has all five people."""
        fails, count = CB.check_segment(W, AS, {"prompt": STILL, "length": 719}, True)
        self.assertEqual(fails, [])
        self.assertGreater(count, 15)
        text, n, _ = body(STILL, 442, 685)
        self.assertEqual(n, 0)
        self.assertTrue(text.startswith("<Subject 1>, a person with black hair"))
        self.assertIn(PR.STEADY, text)

    def test_leaves_and_comes_back(self):
        text, _, _ = body(MOVE, 0, 360)
        self.assertEqual(text.count("a person with black hair"), 2)     # Subject 1: at the start and when he is back
        self.assertEqual(text.count("a person with brown hair"), 1)     # Subject 2 never left
        text, _, _ = body(MOVE, 200, 280)                               # only Subject 2 on screen
        self.assertNotIn("<Subject 1>", text)
        self.assertNotIn("<Subject 3>", text)

    def test_stage_to_all_blocks_action_to_one(self):
        """A stage change in the overlap is told to both blocks, an action only to the one that owns it."""
        first, n1, _ = body(MOVE, 0, 243, 0, 243)
        late, n2, _ = body(MOVE, 72, 315, 243, 315)
        self.assertEqual((n1, n2), (1, 0))
        self.assertIn("At about 8.0 s into this part, <Subject 2>", first)
        self.assertIn("At about 5.0 s into this part, <Subject 2>", late)
        self.assertNotIn("waves", late)

    def test_video_seconds_of_the_block(self):
        self.assertIn("complete 5.000-second", body(MOVE, 0, 120)[2])

    def test_possessive_only(self):
        self.assertEqual(PR.describe("<Subject 2>'s hand is raised.", {2: "a man, wearing a coat"}, set()),
                         "<Subject 2>'s hand is raised. <Subject 2> is a man, wearing a coat.")

    def test_without_stage_marks_nothing_changes(self):
        p = prompt(2, "Shared text. [0s] <Subject 1> waves. [6s] <Subject 2> bows. [9s cut] A street. [11s] He runs.")
        parts = W.split_timed_prompt(p)
        self.assertEqual((parts.stages, len(parts)), ((), 5))
        text, n, _ = body(p, 100, 200, 100, 200)
        self.assertEqual(n, 1)
        self.assertTrue(text.startswith("Shared text."))
        self.assertNotIn("a person with", text)

    def test_checker_catches_the_2026_12_14_failure(self):
        bare = prompt(2, "The people are <Subject 1> and <Subject 2>. [0s] <Subject 1> waves. [8s] <Subject 2> is behind <Subject 1>.")
        self.assertTrue(CB.check_segment(W, AS, {"prompt": bare, "length": 379}, True)[0])
        off = MOVE.replace("[4s] <Subject 1> waves.", "[9s] <Subject 1> waves.")
        self.assertTrue(any("does not put on screen" in f for f in CB.check_segment(W, AS, {"prompt": off, "length": 379}, True)[0]))
        faceless = STILL.replace("with red hair, dark eyes and light skin ", "")
        self.assertTrue(any("<Subject 3>" in f for f in CB.check_segment(W, AS, {"prompt": faceless, "length": 379}, True)[0]))


if __name__ == "__main__":
    unittest.main()
