# SPDX-License-Identifier: Apache-2.0
"""Shift every timestamp of a VCD so that the first one is 0 (streaming, any size).

The power testbench starts dumping in the middle of a run ($dumpvars at the window start), so the
VCD's first timestamp is the window start. Rebasing makes the file span exactly the window, whatever
the reader assumes about time zero.  usage: python vcd_rebase.py in.vcd out.vcd
Prints the window length in the VCD's timescale units."""
import sys

src, dst = sys.argv[1], sys.argv[2]
t0 = None
last = 0
with open(src, "r", encoding="ascii", errors="replace") as f, open(dst, "w", encoding="ascii") as g:
    for line in f:
        if line.startswith("#"):
            t = int(line[1:])
            if t0 is None:
                t0 = t
            last = t - t0
            g.write(f"#{last}\n")
        else:
            g.write(line)
print(f"t0 {t0} span {last}")
