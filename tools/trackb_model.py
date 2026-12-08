# SPDX-License-Identifier: Apache-2.0
"""Track B: modelled seconds per token for each throughput item, on the baseline O4+O2 (opt/flash-ebh
10fe28e) model fitted to its own EBh RTL runs (paper/data/throughput_fit_o2.json: a, b, c; max error 0.25 %,
leave-one-out 0.88 %). Everything here is [CALCULATED] from that model plus the stated assumptions;
assumptions that are not measured are marked [ESTIMATE] in the output.

Per-ARUN busy clocks (as tools/throughput_model.py): s * SCK + V * (a s + b) + c, SCK per visit =
h_flash + h_ram + m (2R + 2*COLS). Host traffic per row group: CLEAR, ARUN (6 B), ASTAT poll (2 B), READ
(1 + 2R B) at SPI f_clk/16; activation writes once per input vector.
usage: python tools/trackb_model.py > paper/data/trackb_model.json
"""
import copy
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import throughput_model as tm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIT = json.loads((ROOT / "paper/data/throughput_fit_o2.json").read_text())["fit"]
COLS = tm.COLS


def token(rows=4, m=2, div=0, h_flash=20, h_ram=20, f_clk=50e6, w_sck_per_byte=2, host_scale=1.0,
          batch=1, buffer_on_chip=False, chunk_ovh=2.0, setup_hidden=False, buffer_k=512, flash_s=None, host_scale_out=None):
    """Seconds per token for the C path with the given changes."""
    p = tm.Params(rows=rows, m=m, div=div, h_flash=h_flash, h_ram=h_ram, **FIT)
    mats, w = tm.workload(rows)
    busy = host = setup = 0.0
    seen = set()
    for n, k, vec, _ in mats:
        groups, chunks = math.ceil(n / rows), math.ceil(k / COLS)
        fs = p.s if flash_s is None else flash_s      # flash SCK period in clk (split divider)
        on_chip = buffer_on_chip and k <= buffer_k
        if on_chip:
            # whole vector on chip: the flash streams without pauses; weights only on the bus
            sck = chunks * rows * w_sck_per_byte
            b = fs * sck + chunks * chunk_ovh + p.c
        else:
            V = math.ceil(chunks / m)
            fl = V * h_flash + chunks * rows * w_sck_per_byte
            rm = V * h_ram + chunks * batch * 2 * COLS
            sck = fl + rm
            b = fs * fl + p.s * rm + V * (p.a * p.s + p.b) + p.c
        hs_out = host_scale if host_scale_out is None else host_scale_out
        g_all = (tm.xfer_clk(1, p.half) + tm.xfer_clk(6, p.half) + tm.xfer_clk(2, p.half)
                 + batch * tm.xfer_clk(1 + 2 * rows, p.half))
        n_in, n_out = 1 + 6 + 1 + batch, 1 + batch * 2 * rows      # command bytes vs returned bytes
        g_host = g_all * (n_in * host_scale + n_out * hs_out) / (n_in + n_out)
        busy += groups * b / batch
        host += groups * g_host / batch
        if vec not in seen:
            seen.add(vec)
            spi = tm.xfer_clk(4 + COLS * chunks, p.half) * host_scale
            ram = 0 if on_chip else COLS * chunks * (p.s * p.ram_write_sck + p.awrite_gap)
            setup += 0 if setup_hidden else max(spi, ram)
        setup += (tm.xfer_clk(3, p.half) + p.s * (h_flash + 2 * rows) + 20) / batch
    tot = busy + host + setup
    return dict(seconds=tot / f_clk, chip_s=busy / f_clk, host_s=host / f_clk, setup_s=setup / f_clk)


def main():
    base = token()
    rows = []

    def add(item, label, r, note, est=False):
        rows.append(dict(item=item, label=label, seconds=round(r["seconds"], 3), chip_s=round(r["chip_s"], 3),
                         host_s=round(r["host_s"], 3), setup_s=round(r["setup_s"], 3),
                         gain_pct=round(100 * (1 - r["seconds"] / base["seconds"]), 1),
                         basis=("ESTIMATE" if est else "CALCULATED"), note=note))
    add(0, "baseline O4+O2, 50 MHz, SCK 25 MHz", base, "own RTL fit")
    for f in (60e6, 66e6):
        add(1, f"clock {f/1e6:.0f} MHz, SCK {f/2e6:.1f} MHz (2x2, no RTL)", token(f_clk=f),
            "all clocks scale; host SPI stays f_clk/16; sample point must fit the pad round trip", est=True)
    for m in (2, 3, 4, 7):
        add(5, f"R = 8 (3x2), m = {m}", token(rows=8, m=m), "fit extrapolated to R = 8 and m > 2", est=True)
    for m in (3, 4, 7):
        add(5, f"R = 4, m = {m} (needs 3x2 area)", token(m=m), "fit extrapolated to m > 2 (m = 3 RTL: model 3.8 % low)", est=True)
    # DTR: weights at one byte per SCK; EDh re-open from the DTR datasheet (sec. 8.2.x)
    for div in (0, 1):
        add(6, f"DTR weight reads (EDh), flash and RAM /{2 << div}", token(div=div, w_sck_per_byte=1, h_flash=DTR_OPEN),
            "PSRAM unchanged (SDR); /2 needs a 1-clk data window through the pads", est=True)
    add(6, "DTR weight reads (EDh) at /4, PSRAM /2 (split divider)", token(w_sck_per_byte=1, h_flash=DTR_OPEN, flash_s=4),
        "flash at /4 DTR = same byte rate as SDR /2; only the header changes", est=True)
    add(7, "whole vector on chip (K <= 512; down_proj via PSRAM)", token(buffer_on_chip=True),
        "flash streams without pauses; 2 clk per chunk overhead; K = 1280 does not fit 6x2 (area)", est=True)
    for b in (2, 4):
        add(8, f"batch B = {b} (prefill only)", token(batch=b),
            "weights and re-opens shared by B tokens; B accumulator sets", est=True)
    for sc in (0.25, 0.125):
        add(9, f"host port {1/sc:.0f}x faster (nibble strobe)", token(host_scale=sc), "host traffic scaled", est=True)
    add(9, "host input nibble port 8x, readback stays SPI", token(host_scale=0.125, host_scale_out=1.0),
        "no free uo pins: readback on MISO unless uo[7:4] are muxed behind a mode bit", est=True)
    add(10, "QPI PSRAM header (14 SCK)", token(h_ram=14), "after the cross-mode reset question is answered")
    add(10, "RAM B ping-pong: activation writes hidden", token(setup_hidden=True), "AWRITE overlapped", est=True)
    combos = [
        ("66 MHz + 8x host port", dict(f_clk=66e6, host_scale=0.125)),
        ("66 MHz + 8x host port + R = 8, m = 4 (3x2)", dict(f_clk=66e6, host_scale=0.125, rows=8, m=4)),
        ("66 MHz + 8x host port + on-chip vector (K <= 512)", dict(f_clk=66e6, host_scale=0.125, buffer_on_chip=True)),
        ("60 MHz + R = 8, m = 3 (3x2)", dict(f_clk=60e6, rows=8, m=3)),
        ("60 MHz + R = 8, m = 3 + input nibble port 8x (3x2)", dict(f_clk=60e6, rows=8, m=3, host_scale=0.125, host_scale_out=1.0)),
        ("60 MHz + R = 8, m = 3 + nibble port 8x both ways (3x2)", dict(f_clk=60e6, rows=8, m=3, host_scale=0.125)),
    ]
    for lab, kw in combos:
        add(16, lab, token(**kw), "combination", est=True)
    budget = [pad_budget(50e6), pad_budget(60e6), pad_budget(66e6), pad_budget(66e6, rt_max=24.0),
              pad_budget(50e6, ddr=True), pad_budget(50e6, ddr=True, step=0.5), pad_budget(50e6, div=1, ddr=True)]
    out = dict(baseline="O4+O2 (opt/flash-ebh 10fe28e), fit throughput_fit_o2.json", fit=FIT, rows=rows,
               pad_budget=budget)
    print(json.dumps(out, indent=1))
    for r in rows:
        print(f"{r['item']:>2}  {r['label']:<58} {r['seconds']:6.2f} s  {r['gain_pct']:+6.1f} %  "
              f"(chip {r['chip_s']:.2f}, host {r['host_s']:.2f})  [{r['basis']}]", file=sys.stderr)
    for b in budget:
        print(b, file=sys.stderr)


def pad_budget(f_clk, div=0, ddr=False, rt_max=20.0, tclqv=6.0, tclqx=1.5, t_su=0.8, step=1.0):
    """Read-timing budget through the TT mux and pads (notes/v2_02_flash_timing.md): data launched by the
    internal clock edge that drops SCK is valid at our input from rt_max + tCLQV and stays valid until the
    next launch edge + rt_min + tCLQX. The sample point is k * step clk after the launch edge
    (step 1: posedge only, as built; 0.5: also negedge). For each k: setup margin at rt_max, and the
    minimum round trip rt_min the hold side needs. [ESTIMATE]: rt_max = 20 ns is the TT GPIO page's
    worst measured round trip; rt_min is not known."""
    T = 1e9 / f_clk
    period = T * (2 << div) / (2 if ddr else 1)      # time between data launches (one SCK, or half for DTR)
    valid_from = rt_max + tclqv
    out = []
    k = step
    while k * T <= valid_from + period + 1e-9:
        t = k * T
        setup = t - valid_from - t_su
        need_rt_min = t - period - tclqx           # hold: t < period + rt_min + tclqx
        if setup >= 0:
            out.append(dict(k_clk=k, t_ns=round(t, 2), setup_margin_ns=round(setup, 2),
                            needs_rt_min_ns=round(max(need_rt_min, 0.0), 2)))
        k += step
    return dict(f_clk_MHz=f_clk / 1e6, sck_MHz=round(f_clk / (2 << div) / 1e6, 2), ddr=ddr,
                data_window_ns=round(period - (tclqv - tclqx), 2), sample_points=out)


DTR_OPEN = 20      # [ESTIMATE] EDh: 8 instr + 3 addr + mode/dummy (Table 4: 8; sec. 8.2.14 text: 4 dummy) ~ EBh


if __name__ == "__main__":
    main()
