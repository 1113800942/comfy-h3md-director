"""0.6.7 试镜只跑低清 (trial low-res only): Control Panel suffix, Loop parsing, *_lowres file name."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import h3md_fixtures  # noqa: E402,F401
import h3md_loop as L  # noqa: E402
import h3md_stream_save as SS  # noqa: E402


def test_split_trial_lowres():
    assert L.split_trial_lowres("2 lowres") == ("2", True)
    assert L.split_trial_lowres("1-2, 4 LOWRES") == ("1-2, 4", True)
    assert L.split_trial_lowres("3") == ("3", False)
    assert L.split_trial_lowres("") == ("", False)
    assert L.parse_segments(L.split_trial_lowres("2 lowres")[0], 5) == [1]


def test_lowres_prefix():
    assert SS.lowres_prefix("video/H3MD", {"lowres": True}) == "video/H3MD_lowres"
    assert SS.lowres_prefix("video/H3MD", {}) == "video/H3MD"
    assert SS.lowres_prefix("video/H3MD_lowres", {"lowres": True}) == "video/H3MD_lowres"
    assert SS.lowres_prefix("video/H3MD", None) == "video/H3MD"
