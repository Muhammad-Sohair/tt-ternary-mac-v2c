# SPDX-License-Identifier: Apache-2.0
"""opt/cg-coarse: the host SPI datapath's clock gate. Its `stop` term (the first clk with CS_n high) is the
only cycle that clears the bit counter after a transaction aborted mid-byte, unless an SCK edge lands in that
same cycle. test.py's abort test raises CS_n together with the last SCK fall, which masks a missing `stop`;
here the host aborts mid-byte, keeps SCK low with CS_n low for several clk, then raises CS_n, as a real
host abort can. The next transaction must be byte-aligned again.
Run: make COCOTB_TEST_MODULES=test_cg [GATES=yes]
"""
import cocotb
from cocotb.triggers import ClockCycles

from test import (HALF, OP_CMP_CLR, OP_LOAD_A, OP_LOAD_W, check_all, set_ui, start, xfer)
from tmac_model import COLS, ROWS, TMAC, pack_matrix


@cocotb.test()
async def test_cg_abort_mid_byte_late_cs(dut):
    await start(dut)
    m = TMAC()
    for nbits in (1, 4, 7):                              # abort after 1, 4 or 7 bits of a data byte
        set_ui(dut, csn=0)
        await ClockCycles(dut.clk, HALF, rising=False)
        for byte, n in ((OP_LOAD_A, 8), (0x5A, nbits)):
            for i in range(7, 7 - n, -1):
                set_ui(dut, mosi=(byte >> i) & 1)
                await ClockCycles(dut.clk, HALF, rising=False)
                set_ui(dut, sck=1)
                await ClockCycles(dut.clk, HALF, rising=False)
                set_ui(dut, sck=0)
        await ClockCycles(dut.clk, 4 * HALF, rising=False)   # SCK low, CS_n still low: no SCK edge near CS_n
        set_ui(dut, csn=1)
        await ClockCycles(dut.clk, 4 * HALF, rising=False)
        # the next transactions must be aligned: weights, then a compute, then every register
        W = [[(r + c + nbits) % 3 - 1 for c in range(COLS)] for r in range(ROWS)]
        await xfer(dut, [OP_LOAD_W] + pack_matrix(W))
        acts = [(17 * nbits + 5 * i) % 256 for i in range(COLS)]
        await xfer(dut, [OP_LOAD_A] + acts)
        await xfer(dut, [OP_CMP_CLR])
        for i, b in enumerate(pack_matrix(W)):
            m.write_wbyte(i, b)
        for i, b in enumerate(acts):
            m.write_act(i, b)
        m.compute(clear=True)
        await check_all(dut, m, f"after an abort at bit {nbits} with CS_n raised late")
