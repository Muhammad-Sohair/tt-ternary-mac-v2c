# SPDX-License-Identifier: Apache-2.0
"""Quick area estimate per module (O4): Yosys (yowasp-yosys, WebAssembly; no system install) maps the RTL
to sky130_fd_sc_hd at the tt corner, hierarchically (per-module area) and flattened (total).

This is NOT the sign-off number: LibreLane's synthesis uses its own ABC script, cell exclusions and
drive strengths, and placement/CTS/repair add ~16 % (debe305: synthesis 4.95e4 um2 -> final std-cell
5.75e4 um2). Use it to compare variants and to see where the area goes; the DSE rows come from CI runs.

  python tools/area/synth_area.py [--rev HEAD | --src DIR] [--define NAME] [--out ../runs/area/<tag>]
"""
import argparse
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
PDK = Path(r"E:/extras/portfolio/ternary-silicon/pdk/ciel/sky130/versions/8afc8346a57fe1ab7934ba5a6056ea8b43078e71")
LIB = PDK / "sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"
YOSYS = Path(sys.executable).parent / "yowasp-yosys.exe"
TOP = "tt_um_msohair_tmac2c"


def sources(rev, src, work):
    (work / "src").mkdir(parents=True, exist_ok=True)
    if src:
        for f in Path(src).glob("*.v"):
            shutil.copy(f, work / "src" / f.name)
    else:
        data = subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar", rev, "src"],
                              capture_output=True, check=True).stdout
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            t.extractall(work, filter="data")
    cfg = json.loads((work / "src" / "config.json").read_text()) if (work / "src" / "config.json").exists() else {}
    return sorted((work / "src").glob("*.v")), cfg


def run(work, files, defines, flatten):
    shutil.copy(LIB, work / "tt.lib")
    d = " ".join(f"-D{x}" for x in defines)
    reads = "\n".join(f"read_verilog -sv {d} src/{f.name}" for f in files)
    ys = f"""read_liberty -lib tt.lib
{reads}
hierarchy -check -top {TOP}
synth -top {TOP} {'-flatten' if flatten else ''}
dfflibmap -liberty tt.lib
abc -liberty tt.lib -D 20000
opt_clean -purge
stat -liberty tt.lib
"""
    (work / "s.ys").write_text(ys)
    p = subprocess.run([str(YOSYS), "-q", "-l", "yosys.log", "s.ys"], cwd=work, capture_output=True, text=True)
    log = (work / "yosys.log").read_text(errors="replace")
    if p.returncode:
        raise SystemExit(f"yosys failed: {p.stderr[-800:]}{log[-800:]}")
    return log


def parse(log):
    """module -> (cells, area) from the last 'stat' block of each module."""
    out = {}
    for m in re.finditer(r"=== (\S+) ===(.*?)(?==== |\Z)", log, re.S):
        name, body = m.group(1), m.group(2)
        a = re.search(r"Chip area for (?:module|top module) '\\?\S+': ([\d.]+)", body)
        c = re.search(r"^\s+(\d+)\s+(?:[\d.E+]+\s+)?cells\s*$", body, re.M)
        out[name] = dict(area=float(a.group(1)) if a else None, cells=int(c.group(1)) if c else None)
    tot = re.findall(r"Chip area for top module '\\?\S+': ([\d.]+)", log)
    return out, float(tot[-1]) if tot else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("--src")
    ap.add_argument("--define", action="append", default=[])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    work = Path(a.out).resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    files, cfg = sources(a.rev, a.src, work)
    res = {}
    for flat in (False, True):
        log = run(work, files, a.define, flat)
        (work / f"yosys_{'flat' if flat else 'hier'}.log").write_text(log)
        mods, total = parse(log)
        res["flat" if flat else "hier"] = dict(modules=mods, total=total)
    res.update(rev=a.rev, src=a.src, defines=a.define, lib=LIB.name)
    (work / "area.json").write_text(json.dumps(res, indent=1))
    h = res["hier"]["modules"]
    print(f"flat total {res['flat']['total']:.1f} um2; hierarchical total {res['hier']['total']:.1f} um2")
    for k, v in sorted(h.items(), key=lambda kv: -(kv[1]['area'] or 0)):
        print(f"  {k:40s} {v['area'] or 0:10.1f} um2  {v['cells'] or 0:6d} cells")


if __name__ == "__main__":
    main()
