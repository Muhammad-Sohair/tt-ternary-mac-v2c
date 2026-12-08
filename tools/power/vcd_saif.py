# SPDX-License-Identifier: Apache-2.0
"""Split a VCD's activity by a window signal and write it as SAIF files for OpenSTA (read_saif).

The power VCD (tools/power/run_power.sh) spans whole TriLM row groups: the ARUN that streams weights
and activations and updates the array, plus the host's SPI traffic (ASTAT polls, READ_RAW/READ_ACC
readout). To report power over the compute windows only, this script accumulates, for every dumped
1-bit signal (vectors are split into bits), the SAIF durations T0/T1/TX and the toggle count TC
separately for

  busy : the time the window signal is active (default: any bit of tb.user_project's x_state is 1,
         i.e. the RAM/ARUN sequencer is not idle; x_state survives synthesis by name),
  rest : the rest of the dump,
  all  : the whole dump (a check: OpenSTA on all.saif must reproduce the read_vcd report),

and writes <out>/{busy,rest,all}.saif with the VCD's scope hierarchy, plus <out>/windows.json
(durations and the number of busy windows). Cutting the time axis this way needs no splicing: each
interval is accounted exactly where it lies. A toggle at time t is counted in the window that is
active just before t.

usage: python vcd_saif.py <in.vcd> <out_dir> [--scope tb.user_project] [--window x_state]
"""
import argparse
import json
import re
from pathlib import Path


def bitname(name, width, msb, lsb, i):
    """SAIF net name of bit i (0 = lsb) of a VCD var; [ ] escaped as SAIF requires."""
    base = name[1:] if name.startswith("\\") else name
    if width == 1 and msb is None:
        return base.replace("[", "\\[").replace("]", "\\]")
    idx = lsb + i if msb >= lsb else lsb - i
    return f"{base}\\[{idx}\\]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vcd")
    ap.add_argument("out")
    ap.add_argument("--scope", default="tb.user_project")
    ap.add_argument("--window", default="x_state", help="signal base name in --scope; active if any bit is 1")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    f = open(a.vcd, "r", encoding="ascii", errors="replace")
    scope = []
    vars_ = {}            # id -> list of (scope tuple, name, width, msb, lsb)
    timescale = "1 ps"
    in_ts = False
    for line in f:
        s = line.strip()
        if in_ts:
            if s.startswith("$end"):
                in_ts = False
            elif s:
                timescale = s
            continue
        if s.startswith("$timescale"):
            body = s[len("$timescale"):].replace("$end", "").strip()
            if body:
                timescale = body
            else:
                in_ts = True
        elif s.startswith("$scope"):
            scope.append(s.split()[2])
        elif s.startswith("$upscope"):
            scope.pop()
        elif s.startswith("$var"):
            p = s.split()
            width, code, name = int(p[2]), p[3], p[4]
            msb = lsb = None
            rng = p[5] if len(p) > 6 and p[5].startswith("[") else None
            m = re.match(r"\[(\d+)(?::(\d+))?\]", rng) if rng else None
            if m:
                msb = int(m.group(1))
                lsb = int(m.group(2)) if m.group(2) is not None else msb
            vars_.setdefault(code, []).append((tuple(scope), name, width, msb, lsb))
        elif s.startswith("$enddefinitions"):
            break
    m = re.match(r"(\d+)\s*([a-z]+)", timescale.replace(" ", " "))
    ts_num, ts_unit = (int(m.group(1)), m.group(2)) if m else (1, "ps")

    want = tuple(a.scope.split("."))
    # window signal: every var in the scope whose base name is --window (x_state or \x_state[k])
    win_codes = set()
    for code, lst in vars_.items():
        for (sc, name, *_r) in lst:
            base = (name[1:] if name.startswith("\\") else name).split("[")[0]
            if sc == want and base == a.window:
                win_codes.add(code)
    if not win_codes:
        raise SystemExit(f"window signal {a.window} not found in scope {a.scope}")

    width_of = {c: lst[0][2] for c, lst in vars_.items()}
    val = {c: "x" * width_of[c] for c in vars_}
    # per code: per bit accumulators [T0,T1,TX,TC] for busy and rest, and the window clock at last change
    acc_b = {c: [[0, 0, 0, 0] for _ in range(width_of[c])] for c in vars_}
    acc_r = {c: [[0, 0, 0, 0] for _ in range(width_of[c])] for c in vars_}
    last_wb = {c: 0 for c in vars_}       # busy-time integral when the code last changed
    last_t = {c: 0 for c in vars_}
    # busy-time integral W(t): active-window time accumulated up to t
    W, W_t, active = 0, 0, False
    n_windows = 0
    t = 0

    def Wat(tt):
        return W + (tt - W_t if active else 0)

    def flush(code, tt):
        """Account the interval [last_t, tt) of `code` at its current value."""
        wb = Wat(tt)
        dt_b = wb - last_wb[code]
        dt_r = (tt - last_t[code]) - dt_b
        v = val[code]
        n = len(v)
        for i in range(n):
            ch = v[n - 1 - i]                          # i = 0 is the lsb (rightmost char)
            k = 0 if ch == "0" else 1 if ch == "1" else 2
            acc_b[code][i][k] += dt_b
            acc_r[code][i][k] += dt_r
        last_wb[code], last_t[code] = wb, tt

    def change(code, new, tt):
        new = new.lower()
        n = width_of[code]
        if len(new) < n:                               # VCD left-extension rules
            pad = new[0] if new[0] in "xz" else "0"
            new = pad * (n - len(new)) + new
        flush(code, tt)
        old = val[code]
        acc = acc_b if active else acc_r
        for i in range(n):
            o, nw = old[n - 1 - i], new[n - 1 - i]
            if o != nw and o in "01" and nw in "01":
                acc[code][i][3] += 1
        val[code] = new

    def win_now():
        return any("1" in val[c] for c in win_codes)

    pend_win = False
    for line in f:
        if not line or line[0] in "\n$":
            continue
        c0 = line[0]
        if c0 == "#":
            nt = int(line[1:])
            if pend_win:
                pass
            t = nt
            continue
        if c0 in "01xXzZ":
            code, v = line[1:].strip(), c0
        elif c0 in "bB":
            v, code = line[1:].split()
        else:                                          # real values (r...) are not used
            continue
        if code not in vars_:
            continue
        change(code, v, t)
        if code in win_codes:
            now = win_now()
            if now != active:
                W, W_t = Wat(t), t
                active = now
                if now:
                    n_windows += 1
    t_end = t
    for c in vars_:
        flush(c, t_end)
    busy_total = Wat(t_end)

    # hierarchy for SAIF: scope tuple -> list of (net name, stats)
    def write(fname, pick, duration):
        tree = {}
        for code, lst in vars_.items():
            for (sc, name, width, msb, lsb) in lst:
                for i in range(width):
                    T0, T1, TX, TC = pick(code)[i]
                    if msb is None and width == 1:            # scalar (escaped names keep their [k])
                        nm = bitname(name, 1, None, None, 0)
                    else:
                        nm = bitname(name, width, msb if msb is not None else width - 1,
                                     lsb if lsb is not None else 0, i)
                    tree.setdefault(sc, []).append((nm, T0, T1, TX, TC))
        lines = ["(SAIFILE", '(SAIFVERSION "2.0")', '(DIRECTION "backward")', '(DESIGN "")',
                 '(DATE "")', '(VENDOR "")', '(PROGRAM_NAME "vcd_saif.py")', '(VERSION "1")',
                 "(DIVIDER / )", f"(TIMESCALE {ts_num} {ts_unit})", f"(DURATION {duration})"]
        # nested INSTANCE blocks in scope order
        scopes = sorted(tree)
        allsc = set()
        for sc in scopes:
            for k in range(1, len(sc) + 1):
                allsc.add(sc[:k])
        children = {}
        for sc in allsc:
            children.setdefault(sc[:-1], []).append(sc)

        def emit(sc, depth):
            ind = " " * depth
            lines.append(f"{ind}(INSTANCE {sc[-1]}")
            nets = tree.get(sc, [])
            if nets:
                lines.append(f"{ind} (NET")
                for (nm, T0, T1, TX, TC) in nets:
                    lines.append(f"{ind}  ({nm} (T0 {T0}) (T1 {T1}) (TX {TX}) (TC {TC}) (IG 0))")
                lines.append(f"{ind} )")
            for ch in sorted(children.get(sc, [])):
                emit(ch, depth + 1)
            lines.append(f"{ind})")
        for top in sorted(children.get((), [])):
            emit(top, 1)
        lines.append(")")
        (out / fname).write_text("\n".join(lines) + "\n", encoding="ascii")

    write("busy.saif", lambda c: acc_b[c], busy_total)
    write("rest.saif", lambda c: acc_r[c], t_end - busy_total)
    write("all.saif", lambda c: [[b[k] + r[k] for k in range(4)] for b, r in zip(acc_b[c], acc_r[c])], t_end)
    info = dict(timescale=f"{ts_num} {ts_unit}", span=t_end, busy=busy_total, rest=t_end - busy_total,
                busy_windows=n_windows, window_signal=f"{a.scope}.{a.window}", window_codes=len(win_codes),
                signals=sum(len(l) for l in vars_.values()))
    (out / "windows.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info))


if __name__ == "__main__":
    main()
