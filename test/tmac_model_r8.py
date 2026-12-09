# SPDX-License-Identifier: Apache-2.0
"""Bit-exact model of opt/r8 (Track B item 5): the 8-row chip with FCFG bit 5 (R8).

R8 = 0 (reset): exactly TMAC2C (4-byte chunks and LOAD_W wrap at 4, rows 4-7 keep their reset weights,
i.e. zero, and never accumulate anything). R8 = 1: 8-byte chunks / LOAD_W into rows 0-7.
READ_ACC (40h) / READ_RAW (41h) return rows 0-3; READ_AH (42h) / READ_RH (43h) rows 4-7; STATUS's flag byte
has rows 4-7 in bits 7:4. BIST writes and folds rows 0-3 only (tmac_model.TMAC.run_bist unchanged: it
writes bytes 0-3 and folds module ROWS = 4 rows), so its signature is A's.
"""
from tmac_model import ACC_MAX, ACC_MIN, COLS, FLASH_ERASED, TMAC2C, decode, pack5, sat, sat16_shift

ROWS8 = 8
NBYTES8 = ROWS8 * (COLS // 5)
OP_READ_AH, OP_READ_RH = 0x42, 0x43


class TMAC8(TMAC2C):
    def reset(self):
        super().reset()
        self.W = [[0] * COLS for _ in range(ROWS8)]
        self.acc = [0] * ROWS8
        self.sat_flags = [False] * ROWS8
        self.f_r8 = 0

    def nbytes(self):
        return NBYTES8 if self.f_r8 else NBYTES8 // 2

    def write_wbyte(self, idx, byte):
        self._wb(idx, byte)

    def _wb(self, idx, byte):
        ws, bad = decode(byte)
        r = idx % self.nbytes()
        self.W[r][0:5] = ws
        self.illegal |= bad

    def compute(self, clear):
        for r in range(ROWS8):
            v = self.dot(r) + (0 if clear else self.acc[r])
            self.acc[r], s = sat(v, ACC_MIN, ACC_MAX)
            self.sat_flags[r] |= s

    def clear(self):
        super().clear()
        self.acc = [0] * ROWS8
        self.sat_flags = [False] * ROWS8

    # readout views: lo = rows 0-3 (40h/41h), hi = rows 4-7 (42h/43h)
    def rows(self, hi):
        return range(4, 8) if hi else range(0, 4)

    def raw(self, hi=False):
        return [self.acc[r] for r in self.rows(hi)]

    def read_acc16(self, hi=False):
        return [sat16_shift(self.acc[r], self.shift)[0] for r in self.rows(hi)]

    def note_read_acc(self, hi=False):
        self.rsat |= any(sat16_shift(self.acc[r], self.shift)[1] for r in self.rows(hi))

    def any_rsat(self):
        return any(sat16_shift(x, self.shift)[1] for x in self.acc)

    def sat_byte(self):
        return sum(1 << r for r in range(ROWS8) if self.sat_flags[r])

    def _fetch_chunk(self):
        n = self.nbytes()
        for i in range(n):
            self._wb(i, self.flash.get(self.f_ptr + i, FLASH_ERASED))
        self.f_ptr += n
        self.f_ready = True

    def fcfg(self):
        return self.f_r8 << 5 | super().fcfg()


def pack_stream8(W):
    """As tmac_model.pack_stream, with groups of 8 rows (8 bytes per chunk): the R8 = 1 flash layout."""
    n, k = len(W), len(W[0])
    groups = (n + ROWS8 - 1) // ROWS8
    chunks = (k + COLS - 1) // COLS
    out = []
    for g in range(groups):
        for c in range(chunks):
            for r in range(ROWS8):
                row = W[g * ROWS8 + r] if g * ROWS8 + r < n else [0] * k
                seg = row[c * COLS:(c + 1) * COLS]
                out.append(pack5(seg + [0] * (COLS - len(seg))))
    return out, groups, chunks
