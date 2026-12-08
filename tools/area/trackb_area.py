# SPDX-License-Identifier: Apache-2.0
"""Track B area model (no CI): Yosys (yowasp-yosys, sky130_fd_sc_hd tt) on the baseline O4+O2 RTL
(opt/flash-ebh 10fe28e) at ROWS = 4 and 8, the K-byte activation buffer (tools/area/vbuf_size.v, latches)
at K = 512 and 1280, and the m = 3 / m = 4 deltas from the earlier runs (runs/area/m3, m4).

Final std-cell area is estimated as Yosys area x the O4+O2 ratio (sign-off 54,504.8 um2 / Yosys 36,642.6
um2 = 1.487); for the latch array also x 1.25 (a regular array needs less buffering: [ESTIMATE]).
Core areas: 2x2 72,564.6 um2 (O4+O2), 3x2 110,874 um2 (B, run 41309116865); 4x2 and 6x2 are scaled per
tile column from 3x2 [ESTIMATE]. Utilisation = estimated std-cell area / core area; the C standard's
stop rule is ~78 %.

  ../venv-eda/Scripts/python tools/area/trackb_area.py > paper/data/trackb_area.json
"""
import io
import json
import re
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
WORK = ROOT.parent / "runs/area/trackb"
LIB = Path(r"E:/extras/portfolio/ternary-silicon/pdk/ciel/sky130/versions/8afc8346a57fe1ab7934ba5a6056ea8b43078e71"
           "/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib")
YOSYS = Path(sys.executable).parent / "yowasp-yosys.exe"
BASE = "10fe28e"
RATIO = 54504.8 / 36642.6432
CORE = {"2x2": 72564.6, "3x2": 110874.0}
CORE["4x2"] = CORE["3x2"] / 3 * 4
CORE["6x2"] = CORE["3x2"] * 2
DLXTP, ISOLATCH = 15.0144, 13.7632       # sky130_fd_sc_hd__dlxtp_1 vs the lpflow latch Yosys picks


def yosys(tag, reads, top, params):
    chp = " ".join(f"-set {k} {v}" for k, v in params.items())
    ys = "read_liberty -lib tt.lib\n" + "".join(f"read_verilog -sv {f}\n" for f in reads) + (
        f"chparam {chp} {top}\n" if params else "") + f"""hierarchy -check -top {top}
synth -top {top} -flatten
dfflibmap -liberty tt.lib
abc -liberty tt.lib -D 20000
opt_clean -purge
stat -liberty tt.lib
"""
    (WORK / f"{tag}.ys").write_text(ys)
    p = subprocess.run([str(YOSYS), "-q", "-l", f"{tag}.log", f"{tag}.ys"], cwd=WORK, capture_output=True, text=True)
    log = (WORK / f"{tag}.log").read_text(errors="replace")
    if p.returncode:
        raise SystemExit(f"{tag}: yosys failed\n{p.stderr[-600:]}")
    sec = log.rsplit("Printing statistics", 1)[-1]
    area = float(re.findall(r"Chip area for module '.+?': ([\d.]+)", sec)[-1])
    latches = sum(int(n) for n in re.findall(r"^\s+(\d+)\s+\S+\s+sky130_fd_sc_hd__lpflow_inputisolatch_1", sec, re.M))
    return area, latches


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "tt.lib").write_bytes(LIB.read_bytes())
    data = subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar", BASE, "src"],
                          capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        t.extractall(WORK, filter="data")
    (WORK / "vbuf_size.v").write_bytes((ROOT / "tools/area/vbuf_size.v").read_bytes())
    src = sorted(f"src/{f.name}" for f in (WORK / "src").glob("*.v"))
    top = "tt_um_msohair_tmac2c"
    y = {}
    for r in (4, 8):
        y[f"R{r}"], _ = yosys(f"r{r}", src, top, {"ROWS": r})
    for k in (512, 1280):
        a, nl = yosys(f"vb{k}", ["vbuf_size.v"], "vbuf_size", {"K": k, "LATCH": 1})
        y[f"vbuf{k}"] = a + nl * (DLXTP - ISOLATCH)            # count latches as dlxtp_1
    prev = {t: json.loads((ROOT.parent / f"runs/area/{t}/area.json").read_text())["flat"]["total"]
            for t in ("o2_7590321", "m3", "m4")}
    dm3, dm4 = prev["m3"] - prev["o2_7590321"], prev["m4"] - prev["o2_7590321"]
    dm7 = dm4 + 3 * (dm4 - dm3)                                    # linear past m = 4 [ESTIMATE]

    def est(yarea, extra_regular=0.0):
        return yarea * RATIO + extra_regular * 1.25

    variants = [
        ("baseline O4+O2 (R = 4, m = 2)", est(y["R4"]), "2x2"),
        ("R = 4, m = 3", est(y["R4"] + dm3), "2x2"),
        ("R = 4, m = 4", est(y["R4"] + dm4), "2x2"),
        ("R = 4, m = 3", est(y["R4"] + dm3), "3x2"),
        ("R = 4, m = 4", est(y["R4"] + dm4), "3x2"),
        ("R = 4, m = 7", est(y["R4"] + dm7), "3x2"),
        ("R = 8, m = 2", est(y["R8"]), "3x2"),
        ("R = 8, m = 3", est(y["R8"] + dm3), "3x2"),
        ("R = 8, m = 4", est(y["R8"] + dm4), "3x2"),
        ("R = 8, m = 7", est(y["R8"] + dm7), "3x2"),
        ("R = 8, m = 7", est(y["R8"] + dm7), "4x2"),
        ("R = 4 + K = 512 latch buffer", est(y["R4"], y["vbuf512"]), "6x2"),
        ("R = 4 + K = 512 latch buffer (buffer x 1.487)", est(y["R4"] + y["vbuf512"]), "6x2"),
        ("R = 4 + K = 1280 latch buffer", est(y["R4"], y["vbuf1280"]), "6x2"),
    ]
    rows = [dict(variant=v, tiles=t, est_stdcell_um2=round(a), est_util_pct=round(100 * a / CORE[t], 1))
            for v, a, t in variants]
    out = dict(base=BASE, yosys_um2={k: round(v, 1) for k, v in y.items()}, m_deltas_um2=dict(m3=dm3, m4=dm4, m7=dm7),
               ratio_signoff_over_yosys=round(RATIO, 4), core_um2=CORE, rows=rows)
    print(json.dumps(out, indent=1))
    for r in rows:
        print(f"{r['variant']:<48} {r['tiles']}  {r['est_stdcell_um2']:>8} um2  {r['est_util_pct']:5.1f} %", file=sys.stderr)


if __name__ == "__main__":
    main()
