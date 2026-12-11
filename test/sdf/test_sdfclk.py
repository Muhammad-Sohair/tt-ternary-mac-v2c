"""Clock insertion delay to every flop CLK pin in the SDF sim (compare with STA clock latency)."""
import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer
from cocotb.utils import get_sim_time

WARMUP = int(os.environ.get("SDFCLK_WARMUP", "0"))

@cocotb.test()
async def sdf_clk(dut):
    dut.ena.value = 1; dut.ui_in.value = 0; dut.uio_in.value = 0; dut.rst_n.value = 0; dut.clk.value = 0
    await Timer(100, "ns")
    # Reset warm-up for clock-gated netlists (owner, 11 Dec): clock WARMUP cycles with rst_n low before the
    # measured edge, so the two-flop reset synchroniser is loaded and every clock-gate enable (rst | ...) is 1
    # at that edge; otherwise the gated clocks go 0 -> X at a single edge from power-up. WARMUP =
    # max(4, sync depth + 2) = 4. Default 0: the single edge from power-up that produced the O4+O2 row.
    for _ in range(WARMUP):
        dut.clk.value = 1
        await Timer(10, "ns")
        dut.clk.value = 0
        await Timer(10, "ns")
    names = open("flops.txt", encoding="ascii").read().split()
    t = {}
    async def w(n):
        await RisingEdge(dut.user_project._id(n, extended=False).CLK); t[n] = get_sim_time("ps") - t0[0]
    t0 = [0]
    for n in names: cocotb.start_soon(w(n))
    await Timer(20, "ns"); t0[0] = get_sim_time("ps"); dut.clk.value = 1
    await Timer(10, "ns")
    v = sorted(t.values())
    for n in [x for x in ("_7265_", "_6763_", "_7240_", "_7160_") if x in t]: dut._log.info(f"{n} rise insertion {t[n]/1000:.3f} ns")
    dut._log.info(f"flops {len(v)}/{len(names)}: insertion min {v[0]/1000:.3f} max {v[-1]/1000:.3f} skew {(v[-1]-v[0])/1000:.3f} ns")
