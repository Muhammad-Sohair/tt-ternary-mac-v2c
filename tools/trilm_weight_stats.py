# SPDX-License-Identifier: Apache-2.0
"""Track B item 4 (model only, for ranking): how compressible are TriLM-99M's ternary weights beyond the
chip's 5-trits-per-byte packing (1.6 bits/trit)?

Reads the cached checkpoint (SpectraSuite/TriLM_99M_Unpacked at the pinned revision, safetensors, no
download), takes the 112 linear weights of the 16 decoder layers (q, k, v, o, gate, up, down), checks each
is {-s, 0, +s} with one scale (as trilm_extract.py), and reports:
- trit probabilities and the order-0 entropy H (bits/trit), against 1.6 bits/trit;
- the entropy of the packed byte (5 trits) as the chip streams it (rows padded to a multiple of 5);
- all-zero packed bytes and all-zero chunks (R = 4 rows x 5 columns: one ARUN chunk), i.e. what a
  zero-skip could drop from the flash stream.

  ../venv-ml/Scripts/python tools/trilm_weight_stats.py > paper/data/trilm_weight_stats.json
"""
import json
import math
import pathlib
import sys

import numpy as np
from safetensors.numpy import load_file

ROOT = pathlib.Path(__file__).resolve().parent.parent
REVISION = "61cd2c766000fc544595d6570ad1990017d0cb43"
SNAP = (ROOT.parent / "hf_cache/hub/models--SpectraSuite--TriLM_99M_Unpacked/snapshots" / REVISION
        / "model.safetensors")
KINDS = ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")
R, COLS = 4, 5


def h(p):
    p = np.asarray(p, dtype=np.float64)
    p = p[p > 0]
    return float(-(p * np.log2(p)).sum())


def main():
    sd = load_file(str(SNAP))
    names = sorted(k for k in sd if k.endswith(".weight") and any(f".{x}." in k for x in KINDS))
    tot = np.zeros(3, dtype=np.int64)
    byte_hist = np.zeros(243, dtype=np.int64)
    zero_chunks = n_chunks = 0
    per = []
    for name in names:
        w = sd[name].astype(np.float32)
        s = float(np.abs(w).max())
        t = np.rint(w / s).astype(np.int8)
        if not np.array_equal(t.astype(np.float32) * s, w):
            raise SystemExit(f"{name}: not {{-s, 0, +s}}")
        n, k = t.shape
        c = np.array([(t == v).sum() for v in (-1, 0, 1)], dtype=np.int64)
        tot += c
        kp = math.ceil(k / COLS) * COLS
        tp = np.zeros((n, kp), dtype=np.int64)
        tp[:, :k] = t
        g = (tp + 1).reshape(n, kp // COLS, COLS)
        b = (g * (3 ** np.arange(COLS))).sum(axis=2)          # packed byte per (row, chunk)
        byte_hist += np.bincount(b.ravel(), minlength=243)
        zero_byte = 1 + 3 + 9 + 27 + 81                        # five zeros -> 121
        npad = math.ceil(n / R) * R
        bz = np.full((npad, b.shape[1]), zero_byte)
        bz[:n] = b
        zc = (bz.reshape(npad // R, R, -1) == zero_byte).all(axis=1)
        zero_chunks += int(zc.sum())
        n_chunks += zc.size
        per.append(dict(name=name, shape=[n, k], p=[round(float(x) / t.size, 5) for x in c],
                        H_bits_per_trit=round(h(c / t.size), 4)))
    p = tot / tot.sum()
    pb = byte_hist / byte_hist.sum()
    out = dict(
        source=f"SpectraSuite/TriLM_99M_Unpacked@{REVISION} (cached)", tensors=len(names),
        trits=int(tot.sum()), p_minus1_zero_plus1=[round(float(x), 5) for x in p],
        H_order0_bits_per_trit=round(h(p), 4), packing_bits_per_trit=1.6,
        H_packed_byte_bits=round(h(pb), 4), H_packed_byte_bits_per_trit=round(h(pb) / COLS, 4),
        all_zero_byte_fraction=round(float(byte_hist[121] / byte_hist.sum()), 5),
        all_zero_chunk_fraction_R4=round(zero_chunks / n_chunks, 6),
        H_range_over_tensors=[min(x["H_bits_per_trit"] for x in per), max(x["H_bits_per_trit"] for x in per)],
        best_case_flash_byte_saving_entropy_coded=round(1 - h(pb) / 8, 4),
        per_tensor=per)
    print(json.dumps(out, indent=1))
    print({k: v for k, v in out.items() if k != "per_tensor"}, file=sys.stderr)


if __name__ == "__main__":
    main()
