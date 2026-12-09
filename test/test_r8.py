# SPDX-License-Identifier: Apache-2.0
"""opt/r8 (Track B item 5): the 8-row array behind FCFG bit 5 (R8), bit-exact against tmac_model_r8.TMAC8.

A/v1/C behaviour with R8 = 0 is covered by the unchanged test, test_c, test_float, test_devkit* and
test_reset suites; these tests cover what R8 adds:
- READ_AH (42h) / READ_RH (43h) give rows 4-7, READ_ACC (40h) / READ_RAW (41h) keep rows 0-3, in both modes;
- LOAD_W wraps at 4 bytes with R8 = 0 and at 8 with R8 = 1;
- 8-byte chunks from flash (LOAD_FC) and with activations from RAM A (ARUN), every divider, 6Bh and EBh;
- STATUS's flag byte, READ_W (10 bytes, rows 0-3 first) and FSTAT's config byte (bit 5).
Run: make COCOTB_TEST_MODULES=test_r8 [GATES=yes]
"""
import random

import cocotb

from psram_model import APS6404L_3SQR_SN
from test import (GL, OP_CLEAR, OP_CMP, OP_FCFG, OP_FSTART, OP_LOAD_AC, OP_LOAD_FC, OP_LOAD_W, OP_READ_A,
                  OP_READ_R, OP_READ_W, OP_SHIFT, FlashModel, fstat, image_at, rand_matrix, read_status, start,
                  wait_ready, xfer)
from test_c import PmodBus, ainit, arun, awrite, check_opens, wait_ram_idle
from tmac_model import COLS, pack_acts
from tmac_model_r8 import OP_READ_AH, OP_READ_RH, ROWS8, TMAC8, pack_stream8


async def read16(dut, hi):
    rx = await xfer(dut, [OP_READ_AH if hi else OP_READ_A], 8)
    out = []
    for r in range(4):
        v = rx[1 + 2 * r] << 8 | rx[2 + 2 * r]
        out.append(v - 65536 if v & 0x8000 else v)
    return out


async def read24(dut, hi):
    rx = await xfer(dut, [OP_READ_RH if hi else OP_READ_R], 12)
    out = []
    for r in range(4):
        v = rx[1 + 3 * r] << 16 | rx[2 + 3 * r] << 8 | rx[3 + 3 * r]
        out.append(v - (1 << 24) if v & 0x800000 else v)
    return out


async def check8(dut, m, tag=""):
    """Every observable register against the model, rows 0-3 and 4-7."""
    for hi in (False, True):
        raw = await read24(dut, hi)
        assert raw == m.raw(hi), f"{tag}: raw rows {'4-7' if hi else '0-3'} {raw} != {m.raw(hi)}"
        a16 = await read16(dut, hi)
        m.note_read_acc(hi)
        assert a16 == m.read_acc16(hi), f"{tag}: sat16 rows {'4-7' if hi else '0-3'} {a16} != {m.read_acc16(hi)}"
    sat_b, status = (await read_status(dut))[1:]
    assert sat_b == m.sat_byte(), f"{tag}: flag byte 0x{sat_b:02x} != 0x{m.sat_byte():02x}"
    assert status == m.status(), f"{tag}: status 0x{status:02x} != 0x{m.status():02x}"
    codes = (await xfer(dut, [OP_READ_W], 10))[1:]
    assert codes == m.weight_codes(), f"{tag}: READ_W {codes} != {m.weight_codes()}"
    st, cfg = await fstat(dut)
    assert cfg == m.fcfg(), f"{tag}: FCFG 0x{cfg:02x} != 0x{m.fcfg():02x}"


async def set_fcfg(dut, m, div=1, samp=1, ebh=0, r8=1):
    await xfer(dut, [OP_FCFG, (r8 << 5) | (ebh << 4) | (samp << 2) | div])
    m.f_div, m.f_samp, m.f_ebh, m.f_r8 = div, samp, ebh, r8


@cocotb.test()
async def test_r8_readout_and_loadw(dut):
    """LOAD_W wraps at 4 with R8 = 0 (rows 4-7 stay zero, 42h/43h read zero) and at 8 with R8 = 1; the
    four readout opcodes return their own rows; READ_ACC clamping on rows 4-7 sets RSAT through 42h."""
    await start(dut)
    rng = random.Random(81)
    m = TMAC8()
    await check8(dut, m, "reset")
    for r8 in (0, 1):
        await set_fcfg(dut, m, r8=r8)
        wb = [rng.randrange(243) for _ in range(8)]
        await xfer(dut, [OP_LOAD_W] + wb)
        for i, b in enumerate(wb):
            m.write_wbyte(i, b)
        for it in range(6):
            acts = [rng.randrange(256) for _ in range(COLS)]
            await xfer(dut, [OP_LOAD_AC] + acts)
            for i, b in enumerate(acts):
                m.write_act(i, b)
            m.compute(clear=False)
        await check8(dut, m, f"R8 {r8}")
        if r8 == 0:
            assert m.raw(True) == [0] * 4 and m.W[4:] == [[0] * COLS] * 4
    # readout clamp on rows 4-7 only: a large accumulator, then shift 0 (|acc| > 32767 for some row)
    await xfer(dut, [OP_CLEAR])
    m.clear()
    wb = [121] * 4 + [242] * 4                              # rows 0-3 zero weights, rows 4-7 all +1
    await xfer(dut, [OP_LOAD_W] + wb)
    for i, b in enumerate(wb):
        m.write_wbyte(i, b)
    for _ in range(60):
        await xfer(dut, [OP_LOAD_AC] + [127] * COLS)
        for i in range(COLS):
            m.write_act(i, 127)
        m.compute(clear=False)
    await xfer(dut, [OP_SHIFT, 0])
    m.shift = 0
    assert any(v == 32767 for v in m.read_acc16(True)) and not m.rsat
    await check8(dut, m, "clamp on rows 4-7")
    assert m.rsat, "model: RSAT should be set by READ_AH"


@cocotb.test()
async def test_r8_flash_matvec(dut):
    """y = W x with 8-row groups from flash (LOAD_FC), every divider, 6Bh and EBh."""
    await start(dut)
    rng = random.Random(82)
    shapes = ((8, 5), (13, 12), (17, 23)) if not GL else ((8, 5), (13, 12))
    pages, plan, image = 1, [], {}
    for n, k in shapes:
        W = rand_matrix(rng, n, k)
        data, _, _ = pack_stream8(W)
        image.update(image_at(pages, data))
        plan.append((W, pages))
        pages += (len(data) + 255) // 256
    bus = PmodBus(dut, image)                       # 6Bh and EBh (test.py's FlashModel is 6Bh only)
    for ebh in (0, 1):
        for div in ((0, 1, 2, 3) if not GL else (0, 2)):
            m = TMAC8(image)
            m.f_r8 = 1
            samp = 1 if div < 3 else 3
            await set_fcfg(dut, m, div=div, samp=samp, ebh=ebh)
            for W, pg in plan:
                x = [rng.randrange(-128, 128) for _ in W[0]]
                _, groups, chunks = pack_stream8(W)
                xp = [v & 0xFF for v in x] + [0] * (chunks * COLS - len(x))
                await xfer(dut, [OP_FSTART, pg >> 8, pg & 0xFF])
                m.fstart(pg)
                await wait_ready(dut)
                ys = []
                for g in range(groups):
                    await xfer(dut, [OP_CLEAR])
                    m.clear()
                    await xfer(dut, [OP_LOAD_FC] + xp)
                    m.load_fc(xp)
                    await wait_ready(dut)
                    await check8(dut, m, f"ebh {ebh} div {div} {len(W)}x{len(W[0])} group {g}")
                    ys += m.acc
                for i, row in enumerate(W):
                    assert ys[i] == sum(w * v for w, v in zip(row, x)), f"model row {i}"
    bus.check("flash R8")
    assert {c for c, _ in bus.f_cmds} == {0x6B, 0xEB}, {c for c, _ in bus.f_cmds}


@cocotb.test()
async def test_r8_arun_matvec(dut):
    """y = W x with 8-row weight chunks from flash and x from RAM A (ARUN), /2 /4 /8, 6Bh and EBh; the
    RAM's tCEM monitor and every bus rule stay on."""
    await start(dut)
    bus = PmodBus(dut, {})
    m = TMAC8()
    rng = random.Random(83)
    await ainit(dut, m)
    for ebh in (0, 1):
        for div in ((0, 1, 2) if not GL else (1,)):
            await set_fcfg(dut, m, div=div, ebh=ebh)
            n, k = rng.choice(((8, 5), (11, 13), (16, 23)))
            W = rand_matrix(rng, n, k)
            x = [rng.randrange(-128, 128) for _ in range(k)]
            stream, groups, chunks = pack_stream8(W)
            page, base = 0x20 + 4 * ebh + div, rng.randrange(0, 1 << 20)
            bus.image.update(image_at(page, stream))
            m.flash.update(image_at(page, stream))
            first = len(bus.f_cmds)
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
                await check8(dut, m, f"ARUN ebh {ebh} div {div} group {g}")
                ys += m.acc
            for i, row in enumerate(W):
                assert ys[i] == sum(w * v for w, v in zip(row, x)), f"model row {i}"
            check_opens(bus, 0xEB if ebh else 0x6B, f"ebh {ebh} div {div}", first)
    assert bus.max_ram_cs_low < APS6404L_3SQR_SN.t_cem_max_ns, bus.max_ram_cs_low
    bus.check("ARUN R8")


@cocotb.test()
async def test_r8_mode_switch(dut):
    """R8 can be switched with the stream closed: a 4-row stream (R8 = 0) after an 8-row one reads 4-byte
    chunks again, and rows 4-7 keep what R8 = 1 put there (only reset clears weights)."""
    await start(dut)
    rng = random.Random(84)
    W8, W4 = rand_matrix(rng, 8, 10), rand_matrix(rng, 4, 10)
    d8, _, _ = pack_stream8(W8)
    from tmac_model import pack_stream
    d4, _, _ = pack_stream(W4)
    image = {**image_at(0x0100, d8), **image_at(0x0200, d4)}
    flash = FlashModel(dut, image)
    m = TMAC8(image)
    for r8, page in ((1, 0x0100), (0, 0x0200), (1, 0x0100)):
        await set_fcfg(dut, m, r8=r8)
        x = [rng.randrange(256) for _ in range(10)]
        await xfer(dut, [OP_FSTART, page >> 8, page & 0xFF])
        m.fstart(page)
        await wait_ready(dut)
        await xfer(dut, [OP_CLEAR])
        m.clear()
        await xfer(dut, [OP_LOAD_FC] + x)
        m.load_fc(x)
        await wait_ready(dut)
        await check8(dut, m, f"R8 {r8} page {page:#x}")
        await xfer(dut, [OP_CMP])                     # one more compute with the held chunk
        m.compute(clear=False)
        await check8(dut, m, f"R8 {r8} CMP")
    assert not flash.errors, flash.errors[:3]
