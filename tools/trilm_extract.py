# SPDX-License-Identifier: Apache-2.0
"""Extract one real TriLM-99M ternary projection and real activations for the chip's real-workload test.

Writes test/data/trilm/<tag>.w3, <tag>.act_i8, <tag>.json and NOTICE (derived from
SpectraSuite/TriLM_99M_Unpacked, Apache-2.0; see NOTICE).

What it does, and where each rule comes from:
- Model: SpectraSuite/TriLM_99M_Unpacked at a pinned revision, loaded in float32 (transformers).
- Weights: the checkpoint stores each ternary tensor as {-s, 0, +s} with ONE scale per tensor
  (QUANTIZATION_CONTRACT.md §C, measured on all 112 tensors). s_w = max|W|; W / s_w must be exactly
  {-1, 0, +1} or the script stops.
- Activations: a forward pre-hook captures the float input of the chosen projection for every token
  of a fixed prompt (the float model, no quantisation in earlier layers). Each token vector is
  quantised as the contract's hardware datapath does (per-token absmax, round half to even, clamp to
  +-127; zedboard-llm scripts/trilm_reference.py hw_matmul):
      s_x = max(max|x| / 127, 1e-8)   (float32);   x_i8 = clip(round(x / s_x), -127, 127)
- Requantisation shift: the contract's "max-sized" policy, req_shift = max(0, ceil(log2(max|acc| /
  32767))) per tensor (PAPER_DATA §3.10 B2/B3; every calibrated 99M shift is 0). Recomputed here from
  the captured tokens and recorded.
- Float reference: the projection module's own float32 output for the same token (y = W_fp32 x_fp32).

Storage format (no numpy needed by the cocotb test):
- <tag>.w3: the matrix row-major, each row cut into groups of 5 weights (last group zero-padded), each
  group one byte = sum((w_k + 1) * 3^k), lowest index first: the chip's own packing (docs/info.md).
- <tag>.act_i8: T x K int8 (two's complement), token t at offset t*K.
- <tag>.json: provenance, shapes, scales, the float reference outputs per token, SHA-256 of every
  file and of the flash image pack_stream(W) and RAM image pack_acts(x) that the test rebuilds.

  python -u tools/trilm_extract.py [--layer 8] [--kind q_proj] [--tokens all]   (ML venv: torch, transformers)
"""
import argparse
import hashlib
import json
import math
import pathlib
import platform
import sys

import numpy as np
import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "test"))
from tmac_model import COLS, pack_acts, pack_stream  # noqa: E402

REPO = "SpectraSuite/TriLM_99M_Unpacked"
REVISION = "61cd2c766000fc544595d6570ad1990017d0cb43"   # HF API sha on 8 Dec 2026 (lastModified 2024-07-09)
PROMPT = "The capital of France is Paris, and the capital of Germany is"   # as zedboard-llm trilm_reference.py
OUT_HI = 32767


def sha256(b):
    return hashlib.sha256(bytes(b)).hexdigest()


def pack_rows_w3(T):
    """N x K in {-1,0,1} -> row-major base-3 bytes, 5 weights per byte, rows padded to a multiple of 5."""
    n, k = T.shape
    kp = -(-k // COLS) * COLS
    P = np.ones((n, kp), dtype=np.int64)       # digit 1 = weight 0 (the padding)
    P[:, :k] = T + 1
    P = P.reshape(n, kp // COLS, COLS)
    return (P * (3 ** np.arange(COLS))).sum(axis=2).astype(np.uint8).reshape(-1).tobytes()


def quant_x(x):
    """Contract §B/C-2, exactly as trilm_reference.hw_matmul (float32)."""
    x = np.asarray(x, dtype=np.float32)
    s_x = np.maximum(np.abs(x).max(axis=-1, keepdims=True) / 127.0, 1e-8).astype(np.float32)
    xi = np.clip(np.round(x / s_x), -127, 127).astype(np.int32)
    return xi, s_x.reshape(-1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--layer", type=int, default=8)
    ap.add_argument("--kind", default="q_proj")
    ap.add_argument("--out", default=str(ROOT / "test" / "data" / "trilm"))
    a = ap.parse_args()
    torch.manual_seed(0)
    torch.use_deterministic_algorithms(True)

    tok = AutoTokenizer.from_pretrained(REPO, revision=REVISION)
    model = AutoModelForCausalLM.from_pretrained(REPO, revision=REVISION, dtype=torch.float32,
                                                 attn_implementation="eager")
    model.eval()
    cfg = model.config
    sub = "self_attn" if a.kind in ("q_proj", "k_proj", "v_proj", "o_proj") else "mlp"
    name = f"model.layers.{a.layer}.{sub}.{a.kind}.weight"
    mod = model.get_submodule(name[: -len(".weight")])

    # ---- every ternary linear: exactly three values, one scale per tensor (contract §C) ----
    n_tern, bad = 0, []
    for nm, p in model.named_parameters():
        if nm.startswith("model.layers.") and p.dim() == 2:
            n_tern += 1
            s = p.detach().abs().max()
            if not torch.equal(torch.round(p.detach() / s), p.detach() / s) or \
               not set(torch.unique(p.detach() / s).tolist()) <= {-1.0, 0.0, 1.0}:
                bad.append(nm)
    assert not bad, f"not exactly ternary: {bad[:5]}"

    W = mod.weight.detach().float()
    s_w = float(W.abs().max())
    T = (W / s_w).numpy()
    assert set(np.unique(T).tolist()) <= {-1.0, 0.0, 1.0}
    T = T.astype(np.int64)
    n, k = T.shape

    # ---- real activations: float input and float output of this projection, every prompt token ----
    cap = {}
    h1 = mod.register_forward_pre_hook(lambda m, inp: cap.__setitem__("x", inp[0].detach().clone()))
    h2 = mod.register_forward_hook(lambda m, inp, out: cap.__setitem__("y", out.detach().clone()))
    ids = tok(PROMPT, return_tensors="pt").input_ids
    with torch.no_grad():
        logits = model(ids).logits
    h1.remove(); h2.remove()
    X = cap["x"][0].numpy().astype(np.float32)          # [T, K]
    Y = cap["y"][0].numpy().astype(np.float32)          # [T, N]
    # the hook output is the module's own float32 product: check it equals W x
    assert np.allclose(Y, X @ W.numpy().T, rtol=1e-5, atol=1e-5)

    XI, SX = quant_x(X)
    ACC = XI @ T.T                                       # exact integers, [T, N]
    maxacc = int(np.abs(ACC).max())
    req_shift = max(0, math.ceil(math.log2(maxacc / OUT_HI))) if maxacc > OUT_HI else 0

    tag = f"trilm99m_l{a.layer}_{a.kind}"
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    w3 = pack_rows_w3(T)
    acts = XI.astype(np.int8).tobytes()
    (out / f"{tag}.w3").write_bytes(w3)
    (out / f"{tag}.act_i8").write_bytes(acts)

    stream, groups, chunks = pack_stream(T.tolist())
    ram0 = pack_acts(XI[-1].tolist(), chunks)
    meta = dict(
        model=REPO, revision=REVISION, license="apache-2.0 (model card, checked 2026-12-08)",
        tensor=name, layer=a.layer, kind=a.kind, shape=[n, k], n_ternary_tensors_checked=n_tern,
        zero_fraction=float((T == 0).mean()), s_w=s_w,
        prompt=PROMPT, token_ids=ids[0].tolist(), tokens=len(ids[0]), primary_token=len(ids[0]) - 1,
        s_x=[float(v) for v in SX], y_float=[[float(v) for v in row] for row in Y],
        max_abs_acc=maxacc, req_shift=req_shift,
        shift_policy="max-sized per tensor: max(0, ceil(log2(max|acc|/32767))) (PAPER_DATA 3.10 B2/B3)",
        groups=groups, chunks=chunks,
        sha256=dict(w3=sha256(w3), act_i8=sha256(acts), flash_image=sha256(stream),
                    ram_image_primary=sha256(ram0)),
        flash_bytes=len(stream),
        next_token_float=int(logits[0, -1].argmax()),
        versions=dict(python=platform.python_version(), torch=torch.__version__,
                      transformers=transformers.__version__, numpy=np.__version__),
        files={"w3": f"{tag}.w3", "act_i8": f"{tag}.act_i8"},
        formats={"w3": "row-major; per row ceil(K/5) bytes; byte = sum((w_j+1)*3^j), j = 0..4 lowest first",
                 "act_i8": "T x K int8, token t at offset t*K"},
    )
    (out / f"{tag}.json").write_text(json.dumps(meta, indent=1))
    print(f"{name}: {n}x{k}, s_w={s_w:.6g}, zeros {meta['zero_fraction']:.3f}, {len(ids[0])} tokens, "
          f"max|acc| {maxacc}, req_shift {req_shift}, flash {len(stream)} B ({groups} groups x {chunks} chunks), "
          f"ternary tensors checked {n_tern}")
    print(json.dumps(meta["sha256"], indent=1))


if __name__ == "__main__":
    main()
