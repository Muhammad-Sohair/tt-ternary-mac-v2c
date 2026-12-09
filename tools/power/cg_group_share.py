# SPDX-License-Identifier: Apache-2.0
"""Energy share of each clock-gated group (owner, 9 Dec), from the two ARUN-window power reports of the same
workflow: O4+O2 (run 48004668229, ungated) and coarse gating (run 48216229376, gated netlist of CI 48212272945).

The reports give totals per class (Sequential, Clock, Combinational), not per instance, so the split is
derived, and labelled so [CALCULATED from the reports + the clock-domain flop counts]:
- O4+O2's flops are all dfxtp_2/dfrtp_2 and every clock pin toggles every cycle, and Sequential switching is
  8 uW of 1.131 mW: Sequential internal power is per flop = total / 560. A group's flop share = its flops x that.
- The measured drop in the Clock class (gated vs ungated) is the gated subtrees' saving; it is split over the
  four groups in proportion to their flops (their subtrees' sizes).
- A group's saving = its flop share x (1 - its enable duty, from the gated report: gated Sequential internal
  / ungated, applied to the gated flops only) + its part of the Clock drop.

  python tools/power/cg_group_share.py
"""
import json
import re
from pathlib import Path

RUNS = Path(__file__).resolve().parents[3] / "runs"
GROUPS = {"accumulators + flags": 100, "dot pipeline": 44, "BIST": 48, "host SPI datapath": 55}   # runs/CG_clock_report.json
UNGATED_FLOPS, ALL_FLOPS = 313, 560


def classes(run):
    out = {}
    for line in (RUNS / run / "power-sdf/tt_saif_busy.rpt").read_text().splitlines():
        m = re.match(r"(Sequential|Combinational|Clock)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)", line)
        if m:
            out[m.group(1)] = dict(internal=float(m.group(2)), total=float(m.group(5)))
    out["Total"] = sum(v["total"] for v in out.values())
    return out


def main():
    a, b = classes("power_ci_48004668229"), classes("power_ci_48216229376")
    per_flop = a["Sequential"]["internal"] / ALL_FLOPS
    gated = sum(GROUPS.values())
    # in the gated design the ungated flops still cost per_flop each; the rest is the gated flops' residue
    residue = max(b["Sequential"]["internal"] - UNGATED_FLOPS * per_flop, 0.0)
    duty = residue / (gated * per_flop)
    clock_drop = a["Clock"]["total"] - b["Clock"]["total"]
    rows = []
    for g, n in GROUPS.items():
        flop_part = n * per_flop
        save = flop_part * (1 - duty) + clock_drop * n / gated
        rows.append(dict(group=g, flops=n, ungated_flop_power_uW=round(flop_part * 1e6, 1),
                         ungated_share_pct=round(100 * flop_part / a["Total"], 1),
                         est_saving_uW=round(save * 1e6, 1), saving_pct_of_ungated_arun=round(100 * save / a["Total"], 1)))
    out = dict(ungated_arun_W=a["Total"], gated_arun_W=b["Total"], measured_saving_W=a["Total"] - b["Total"],
               per_flop_seq_internal_uW=round(per_flop * 1e6, 3), mean_gated_duty=round(duty, 4),
               clock_class_drop_uW=round(clock_drop * 1e6, 1), groups=rows,
               sum_of_group_savings_uW=round(sum(r["est_saving_uW"] for r in rows), 1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
