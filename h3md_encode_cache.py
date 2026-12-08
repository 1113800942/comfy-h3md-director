"""H3MD encode reuse (exp/hires-ref-crop, 2026-12-07): never encode the same input twice.

1. Reference pictures: a single picture is VAE-encoded once per process.  Every later segment (or run) that hands the
   same picture at the same size to the same VAE gets the stored latent - the same pictures hang on every segment of
   a long video.  Only single images are stored; reference videos (a different time window per segment) are not.
2. Segment encode: the whole result of H3MD Segment Encode (text encoder over prompt + pictures + video, picture /
   video / audio latents) is kept for the last few segments.  When the SAME segment is encoded again with exactly the
   same inputs (a rerun / redraw, a high-res run on an existing low-res take, a resumed run), the stored result is
   used.  The key covers the whole encode plan (JSON), the size option, the media files (size + modified time), the
   CLIP / VAE objects and the CLIP patches; anything that cannot be keyed (e.g. a depth tensor in the plan) is
   simply not cached.

Both stores hand out copies and hold strong references to the model objects they key on, so an object id is never
reused for a different model while an entry exists.  Same inputs -> same result, so the picture is unchanged.
"""
from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
from collections import OrderedDict

import torch

LOG = logging.getLogger("H3MD")
_TAG = "[H3MD EncodeCache]"
ENABLED = True              # developer switch (no UI)
IMAGE_MAX = 64              # stored picture latents
SEGMENT_MAX = 4             # stored segment encodes
SEGMENT_MAX_BYTES = 3 << 30  # one segment encode larger than this is not stored

_images: "OrderedDict[tuple, tuple]" = OrderedDict()     # key -> (vae, latent)
_segments: "OrderedDict[str, tuple]" = OrderedDict()     # key -> (holders, result)
stats = {"image_hit": 0, "image_miss": 0, "segment_hit": 0, "segment_miss": 0, "segment_skip": 0}


def clear():
    _images.clear()
    _segments.clear()
    for k in stats:
        stats[k] = 0


def _tensor_digest(t: torch.Tensor) -> str:
    c = t.detach().contiguous().cpu()
    h = hashlib.sha256()
    h.update(f"{tuple(c.shape)}|{c.dtype}".encode())
    h.update(c.view(torch.uint8).numpy().tobytes() if c.numel() else b"")
    return h.hexdigest()


class MemoImageVAE:
    """VAE view whose encode() stores single-picture latents; everything else goes to the real VAE."""

    def __init__(self, vae):
        self._vae = vae

    def __getattr__(self, name):
        return getattr(self._vae, name)

    def encode(self, pixels, *args, **kwargs):
        if not ENABLED or args or kwargs or not isinstance(pixels, torch.Tensor) or pixels.ndim != 4 \
                or int(pixels.shape[0]) != 1:
            return self._vae.encode(pixels, *args, **kwargs)
        key = (id(self._vae), _tensor_digest(pixels))
        hit = _images.get(key)
        if hit is not None and hit[0] is self._vae:
            _images.move_to_end(key)
            stats["image_hit"] += 1
            return hit[1].clone()
        z = self._vae.encode(pixels)
        stats["image_miss"] += 1
        if isinstance(z, torch.Tensor):
            _images[key] = (self._vae, z.detach().clone())
            while len(_images) > IMAGE_MAX:
                _images.popitem(last=False)
        return z


def memo_vae(vae):
    if vae is None or not ENABLED or isinstance(vae, MemoImageVAE):
        return vae
    return MemoImageVAE(vae)


def _media_stats(obj, resolve, out):
    """(file, size, mtime) of every 'file' entry in the plan (media, keyframes); raises when a file can't be read."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "file" and isinstance(v, str) and v:
                p = resolve(v)
                st = os.stat(p)
                out.append((v, st.st_size, st.st_mtime_ns))
            else:
                _media_stats(v, resolve, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _media_stats(v, resolve, out)


def _clip_patch_sig(clip):
    try:
        patcher = getattr(clip, "patcher", None)
        patches = getattr(patcher, "patches", None) or {}
        return sorted((str(k), repr([(p[0], getattr(p[1], "shape", None)) for p in v])) for k, v in patches.items())
    except Exception:
        return None


def segment_key(enc_plan: dict, k: int, clip, vae, audio_vae, ref_image_size, resolve):
    """Key of one segment encode, or None when it cannot be keyed safely."""
    try:
        plan_json = json.dumps(enc_plan, sort_keys=True, ensure_ascii=False)   # tensors etc. -> TypeError -> None
        files = []
        _media_stats(enc_plan, resolve, files)
        sig = {"plan": hashlib.sha256(plan_json.encode("utf-8")).hexdigest(), "k": int(k),
               "size": str(ref_image_size), "files": sorted(files),
               "objs": [id(clip), id(vae), id(audio_vae)], "clip_patches": _clip_patch_sig(clip)}
        return hashlib.sha256(json.dumps(sig, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    except Exception:
        return None


def _nbytes(obj) -> int:
    if isinstance(obj, torch.Tensor):
        return obj.numel() * obj.element_size()
    if isinstance(obj, dict):
        return sum(_nbytes(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return sum(_nbytes(v) for v in obj)
    return 0


def _sync():
    try:
        if torch.cuda.is_available():
            torch.cuda.synchronize()
    except Exception:
        pass


class TimedClip:
    """CLIP view that times the text encoder for the log (2026-12-07, measuring only): tokenize, then moving the
    encoder onto the GPU (the same load_models_gpu call the encode makes first, done a moment earlier so it can be
    timed on its own), then the encode itself.  Results are unchanged."""

    def __init__(self, clip, timing):
        self._clip, self._t = clip, timing

    def __getattr__(self, name):
        return getattr(self._clip, name)

    def tokenize(self, *args, **kwargs):
        import time
        t0 = time.perf_counter()
        out = self._clip.tokenize(*args, **kwargs)
        self._t["tokenize"] = self._t.get("tokenize", 0.0) + time.perf_counter() - t0
        return out

    def encode_from_tokens_scheduled(self, *args, **kwargs):
        import time
        t0 = time.perf_counter()
        try:
            import comfy.model_management as mm
            patcher = getattr(self._clip, "patcher", None)
            if patcher is not None:
                mm.load_models_gpu([patcher])
                _sync()
        except Exception:
            pass
        t1 = time.perf_counter()
        out = self._clip.encode_from_tokens_scheduled(*args, **kwargs)
        _sync()
        t2 = time.perf_counter()
        self._t["load"] = self._t.get("load", 0.0) + t1 - t0
        self._t["encode"] = self._t.get("encode", 0.0) + t2 - t1
        self._t["calls"] = self._t.get("calls", 0) + 1
        return out


def encode_segment(encoder, enc_plan, k, clip, vae, audio_vae, ref_image_size, resolve, where=""):
    """encoder.encode(enc_plan, k, clip, vae, audio_vae, ref_image_size), with the two stores."""
    if not ENABLED:
        return encoder.encode(enc_plan, k, clip, vae, audio_vae, ref_image_size)
    key = segment_key(enc_plan, k, clip, vae, audio_vae, ref_image_size, resolve)
    if key is not None:
        hit = _segments.get(key)
        if hit is not None and hit[0][0] is clip and hit[0][1] is vae and hit[0][2] is audio_vae:
            try:
                res = copy.deepcopy(hit[1])
            except Exception:
                res = None
                _segments.pop(key, None)
            if res is not None:
                _segments.move_to_end(key)
                stats["segment_hit"] += 1
                LOG.info("%s %s: same inputs as an earlier encode - stored result used (text encoder and VAE "
                         "skipped)", _TAG, where)
                return res
    import time
    before = stats["image_hit"]
    timing = {}
    t0 = time.perf_counter()
    out = encoder.encode(enc_plan, k, TimedClip(clip, timing), memo_vae(vae), audio_vae, ref_image_size)
    _sync()
    total = time.perf_counter() - t0
    if timing.get("calls"):
        LOG.info("%s %s timing: whole encode %.1fs = text encoder to GPU %.1fs + text encoder run %.1fs (%d call(s)) "
                 "+ tokenize %.1fs + the rest (VAE, media) %.1fs", _TAG, where, total, timing["load"],
                 timing["encode"], timing["calls"], timing.get("tokenize", 0.0),
                 total - timing["load"] - timing["encode"] - timing.get("tokenize", 0.0))
    if stats["image_hit"] > before:
        LOG.info("%s %s: %d reference picture(s) taken from the picture store (VAE skipped)", _TAG, where,
                 stats["image_hit"] - before)
    if key is None:
        stats["segment_skip"] += 1
        return out
    stats["segment_miss"] += 1
    if _nbytes(out) <= SEGMENT_MAX_BYTES:
        try:
            _segments[key] = ((clip, vae, audio_vae), copy.deepcopy(out))
        except Exception as exc:   # something in the result can't be copied: not stored, run unaffected
            LOG.info("%s %s: result not stored (%s)", _TAG, where, type(exc).__name__)
        while len(_segments) > SEGMENT_MAX:
            _segments.popitem(last=False)
    return out
