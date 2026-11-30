# H3MD Resolution (0.6.7): width / height from an aspect ratio + a size, snapped to a multiple (off / 8 / 16 / 32 / 64).
# A general node: its two INT outputs go to the H3MD Control Panel or to any other node (H3 Image, Qwen Image ...).
# Connected to an H3MD Control Panel, Import plan on the Director writes the plan's size into it; a later change by
# hand wins (the value on the node at run time is what runs).
# The look follows the AspectRatio node of ComfyUI-Dehypnotic (MIT License, Copyright (c) 2026 Dehypnotic); the code
# here is our own, without its image / VAE / latent / scaling parts.
import json
import math

TAG = "[H3MD Resolution]"
SNAPS = (1, 8, 16, 32, 64)
DEFAULT_STATE = {
    "mode": "preset",            # preset | ratio | dims
    "ratio": "16:9",             # preset ratio
    "size_mode": "mp",           # min (short side) | max (long side) | mp (megapixels)
    "value_min": 1088, "value_max": 1920, "value_mp": 2.1,
    "ratio_w": 4, "ratio_h": 3,  # custom ratio
    "dims_w": 1920, "dims_h": 1088,
    "snap": 32,
    "slots": ["16:9", "3:2", "1:1"],   # the three small user presets
    "from_plan": False,          # the size was written by Import plan (cleared by any change by hand)
}


def _num(v, d):
    try:
        v = float(v)
        return v if math.isfinite(v) else d
    except (TypeError, ValueError):
        return d


def parse_ratio(text, default=(16.0, 9.0)):
    try:
        a, b = str(text).split(" ")[0].split(":")
        a, b = float(a), float(b)
        if a > 0 and b > 0:
            return a, b
    except (ValueError, AttributeError):
        pass
    return default


def snap_to(v, step):
    """nearest multiple of step, at least 64"""
    return max(64, int(math.floor(v / step + 0.5)) * step)


def size_from_ratio(r, size_mode, value):
    """(width, height) before snapping for ratio r = w / h"""
    if size_mode == "min":            # value = short side
        return (value * r, value) if r >= 1 else (value, value / r)
    if size_mode == "max":            # value = long side
        return (value, value / r) if r >= 1 else (value * r, value)
    area = max(0.01, value) * 1_000_000   # megapixels
    w = math.sqrt(area * r)
    return w, w / r


def compute(state) -> tuple:
    s = dict(DEFAULT_STATE)
    if isinstance(state, dict):
        s.update(state)
    mode = s.get("mode")
    # each tab keeps its own snap (snap_preset / snap_ratio / snap_dims), else the shared 'snap' (like the original)
    snap = int(_num(s.get("snap_" + str(mode), s.get("snap")), 32))
    if snap not in SNAPS:
        snap = 32
    if mode == "dims":
        w, h = _num(s.get("dims_w"), 1920), _num(s.get("dims_h"), 1088)
    else:
        if mode == "ratio":
            rw, rh = _num(s.get("ratio_w"), 4), _num(s.get("ratio_h"), 3)
            rw, rh = (rw, rh) if rw > 0 and rh > 0 else (4.0, 3.0)
        else:
            rw, rh = parse_ratio(s.get("ratio"))
        sm = s.get("size_mode") if s.get("size_mode") in ("min", "max", "mp") else "mp"
        key = ("ratio_value_" if mode == "ratio" else "value_") + sm   # custom ratio keeps its own sizes
        value = _num(s.get(key, s.get("value_" + sm)), DEFAULT_STATE["value_" + sm])
        w, h = size_from_ratio(rw / rh, sm, value)
    w, h = snap_to(w, snap), snap_to(h, snap)
    return max(64, min(w, 8192)), max(64, min(h, 8192))


class H3MDResolution:
    DESCRIPTION = ("Width and height from an aspect ratio and a size (short side, long side or megapixels), or typed in, "
                   "snapped to a multiple (off / 8 / 16 / 32 / 64; 32 for MiniMax H3). Connect it to the H3MD Control "
                   "Panel or to any node that takes a width / height. Connected to the Control Panel, Import plan writes "
                   "the plan's size into it; a later change by hand wins.")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"state": ("STRING", {"default": json.dumps(DEFAULT_STATE),
                                                  "tooltip": "Settings of this node (set with its buttons)."})},
                "hidden": {"unique_id": "UNIQUE_ID"}}

    RETURN_TYPES = ("INT", "INT")
    RETURN_NAMES = ("width", "height")
    OUTPUT_TOOLTIPS = ("Width in pixels.", "Height in pixels.")
    FUNCTION = "run"
    CATEGORY = "H3MD"

    def run(self, state, unique_id=None):
        try:
            st = json.loads(state) if state else {}
        except (ValueError, TypeError):
            st = {}
        w, h = compute(st)
        return {"ui": {"h3md_resolution": [{"width": w, "height": h}]}, "result": (w, h)}


NODE_CLASS_MAPPINGS = {"H3MDResolution": H3MDResolution}
NODE_DISPLAY_NAME_MAPPINGS = {"H3MDResolution": "H3MD Resolution"}
