# SPDX-License-Identifier: Apache-2.0
"""O5 (bigger m) and opt/no-overfetch: modelled seconds per token with the calibrated O1a model.

O5 constraint (owner, 8 Dec; v2c_02 sec. 3 tCEM table): at /8 (SCK 6.25 MHz) a RAM burst may carry at most
14 bytes, so m = 3 (15 B) and m = 4 (20 B) break tCEM there. Two answers are modelled:
  refuse : ARUN at /8 with m > 2 is refused (new ASTAT DIV case); /2 and /4 unchanged;
  split  : at /8 every visit reads its m chunks in bursts of at most 2 chunks (10 B), each with its own
           RAM header; the flash is still re-opened once per visit.
tCEM check from the measured anchor: a 10-byte burst at /8 holds /CE low 6,360 ns (test_c,
test_trilm c_div8), each further byte adds 2 SCK = 320 ns  [CALCULATED].

no-overfetch: ARUN no longer requests a chunk after its last compute. The first chunk of the next row
group is then fetched at the start of the next ARUN instead of during the host's readout: per group
+ (2 R) SCK, plus a flash re-open when the last visit held one chunk (the flash is then paused)
[CALCULATED]; fixed clocks for the extra request [ESTIMATE: b/2 of the fitted per-visit constant].

Extra RAM bursts (split) cost the header plus a /CE gap of one SCK plus b/2 clk each [ESTIMATE].

usage: python tools/o5_model.py [--fit paper/data/throughput_fit.json] > paper/data/o5_model.json
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import throughput_model as tm  # noqa: E402

COLS = tm.COLS
CE_ANCHOR_NS, CE_ANCHOR_B, F_CLK = 6360.0, 10, tm.F_CLK
TCEM_NS, MAX_B_DIV8 = 8000.0, 14


def ce_low_ns(nbytes, div):
    """/CE low for a burst of nbytes, scaled from the /8 anchor: (20 + 2 nbytes) SCK minus half an SCK."""
    s_ns = (2 << div) * 1e9 / F_CLK
    return CE_ANCHOR_NS / ((2 << 2) * 1e9 / F_CLK) / (20 + 2 * CE_ANCHOR_B) * (20 + 2 * nbytes) * s_ns


def busy_clk(p, n, burst_chunks=None, nopf=False):
    m = p.m
    bc = burst_chunks or m
    V = math.ceil(n / m)
    sizes = [m] * (n // m) + ([n % m] if n % m else [])
    bursts = sum(math.ceil(v / bc) for v in sizes)
    extra = bursts - V
    sck = V * p.h_flash + bursts * p.h_ram + n * (2 * p.rows + 2 * COLS)
    clk = p.s * sck + V * (p.a * p.s + p.b) + p.c + extra * (p.s + p.b / 2)
    if nopf:
        last_single = sizes[-1] == 1
        clk += p.s * (2 * p.rows + (p.h_flash if last_single else 0)) + p.b / 2
    return clk


def token_seconds(p, burst_chunks=None, nopf=False):
    mats, w = tm.workload(p.rows)
    t_busy = t_host = t_setup = 0
    seen = set()
    for n, k, vec, _ in mats:
        groups, chunks = math.ceil(n / p.rows), math.ceil(k / COLS)
        busy = busy_clk(p, chunks, burst_chunks, nopf)
        _, _, host, _ = tm.group_clk_c(p, chunks)
        if vec not in seen:
            seen.add(vec)
            spi = tm.xfer_clk(4 + COLS * chunks, p.half)
            ram = COLS * chunks * (p.s * p.ram_write_sck + p.awrite_gap)
            t_setup += max(spi, ram)
        t_busy += groups * busy
        t_host += groups * host
        t_setup += tm.xfer_clk(3, p.half) + p.s * (p.h_flash + 2 * p.rows) + 20
    tot = t_busy + t_host + t_setup
    return dict(seconds=tot / F_CLK, chip_s=t_busy / F_CLK, host_s=t_host / F_CLK)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fit", default=str(Path(__file__).resolve().parent.parent / "paper/data/throughput_fit.json"))
    a = ap.parse_args()
    f = json.loads(Path(a.fit).read_text())
    co = f["fit"]
    A, B, C = co["a"], co["b"], co["c"]
    rows = []
    for hf, tag in ((40, "6Bh"), (20, "EBh")):
        for m in (2, 3, 4):
            for div in (0, 1, 2):
                p = tm.Params(rows=4, m=m, div=div, h_flash=hf, a=A, b=B, c=C)
                nb = m * COLS
                ce = ce_low_ns(nb, div)
                legal = nb <= MAX_B_DIV8 if div == 2 else ce < TCEM_NS
                r = dict(flash=tag, m=m, div=div, fsck_mhz=50 / (2 << div), burst_bytes=nb, ce_low_ns=round(ce),
                         tcem_ok=legal)
                r["plain"] = token_seconds(p)
                if div == 2 and not legal:
                    r["refuse"] = None
                    r["split"] = token_seconds(p, burst_chunks=2)
                    r["split_ce_low_ns"] = round(ce_low_ns(10, div))
                r["nopf"] = token_seconds(p, nopf=True)
                rows.append(r)
    out = dict(fit=dict(a=A, b=B, c=C), anchor=dict(ce_low_ns=CE_ANCHOR_NS, bytes=CE_ANCHOR_B, div=2),
               tcem_ns=TCEM_NS, max_bytes_div8=MAX_B_DIV8, rows=rows)
    print(json.dumps(out, indent=1))
    hdr = f"{'cmd':4} {'m':>2} {'div':>4} {'B':>3} {'CE ns':>6} {'ok':>3} {'s/tok':>7} {'split':>7} {'nopf':>7}"
    print(hdr, file=sys.stderr)
    for r in rows:
        sp = f"{r['split']['seconds']:.3f}" if r.get("split") else "-"
        print(f"{r['flash']:4} {r['m']:>2} {'/' + str(2 << r['div']):>4} {r['burst_bytes']:>3} {r['ce_low_ns']:>6} "
              f"{'y' if r['tcem_ok'] else 'NO':>3} {r['plain']['seconds']:>7.3f} {sp:>7} {r['nopf']['seconds']:>7.3f}",
              file=sys.stderr)


if __name__ == "__main__":
    main()
