# SPDX-License-Identifier: Apache-2.0
"""Double-blind check for the paper: scan .tex/.bib sources and the compiled PDF (text and metadata) for
anything that identifies the authors or the repositories.

Forbidden terms are built at run time, so the identities are not written into this file:
  - git config user.name (each word of 3+ letters, and the full name) and user.email (and its local part),
  - the GitHub owner of the 'origin' remote and the remote URL itself,
  - fixed project identifiers: the design's internal names, the top-module prefix, repository names,
  - phrases that only appear in non-anonymous papers (acknowledgements, funding).
Extra terms: --term X (repeatable) or a file of terms (--terms-file, one per line; keep it out of git).
The PDF's Author, Creator-supplied author, Title and Subject metadata must be empty (Title may be set with
--allow-title). Exit code 1 if anything is found.

usage: python tools/anon_check.py paper/main.tex [paper/*.tex paper/refs.bib] [--pdf paper/main.pdf]
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

FIXED = ["TMAC", "TMAC2", "TMAC2B", "TMAC2C", "tt_um_", "tt-ternary-mac", "ternary-silicon",
         "LLM-on-a-FPGA", "zedboard-llm", "Acknowledg", "This work was supported", "funded by"]


def git(*args):
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return ""


def identity_terms():
    t = set()
    name = git("config", "user.name")
    if name:
        t.add(name)
        t.update(w for w in re.split(r"[\s._-]+", name) if len(w) >= 3)
    mail = git("config", "user.email")
    if mail:
        t.update([mail, mail.split("@")[0]])
    url = git("remote", "get-url", "origin")
    m = re.search(r"github\.com[:/]+([^/]+)/([^/.]+)", url)
    if m:
        t.update([m.group(1), m.group(2), f"github.com/{m.group(1)}"])
        t.update(w for w in re.split(r"[-_]", m.group(1)) if len(w) >= 4)
    return t


def scan(label, text, terms):
    hits = []
    low = text.lower()
    for term in sorted(terms, key=str.lower):
        i = low.find(term.lower())
        while i >= 0:
            line = text.count("\n", 0, i) + 1
            ctx = text[max(0, i - 40): i + len(term) + 40].replace("\n", " ")
            hits.append(f"{label}:{line}: '{term}' ... {ctx} ...")
            i = low.find(term.lower(), i + 1)
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sources", nargs="+")
    ap.add_argument("--pdf")
    ap.add_argument("--term", action="append", default=[])
    ap.add_argument("--terms-file")
    ap.add_argument("--allow-title", action="store_true")
    a = ap.parse_args()
    terms = set(FIXED) | identity_terms() | set(a.term)
    if a.terms_file:
        terms |= {l.strip() for l in Path(a.terms_file).read_text(encoding="utf-8").splitlines() if l.strip()}
    terms = {t for t in terms if t}
    hits = []
    for s in a.sources:
        hits += scan(s, Path(s).read_text(encoding="utf-8", errors="replace"), terms)
    if a.pdf:
        from pypdf import PdfReader
        r = PdfReader(a.pdf)
        text = "\n".join((p.extract_text() or "") for p in r.pages)
        hits += scan(a.pdf + "(text)", text, terms)
        meta = r.metadata or {}
        for k in ("/Author", "/Subject", "/Keywords") + (() if a.allow_title else ("/Title",)):
            v = meta.get(k)
            if v and str(v).strip():
                hits.append(f"{a.pdf}: metadata {k} = {v!r} (must be blank)")
        hits += scan(a.pdf + "(metadata)", " ".join(str(v) for v in meta.values()), terms)
    print(f"anon_check: {len(terms)} terms ({len(identity_terms())} from git identity/remote, not printed)")
    for h in hits:
        print("FOUND", h)
    print("anon_check:", "FAIL" if hits else "PASS", f"({len(hits)} findings)")
    sys.exit(1 if hits else 0)


if __name__ == "__main__":
    main()
