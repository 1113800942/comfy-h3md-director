"""0.6.93 (GitHub #32): no float64 cast of a device tensor - MPS (Apple Silicon) has no float64.

sigma_step_ratio and the cache fingerprint move the values to the CPU first.  The results must be what they were.
"""
import ast
import hashlib
import os
import unittest

import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(path, names):
    """The named top-level functions of a module, without importing ComfyUI."""
    src = open(os.path.join(ROOT, path), encoding="utf-8").read()
    tree = ast.parse(src)
    body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    ns = {"torch": torch}
    exec(compile(ast.Module(body=body, type_ignores=[]), path, "exec"), ns)
    return [ns[n] for n in names]


def _old_ratio(sigma, sigmas):   # 0.6.92, word for word
    cur = float(torch.as_tensor(sigma).flatten()[0])
    if cur <= 0.0:
        return 0.0
    if sigmas is None or len(sigmas) == 0:
        return 1.0
    sig = torch.as_tensor(sigmas, dtype=torch.float64).flatten()
    idx = int(torch.argmin((sig - cur).abs()))
    nxt = float(sig[idx + 1]) if idx + 1 < sig.numel() else 0.0
    return float(min(max(nxt / cur, 0.0), 1.0))


class SigmaStepRatio(unittest.TestCase):
    def setUp(self):
        (self.f,) = _load("h3md_director.py", ["sigma_step_ratio"])
        self.sched = [1.0, 0.9937, 0.9875, 0.9812, 0.975, 0.909375, 0.725, 0.421875, 0.0]

    def test_same_as_before(self):
        for dtype in (torch.float32, torch.float16, torch.bfloat16, torch.float64):
            sig = torch.tensor(self.sched, dtype=dtype)
            for s in sig:
                self.assertEqual(self.f(s.reshape(1), sig), _old_ratio(s.reshape(1), sig))
        for s in self.sched:                      # plain list
            self.assertEqual(self.f(torch.tensor([s]), self.sched), _old_ratio(torch.tensor([s]), self.sched))

    def test_edges(self):
        self.assertEqual(self.f(torch.tensor([0.0]), self.sched), 0.0)
        self.assertEqual(self.f(torch.tensor([0.5]), None), 1.0)
        self.assertEqual(self.f(torch.tensor([0.5]), []), 1.0)
        self.assertEqual(self.f(torch.tensor([0.421875]), torch.tensor(self.sched)), 0.0)   # last step
        sig = torch.tensor(self.sched, requires_grad=True)
        self.assertEqual(self.f(torch.tensor([0.9]), sig), _old_ratio(torch.tensor([0.9]), sig.detach()))

    @unittest.skipUnless(getattr(torch.backends, "mps", None) and torch.backends.mps.is_available(), "needs MPS")
    def test_mps(self):
        sig = torch.tensor(self.sched, device="mps")
        self.assertEqual(self.f(sig[5:6], sig), _old_ratio(sig[5:6].cpu(), sig.cpu()))

    def test_no_device_float64_cast(self):
        """No float64 cast of a tensor that may sit on a device, anywhere in the package (tests aside): every
        torch.float64 is either `.cpu().to(torch.float64)` or builds a new CPU tensor from a plain list."""
        bad = []
        for d, _, fs in os.walk(ROOT):
            if any(p in d for p in (os.sep + "tests", os.sep + ".git")):
                continue
            for fn in fs:
                if fn.endswith(".py"):
                    for i, line in enumerate(open(os.path.join(d, fn), encoding="utf-8", errors="replace"), 1):
                        code = line.split("#", 1)[0]
                        if "torch.float64" in code and ".cpu().to(torch.float64)" not in code \
                                and "torch.tensor(sigmas, dtype=torch.float64)" not in code:
                            bad.append(f"{fn}:{i}")
        self.assertEqual(bad, [])


class CacheFingerprint(unittest.TestCase):
    def test_tensor_bytes_same_as_before(self):
        flat = torch.linspace(-3, 7, 1000).to(torch.bfloat16)
        idx = torch.linspace(0, 999, steps=64).round().long()
        old = flat[idx].to("cpu", torch.float64).numpy().tobytes()
        new = flat[idx].cpu().to(torch.float64).numpy().tobytes()
        self.assertEqual(hashlib.sha256(old).hexdigest(), hashlib.sha256(new).hexdigest())
        src = open(os.path.join(ROOT, "h3md_cache.py"), encoding="utf-8").read()
        self.assertIn("flat[idx].cpu().to(torch.float64).numpy().tobytes()", src)


if __name__ == "__main__":
    unittest.main()
