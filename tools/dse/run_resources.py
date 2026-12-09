# SPDX-License-Identifier: Apache-2.0
"""Peak memory and runtime per LibreLane step of a run (from each step's *.process_stats.json).
  python tools/dse/run_resources.py <run dir holding GDS_logs/> [top N]"""
import json
import re
import sys
from pathlib import Path


def mib(s):
    m = re.match(r"([\d.]+)\s*([KMG])iB", s)
    if not m:
        return 0.0
    return float(m.group(1)) * {"K": 1 / 1024, "M": 1, "G": 1024}[m.group(2)]


def secs(t):
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def main():
    w = Path(sys.argv[1]) / "GDS_logs/runs/wokwi"
    top = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    rows = []
    for f in sorted(w.glob("*/*.process_stats.json")):
        d = json.loads(f.read_text())
        rows.append((f.parent.name, mib(d["peak_resources"]["memory_rss"]), secs(d["time"]["runtime"])))
    total = sum(r[2] for r in rows)
    print(json.dumps(dict(steps=len(rows), sum_step_runtime_s=round(total, 1),
                          peak_rss_mib=round(max(r[1] for r in rows), 1),
                          top_by_rss=[dict(step=s, rss_mib=round(m, 1), runtime_s=round(t, 1))
                                      for s, m, t in sorted(rows, key=lambda r: -r[1])[:top]],
                          top_by_runtime=[dict(step=s, rss_mib=round(m, 1), runtime_s=round(t, 1))
                                          for s, m, t in sorted(rows, key=lambda r: -r[2])[:top]]), indent=1))


if __name__ == "__main__":
    main()
