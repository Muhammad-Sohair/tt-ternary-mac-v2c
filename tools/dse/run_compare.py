# SPDX-License-Identifier: Apache-2.0
"""Compare two LibreLane runs corner by corner: setup/hold WS, slew/cap/fanout violations (with the
violating pins), clock latency spread and the worst-setup skew metric, antenna diodes inserted by detailed
routing and the nets the diodes sit on (with each net's load count).

  python tools/dse/run_compare.py <run dir A> <run dir B> [...]   (dirs holding GDS_logs/ and tt_submission/)
"""
import json
import re
import sys
from pathlib import Path


def load_netlist(run):
    t = (run / "tt_submission/tt_submission/tt_um_msohair_tmac2c.v").read_text(encoding="utf-8")
    cells = []
    for c, n, body in re.findall(r"\n\s*(sky130_fd_sc_hd__\w+)\s+(\S+)\s*\((.*?)\);", t, re.S):
        cells.append((c, n.lstrip("\\"), {k: v.strip().lstrip("\\") for k, v in re.findall(r"\.(\w+)\(([^)]*)\)", body)}))
    return cells


def diodes(cells):
    loads = {}
    for c, n, p in cells:
        for pin, net in p.items():
            if pin not in ("X", "Y", "Q", "Q_N", "GCLK", "VGND", "VPWR", "VPB", "VNB", "SUM", "COUT", "HI", "LO"):
                loads.setdefault(net, []).append((c, n))
    out = []
    for c, n, p in cells:
        if "diode" in c:
            net = p.get("DIODE")
            ld = loads.get(net, [])
            out.append(dict(diode=n, net=net, loads_incl_diode=len(ld),
                            loads_excl_diodes=sum(1 for cc, _ in ld if "diode" not in cc)))
    return out


def corner(cdir):
    chk = (cdir / "checks.rpt").read_text(errors="replace")

    def section(title):
        m = re.search(rf"^{title}\n(.*?)(?:\n=====|\Z)", chk, re.S | re.M)
        if not m:
            return []
        return re.findall(r"^(\S+)\s+[\d.]+\s+[\d.]+(?:\s+-?[\d.]+)?\s+\(VIOLATED\)", m.group(1), re.M)
    cnt = {k: int(v) for k, v in re.findall(r"max (slew|cap|fanout) violation count (\d+)", chk)}
    ws = {}
    for kind in ("max", "min"):
        f = cdir / f"ws.{kind}.rpt"
        m = re.search(r"^\S+: (-?[\d.]+)\s*$", f.read_text(errors="replace"), re.M) if f.exists() else None
        ws[kind] = float(m.group(1)) if m else None
    clk = (cdir / "clock.rpt").read_text(errors="replace")
    sp = re.search(r"rise -> rise.*?([\d.]+) skew", clk, re.S)
    sk = re.search(r"([\d.]+) setup skew", (cdir / "skew.max.rpt").read_text(errors="replace"))
    return dict(setup_ws=ws["max"], hold_ws=ws["min"], slew=cnt.get("slew"), cap=cnt.get("cap"), fanout=cnt.get("fanout"),
                fanout_pins=section("max fanout"), slew_pins=section("max slew")[:5], cap_pins=section("max capacitance")[:5],
                flop_latency_spread=float(sp.group(1)) if sp else None, skew_metric=float(sk.group(1)) if sk else None)


def main():
    res = {}
    for d in sys.argv[1:]:
        run = Path(d)
        w = run / "GDS_logs/runs/wokwi"
        drt = "\n".join(p.read_text(errors="replace") for p in (w / "45-openroad-detailedrouting").glob("*.log"))
        ins = [int(x) for x in re.findall(r"Inserted (\d+) diodes", drt)]
        cells = load_netlist(run)
        dd = diodes(cells)
        sta = w / "56-openroad-stapostpnr"
        res[run.name] = dict(
            diodes_inserted_by_drt=ins, diodes_in_netlist=len(dd),
            diode_nets_at_limit=[x for x in dd if x["loads_incl_diode"] > 8],
            diode_nets_max_loads=max((x["loads_incl_diode"] for x in dd), default=0),
            corners={c.name: corner(c) for c in sorted(sta.iterdir()) if c.is_dir() and (c / "checks.rpt").exists()})
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
