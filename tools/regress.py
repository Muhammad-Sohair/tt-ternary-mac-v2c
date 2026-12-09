# SPDX-License-Identifier: Apache-2.0
"""Regression batch for TMAC2C: RTL, unit-delay gate level, SDF gate level, post-reset X scan, mutation.

Every job runs in its own clean copy of the committed tree (`git archive <rev>`), so jobs can run in
parallel and mutation (which edits src/ in place) cannot touch anything else. Results go to
<out>/summary.csv and summary.json: pass counts from each job's results.xml, the cocotb summary line
(simulated ns, real s), wall time, and for SDF jobs the count of "SDF ERROR"/"SDF WARNING" lines.

Run from Git Bash with the venv's Scripts and Icarus (C:/msys64/ucrt64/bin) on PATH and PDK_ROOT set
(see tools/simenv.sh):

  python -u tools/regress.py --out ../runs/p2a --netlist <netlist.v> --sdf-dir <56-openroad-stapostpnr>
         [--rev HEAD] [--jobs 10] [--only rtl_test_c,gl_test] [--mut-shards 4]

Wall times are measured with the other jobs of the batch running in parallel (--jobs); they are not
single-job times.
"""
import argparse
import concurrent.futures as cf
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORNERS = ("max_ss_100C_1v60", "min_ff_n40C_1v95", "nom_tt_025C_1v80")


def job_list_trilm(gl_groups):
    """Phase 2B: the TriLM projection. Full matrix at RTL; gl_groups row groups at gate level."""
    T = dict(module="test_trilm")
    J = []
    for name, filt in (("c_div4", "test_trilm_projection_c$"), ("c_div2", "test_trilm_projection_c_div2"),
                       ("c_div8", "test_trilm_projection_c_div8"), ("a_div4", "test_trilm_projection_a_loadfc"),
                       ("c_down", "test_trilm_down_proj_c")):
        J.append(dict(T, name=f"rtl_trilm_{name}", level="rtl", env={"COCOTB_TEST_FILTER": filt}))
    g = {"TRILM_GROUPS": str(gl_groups)}
    J.append(dict(T, name=f"gl_trilm_c_div4_g{gl_groups}", level="gl",
                  env=dict(g, COCOTB_TEST_FILTER="test_trilm_projection_c$")))
    for c in ("max_ss_100C_1v60", "min_ff_n40C_1v95"):
        J.append(dict(T, name=f"sdf_{c[:6]}_trilm_c_div4_g{gl_groups}", level="sdf", corner=c,
                      env=dict(g, GATES="yes", COCOTB_TEST_FILTER="test_trilm_projection_c$")))
    return J


def job_list(mut_shards):
    J = []
    for m in ("test", "test_c", "test_float", "test_devkit", "test_devkit_c", "test_reset"):
        J.append(dict(name=f"rtl_{m}", level="rtl", module=m))
    J.append(dict(name="gl_test", level="gl", module="test", env={"TMAC_GL_SLOW": "1"}))
    for m in ("test_c", "test_float", "test_reset", "test_xscan"):
        J.append(dict(name=f"gl_{m}", level="gl", module=m))
    for c in CORNERS:
        # v2c_06 §2: A's test.py under SDF without GATES=yes (its RTL-sized workload);
        # test_c / test_float with GATES=yes (the GL mode CI uses)
        J.append(dict(name=f"sdf_{c[:6]}_test", level="sdf", corner=c, module="test", env={}))
        for m in ("test_c", "test_float"):
            J.append(dict(name=f"sdf_{c[:6]}_{m}", level="sdf", corner=c, module=m, env={"GATES": "yes"}))
    for k in range(mut_shards):
        J.append(dict(name=f"mut_{k}", level="mut", shard=k, shards=mut_shards))
    return J


def export_tree(rev, dst):
    data = subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar", rev],
                          capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        t.extractall(dst, filter="data")


def summary_line(log):
    m = re.search(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+) SKIP=(\d+)\s+([\d.]+)\s+([\d.]+)", log)
    if not m:
        return {}
    t, p, f, s, sim_ns, real_s = m.groups()
    return dict(tests=int(t), passed=int(p), failed=int(f), skipped=int(s),
                sim_ns=float(sim_ns), real_s=float(real_s))


def results_xml(path):
    if not path.exists():
        return {}
    root = ET.parse(path).getroot()
    cases = root.findall(".//testcase")
    fails = [c.get("name") for c in cases if c.find("failure") is not None or c.find("error") is not None]
    skips = [c.get("name") for c in cases if c.find("skipped") is not None]
    return dict(xml_tests=len(cases), xml_failed=fails, xml_skipped=skips)


def run_job(j, a):
    wd = Path(a.out) / "work" / j["name"]
    if wd.exists():
        shutil.rmtree(wd)
    wd.mkdir(parents=True)
    export_tree(a.rev, wd)
    env = dict(os.environ)
    env.update(j.get("env", {}))
    # Private TEMP per job. Icarus vvp's FST writer creates its scratch files in %TEMP%; when many vvp
    # processes start at once in a shared %TEMP% they collide, fstWriterCreate fails ("FST Error: ...
    # Unable to open tb.fst for output") and vvp ends the run at 0 ns, so every test of that job fails
    # with SimFailure. Reproduced 8 Dec: 33 of 960 parallel starts with a shared TEMP, 0 of 720 with a
    # private one (notes/v2c_07, "parallel-load crash"). It never turns a failing test into a pass.
    tmp = wd / "tmp"
    tmp.mkdir()
    env["TMP"] = env["TEMP"] = str(tmp)
    log_path = Path(a.out) / f"{j['name']}.log"
    t0 = time.time()
    rec = dict(name=j["name"], level=j["level"], module=j.get("module", "mutate_c"),
               corner=j.get("corner", ""), rev=a.rev)
    if j["level"] == "mut":
        n = len(re.findall(r'^\s*\("', (wd / "test/mutate_c.py").read_text(), re.M))
        idx = [str(i) for i in range(n) if i % j["shards"] == j["shard"]]
        env["PWD"] = str(wd / "test").replace("\\", "/")
        p = subprocess.run([sys.executable, "-u", "mutate_c.py"] + idx, cwd=wd / "test", env=env,
                           capture_output=True, text=True)
        log = p.stdout + p.stderr
        rec.update(mutants=idx, caught=log.count("] CAUGHT"), survived=log.count("] SURVIVED"),
                   survivors=re.findall(r"\[\s*(\d+)\] SURVIVED: (.*)", log))
    else:
        tdir = wd / "test"
        args = ["mingw32-make", f"COCOTB_TEST_MODULES={j['module']}"]
        if j["level"] == "gl":
            shutil.copy(a.netlist, tdir / "gate_level_netlist.v")
            args.append("GATES=yes")
        elif j["level"] == "sdf":
            tdir = wd / "test" / "sdf"
            shutil.copy(a.netlist, tdir / "gate_level_netlist.v")
            (tdir / "corners").mkdir(exist_ok=True)
            sdf = Path(a.sdf_dir) / j["corner"] / f"tt_um_msohair_tmac2c__{j['corner']}.sdf"
            shutil.copy(sdf, tdir / "corners" / f"{j['corner']}.sdf")
            lib = Path(env["PDK_ROOT"]) / "sky130A/libs.ref/sky130_fd_sc_hd/verilog/sky130_fd_sc_hd.v"
            pre = subprocess.run([sys.executable, "patch_lib.py", str(lib)], cwd=tdir, capture_output=True, text=True)
            pre2 = subprocess.run([sys.executable, "fold_ic.py", f"corners/{j['corner']}.sdf",
                                   f"corners/{j['corner']}_folded.sdf"], cwd=tdir, capture_output=True, text=True)
            # escaped hierarchical cell names (O4's FA/HA tree) -> plain names, or Icarus skips their SDF
            pre3 = subprocess.run([sys.executable, str(ROOT / "tools" / "sdf_flat_names.py"), "gate_level_netlist.v",
                                   f"corners/{j['corner']}_folded.sdf"], cwd=tdir, capture_output=True, text=True)
            rec["sdf_prep"] = (pre.stdout + pre2.stdout + pre3.stdout + pre3.stderr).strip().replace("\n", " | ")[:400]
            for f in (wd / "test").glob("*.py"):
                shutil.copy(f, tdir / f.name)
            args.append(f"CORNER={j['corner']}")
            if env.get("GATES") == "yes":
                args.append("GATES=yes")
        if env.get("TMAC_GL_SLOW"):
            args.append("TMAC_GL_SLOW=1")
        env["PWD"] = str(tdir).replace("\\", "/")
        p = subprocess.run(args, cwd=tdir, env=env, capture_output=True, text=True)
        log = p.stdout + p.stderr
        rec.update(summary_line(log))
        rec.update(results_xml(tdir / "results.xml"))
        if j["level"] == "sdf":
            rec["sdf_errors"] = len(re.findall(r"SDF ERROR", log))
            rec["sdf_warnings"] = len(re.findall(r"SDF WARNING", log))
            if rec["sdf_errors"] or rec["sdf_warnings"]:
                # an un-annotated cell simulates without its delays: the run does not count as SDF evidence
                rec["error"] = (rec.get("error", "") + f" SDF not fully annotated ({rec['sdf_errors']} errors, "
                                f"{rec['sdf_warnings']} warnings)").strip()
        if j["module"] == "test_xscan" and (tdir / "xscan_report.json").exists():
            r = json.loads((tdir / "xscan_report.json").read_text())
            rec.update(xscan_nets=r["nets"], xscan_first_x=r["first_x_cycle"], netlist_md5=r.get("netlist_md5"))
        for f in list(tdir.glob("trilm_result_*.json")) + list(tdir.glob("xscan_report.json")):
            shutil.copy(f, Path(a.out) / f"{j['name']}__{f.name}")
            if f.name.startswith("trilm_result_"):
                r = json.loads(f.read_text())
                rec.update(trilm_outputs=r["outputs_checked"], trilm_cos=r["dequant"]["cosine"],
                           trilm_clk=r["total"]["clk"])
    rec["make_rc"] = p.returncode
    if "FST Error" in log or "Unable to open" in log:
        rec["error"] = (rec.get("error", "") + " simulator infrastructure: FST writer failed to open").strip()
    rec["wall_s"] = round(time.time() - t0, 1)
    log_path.write_text(log, encoding="utf-8")
    if not a.keep:
        shutil.rmtree(wd, ignore_errors=True)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--netlist", required=True)
    ap.add_argument("--sdf-dir", required=True)
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("--jobs", type=int, default=10)
    ap.add_argument("--only", default="")
    ap.add_argument("--mut-shards", type=int, default=4)
    ap.add_argument("--keep", action="store_true", help="keep the work copies")
    ap.add_argument("--set", default="p2a", choices=("p2a", "trilm"), help="p2a: regression; trilm: Phase 2B")
    ap.add_argument("--gl-groups", type=int, default=8)
    ap.add_argument("--env", action="append", default=[], help="KEY=VAL added to every job (e.g. TRILM_EBH=1)")
    ap.add_argument("--extra-module", action="append", default=[],
                    help="a variant's own test module (e.g. test_cg): adds rtl_, gl_ and sdf_<corner>_ jobs for it")
    a = ap.parse_args()
    a.out, a.netlist, a.sdf_dir = (str(Path(p).resolve()) for p in (a.out, a.netlist, a.sdf_dir))
    Path(a.out).mkdir(parents=True, exist_ok=True)
    jobs = job_list(a.mut_shards) if a.set == "p2a" else job_list_trilm(a.gl_groups)
    for m in a.extra_module:
        jobs.append(dict(name=f"rtl_{m}", level="rtl", module=m))
        jobs.append(dict(name=f"gl_{m}", level="gl", module=m))
        for c in CORNERS:
            jobs.append(dict(name=f"sdf_{c[:6]}_{m}", level="sdf", corner=c, module=m, env={"GATES": "yes"}))
    if a.only:
        keep = set(a.only.split(","))
        jobs = [j for j in jobs if j["name"] in keep]
    extra_env = dict(e.split("=", 1) for e in a.env)
    for j in jobs:
        j["env"] = {**j.get("env", {}), **extra_env}
    rev = subprocess.run(["git", "-C", str(ROOT), "rev-parse", a.rev], capture_output=True, text=True).stdout.strip()
    a.rev = rev
    print(f"rev {rev}, {len(jobs)} jobs, {a.jobs} in parallel, netlist {a.netlist}, env {extra_env}", flush=True)
    recs = []
    with cf.ThreadPoolExecutor(max_workers=a.jobs) as ex:
        futs = {ex.submit(run_job, j, a): j for j in jobs}
        for f in cf.as_completed(futs):
            try:
                r = f.result()
            except Exception as e:  # report, never hide
                r = dict(name=futs[f]["name"], error=repr(e))
            recs.append(r)
            short = {k: r.get(k) for k in ("passed", "failed", "skipped", "tests", "caught", "survived",
                                            "sdf_errors", "xscan_first_x", "wall_s", "error") if k in r}
            print(f"{time.strftime('%H:%M:%S')} done {r['name']}: {short}", flush=True)
    recs.sort(key=lambda r: r["name"])
    (Path(a.out) / "summary.json").write_text(json.dumps(recs, indent=1, default=str))
    cols = ["name", "level", "module", "corner", "tests", "passed", "failed", "skipped", "caught", "survived",
            "sdf_errors", "sdf_warnings", "xscan_first_x", "trilm_outputs", "trilm_cos", "trilm_clk", "sim_ns", "real_s", "wall_s", "make_rc", "rev", "error"]
    with open(Path(a.out) / "summary.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(recs)
    print("ALL DONE", flush=True)


if __name__ == "__main__":
    main()
