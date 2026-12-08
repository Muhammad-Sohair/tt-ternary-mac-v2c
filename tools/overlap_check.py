# SPDX-License-Identifier: Apache-2.0
"""Text-reuse check for the paper (IEEE CrossCheck stays under 30 %; the owner's rule: no single source
above ~5 %). The paper's prose (LaTeX commands, math, comments and the bibliography removed) is cut into
8-word shingles (lower case, punctuation stripped); every source document gets the fraction of the paper's
shingles it contains, and the overlapping runs are printed so they can be rewritten.

Sources: every Markdown file (*.md) in the given repository folders, plus any extra files (--extra,
e.g. text exports of the owner's FPGA paper drafts: .txt, .md, .tex, or .pdf via pypdf).

usage: python tools/overlap_check.py paper/main.tex [more.tex] --repos ../v1 ../v2 ... [--extra f.pdf]
       [--limit 5.0] [--show 3]
Exit code 1 if any source exceeds --limit percent.
"""
import argparse
import re
import sys
from pathlib import Path

N = 8


def tex_prose(s):
    s = re.sub(r"(?<!\\)%.*", "", s)                                     # comments
    s = re.sub(r"\\begin\{(equation|align|figure|table|tikzpicture|thebibliography)\*?\}.*?"
               r"\\end\{\1\*?\}", " ", s, flags=re.S)
    s = re.sub(r"\$[^$]*\$", " ", s)                                     # inline math
    s = re.sub(r"\\(cite|ref|label|url|eqref|includegraphics|input)\*?(\[[^\]]*\])?\{[^}]*\}", " ", s)
    s = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", " ", s)                   # remaining commands, keep args
    return re.sub(r"[{}~]", " ", s)


def words(s):
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", s.lower())


def shingles(ws):
    return {" ".join(ws[i:i + N]) for i in range(len(ws) - N + 1)}


def read_any(p):
    if p.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        return "\n".join((pg.extract_text() or "") for pg in PdfReader(str(p)).pages)
    t = p.read_text(encoding="utf-8", errors="replace")
    return tex_prose(t) if p.suffix.lower() == ".tex" else t


def runs(ws, hit):
    """Maximal word runs of the paper covered by shingles found in a source."""
    cov = [False] * len(ws)
    for i in range(len(ws) - N + 1):
        if " ".join(ws[i:i + N]) in hit:
            for k in range(i, i + N):
                cov[k] = True
    out, i = [], 0
    while i < len(ws):
        if cov[i]:
            j = i
            while j < len(ws) and cov[j]:
                j += 1
            out.append(" ".join(ws[i:j]))
            i = j
        else:
            i += 1
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paper", nargs="+")
    ap.add_argument("--repos", nargs="*", default=[])
    ap.add_argument("--extra", nargs="*", default=[])
    ap.add_argument("--limit", type=float, default=5.0)
    ap.add_argument("--show", type=int, default=3)
    a = ap.parse_args()
    text = " ".join(tex_prose(Path(p).read_text(encoding="utf-8", errors="replace")) for p in a.paper)
    pw = words(text)
    ps = shingles(pw)
    srcs = []
    for r in a.repos:
        srcs += [p for p in Path(r).rglob("*.md") if ".git" not in p.parts and "node_modules" not in p.parts]
    srcs += [Path(e) for e in a.extra]
    print(f"paper: {len(pw)} words, {len(ps)} shingles of {N} words; {len(srcs)} sources")
    worst, rows = 0.0, []
    for p in srcs:
        try:
            ss = shingles(words(read_any(p)))
        except Exception as e:                                           # unreadable source: report
            print(f"SKIP {p}: {e}")
            continue
        hit = ps & ss
        pct = 100.0 * len(hit) / max(1, len(ps))
        if hit:
            rows.append((pct, p, hit))
        worst = max(worst, pct)
    rows.sort(key=lambda r: -r[0])
    for pct, p, hit in rows:
        flag = "OVER" if pct > a.limit else "ok  "
        print(f"{flag} {pct:6.2f} %  {len(hit):5d} shingles  {p}")
        if pct > a.limit or a.show > 0:
            for run in sorted(runs(pw, hit), key=len, reverse=True)[: a.show]:
                print(f"        \"{run[:160]}{'...' if len(run) > 160 else ''}\"")
    union = set().union(*(h for _, _, h in rows)) if rows else set()
    print(f"all sources together: {100.0 * len(union) / max(1, len(ps)):.2f} % of the paper's shingles")
    print("overlap_check:", "FAIL" if worst > a.limit else "PASS", f"(worst single source {worst:.2f} %)")
    sys.exit(1 if worst > a.limit else 0)


if __name__ == "__main__":
    main()
