# SPDX-License-Identifier: Apache-2.0
"""Print chosen signals of a SymbiYosys trace VCD per time step (debug aid for formal/*.sby failures).
  python formal/vcdpeek.py <trace.vcd> <substring> [<substring> ...]"""
import sys


def main():
    path, pats = sys.argv[1], sys.argv[2:]
    ids, names, vals, rows, t = {}, {}, {}, [], None
    scope = []
    for line in open(path, encoding="utf-8", errors="replace"):
        w = line.split()
        if not w:
            continue
        if w[0] == "$scope":
            scope.append(w[2])
        elif w[0] == "$upscope":
            scope.pop()
        elif w[0] == "$var":
            full = ".".join(scope[1:] + [w[4]])
            if any(p in full for p in pats):
                ids.setdefault(w[3], []).append(full)
                names[full] = w[3]
        elif w[0].startswith("#"):
            if t is not None:
                rows.append((t, dict(vals)))
            t = int(w[0][1:])
        elif w[0][0] in "01xz" and len(w) == 1 and w[0][1:] in ids:
            vals[w[0][1:]] = w[0][0]
        elif w[0][0] == "b" and len(w) == 2 and w[1] in ids:
            vals[w[1]] = w[0][1:]
    if t is not None:
        rows.append((t, dict(vals)))
    cols = sorted(names)
    for t, v in rows:
        print(t, "  ".join(f"{c.split('.')[-1]}={_fmt(v.get(names[c], '?'))}" for c in cols))


def _fmt(b):
    return hex(int(b, 2)) if b and all(ch in "01" for ch in b) and len(b) > 4 else b


if __name__ == "__main__":
    main()
