# SPDX-License-Identifier: Apache-2.0
"""Build paper/data/dse.csv: hardened designs (metrics from their CI artifacts) and modelled options
(calibrated throughput model). Every value is read from a named file; nothing is typed in by hand except
the identifiers (repo, branch, commit, run ID) and the design parameters R, m, re-open/header SCK.

  python tools/dse/build_dse.py --art ../ci-artifacts --model paper/data/throughput_model.json \
         --power ../runs/power_ci_47942179088 [--extra name=dir:repo:branch:commit:run:R:m ...] > paper/data/dse.csv
"""
import argparse
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

HARDENED = [  # variant, artifact dir, repo, branch, commit, run, tiles, R, m, reopen, ram_hdr, model label, status
    ("v1 (TMAC)", "v1_signoff-v7_run40570454913", "tt-ternary-mac", "eval/4x5-acc24-v3b (tag signoff-v7=613be60)",
     "17c1460", "40570454913", "2x2", 4, "", "", "", "v1 (SPI only, R=4)", "historical: signed off (owner's rule, slew residual)"),
    ("A (TMAC2, flash weights)", "A_signoff-a_run40677816085", "tt-ternary-mac-v2", "main (tag signoff-a=d180bca)",
     "bf91db5", "40677816085", "2x2", 4, "", 40, "", "A (LOAD_FC, R=4)", "historical: signed off (5 slew, 2 fanout residuals accepted)"),
    ("B (TMAC2B, 8 rows) main", "B_main_run41295299103", "tt-ternary-mac-v2b", "main", "d5b47f4", "41295299103",
     "3x2", 8, "", 40, "", "B-like (LOAD_FC, R=8)", "historical: explored (stopped)"),
    ("B lrc2 (calibrated LAYERS_RC)", "B_lrc2_run41309116865", "tt-ternary-mac-v2b", "eval/lrc2", "91672c5",
     "41309116865", "3x2", 8, "", 40, "", "B-like (LOAD_FC, R=8)", "historical: explored (stopped)"),
    ("B final", "B_final_run41316591374", "tt-ternary-mac-v2b", "eval/final", "4e6bbc3", "41316591374", "3x2", 8,
     "", 40, "", "B-like (LOAD_FC, R=8)", "historical: explored (stopped)"),
    ("C (TMAC2C, PSRAM activations)", "C_signoff-c_run41912700855", "tt-ternary-mac-v2c", "main (tag signoff-c)",
     "debe305", "41912700855", "2x2", 4, 2, 40, 20, "C as signed off (6Bh, SPI RAM, m=2, R=4)", "signed off (C standard), not fabricated"),
]
MODELLED = [  # label in throughput_model.json, R, m, reopen, header
    ("O2 EBh re-open (20 SCK)", 4, 2, 20, 20),
    ("O3 QPI RAM header (14 SCK)", 4, 2, 40, 14),
    ("O2+O3", 4, 2, 20, 14),
    ("m=3", 4, 3, 40, 20), ("m=4", 4, 4, 40, 20), ("m=7", 4, 7, 40, 20),
    ("m=4 + O2", 4, 4, 20, 20),
    ("R=8 (3x2), m=2", 8, 2, 40, 20),
    ("R=8, m=4, O2", 8, 4, 20, 20),
]
COLS = ["variant", "repo", "branch", "commit", "ci_run", "tiles", "die_um2", "stdcell_um2", "util", "gpl_util_pct",
        "setup_ws_ns", "setup_corner", "hold_ws_ns", "hold_corner", "skew_setup_worst_ns", "skew_setup_worst_corner",
        "slew_vio", "cap_vio", "fanout_vio", "drc_magic", "drc_route", "lvs", "antenna_nets",
        "power_vectorless_nom_tt_mW", "power_vectorless_flow_max_mW", "power_vcd_tt_mW", "power_vcd_source",
        "power_arun_tt_mW", "pj_per_mac_incl_bus_wait", "pj_per_mac_arun_windows",
        "R", "m", "flash_reopen_sck", "ram_header_sck",
        "s_per_token_sck25MHz", "s_per_token_sck12_5MHz", "chip_s_25", "host_s_25", "status"]


def model_rows(model):
    by = {}
    for r in model["rows"]:
        by.setdefault(r["label"], {})[r.get("div")] = r
    return by


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--art", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--power", required=True)
    ap.add_argument("--power-for", action="append", default=[],
                    help="variant=power_ci_dir:run_id (activity-based power of that variant's own netlist)")
    ap.add_argument("--partial", action="append", default=[],
                    help="a hardening run that left no artifacts: variant=repo:branch:commit:run:R:m:reopen:hdr:"
                         "gpl_util_pct:status:model label (values read from its CI job log)")
    ap.add_argument("--extra", action="append", default=[],
                    help="variant=artifact_dir:repo:branch:commit:run:R:m:reopen:hdr:status (hardened later)")
    a = ap.parse_args()
    model = model_rows(json.loads(Path(a.model).read_text()))
    pw = {}
    for mode in ("unit", "sdf"):
        f = Path(a.power) / f"power-{mode}" / "power_summary.json"
        if f.exists():
            pw[mode] = json.loads(f.read_text())["corners"]["tt"]["vcd"]["total_W"]
    rows = []
    hardened = list(HARDENED)
    for e in a.extra:
        name, rest = e.split("=", 1)
        f = re.split(r":(?! )", rest)        # ": " (colon + space) may appear inside the status text
        d, repo, br, com, run, R, m, ro, hd, st = f[:10]
        # optional 11th field: the throughput-model label for this row (default: C's, cycle-identical)
        # ("none": leave the throughput columns blank, e.g. for a clock the model does not cover)
        lab = f[10] if len(f) > 10 else "C as signed off (6Bh, SPI RAM, m=2, R=4)"
        info = Path(a.art) / d / "tt_submission/info.yaml"
        tm = re.search(r'tiles:\s*"(\dx\d)"', info.read_text()) if info.exists() else None
        hardened.append((name, d, repo, br, com, run, tm.group(1) if tm else "2x2", int(R), int(m), int(ro),
                         int(hd), lab, st))
    for (v, d, repo, br, com, run, tiles, R, m, ro, hd, lab, st) in hardened:
        met = json.loads(subprocess.run([sys.executable, str(HERE / "flow_metrics.py"),
                                         str(Path(a.art) / d / "GDS_logs/runs/wokwi")],
                                        capture_output=True, text=True, check=True).stdout)
        row = dict(variant=v, repo=repo, branch=br, commit=com, ci_run=run, tiles=tiles, R=R, m=m,
                   flash_reopen_sck=ro, ram_header_sck=hd, status=st, **{k: met[k] for k in met if k in COLS})
        row["power_vectorless_nom_tt_mW"] = round(met["power_vectorless_nom_tt_W"] * 1e3, 3)
        row["power_vectorless_flow_max_mW"] = round(met["power_vectorless_flow_max_W"] * 1e3, 3)
        pf = dict(e.split("=", 1) for e in a.power_for)
        if v in pf:
            pdir, prun = pf[v].rsplit(":", 1)
            sm = json.loads((Path(pdir) / "power-sdf" / "power_summary.json").read_text())["corners"]["tt"]
            row["power_vcd_tt_mW"] = round(sm["vcd"]["total_W"] * 1e3, 3)
            row["power_arun_tt_mW"] = round(sm["saif_busy"]["total_W"] * 1e3, 3)
            row["pj_per_mac_incl_bus_wait"] = round(sm["vcd"]["energy_per_mac_incl_bus_wait_J"] * 1e12, 1)
            row["pj_per_mac_arun_windows"] = round(sm["saif_busy"]["energy_per_mac_arun_windows_J"] * 1e12, 1)
            row["power_vcd_source"] = f"OpenSTA, VCD/SAIF of its own SDF nom_tt GL TriLM run (CI {prun})"
        elif v.startswith("C (") and pw:
            row["power_vcd_tt_mW"] = round(pw.get("sdf", pw.get("unit")) * 1e3, 3)
            row["power_vcd_source"] = "OpenSTA, VCD of SDF nom_tt GL TriLM run (CI 47942179088)"
        if lab and lab in model:
            r25, r12 = model[lab].get(0) or model[lab].get(1), model[lab].get(1)
            if lab.startswith(("A ", "B-like", "v1 ")):
                row["s_per_token_sck12_5MHz"] = r12["seconds"]
                row["s_per_token_sck25MHz"] = r12["seconds"]        # host-SPI bound: SCK does not matter
            else:
                row.update(s_per_token_sck25MHz=r25["seconds"], s_per_token_sck12_5MHz=r12["seconds"],
                           chip_s_25=r25["chip_s"], host_s_25=r25["host_s"])
        rows.append(row)
    for e in a.partial:
        name, rest = e.split("=", 1)
        repo, br, com, run, R, m, ro, hd, gpl, st, lab = rest.split(":")
        row = dict(variant=name, repo=repo, branch=br, commit=com, ci_run=run, tiles="2x2", R=int(R), m=int(m),
                   flash_reopen_sck=int(ro), ram_header_sck=int(hd), gpl_util_pct=float(gpl), status=st)
        if lab in model:
            row.update(s_per_token_sck25MHz=model[lab][0]["seconds"], s_per_token_sck12_5MHz=model[lab][1]["seconds"],
                       chip_s_25=model[lab][0]["chip_s"], host_s_25=model[lab][0]["host_s"])
        rows.append(row)
    for lab, R, m, ro, hd in MODELLED:
        r25, r12 = model[lab][0], model[lab][1]
        rows.append(dict(variant=lab, repo="tt-ternary-mac-v2c", branch="(model only)", R=R, m=m,
                         flash_reopen_sck=ro, ram_header_sck=hd, s_per_token_sck25MHz=r25["seconds"],
                         s_per_token_sck12_5MHz=r12["seconds"], chip_s_25=r25["chip_s"], host_s_25=r25["host_s"],
                         status="modelled [CALCULATED], gaps calibrated at m=2 R=4 (extrapolated)"))
    w = csv.DictWriter(sys.stdout, fieldnames=COLS, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows(rows)


if __name__ == "__main__":
    main()
