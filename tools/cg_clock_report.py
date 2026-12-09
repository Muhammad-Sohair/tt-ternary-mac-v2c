# SPDX-License-Identifier: Apache-2.0
"""Clock report for a clock-gated variant (Track B item 2): which flops sit behind which clock gate, the
latency spread over the flops, the worst setup "skew" (LibreLane's metric, which includes the ICG clock
pins as targets of the clock-gating checks), and the worst hold slack of paths ending in, or starting
from, a gated domain, at every sign-off corner.

  python tools/cg_clock_report.py <run dir with GDS_logs/ and tt_submission/> > <out.json>

Domains: each flop's CLK net is traced back through clock buffers/inverters to either an ICG's GCLK
(domain = that ICG) or the clock port (domain "ungated"). Paths are read from the sign-off STA reports
(56-openroad-stapostpnr/<corner>/min.rpt: every path OpenROAD reports there).
"""
import json
import re
import sys
from pathlib import Path


def netlist(run):
    t = (run / "tt_submission/tt_submission/tt_um_msohair_tmac2c.v").read_text(encoding="utf-8")   # the netlist
    cells = {}
    for c, n, body in re.findall(r"\n\s*(sky130_fd_sc_hd__\w+)\s+(\S+)\s*\((.*?)\);", t, re.S):
        cells[n.lstrip("\\")] = (c, {k: v.strip().lstrip("\\") for k, v in re.findall(r"\.(\w+)\(([^)]*)\)", body)})
    return cells


def domains(cells):
    drv = {}                                         # net -> (cell name, type, input net)
    for n, (c, p) in cells.items():
        if "dlclkp" in c:
            drv[p["GCLK"]] = (n, c, p["CLK"])
        elif re.search(r"__(clkbuf|buf|clkinv|inv)_", c):
            out = p.get("X") or p.get("Y")
            if out:
                drv[out] = (n, c, p.get("A"))
    dom, depth = {}, {}
    for n, (c, p) in cells.items():
        if re.search(r"__(df|edf|sdf)", c) and "CLK" in p:
            net, d, g = p["CLK"], 0, "ungated"
            while net in drv and d < 64:
                cn, cc, inp = drv[net]
                if "dlclkp" in cc and g == "ungated":
                    g = cn
                net, d = inp, d + 1
            dom[n], depth[n] = g, d
    return dom


def paths(rpt):
    out = []
    for blk in rpt.read_text(errors="replace").split("Startpoint: ")[1:]:
        sp = blk.split()[0]
        ep = re.search(r"Endpoint: (\S+)", blk).group(1)
        m = re.search(r"(-?[\d.]+)\s+slack \((MET|VIOLATED)\)", blk)
        if m:
            out.append((sp.lstrip("\\"), ep.lstrip("\\"), float(m.group(1))))
    return out


def main():
    run = Path(sys.argv[1])
    sta = run / "GDS_logs/runs/wokwi/56-openroad-stapostpnr"
    cells = netlist(run)
    dom = domains(cells)
    counts = {}
    for d in dom.values():
        counts[d] = counts.get(d, 0) + 1
    icg_pins = {n for n, (c, _) in cells.items() if "dlclkp" in c}
    res = dict(run=str(run.name), flops_per_domain=counts, corners={})
    for cdir in sorted(p for p in sta.iterdir() if p.is_dir() and "_" in p.name and (p / "min.rpt").exists()):
        crpt = (cdir / "clock.rpt").read_text(errors="replace")
        lat = re.search(r"rise -> rise.*?([\d.]+)\s+network latency (\S+)/CLK\s+([\d.]+)\s+network latency (\S+)/CLK"
                        r".*?([\d.]+) skew", crpt, re.S)
        sk = (cdir / "skew.max.rpt").read_text(errors="replace")
        skm = re.search(r"([\d.]+) source latency (\S+)/CLK.*?(-?[\d.]+) target latency (\S+)/CLK.*?([\d.]+) setup skew",
                        sk, re.S)
        ps = paths(cdir / "min.rpt")

        def dom_of(pin):
            inst = pin.split("/")[0]
            if inst in icg_pins:
                return "ICG:" + inst
            return dom.get(inst, "port/other")
        gated = [(s, e, sl) for s, e, sl in ps if dom_of(e) not in ("ungated", "port/other") or
                 dom_of(s) not in ("ungated", "port/other")]
        worst = {}
        for s, e, sl in gated:
            key = f"{dom_of(s)} -> {dom_of(e)}"
            if key not in worst or sl < worst[key][2]:
                worst[key] = (s, e, sl)
        res["corners"][cdir.name] = dict(
            flop_latency_min_ns=float(lat.group(1)) if lat else None, flop_latency_min_at=lat.group(2) if lat else None,
            flop_latency_max_ns=float(lat.group(3)) if lat else None, flop_latency_max_at=lat.group(4) if lat else None,
            flop_latency_spread_ns=float(lat.group(5)) if lat else None,
            setup_skew_metric_ns=float(skm.group(5)) if skm else None,
            setup_skew_from=f"{skm.group(2)} ({dom_of(skm.group(2))}, {skm.group(1)} ns)" if skm else None,
            setup_skew_to=f"{skm.group(4)} ({dom_of(skm.group(4))}, {skm.group(3)} ns)" if skm else None,
            hold_paths_reported=len(ps), hold_paths_touching_gated=len(gated),
            worst_hold_all=min((p[2] for p in ps), default=None),
            worst_hold_touching_gated=min((p[2] for p in gated), default=None),
            worst_hold_by_domain_pair={k: dict(start=v[0], end=v[1], slack_ns=v[2]) for k, v in sorted(worst.items())})
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
