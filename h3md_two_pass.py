"""H3MD two-pass engine: one MiniMax H3 schedule, the first steps on a small grid, the rest on the full grid.

Written for H3MD (AGPL-3.0-or-later, see LICENSE).  The versions up to 0.6.93 ran on the bundled Luna-H3-Sampler
engine; this module replaces it and gives the same result for everything H3MD used.

What happens in one call (`two_pass`):

1. Low-res pass.  The video latent is scaled down to the low grid; rows the caller wants kept there (continuation
   head, tail lock, the segment's own low-res result for a local redraw) are written in; ComfyUI's sampler runs
   `sigmas_low`.  The pass can be loaded from / saved to a store, so a low-res take is reused as it is.
2. Hand-over (rectified flow: x_sigma = (1 - sigma) * x0 + sigma * noise, no sampler step).
   Video: the clean estimate of the low-res pass is lifted to the full grid by the learned upscaler and gets new
   noise for the first sigma of `sigmas_high`.
   Audio: it is one trajectory through both passes.  Its clean estimate and its noise are taken apart from the
   low-res pass's last state and handed to the high-res pass, which puts them together again at its first sigma.
3. High-res pass.  ComfyUI's sampler runs `sigmas_high` on the full grid.  When that pass ran in strips and left the
   audio where the hand-over put it, the audio is finished afterwards next to the final video on the low grid.

Everywhere: where the noise mask is 0, what went in comes out bit for bit (kept overlap, locked song).
"""

import logging
import time

import torch

import comfy.model_management
import comfy.model_sampling
import comfy.nested_tensor
import comfy.sample
import comfy.samplers
import comfy.utils

LOG = logging.getLogger("H3MD")
_TAG = "[H3MD Sampler]"
LOW_ONLY_KEYFRAME = "h3md_low_only"   # a keyframe carrying this flag guides the low-res pass only
_SEED_SPACE = 1 << 64


class EngineError(ValueError):
    pass


# ---------------------------------------------------------------------------------------------------------------------
# small tensor helpers
# ---------------------------------------------------------------------------------------------------------------------

def low_grid(H: int, W: int, scale: float):
    """Latent height / width of the low-res pass: `scale` x the full grid, rounded to even, at least 2."""
    return max(2, round(H * scale / 2) * 2), max(2, round(W * scale / 2) * 2)


def parts(x):
    """(streams, nested): the video / audio tensors of an H3 latent."""
    if getattr(x, "is_nested", False):
        return list(x.unbind()), True
    return [x], False


def join(streams, nested):
    return comfy.nested_tensor.NestedTensor(streams) if nested else streams[0]


def rescale(x, size, mode):
    return torch.nn.functional.interpolate(x.float(), size=size, mode=mode).to(x.dtype)


def keep_where_locked(new, old, mask):
    """`old` where the mask is exactly 0, `new` elsewhere."""
    return torch.where(mask.to(new.device) == 0, old.to(new), new)


def stream_masks(noise_mask, streams):
    """A full-shape float mask for every stream (1 = generate, 0 = keep); None when the latent has no mask."""
    if noise_mask is None:
        return None
    given = parts(noise_mask)[0]
    out = []
    for i, s in enumerate(streams):
        m = given[i] if i < len(given) else None
        out.append(torch.ones(s.shape, device=s.device) if m is None
                   else comfy.utils.reshape_mask(m.float(), s.shape).to(s.device))
    return out


# ---------------------------------------------------------------------------------------------------------------------
# conditioning
# ---------------------------------------------------------------------------------------------------------------------

def _with_keyframes(conditioning, change):
    """A copy of the conditioning with `change(keyframes) -> keyframes or None` applied where there are keyframes."""
    out = []
    for tokens, extra in conditioning:
        kfs = extra.get("minimax_keyframes")
        if kfs:
            new = change(kfs)
            if new is not kfs:
                extra = dict(extra)
                if new:
                    extra["minimax_keyframes"] = new
                else:
                    extra.pop("minimax_keyframes", None)
        out.append([tokens, extra])
    return out


def keyframes_on_grid(conditioning, h, w):
    """H3 keyframe latents sit on the generation grid; for the low-res pass they are scaled to (h, w)."""
    def change(kfs):
        new = []
        for kf in kfs:
            lat = kf.get("latent")
            if lat is not None and lat.ndim == 5 and tuple(lat.shape[-2:]) != (h, w):
                kf = dict(kf, latent=rescale(lat, (lat.shape[2], h, w), "trilinear"))
            else:
                kf = dict(kf)
            new.append(kf)
        return new
    return _with_keyframes(conditioning, change)


def without_low_only_keyframes(conditioning, flag=LOW_ONLY_KEYFRAME):
    """Keyframes flagged low-res only are left out of the high-res pass: the low-res pass fixed the composition, the
    high-res pass only refines, so a painted picture is not pasted into the final frames.  Others stay."""
    def change(kfs):
        if not any(kf.get(flag) for kf in kfs):
            return kfs
        return [kf for kf in kfs if not kf.get(flag)]
    return _with_keyframes(conditioning, change)


# ---------------------------------------------------------------------------------------------------------------------
# kept rows of the low-res pass
# ---------------------------------------------------------------------------------------------------------------------

def _video_of(latent):
    return parts(latent["samples"])[0][0]


def write_low_head(low_video, low_mask, head_latent):
    """The kept video PREFIX of the low-res pass (a continued segment: the previous segment's own low-res rows)."""
    head = _video_of(head_latent)
    b, c, t, h, w = low_video.shape
    if head.ndim != 5 or head.shape[:2] != (b, c) or tuple(head.shape[-2:]) != (h, w) or not 0 < head.shape[2] <= t:
        raise EngineError(f"{_TAG} the low-res head must be on the low grid with the video's batch and channels, and "
                          "not longer than the video")
    n = head.shape[2]
    if low_mask is None or not torch.all(low_mask[:, :, :n] == 0):
        raise EngineError(f"{_TAG} the low-res head needs a kept video prefix (mask 0) in latent_image")
    out = low_video.clone()
    out[:, :, :n] = head.to(out)
    return out


def write_low_tail(low_video, low_mask, tail_latent):
    """The kept video SUFFIX of the low-res pass (rerun: tail lock to the next segment's head)."""
    tail = _video_of(tail_latent)
    b, c, t, h, w = low_video.shape
    if tail.ndim != 5 or tail.shape[:2] != (b, c) or tuple(tail.shape[-2:]) != (h, w) or not 0 < tail.shape[2] < t:
        raise EngineError(f"{_TAG} the low-res tail must be on the low grid with the video's batch and channels, and "
                          "shorter than the video")
    n = tail.shape[2]
    if low_mask is None or not torch.all(low_mask[:, :, -n:] == 0):
        raise EngineError(f"{_TAG} the low-res tail needs a kept video suffix (mask 0) in latent_image")
    out = low_video.clone()
    out[:, :, -n:] = tail.to(out)
    return out


def write_low_base(low_video, low_mask, base_latent):
    """Local redraw: every KEPT row (mask 0) of the low-res pass is the segment's own low-res result, not the
    scaled-down final latent (that is not what a low-res pass makes; as context it gave a washed-out, doubled
    redraw in the 11-08 test)."""
    base = _video_of(base_latent)
    if base.shape != low_video.shape:
        raise EngineError(f"{_TAG} the low-res base {tuple(base.shape)} must match the low-res video "
                          f"{tuple(low_video.shape)}")
    if low_mask is None:
        raise EngineError(f"{_TAG} the low-res base needs a noise mask (0 = kept rows)")
    return torch.where(low_mask == 0, base.to(low_video), low_video)


def open_tail(masks, video_tokens: int, audio_tokens: int):
    """Masks for the high-res pass with the last `video_tokens` video rows / `audio_tokens` audio rows open again.
    For a tail that is locked on the low grid only (the next part exists only as a low-res take): its lifted picture
    must not become this part's high-res tail, so the high-res pass refines those rows freely."""
    if masks is None or (video_tokens <= 0 and audio_tokens <= 0):
        return masks
    out = [m.clone() for m in masks]
    if video_tokens > 0:
        out[0][:, :, -video_tokens:] = 1.0
    if audio_tokens > 0:
        for m in out[1:]:
            m[..., -audio_tokens:] = 1.0
    return out


# ---------------------------------------------------------------------------------------------------------------------
# sampling
# ---------------------------------------------------------------------------------------------------------------------

def check_schedule(sigmas, name):
    if not isinstance(sigmas, torch.Tensor) or sigmas.ndim != 1 or sigmas.numel() < 2:
        raise EngineError(f"{_TAG} {name} must be a 1-D tensor with at least one step (2 values)")
    if not bool(torch.isfinite(sigmas).all()) or not bool((sigmas[:-1] > sigmas[1:]).all()):
        raise EngineError(f"{_TAG} {name} must be finite and go down at every step")
    if float(sigmas[0]) > 1.0 or float(sigmas[-1]) < 0.0:
        raise EngineError(f"{_TAG} {name} must stay between 1 and 0 (MiniMax H3 is a rectified-flow model)")


def flow_sampling(model, name):
    ms = model.get_model_object("model_sampling")
    if not isinstance(ms, comfy.model_sampling.CONST):
        raise EngineError(f"{_TAG} {name} is not a rectified-flow model (MiniMax H3 expected)")
    return ms


def sample_pass(model, noise, latent, masks, nested, positive, negative, cfg, sampler, sigmas, seed, on_x0=None):
    """One pass through ComfyUI's own sampler (any SAMPLER works).  `on_x0` gets every step's clean estimate."""
    show = None
    try:
        import latent_preview
        show = latent_preview.prepare_callback(model, sigmas.shape[-1] - 1)
    except Exception:   # no preview in tests / headless runs
        pass

    def each_step(step, x0, x, total):
        if on_x0 is not None:
            on_x0(x0)
        if show is not None:
            return show(step, x0, x, total)

    return comfy.samplers.sample(model, noise, positive, negative, cfg, model.load_device, sampler, sigmas,
                                 model.model_options, latent_image=latent,
                                 denoise_mask=join(masks, nested) if masks is not None else None,
                                 callback=each_step, disable_pbar=not comfy.utils.PROGRESS_BAR_ENABLED, seed=seed)


def audio_noise(state, x0, sigma):
    """The noise in a rectified-flow state: state = (1 - sigma) * x0 + sigma * noise  ->  noise."""
    sigma = float(sigma)
    return (state - (1.0 - sigma) * x0) / sigma


def audio_is_generated(masks, n_audio) -> bool:
    """True when some audio is generated (not a locked song everywhere)."""
    if n_audio == 0:
        return False
    if masks is None:
        return True
    return any(float(m.max()) > 0 for m in masks[1:])


def finish_audio_on_low_grid(model, positive, negative, out_streams, audio_x0, audio_eps, masks, nested, low_size,
                             cfg, sampler, sigmas, seed, batch_index):
    """Finish generated audio when the high-res pass could not (0.5.2, issue #5): with 2+ strips the high-res pass
    keeps the audio at the hand-over estimate, which is only a mid-schedule guess (dull / smeared sound).

    The same recipe as a full-frame high-res pass - model, schedule, cfg, audio start and audio noise - but the video
    is the FINAL video scaled down to the low grid and held (mask 0): cheap (about a quarter of the frame), and the
    audio follows the frames that are delivered.  Returns out_streams with the new audio; the caller restores a
    locked song."""
    tic = time.perf_counter()
    final_video = out_streams[0]
    held = rescale(final_video, low_size, "trilinear")
    dev = held.device
    seed2 = (seed + 1) % _SEED_SPACE
    video_noise = comfy.sample.prepare_noise(held, seed2, batch_index)
    audio_masks = ([m.to(dev) for m in masks[1:]] if masks is not None
                   else [torch.ones(a.shape, device=dev) for a in audio_x0])
    pos = keyframes_on_grid(without_low_only_keyframes(positive), low_size[1], low_size[2])
    neg = keyframes_on_grid(without_low_only_keyframes(negative), low_size[1], low_size[2])
    out = sample_pass(model, join([video_noise] + [e.to(video_noise) for e in audio_eps], nested),
                      join([held] + [a.to(dev) for a in audio_x0], nested),
                      [torch.zeros(held.shape, device=dev)] + audio_masks, nested, pos, neg, cfg, sampler, sigmas,
                      seed2)
    finished = [s.to(device=final_video.device, dtype=final_video.dtype) for s in parts(out)[0][1:]]
    LOG.info("%s audio finished on the low grid %s in %.1fs (the high-res pass ran in strips and kept the hand-over "
             "audio); audio changed by %.4f (mean abs)", _TAG, tuple(low_size), time.perf_counter() - tic,
             float(sum((f.float() - o.float()).abs().mean() for f, o in zip(finished, out_streams[1:]))))
    return [final_video] + finished


def _saved_x0(x0, low_video, low_masks, latent_format, nested):
    """What goes into the store as the low-res pass's clean estimate: with the KEPT video rows (mask 0: continuation
    head, tail lock) exactly as they went in, so a later run that reuses it without the same lock (the full run
    after a tail-locked low-res trial) gets the same low-res picture there."""
    if low_masks is None:
        return x0
    try:
        streams = list(parts(x0)[0])
        kept = latent_format.process_in(low_video.to(streams[0])).to(streams[0])
        streams[0] = torch.where(low_masks[0].to(streams[0].device) == 0, kept, streams[0])
        return join(streams, nested)
    except Exception as exc:   # never lose the low-res pass over this
        LOG.warning("[H3MD Progress] kept rows not written exactly into the saved low-res pass (%s)", exc)
        return x0


# ---------------------------------------------------------------------------------------------------------------------
# the engine
# ---------------------------------------------------------------------------------------------------------------------

def two_pass(*, low_model, positive, negative, latent_image, sampler_low, sampler_high, sigmas_low, sigmas_high,
             seed, cfg, lowres_scale, upscale, high_model=None, head=None, tail=None, base=None, store=None,
             low_only=False, remake_low_complete=False, audio_frozen=None, sampler_audio=None, free_tail=None):
    """Run both passes.  Returns (latent, low_res_latent): ComfyUI LATENT dicts in VAE space.

    upscale: callable(z0_low, (H, W), latent_format, mask) -> the low-res pass's clean video on the full grid
             (VAE space); mask is the full-grid video mask or None.
    head / tail / base: LATENT dicts on the low grid - rows the low-res pass keeps (see write_low_*).
    store: object with load_pass1() -> (x0, state) or None and save_pass1(x0, state): the saved low-res pass.
    low_only: stop after the low-res pass; the lifted low-res picture is the output (low-res take / preview).
    remake_low_complete: the low-res schedule may end at sigma 0 (official Remake 6-step); the high-res pass then
             starts the audio from new noise.
    audio_frozen: callable -> True when the high-res pass kept the audio at the hand-over estimate (2+ strips); the
             audio is then finished on the low grid with `sampler_audio` (default sampler_high).
    free_tail: (video_tokens, audio_tokens) of a tail that is locked on the low grid only (see open_tail).
    """
    if not 0.25 <= lowres_scale <= 1.0:
        raise EngineError(f"{_TAG} lowres_scale must be between 0.25 and 1")
    if high_model is None:
        high_model = low_model
    flow_low = flow_sampling(low_model, "low_res_model")
    flow_high = flow_sampling(high_model, "high_res_model")
    check_schedule(sigmas_low, "the low-res schedule")
    check_schedule(sigmas_high, "the high-res schedule")
    sigma_end = float(sigmas_low[-1])     # where the low-res pass stops
    sigma_start = float(sigmas_high[0])   # where the high-res pass starts
    ends_clean = bool(remake_low_complete) and sigma_end == 0.0
    if not ends_clean and not 0.0 < sigma_end < 1.0:
        raise EngineError(f"{_TAG} the low-res pass must stop part-way (above sigma 0, below 1)")
    noise_gain = float(getattr(flow_high, "noise_scale", 1.0))
    if noise_gain == 0.0:
        raise EngineError(f"{_TAG} high_res_model has noise_scale 0")
    audio_gain_low = float(getattr(flow_low, "audio_scale", 1.0))
    seed2 = (seed + 1) % _SEED_SPACE
    batch_index = latent_image.get("batch_index", None)
    latent_format = low_model.get_model_object("latent_format")

    samples = comfy.sample.fix_empty_latent_channels(
        low_model, latent_image["samples"], latent_image.get("downscale_ratio_spacial", None),
        latent_image.get("downscale_ratio_temporal", None))
    streams, nested = parts(samples)
    if not nested or len(streams) < 2 or streams[0].ndim != 5:
        raise EngineError(f"{_TAG} latent_image must be an H3 audio+video latent")
    device = comfy.model_management.intermediate_device()
    streams = [s.to(device) for s in streams]
    video, audio = streams[0], streams[1:]
    T, H, W = (int(v) for v in video.shape[2:])
    h, w = low_grid(H, W, lowres_scale)
    masks = stream_masks(latent_image.get("noise_mask"), streams)
    LOG.info("%s low=%s high=%s steps=%d+%d sigma %.4f -> %.4f", _TAG, (T, h, w), (T, H, W),
             sigmas_low.numel() - 1, sigmas_high.numel() - 1, sigma_end, sigma_start)

    # ---- low-res pass -------------------------------------------------------------------------------------------
    low_video = rescale(video, (T, h, w), "trilinear")
    low_masks = None if masks is None else [rescale(masks[0], (T, h, w), "nearest")] + masks[1:]
    low_video_mask = low_masks[0] if low_masks else None
    if base is not None:
        low_video = write_low_base(low_video, low_video_mask, base)
    if head is not None:
        low_video = write_low_head(low_video, low_video_mask, head)
    if tail is not None:
        low_video = write_low_tail(low_video, low_video_mask, tail)
    low_latent = join([low_video] + audio, nested)

    estimate = {}
    saved = store.load_pass1() if store is not None else None
    if saved is not None:
        estimate["x0"], low_state = saved[0].to(device), saved[1].to(device)
    else:
        low_state = sample_pass(low_model, comfy.sample.prepare_noise(low_latent, seed, batch_index), low_latent,
                                low_masks, nested, keyframes_on_grid(positive, h, w),
                                keyframes_on_grid(negative, h, w), cfg, sampler_low, sigmas_low, seed,
                                on_x0=lambda x0: estimate.__setitem__("x0", x0))
        if store is not None and "x0" in estimate:
            try:
                store.save_pass1(_saved_x0(estimate["x0"], low_video, low_masks, latent_format, nested), low_state)
            except Exception as exc:
                LOG.warning("[H3MD Progress] could not save the low-res pass (%s)", exc)
    if "x0" not in estimate:
        raise RuntimeError(f"{_TAG} the low-res pass gave no clean estimate (the sampler reported no step)")
    x0 = [s.to(device).float() for s in parts(estimate["x0"])[0]]
    if low_masks is not None:   # kept low-res rows exact (also when the pass came from the store)
        kept = latent_format.process_in(low_video.to(x0[0])).to(x0[0])
        x0[0] = torch.where(low_masks[0].to(x0[0].device) == 0, kept, x0[0])
    if free_tail:
        masks = open_tail(masks, int(free_tail[0]), int(free_tail[1]))
        LOG.info("%s tail locked on the low grid only: last %d video / %d audio rows refined freely in the high-res "
                 "pass", _TAG, int(free_tail[0]), int(free_tail[1]))

    # ---- hand-over: video ---------------------------------------------------------------------------------------
    z0_low = latent_format.process_out(x0[0]).to(video.dtype)
    if low_masks is not None:
        z0_low = torch.where(low_masks[0] == 0, low_video, z0_low)
    lifted = upscale(z0_low, (H, W), latent_format, masks[0] if masks is not None else None).to(video)
    if masks is not None:
        lifted = torch.where(masks[0] == 0, video, lifted)

    # ---- hand-over: audio ---------------------------------------------------------------------------------------
    # ComfyUI's sampler returned process_out(state / (1 - sigma_end)); undo that to get the model-space state.
    states = [s.to(device).float() for s in parts(low_state)[0]]
    audio_x0, audio_eps = [], []
    for state_a, x0_a in zip(states[1:], x0[1:]):
        audio_x0.append((x0_a / audio_gain_low).to(audio[0].dtype))
        if ends_clean:   # no noise left to recover at sigma 0: the high-res pass starts the audio from new noise
            eps = comfy.sample.prepare_noise(x0_a, seed2, batch_index)
        else:
            eps = audio_noise(state_a * audio_gain_low * (1.0 - sigma_end), x0_a, sigma_end)
        audio_eps.append(eps / noise_gain)   # the sampler multiplies its noise by noise_scale
    if masks is not None:   # a locked song stays the song
        audio_x0 = [torch.where(m == 0, a, x) for x, a, m in zip(audio_x0, audio, masks[1:])]

    out_dtype = comfy.model_management.intermediate_dtype()
    if low_only:
        out = [s.to(device=device, dtype=out_dtype) for s in [lifted] + audio_x0]
        LOG.info("%s low-res only: high-res pass skipped", _TAG)
    else:
        # ---- high-res pass --------------------------------------------------------------------------------------
        video_noise = comfy.sample.prepare_noise(lifted, seed2, batch_index)
        high_state = sample_pass(high_model, join([video_noise] + [e.to(video_noise) for e in audio_eps], nested),
                                 join([lifted] + audio_x0, nested), masks, nested,
                                 without_low_only_keyframes(positive), without_low_only_keyframes(negative), cfg,
                                 sampler_high, sigmas_high, seed2)
        out = [s.to(device=device, dtype=out_dtype) for s in parts(high_state)[0]]
        LOG.info("%s check: video mask %s; lifted std %.4f; the high-res pass changed the video by %.4f (mean abs); "
                 "high-res sigmas %s", _TAG,
                 "none" if masks is None else "mean %.3f min %.3f" % (float(masks[0].mean()), float(masks[0].min())),
                 float(lifted.float().std()), float((out[0].float() - lifted.float()).abs().mean()),
                 [round(float(s), 4) for s in sigmas_high])
        if (audio_frozen is not None and not remake_low_complete and audio_is_generated(masks, len(audio))
                and audio_frozen()):
            out = finish_audio_on_low_grid(high_model, positive, negative, out, audio_x0, audio_eps, masks, nested,
                                           (T, h, w), cfg, sampler_audio or sampler_high, sigmas_high, seed,
                                           batch_index)
    if masks is not None:   # after the last cast, so a kept value is not rounded again
        out = [keep_where_locked(o, a, m) for o, a, m in zip(out, [video] + audio, masks)]

    latent = latent_image.copy()
    latent["samples"] = join(out, nested)
    # the low-res pass's clean video on the low grid (the next segment's continuation head) with the final audio
    low_res_latent = latent_image.copy()
    low_res_latent["samples"] = join([z0_low.to(dtype=out_dtype)] + out[1:], nested)
    if low_masks is not None and not low_only:
        low_res_latent["noise_mask"] = join(low_masks, nested)
    return latent, low_res_latent
