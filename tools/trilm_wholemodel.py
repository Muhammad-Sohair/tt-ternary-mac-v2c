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

Two integer implementations are compared (owner, 8 Dec):
  chip     : a vectorised model of the chip's datapath: 24-bit saturating accumulators updated per
             5-column chunk in stream order, READ_ACC = sat16(acc >>> shift) (tmac_model semantics; the
             sampled pairs above tie it to matvec_c, and Phase 2 ties matvec_c to the RTL and netlist);
  contract : the contract's own integer reference, hw_matmul() of zedboard-llm scripts/trilm_reference.py
             (imported unchanged; float32 dequantisation as on the FPGA host).
For every ternary linear call the two integer outputs (READ_ACC values) are compared element by element.

Reported, teacher-forced on the float model's own greedy continuation (so one disagreement does not
change later contexts), over every position of every prompt: next-token (top-1) agreement, top-5 overlap
and logit cosine for chip vs float, contract vs float, and chip vs contract. With shift 0 on every tensor
and no saturated output, the only difference between the contract path and the float model is the
contract's int8 per-token activation quantisation.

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
from tmac_model import ACC_MAX, ACC_MIN, COLS, matvec_c  # noqa: E402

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


CMP = dict(calls=0, elements=0, out_mismatch=0, acc_mismatch=0, saturated_out=0, acc24_saturated=0,
           y_max_abs_diff=0.0)


def chip_acc(xi, Ti):
    """The chip's accumulation: per 5-column chunk, acc = sat24(acc + dot); xi [B, K], Ti [N, K] int64."""
    B, K = xi.shape
    C = -(-K // COLS)
    pad = C * COLS - K
    xr = np.pad(xi, ((0, 0), (0, pad))).reshape(B, C, COLS)
    tr = np.pad(Ti, ((0, 0), (0, pad))).reshape(Ti.shape[0], C, COLS)
    dots = np.einsum("bck,nck->bnc", xr, tr)
    acc = np.zeros((B, Ti.shape[0]), dtype=np.int64)
    hit = 0
    for c in range(C):
        v = acc + dots[:, :, c]
        hit += int(((v > ACC_MAX) | (v < ACC_MIN)).sum())
        acc = np.clip(v, ACC_MIN, ACC_MAX)
    return acc, hit


class ChipLinear(torch.nn.Module):
    REF = None                                   # the contract's trilm_reference module (hw_matmul)

    def __init__(self, name, lin, mode="chip"):
        super().__init__()
        W = lin.weight.detach().double()
        self.s_w = float(W.abs().max())
        T = W / self.s_w
        assert torch.equal(T, torch.round(T)) and set(torch.unique(T).tolist()) <= {-1.0, 0.0, 1.0}, name
        self.name, self.T, self.shift, self.mode = name, T, 0, mode
        self.Ti = T.to(torch.int64).numpy()
        self.calibrating, self.maxacc, self.taps, self.compare = False, 0, None, False

    def contract(self, xf):
        """The contract's integer reference on the same input: (y float32, READ_ACC-equivalent out, acc)."""
        R = ChipLinear.REF
        R.TAPMM, R.ACCKEY = {}, self.name
        y, _sat, acc = R.hw_matmul(xf, self.Ti.astype(np.int32), np.float32(self.s_w), self.shift)
        tap = R.TAPMM[self.name]
        R.TAPMM = R.ACCKEY = None
        return y, np.asarray(tap["out"]).reshape(acc.shape), np.asarray(acc)

    def forward(self, x):
        xf = x.detach().float().numpy()
        if self.mode == "contract":
            y, _, _ = self.contract(xf)
            return torch.from_numpy(np.ascontiguousarray(y)).to(x.dtype)
        s_x = np.maximum(np.abs(xf).max(axis=-1, keepdims=True) / 127.0, 1e-8).astype(np.float32)
        xi = np.clip(np.round(xf / s_x), -127, 127).astype(np.int64)
        flat_x = xi.reshape(-1, xi.shape[-1])
        acc_f, hit = chip_acc(flat_x, self.Ti)
        acc = torch.from_numpy(acc_f.reshape(*xi.shape[:-1], -1))
        if self.calibrating:
            self.maxacc = max(self.maxacc, int(acc.abs().max()))
        if self.taps is not None:
            for t in range(flat_x.shape[0]):
                self.taps.append((self.name, flat_x[t], acc_f[t]))
        q = torch.div(acc, 2 ** self.shift, rounding_mode="floor")
        out = torch.clamp(q, -32768, 32767)
        y = out.double() * (2 ** self.shift) * self.s_w * torch.from_numpy(s_x.astype(np.float64))
        if self.compare:
            y_r, out_r, acc_r = self.contract(xf)
            CMP["calls"] += 1
            CMP["elements"] += out.numel()
            CMP["out_mismatch"] += int((out.numpy() != out_r.astype(np.int64)).sum())
            CMP["acc_mismatch"] += int((acc.numpy() != acc_r.astype(np.int64)).sum())
            CMP["saturated_out"] += int((q != out).sum())
            CMP["acc24_saturated"] += hit
            CMP["y_max_abs_diff"] = max(CMP["y_max_abs_diff"], float(np.abs(y.numpy() - y_r).max()))
        return y.to(x.dtype)


def load_contract_ref(path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("trilm_reference", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.QUANT and mod.OUT_BITS == 16
    return mod


def agreement(la, lb, n0, ids_len):
    """top-1 agree count, top-5 overlaps, cosines over positions n0-1 .. end."""
    agree, top5, cos = 0, [], []
    for pos in range(n0 - 1, ids_len):
        r, c = la[pos], lb[pos]
        agree += int(r.argmax() == c.argmax())
        top5.append(len(set(r.topk(5).indices.tolist()) & set(c.topk(5).indices.tolist())) / 5)
        cos.append(float(torch.nn.functional.cosine_similarity(r, c, dim=0)))
    return agree, top5, cos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-tokens", type=int, default=16)
    ap.add_argument("--sample", type=int, default=24, help="(tensor, token) pairs checked with matvec_c")
    ap.add_argument("--out", default=str(ROOT.parent / "runs" / "trilm_wholemodel.json"))
    ap.add_argument("--contract-ref", default=str(ROOT.parent / "zedboard-llm" / "scripts" / "trilm_reference.py"))
    a = ap.parse_args()
    torch.manual_seed(0)
    ChipLinear.REF = load_contract_ref(a.contract_ref)
    import hashlib
    ref_sha = hashlib.sha256(pathlib.Path(a.contract_ref).read_bytes()).hexdigest()
    tok = AutoTokenizer.from_pretrained(REPO, revision=REVISION)
    ref = AutoModelForCausalLM.from_pretrained(REPO, revision=REVISION, dtype=torch.float32,
                                               attn_implementation="eager").eval()
    chip = AutoModelForCausalLM.from_pretrained(REPO, revision=REVISION, dtype=torch.float32,
                                                attn_implementation="eager").eval()
    cref = AutoModelForCausalLM.from_pretrained(REPO, revision=REVISION, dtype=torch.float32,
                                                attn_implementation="eager").eval()

    def wrap(model, mode):
        out = []
        for name, mod in list(model.named_modules()):
            if name.startswith("model.layers.") and isinstance(mod, torch.nn.Linear):
                parent = model.get_submodule(name.rsplit(".", 1)[0])
                cl = ChipLinear(name, mod, mode)
                setattr(parent, name.rsplit(".", 1)[1], cl)
                out.append(cl)
        assert len(out) == 112, len(out)
        return out
    mods = wrap(chip, "chip")
    rmods = wrap(cref, "contract")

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
    for rm in rmods:
        rm.shift = shifts[rm.name]                   # same per-tensor shift policy for both paths

    # ---- compare, teacher-forced ----
    rng = random.Random(1)
    tap_mods = rng.sample(mods, 8)
    for m in tap_mods:
        m.taps = []
    for m in mods:
        m.compare = True
    agree = total = 0
    top5 = []
    cos = []
    per_prompt = []
    pairs = {k: dict(agree=0, top5=[], cos=[]) for k in ("contract_vs_float", "chip_vs_contract")}
    logit_max_abs_chip_vs_contract = 0.0
    with torch.no_grad():
        for p, ids in seqs:
            n0 = len(tok(p).input_ids)
            lr = ref(ids).logits[0].double()
            lc = chip(ids).logits[0].double()
            lk = cref(ids).logits[0].double()
            a_p, t5, cs = agreement(lr, lc, n0, ids.shape[1])
            agree += a_p
            total += ids.shape[1] - n0 + 1
            top5 += t5
            cos += cs
            for key, (x1, x2) in (("contract_vs_float", (lr, lk)), ("chip_vs_contract", (lk, lc))):
                g, t, c = agreement(x1, x2, n0, ids.shape[1])
                pairs[key]["agree"] += g
                pairs[key]["top5"] += t
                pairs[key]["cos"] += c
            logit_max_abs_chip_vs_contract = max(logit_max_abs_chip_vs_contract,
                                                 float((lc[n0 - 1:] - lk[n0 - 1:]).abs().max()))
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
               matvec_c_tensors=[m.name for m in tap_mods],
               chip_vs_float=dict(top1_agree=agree, positions=total, top1_rate=agree / total),
               contract_vs_float=dict(top1_agree=pairs["contract_vs_float"]["agree"], positions=total,
                                      top1_rate=pairs["contract_vs_float"]["agree"] / total,
                                      top5_overlap=float(np.mean(pairs["contract_vs_float"]["top5"])),
                                      logit_cos_min=min(pairs["contract_vs_float"]["cos"])),
               chip_vs_contract=dict(top1_agree=pairs["chip_vs_contract"]["agree"], positions=total,
                                     top1_rate=pairs["chip_vs_contract"]["agree"] / total,
                                     top5_overlap=float(np.mean(pairs["chip_vs_contract"]["top5"])),
                                     logit_cos_min=min(pairs["chip_vs_contract"]["cos"]),
                                     logit_max_abs_diff=logit_max_abs_chip_vs_contract),
               integer_compare=dict(CMP), shifts_all_zero=all(v == 0 for v in shifts.values()),
               contract_ref=dict(path="zedboard-llm/scripts/trilm_reference.py (hw_matmul)", sha256=ref_sha),
               per_prompt=per_prompt,
               versions=dict(torch=torch.__version__, numpy=np.__version__))
    pathlib.Path(a.out).write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "per_prompt"}, indent=1))


if __name__ == "__main__":
    main()
