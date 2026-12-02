"""SelfLift two-resolution sampling for MiniMax H3, on one schedule split at the transition.

`total_steps` is one schedule. The first `transition` steps run at low resolution (pass 1), the rest at high
resolution (pass 2). Each arm computes that schedule on its own model chain (its LoRA and shift node), so each pass
runs on sigmas built for its own shift. Both passes run inside ComfyUI's own sampler, so any SAMPLER works.

The hand-over between the passes is exact flow arithmetic, not a sampler step:
- video: pass 1's last clean estimate is lifted to the high grid and re-noised with fresh noise to pass 2's first sigma;
- audio: keeps its own trajectory. Its clean estimate and its noise are recovered from pass 1's final state, then
  re-combined at pass 2's first sigma, in each arm's own audio scale. The audio is never cut short: it finishes in
  pass 2, next to the full-size video. A locked song (audio mask 0) is restored bit for bit.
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


def _split(samples):
    if getattr(samples, "is_nested", False):
        return list(samples.unbind()), True
    return [samples], False


def _pack(streams, nested):
    return comfy.nested_tensor.NestedTensor(streams) if nested else streams[0]


def _check_sigmas(sigmas, name):
    if not isinstance(sigmas, torch.Tensor) or sigmas.ndim != 1 or sigmas.numel() < 2:
        raise ValueError(f"Luna-H3-Sampler: {name} needs at least 2 values (one step), as a 1-D tensor")
    if not torch.isfinite(sigmas).all() or not bool((sigmas[1:] < sigmas[:-1]).all()):
        raise ValueError(f"Luna-H3-Sampler: {name} must be finite and strictly descending")
    if float(sigmas[0]) > 1.0 or float(sigmas[-1]) < 0.0:
        raise ValueError(f"Luna-H3-Sampler: {name} must lie in [0, 1] (rectified flow)")


def _model_sampling(model, name):
    ms = model.get_model_object("model_sampling")
    if not isinstance(ms, comfy.model_sampling.CONST):
        raise ValueError(f"Luna-H3-Sampler: {name} must be a rectified-flow model (MiniMax H3)")
    return ms


def arm_sigmas(model, scheduler, total_steps, transition, low, denoise=None):
    """The arm's share of one `total_steps` schedule, computed on the arm's own model_sampling (its shift).

    low=True: sigmas[0 .. transition]. low=False: sigmas[transition .. end], or, with `denoise`, the last
    `total_steps - transition` steps of the whole schedule stretched to `int(total_steps / denoise)` steps, so 1.0 is
    exactly the transition slice and lower values start pass 2 at a lower sigma (it changes the lifted video less).
    """
    ms = model.get_model_object("model_sampling")
    if low:
        return comfy.samplers.calculate_sigmas(ms, scheduler, total_steps).cpu()[: transition + 1]
    steps = total_steps - transition
    if denoise is None:
        return comfy.samplers.calculate_sigmas(ms, scheduler, total_steps).cpu()[transition:]
    if not 0.0 < denoise <= 1.0:
        raise ValueError("Luna-H3-Sampler: highres_denoise must be in (0, 1]")
    return comfy.samplers.calculate_sigmas(ms, scheduler, int(total_steps / denoise)).cpu()[-(steps + 1):]


def audio_handover(state, x0, sigma_from, sigma_to, scale_from, scale_to):
    """Move the audio from pass 1's final state to pass 2's first sigma; returns (x0 in VAE units, noise).

    `state` and `x0` are in pass 1's model space (audio carried at `scale_from`). Flow: x = (1 - s) * x0 + s * eps.
    Pass 2's sampler rebuilds `(1 - sigma_to) * process_in(x0_vae) + sigma_to * eps` with `process_in` scaling the
    audio by `scale_to`, which is exactly the audio's own trajectory at pass 2's noise level.
    """
    sigma_from = float(sigma_from)
    eps = (state - (1.0 - sigma_from) * x0) / sigma_from
    return x0 / scale_from, eps


def _full_masks(noise_mask, streams):
    """One full-shape float mask per stream (1 = generate, 0 = keep), or None when the latent has no mask."""
    if noise_mask is None:
        return None
    parts = list(noise_mask.unbind()) if getattr(noise_mask, "is_nested", False) else [noise_mask]
    masks = []
    for i, stream in enumerate(streams):
        if i < len(parts) and parts[i] is not None:
            masks.append(comfy.utils.reshape_mask(parts[i].float(), stream.shape).to(stream.device))
        else:
            masks.append(torch.ones(stream.shape, device=stream.device))
    return masks


def _resize_video(x, size, mode):
    return torch.nn.functional.interpolate(x.float(), size=size, mode=mode).to(x.dtype)


def _keyframes_at(conditioning, h, w):
    """Keyframe latents share the generation grid on H3; pass 1 needs them at the low grid."""
    out = []
    for cond, extra in conditioning:
        keyframes = extra.get("minimax_keyframes")
        if keyframes:
            extra = dict(extra)
            resized = []
            for kf in keyframes:
                kf = dict(kf)
                lat = kf.get("latent")
                if lat is not None and lat.ndim == 5 and tuple(lat.shape[-2:]) != (h, w):
                    kf["latent"] = _resize_video(lat, (lat.shape[2], h, w), "trilinear")
                resized.append(kf)
            extra["minimax_keyframes"] = resized
        out.append([cond, extra])
    return out


def _without_low_only_keyframes(conditioning, tag="h3md_low_only"):
    """H3MD 0.4.9: keyframes H3MD tagged low-res only are left out of pass 2 (pass 1 fixed the composition; pass 2
    only refines, so the painted picture is not pasted into the final frames).  Untagged keyframes stay."""
    out = []
    for cond, extra in conditioning:
        kfs = extra.get("minimax_keyframes")
        if kfs and any(kf.get(tag) for kf in kfs):
            extra = dict(extra)
            keep = [kf for kf in kfs if not kf.get(tag)]
            if keep:
                extra["minimax_keyframes"] = keep
            else:
                extra.pop("minimax_keyframes", None)
        out.append([cond, extra])
    return out


def _restore_exact(outputs, anchors, masks):
    """Exact keep: where a mask is 0 the anchor comes back bit for bit (soft masks are the sampler's business)."""
    return [torch.where(m.to(o.device) == 0, a.to(o), o) for o, a, m in zip(outputs, anchors, masks)]


def _write_low_head(low_video, low_mask, head_latent):
    head = _split(head_latent["samples"])[0][0]
    b, c, t, h, w = low_video.shape
    if head.ndim != 5 or head.shape[:2] != (b, c) or tuple(head.shape[-2:]) != (h, w) or not 0 < head.shape[2] <= t:
        raise ValueError("Luna-H3-Sampler: low_res_head must match the low grid, batch and channels "
                         "and be no longer than the video")
    k = head.shape[2]
    if low_mask is None or not torch.all(low_mask[:, :, :k] == 0):
        raise ValueError("Luna-H3-Sampler: low_res_head needs a protected video prefix (mask 0) in latent_image")
    low_video = low_video.clone()
    low_video[:, :, :k] = head.to(low_video)
    return low_video


def _write_low_base(low_video, low_mask, base_latent):
    """H3MD local redraw (0.4.0): every KEPT row (mask 0) of the low-res pass comes from the segment's own native
    low-res result instead of the downscaled final latent (a trilinear downscale of the final latent is not what the
    low-res pass makes; as context it gave a washed-out, doubled redraw in the 11-08 test)."""
    base = _split(base_latent["samples"])[0][0]
    if base.shape != low_video.shape:
        raise ValueError(f"Luna-H3-Sampler: low_res_base {tuple(base.shape)} must match the low-res video "
                         f"{tuple(low_video.shape)}")
    if low_mask is None:
        raise ValueError("Luna-H3-Sampler: low_res_base needs a noise mask (0 = kept rows)")
    return torch.where(low_mask == 0, base.to(low_video), low_video)


def _write_low_tail(low_video, low_mask, tail_latent):
    """H3MD rerun (2026-10-30): the kept video SUFFIX of the low-res pass (tail lock to the next segment's head)."""
    tail = _split(tail_latent["samples"])[0][0]
    b, c, t, h, w = low_video.shape
    if tail.ndim != 5 or tail.shape[:2] != (b, c) or tuple(tail.shape[-2:]) != (h, w) or not 0 < tail.shape[2] < t:
        raise ValueError("Luna-H3-Sampler: low_res_tail must match the low grid, batch and channels "
                         "and be shorter than the video")
    k = tail.shape[2]
    if low_mask is None or not torch.all(low_mask[:, :, -k:] == 0):
        raise ValueError("Luna-H3-Sampler: low_res_tail needs a protected video suffix (mask 0) in latent_image")
    low_video = low_video.clone()
    low_video[:, :, -k:] = tail.to(low_video)
    return low_video


def _x0_kept_exact(x0, low_video, low_masks, latent_format, nested):
    """H3MD 0.6.92: the saved low-res pass (pass1.pt) holds the KEPT video rows (mask 0: continuation head, tail lock)
    exactly, so a later run that reuses it without the same lock (the full run after a tail-locked low-res trial)
    gets the same low-res picture there.  The current run is unchanged (it applies its own mask)."""
    if low_masks is None:
        return x0
    try:
        streams = list(_split(x0)[0])
        kept = latent_format.process_in(low_video.to(streams[0])).to(streams[0])
        streams[0] = torch.where(low_masks[0].to(streams[0].device) == 0, kept, streams[0])
        return _pack(streams, nested)
    except Exception as exc:   # never lose the low-res pass over this
        logging.warning("[H3MD Progress] kept rows not written exactly into the saved low-res pass (%s)", exc)
        return x0


def _free_tail(masks, video_tokens: int, audio_tokens: int):
    """H3MD 0.6.92: masks for the high-res pass with the last `video_tokens` video rows / `audio_tokens` audio rows
    open again (1).  Used when the tail is locked on the LOW grid only - the next part exists only as a low-res take,
    so its lifted picture must not become this part's high-res tail; the high-res pass refines the tail freely from
    the locked low-res rows."""
    if masks is None or (video_tokens <= 0 and audio_tokens <= 0):
        return masks
    out = [m.clone() for m in masks]
    if video_tokens > 0:
        out[0][:, :, -video_tokens:] = 1.0
    if audio_tokens > 0:
        for m in out[1:]:
            m[..., -audio_tokens:] = 1.0
    return out


def _sample(model, noise, latent, masks, nested, positive, negative, cfg, sampler, sigmas, seed, on_x0=None):
    preview = None
    try:
        import latent_preview
        preview = latent_preview.prepare_callback(model, sigmas.shape[-1] - 1)
    except Exception:  # previews are optional (tests, headless runs)
        pass

    def callback(step, x0, x, total):
        if on_x0 is not None:
            on_x0(x0)
        if preview is not None:
            return preview(step, x0, x, total)

    mask = _pack(masks, nested) if masks is not None else None
    return comfy.samplers.sample(model, noise, positive, negative, cfg, model.load_device, sampler, sigmas,
                                 model.model_options, latent_image=latent, denoise_mask=mask, callback=callback,
                                 disable_pbar=not comfy.utils.PROGRESS_BAR_ENABLED, seed=seed)


def _audio_generated(masks, n_audio) -> bool:
    """True when some audio is generated (not a locked song everywhere)."""
    if n_audio == 0:
        return False
    if masks is None:
        return True
    return any(float(m.max()) > 0 for m in masks[1:])


def finish_audio_low(model, positive, negative, out_streams, audio_x0, audio_eps, masks, nested, low_size, cfg,
                     sampler, sigmas, noise_seed, batch_index):
    """H3MD 0.5.2 (issue #5): finish generated audio when the high-res pass could not (tiling with 2+ strips keeps
    the audio at pass 1's hand-over estimate, which is only a mid-schedule guess: dull / smeared sound).

    Same recipe as the 1-strip high-res pass - same model, schedule, cfg, audio start and audio noise - but the video
    is the FINAL video, scaled down to the low grid and held (mask 0), so this extra run is cheap (about a quarter of
    the frame) and the audio follows the frames that are actually delivered. Returns out_streams with new audio;
    locked audio (mask 0) is restored by the caller."""
    tic = time.perf_counter()
    final_video = out_streams[0]
    low_video = _resize_video(final_video, low_size, "trilinear")
    dev = low_video.device
    video_noise = comfy.sample.prepare_noise(low_video, (noise_seed + 1) % (1 << 64), batch_index)
    cont_masks = [torch.zeros(low_video.shape, device=dev)] + (
        [m.to(dev) for m in masks[1:]] if masks is not None else [torch.ones(a.shape, device=dev) for a in audio_x0])
    pos = _keyframes_at(_without_low_only_keyframes(positive), low_size[1], low_size[2])
    neg = _keyframes_at(_without_low_only_keyframes(negative), low_size[1], low_size[2])
    out = _sample(model, _pack([video_noise] + [e.to(video_noise) for e in audio_eps], nested),
                  _pack([low_video] + [a.to(low_video.device) for a in audio_x0], nested), cont_masks, nested,
                  pos, neg, cfg, sampler, sigmas, (noise_seed + 1) % (1 << 64))
    finished = [s.to(device=final_video.device, dtype=final_video.dtype) for s in _split(out)[0][1:]]
    logging.info("[Luna-H3-Sampler] audio finished on the low grid %s in %.1fs (high-res pass ran in strips and "
                 "kept the hand-over audio); audio changed by %.4f (mean abs)", tuple(low_size),
                 time.perf_counter() - tic,
                 float(sum((f.float() - o.float()).abs().mean() for f, o in zip(finished, out_streams[1:]))))
    return [final_video] + finished


def two_pass_sample(low_res_model, positive, negative, vae, latent_image, sampler_low, sampler_high, scheduler,
                    total_steps, transition, noise_seed, cfg_low, cfg_high, lowres_scale, rho, w_min, w_max,
                    latent_lifter=None, high_res_model=None, low_res_head=None, highres_denoise=None,
                    sigmas_low=None, sigmas_high=None, lift=None, low_res_tail=None, pass1_store=None,
                    low_only=False, low_res_base=None, remake_low_complete=False, audio_frozen=None,
                    sampler_audio=None, high_free_tail=None):
    """Return (latent, low_res_latent), both ComfyUI LATENT dicts in VAE space.

    `sigmas_low` / `sigmas_high` override the computed schedules. `lift` defaults to `luna_lift.lift_video`.
    `audio_frozen` (H3MD 0.5.2): callable, True when pass 2 kept the audio at pass 1's hand-over estimate (H3MD
    high-res tiling with 2+ strips); the audio is then finished by `finish_audio_low` on the low grid.
    `high_free_tail` (H3MD 0.6.92): (video_tokens, audio_tokens) of a tail locked on the LOW grid only - after pass 1
    those rows are opened again (see `_free_tail`).
    """
    if not 1 <= transition < total_steps:
        raise ValueError("Luna-H3-Sampler: transition must be at least 1 and below total_steps")
    if not 0.25 <= lowres_scale <= 1.0:
        raise ValueError("Luna-H3-Sampler: lowres_scale must be between 0.25 and 1")
    if not 0.0 <= rho <= 1.0 or not 0.0 <= w_min <= w_max <= 1.0:
        raise ValueError("Luna-H3-Sampler: need 0 <= rho <= 1 and 0 <= w_min <= w_max <= 1")
    high_model = high_res_model if high_res_model is not None else low_res_model
    ms_low = _model_sampling(low_res_model, "low_res_model")
    ms_high = _model_sampling(high_model, "high_res_model")
    if sigmas_low is None:
        sigmas_low = arm_sigmas(low_res_model, scheduler, total_steps, transition, low=True)
    if sigmas_high is None:
        sigmas_high = arm_sigmas(high_model, scheduler, total_steps, transition, low=False, denoise=highres_denoise)
    _check_sigmas(sigmas_low, "sigmas_low")
    _check_sigmas(sigmas_high, "sigmas_high")
    if remake_low_complete and float(sigmas_low[-1]) == 0.0:
        pass  # official Remake 6-step finishes at 0; high-res still uses its own unchanged schedule
    elif not 0.0 < float(sigmas_low[-1]) < 1.0:
        raise ValueError("Luna-H3-Sampler: pass 1 must stop above sigma 0 and below 1 (the transition is part-way)")
    noise_scale_high = float(getattr(ms_high, "noise_scale", 1.0))
    if noise_scale_high == 0.0:
        raise ValueError("Luna-H3-Sampler: high_res_model has noise_scale 0")
    if lift is None:
        from .luna_lift import lift_video as lift

    samples = comfy.sample.fix_empty_latent_channels(
        low_res_model, latent_image["samples"], latent_image.get("downscale_ratio_spacial", None),
        latent_image.get("downscale_ratio_temporal", None))
    streams, nested = _split(samples)
    if not nested or len(streams) < 2 or streams[0].ndim != 5:
        raise ValueError("Luna-H3-Sampler: latent_image must be an H3 audio+video latent")
    device = comfy.model_management.intermediate_device()
    streams = [s.to(device) for s in streams]
    video, audio = streams[0], streams[1:]
    _, _, T, H, W = video.shape
    h = max(2, round(H * lowres_scale / 2) * 2)
    w = max(2, round(W * lowres_scale / 2) * 2)
    masks = _full_masks(latent_image.get("noise_mask"), streams)
    batch_index = latent_image.get("batch_index", None)
    latent_format = low_res_model.get_model_object("latent_format")
    scale_low = float(getattr(ms_low, "audio_scale", 1.0))
    scale_high = float(getattr(ms_high, "audio_scale", 1.0))
    logging.info("[Luna-H3-Sampler] low=%s high=%s steps=%d+%d sigma %.4f -> %.4f",
                 (T, h, w), (T, H, W), sigmas_low.numel() - 1, sigmas_high.numel() - 1,
                 float(sigmas_low[-1]), float(sigmas_high[0]))

    # Pass 1: the first `transition` steps at the low grid.
    low_video = _resize_video(video, (T, h, w), "trilinear")
    low_masks = None
    if masks is not None:
        low_masks = [_resize_video(masks[0], (T, h, w), "nearest")] + masks[1:]
    if low_res_base is not None:   # H3MD local redraw: the kept rows are the segment's own low-res result
        low_video = _write_low_base(low_video, low_masks[0] if low_masks else None, low_res_base)
    if low_res_head is not None:
        low_video = _write_low_head(low_video, low_masks[0] if low_masks else None, low_res_head)
    if low_res_tail is not None:  # H3MD rerun: tail lock on the low grid
        low_video = _write_low_tail(low_video, low_masks[0] if low_masks else None, low_res_tail)
    low_in = [low_video] + audio
    low_latent = _pack(low_in, nested)
    last_x0 = {}
    cached = pass1_store.load_pass1() if pass1_store is not None else None   # H3MD progress cache
    if cached is not None:
        last_x0["x0"], state_vae = cached[0].to(device), cached[1].to(device)
    else:
        state_vae = _sample(low_res_model, comfy.sample.prepare_noise(low_latent, noise_seed, batch_index),
                            low_latent, low_masks, nested, _keyframes_at(positive, h, w),
                            _keyframes_at(negative, h, w), cfg_low, sampler_low, sigmas_low, noise_seed,
                            on_x0=lambda x0: last_x0.__setitem__("x0", x0))
        if pass1_store is not None and "x0" in last_x0:
            try:
                pass1_store.save_pass1(_x0_kept_exact(last_x0["x0"], low_video, low_masks, latent_format, nested),
                                       state_vae)
            except Exception as exc:
                logging.warning("[H3MD Progress] could not save the low-res pass (%s)", exc)
    if "x0" not in last_x0:
        raise RuntimeError("Luna-H3-Sampler: pass 1 gave no clean estimate (the sampler reported no step)")
    x0_streams = [s.to(device).float() for s in _split(last_x0["x0"])[0]]
    if low_masks is not None:   # 0.6.92: kept low-res rows exact (also when pass 1 came from the saved file)
        z_kept = latent_format.process_in(low_video.to(x0_streams[0])).to(x0_streams[0])
        x0_streams[0] = torch.where(low_masks[0].to(x0_streams[0].device) == 0, z_kept, x0_streams[0])
    if high_free_tail:
        masks = _free_tail(masks, int(high_free_tail[0]), int(high_free_tail[1]))
        logging.info("[Luna-H3-Sampler] tail locked on the low grid only: last %d video / %d audio rows refined "
                     "freely in pass 2", int(high_free_tail[0]), int(high_free_tail[1]))
    sigma_k = float(sigmas_low[-1])
    sigma_s = float(sigmas_high[0])

    # Video: pass 1's clean estimate, kept regions exact, lifted to the high grid.
    z0_low = latent_format.process_out(x0_streams[0]).to(video.dtype)
    if low_masks is not None:
        z0_low = torch.where(low_masks[0] == 0, low_video, z0_low)
    lifted = lift(z0_low, vae, (H, W), rho, w_min, w_max, latent_format, latent_lifter=latent_lifter,
                  mask=masks[0] if masks is not None else None).to(video)
    if masks is not None:
        lifted = torch.where(masks[0] == 0, video, lifted)

    # Audio: its own trajectory, moved from pass 1's sigma to pass 2's. The sampler returned
    # process_out(state / (1 - sigma_k)); undo that to get pass 1's model-space state.
    state_streams = [s.to(device).float() for s in _split(state_vae)[0]]
    audio_x0, audio_eps = [], []
    for state_a, x0_a in zip(state_streams[1:], x0_streams[1:]):
        if remake_low_complete and sigma_k == 0.0:
            # Residual eps is undefined at sigma 0; high-res re-noises audio like a new start.
            audio_x0.append((x0_a / scale_low).to(audio[0].dtype))
            audio_eps.append(comfy.sample.prepare_noise(x0_a, (noise_seed + 1) % (1 << 64), batch_index)
                             / noise_scale_high)
        else:
            x0_vae, eps = audio_handover(state_a * scale_low * (1.0 - sigma_k), x0_a, sigma_k, sigma_s,
                                         scale_low, scale_high)
            audio_x0.append(x0_vae.to(audio[0].dtype))
            audio_eps.append(eps / noise_scale_high)  # the sampler multiplies its noise by noise_scale
    if masks is not None:  # a locked song stays the song
        audio_x0 = [torch.where(m == 0, a, x) for x, a, m in zip(audio_x0, audio, masks[1:])]

    if low_only:   # H3MD window-exp preview: stop after pass 1; the lifted low-res result is the output
        dtype = comfy.model_management.intermediate_dtype()
        out_streams = [s.to(device=device, dtype=dtype) for s in [lifted] + audio_x0]
        if masks is not None:
            out_streams = _restore_exact(out_streams, [video] + audio, masks)
        logging.info("[Luna-H3-Sampler] low-res preview: high-res pass skipped")
        latent = latent_image.copy()
        latent["samples"] = _pack(out_streams, nested)
        low_res_latent = latent_image.copy()
        low_res_latent["samples"] = _pack([z0_low.to(dtype=dtype)] + out_streams[1:], nested)
        return latent, low_res_latent

    # Pass 2: the rest of the schedule at the high grid.
    high_masks = masks if masks is not None else None
    video_noise = comfy.sample.prepare_noise(lifted, (noise_seed + 1) % (1 << 64), batch_index)
    high_in = [lifted] + audio_x0
    out = _sample(high_model, _pack([video_noise] + [e.to(video_noise) for e in audio_eps], nested),
                  _pack(high_in, nested), high_masks, nested, _without_low_only_keyframes(positive),
                  _without_low_only_keyframes(negative), cfg_high, sampler_high,
                  sigmas_high, (noise_seed + 1) % (1 << 64))
    dtype = comfy.model_management.intermediate_dtype()
    out_streams = [s.to(device=device, dtype=dtype) for s in _split(out)[0]]
    logging.info("[Luna-H3-Sampler] check: video mask %s; lifted std %.4f; pass 2 changed the video by %.4f "
                 "(mean abs); sigmas_high %s",
                 "none" if masks is None else "mean %.3f min %.3f" % (float(masks[0].mean()), float(masks[0].min())),
                 float(lifted.float().std()), float((out_streams[0].float() - lifted.float()).abs().mean()),
                 [round(float(s), 4) for s in sigmas_high])
    if (audio_frozen is not None and not remake_low_complete and _audio_generated(masks, len(audio))
            and audio_frozen()):
        out_streams = finish_audio_low(high_model, positive, negative, out_streams, audio_x0, audio_eps, masks,
                                       nested, (T, h, w), cfg_high, sampler_audio or sampler_high, sigmas_high,
                                       noise_seed, batch_index)
    if masks is not None:  # after the last cast, so a kept value is not rounded again
        out_streams = _restore_exact(out_streams, [video] + audio, masks)
    latent = latent_image.copy()
    latent["samples"] = _pack(out_streams, nested)

    # low_res_latent: pass 1's clean video on the low grid (the continuation head) with the final audio.
    low_res_latent = latent_image.copy()
    low_res_latent["samples"] = _pack([z0_low.to(dtype=dtype)] + out_streams[1:], nested)
    if low_masks is not None:
        low_res_latent["noise_mask"] = _pack(low_masks, nested)
    return latent, low_res_latent
