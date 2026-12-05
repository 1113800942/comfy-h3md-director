"""0.6.6: H3MD's own Chunk FeedForward (exact) and Sage Attention (used when available, never an error)."""
import os
import sys

import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import h3md_fixtures  # noqa: E402,F401
import comfy.ops  # noqa: E402
import h3md_ffchunk as FF  # noqa: E402
import h3md_speed_patches as SP  # noqa: E402


class _Mlp(torch.nn.Module):
    def __init__(self, hidden=16, inner=24):
        super().__init__()
        ops = comfy.ops.disable_weight_init
        self.fc1 = ops.Linear(hidden, inner * 2)
        self.fc2 = ops.Linear(inner, hidden)
        torch.manual_seed(3)
        for p in self.parameters():
            torch.nn.init.normal_(p, std=0.2)


def test_chunked_feedforward_gives_the_same_result():
    """0.6.94: the node runs on H3MD's own slicing (h3md_ffchunk) with a (parts, min_rows) limit."""
    import comfy.ops
    mlp, x = _Mlp(), torch.randn(37, 16)

    def orig(self, t):
        return comfy.ops.linear_input_act(self.fc2, self.fc1(t), "swiglu")

    whole = orig(mlp, x)
    for chunks in (2, 3, 5, 64):
        got = FF.chunked_forward(orig, (chunks, 8))(mlp, x)
        assert got.shape == whole.shape and torch.allclose(got, whole, atol=1e-6), chunks
    assert torch.equal(FF.chunked_forward(orig, (4, 4096))(mlp, x), whole)      # under the threshold: not sliced
    assert FF.rows_for((3, 8), 37) == 13 and FF.rows_for((3, 64), 37) == 0 and FF.rows_for((1, 8), 37) == 0
    assert FF.rows_for(8, 37) == 8
    # with a fixed row limit as well, the smaller slice wins
    assert torch.allclose(FF.chunked_forward(orig, [8, (2, 8)])(mlp, x), whole, atol=1e-6)


class _Patcher:
    def __init__(self, dm):
        self.dm, self.patches = dm, {}

    def clone(self):
        c = _Patcher(self.dm)
        c.patches = dict(self.patches)
        return c

    def get_model_object(self, name):
        assert name == "diffusion_model"
        return self.dm

    def add_object_patch(self, key, obj):
        self.patches[key] = obj


def test_chunk_node_wraps_an_h3_model_and_leaves_the_input_model_alone():
    import h3md_fixtures as HF
    import comfy.patcher_extension as PE
    model = HF.tiny_h3_model()
    out = SP.H3MDChunkFeedForward().run(model, 3, 8)[0]
    key = PE.WrappersMP.DIFFUSION_MODEL
    wrappers = lambda m: m.wrappers.get(key, {})  # noqa: E731
    assert out is not model and FF.SPLIT_KEY in wrappers(out) and FF.SPLIT_KEY not in wrappers(model)
    assert not getattr(out, "object_patches", {})                              # no forward of the network replaced
    lat = HF.av_latent(t=7, h=8, w=8, seed=2)
    sig = torch.linspace(1.0, 0.0, 4)
    import comfy.sample
    import comfy.samplers

    def go(m):
        noise = comfy.sample.prepare_noise(lat["samples"], 5)
        return comfy.samplers.sample(m, noise, HF.empty_cond(), HF.empty_cond(), 1.0, m.load_device,
                                     HF.sampler("euler"), sig, m.model_options, latent_image=lat["samples"], seed=5)

    a, b = go(model), go(out)
    assert all(torch.allclose(x, y, atol=1e-5) for x, y in zip(a.unbind(), b.unbind()))
    assert FF._ACTIVE == []                                                    # nothing left patched after the run
    assert SP.H3MDChunkFeedForward().run(model, 1, 8)[0] is model            # chunks 1 = off
    other = _Patcher(torch.nn.Module())                                         # not an H3 model: unchanged
    assert SP.H3MDChunkFeedForward().run(other, 3, 8)[0] is other
    spec = SP.H3MDChunkFeedForward.INPUT_TYPES()["required"]
    assert list(spec) == ["model", "chunks", "seq_threshold"]                   # KJNodes' order: values carry over
    assert spec["chunks"][1]["default"] == 2 and spec["seq_threshold"][1]["default"] == 4096


def test_sage_attention_is_used_when_there_and_skipped_without_error(monkeypatch):
    model, patched = object(), object()
    monkeypatch.setattr(SP, "_kj_sage_class", lambda: None)                     # KJNodes not installed
    assert SP.H3MDSageAttention().run(model)[0] is model

    class Out:
        def __init__(self, v):
            self.result = (v,)

    class Kj:
        @classmethod
        def execute(cls, m):
            assert m is model
            return Out(patched)

    monkeypatch.setattr(SP, "_kj_sage_class", lambda: Kj)
    assert SP.H3MDSageAttention().run(model)[0] is patched

    class KjNoSage:
        @classmethod
        def execute(cls, m):
            raise RuntimeError("sageattention is not new enough version")

    monkeypatch.setattr(SP, "_kj_sage_class", lambda: KjNoSage)                 # the package missing / too old
    assert SP.H3MDSageAttention().run(model)[0] is model
    assert set(SP.NODE_CLASS_MAPPINGS) == {"H3MDChunkFeedForward", "H3MDSageAttention"}


def test_sage_status_and_install_steps_for_this_machine(monkeypatch):
    """0.6.6 (user 00:41): show the state, and tell the user what to install - never install anything ourselves."""
    import sys
    import types
    monkeypatch.setattr(SP, "_kj_sage_class", lambda: None)
    monkeypatch.setattr(SP, "_sage2_importable", lambda: False)
    info = SP.sage_info()
    assert info["active"] is False and info["missing"] == ["ComfyUI-KJNodes", "sageattention 2.x"]
    assert "KJNodes" in info["how_zh"] and "1.0.6" in info["how_zh"] and info["python"] in info["how_zh"]
    assert "未加速" in info["status_zh"] and "Restart ComfyUI" in info["how_en"]
    win = SP.install_steps({"kjnodes": True, "sageattention": False, "windows": True, "python": "C:/py/python.exe",
                            "torch": "2.13.0", "cuda": "13.0"})
    assert "triton-windows" in win["zh"] and "cu130" in win["zh"] and "woct0rdho" in win["zh"] and "KJNodes" not in win["zh"]
    lin = SP.install_steps({"kjnodes": True, "sageattention": False, "windows": False, "python": "/venv/bin/python",
                            "torch": "2.13.0", "cuda": "13.0"})
    assert "thu-ml/SageAttention" in lin["en"] and "triton-windows" not in lin["en"]
    assert SP.install_steps({"kjnodes": True, "sageattention": True}) == {"zh": "", "en": ""}

    kj = types.ModuleType("fake_kj_ltxv")
    kj._cuda_archs, kj._ck = ["sm120"], object()
    cls = type("Kj", (), {"__module__": "fake_kj_ltxv"})
    monkeypatch.setitem(sys.modules, "fake_kj_ltxv", kj)
    monkeypatch.setattr(SP, "_kj_sage_class", lambda: cls)
    on = SP.sage_info()
    assert on["active"] is True and on["missing"] == [] and on["how_zh"] == "" and "已加速" in on["status_zh"]
    kj._cuda_archs = None                                   # KJNodes there, the package missing or too old
    off = SP.sage_info()
    assert off["active"] is False and off["missing"] == ["sageattention 2.x"] and "KJNodes" not in off["how_en"]
