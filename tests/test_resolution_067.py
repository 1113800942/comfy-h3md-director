"""0.6.7 H3MD Resolution: the size maths (the JS preview uses the same formulas)."""
import json

import h3md_resolution as R


def test_default_is_1920x1088():
    assert R.compute({}) == (1920, 1088)            # 16:9, 2.1 MP, snap 32


def test_modes_and_snap():
    assert R.compute({"ratio": "9:16"}) == (1088, 1920)
    assert R.compute({"ratio": "1:1", "size_mode": "min", "value_min": 1024, "snap": 64}) == (1024, 1024)
    assert R.compute({"ratio": "16:9", "size_mode": "max", "value_max": 1664, "snap": 32}) == (1664, 928)
    assert R.compute({"mode": "ratio", "ratio_w": 4, "ratio_h": 3, "size_mode": "min", "value_min": 960, "snap": 16}) == (1280, 960)
    assert R.compute({"mode": "dims", "dims_w": 1664, "dims_h": 960, "snap": 32}) == (1664, 960)
    assert R.compute({"mode": "dims", "dims_w": 1001, "dims_h": 999, "snap": 1}) == (1001, 999)
    assert R.compute({"mode": "dims", "dims_w": 1001, "dims_h": 999, "snap": 8}) == (1000, 1000)


def test_each_tab_has_its_own_snap_and_size():
    st = {"mode": "dims", "dims_w": 1000, "dims_h": 1000, "snap": 32, "snap_dims": 8}
    assert R.compute(st) == (1000, 1000)                      # the dims tab's own snap (8), not the shared 32
    st = {"mode": "ratio", "ratio_w": 1, "ratio_h": 1, "size_mode": "min", "value_min": 1024, "ratio_value_min": 512}
    assert R.compute(st) == (512, 512)                        # custom ratio keeps its own size


def test_bad_values_fall_back():
    assert R.compute({"ratio": "abc", "snap": 7}) == (1920, 1088)
    assert R.compute({"mode": "dims", "dims_w": 99999, "dims_h": 10}) == (8192, 64)


def test_node_output():
    out = R.H3MDResolution().run(json.dumps({"mode": "dims", "dims_w": 960, "dims_h": 1664}))
    assert out["result"] == (960, 1664) and out["ui"]["h3md_resolution"][0]["width"] == 960
