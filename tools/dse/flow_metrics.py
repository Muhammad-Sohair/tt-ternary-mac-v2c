# SPDX-License-Identifier: Apache-2.0
"""Sign-off metrics of a LibreLane run folder (GDS_logs/runs/wokwi) for paper/data/dse.csv.
usage: python flow_metrics.py <runs/wokwi dir>  -> JSON on stdout"""
import json, re, sys
from pathlib import Path

w = Path(sys.argv[1])
m = json.loads((w / "final/metrics.json").read_text())
def worst(prefix, lo=True):
    items = {k.split("corner:")[1]: v for k, v in m.items() if k.startswith(prefix + "__corner:")}
    k = min(items, key=items.get) if lo else max(items, key=items.get)
    return items[k], k
setup, sc = worst("timing__setup__ws")
hold, hc = worst("timing__hold__ws")
skew, skc = worst("clock__skew__worst_setup", lo=False)
tt = (w / "56-openroad-stapostpnr/nom_tt_025C_1v80/power.rpt").read_text()
# utilisation reported by the first global placement (GPL-0019): comparable with runs that never finished
gpl = None
for f in sorted(w.glob("*-openroad-globalplacement/*.log")):
    g = re.findall(r"GPL-0019\]\s+Utilization:\s+([\d.]+)", f.read_text(errors="replace"))
    if g:
        gpl = float(g[0])
p_tt = float(re.search(r"^Total\s+\S+\s+\S+\s+\S+\s+(\S+)", tt, re.M).group(1))
out = dict(
    die_um2=m["design__die__area"], stdcell_um2=m["design__instance__area__stdcell"],
    util=m["design__instance__utilization"], gpl_util_pct=gpl, setup_ws_ns=setup, setup_corner=sc, hold_ws_ns=hold, hold_corner=hc,
    # Clock skew (setup) = the maximum over the STA corners of clock__skew__worst_setup__corner:*.
    # The unsuffixed clock__skew__worst_setup in metrics.json is the MINIMUM over corners (it equals the
    # min_ff value in every run checked, 8 Dec), so it is not used.
    skew_setup_worst_ns=skew, skew_setup_worst_corner=skc,
    slew_vio=m["design__max_slew_violation__count"], cap_vio=m["design__max_cap_violation__count"],
    fanout_vio=m["design__max_fanout_violation__count"], drc_magic=m["magic__drc_error__count"],
    drc_route=m["route__drc_errors"], lvs=m["design__lvs_error__count"],
    antenna_nets=m["antenna__violating__nets"], power_vectorless_nom_tt_W=p_tt,
    power_vectorless_flow_max_W=m["power__total"])
print(json.dumps(out))
