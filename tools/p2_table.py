# SPDX-License-Identifier: Apache-2.0
"""Phase 2 results table from tools/regress.py summary.json files (no hand-copied numbers).

  python tools/p2_table.py ../runs/p2a ../runs/p2b ...  > table.md
Later directories override earlier ones for the same job name (re-runs).
Cycles = simulated time / 20 ns (50 MHz). Runtime = wall time with the batch's other jobs in parallel.
"""
import json
import sys
from pathlib import Path

LEVEL = {"rtl": "RTL", "gl": "GL unit delay", "sdf": "SDF", "mut": "RTL mutation"}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    recs = {}
    src = {}
    for d in sys.argv[1:]:
        for r in json.loads((Path(d) / "summary.json").read_text()):
            recs[r["name"]] = r
            src[r["name"]] = Path(d).name
    print("| test | level | result | runtime (wall) | cycles (sim) | source |")
    print("|---|---|---|---|---|---|")
    for name in sorted(recs, key=lambda n: (n.split("_")[0] != "rtl", n)):
        r = recs[name]
        if "error" in r:
            res = f"driver error: {r['error'][:60]}"
        elif r["level"] == "mut":
            res = f"{r['caught']} caught / {r['survived']} survived" + (
                f" (survivors: {', '.join('#' + s[0] for s in r['survivors'])})" if r["survived"] else "")
        else:
            res = f"{r.get('passed', '?')}/{r.get('tests', '?')}" + ("" if r.get("failed", 1) == 0 else f" **{r.get('failed')} FAIL**")
            if r.get("skipped"):
                res += f", {r['skipped']} skipped"
            if r["level"] == "sdf":
                res += f"; SDF errors {r.get('sdf_errors')}"
            if "xscan_first_x" in r:
                res += "; no X" if r["xscan_first_x"] is None else f"; X at cycle {r['xscan_first_x']}"
            if "trilm_outputs" in r:
                res += f"; {r['trilm_outputs']} outputs exact, cos {r['trilm_cos']:.6f}"
        level = LEVEL[r["level"]] + (f" {r['corner'].split('_')[0]}_{r['corner'].split('_')[1]}" if r.get("corner") else "")
        cyc = f"{int(round(r['sim_ns'] / 20)):,}" if r.get("sim_ns") else "—"
        mod = r.get("module", "")
        flt = ""
        print(f"| {name} ({mod}) | {level} | {res} | {r.get('wall_s', 0):,.0f} s | {cyc} | {src[name]} |")


if __name__ == "__main__":
    main()
