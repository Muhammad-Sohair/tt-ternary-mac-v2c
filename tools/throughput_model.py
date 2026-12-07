# SPDX-License-Identifier: Apache-2.0
"""Throughput model for the ternary MAC chips (v1 / A / B / C and variants), calibrated on simulation.

Time is counted in project clocks (50 MHz). Every SCK the protocol needs is counted from the command
formats (W25Q128JV 6Bh/EBh, APS6404L EBh/38h, v2c_01); only the gaps between select windows (CS
setup/hold, sample delay, state-machine turnarounds) are fitted, per RAM visit and per row group, to the
RTL measurements of test_trilm (x_busy, the clocks the RAM path is busy). The fit's error is reported.

Per row group of R rows, C's flow (docs/info.md): CLEAR, ARUN(addr, n), wait until ASTAT BUSY = 0,
READ_ACC. Chip busy time for a group with n chunks, m chunks per RAM visit, V = ceil(n/m) visits:
    busy = s * (V * (H_ram + H_flash) + n * (2*NB + 2*5)) + V * (a*s + b) + c
s = clk per SCK (2, 4, 8 for FCFG /2, /4, /8); H_ram = RAM read header SCK (20 SPI-mode EBh, 14 QPI);
H_flash = flash re-open SCK (40 for 6Bh: 8 cmd + 24 addr + 8 dummy; other commands as parameters);
NB = weight bytes per chunk = R*COLS/5 = R; 5 activation bytes per chunk. a, b, c: fitted.

Host time per group = SPI bytes * 16 * HALF clk (+ framing) for CLEAR (1), ARUN (6), one ASTAT poll (2),
READ_ACC (1 + 2R): an ideal host that polls once, when the chip is done. Per matrix: FSTART (3 B and the
first chunk fetch). Per distinct input vector: AWRITE (4 + K bytes), bounded by the slower of the host
SPI and the RAM write. Float work on the host (norms, attention, SiLU, LM head) is NOT included.

A's flow (LOAD_FC): per group the host sends 1 + K' bytes (K' = 5n); the chip fetches each chunk while
the next 5 bytes arrive, so a group takes max(SPI time, chip fetch time) + CLEAR + READ.

  python tools/throughput_model.py --calibrate ../runs/p2b ../runs/p2b_fix [--json out.json]
"""
import argparse
import glob
import json
import math
from pathlib import Path

F_CLK = 50e6
COLS = 5
# TriLM-99M (config.json at revision 61cd2c76: hidden 512, intermediate 1280, 16 layers, untied)
HIDDEN, INTER, LAYERS = 512, 1280, 16
# (name, N, K, input-vector id within a layer): q, k, v share the attention-norm input; gate, up share
# the MLP-norm input; o and down have their own inputs
MATRICES = [("q", HIDDEN, HIDDEN, "attn_in"), ("k", HIDDEN, HIDDEN, "attn_in"), ("v", HIDDEN, HIDDEN, "attn_in"),
            ("o", HIDDEN, HIDDEN, "o_in"), ("gate", INTER, HIDDEN, "mlp_in"), ("up", INTER, HIDDEN, "mlp_in"),
            ("down", HIDDEN, INTER, "down_in")]


def xfer_clk(nbytes, half):
    """test.xfer: CS low half, 16*half per byte, half before and after CS high (2 halves)."""
    return half * (3 + 16 * nbytes)


def workload(rows):
    """Per token: list of (N, K, vector id, layer) and totals."""
    mats = [(n, k, f"{l}:{v}", l) for l in range(LAYERS) for (_, n, k, v) in MATRICES]
    groups = sum(math.ceil(n / rows) for n, k, _, _ in mats)
    chunks = sum(math.ceil(n / rows) * math.ceil(k / COLS) for n, k, _, _ in mats)
    macs = sum(n * k for n, k, _, _ in mats)
    return mats, dict(matrices=len(mats), groups=groups, chunks=chunks, macs=macs,
                      vectors=len({v for _, _, v, _ in mats}))


class Params:
    def __init__(self, rows=4, m=2, div=1, h_flash=40, h_ram=20, half=8, a=0.0, b=0.0, c=0.0,
                 ram_write_sck=16, awrite_gap=6, path="c"):
        self.rows, self.m, self.div, self.h_flash, self.h_ram = rows, m, div, h_flash, h_ram
        self.half, self.a, self.b, self.c = half, a, b, c
        self.ram_write_sck, self.awrite_gap, self.path = ram_write_sck, awrite_gap, path

    @property
    def s(self):
        return 2 << self.div


def busy_clk(p, n):
    """Chip busy clocks for one ARUN of n chunks (C path)."""
    V = math.ceil(n / p.m)
    sck = V * (p.h_ram + p.h_flash) + n * (2 * p.rows + 2 * COLS)
    return p.s * sck + V * (p.a * p.s + p.b) + p.c, sck


def group_clk_c(p, n):
    host = xfer_clk(1, p.half) + xfer_clk(6, p.half) + xfer_clk(2, p.half) + xfer_clk(1 + 2 * p.rows, p.half)
    busy, sck = busy_clk(p, n)
    return busy + host, busy, host, sck


def group_clk_a(p, n):
    """A's LOAD_FC: SPI-bound when 5 bytes of SPI outlast one chunk fetch (always at f_SPI <= f_clk/16)."""
    spi = xfer_clk(1 + COLS * n, p.half)
    fetch = n * (p.s * 2 * p.rows + p.a * p.s + p.b)          # per-chunk fetch incl. gaps (overlapped)
    host = xfer_clk(1, p.half) + xfer_clk(1 + 2 * p.rows, p.half)
    return max(spi, fetch) + host, max(spi, fetch), host, None


def group_clk_v1(p, n):
    """v1 (SPI only): per chunk LOAD_W (1 + R bytes) and LOAD_AC (1 + 5 bytes, computes after the 5th);
    host-SPI bound; plus CLEAR and READ_ACC per group."""
    per_chunk = xfer_clk(1 + p.rows, p.half) + xfer_clk(1 + COLS, p.half)
    host = xfer_clk(1, p.half) + xfer_clk(1 + 2 * p.rows, p.half)
    return n * per_chunk + host, n * per_chunk, host, None


def token_seconds(p):
    mats, w = workload(p.rows)
    t_busy = t_host = t_setup = 0
    seen = set()
    for n, k, vec, _ in mats:
        groups, chunks = math.ceil(n / p.rows), math.ceil(k / COLS)
        if p.path == "c":
            g, busy, host, _ = group_clk_c(p, chunks)
            if vec not in seen:                                   # AWRITE once per input vector
                seen.add(vec)
                spi = xfer_clk(4 + COLS * chunks, p.half)
                ram = COLS * chunks * (p.s * p.ram_write_sck + p.awrite_gap)
                t_setup += max(spi, ram)
        elif p.path == "v1":
            g, busy, host, _ = group_clk_v1(p, chunks)
        else:
            g, busy, host, _ = group_clk_a(p, chunks)
        t_busy += groups * busy
        t_host += groups * host
        if p.path != "v1":
            t_setup += xfer_clk(3, p.half) + p.s * (p.h_flash + 2 * p.rows) + 20   # FSTART + first chunk
    tot = t_busy + t_host + t_setup
    return dict(seconds=tot / F_CLK, chip_s=t_busy / F_CLK, host_s=t_host / F_CLK, setup_s=t_setup / F_CLK,
                **w)


def v2c02_estimate(m, f_sck):
    """notes/v2c_02 §4: SCK per chunk = 18 + 60/m, 2.4 M chunks, no host traffic."""
    return (18 + 60 / m) * workload(4)[1]["chunks"] / f_sck


# ---------------- calibration ----------------
def load_runs(dirs):
    rows = []
    for d in dirs:
        for f in glob.glob(str(Path(d) / "*__trilm_result_*.json")):
            r = json.loads(Path(f).read_text())
            if r["path"] != "c" or r["gl"]:
                continue
            busy = [g["x_busy"] for g in r["per_group"]]
            if not any(busy):
                continue
            rows.append(dict(file=Path(f).name, div=r["div"], chunks=r["chunks"], groups=r["groups_run"],
                             busy=sum(busy) / len(busy), busy_min=min(busy), busy_max=max(busy),
                             flash_sck=r["per_group"][0]["flash_sck"], ram_sck=r["per_group"][0]["ram_sck"]))
    return rows


def fit(rows, base):
    """Least squares for a, b, c in busy - s*SCK = V*(a*s + b) + c."""
    import numpy as np
    A, y = [], []
    for r in rows:
        p = Params(**{**base, "div": r["div"]})
        _, sck = busy_clk(p, r["chunks"])
        V = math.ceil(r["chunks"] / p.m)
        A.append([V * p.s, V, 1.0])
        y.append(r["busy"] - p.s * sck)
    sol, *_ = np.linalg.lstsq(np.array(A), np.array(y), rcond=None)
    return dict(a=float(sol[0]), b=float(sol[1]), c=float(sol[2]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--calibrate", nargs="+", required=True, help="run dirs with *__trilm_result_*.json")
    ap.add_argument("--json")
    a = ap.parse_args()
    rows = load_runs(a.calibrate)
    assert rows, "no RTL C-path results with x_busy found"
    g = fit(rows, {})
    out = dict(fit=g, points=[])
    for r in rows:
        p = Params(div=r["div"], **g)
        pred, sck = busy_clk(p, r["chunks"])
        out["points"].append(dict(r, sck_model=sck, busy_model=pred, err_pct=100 * (pred - r["busy"]) / r["busy"]))
    out["max_abs_err_pct"] = max(abs(q["err_pct"]) for q in out["points"])
    out["workload"] = workload(4)[1]
    tab = []
    for path, rows_, m, div, half in (("a", 4, 2, 1, 8), ("a", 8, 2, 1, 8), ("c", 4, 2, 0, 8), ("c", 4, 2, 1, 8),
                                      ("c", 4, 2, 2, 8)):
        p = Params(rows=rows_, m=m, div=div, half=half, path=path, **g)
        t = token_seconds(p)
        tab.append(dict(path=path, rows=rows_, m=m, div=div, f_sck_mhz=50 / p.s, **t))
    out["tokens"] = tab
    out["v2c02"] = {f"m{m}_{f / 1e6:g}MHz": v2c02_estimate(m, f) for m in (1, 2, 4, 7) for f in (25e6, 12.5e6)}
    s = json.dumps(out, indent=1)
    print(s)
    if a.json:
        Path(a.json).write_text(s)


if __name__ == "__main__":
    main()
