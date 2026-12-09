# SPDX-License-Identifier: Apache-2.0
"""Mutation batch for TMAC2C: A's flash mutants (re-pointed at C's files) plus mutants in the new
logic (byte-pointer pause/resume, the RAM sequencer, the arbiter and ARUN). Each mutant is applied,
C's RAM tests (test_c) and A's flash tests (test.py test_flash_*) are run, the file is restored.
Mutant 0 is the no-mutation control: it must SURVIVE (all tests pass), or the batch means nothing.

Run from test/ with the venv's Scripts first on PATH:  python mutate_c.py [indices...]
"""
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOP = "src/tt_um_msohair_tmac2c.v"
QF = "src/qspi_fetch.v"
PS = "src/psram_ctl.v"
CORE = "src/tmac_core.v"
SPI = "src/spi_slave.v"

M = [
    # ---- control ----
    ("CONTROL (no mutation)", QF, "localparam [7:0] CMD = 8'h6B;", "localparam [7:0] CMD = 8'h6B;"),
    # ---- A's flash mutants (v2 batch), on C's copy ----
    ("A: instruction 6Bh -> 6Ch", QF, "localparam [7:0] CMD = 8'h6B;", "localparam [7:0] CMD = 8'h6C;"),
    ("A: nibble order swapped", QF, "assign wbyte   = {hi_nib, in_q};", "assign wbyte   = {in_q, hi_nib};"),
    ("A: 7 dummy clocks instead of 8", QF, "bitn  <= ebh_q ? 6'd4 : 6'd8;", "bitn  <= ebh_q ? 6'd4 : 6'd7;"),
    ("A: sample point one clk early", QF, "wire       grab = evs[samp + 3'd1]", "wire       grab = evs[samp]"),
    ("A: compute does not wait for weights", TOP,
     "wire fc_fire  = fc_pend && f_ready && !bist_busy;", "wire fc_fire  = fc_pend && !bist_busy;"),
    ("A: OVERRUN never set", TOP,
     "if (s_a_we && fc_pend && !fc_fire) f_overrun <= 1'b1;", "if (1'b0) f_overrun <= 1'b1;"),
    ("A: IO0 not released for the dummy clocks", QF,
     "oe_q  <= 1'b0;               // IOs high-Z", "oe_q  <= 1'b1;               // IOs high-Z"),
    ("A: RAM B /CS driven low", TOP, "assign uio_out = {1'b1, r_csn,", "assign uio_out = {1'b0, r_csn,"),
    ("A: write address steps on every nibble", QF,
     "        if (hi_half) hi_nib <= in_q;\n        else waddr", "        if (hi_half) hi_nib <= in_q;\n        if (1'b1) waddr"),
    ("A: next chunk one nibble short", QF,
     "          nib_out <= 2 * CHUNK;\n          nib_in  <= 2 * CHUNK;\n          hi_half <= 1'b1;\n          hcnt    <= half;\n        end else if (pause)",
     "          nib_out <= 2 * CHUNK - 1;\n          nib_in  <= 2 * CHUNK;\n          hi_half <= 1'b1;\n          hcnt    <= half;\n        end else if (pause)"),
    # ---- C: byte pointer and pause/resume (decision R1) ----
    ("C: resume at the page start, not the byte", QF,
     "wire [31:0] cmd_word = {CMD, ptr};", "wire [31:0] cmd_word = {CMD, ptr[23:8], 8'h00};"),
    ("C: byte pointer never advances", QF, "else if (grab && !hi_half)  ptr <= ptr + 24'd1;", "else if (grab && !hi_half)  ptr <= ptr;"),
    ("C: pause ignored (flash stays selected)", QF, "        end else if (pause) begin", "        end else if (1'b0) begin"),
    # ---- C: RAM sequencer ----
    ("C: RAM read with 5 wait clocks", PS,
     "                oe_q  <= 4'b0000;          // release: the RAM drives after 6 wait clocks\n                cnt   <= 5'd6;",
     "                oe_q  <= 4'b0000;          // release: the RAM drives after 6 wait clocks\n                cnt   <= 5'd5;"),
    ("C: RAM read nibbles swapped", PS, "assign rd_byte = {hi_nib, in_q};", "assign rd_byte = {in_q, hi_nib};"),
    ("C: RAM write nibbles swapped", PS,
     "wire [3:0] data_nib = cnt[0] ? wdata[3:0] : wdata[7:4];", "wire [3:0] data_nib = cnt[0] ? wdata[7:4] : wdata[3:0];"),
    ("C: reset sends 99h without 66h", PS,
     "if (do_reset)      start_cmd(K_RST1);", "if (do_reset)      start_cmd(K_RST2);"),
    ("C: address on IO0 only (IO1..3 not enabled)", PS,
     "                state <= S_ADDR;\n                oe_q  <= 4'b1111;", "                state <= S_ADDR;\n                oe_q  <= 4'b0001;"),
    # ---- C: arbiter and ARUN ----
    ("C: RAM used without pausing the flash", TOP,
     "        X_ACQ: if (!f_busy && !f_open) x_state <= X_GO;", "        X_ACQ: if (!f_busy) x_state <= X_GO;"),
    ("C: second chunk's activations land in the wrong columns", TOP,
     "wire [3:0]     x_a_idx  = (r_rd_idx >= 4'd5) ? r_rd_idx - 4'd5 : r_rd_idx;",
     "wire [3:0]     x_a_idx  = (r_rd_idx >= 4'd5) ? r_rd_idx - 4'd4 : r_rd_idx;"),
    ("C: first chunk computed one byte early (before a[4] is written)", TOP,
     "x_cmp1 <= (x_state == X_BURST) && r_rd_we && (r_rd_idx == 4'd4) && !x_abort_now;",
     "x_cmp1 <= (x_state == X_BURST) && r_rd_we && (r_rd_idx == 4'd3) && !x_abort_now;"),
    ("C: single-chunk visit reads 10 bytes (overwrites a with the next chunk)", TOP,
     "else if (!f_open) begin x_two <= (ar_n != 16'd1); x_state <= X_RGO; end",
     "else if (!f_open) begin x_two <= 1'b1; x_state <= X_RGO; end"),
    ("C: next RAM visit 5 bytes on instead of 10", TOP,
     "wire [23:0]     m_next = m_ptr + (x_adv ? 24'd10 : 24'd1);", "wire [23:0]     m_next = m_ptr + (x_adv ? 24'd5 : 24'd1);"),
    ("C: no flash resume after a single-chunk visit", TOP,
     "X_NEXT:  x_state <= x_two ? X_WAITW : X_IDLE;", "X_NEXT:  x_state <= x_two ? X_WAITW : X_FIRE;"),
    ("C: clk/16 not refused", TOP, "wire        x_div_bad = (f_div == 2'd3);", "wire        x_div_bad = 1'b0;"),
    ("C: AWRITE before AINIT accepted", TOP,
     "            if (!x_init) x_noinit <= 1'b1;\n            else if (x_div_bad) x_err_div <= 1'b1;\n            else begin x_kind <= XK_WRITE;",
     "            if (1'b0) x_noinit <= 1'b1;\n            else if (x_div_bad) x_err_div <= 1'b1;\n            else begin x_kind <= XK_WRITE;"),
    ("C: opcodes not blocked during a RAM operation", TOP,
     "  wire op_blocked = x_busy && (", "  wire op_blocked = 1'b0 && ("),
    # ---- O4: the generated carry-save adder tree (src/tmac_dot_csa.v) ----
    ("O4: sign-extension constant off by one", "src/tmac_dot_csa.v",
     "assign dot = r0 + r1 + 11'd1408;", "assign dot = r0 + r1 + 11'd1407;"),
    ("O4: a full adder's carry-in dropped", "src/tmac_dot_csa.v",
     "tmac_fa u1 (.a(s0), .b(t1[0]), .ci(n[1]), .s(s1), .co(c1));", "tmac_fa u1 (.a(s0), .b(t1[0]), .ci(1'b0), .s(s1), .co(c1));"),
    ("O4: a sign bit not inverted", "src/tmac_dot_csa.v",
     "tmac_fa u17 (.a(~t0[7]), .b(~t1[7])", "tmac_fa u17 (.a(t0[7]), .b(~t1[7])"),
    # ---- O2: EBh re-open (opt/flash-ebh) ----
    ("O2: mode bits AAh (M5-4 = 10b: continuous read)", QF,
     "(bitn > 6'd2) ? q_addr : 4'hF;", "(bitn > 6'd2) ? q_addr : 4'hA;"),
    ("O2: 3 dummy clocks instead of 4", QF, "bitn  <= ebh_q ? 6'd4 : 6'd8;", "bitn  <= ebh_q ? 6'd3 : 6'd8;"),
    ("O2: IO1..IO3 never driven", QF, "oeq_q <= 1'b1;               // EBh", "oeq_q <= 1'b0;               // EBh"),
    ("O2: IO1..IO3 not released after the mode bits", QF,
     "              oeq_q <= 1'b0;\n              bitn  <= ebh_q", "              oeq_q <= 1'b1;\n              bitn  <= ebh_q"),
    ("O2: address nibbles 5 and 4 swapped", QF, "4'd8:    q_addr = ptr[23:20];", "4'd8:    q_addr = ptr[19:16];"),
    ("O2: FCFG bit 4 ignored", TOP, "f_ebh <= rx_byte[4];", "f_ebh <= 1'b0;"),
    ("O2: reset does not clear the EBh bit", TOP, "f_ebh <= 1'b0;   // 6Bh after reset", "f_ebh <= f_ebh;   // 6Bh after reset"),
    ("O2: flash IO1 enable not routed to the pad", TOP,
     "r_io_oe[1] | f_io_oe[1], f_io_oe[0]", "r_io_oe[1], f_io_oe[0]"),
    # ---- opt/cg-coarse: each clock-gate enable term is needed ----
    ("CG: dot pipeline clock without compute", CORE, ".en(rst | compute), .gclk(clk_dot)", ".en(rst), .gclk(clk_dot)"),
    ("CG: accumulator clock without compute_q", CORE, ".en(rst | acc_rst | compute_q)", ".en(rst | acc_rst)"),
    ("CG: accumulator clock without acc_rst", CORE, ".en(rst | acc_rst | compute_q)", ".en(rst | compute_q)"),
    ("CG: BIST clock without busy", TOP, ".en(rst | bist_busy | bist_go | bist_pin_go)", ".en(rst | bist_go | bist_pin_go)"),
    ("CG: SPI datapath clock without stop", SPI, ".en(rst | start | stop | sck_rise", ".en(rst | start | sck_rise"),
    ("CG: command-register clock without stop", TOP, ".en(rst | spi_stop | rx_valid)", ".en(rst | rx_valid)"),
    ("CG: command-register clock without rx_valid", TOP, ".en(rst | spi_stop | rx_valid)", ".en(rst | spi_stop)"),
    ("CG: SPI datapath clock without SCK fall", SPI, "sck_rise | sck_fall | rx_valid)", "sck_rise | rx_valid)"),
]

env = dict(os.environ, PWD=str(ROOT / "test").replace("\\", "/"))
# opt/cg-coarse: + test_cg (a mid-byte abort with CS_n raised late: the only case where the spi_slave gate's
# `stop` term matters; test.py's abort raises CS_n with the last SCK fall, which masks it)
RUNS = [("test_c", []), ("test", ["COCOTB_TEST_FILTER=test_flash_"]), ("test_cg", [])]
if os.environ.get("MUT_ONLY_C"):
    RUNS = [("test_c", [])]
only = sys.argv[1:]
TIMEOUT_S = int(os.environ.get("MUT_TIMEOUT_S", "1800"))   # per module run (unmutated: < 7 min)
for i, (name, f, old, new) in enumerate(M):
    if only and str(i) not in only:
        continue
    p = ROOT / f
    orig = p.read_text()
    assert orig.count(old) == 1, f"mutant {i} pattern not unique/found: {old!r}"
    p.write_text(orig.replace(old, new), newline="\n")
    try:
        caught = []
        for mod, extra in RUNS:
            # A mutant can hang a test (e.g. a BIST that never finishes). subprocess.run's timeout kills only
            # make; on Windows the simulator below it keeps the output pipes open and run() then waits for ever.
            # So: Popen, and on timeout kill the whole tree (taskkill /T) and count the hang as caught. The
            # unmutated design finishes every run here in minutes (TIMEOUT_S is far above that).
            pr = subprocess.Popen(["mingw32-make", f"COCOTB_TEST_MODULES={mod}"] + extra, cwd=ROOT / "test",
                                  env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            try:
                out, _ = pr.communicate(timeout=TIMEOUT_S)
            except subprocess.TimeoutExpired:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(pr.pid)], capture_output=True)
                try:
                    out, _ = pr.communicate(timeout=60)
                except subprocess.TimeoutExpired:
                    out = ""
                out = (out or "") + f"\nTIMEOUT after {TIMEOUT_S} s (process tree killed)"
            fails = re.findall(r"\*\* (\S+)\s+FAIL", out)
            if "FAIL=0" not in out:
                msg = re.findall(r"(TIMEOUT after .*|AssertionError: .*|PsramViolation: .*|Error: .*|error: .*)", out)
                caught.append((mod, fails[:3], (msg[0] if msg else "no result: " + out[-160:].replace("\n", " "))[:160]))
        status = "CAUGHT" if caught else "SURVIVED"
        print(f"[{i:2d}] {status}: {name}")
        for mod, fl, m in caught[:2]:
            print(f"      {mod} {fl}: {m}")
        sys.stdout.flush()
    finally:
        p.write_text(orig, newline="\n")
