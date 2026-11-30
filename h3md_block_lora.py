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
                        "LoRAs here (LoRAs loaded by other nodes stay on). 没接总控台：分镜 LoRA 表只能加，不能关掉别的"
                        "节点加的 LoRA。", _TAG, which)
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


def save_initial_plan(body: dict) -> dict:
    """Add the LoRA facts and write output/H3MD_initial_plan_YYYYMMDD_NNN.json (never overwrites)."""
    import datetime
    import os
    import folder_paths
    names = []
    for w in PASSES:
        names += [r.get("lora") for r in (body.get("film") or {}).get(w) or []]
        for b in body.get("blocks") or []:
            names += [r.get("lora") for r in (b.get("loras") or {}).get(w) or []]
    seen, info = set(), {}
    for nm in names:
        if nm and nm not in seen:
            seen.add(nm)
            info[nm] = lora_info(nm)
    body = dict(body, loraInfo=info,
                instructions=("H3MD Director Advance initial plan. Write the full plan with the H3MD Director skill, "
                              "section 'Advance': keep each block's LoRA table on the shots made from it (segment "
                              "'loras' = the block's 'changes'), put each shot's trigger words into that shot's prompt "
                              "(loraInfo.trigger; the file name may also carry them), design a hard cut or a "
                              "continuation where the LoRAs change, no continuous take longer than ~30 s, a continued "
                              "shot longer than its overlap. LoRAs without a trigger: look them up (sha256 / name), "
                              "then list the ones still unknown and ask the user."))
    out_dir = folder_paths.get_output_directory()
    day = datetime.date.today().strftime("%Y%m%d")
    k = 1
    while True:
        path = os.path.join(out_dir, f"H3MD_initial_plan_{day}_{k:03d}.json")
        if not os.path.exists(path):
            break
        k += 1
    with open(path, "w", encoding="utf-8") as f:
        json.dump(body, f, ensure_ascii=False, indent=2)
    unknown = sorted(nm for nm, v in info.items() if not v.get("trigger") and not v.get("missing"))
    LOG.info("%s initial plan saved: %s (%d LoRAs, %d without trigger words in the file)", _TAG, path, len(info),
             len(unknown))
    return {"path": path, "unknown_triggers": unknown, "missing": sorted(nm for nm, v in info.items() if v.get("missing"))}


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
            return web.json_response(res)
        except Exception as exc:
            LOG.warning("%s initial plan failed: %s", _TAG, exc)
            return web.json_response({"error": str(exc)}, status=500)

    return True


try:
    register_routes()
except Exception as _exc:  # never blocks node loading
    LOG.warning("%s routes not registered: %s", _TAG, _exc)
