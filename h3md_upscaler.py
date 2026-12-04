"""H3MD's learned latent upscaler: lifts the low-res pass result to the full grid between the two passes.

The network (AttnBlock3D, ResBlockEmb3D, TemporalConv, LatentResizer3D), its helpers `normalization` / `zero_module`
and the H3 latent statistics (LATENTS_MEAN, LATENTS_STD, _make_norm_tensors) between the two marker lines below are
taken as they are from
    https://github.com/LBH-123-AI/Comfyui_Minimax_h3_latent_Upscaler
    nodes/minimax_h3_latent_upscaler_3d.py (retrieved 2026-12-04)
under its MIT License:

    MIT License

    Copyright (c) 2026 LBH-123-AI

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

Everything else in this file (finding and reading checkpoints, working out the network layout, running it inside
ComfyUI's memory management) is written by H3MD and is under H3MD's license (AGPL-3.0-or-later, see LICENSE).
Model weights are not part of H3MD.
"""

from __future__ import annotations

import gc
import logging
import re
import threading

import torch
import torch.nn as nn
import torch.nn.functional as F
from einops import rearrange

import comfy.model_management as mm
import comfy.utils
import folder_paths

LOG = logging.getLogger("H3MD")
_TAG = "[H3MD Upscaler]"

# ---- begin: LBH-123-AI/Comfyui_Minimax_h3_latent_Upscaler (MIT) -----------------------------------------------------
LATENTS_MEAN = [
    0.858090341091156, -0.9606591463088989, 1.0661640167236328, -0.5090325474739075,
    -0.2727581858634949, -1.3675414323806763, -0.2553254961967468, -0.26907554268836975,
    -0.5376840829849243, -0.0464097298681736, 0.6657370328903198, 0.19690127670764923,
    -0.5460608005523682, -0.4035342037677765, -0.23683024942874908, 0.25928452610969543,
    -0.30133944749832153, 0.211341992020607, -1.1206848621368408, 0.3581933379173279,
    -0.04225143790245056, 0.2604829967021942, 0.22864092886447906, 0.7056031823158264
]
LATENTS_STD = [
    1.2223774194717407, 1.2767263650894165, 1.6831774711608887, 1.7549455165863037,
    1.5636216402053833, 2.194143533706665, 0.9653137922286987, 1.0569885969161987,
    0.841948926448822, 0.7729952931404114, 1.8955937623977661, 0.946841835975647,
    0.7996809482574463, 0.44988900423049927, 0.7197399735450745, 0.6936293244361877,
    2.961095094680786, 2.7694199085235596, 3.0496184825897217, 2.1088054180145264,
    3.276226282119751, 3.1627357006073, 2.2816812992095947, 2.6127843856811523
]

def _make_norm_tensors(device, dtype):
    mean = torch.tensor(LATENTS_MEAN, dtype=dtype, device=device).view(1, -1, 1, 1, 1)
    std = torch.tensor(LATENTS_STD, dtype=dtype, device=device).view(1, -1, 1, 1, 1)
    return mean, std


def normalization(channels):
    return nn.GroupNorm(32, channels)

def zero_module(module):
    for p in module.parameters():
        p.detach().zero_()
    return module

class AttnBlock3D(nn.Module):
    def __init__(self, in_channels):
        super().__init__()
        self.norm = normalization(in_channels)
        self.q = nn.Conv3d(in_channels, in_channels, 1)
        self.k = nn.Conv3d(in_channels, in_channels, 1)
        self.v = nn.Conv3d(in_channels, in_channels, 1)
        self.proj_out = nn.Conv3d(in_channels, in_channels, 1)

    def forward(self, x):
        h = self.norm(x)
        q = rearrange(self.q(h), "b c t h w -> b 1 (t h w) c")
        k = rearrange(self.k(h), "b c t h w -> b 1 (t h w) c")
        v = rearrange(self.v(h), "b c t h w -> b 1 (t h w) c")
        h = F.scaled_dot_product_attention(q, k, v)
        h = rearrange(h, "b 1 (t h w) c -> b c t h w", t=x.shape[2], h=x.shape[3], w=x.shape[4])
        return x + self.proj_out(h)

class ResBlockEmb3D(nn.Module):
    def __init__(self, channels, emb_channels, dropout=0, out_channels=None):
        super().__init__()
        self.out_channels = out_channels or channels
        self.in_layers = nn.Sequential(
            normalization(channels), nn.SiLU(),
            nn.Conv3d(channels, self.out_channels, 3, padding=1),
        )
        self.emb_layers = nn.Sequential(
            nn.SiLU(), nn.Linear(emb_channels, 2 * self.out_channels),
        )
        self.out_norm = normalization(self.out_channels)
        self.out_layers = nn.Sequential(
            nn.SiLU(), nn.Dropout(p=dropout),
            zero_module(nn.Conv3d(self.out_channels, self.out_channels, 3, padding=1)),
        )
        self.skip = (
            nn.Conv3d(channels, self.out_channels, 1)
            if self.out_channels != channels else nn.Identity()
        )

    def forward(self, x, emb):
        h = self.in_layers(x)
        emb_out = self.emb_layers(emb).type(h.dtype)
        while len(emb_out.shape) < len(h.shape):
            emb_out = emb_out[..., None]
        scale, shift = torch.chunk(emb_out, 2, dim=1)
        h = self.out_norm(h) * (1 + scale) + shift
        h = self.out_layers(h)
        return self.skip(x) + h

class TemporalConv(nn.Module):
    def __init__(self, channels, kernel_size=5):
        super().__init__()
        padding = kernel_size // 2
        self.norm = normalization(channels)
        self.dwconv = nn.Conv3d(channels, channels,
                                kernel_size=(kernel_size, 1, 1),
                                padding=(padding, 0, 0),
                                groups=channels)
        self.pwconv = nn.Conv3d(channels, channels, kernel_size=1)
        nn.init.zeros_(self.pwconv.weight)
        nn.init.zeros_(self.pwconv.bias)

    def forward(self, x):
        identity = x
        h = self.norm(x)
        h = F.silu(h)
        h = self.dwconv(h)
        h = self.pwconv(h)
        return identity + h

# ==========================================
# Pure-3D backbone with Temporal Chunking
# ==========================================
class LatentResizer3D(nn.Module):
    def __init__(self, in_channels=24, in_blocks=12, out_blocks=12,
                 channels=512, dropout=0.1, attn=False,
                 temporal_every=2, temporal_kernel=5):
        super().__init__()
        self.conv_in = nn.Conv3d(in_channels, channels, 3, padding=1)
        embed_dim = 64
        self.embed = nn.Sequential(
            nn.Linear(1, embed_dim), nn.SiLU(), nn.Linear(embed_dim, embed_dim))

        self.in_blocks = nn.ModuleList()
        for b in range(in_blocks):
            if (b == 1 or b == in_blocks - 1) and attn:
                self.in_blocks.append(AttnBlock3D(channels))
            self.in_blocks.append(ResBlockEmb3D(channels, embed_dim, dropout))
            if temporal_every > 0 and b % temporal_every == 0:
                self.in_blocks.append(TemporalConv(channels, temporal_kernel))

        self.out_blocks = nn.ModuleList()
        for b in range(out_blocks):
            if (b == 1 or b == out_blocks - 1) and attn:
                self.out_blocks.append(AttnBlock3D(channels))
            self.out_blocks.append(ResBlockEmb3D(channels, embed_dim, dropout))
            if temporal_every > 0 and b % temporal_every == 0:
                self.out_blocks.append(TemporalConv(channels, temporal_kernel))

        self.norm_out = normalization(channels)
        self.conv_out = nn.Conv3d(channels, in_channels, 3, padding=1)

    def forward(self, x, scale=None, target_size=None, enable_chunking=True):
        if target_size is not None:
            size = target_size
        elif scale is not None:
            size = tuple(int(round(s * scale)) for s in x.shape[-3:])
        else:
            return x

        if size == x.shape[-3:]:
            return x

        B, C, T, H, W = x.shape

        tk = 0
        for b in self.in_blocks:
            if isinstance(b, TemporalConv):
                tk = b.dwconv.weight.shape[2]
                break

        overlap = tk
        chunk = 32

        if not enable_chunking or T <= chunk:
            return self._forward_seg(x, scale, size)

        print(f"[MinimaxH3-3D] temporal chunking: T={T} chunks={(T + chunk - 1) // chunk} overlap={overlap}")

        x_padded = F.pad(x, (0, 0, 0, 0, overlap, overlap), mode='replicate')

        out_full = torch.zeros(B, C, T, size[-2], size[-1], device=x.device, dtype=x.dtype)
        weight_full = torch.zeros(1, 1, T, 1, 1, device=x.device, dtype=x.dtype)

        start = 0
        while start < T:
            seg_start = start
            seg_end = min(T, start + chunk)
            out_start = max(0, seg_start - overlap)
            out_end = min(T, seg_end + overlap)
            lo = max(0, out_start - overlap)
            hi = min(T + 2 * overlap, out_end + overlap)

            seg = x_padded[:, :, lo:hi].contiguous()
            seg_size = (hi - lo, size[-2], size[-1])
            seg_out = self._forward_seg(seg, scale, seg_size)

            s0 = (out_start + overlap) - lo
            s1 = s0 + (out_end - out_start)
            valid_out = seg_out[:, :, s0:s1]
            n_valid = out_end - out_start

            weight = torch.ones(n_valid, device=x.device, dtype=x.dtype)
            if seg_start > out_start:
                blend_len = seg_start - out_start
                weight[:blend_len] = torch.arange(1, blend_len + 1, device=x.device, dtype=x.dtype) / (blend_len + 1)
            if out_end > seg_end:
                blend_len = out_end - seg_end
                weight[-blend_len:] = torch.arange(blend_len, 0, -1, device=x.device, dtype=x.dtype) / (blend_len + 1)

            out_full[:, :, out_start:out_end] += valid_out * weight.view(1, 1, n_valid, 1, 1)
            weight_full[:, :, out_start:out_end] += weight.view(1, 1, n_valid, 1, 1)

            start += chunk
            del seg, seg_out, valid_out
            if start % (chunk * 4) == 0:
                gc.collect()

        out_full = out_full / weight_full.clamp(min=1e-8)
        return out_full

    def _forward_seg(self, x, scale, size):
        scale_emb = torch.tensor(
            [scale - 1 if scale is not None else 0.0],
            dtype=x.dtype, device=x.device).unsqueeze(0)
        emb = self.embed(scale_emb)

        x = self.conv_in(x)
        for b in self.in_blocks:
            if isinstance(b, ResBlockEmb3D):
                emb_t = emb.expand(x.shape[0], -1)
                x = b(x, emb_t)
            else:
                x = b(x)

        x = F.interpolate(x, size=size, mode="trilinear", align_corners=False)

        for b in self.out_blocks:
            if isinstance(b, ResBlockEmb3D):
                emb_t = emb.expand(x.shape[0], -1)
                x = b(x, emb_t)
            else:
                x = b(x)

        x = self.norm_out(x)
        x = F.silu(x)
        x = self.conv_out(x)
        return x

# ---- end: LBH-123-AI/Comfyui_Minimax_h3_latent_Upscaler (MIT) -------------------------------------------------------


FOLDERS = ("latent_upscale_models", "upscale_models")   # where a checkpoint may sit
VIDEO_CHANNELS = 24
DOWNLOAD_HINT = ("Put an H3 latent upscaler into models/latent_upscale_models, for example "
                 "h3_upscaler_lms_v0.1_fp32.safetensors from huggingface.co/Alissonerdx/Minimax-H3-ComfyUI (folder "
                 "latent_upscaler/) or minimax_h3_latent_upscaler_3d_fp16.safetensors from "
                 "huggingface.co/LBH-123-AI/Minimax_h3_latent_Upscaler, then pick it in upscaler_model.")

EXTRA = {}            # name -> callable(z, (H, W)) -> tensor: upscalers that are not checkpoints (tests register one)
_networks = {}        # checkpoint name -> LatentResizer3D, kept on the CPU between calls
_busy = threading.Lock()


class UpscalerError(RuntimeError):
    pass


def _find(name: str):
    for folder in FOLDERS:
        try:
            path = folder_paths.get_full_path(folder, name)
        except Exception:
            path = None
        if path:
            return path
    raise UpscalerError(f"{_TAG} upscaler '{name}' was not found in {' / '.join('models/' + f for f in FOLDERS)}. "
                        + DOWNLOAD_HINT)


def _weights(path: str) -> dict:
    """The upscaler's own tensors from a checkpoint file (plain, wrapped in 'model' / 'state_dict', or stored under
    an 'upscaler.' prefix next to other things)."""
    sd = comfy.utils.load_torch_file(path, safe_load=True, device=torch.device("cpu"))
    for box in ("state_dict", "model"):
        if isinstance(sd.get(box), dict):
            sd = sd[box]
    pre = "upscaler."
    if any(k.startswith(pre) for k in sd):
        sd = {k[len(pre):]: v for k, v in sd.items() if k.startswith(pre)}
    fp8 = getattr(torch, "float8_e4m3fn", None)
    return {k: (v.to(torch.float16) if fp8 is not None and v.dtype == fp8 else v) for k, v in sd.items()}


def _layout(sd: dict) -> dict:
    """The constructor arguments that give exactly this checkpoint's parameter names.

    Width, block counts and the temporal kernel are read from the tensors; whether there are attention blocks and how
    often a temporal block follows a residual block is found by building the candidates (no memory: meta device) and
    taking the one whose parameter names are the checkpoint's."""
    first = sd.get("conv_in.weight")
    if first is None or first.ndim != 5 or first.shape[1] != VIDEO_CHANNELS:
        raise UpscalerError(f"{_TAG} not an H3 3D latent upscaler (no 5-D conv_in with {VIDEO_CHANNELS} input channels)")
    blocks = {}
    for side in ("in_blocks", "out_blocks"):
        blocks[side] = len({k.split(".")[1] for k in sd if re.fullmatch(side + r"\.\d+\.emb_layers\.1\.weight", k)})
    kernels = {int(v.shape[2]) for k, v in sd.items() if k.endswith(".dwconv.weight")}
    if len(kernels) > 1:
        raise UpscalerError(f"{_TAG} temporal blocks with different kernel sizes {sorted(kernels)} are not supported")
    base = dict(in_channels=VIDEO_CHANNELS, channels=int(first.shape[0]), in_blocks=blocks["in_blocks"],
                out_blocks=blocks["out_blocks"], dropout=0.1, temporal_kernel=(kernels.pop() if kernels else 5))
    wanted = set(sd)
    with torch.device("meta"):
        for attn in (False, True):
            for every in range(0, max(blocks.values()) + 1):
                try:
                    names = set(LatentResizer3D(attn=attn, temporal_every=every, **base).state_dict())
                except Exception:
                    continue
                if names == wanted:
                    return dict(base, attn=attn, temporal_every=every)
    raise UpscalerError(f"{_TAG} this checkpoint's layout is not one the H3 3D latent upscaler network can take "
                        f"({base['channels']} channels, {blocks['in_blocks']}+{blocks['out_blocks']} blocks)")


def _network(name: str):
    net = _networks.get(name)
    if net is None:
        sd = _weights(_find(name))
        with torch.device("meta"):
            net = LatentResizer3D(**_layout(sd))
        net.load_state_dict(sd, strict=True, assign=True)   # the checkpoint's own tensors, no second copy
        net = net.train(False).requires_grad_(False)
        _networks[name] = net
    return net


def forget(name: str) -> bool:
    """Drop a loaded upscaler from RAM. True when it was loaded."""
    return _networks.pop(name, None) is not None


def upscale(z: torch.Tensor, out_hw, name: str) -> torch.Tensor:
    """[B, 24, T, h, w] -> [B, 24, T, H, W] with the upscaler `name`; same dtype and device as `z`, T unchanged."""
    H, W = int(out_hw[0]), int(out_hw[1])
    if z.ndim != 5 or z.shape[1] != VIDEO_CHANNELS or not z.is_floating_point():
        raise UpscalerError(f"{_TAG} expected a [B, {VIDEO_CHANNELS}, T, h, w] float video latent, got "
                            f"{tuple(z.shape)}")
    if (H, W) == tuple(z.shape[-2:]):
        return z
    if name in EXTRA:
        out = EXTRA[name](z, (H, W))
    else:
        out = _run(z, (H, W), name)
    want = (*z.shape[:3], H, W)
    if tuple(out.shape) != want:
        raise UpscalerError(f"{_TAG} upscaler '{name}' returned {tuple(out.shape)}, expected {want}")
    return out.to(device=z.device, dtype=z.dtype)


def _run(z, hw, name):
    with _busy:
        net = _network(name)
        dev = mm.get_torch_device()
        half = dev.type != "cpu" and mm.should_use_fp16(dev)
        dtype = torch.float16 if half else torch.float32
        try:
            if dev.type != "cpu":   # make room first: the weights + the widest feature maps on the full grid
                width = int(net.conv_in.out_channels)
                steps = min(int(z.shape[2]), 48)
                need = sum(p.numel() for p in net.parameters()) * (2 if half else 4)
                need += int(z.shape[0]) * width * steps * hw[0] * hw[1] * (2 if half else 4) * 12
                mm.free_memory(need, dev)
            net.to(device=dev, dtype=dtype)
            with torch.inference_mode():
                mean, std = _make_norm_tensors(dev, dtype)
                x = (z.to(device=dev, dtype=dtype) - mean) / std
                factor = (hw[0] / z.shape[-2] + hw[1] / z.shape[-1]) / 2
                y = net(x, scale=factor, target_size=(int(z.shape[2]), hw[0], hw[1]), enable_chunking=True)
                y = y * std + mean
                return y.to(device=z.device, dtype=z.dtype)
        finally:
            net.to(device="cpu")
            x = y = mean = std = None
            gc.collect()
            mm.soft_empty_cache()
