# SPDX-License-Identifier: Apache-2.0
"""Cost of a chip-side flash mode reset on every FSTART (owner, 8 Dec: model it, do not build it).

The devkit now clocks 8 SCK with IO0 high before its first flash command (W25Q128JV-DTR Rev C sec. 8.2.13).
If the chip did the same before each FSTART, qspi_fetch would add one /CS-low frame: a /CS-high gap of one
SCK phase (as S_GAP), 8 SCK with IO0 high, and the normal gap before the real command
[CALCULATED from qspi_fetch's GAP timing]: (1 phase + 8 SCK + 1 phase) = 9 SCK = 9 * s clk.
Per token TriLM-99M opens 112 flash streams (one FSTART per ternary matrix; tools/throughput_model.py
workload). Time per token is taken from the O4+O2 model (EBh, m = 2).
Area: not built; the frame reuses qspi_fetch's bit counter and IO0 driver (one more state and an IO0
override). [ESTIMATE] about 50-150 um2 of standard cells before place-and-route, by comparison with the EBh
change (+377 um2 local Yosys for a 4-bit IO path, a registered enable and a 6:1 address mux).

usage: python tools/fstart_reset_model.py > paper/data/fstart_reset_model.json
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import throughput_model as tm  # noqa: E402


def main():
    fit = json.loads((Path(__file__).resolve().parent.parent / "paper/data/throughput_fit.json").read_text())["fit"]
    mats, w = tm.workload(4)
    fstarts = len(mats)
    rows = []
    for div in (0, 1, 2):
        p = tm.Params(rows=4, m=2, div=div, h_flash=20, **fit)
        t = tm.token_seconds(p)["seconds"]
        extra_clk = fstarts * 9 * p.s
        extra_s = extra_clk / tm.F_CLK
        rows.append(dict(div=div, fsck_mhz=50 / p.s, fstarts_per_token=fstarts, extra_clk_per_fstart=9 * p.s,
                         extra_s_per_token=extra_s, token_s=t, relative=extra_s / t))
    print(json.dumps(dict(model="O4+O2 (EBh, m=2)", sck_per_reset=9, rows=rows,
                          area_estimate_um2="50-150 [ESTIMATE, not built]"), indent=1))


if __name__ == "__main__":
    main()
