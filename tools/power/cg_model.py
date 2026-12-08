# SPDX-License-Identifier: Apache-2.0
"""Track B item 2 (model only): what clock gating could save in the ARUN windows of O4+O2.

Inputs (both from O4+O2's own sign-off netlist and power run):
- the final netlist (CI 47983872481): every flop, grouped by its Q-net name;
- the ARUN-window power report (power run 48004668229, SDF, nom tt, SAIF busy windows): Sequential,
  Clock and Combinational groups.

Assumptions, all [ESTIMATE]:
- Sequential internal power is the flops' clock-pin power, equal per flop (all 560 are dfxtp_2/dfrtp_2;
  data toggles are rare: Sequential switching is 8 uW of 1.13 mW).
- A gated flop's clock-pin power and its share of the clock tree's *leaf* power scale with its enable
  duty; LEAF is the fraction of Clock-group power in the leaf level (swept 0.6-0.8).
- Duty in the ARUN windows: per-chunk enables 1/160 clk (the power run is /4: 206 chunks in 658 us of
  busy windows = 160 clk per chunk); BIST and config 0; host SPI datapath 0.05 (ASTAT polls).
- Each ICG (sky130_fd_sc_hd__dlclkp_1) costs about one flop's clock power, always on.

  python tools/power/cg_model.py > paper/data/cg_model.json
"""
import json
import re
import sys
from pathlib import Path

ART = Path(__file__).resolve().parents[3] / "ci-artifacts/O2_flash-ebh_run47983872481"
NL = ART / "GDS_logs/runs/wokwi/final/nl/tt_um_msohair_tmac2c.nl.v"
RPT = Path(__file__).resolve().parents[3] / "runs/power_ci_48004668229/power-sdf/tt_saif_busy.rpt"
CHUNK = 1 / 160
PJ_MAC = 358.261      # same run, SDF tt, ARUN windows (power_summary.json energy_per_mac_arun_windows_J)

# (group, Q-name regex, duty, number of ICGs, in the coarse plan?)
GROUPS = [
    ("accumulators", r"^acc_flat", CHUNK, 1, True),
    ("dot pipeline", r"^u_core\.dot_q", CHUNK, 1, True),
    ("BIST", r"^(u_bist\.|bist_)", 0.0, 1, True),
    ("host SPI datapath", r"^(u_spi\.(tx_shift|rx_shift|bit_cnt|load_tx)|rx_byte|op|idx|s_data|have_op)", 0.05, 1, True),
    ("weights (per row)", r"^u_core\.g_csa\.g_row", CHUNK, 4, False),
    ("activations (per byte)", r"^u_core\.a\b", CHUNK, 5, False),
    ("decoder input", r"^u_core\.(u_dec\.byte_in|w_addr_q)", 4 * CHUNK, 1, False),
    ("config", r"^(f_div|f_samp|f_ebh|f_wbyte|f_waddr|shift)\b", 0.0, 1, False),
    ("ARUN pointers", r"^(m_ptr|ar_n)\b", 2 * CHUNK, 1, False),
]


def flops():
    t = NL.read_text(encoding="utf-8")
    out = []
    for cell, body in re.findall(r"\n\s*(sky130_fd_sc_hd__df\w+)\s+\S+\s*\((.*?)\);", t, re.S):
        q = re.search(r"\.Q\(([^)]*)\)", body)
        out.append(q.group(1).strip().lstrip(chr(92)) if q else "")
    return out


def report():
    g = {}
    for line in RPT.read_text().splitlines():
        m = re.match(r"(Sequential|Combinational|Clock)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)", line)
        if m:
            g[m.group(1)] = dict(internal=float(m.group(2)), switching=float(m.group(3)), total=float(m.group(5)))
    return g


def main():
    qs = flops()
    n = len(qs)
    pw = report()
    tot = sum(v["total"] for v in pw.values())
    seq_per_flop = pw["Sequential"]["internal"] / n
    clk = pw["Clock"]["total"]
    rows, plans = [], {}
    for name, rx, duty, icg, coarse in GROUPS:
        k = sum(1 for q in qs if re.search(rx, q))
        rows.append(dict(group=name, flops=k, duty=round(duty, 5), icg=icg, coarse=coarse))
    for plan in ("coarse", "fine"):
        sel = [r for r in rows if plan == "fine" or r["coarse"]]
        for leaf in (0.6, 0.8):
            save = sum(r["flops"] * (1 - r["duty"]) * (seq_per_flop + leaf * clk / n) for r in sel)
            cost = sum(r["icg"] for r in sel) * (seq_per_flop + leaf * clk / n)
            new = tot - save + cost
            plans[f"{plan}_leaf{leaf}"] = dict(
                gated_flops=sum(r["flops"] for r in sel), icgs=sum(r["icg"] for r in sel),
                arun_power_W=round(new, 7), saving_pct=round(100 * (1 - new / tot), 1),
                pj_per_mac_arun=round(PJ_MAC * new / tot, 1))
    out = dict(netlist=str(NL.relative_to(NL.parents[6])), flops=n, power_report=str(RPT.relative_to(RPT.parents[3])),
               arun_power_W=tot, groups_W={k: v["total"] for k, v in pw.items()},
               pj_per_mac_arun_sdf_tt=PJ_MAC, groups=rows, plans=plans)
    print(json.dumps(out, indent=1))
    for k, v in plans.items():
        print(k, v, file=sys.stderr)
    for r in rows:
        print(r, file=sys.stderr)


if __name__ == "__main__":
    main()
