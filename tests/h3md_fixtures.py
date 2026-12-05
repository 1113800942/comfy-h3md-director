"""CPU test fixtures for H3MD: a very small MiniMax H3 model built from ComfyUI's own classes, H3 latents, a stand-in
VAE and a stand-in latent upscaler.  Written for H3MD (AGPL-3.0-or-later).

Import this module before any other ComfyUI module: it switches ComfyUI to CPU mode.
"""

import os
import sys

sys.dont_write_bytecode = True   # nothing is written into the ComfyUI folder
sys.path.insert(0, os.environ.get("COMFYUI_ROOT", "../ComfyUI"))

import comfy.cli_args  # noqa: E402

comfy.cli_args.args.cpu = True

import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402

import comfy.model_base  # noqa: E402
import comfy.model_management  # noqa: E402
import comfy.model_patcher  # noqa: E402
import comfy.nested_tensor  # noqa: E402
import comfy.samplers  # noqa: E402
import comfy.supported_models  # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(_HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(_HERE))

import h3md_upscaler  # noqa: E402

CPU = torch.device("cpu")
VIDEO_CHANNELS, AUDIO_CHANNELS, AUDIO_ROWS = 24, 32, 2
TEXT_WIDTH = 8
NEAREST = "fixture_nearest"   # upscaler_model name of the stand-in upscaler below


def _nearest(z, hw):
    return F.interpolate(z.float(), size=(z.shape[2], int(hw[0]), int(hw[1])), mode="nearest").to(z.dtype)


h3md_upscaler.EXTRA[NEAREST] = _nearest   # a "learned upscaler" without a checkpoint: nearest-neighbour


def tiny_h3_model(shift: float = 12.0, audio_shift: float = 3.0, seed: int = 0):
    """A ModelPatcher around a real MiniMax H3 network with one block and width 6 (float32, CPU).

    The width is the smallest the rotary embedding takes: three axes, one frequency each."""
    if not (shift > 0 and audio_shift > 0):
        raise ValueError("shift and audio_shift must be positive")
    if not comfy.model_management.cpu_mode():
        raise RuntimeError("h3md_fixtures must be imported before ComfyUI picks a GPU")
    width = 6
    settings = {
        "image_model": "minimax_h3", "dtype": torch.float32,
        "num_layers": 1, "token_refiner_num_layers": 1,
        "hidden_size": width, "ffn_hidden_size": width, "num_attention_heads": 1, "attention_head_dim": width,
        "rope_inv_freq_len": 1, "text_dim": TEXT_WIDTH,
        "timestep_input_dim": 2, "time_embed_hidden_size": width, "time_embed_dim": width,
        "sigma_shift_video": shift, "sigma_shift_audio": audio_shift,
    }
    config = comfy.supported_models.MiniMaxH3(settings)
    config.sampling_settings.update(shift=shift, audio_shift=audio_shift)
    model = comfy.model_base.MiniMaxH3(config, device=CPU)
    # ComfyUI does not initialise weights (a checkpoint normally fills them): give every tensor a fixed value
    rng = torch.Generator(device="cpu").manual_seed(seed)
    net = model.diffusion_model
    with torch.no_grad():
        for name, p in net.named_parameters():
            if p.ndim >= 2:
                p.normal_(mean=0.0, std=0.02, generator=rng)
            elif name.endswith("weight"):
                p.fill_(1.0)
            else:
                p.zero_()
        net.rope.inv_freq.fill_(1.0)
    model.model_sampling.set_parameters(shift=shift, audio_shift=audio_shift)
    model.train(False)
    return comfy.model_patcher.ModelPatcher(model, load_device=CPU, offload_device=CPU)


def audio_length(video_steps: int) -> int:
    """Audio latent length for a video of `video_steps` latent steps (ComfyUI's empty H3 latent: the first step is
    1 frame, the next four are 4 frames each, and so on; 5/3 audio steps per frame)."""
    frames = sum(1 if i % 5 == 0 else 4 for i in range(video_steps))
    return round(frames * 5.0 / 3.0)


def av_latent(t: int = 2, h: int = 4, w: int = 4, audio_t=None, video_mask=None, audio_mask=None, seed: int = 0):
    """An H3 audio+video LATENT with random content; with a mask for both streams when one is given."""
    if min(t, h, w) < 1:
        raise ValueError("t, h and w must be at least 1")
    if audio_t is None:
        audio_t = audio_length(t)
    if audio_t < 1:
        raise ValueError("audio_t must be at least 1")
    rng = torch.Generator(device="cpu").manual_seed(seed)
    video = torch.randn((1, VIDEO_CHANNELS, t, h, w), generator=rng, device="cpu")
    audio = torch.randn((1, AUDIO_CHANNELS, AUDIO_ROWS, audio_t), generator=rng, device="cpu")
    latent = {"samples": comfy.nested_tensor.NestedTensor((video, audio))}
    if video_mask is None and audio_mask is None:
        return latent

    def one(mask, shape):   # one channel: the sampler spreads it over the latent channels
        if mask is None:
            return torch.ones(shape)
        return torch.as_tensor(mask, dtype=torch.float32, device="cpu").clone()

    latent["noise_mask"] = comfy.nested_tensor.NestedTensor(
        [one(video_mask, (1, 1, t, h, w)), one(audio_mask, (1, 1, AUDIO_ROWS, audio_t))])
    return latent


class FakeVAE:
    """Stands in for the H3 video VAE: right shapes, no learned content.

    Latent [B, 24, T, H, W] <-> pixels [B, frames, 16 H, 16 W, 3] in 0..1, with T = 1 <-> 1 frame and
    T = 5 k + 2 <-> 17 k + 5 frames."""

    SPATIAL = 16

    def decode(self, z):
        if z.ndim != 5 or z.shape[1] != VIDEO_CHANNELS:
            raise ValueError("decode takes [B, 24, T, H, W]")
        t = int(z.shape[2])
        if t != 1 and (t < 2 or (t - 2) % 5 != 0):
            raise ValueError("an H3 video latent is 1 or 5k+2 steps long")
        frames = max(1, (t - 2) // 5 * 17 + 5)
        size = (frames, z.shape[3] * self.SPATIAL, z.shape[4] * self.SPATIAL)
        return F.interpolate(z[:, :3].float(), size=size, mode="nearest").sigmoid().movedim(1, -1)

    def encode(self, pixels):
        if pixels.ndim == 4:
            pixels = pixels[None]
        if pixels.ndim != 5 or pixels.shape[-1] != 3:
            raise ValueError("encode takes [B, frames, H, W, 3] or [frames, H, W, 3]")
        frames, h, w = (int(v) for v in pixels.shape[1:4])
        if h < self.SPATIAL or w < self.SPATIAL or h % self.SPATIAL or w % self.SPATIAL:
            raise ValueError("height and width must be multiples of 16")
        t = 1 if frames <= 1 else max(1, (frames - 5) // 17 * 5 + 2)
        small = F.interpolate(pixels.movedim(-1, 1).float(), size=(t, h // self.SPATIAL, w // self.SPATIAL),
                              mode="nearest")
        return small.repeat(1, VIDEO_CHANNELS // 3, 1, 1, 1)


def sampler(name: str):
    return comfy.samplers.sampler_object(name)


def sigmas(n: int, start: float = 1.0):
    """A straight n-step schedule from `start` down to 0."""
    if n < 1 or not 0.0 < start <= 1.0:
        raise ValueError("n must be at least 1 and start in (0, 1]")
    return torch.linspace(start, 0.0, n + 1, dtype=torch.float32, device="cpu")


def empty_cond():
    """Conditioning with a single all-zero text token (a new list every call)."""
    return [[torch.zeros((1, 1, TEXT_WIDTH), dtype=torch.float32, device="cpu"), {}]]


def cache_tmpdir():
    """A TemporaryDirectory inside ComfyUI's temp folder (H3MD only writes caches inside allowed folders)."""
    import tempfile
    import folder_paths
    root = folder_paths.get_temp_directory()
    os.makedirs(root, exist_ok=True)
    return tempfile.TemporaryDirectory(dir=root)
