# SPDX-License-Identifier: Apache-2.0
"""Real-workload test: a TriLM-99M ternary projection with real activations, through C's RAM path.

Data: test/data/trilm/ (tools/trilm_extract.py; derived from SpectraSuite/TriLM_99M_Unpacked,
Apache-2.0, see NOTICE). The weight matrix W (N x K, exactly {-1,0,+1} after dividing out the
per-tensor scale s_w) and the int8 activation vector x of one prompt token (per-token absmax,
QUANTIZATION_CONTRACT.md) are stored; the flash image is rebuilt here with pack_stream and the RAM
image with pack_acts, and both are checked against the SHA-256 recorded at extraction.

C's flow (docs/info.md): AINIT -> AWRITE x -> FSTART -> per row group: CLEAR, ARUN (address, chunk
count), poll ASTAT until BUSY = 0, READ_RAW and READ_ACC (check_c also reads STATUS, FSTAT, ASTAT and
compares every byte with the lockstep model TMAC2C).

Pass criteria:
- READ_RAW = the golden matvec_c result = the exact integer y = W x, for every output;
- READ_ACC = sat16(acc >>> shift) at the contract's shift (0 for every TriLM-99M tensor, PAPER_DATA
  §3.10 B2; the extractor recomputes it);
- no ILLEGAL, OVERRUN (flash or RAM), BLOCKED, ABORT, DIV, STREAM, NOINIT; SAT only where the model
  predicts it;
- the strict shared-bus model: never two selects low, every RAM /CE-low window < tCEM (8 us), and
  every datasheet rule of psram_model in strict mode;
- reported (sanity bound only): dequantised output out * 2^shift * s_w * s_x vs the float32 output
  of the same projection, max abs error and cosine similarity.

Measured on every clock (falling edge, pins only, so RTL and gate level are comparable): clocks with
the host's CS_n low, flash /CS low, RAM /CE low; SCK rising edges while each memory is selected;
flash 6Bh opens and RAM EBh reads. At RTL also the clocks with the RAM path busy (x_busy).

Environment: TRILM_TAG (default trilm99m_l8_q_proj), TRILM_TOKEN (default: the prompt's last token),
TRILM_GROUPS (default all; e.g. 8 for gate level). Results: trilm_result_<test>.json in the run dir.

  mingw32-make COCOTB_TEST_MODULES=test_trilm COCOTB_TEST_FILTER=test_trilm_projection_c
"""
import hashlib
import json
import math
import os
import pathlib
import time

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge
from cocotb.utils import get_sim_time

from psram_model import APS6404L_3SQR_SN
from test import (GL, HALF, OP_CLEAR, OP_FCFG, OP_FSTART, OP_LOAD_FC, OP_SHIFT, UO_MISO,
                  check_all, image_at, set_ui, start, uo_bit, wait_ready, xfer)
from test_c import PmodBus, ainit, astat, check_c, wait_ram_idle
from tmac_model import COLS, NBYTES, OP_ARUN, OP_AWRITE, ROWS, TMAC2C, matvec_c, pack_acts, pack_stream

_HERE = pathlib.Path(__file__).resolve().parent      # test/, or test/sdf/ when the SDF harness copies us
DATA = next((p for p in (_HERE / "data" / "trilm", _HERE.parent / "data" / "trilm") if p.exists()),
            _HERE / "data" / "trilm")
PAGE = 0x0001            # flash image at 0x000100, as the devkit's F2/R2
BASE = 0x000000          # activations at RAM address 0
F_CS, SCK, RA_CS = 0, 3, 6


# ---------------- data ----------------
def load(tag):
    meta = json.loads((DATA / f"{tag}.json").read_text())
    w3 = (DATA / meta["files"]["w3"]).read_bytes()
    acts = (DATA / meta["files"]["act_i8"]).read_bytes()
    assert hashlib.sha256(w3).hexdigest() == meta["sha256"]["w3"], "w3 file changed"
    assert hashlib.sha256(acts).hexdigest() == meta["sha256"]["act_i8"], "act file changed"
    n, k = meta["shape"]
    per_row = -(-k // COLS)
    W = []
    for r in range(n):
        row = []
        for b in w3[r * per_row:(r + 1) * per_row]:
            assert b < 243, "illegal base-3 byte in the stored matrix"
            for _ in range(COLS):
                row.append(b % 3 - 1)
                b //= 3
        W.append(row[:k])
    tok = int(os.environ.get("TRILM_TOKEN", meta["primary_token"]))
    x = [v - 256 if v > 127 else v for v in acts[tok * k:(tok + 1) * k]]
    return meta, W, x, tok


# ---------------- host SPI at a chosen rate (AWRITE at /8 needs f_SCK <= f_clk/24) ----------------
async def xfer_half(dut, tx, half):
    """test.xfer with the SCK phase length as a parameter (half clk per phase: f_SCK = f_clk/(2*half))."""
    rx = []
    set_ui(dut, csn=0)
    await ClockCycles(dut.clk, half, rising=False)
    for byte in tx:
        got = 0
        for i in range(7, -1, -1):
            set_ui(dut, mosi=(byte >> i) & 1)
            await ClockCycles(dut.clk, half, rising=False)
            got = (got << 1) | uo_bit(dut, UO_MISO)
            set_ui(dut, sck=1)
            await ClockCycles(dut.clk, half, rising=False)
            set_ui(dut, sck=0)
        rx.append(got)
    await ClockCycles(dut.clk, half, rising=False)
    set_ui(dut, csn=1, mosi=0)
    await ClockCycles(dut.clk, half, rising=False)
    return rx


# ---------------- pin-level meter ----------------
class Meter:
    KEYS = ("clk", "host_cs", "flash_cs", "ram_cs", "flash_sck", "ram_sck", "x_busy")

    def __init__(self, dut, bus):
        self.dut, self.bus = dut, bus
        self.c = dict.fromkeys(self.KEYS, 0)
        try:
            self.xb = dut.user_project.x_busy          # RTL only
            int(self.xb.value)
        except Exception:
            self.xb = None
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        d, c, psck = self.dut, self.c, 0
        while True:
            await FallingEdge(d.clk)
            c["clk"] += 1
            ui, vo = d.ui_in.value, d.uio_out.value
            if ui.is_resolvable and not (int(ui) >> 1) & 1:
                c["host_cs"] += 1
            if not vo.is_resolvable:
                continue
            o = int(vo)
            sck = (o >> SCK) & 1
            fsel, rsel = not (o >> F_CS) & 1, not (o >> RA_CS) & 1
            c["flash_cs"] += fsel
            c["ram_cs"] += rsel
            if sck and not psck:
                c["flash_sck"] += fsel
                c["ram_sck"] += rsel
            psck = sck
            if self.xb is not None and self.xb.value.is_resolvable:
                c["x_busy"] += int(self.xb.value)

    def snap(self):
        s = dict(self.c)
        s["flash_opens"] = len(self.bus.f_cmds)
        s["ram_reads"] = self.bus.ram.log.count(0xEB)
        s["ram_writes"] = self.bus.ram.log.count(0x38)
        return s

    @staticmethod
    def diff(a, b):
        return {k: b[k] - a[k] for k in a}


def dequant_metrics(meta, tok, acc16, shift):
    s_w, s_x = meta["s_w"], meta["s_x"][tok]
    yf = meta["y_float"][tok]
    yd = [v * (2 ** shift) * s_w * s_x for v in acc16]
    n = len(yd)
    yf = yf[:n]
    err = max(abs(a - b) for a, b in zip(yd, yf))
    dot = sum(a * b for a, b in zip(yd, yf))
    na, nb = math.sqrt(sum(a * a for a in yd)), math.sqrt(sum(b * b for b in yf))
    return dict(outputs=n, max_abs_err=err, max_abs_ref=max(abs(b) for b in yf),
                cosine=dot / (na * nb) if na and nb else float("nan"))


# ---------------- the flow ----------------
async def run_projection(dut, name, path="c", div=1, tag=None, ebh=None):
    t_wall = time.time()
    # O2 (opt/flash-ebh): TRILM_EBH=1 runs the same flow with FCFG bit 4 (every flash open is EBh)
    ebh = int(os.environ.get("TRILM_EBH", "0")) if ebh is None else int(ebh)
    if ebh:
        name += "_ebh"
    tag = tag or os.environ.get("TRILM_TAG", "trilm99m_l8_q_proj")
    meta, W, x, tok = load(tag)
    stream, groups, chunks = pack_stream(W)
    assert hashlib.sha256(bytes(stream)).hexdigest() == meta["sha256"]["flash_image"], "pack_stream differs"
    ram = pack_acts(x, chunks)
    if tok == meta["primary_token"]:
        assert hashlib.sha256(bytes(ram)).hexdigest() == meta["sha256"]["ram_image_primary"], "pack_acts differs"
    ng = os.environ.get("TRILM_GROUPS", "all")
    ng = groups if ng == "all" else min(int(ng), groups)
    shift = meta["req_shift"]
    # Flash layout rule: the stream is followed by one all-zero chunk (0x79 = sum(1 * 3^k), five 0
    # weights per row). After each compute the chip prefetches the next chunk, so after the LAST row
    # group it reads one chunk past the matrix; on erased flash that is 0xFF (illegal: loads zeros and
    # sets the sticky ILLEGAL flag, chip and model alike - seen in the first /2 run, v2c_07 §2.5).
    # opt/no-overfetch: ARUN no longer prefetches after its last chunk, so C's path runs with no
    # terminator (TRILM_NO_TERMINATOR=1); A's LOAD_FC path is unchanged and keeps it.
    no_term = os.environ.get("TRILM_NO_TERMINATOR") == "1" and path == "c"
    if no_term:
        name += "_noterm"
    image = list(stream) + ([] if no_term else [0x79] * NBYTES)

    # golden: matvec_c over the whole matrix, and plain integer arithmetic
    gold_groups, _ = matvec_c(W, x, flash_page=PAGE, act_base=BASE)
    gold = [v for g in gold_groups for v in g]
    y_int = [sum(w * a for w, a in zip(row, x)) for row in W]
    assert gold[:len(W)] == y_int, "golden model differs from integer arithmetic"

    await start(dut)
    bus = PmodBus(dut, image_at(PAGE, image))
    m = TMAC2C(flash=image_at(PAGE, image))
    meter = Meter(dut, bus)
    t0 = meter.snap()

    await xfer(dut, [OP_FCFG, (ebh << 4) | (1 << 2) | div])   # sample delay 2 clk (reset value), divider
    m.f_div, m.f_samp, m.f_ebh = div, 1, ebh
    await xfer(dut, [OP_SHIFT, shift])
    m.shift = shift
    setup = {}
    if path == "c":
        await ainit(dut, m)
        a0 = meter.snap()
        cmd = [OP_AWRITE, BASE >> 16 & 0xFF, BASE >> 8 & 0xFF, BASE & 0xFF] + ram
        if div == 2:                                     # docs/info.md: at /8, SPI SCK <= f_clk/24
            await xfer_half(dut, cmd, 12)
        else:
            await xfer(dut, cmd)
        m.awrite(BASE, ram)
        await wait_ram_idle(dut)
        setup["awrite"] = Meter.diff(a0, meter.snap())
        setup["awrite"]["bytes"] = len(ram)
    f0 = meter.snap()
    await xfer(dut, [OP_FSTART, PAGE >> 8, PAGE & 0xFF])
    m.fstart(PAGE)
    await wait_ready(dut)
    setup["fstart"] = Meter.diff(f0, meter.snap())

    raw_all, acc16_all, per_group = [], [], []
    dump_from = int(os.environ.get("TRILM_DUMP_GROUP", "-1"))   # power: VCD from this group on (tb POWER_VCD)
    window = None
    for g in range(ng):
        if g == dump_from and hasattr(dut, "dump_on"):
            dut.dump_on.value = 1
            window = dict(start_ns=get_sim_time("ns"), first_group=g)
        g0 = meter.snap()
        await xfer(dut, [OP_CLEAR])
        m.clear()
        if path == "c":
            await xfer(dut, [OP_ARUN, BASE >> 16 & 0xFF, BASE >> 8 & 0xFF, BASE & 0xFF, chunks >> 8, chunks & 0xFF])
            m.arun(BASE, chunks)
            await wait_ram_idle(dut, limit=4000000)
        else:
            xp = [v & 0xFF for v in x] + [0] * (chunks * COLS - len(x))
            await xfer(dut, [OP_LOAD_FC] + xp)
            m.load_fc(xp)
        await wait_ready(dut)
        g1 = meter.snap()
        await check_c(dut, m, f"{name} group {g}")       # READ_RAW, READ_ACC, STATUS, FSTAT, ASTAT vs model
        rec = Meter.diff(g0, g1)
        rec["readout"] = Meter.diff(g1, meter.snap())
        per_group.append(rec)
        raw_all += list(m.acc)
        acc16_all += list(m.read_acc16())
        # flags the contract run must not raise (the model already equals the chip byte for byte)
        assert not (m.illegal or m.f_overrun or m.overrun or m.blocked or m.aborted or m.err_div
                    or m.err_stream or m.noinit), f"{name} group {g}: error flag in model"
        assert not any(m.sat_flags), f"{name} group {g}: SAT set (model predicts none for |acc| <= {meta['max_abs_acc']})"
        if path == "c":
            assert m.astat() == 0x40, f"{name} group {g}: ASTAT 0x{m.astat():02x}"
        assert list(m.acc) == gold[g * ROWS:(g + 1) * ROWS], f"{name} group {g}: model vs matvec_c"
    n_out = min(ng * ROWS, len(W))
    assert raw_all[:n_out] == y_int[:n_out], f"{name}: READ_RAW differs from y = W x"
    want16 = [max(-32768, min(32767, v >> shift)) for v in y_int[:n_out]]
    assert acc16_all[:n_out] == want16, f"{name}: READ_ACC differs from sat16(acc >>> {shift})"
    assert bus.max_ram_cs_low < APS6404L_3SQR_SN.t_cem_max_ns, bus.max_ram_cs_low
    bus.check(name)
    cmd = 0xEB if ebh else 0x6B
    if no_term:
        assert bus.f_max_byte == (PAGE << 8) + len(stream) - 1, f"{name}: read up to 0x{bus.f_max_byte:06x}"
    assert all(c == cmd for c, _ in bus.f_cmds), f"{name}: flash commands {sorted({hex(c) for c, _ in bus.f_cmds})}"
    open_clocks = sorted({n for _, n in bus.f_open_clocks})
    assert open_clocks == [20 if ebh else 40], f"{name}: SCK rises to the first nibble {open_clocks}"
    dq = dequant_metrics(meta, tok, acc16_all[:n_out], shift)
    assert dq["cosine"] > 0.99, f"{name}: dequantised output far from the float reference: {dq}"

    tot = Meter.diff(t0, meter.snap())
    if window is not None:          # the VCD runs from window start to the end of the simulation
        gw = ng - window["first_group"]
        window.update(end_ns=get_sim_time("ns"), groups=gw,
                      macs_real=gw * ROWS * meta["shape"][1], chunk_computes=gw * chunks)
    res = dict(test=name, path=path, div=div, fsck_mhz=50 / (2 << div), tag=tag, tensor=meta["tensor"],
               shape=meta["shape"], token=tok, groups_run=ng, groups_total=groups, chunks=chunks,
               shift=shift, gl=GL, outputs_checked=n_out, max_abs_acc_seen=max(abs(v) for v in raw_all[:n_out]),
               dequant=dq, setup=setup, per_group=per_group, total=tot,
               max_ram_cs_low_ns=bus.max_ram_cs_low, sim_ns=get_sim_time("ns"), power_window=window,
               wall_s=round(time.time() - t_wall, 1), host_spi_half_clk=HALF,
               flash_cmd=f"{cmd:02X}h", flash_open_sck=open_clocks[0], terminator_chunk=not no_term,
               flash_max_byte_read=bus.f_max_byte, flash_stream_end=(PAGE << 8) + len(stream) - 1,
               flash_mode_bytes=sorted({f"{b:02X}" for b in bus.f_modes}),
               min_io_release_margin_ns=(None if bus.min_release_margin == float("inf") else bus.min_release_margin))
    pathlib.Path(f"trilm_result_{name}.json").write_text(json.dumps(res, indent=1))
    g = per_group[0]
    dut._log.info(f"{name}: {n_out} outputs exact; group 0: {g['clk']} clk, flash SCK {g['flash_sck']}, "
                  f"RAM SCK {g['ram_sck']}, opens {g['flash_opens']}, RAM reads {g['ram_reads']}; "
                  f"dequant cos {dq['cosine']:.6f} max err {dq['max_abs_err']:.4g}")
    return res


@cocotb.test()
async def test_trilm_projection_c(dut):
    """C's path (AINIT, AWRITE, FSTART, per group CLEAR + ARUN + reads) at FCFG /4, the reset default."""
    await run_projection(dut, "c_div4", "c", 1)


@cocotb.test()
async def test_trilm_projection_c_div2(dut):
    """The same at FCFG /2 (SCK 25 MHz)."""
    await run_projection(dut, "c_div2", "c", 0)


@cocotb.test()
async def test_trilm_projection_c_div8(dut):
    """The same at FCFG /8 (SCK 6.25 MHz), AWRITE data at SPI f_clk/24 (docs/info.md)."""
    await run_projection(dut, "c_div8", "c", 2)


@cocotb.test()
async def test_trilm_projection_a_loadfc(dut):
    """The same matrix and vector through A's LOAD_FC path (host sends x for every row group), /4."""
    await run_projection(dut, "a_div4", "a", 1)


@cocotb.test(skip=not (DATA / "trilm99m_l8_down_proj.json").exists())
async def test_trilm_down_proj_c(dut):
    """Stretch: a non-square MLP matrix (down_proj, 512 x 1280) through C's path at /4."""
    await run_projection(dut, "c_div4_down", "c", 1, tag="trilm99m_l8_down_proj")
