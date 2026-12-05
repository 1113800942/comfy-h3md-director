"""H3MD feed-forward row chunking (own code, 2026-10-29) - lower peak VRAM for one model evaluation.

The H3 DiT feed-forward (comfy.ldm.minimax.model.MLP: fc1 -> swiglu -> fc2) materialises a [rows, 2 x ffn] tensor
for the whole packed sequence at once; on long / large segments that is one of the largest single allocations of a
step.  With chunking the MLP runs on `rows` sequence rows at a time and writes into one output tensor.  Every row is
computed exactly as before (the MLP has no interaction between rows), only the peak memory changes.

Used by the H3MD Sampler (input ff_chunk_rows, both passes) and by the high-res tiling's out-of-memory retry (as the
last step after the most strips).  It replaces the selflift-Avatar highres_token_chunk option, which never took
effect in H3MD (that code was removed together with selflift-Avatar).
"""

from __future__ import annotations

import contextlib
import logging
import threading

import torch

LOG = logging.getLogger("H3MD")
_TAG = "[H3MD FF chunk]"
WRAPPER_KEY = "h3md_ff_chunk"
OOM_RETRY_ROWS = 8192   # rows used by the tiling OOM retry
_LOCK = threading.RLock()
_ACTIVE = []            # stack of limits (nested wrappers: the smallest slice wins)


def _mlp_class():
    import comfy.ldm.minimax.model as MM
    return MM.MLP


def rows_for(limit, n: int) -> int:
    """Rows per slice a limit asks for on a sequence of n rows (0 = no slicing).  A limit is a fixed row count, or
    (parts, min_rows): the sequence in `parts` equal slices, only when it is longer than `min_rows`."""
    if isinstance(limit, tuple):
        parts, min_rows = int(limit[0]), int(limit[1])
        return -(-n // parts) if parts > 1 and n > min_rows else 0
    return int(limit or 0)


def chunked_forward(orig, rows):
    """`orig` (the MLP forward) run on slices of the sequence.  `rows`: one limit or a list of limits (the smallest
    slice wins)."""
    limits = list(rows) if isinstance(rows, list) else [rows]

    def forward(self, x):
        n = int(x.shape[-2]) if x.ndim >= 2 else 0
        asked = [r for r in (rows_for(lim, n) for lim in limits) if r > 0]
        step = min(asked) if asked else 0
        if step <= 0 or n <= step:
            return orig(self, x)
        first = orig(self, x.narrow(-2, 0, step))
        out = torch.empty(tuple(x.shape[:-2]) + (n, first.shape[-1]), dtype=first.dtype, device=first.device)
        out.narrow(-2, 0, step).copy_(first)
        del first
        for i in range(step, n, step):
            k = min(step, n - i)
            out.narrow(-2, i, k).copy_(orig(self, x.narrow(-2, i, k)))
        return out
    forward.h3md_chunked = True
    return forward


@contextlib.contextmanager
def chunked_mlp(rows):
    """While active, every H3 MLP forward runs in slices: at most `rows` sequence rows at a time, or - with a
    (parts, min_rows) limit - in `parts` slices when the sequence is longer than min_rows."""
    limit = rows if isinstance(rows, tuple) else int(rows or 0)
    if not isinstance(limit, tuple) and limit <= 0:
        yield
        return
    cls = _mlp_class()
    with _LOCK:
        if not _ACTIVE:
            _ACTIVE.append(cls.forward)          # bottom of the stack = the original forward
        _ACTIVE.append(limit)
        cls.forward = chunked_forward(_ACTIVE[0], list(_ACTIVE[1:]))
    try:
        yield
    finally:
        with _LOCK:
            _ACTIVE.remove(limit)
            if len(_ACTIVE) == 1:
                cls.forward = _ACTIVE.pop()
            else:
                cls.forward = chunked_forward(_ACTIVE[0], list(_ACTIVE[1:]))


def with_ff_chunk(model, rows: int):
    """Clone of `model` whose diffusion-model calls run with chunked_mlp(rows); `model` itself when rows <= 0."""
    rows = int(rows or 0)
    if model is None or rows <= 0:
        return model
    import comfy.patcher_extension
    m = model.clone()

    def diffusion(executor, *a, **k):
        with chunked_mlp(rows):
            return executor(*a, **k)

    m.add_wrapper_with_key(comfy.patcher_extension.WrappersMP.DIFFUSION_MODEL, WRAPPER_KEY, diffusion)
    return m


SPLIT_KEY = "h3md_ff_split"


def with_ff_split(model, parts: int, min_rows: int):
    """Clone of `model` whose diffusion-model calls run every H3 feed-forward in `parts` slices when the sequence is
    longer than `min_rows` (the H3MD Chunk FeedForward node); `model` itself when parts <= 1."""
    parts, min_rows = int(parts or 0), int(min_rows or 0)
    if model is None or parts <= 1:
        return model
    import comfy.patcher_extension
    m = model.clone()

    def diffusion(executor, *a, **k):
        with chunked_mlp((parts, min_rows)):
            return executor(*a, **k)

    m.add_wrapper_with_key(comfy.patcher_extension.WrappersMP.DIFFUSION_MODEL, SPLIT_KEY, diffusion)
    return m
