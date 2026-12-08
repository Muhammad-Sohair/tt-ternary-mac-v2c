# SPDX-License-Identifier: Apache-2.0
"""cocotb tests for TMAC2C's RAM path (option C). Bit-exact against tmac_model.TMAC2C.

A's own suite (test.py, test_devkit.py) runs unchanged against TMAC2C as the regression; this file
adds the RAM path. The Pmod is modelled as one shared bus (PmodBus): A's W25Q128JV protocol checks
for the flash, the APS6404L-3SQR-SN engine (psram_model, datasheet timing, strict: every datasheet
rule is an assertion) for RAM A, and the bus rules from the schematic: at most one select low, the
chip never drives an IO line the RAM drives, RAM B never selected.

Run: mingw32-make COCOTB_TEST_MODULES=test_c   (RTL)   or with GATES=yes (gate level)
"""

import random

import cocotb
from cocotb.triggers import ClockCycles, RisingEdge, Timer
from cocotb.utils import get_sim_time

from psram_model import APS6404L_3SQR_SN, Psram, PsramTiming
from test import (GL, OP_CLEAR, OP_FCFG, OP_FSTART, OP_FSTOP, OP_LOAD_FC, OP_LOAD_W,
                  check_all, check_flash, fstat, image_at, rand_matrix, start, wait_ready, xfer)
from tmac_model import (COLS, FLASH_ERASED, OP_AINIT, OP_ARUN, OP_ASTAT, OP_AWRITE, TMAC2C,
                        pack_acts, pack_stream)

IO_BITS = (1, 2, 4, 5)                     # uio bit for IO0..IO3
F_CS, SCK, RA_CS, RB_CS = 0, 3, 6, 7
T_SHQZ_NS = 7.0                            # W25Q128JV(-DTR) sec. 9.6: output disable after /CS high, max


def _nib(v):
    return sum(((v >> b) & 1) << k for k, b in enumerate(IO_BITS))


class PmodBus:
    """Flash + RAM A + RAM B on the shared Pmod lines, driving dut.uio_in."""

    def __init__(self, dut, flash_image, ram_timing=APS6404L_3SQR_SN, t_valid=26.0, t_hold=2.0,
                 ram_dead=False, seed=1):
        self.dut, self.image = dut, dict(flash_image)
        self.t_valid, self.t_hold = t_valid, t_hold
        self.rng = random.Random(seed)
        self.ram = Psram(ram_timing, name="RAM A")
        self.ram_dead = ram_dead                   # RAM path broken on silicon: never drives
        self.errors, self.f_cmds = [], []
        self.f_nib, self.uio_in = 0xF, 0
        self.max_ram_cs_low = 0.0
        self.t_ram_fall = None
        self.f_sel, self.f_desel = False, None
        self.f_phase, self.f_cmd, self.f_n, self.f_rises = "idle", None, 0, 0
        self.f_modes, self.f_open_clocks = [], []          # EBh mode bytes; (cmd, SCK rises to nibble 0)
        self.f_drive_until = -1.0
        self.f_release_t, self.prev_io_oe = None, 0
        self.min_release_margin = float("inf")             # chip IO release -> flash's first launching fall
        self.f_max_byte = -1                               # highest flash byte address the chip read
        self.task = cocotb.start_soon(self._run())
        self.task_oe = cocotb.start_soon(self._watch_oe())

    def fail(self, msg):
        self.errors.append(msg)
        raise AssertionError(msg)                  # a bus rule is an assertion, not a warning

    # ---- what the Pmod drives on IO0..IO3 ----
    def _apply(self):
        v = self.uio_in
        vo = self.dut.uio_out.value
        if not vo.is_resolvable:
            return
        out = int(vo)
        if not (out >> F_CS) & 1:
            nib = self.f_nib
        elif not (out >> RA_CS) & 1 and not self.ram_dead:
            nib, oe = self.ram.outputs_at(get_sim_time("ns"))
            nib = nib if oe else 0xF
        else:
            nib = 0xF                              # no pull-downs: treat an idle bus as high
        for k, b in enumerate(IO_BITS):
            v = (v & ~(1 << b)) | (((nib >> k) & 1) << b)
        self.uio_in = v
        self.dut.uio_in.value = v

    async def _later(self, delay, fn):
        await Timer(delay, unit="ns", round_mode="round")   # SDF edges fall on fractional ps: round to the 1 ps step
        fn()

    def _flash_out(self, nib):
        self.f_nib = nib
        self._apply()

    async def _run(self):
        dut = self.dut
        prev = None
        vo0 = dut.uio_out.value
        if vo0.is_resolvable:
            # Start from the pins as they are now. Without this the first uio_out change only
            # initialised `prev`, so a flash /CS fall that was the bus's first event (LOAD_FC flow with
            # no RAM command before FSTART) was never seen and the flash never answered (found 8 Dec,
            # notes/v2c_07 sec. 2.5). Every earlier test issued a RAM command first, so none was affected.
            prev = ((int(vo0) >> F_CS) & 1, (int(vo0) >> SCK) & 1)
        while True:
            await dut.uio_out.value_change
            vo, ve = dut.uio_out.value, dut.uio_oe.value
            if not (vo.is_resolvable and ve.is_resolvable):
                continue
            out, oe = int(vo), int(ve)
            now = get_sim_time("ns")
            fcs, sck, racs, rbcs = (out >> F_CS) & 1, (out >> SCK) & 1, (out >> RA_CS) & 1, (out >> RB_CS) & 1
            if (oe & 0b11001001) != 0b11001001:
                self.fail(f"a select or SCK not driven (oe 0x{oe:02x})")
            if not rbcs:
                self.fail("RAM B selected (TMAC2C never uses it)")
            if not fcs and not racs:
                self.fail("flash and RAM A selected together (shared bus)")
            # ---- RAM A ----
            chip_io = _nib(out) & _nib(oe)
            self.ram.pins(now, racs, sck, chip_io)
            if not racs and not self.ram_dead:
                for when, _n, _o in self.ram.pending:
                    cocotb.start_soon(self._later(max(when - now, 0.001), self._apply))
            if racs == 0 and self.t_ram_fall is None:
                self.t_ram_fall = now
            if racs == 1 and self.t_ram_fall is not None:
                self.max_ram_cs_low = max(self.max_ram_cs_low, now - self.t_ram_fall)
                self.t_ram_fall = None
            # ---- flash: W25Q128JV(-DTR) 6Bh (A's protocol) and EBh (O2) ----
            if prev is None:
                prev = (fcs, sck)
                self._contention(now, out, oe)
                self._apply()
                continue
            pfcs, psck = prev
            prev = (fcs, sck)
            if pfcs != fcs:
                if sck:
                    self.fail("flash: SCK high on a /CS edge (not mode 0)")
                if fcs == 0:
                    self.f_sel = True
                    self.f_phase, self.nbits, self.sreg, self.f_rises = "cmd", 0, 0, 0
                    if self.f_desel is not None and now - self.f_desel < 10:
                        self.fail("flash: /CS high < 10 ns (tSHSL1)")
                else:
                    if self.f_phase in ("launch", "data"):
                        self.f_drive_until = now + T_SHQZ_NS        # output disable after /CS high
                    self.f_sel, self.f_desel, self.f_phase = False, now, "idle"
                self._contention(now, out, oe)
                self._apply()
                continue
            if not self.f_sel or psck == sck:
                self._contention(now, out, oe)
                self._apply()
                continue
            io_oe, ph = _nib(oe), self.f_phase
            if sck:                                                  # rising edge: the flash samples
                self.f_rises += 1
                if ph in ("cmd", "addr1"):
                    if not io_oe & 1:
                        self.fail(f"flash: IO0 not driven at {ph} bit {self.nbits}")
                    if io_oe & 0xE:
                        self.fail(f"chip drives IO1..IO3 during the single-line {ph} phase")
                    self.sreg = (self.sreg << 1) | ((out >> 1) & 1)
                    self.nbits += 1
                    if ph == "cmd" and self.nbits == 8:
                        self.f_cmd = self.sreg
                        if self.f_cmd == 0x6B:
                            self.f_phase, self.nbits, self.sreg = "addr1", 0, 0
                        elif self.f_cmd == 0xEB:
                            self.f_phase, self.nbits, self.sreg = "addrq", 0, 0
                        else:
                            self.fail(f"flash: unexpected instruction 0x{self.f_cmd:02x}")
                    elif ph == "addr1" and self.nbits == 24:
                        self._opened(self.sreg, dummies=8)
                elif ph in ("addrq", "mode"):
                    if io_oe != 0xF:
                        self.fail(f"flash: EBh {ph} clock {self.nbits}: IO oe 0x{io_oe:x}, all four must be driven")
                    self.sreg = (self.sreg << 4) | _nib(out)
                    self.nbits += 1
                    if ph == "addrq" and self.nbits == 6:
                        self.f_addr_q, self.f_phase, self.nbits, self.sreg = self.sreg, "mode", 0, 0
                    elif ph == "mode" and self.nbits == 2:
                        self.f_modes.append(self.sreg)
                        if self.sreg >> 4 != 0xF:
                            # DTR Rev C sec. 8.2.13: M5-4 = 10b enters continuous read; the chip must always send Fxh
                            self.fail(f"flash: EBh mode bits M7-0 = 0x{self.sreg:02x}, not Fxh")
                        self._opened(self.f_addr_q, dummies=4)
                elif ph == "dummy":
                    if self.f_cmd == 0x6B and io_oe & 0xE:
                        self.fail("chip drives IO1..IO3 during 6Bh dummy clocks")
                    self.nbits += 1
                    if self.nbits == self.f_dummies:
                        self.f_phase = "launch"                          # the next fall launches nibble 0
            elif ph in ("launch", "data"):                           # falling edge: the flash launches
                if io_oe:
                    # DTR Rev C sec. 8.2.13: the IOs must be high-Z before the fall of the first data-out clock
                    self.fail(f"flash: chip drives IO 0x{io_oe:x} at a data-launching SCK fall")
                if ph == "launch":
                    self.f_open_clocks.append((self.f_cmd, self.f_rises))
                    if self.f_release_t is not None:
                        margin = now - self.f_release_t
                        self.min_release_margin = min(self.min_release_margin, margin)
                    self.f_phase, self.f_n = "data", 0
                n = self.f_n
                self.f_n += 1
                byte = self.image.get(self.addr + n // 2, FLASH_ERASED)
                self.f_max_byte = max(self.f_max_byte, self.addr + n // 2)
                nib = (byte >> 4) if n % 2 == 0 else (byte & 0xF)
                garbage = self.rng.randrange(16)
                cocotb.start_soon(self._later(self.t_hold, lambda g=garbage: self._flash_out(g)))
                cocotb.start_soon(self._later(self.t_valid, lambda v=nib: self._flash_out(v)))
            self._contention(now, out, oe)
            self._apply()

    def _opened(self, addr, dummies):
        self.f_cmds.append((self.f_cmd, addr))
        if addr & 3:
            self.fail(f"flash: quad read at 0x{addr:06x}, not 4-byte aligned (DTR Rev C sec. 9.6 note 6)")
        self.addr = addr
        self.f_phase, self.nbits, self.f_dummies = "dummy", 0, dummies

    def _contention(self, now, out, oe):
        """Bus-contention rule (O2): the chip never drives an IO line that the flash or RAM A drives.
        The flash drives from the fall that launches its first nibble until tSHQZ after /CS rises; RAM A
        as its model says. Also records when the chip last released its IO drivers while the flash is
        selected (the EBh turnaround margin)."""
        io_oe = _nib(oe)
        if io_oe:
            if (self.f_sel and self.f_phase == "data") or now < self.f_drive_until:
                self.fail(f"bus fight: chip drives IO 0x{io_oe:x} while the flash drives")
            if not (out >> RA_CS) & 1 and not self.ram_dead:
                _, roe = self.ram.outputs_at(now + 1e-3)
                if roe & io_oe:
                    self.fail(f"bus fight: chip and RAM A both drive IO 0x{roe & io_oe:x}")
        if self.f_sel and self.prev_io_oe and not io_oe:
            self.f_release_t = now
        self.prev_io_oe = io_oe

    async def _watch_oe(self):
        """uio_oe can change without uio_out changing (gate level: separate edges): check those too."""
        dut = self.dut
        while True:
            await dut.uio_oe.value_change
            vo, ve = dut.uio_out.value, dut.uio_oe.value
            if vo.is_resolvable and ve.is_resolvable:
                self._contention(get_sim_time("ns"), int(vo), int(ve))

    def check(self, tag=""):
        assert not self.errors, f"{tag}: {self.errors[:3]}"
        assert not self.ram.errors, f"{tag}: {self.ram.errors[:3]}"


# ---------------- host helpers for the RAM opcodes ----------------
async def astat(dut):
    return (await xfer(dut, [OP_ASTAT], 1))[1]


async def wait_ram_idle(dut, limit=400000):
    for _ in range(limit // 2000):
        if not (await astat(dut)) & 0x80:
            return
        await ClockCycles(dut.clk, 2000)
    raise AssertionError("RAM operation never finished")


async def ainit(dut, m):
    await xfer(dut, [OP_AINIT])
    m.ainit()
    await wait_ram_idle(dut)


async def awrite(dut, m, base, data):
    """At clk/8 one RAM write (~140 clk) outlasts an SPI byte at the testbench's host rate (128 clk),
    as docs/info.md warns: there each byte goes in its own AWRITE so none is dropped (OVERRUN is
    tested separately)."""
    if m.f_div == 2:
        for i, b in enumerate(data):
            a = base + i
            await xfer(dut, [OP_AWRITE, a >> 16 & 0xFF, a >> 8 & 0xFF, a & 0xFF, b])
            await wait_ram_idle(dut)
    else:
        await xfer(dut, [OP_AWRITE, base >> 16 & 0xFF, base >> 8 & 0xFF, base & 0xFF] + list(data))
    m.awrite(base, data)
    await wait_ram_idle(dut)


async def arun(dut, m, base, n):
    await xfer(dut, [OP_ARUN, base >> 16 & 0xFF, base >> 8 & 0xFF, base & 0xFF, n >> 8, n & 0xFF])
    m.arun(base, n)
    await wait_ram_idle(dut, limit=2000000)


async def check_c(dut, m, tag=""):
    await check_flash(dut, m, tag)
    a = await astat(dut)
    assert a == m.astat(), f"{tag}: ASTAT 0x{a:02x} != model 0x{m.astat():02x}"


async def matvec_c_on_chip(dut, m, bus, W, x, page, base, tag):
    stream, groups, chunks = pack_stream(W)
    bus.image.update(image_at(page, stream))
    m.flash.update(image_at(page, stream))
    await awrite(dut, m, base, pack_acts(x, chunks))
    await xfer(dut, [OP_FSTART, page >> 8, page & 0xFF])
    m.fstart(page)
    await wait_ready(dut)
    ys = []
    for g in range(groups):
        await xfer(dut, [OP_CLEAR])
        m.clear()
        await arun(dut, m, base, chunks)
        await wait_ready(dut)
        await check_c(dut, m, f"{tag} group {g}")
        ys += m.acc
    for i, row in enumerate(W):
        assert ys[i] == sum(w * v for w, v in zip(row, x)), f"{tag}: model row {i}"
    # After ARUN the array's activation registers must hold exactly the last chunk (as after LOAD_FC):
    # with all-+1 weights loaded over SPI, a CMP adds sum(a) to every row; it must match the model.
    ones = [0xF2] * 4
    await xfer(dut, [OP_LOAD_W] + ones)
    for i, b in enumerate(ones):
        m.write_wbyte(i, b)
    await xfer(dut, [0x30])
    m.compute(clear=False)
    await check_c(dut, m, f"{tag} CMP after ARUN")
    bus.check(tag)
    return ys


# ---------------- tests ----------------
@cocotb.test()
async def test_c_reset_state(dut):
    """ASTAT is 0x00 after reset (TMAC2 answers 0xA3 with STATUS, bit 7 = 1); RAM selects high."""
    await start(dut)
    bus = PmodBus(dut, {})
    m = TMAC2C()
    await check_c(dut, m, "reset")
    out = int(dut.uio_out.value)
    assert (out >> RA_CS) & 1 and (out >> RB_CS) & 1
    assert int(dut.uio_oe.value) == 0b11001001
    bus.check("reset")


@cocotb.test()
async def test_c_ainit_power_up_reset(dut):
    """AINIT sends 66h then 99h; reads/writes before it are refused (NOINIT) and never reach the RAM."""
    await start(dut)
    bus = PmodBus(dut, {})
    m = TMAC2C()
    await xfer(dut, [OP_AWRITE, 0, 0, 0, 0x55])
    m.awrite(0, [0x55])
    await xfer(dut, [OP_ARUN, 0, 0, 0, 0, 1])
    m.arun(0, 1)
    await check_c(dut, m, "before AINIT")
    assert bus.ram.log == [], f"RAM saw {bus.ram.log} before AINIT"
    await ainit(dut, m)
    assert bus.ram.log == [0x66, 0x99] and bus.ram.reset_done
    await check_c(dut, m, "after AINIT")
    bus.check("ainit")


@cocotb.test()
async def test_c_awrite_storage(dut):
    """AWRITE stores bytes at a 24-bit address (incl. across a 1 KB RAM page), each as its own 38h."""
    await start(dut)
    bus = PmodBus(dut, {})
    m = TMAC2C()
    rng = random.Random(11)
    await ainit(dut, m)
    for base, n in ((0x000000, 7), (0x0003FC, 9), (0x7FFFF0, 16)):
        data = [rng.randrange(256) for _ in range(n)]
        await awrite(dut, m, base, data)
        for i, b in enumerate(data):
            assert bus.ram.mem.get(base + i) == b, f"RAM[0x{base + i:06x}]"
    await check_c(dut, m, "awrite")
    assert bus.max_ram_cs_low < APS6404L_3SQR_SN.t_cem_max_ns
    bus.check("awrite")


@cocotb.test()
async def test_c_arun_matvec_all_dividers(dut):
    """y = W x with weights from flash and x from RAM A, at SCK clk/2, /4, /8 (the RAM-mode range)."""
    await start(dut)
    bus = PmodBus(dut, {})
    m = TMAC2C()
    rng = random.Random(21)
    await ainit(dut, m)
    for div in (0, 1, 2):
        await xfer(dut, [OP_FCFG, (1 << 2) | div])
        m.f_div, m.f_samp = div, 1
        n, k = rng.choice(((4, 5), (7, 13), (9, 23)))
        W = rand_matrix(rng, n, k)
        x = [rng.randrange(-128, 128) for _ in range(k)]
        await matvec_c_on_chip(dut, m, bus, W, x, page=0x10 + div, base=rng.randrange(0, 1 << 20),
                               tag=f"div {div}")
    assert bus.max_ram_cs_low < APS6404L_3SQR_SN.t_cem_max_ns, bus.max_ram_cs_low
    bus.check("all dividers")


@cocotb.test()
async def test_c_resume_at_arbitrary_byte(dut):
    """The paused flash stream resumes at the exact next byte: odd chunk counts, a stream that crosses
    256-byte flash pages while paused/resumed, a nonzero start page, and host LOAD_FC continuing a
    stream that AWRITE and ARUN paused."""
    await start(dut)
    bus = PmodBus(dut, {})
    m = TMAC2C()
    rng = random.Random(31)
    await ainit(dut, m)
    # 1) long stream: 8 rows x 205 cols = 2 groups x 41 chunks x 4 bytes = 328 bytes (> 256)
    W = rand_matrix(rng, 8, 205)
    x = [rng.randrange(-128, 128) for _ in range(205)]
    await matvec_c_on_chip(dut, m, bus, W, x, page=0x0123, base=0x00ABC5, tag="long")
    # 2) interleave: LOAD_FC chunks from the host, then AWRITE (pauses the flash), then LOAD_FC again,
    #    then ARUN for the rest, then LOAD_FC: every resume must land on the next byte
    W = rand_matrix(rng, 4, 45)
    stream, _, chunks = pack_stream(W)
    bus.image.update(image_at(0x0200, stream)); m.flash.update(image_at(0x0200, stream))
    x = [rng.randrange(-128, 128) for _ in range(45)]
    xp = pack_acts(x, chunks)
    await xfer(dut, [OP_FSTART, 0x02, 0x00]); m.fstart(0x0200); await wait_ready(dut)
    await xfer(dut, [OP_CLEAR]); m.clear()
    await xfer(dut, [OP_LOAD_FC] + xp[0:10]); m.load_fc(xp[0:10]); await wait_ready(dut)
    await awrite(dut, m, 0x40, xp[10:45])                       # pauses the flash mid-stream
    await check_c(dut, m, "paused by AWRITE")
    await xfer(dut, [OP_LOAD_FC] + xp[10:15]); m.load_fc(xp[10:15]); await wait_ready(dut)
    await arun(dut, m, 0x45, 5)                                  # chunks 3..7 from RAM (odd count)
    await wait_ready(dut)
    await xfer(dut, [OP_LOAD_FC] + xp[40:45]); m.load_fc(xp[40:45]); await wait_ready(dut)
    await check_c(dut, m, "interleaved")
    assert m.acc == [sum(w * v for w, v in zip(row, x)) for row in W]
    # every flash command after the first is a resume at a non-page-aligned byte
    resumes = [a for c, a in bus.f_cmds if a & 0xFF]
    assert resumes, "no resume at a non-page-aligned address was exercised"
    bus.check("resume")


@cocotb.test()
async def test_c_errors_and_blocking(dut):
    """clk/16 refused (DIV); ARUN without a stream refused (STREAM); core-changing opcodes refused
    while a RAM operation runs (BLOCKED); FSTOP aborts ARUN (ABORT) and leaves the RAM deselected;
    AINIT clears the flags."""
    await start(dut)
    bus = PmodBus(dut, {})
    m = TMAC2C()
    await ainit(dut, m)
    await xfer(dut, [OP_ARUN, 0, 0, 0, 0, 3]); m.arun(0, 3)       # no FSTART yet
    await check_c(dut, m, "no stream")
    await xfer(dut, [OP_FCFG, (1 << 2) | 3]); m.f_div = 3
    await xfer(dut, [OP_AWRITE, 0, 0, 0, 1]); m.awrite(0, [1])
    await check_c(dut, m, "clk/16")
    await xfer(dut, [OP_FCFG, (1 << 2) | 2]); m.f_div = 2
    await ainit(dut, m)
    W = rand_matrix(random.Random(5), 4, 200)
    stream, _, chunks = pack_stream(W)
    bus.image.update(image_at(0x0300, stream)); m.flash.update(image_at(0x0300, stream))
    await awrite(dut, m, 0, pack_acts([1] * 200, chunks))
    await xfer(dut, [OP_FSTART, 0x03, 0x00]); m.fstart(0x0300); await wait_ready(dut)
    await xfer(dut, [OP_ARUN, 0, 0, 0, 0, chunks])               # long run at clk/8
    await ClockCycles(dut.clk, 200)
    assert (await astat(dut)) & 0x80, "ARUN finished too early for the blocking test"
    await xfer(dut, [OP_LOAD_W, 0x79, 0x79, 0x79, 0x79])         # refused
    a = await astat(dut)
    assert a & 0x01, f"BLOCKED not set: 0x{a:02x}"
    await xfer(dut, [OP_FSTOP])                                  # aborts the run
    await wait_ram_idle(dut)                                     # the RAM command in flight completes
    a = await astat(dut)
    assert not a & 0x80 and a & 0x02, f"ABORT not reported: 0x{a:02x}"
    assert (int(dut.uio_out.value) >> RA_CS) & 1, "RAM A still selected after abort"
    st, _ = await fstat(dut)
    assert st >> 7 == 0, "flash still open after FSTOP"
    await ainit(dut, m)
    assert (await astat(dut)) == 0x40
    bus.check("errors")


@cocotb.test()
async def test_c_awrite_overrun(dut):
    """At clk/8 a RAM write (16 SCK x 16 clk) is slower than the fastest host byte (128 clk): a byte
    that arrives while the RAM is busy is dropped and OVERRUN is set."""
    await start(dut)
    bus = PmodBus(dut, {})
    m = TMAC2C()
    await xfer(dut, [OP_FCFG, (1 << 2) | 2]); m.f_div = 2
    await ainit(dut, m)
    await xfer(dut, [OP_AWRITE, 0, 0, 0] + list(range(1, 9)))
    await wait_ram_idle(dut)
    a = await astat(dut)
    assert a & 0x08, f"OVERRUN not set: 0x{a:02x}"
    written = [bus.ram.mem.get(i) for i in range(8)]
    assert written[0] == 1 and any(v is None for v in written), written
    bus.check("overrun")


@cocotb.test()
async def test_c_slowest_ram_clock_meets_tcem(dut):
    """The longest RAM burst (10 bytes) at the slowest allowed SCK (clk/8) stays inside tCEM, with SCK
    never paused while /CE is low (both checked by the strict RAM model on every edge)."""
    await start(dut)
    bus = PmodBus(dut, {})
    m = TMAC2C()
    await xfer(dut, [OP_FCFG, (1 << 2) | 2]); m.f_div = 2
    await ainit(dut, m)
    rng = random.Random(41)
    W = rand_matrix(rng, 4, 20)
    x = [rng.randrange(-128, 128) for _ in range(20)]
    await matvec_c_on_chip(dut, m, bus, W, x, page=0x0400, base=0x1000, tag="clk/8")
    assert 0 < bus.max_ram_cs_low < APS6404L_3SQR_SN.t_cem_max_ns, bus.max_ram_cs_low
    dut._log.info(f"longest RAM /CE low at clk/8: {bus.max_ram_cs_low:.0f} ns (tCEM 8000 ns)")
    bus.check("tcem")


@cocotb.test()
async def test_c_dead_ram_chip_still_behaves_like_a(dut):
    """If the RAM path fails on silicon (RAM never drives), ARUN gives wrong numbers but terminates,
    and afterwards every A operation (flash LOAD_FC matvec, BIST, v1 SPI) is exactly as in TMAC2."""
    await start(dut)
    bus = PmodBus(dut, {}, ram_dead=True,
                  ram_timing=PsramTiming(**{**APS6404L_3SQR_SN.__dict__}))
    m = TMAC2C()
    await ainit(dut, m)
    rng = random.Random(51)
    W = rand_matrix(rng, 4, 10)
    stream, _, chunks = pack_stream(W)
    bus.image.update(image_at(0x0500, stream)); m.flash.update(image_at(0x0500, stream))
    await awrite(dut, m, 0, [3] * 10)
    await xfer(dut, [OP_FSTART, 0x05, 0x00]); m.fstart(0x0500); await wait_ready(dut)
    await xfer(dut, [OP_CLEAR]); m.clear()
    await xfer(dut, [OP_ARUN, 0, 0, 0, 0, chunks])
    await wait_ram_idle(dut, limit=2000000)
    # A's flow from here, against a fresh A-only model
    m2 = TMAC2C(flash=m.flash)
    m2.a_init = True
    x = [rng.randrange(-128, 128) for _ in range(10)]
    xp = pack_acts(x, chunks)
    await xfer(dut, [OP_FSTART, 0x05, 0x00]); m2.fstart(0x0500); await wait_ready(dut)
    await xfer(dut, [OP_CLEAR]); m2.clear()
    await xfer(dut, [OP_LOAD_FC] + xp); m2.load_fc(xp); await wait_ready(dut)
    await check_all(dut, m2, "A flow after dead RAM")
    assert m2.acc == [sum(w * v for w, v in zip(row, x)) for row in W]
    bus.check("dead ram")


@cocotb.test()
async def test_c_arbiter_waits_for_flash_cs_high(dut):
    """The arbiter must not start a RAM command until the flash /CS is high. Closest legal schedule:
    AWRITE pauses the flash, the 5th LOAD_FC byte computes and resumes it (a ~390-clk 6Bh re-open at
    clk/8), and AINIT arrives during that re-open: the arbiter must wait for the fetch to finish and
    the pause to take effect. In RTL runs a monitor also checks, on every clock, the invariant that
    makes mutant #19 (dropping the /CS-high wait) unobservable: in X_ACQ the flash is never held
    open with a `next` in the same cycle (proof in notes/v2c_05)."""
    await start(dut)
    bus = PmodBus(dut, {})
    m = TMAC2C()
    seen = {"busy_wait": False}

    async def watch():                                            # RTL only
        while True:
            await RisingEdge(dut.clk)
            try:
                up = dut.user_project
                acq = int(up.x_state.value) == 1
                f_busy, f_open = int(up.f_busy.value), int(up.f_open.value)
                nxt = int(up.fc_fire.value) | int(up.x_next.value)
            except Exception:
                return
            if acq and f_busy:
                seen["busy_wait"] = True
            assert not (acq and not f_busy and f_open and nxt), "X_ACQ with the flash held and next asserted"
    if not GL:
        cocotb.start_soon(watch())
    W = [[1, -1, 0, 1, 1], [0, 0, 1, 1, -1], [-1, -1, -1, 0, 1], [1, 1, 1, 1, 1]]
    stream, _, _ = pack_stream(W + W)
    bus.image.update(image_at(0x0600, stream)); m.flash.update(image_at(0x0600, stream))
    await xfer(dut, [OP_FCFG, (1 << 2) | 2]); m.f_div = 2           # clk/8: a re-open lasts ~390 clk
    await ainit(dut, m)
    await xfer(dut, [OP_FSTART, 0x06, 0x00]); m.fstart(0x0600); await wait_ready(dut)
    await awrite(dut, m, 0x10, [9])                                  # pauses the flash
    x = [3, -2, 7, 1, -5]
    await xfer(dut, [OP_CLEAR]); m.clear()
    await xfer(dut, [OP_LOAD_FC] + [v & 0xFF for v in x]); m.load_fc([v & 0xFF for v in x])
    await xfer(dut, [OP_AINIT]); m.ainit()                           # during the re-open
    await wait_ram_idle(dut)
    await wait_ready(dut)
    await check_c(dut, m, "AINIT during a flash re-open")
    assert m.acc == [sum(w * v for w, v in zip(row, x)) for row in W]
    if not GL:
        assert seen["busy_wait"], "AINIT did not arrive while the flash was busy: schedule not exercised"
    bus.check("arbiter waits for flash /CS")


# ---------------- O2: EBh (Fast Read Quad I/O) re-open, opt/flash-ebh ----------------
async def fcfg(dut, m, div, ebh, samp=1):
    await xfer(dut, [OP_FCFG, (ebh << 4) | (samp << 2) | div])
    m.f_div, m.f_samp, m.f_ebh = div, samp, ebh


def check_opens(bus, cmd, tag, first=0):
    """Every flash command from index `first` on used `cmd`, with the datasheet's SCK count to the first
    data nibble (EBh 20, 6Bh 40) and, for EBh, mode bits Fxh."""
    cmds = bus.f_cmds[first:]
    assert cmds, f"{tag}: no flash command"
    bad = [(hex(c), hex(a)) for c, a in cmds if c != cmd]
    assert not bad, f"{tag}: unexpected commands {bad[:3]}"
    want = 20 if cmd == 0xEB else 40
    clocks = {n for c, n in bus.f_open_clocks[first:]}
    assert clocks == {want}, f"{tag}: SCK rises to the first nibble {clocks}, want {want}"


@cocotb.test()
async def test_c_ebh_matvec_all_dividers(dut):
    """O2: with FCFG bit 4 every flash (re)open is EBh, 20 SCK to the first nibble instead of 40, and
    y = W x stays exact at clk/2, /4, /8. The bus model checks every edge: the chip drives IO0..IO3 for
    exactly the 6 address and 2 mode clocks (M7-0 = Fxh), releases them before the flash's first
    launching fall, and never drives while the flash or RAM A drives."""
    await start(dut)
    bus = PmodBus(dut, {})
    m = TMAC2C()
    rng = random.Random(61)
    await ainit(dut, m)
    margins = {}
    for div in (0, 1, 2):
        await fcfg(dut, m, div, 1)
        n, k = rng.choice(((4, 13), (7, 23), (9, 23)))
        W = rand_matrix(rng, n, k)
        x = [rng.randrange(-128, 128) for _ in range(k)]
        first = len(bus.f_cmds)
        bus.min_release_margin = float("inf")
        await matvec_c_on_chip(dut, m, bus, W, x, page=0x20 + div, base=rng.randrange(0, 1 << 20),
                               tag=f"EBh div {div}")
        check_opens(bus, 0xEB, f"EBh div {div}", first)
        assert len(bus.f_cmds) - first > 1, f"div {div}: no re-open exercised"
        margins[div] = bus.min_release_margin
        # the release comes 4 SCK periods (2 x 2^div clk each) before the launching fall
        assert margins[div] > 4 * 2 * 20 * (1 << div) - 20, f"div {div}: turnaround margin {margins[div]} ns"
    assert bus.f_modes and all(mb >> 4 == 0xF for mb in bus.f_modes)
    dut._log.info("EBh turnaround: chip IO release to the flash's first launching fall, min ns per divider "
                  + ", ".join(f"/{2 << d}: {v:.1f}" for d, v in margins.items()))
    assert bus.max_ram_cs_low < APS6404L_3SQR_SN.t_cem_max_ns, bus.max_ram_cs_low
    bus.check("EBh all dividers")


@cocotb.test()
async def test_c_ebh_resume_switch_and_reset(dut):
    """O2: EBh re-opens resume at the exact next byte (a stream crossing 256-byte pages; the interleaved
    LOAD_FC / AWRITE / ARUN / LOAD_FC schedule, i.e. A's path and C's path); switching FCFG between 6Bh
    and EBh while the stream is paused re-opens it with the new command at the same byte; FSTAT returns
    bit 4; reset clears it (6Bh)."""
    await start(dut)
    bus = PmodBus(dut, {})
    m = TMAC2C()
    rng = random.Random(71)
    await ainit(dut, m)
    await fcfg(dut, m, 1, 1)
    _, cfg = await fstat(dut)
    assert cfg == 0x15, f"FCFG readback 0x{cfg:02x}, want 0x15"
    W = rand_matrix(rng, 8, 205)                                     # 328 bytes: crosses a page
    x = [rng.randrange(-128, 128) for _ in range(205)]
    await matvec_c_on_chip(dut, m, bus, W, x, page=0x0133, base=0x00ABC5, tag="EBh long")
    check_opens(bus, 0xEB, "EBh long")
    # interleave with a command switch at each pause
    W = rand_matrix(rng, 4, 45)
    stream, _, chunks = pack_stream(W)
    bus.image.update(image_at(0x0210, stream)); m.flash.update(image_at(0x0210, stream))
    x = [rng.randrange(-128, 128) for _ in range(45)]
    xp = pack_acts(x, chunks)
    first = len(bus.f_cmds)
    await xfer(dut, [OP_FSTART, 0x02, 0x10]); m.fstart(0x0210); await wait_ready(dut)
    await xfer(dut, [OP_CLEAR]); m.clear()
    await xfer(dut, [OP_LOAD_FC] + xp[0:10]); m.load_fc(xp[0:10]); await wait_ready(dut)
    await awrite(dut, m, 0x40, xp[10:45])                            # pauses the flash (EBh stream)
    await fcfg(dut, m, 1, 0)                                         # resume with 6Bh
    await xfer(dut, [OP_LOAD_FC] + xp[10:15]); m.load_fc(xp[10:15]); await wait_ready(dut)
    await fcfg(dut, m, 1, 1)                                         # back to EBh for the next re-opens
    await arun(dut, m, 0x45, 5)                                      # chunks 3..7 from RAM
    await wait_ready(dut)
    await xfer(dut, [OP_LOAD_FC] + xp[40:45]); m.load_fc(xp[40:45]); await wait_ready(dut)
    await check_c(dut, m, "EBh interleaved with switches")
    assert m.acc == [sum(w * v for w, v in zip(row, x)) for row in W]
    seq = [c for c, a in bus.f_cmds[first:]]
    assert seq[0] == 0xEB and 0x6B in seq and seq[-1] == 0xEB, [hex(c) for c in seq]
    resumes = [a for c, a in bus.f_cmds[first + 1:]]
    assert all(a & 0xFF for a in resumes), "a resume landed on a page boundary: schedule not exercised"
    # reset: FCFG back to /4, sample 2, 6Bh
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    m.reset()
    _, cfg = await fstat(dut)
    assert cfg == 0x05, f"FCFG after reset 0x{cfg:02x}, want 0x05 (6Bh)"
    first = len(bus.f_cmds)
    await xfer(dut, [OP_FSTART, 0x02, 0x10]); m.fstart(0x0210); await wait_ready(dut)
    check_opens(bus, 0x6B, "after reset", first)
    bus.check("EBh resume/switch/reset")


# ---------------- opt/no-overfetch ----------------
@cocotb.test()
async def test_c_no_overfetch(dut):
    """opt/no-overfetch: ARUN never reads past its last chunk. A matrix written right before erased flash
    (no terminator chunk) runs group by group with ARUN at /2, /4, /8 with 6Bh and EBh: every group exact,
    no ILLEGAL, and the highest flash byte the chip reads is the matrix's last byte. Then A's LOAD_FC
    continues a stream that ARUN left spent (the chunk is fetched on the LOAD_FC command)."""
    await start(dut)
    bus = PmodBus(dut, {})
    m = TMAC2C()
    rng = random.Random(81)
    await ainit(dut, m)
    for i, (div, ebh) in enumerate(((0, 0), (1, 1), (2, 0), (2, 1), (1, 0))):
        await fcfg(dut, m, div, ebh)
        n, k = rng.choice(((8, 13), (9, 23), (12, 5)))
        W = rand_matrix(rng, n, k)
        x = [rng.randrange(-128, 128) for _ in range(k)]
        page = 0x40 + 4 * i
        stream, groups, chunks = pack_stream(W)
        end = (page << 8) + len(stream)
        bus.f_max_byte = -1
        await matvec_c_on_chip(dut, m, bus, W, x, page=page, base=rng.randrange(0, 1 << 20),
                               tag=f"no-overfetch /{2 << div} {'EBh' if ebh else '6Bh'}")
        assert bus.f_max_byte == end - 1, f"read up to 0x{bus.f_max_byte:06x}, matrix ends at 0x{end - 1:06x}"
        assert not (await xfer(dut, [OP_ASTAT], 1))[0] & 0x08, "ILLEGAL seen"   # STATUS bit 3 while sending
    # LOAD_FC after a spent ARUN: stream of 2 groups; group 0 by ARUN, group 1 by host LOAD_FC
    await fcfg(dut, m, 1, 0)
    W = rand_matrix(rng, 8, 10)
    stream, _, chunks = pack_stream(W)
    bus.image.update(image_at(0x0300, stream)); m.flash.update(image_at(0x0300, stream))
    x = [rng.randrange(-128, 128) for _ in range(10)]
    xp = pack_acts(x, chunks)
    await awrite(dut, m, 0x200, xp)
    await xfer(dut, [OP_FSTART, 0x03, 0x00]); m.fstart(0x0300); await wait_ready(dut)
    await xfer(dut, [OP_CLEAR]); m.clear()
    await arun(dut, m, 0x200, chunks)
    await wait_ready(dut)
    await check_c(dut, m, "group 0 by ARUN")
    assert m.acc == [sum(w * v for w, v in zip(row, x)) for row in W[:4]]
    await xfer(dut, [OP_CLEAR]); m.clear()
    await xfer(dut, [OP_LOAD_FC] + xp); m.load_fc(xp); await wait_ready(dut)
    await check_c(dut, m, "group 1 by LOAD_FC after a spent ARUN")
    assert m.acc == [sum(w * v for w, v in zip(row, x)) for row in W[4:]]
    bus.check("no-overfetch")
