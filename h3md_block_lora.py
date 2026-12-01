"""H3MD 0.6.7 per-block LoRA tables (H3MD Director Advance).

Plan format (only Advance plans carry it; every other plan is unchanged and keeps its cache keys):

  segment "loras": {"low":  [{"lora": "file.safetensors", "strength": 0.8, "on": true, "key": "...",
                              "sha256": "...", "trigger": "..."}, ...],
                    "high": [ ... ]}

A segment's table holds this shot's CHANGES to the film table (the Control Panel lists): a listed LoRA that is in
the film table gets this row's switch / strength; a listed LoRA that is not in it is added; a film LoRA that is not
listed keeps the film's value - so changing the film table later reaches every shot that did not change that LoRA
(the Advance rule "only items changed in a block are its own").  on=false or strength 0 = off for this shot.
A segment without "loras" uses the film table exactly as before.
Also accepted (GitHub issue form): a flat list [{"lora", "strength", "pass": "low|high|both"}].

How the Loop applies a table: the Control Panel records the rows it put on each model (model_options
"h3md_panel_rows").  For a shot with its own table the Loop clones that model and adds each changed LoRA
again with strength (wanted - already on).  A LoRA's weight change is linear in its strength, so adding -s
removes a panel LoRA and +d changes its strength, while every other patch on the model (speed LoRA, attention
patches of nodes between the panel and the Loop) stays as it is.  Nothing else in the graph has to change.

The modes' own parts (Remake's swap model on remake_model, TARA's motion patch) are not LoRA rows of the panel,
so a shot table can never switch them off ("locked" by construction).
"""
from __future__ import annotations

import json
import logging

LOG = logging.getLogger("H3MD")
_TAG = "[H3MD BlockLoRA]"
KEY = "loras"                  # segment key
PANEL_ROWS = "h3md_panel_rows"  # model_options key: rows the Control Panel applied ({lora, file, strength})
PASSES = ("low", "high")


def _f(x, default=1.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return float(default)


def _row(r: dict) -> dict | None:
    if not isinstance(r, dict) or not str(r.get("lora") or "").strip():
        return None
    out = {"lora": str(r["lora"]).strip(), "strength": round(_f(r.get("strength", 1.0)), 6),
           "on": bool(r.get("on", True))}
    for k in ("key", "sha256", "trigger"):
        if r.get(k):
            out[k] = str(r[k])
    if r.get("hidden"):          # 0.6.8: removed from this shot in the editor (off, not shown)
        out["hidden"] = True
        out["on"] = False
    return out


def normalize(value, n: int = 0, notes: list | None = None):
    """Plan segment 'loras' -> {"low": [rows], "high": [rows]} or None (absent = film default)."""
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            raise ValueError(f"H3MD Director: segment {n} loras is not valid JSON")
    out = {"low": [], "high": []}
    if isinstance(value, list):                         # issue form: [{"lora", "strength", "pass"}]
        for r in value:
            row = _row(r)
            if row is None:
                continue
            p = str((r or {}).get("pass") or "both").lower()
            if p not in ("low", "high", "both"):
                raise ValueError(f"H3MD Director: segment {n} loras: pass must be low|high|both (got {p!r})")
            for w in PASSES:
                if p in (w, "both"):
                    out[w].append(dict(row))
    elif isinstance(value, dict):
        for w in PASSES:
            rows = value.get(w) or []
            if not isinstance(rows, list):
                raise ValueError(f"H3MD Director: segment {n} loras.{w} must be a list")
            for r in rows:
                row = _row(r)
                if row is not None:
                    out[w].append(row)
    else:
        raise ValueError(f"H3MD Director: segment {n} loras must be an object {{low, high}} or a list")
    if not out["low"] and not out["high"]:   # no changes = the film table (same group, same cache keys)
        return None
    return out


def active(rows) -> dict:
    """{lora file name: summed strength} of the rows that are on (a name listed twice adds up)."""
    act = {}
    for r in rows or ():
        s = _f(r.get("strength", 1.0))
        if r.get("on", True) and s != 0:
            act[r["lora"]] = round(act.get(r["lora"], 0.0) + s, 6)
    return act


def overrides(rows) -> dict:
    """{lora name: strength} of a shot table (override semantics: an 'off' row is kept, as strength 0 - it switches a
    film LoRA off; the last row of a name wins)."""
    out = {}
    for r in rows or ():
        s = _f(r.get("strength", 1.0))
        out[r["lora"]] = round(s, 6) if r.get("on", True) else 0.0
    return out


def signature(loras):
    """Canonical form of a segment table for comparing and cache keys (None = film default)."""
    if loras is None:
        return None
    return {w: sorted(overrides(loras.get(w)).items()) for w in PASSES}


def same(a: dict, b: dict) -> bool:
    """True when two segments use the same LoRAs (window mode: they may share a run group)."""
    return signature(a.get(KEY)) == signature(b.get(KEY))


def describe(loras) -> str:
    if loras is None:
        return "film default"
    parts = []
    for w in PASSES:
        ov = overrides(loras.get(w))
        parts.append(f"{w}: " + (", ".join(f"{k} {'off' if v == 0 else format(v, 'g')}" for k, v in ov.items())
                                 or "film table"))
    return "film table with " + "; ".join(parts)


def delta(panel_rows, wanted_rows) -> list:
    """[(lora name, strength to ADD)] that turns the panel's LoRAs into this shot's (0 changes left out).
    panel_rows: what the Control Panel applied ([{lora, strength}]); wanted_rows: the shot's changes."""
    have = active([dict(r, on=True) for r in panel_rows or ()])
    # a recommended row may be saved under its official name while the file on disk is a renamed copy: the panel
    # records both ({"lora": file, "name": listed name}), so the shot table may use either
    alias = {r["name"]: r["lora"] for r in panel_rows or () if r.get("name")}
    want = dict(have)
    for name, s in overrides(wanted_rows).items():
        name = alias.get(name, name)
        if s == 0:
            want.pop(name, None)
        else:
            want[name] = s
    out = []
    for name in list(have) + [k for k in want if k not in have]:
        d = round(want.get(name, 0.0) - have.get(name, 0.0), 6)
        if d != 0:
            out.append((name, d))
    return out


def segment_sig(base_sig, seg: dict):
    """Cache-key LoRA part of one segment: the film's (unchanged for shots without a table) or film + table."""
    t = seg.get(KEY)
    if t is None:
        return base_sig
    sig = signature(t)
    # kept per pass, so the Loop's low-res key (pass1.pt) still changes only with the low-res LoRAs
    return dict(base_sig or {}, block_low=sig["low"], block_high=sig["high"])


class SegmentModels:
    """Per-segment model builder for the Loop: clones the incoming model and applies the delta.  Consecutive shots
    with the same table reuse the same clone (no new patching)."""

    def __init__(self):
        self._last = {}     # which -> (sig, model)
        self._files = {}    # path -> state dict

    def _load(self, name):
        import comfy.utils
        import folder_paths
        path = folder_paths.get_full_path("loras", name)
        if path is None:
            try:
                from . import h3md_control_panel as CP
            except ImportError:
                import h3md_control_panel as CP
            found = CP.find_lora(name)
            path = folder_paths.get_full_path("loras", found) if found else None
        if path is None:
            return None
        if path not in self._files:
            self._files[path] = comfy.utils.load_torch_file(path, safe_load=True)
        return self._files[path]

    def model_for(self, model, seg: dict, which: str, where: str = ""):
        t = seg.get(KEY)
        if model is None or t is None:
            return model
        sig = signature(t)[which]
        last = self._last.get(which)
        if last is not None and last[0] == sig and last[2] is model:
            return last[1]
        panel = ((getattr(model, "model_options", None) or {}).get(PANEL_ROWS)) or []
        if not panel and not getattr(self, "_warned_no_panel", False):
            LOG.warning("%s the %s-res model carries no H3MD Control Panel LoRA rows: a shot table can only ADD "
                        "LoRAs here (LoRAs loaded by other nodes stay on).", _TAG, which)
            self._warned_no_panel = True
        changes = delta(panel, t.get(which))
        out = model.clone() if changes else model
        if changes:
            import comfy.sd
            try:
                from . import h3md_lora as HL
            except ImportError:
                import h3md_lora as HL
            done = []
            for name, d in changes:
                lora = self._load(name)
                if lora is None:
                    LOG.warning("%s %s %s-res: LoRA '%s' not in models/loras - skipped", _TAG, where, which, name)
                    continue
                if any(k.endswith(("dora_scale", ".dora_scale")) for k in lora):
                    LOG.warning("%s %s: '%s' is a DoRA; its strength is not exactly linear, so switching it off per "
                                "shot is approximate", _TAG, where, name)
                out, _ = comfy.sd.load_lora_for_models(out, None, lora, d, 0)
                done.append(f"{name} {d:+g}")
            HL.add_lora_sig(out, ("block", which, sig))
            LOG.info("%s %s %s-res: %s", _TAG, where, which, ", ".join(done) or "no change")
        self._last[which] = (sig, out, model)
        return out


# ------------------------------------------------------------------ initial plan (Advance "生成初始计划" button)
_SHA_CACHE = {}   # (path, size, mtime_ns) -> sha256
TRIGGER_KEYS = ("modelspec.trigger_phrase", "trigger_phrase", "trigger_words", "trigger_word", "activation_text",
                "ss_trigger_words")


def _sha256(path: str) -> str:
    import hashlib
    import os
    st = os.stat(path)
    k = (path, st.st_size, st.st_mtime_ns)
    if k not in _SHA_CACHE:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 22), b""):
                h.update(chunk)
        _SHA_CACHE[k] = h.hexdigest()
    return _SHA_CACHE[k]


def _metadata(path: str) -> dict:
    """safetensors header __metadata__ (no tensors are read)."""
    import struct
    try:
        with open(path, "rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            if n <= 0 or n > 100_000_000:
                return {}
            head = json.loads(f.read(n).decode("utf-8", "replace"))
        return head.get("__metadata__") or {}
    except Exception:
        return {}


def trigger_from_metadata(meta: dict):
    """Trigger words an author wrote into the file (several conventions), or None.  Tag frequencies of the training
    captions are NOT taken as triggers (they are guesses) - the AI looks those LoRAs up or asks the user."""
    for k in TRIGGER_KEYS:
        v = meta.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None


def lora_info(name: str) -> dict:
    """{file, sha256, trigger} for one LoRA in models/loras ({file, missing: True} when it is not there)."""
    import folder_paths
    path = folder_paths.get_full_path("loras", name)
    found = name
    if path is None:   # a recommended LoRA listed under its official name, saved as a renamed copy
        try:
            try:
                from . import h3md_control_panel as CP
            except ImportError:
                import h3md_control_panel as CP
            found = CP.find_lora(name)
            path = folder_paths.get_full_path("loras", found) if found else None
        except Exception:
            path = None
    if path is None:
        return {"file": name, "missing": True}
    out = {"file": name} if found == name else {"file": name, "onDisk": found}
    side = _sidecar(path)   # LoRA Manager / Civitai helper file next to the LoRA: hash + the author's trigger words
    if side.get("sha256"):
        out["sha256"] = str(side["sha256"]).lower()
    else:
        try:
            out["sha256"] = _sha256(path)
        except Exception as exc:
            out["sha256_error"] = str(exc)
    t = trigger_from_metadata(_metadata(path)) or side.get("trigger")
    if t:
        out["trigger"] = t
    if side.get("civitai"):
        out["civitai"] = side["civitai"]
    return out


def _sidecar(path: str) -> dict:
    """<name>.metadata.json (ComfyUI-Lora-Manager) or <name>.civitai.info next to the LoRA: {sha256, trigger,
    civitai} - only what is there.  trainedWords [] means the author listed none (not 'unknown')."""
    import os
    base = os.path.splitext(path)[0]
    for side in (base + ".metadata.json", base + ".civitai.info"):
        try:
            with open(side, encoding="utf-8") as f:
                j = json.load(f)
        except Exception:
            continue
        civ = j.get("civitai") if isinstance(j.get("civitai"), dict) else j
        words = civ.get("trainedWords") if isinstance(civ, dict) else None
        out = {}
        if j.get("sha256"):
            out["sha256"] = j["sha256"]
        if isinstance(words, list) and any(str(w).strip() for w in words):
            out["trigger"] = ", ".join(str(w).strip() for w in words if str(w).strip())
        mid = (civ or {}).get("modelId") if isinstance(civ, dict) else None
        if mid:
            out["civitai"] = f"https://civitai.com/models/{mid}"
        return out
    return {}


INITIAL_KIND = "initial_plan"
AI_README = """# H3MD Director Advance - initial plan `{package}`

The user split the film into blocks on the H3MD Director Advance node and set, for every block, its own
reference media (pictures / videos / audio, in `media/`, listed per block) and its own LoRAs (only the ones
switched on, with their strengths). What is left for you: the length of each block and the prompts.

- `initial_plan.json` - `blocks[k]`: `images` /
  `videos` / `audios` (media ids of this block; the files are in `plan.json` -> media and in `media/`),
  `loras.low` / `loras.high` (LoRAs that are ON in this block, with strength), `changes` (copy it unchanged into
  segment `loras` of every shot you make from this block), `loraInfo` (sha256, trigger words found locally).
- `plan.json` - the plan as it stands (no lengths / prompts yet), with the media list.

This package carries NO prompt text on purpose (an old prompt could be left over from an earlier plan): write
every shot from the block's media and the user's message. If what a block should show is not clear from them, ask.


Follow the H3MD Director skill, section 15 "Advance". Ask the user only for what is missing: a block with no
length -> ask for the length; a LoRA whose trigger words are unknown (after you looked up
its sha256 / name) -> ask in ONE list ("paste its trigger, or say it has none"). Then write the full plan and give
it back as an importable plan package named `PLAN_<same name>_<YYYYMMDD>_<NNN>.zip` (packages start with their
type: INIT_ = initial plan, KF_ = keyframe export, PLAN_ = plan to import).
"""


def save_initial_plan(body: dict) -> dict:
    """The Advance initial plan as one package for the AI: output/H3MD_plans/INIT_<name>_<date>_<NNN>.zip
    (never overwritten) = plan.json + media/ (from the plan export) + initial_plan.json + README_for_AI.md."""
    import io
    import os
    import zipfile
    import folder_paths
    try:
        from . import h3md_plan_io as PIO
        from . import h3md_keyframe as K
    except ImportError:
        import h3md_plan_io as PIO
        import h3md_keyframe as K
    name = PIO.safe_name(str(body.get("name") or "").replace(" ", "_"), "H3MD").replace(" ", "_")
    names = []
    for b in body.get("blocks") or []:   # only LoRAs that are ON in some block (unticked rows are never exported)
        for w in PASSES:
            names += [r.get("lora") for r in (b.get("loras") or {}).get(w) or []]
    info = {}
    for nm in names:
        if nm and nm not in info:
            info[nm] = lora_info(nm)
    # 0.6.7 (user 22:39): the initial plan is always clean - no prompt text (an old one could be left over from an
    # earlier plan and clash with the new media in ways nobody notices).  To change an existing plan the user exports
    # it from the Director (PLAN_ package, prompts included) instead.
    plan = json.loads(json.dumps(body.get("plan") or {}))
    for seg in plan.get("segments") or []:
        seg["prompt"] = ""
    blocks = [{k: v for k, v in b.items() if k not in ("note", "existingPrompt", "prompt")}
              for b in body.get("blocks") or []]
    data, man = PIO.export_plan(plan, None, folder_paths.get_input_directory(), with_media=True,
                                include_big_videos=True, name=name)
    odir = os.path.join(folder_paths.get_output_directory(), "H3MD_plans")
    os.makedirs(odir, exist_ok=True)
    path = K.stamp_name(odir, name, INITIAL_KIND, ".zip")
    stem = os.path.splitext(os.path.basename(path))[0]
    initial = {"type": "h3md_initial_plan", "version": 1, "package": stem,
               "globalPrompt": body.get("globalPrompt") or plan.get("globalPrompt") or "",
               "blocks": blocks, "loraInfo": info}
    buf = io.BytesIO(data)
    with zipfile.ZipFile(buf, "a", zipfile.ZIP_DEFLATED) as z:
        z.writestr("initial_plan.json", json.dumps(initial, ensure_ascii=False, indent=2))
        z.writestr("README_for_AI.md", AI_README.format(package=stem))
    with open(path, "wb") as f:
        f.write(buf.getvalue())
    unknown = sorted(nm for nm, v in info.items() if not v.get("trigger") and not v.get("missing"))
    not_packed = [e["file"] for e in man.get("media") or [] if not e.get("included")]
    LOG.info("%s initial plan saved: %s (%d blocks, %d LoRAs on, %d without trigger words found locally%s)", _TAG,
             path, len(initial["blocks"]), len(info), len(unknown),
             f"; media not found: {not_packed}" if not_packed else "")
    # 0.6.91: the zip also goes back to the page (a browser download): on RunningHub the file saved here stays on a
    # machine the user cannot reach
    return {"path": path, "unknown_triggers": unknown, "not_packed": not_packed,
            "missing": sorted(nm for nm, v in info.items() if v.get("missing")), "_data": buf.getvalue()}


def register_routes() -> bool:
    try:
        import asyncio
        from aiohttp import web
        from server import PromptServer
        routes = PromptServer.instance.routes
    except Exception:
        return False

    @routes.post("/h3md/block_lora/initial_plan")
    async def h3md_block_lora_initial_plan(request):
        try:
            body = await request.json()
            if not isinstance(body, dict):
                return web.json_response({"error": "body must be a JSON object"}, status=400)
            res = await asyncio.get_running_loop().run_in_executor(None, lambda: save_initial_plan(body))
            data = res.pop("_data", None)
            if not body.get("download") or data is None:   # old page: the JSON answer as before
                return web.json_response(res)
            # 0.6.91: the zip itself, the result as base64 JSON in a header (ASCII-safe through any proxy)
            import base64
            import os
            import urllib.parse
            info = base64.b64encode(json.dumps(res, ensure_ascii=False).encode("utf-8")).decode("ascii")
            return web.Response(body=data, content_type="application/zip", headers={
                "Content-Disposition": "attachment; filename*=UTF-8''" + urllib.parse.quote(os.path.basename(res["path"])),
                "X-H3MD-Info": info, "Access-Control-Expose-Headers": "Content-Disposition, X-H3MD-Info"})
        except Exception as exc:
            LOG.warning("%s initial plan failed: %s", _TAG, exc)
            return web.json_response({"error": str(exc)}, status=500)

    return True


try:
    register_routes()
except Exception as _exc:  # never blocks node loading
    LOG.warning("%s routes not registered: %s", _TAG, _exc)
