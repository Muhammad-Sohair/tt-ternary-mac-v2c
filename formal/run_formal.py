# SPDX-License-Identifier: Apache-2.0
"""Track B item 3: prove the properties in formal/props_*.vh on the RTL in src/.

Engine: Yosys's built-in SAT solver, k-induction (`sat -tempinduct`), no external solver. rst_n is held low
for the first RESET steps from an arbitrary state; properties are checked from step SKIP on. Each property
group (P_*) is proved alone. A result is PROVEN only if Yosys reports the induction step proven; a failing
base case is a real counterexample (trace in the log); "induction failed at maxsteps" means not proven.

  python formal/run_formal.py [P_SELECT P_EBH ...] [--maxsteps N] [--yosys PATH]
Writes formal/out/<prop>.log and formal/out/results.json.
"""
import argparse
import json
import re
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
YOSYS = ROOT.parent / "venv-eda/Scripts/yowasp-yosys.exe"
SRC = ["tt_um_msohair_tmac2c.v", "tmac_core.v", "tmac_dot_csa.v", "tmac_bist.v", "spi_slave.v",
       "trit_decoder.v", "qspi_fetch.v", "psram_ctl.v"]
RESET, SKIP = 4, 6
PROPS = ["P_SELECT", "P_EBH", "P_TCEM"]


def script(prop, maxsteps, extra):
    reads = "\n".join(f"read_verilog -formal -D{prop} {' '.join('-D' + e for e in extra)} -I formal src/{f}"
                      for f in SRC)
    sets = " ".join(f"-set-at {i} rst_n 0" for i in range(1, RESET + 1))
    return f"""{reads}
read_verilog -formal formal/tmac_formal.v
prep -top tmac_formal
flatten
memory_map
async2sync
opt -fast
sat -tempinduct -prove-asserts -set-assumes {sets} -seq {SKIP} -maxsteps {maxsteps} -show-inputs
"""


def run(prop, maxsteps, yosys, extra):
    out = ROOT / "formal/out"
    out.mkdir(parents=True, exist_ok=True)
    ys = out / f"{prop}.ys"
    ys.write_text(script(prop, maxsteps, extra))
    t0 = time.time()
    # YoWASP (WebAssembly) sees only paths below the working directory: pass them relative
    p = subprocess.run([str(yosys), "-q", "-l", f"formal/out/{prop}.log", f"formal/out/{prop}.ys"], cwd=ROOT,
                       capture_output=True, text=True)
    log = (out / f"{prop}.log").read_text(errors="replace")
    base_ok = [int(n) for n in re.findall(r"Base case for induction length (\d+) proven", log)]
    if "Induction step proven: SUCCESS" in log:
        status = "PROVEN"
    elif re.search(r"model found for base case|base case.*FAIL|Base case.*failed", log, re.I):
        status = "FAILED: counterexample after reset (trace in log)"
    elif "Reached maximum number of time steps" in log:
        status = "NOT PROVEN: no counterexample in the bounded run, induction did not close"
    else:
        status = f"ERROR rc={p.returncode}"
    steps = re.findall(r"Trying induction with length (\d+)", log)
    return dict(prop=prop, status=status, induction_length=int(steps[-1]) if steps else None,
                bmc_steps_after_reset=max(base_ok) if base_ok else 0,
                maxsteps=maxsteps, seconds=round(time.time() - t0, 1), defines=extra, rc=p.returncode)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("props", nargs="*", default=PROPS)
    ap.add_argument("--maxsteps", type=int, default=25)
    ap.add_argument("--yosys", default=str(YOSYS))
    ap.add_argument("--define", action="append", default=[])
    a = ap.parse_args()
    res = [run(p, a.maxsteps, a.yosys, a.define) for p in a.props]
    path = ROOT / "formal/out/results.json"
    old = json.loads(path.read_text()) if path.exists() else {}
    old.update({r["prop"]: r for r in res})
    path.write_text(json.dumps(old, indent=1))
    for r in res:
        print(r)


if __name__ == "__main__":
    main()
