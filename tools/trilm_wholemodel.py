# SPDX-License-Identifier: Apache-2.0
"""Whole-model check: TriLM-99M with every ternary projection computed the way TMAC2C computes it.

Each of the 112 ternary linears (q, k, v, o, gate, up, down in 16 layers) is replaced by:
  x_i8 = clip(round(x / s_x), -127, 127), s_x = max|x| / 127 per token   (QUANTIZATION_CONTRACT.md)
  acc  = T x_i8   (T = W / s_w in {-1,0,1}; exact integers; 24-bit, |acc| <= 128*K never saturates here)
  out  = sat16(acc >>> shift)                                             (the chip's READ_ACC)
  y    = out * 2^shift * s_w * s_x                                        (host dequantisation)
Embedding, norms, attention, SiLU and the LM head stay float32 (as on the FPGA host).

Bit-exactness to the chip's golden model: for a sample of real (tensor, token) pairs captured during
the run, tmac_model.matvec_c (the C flow: AWRITE, FSTART, CLEAR + ARUN per group) must give exactly the
same accumulators as the vectorised path; the script stops if one differs.

Shift: the contract's max-sized policy, req_shift = max(0, ceil(log2(max|acc| / 32767))) per tensor,
calibrated on a prefill pass over all prompts (PAPER_DATA §3.10 B3 recipe, prefill part).

Reported: next-token (top-1) agreement between the float model and this model, teacher-forced on the
float model's own greedy continuation (so one disagreement does not change later contexts), over every
position of every prompt; top-5 overlap; and the logit cosine similarity.

  python -u tools/trilm_wholemodel.py [--new-tokens 16] [--sample 24]      (ML venv)
"""
import argparse
import json
import math
import pathlib
import random
import sys

import numpy as np
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "test"))
from tmac_model import matvec_c  # noqa: E402

REPO = "SpectraSuite/TriLM_99M_Unpacked"
REVISION = "61cd2c766000fc544595d6570ad1990017d0cb43"
PROMPTS = [
    "The capital of France is Paris, and the capital of Germany is",
    "Water boils at a temperature of",
    "The first person to walk on the moon was",
    "In mathematics, a prime number is",
    "The largest ocean on Earth is the",
    "A transistor is a semiconductor device that",
    "The quick brown fox jumps over the",
    "Photosynthesis is the process by which plants",
    "The year after 1999 was",
    "To make a cup of tea, first",
    "The heart pumps blood through the",
    "An electric current is measured in",
    "The Great Wall of China was built to",
    "In the morning, the sun rises in the",
    "A computer program is a set of",
    "The chemical symbol for gold is",
    "Music is often described as",
    "The train left the station at",
    "Most birds are able to",
    "The theory of relativity was developed by",
]
OUT_HI = 32767


class ChipLinear(torch.nn.Module):
    def __init__(self, name, lin):
        super().__init__()
        W = lin.weight.detach().double()
        self.s_w = float(W.abs().max())
        T = W / self.s_w
        assert torch.equal(T, torch.round(T)) and set(torch.unique(T).tolist()) <= {-1.0, 0.0, 1.0}, name
        self.name, self.T, self.shift = name, T, 0
        self.calibrating, self.maxacc, self.taps = False, 0, None

    def forward(self, x):
        xf = x.detach().float().numpy()
        s_x = np.maximum(np.abs(xf).max(axis=-1, keepdims=True) / 127.0, 1e-8).astype(np.float32)
        xi = np.clip(np.round(xf / s_x), -127, 127)
        acc = torch.from_numpy(xi.astype(np.float64)) @ self.T.T      # exact: |acc| < 2^53
        acc = torch.round(acc).to(torch.int64)
        if self.calibrating:
            self.maxacc = max(self.maxacc, int(acc.abs().max()))
        if self.taps is not None:
            flat_x, flat_a = xi.reshape(-1, xi.shape[-1]), acc.reshape(-1, acc.shape[-1])
            for t in range(flat_x.shape[0]):
                self.taps.append((self.name, flat_x[t].astype(np.int64), flat_a[t].numpy()))
        out = torch.clamp(torch.div(acc, 2 ** self.shift, rounding_mode="floor"), -32768, 32767)
        y = out.double() * (2 ** self.shift) * self.s_w * torch.from_numpy(s_x.astype(np.float64))
        return y.to(x.dtype)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-tokens", type=int, default=16)
    ap.add_argument("--sample", type=int, default=24, help="(tensor, token) pairs checked with matvec_c")
    ap.add_argument("--out", default=str(ROOT.parent / "runs" / "trilm_wholemodel.json"))
    a = ap.parse_args()
    torch.manual_seed(0)
    tok = AutoTokenizer.from_pretrained(REPO, revision=REVISION)
    ref = AutoModelForCausalLM.from_pretrained(REPO, revision=REVISION, dtype=torch.float32,
                                               attn_implementation="eager").eval()
    chip = AutoModelForCausalLM.from_pretrained(REPO, revision=REVISION, dtype=torch.float32,
                                                attn_implementation="eager").eval()
    mods = []
    for name, mod in list(chip.named_modules()):
        if name.startswith("model.layers.") and isinstance(mod, torch.nn.Linear):
            parent = chip.get_submodule(name.rsplit(".", 1)[0])
            cl = ChipLinear(name, mod)
            setattr(parent, name.rsplit(".", 1)[1], cl)
            mods.append(cl)
    assert len(mods) == 112, len(mods)

    # ---- float greedy continuations (the teacher-forcing contexts) ----
    seqs = []
    with torch.no_grad():
        for p in PROMPTS:
            ids = tok(p, return_tensors="pt").input_ids
            for _ in range(a.new_tokens):
                nxt = ref(ids).logits[0, -1].argmax().view(1, 1)
                ids = torch.cat([ids, nxt], dim=1)
            seqs.append((p, ids))

    # ---- calibrate the max-sized shift per tensor (prefill pass over every full sequence) ----
    for m in mods:
        m.calibrating = True
    with torch.no_grad():
        for _, ids in seqs:
            chip(ids)
    for m in mods:
        m.calibrating = False
        m.shift = max(0, math.ceil(math.log2(m.maxacc / OUT_HI))) if m.maxacc > OUT_HI else 0
    shifts = {m.name: m.shift for m in mods}
    maxacc = {m.name: m.maxacc for m in mods}

    # ---- compare, teacher-forced ----
    rng = random.Random(1)
    tap_mods = rng.sample(mods, 8)
    for m in tap_mods:
        m.taps = []
    agree = total = 0
    top5 = []
    cos = []
    per_prompt = []
    with torch.no_grad():
        for p, ids in seqs:
            n0 = len(tok(p).input_ids)
            lr = ref(ids).logits[0].double()
            lc = chip(ids).logits[0].double()
            a_p = 0
            for pos in range(n0 - 1, ids.shape[1]):
                r, c = lr[pos], lc[pos]
                same = int(r.argmax() == c.argmax())
                agree += same
                a_p += same
                total += 1
                top5.append(len(set(r.topk(5).indices.tolist()) & set(c.topk(5).indices.tolist())) / 5)
                cos.append(float(torch.nn.functional.cosine_similarity(r, c, dim=0)))
            per_prompt.append(dict(prompt=p, positions=ids.shape[1] - n0 + 1, top1_agree=a_p))
            for m in tap_mods:
                if m.taps and len(m.taps) > 64:
                    m.taps = m.taps[-64:]

    # ---- bit-exactness of the vectorised path against the chip's golden model ----
    pool = [(m, t) for m in tap_mods for t in m.taps]
    checked = 0
    for m, (name, xi, acc) in rng.sample(pool, min(a.sample, len(pool))):
        T = m.T.to(torch.int64).tolist()
        got, _ = matvec_c(T, [int(v) for v in xi])
        flat = [v for g in got for v in g][: len(T)]
        assert flat == [int(v) for v in acc], f"matvec_c differs from the vectorised path on {name}"
        checked += 1

    res = dict(model=REPO, revision=REVISION, prompts=len(PROMPTS), new_tokens=a.new_tokens,
               positions=total, top1_agree=agree, top1_rate=agree / total, top5_overlap=float(np.mean(top5)),
               logit_cos_min=min(cos), logit_cos_mean=float(np.mean(cos)),
               shifts_nonzero={k: v for k, v in shifts.items() if v}, max_abs_acc=max(maxacc.values()),
               max_abs_acc_tensor=max(maxacc, key=maxacc.get), matvec_c_pairs_checked=checked,
               matvec_c_tensors=[m.name for m in tap_mods], per_prompt=per_prompt,
               versions=dict(torch=torch.__version__, numpy=np.__version__))
    pathlib.Path(a.out).write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "per_prompt"}, indent=1))


if __name__ == "__main__":
    main()
