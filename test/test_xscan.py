# SPDX-License-Identifier: Apache-2.0
"""Post-reset X scan (rule: run it after every RTL change, before calling anything verified).

Rebuilt on 8 Dec 2026 from the method recorded in notes/v2c_05 §1 (the original probe, test_xtrace.py,
lived only in a local workspace and was lost). It catches the reconvergent-synchronous-reset pattern:
synthesis can express a register's synchronous reset as D = Q & ~Q, which is 0 on silicon but leaves the
power-on X in gate-level simulation forever (v2c_05: a_ptr[0] in run 41888474394, qspi_fetch.ptr[2] in
run 41902595956).

Method: every input is driven to a defined value (ui_in = 0, uio_in = 0, ena = 1), rst_n is held low for
XSCAN_RESET_CYCLES clocks at the project clock (66 MHz), then released. On each of the first XSCAN_CYCLES clocks after the
release, 1 ns before the next rising edge, every named net of the design's top module is read; the test
fails if any bit is X or Z. With GATES=yes the top module is the flat netlist (cell instances are not
entered: their outputs are the netlist's nets). At RTL every module of the hierarchy is scanned.

Writes xscan_report.json next to results.xml: nets scanned, X count per cycle, the first cycle with an X
and the nets that were X then.

  mingw32-make GATES=yes COCOTB_TEST_MODULES=test_xscan     (netlist in gate_level_netlist.v)
"""
import hashlib
import json
import os
import pathlib

import cocotb
from cocotb.clock import Clock
from cocotb.handle import HierarchyObject, LogicArrayObject, LogicObject
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge, Timer

GL = os.environ.get("GATES") == "yes"
SCAN_CYCLES = int(os.environ.get("XSCAN_CYCLES", "16"))
RESET_CYCLES = int(os.environ.get("XSCAN_RESET_CYCLES", "10"))
CLK_PS = round(float(os.environ.get("TMAC_CLK_NS", "15.152")) * 1000)   # as test.CLK_NS (opt/clk66: 66 MHz)


def collect_nets(top):
    """All named nets below `top`. At gate level only the netlist module's own nets (no cell internals)."""
    nets, todo = [], [top]
    while todo:
        h = todo.pop()
        for child in h:
            if isinstance(child, (LogicObject, LogicArrayObject)):
                nets.append(child)
            elif isinstance(child, HierarchyObject) and not GL:
                todo.append(child)
    return nets


def x_bits(handle):
    s = str(handle.value)
    return sum(1 for c in s if c not in "01"), s


@cocotb.test()
async def test_post_reset_x_scan(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps", period_high=CLK_PS // 2).start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, RESET_CYCLES)

    nets = collect_nets(dut.user_project)
    dut._log.info(f"scanning {len(nets)} nets ({'netlist' if GL else 'RTL'}), "
                  f"{RESET_CYCLES} reset clocks, {SCAN_CYCLES} clocks after release")

    report = {"gl": GL, "nets": len(nets), "reset_cycles": RESET_CYCLES, "scan_cycles": SCAN_CYCLES,
              "x_per_cycle": {}, "first_x_cycle": None, "first_x_nets": []}
    if GL:
        nl = pathlib.Path("gate_level_netlist.v")
        if nl.exists():
            report["netlist_md5"] = hashlib.md5(nl.read_bytes()).hexdigest()

    dut.rst_n.value = 1
    for cycle in range(1, SCAN_CYCLES + 1):
        await RisingEdge(dut.clk)
        await Timer(CLK_PS - 1000, unit="ps")
        await ReadOnly()
        bad = []
        for h in nets:
            n, s = x_bits(h)
            if n:
                bad.append((h._path, s))
        report["x_per_cycle"][cycle] = len(bad)
        if bad and report["first_x_cycle"] is None:
            report["first_x_cycle"] = cycle
            report["first_x_nets"] = [f"{p} = {s}" for p, s in sorted(bad)[:200]]

    pathlib.Path("xscan_report.json").write_text(json.dumps(report, indent=1))
    if report["first_x_cycle"] is not None:
        for line in report["first_x_nets"][:20]:
            dut._log.error(f"X after reset (cycle {report['first_x_cycle']}): {line}")
    if GL:
        assert len(nets) > 1000, f"only {len(nets)} nets found: the scan did not see the netlist"
    assert report["first_x_cycle"] is None, (
        f"{report['x_per_cycle'][report['first_x_cycle']]} nets X/Z at cycle {report['first_x_cycle']} "
        f"after reset (xscan_report.json)")
