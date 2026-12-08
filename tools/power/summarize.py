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
ws = None
if (d / "saif" / "windows.json").exists():
    ws = json.loads((d / "saif" / "windows.json").read_text())
    num, unit = ws["timescale"].split()
    ws["unit_s"] = int(num) * {"s": 1, "ms": 1e-3, "us": 1e-6, "ns": 1e-9, "ps": 1e-12, "fs": 1e-15}[unit]
out = dict(window=win, window_s=t_s, test=res["test"], gl=res["gl"], saif_windows=ws, corners={})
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
        # "including bus wait": the window is whole row groups (ARUN, during which the array mostly waits
        # for the shared Pmod bus, plus the host's ASTAT polls and readout)
        c["vcd"].update(energy_window_J=e, energy_per_mac_incl_bus_wait_J=e / win["macs_real"],
                        energy_per_chunk_J=e / win["chunk_computes"])
    for w in ("all", "busy", "rest"):
        f = d / f"{tag}_saif_{w}.rpt"
        if f.exists():
            m = re.search(r"^Total\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)", f.read_text(), re.M)
            if m:
                internal, switching, leakage, total = (float(v) for v in m.groups())
                c[f"saif_{w}"] = dict(internal_W=internal, switching_W=switching, leakage_W=leakage, total_W=total)
    if ws and "saif_busy" in c:
        tb = ws["busy"] * ws["unit_s"]
        e = c["saif_busy"]["total_W"] * tb
        # compute windows only: ARUN busy time (x_state != 0); inside it the array still waits for the bus
        c["saif_busy"].update(window_s=tb, energy_J=e, energy_per_mac_arun_windows_J=e / win["macs_real"])
    if ws and all(f"saif_{w}" in c for w in ("busy", "rest", "all")):
        tb, tr = ws["busy"] * ws["unit_s"], ws["rest"] * ws["unit_s"]
        c["check_time_weighted_W"] = (c["saif_busy"]["total_W"] * tb + c["saif_rest"]["total_W"] * tr) / (tb + tr)
    out["corners"][tag] = c
(d / "power_summary.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
