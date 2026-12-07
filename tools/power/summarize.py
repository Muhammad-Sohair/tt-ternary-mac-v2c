# SPDX-License-Identifier: Apache-2.0
"""Collect report_power totals (vectorless and VCD) per corner and derive energy per MAC.
usage: python summarize.py <out dir with {tt,ss,ff}_{vectorless,vcd}.rpt and trilm_result_c_div4.json>"""
import json
import re
import sys
from pathlib import Path

d = Path(sys.argv[1])
res = json.loads((d / "trilm_result_c_div4.json").read_text())
win = res["power_window"]
t_s = (win["end_ns"] - win["start_ns"]) * 1e-9
out = dict(window=win, window_s=t_s, test=res["test"], gl=res["gl"], corners={})
for tag in ("tt", "ss", "ff"):
    c = {}
    for kind in ("vectorless", "vcd"):
        f = d / f"{tag}_{kind}.rpt"
        if not f.exists():
            continue
        m = re.search(r"^Total\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)", f.read_text(), re.M)
        if m:
            internal, switching, leakage, total = (float(v) for v in m.groups())
            c[kind] = dict(internal_W=internal, switching_W=switching, leakage_W=leakage, total_W=total)
    if "vcd" in c:
        e = c["vcd"]["total_W"] * t_s
        c["vcd"].update(energy_window_J=e, energy_per_mac_J=e / win["macs_real"],
                        energy_per_chunk_J=e / win["chunk_computes"])
    out["corners"][tag] = c
(d / "power_summary.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
