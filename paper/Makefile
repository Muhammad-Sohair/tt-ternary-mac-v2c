# Paper build (double-blind draft). Needs pdflatex + bibtex (MiKTeX or TeX Live) and Python 3 with pypdf.
#   make          build main.pdf
#   make check    anonymity, overlap and page-count checks
#   make clean
TEX   = main.tex
REPOS = ../../v1 ../../v2 ../../v2b ../../v2c ../../v3 ../../LLM-on-a-FPGA ../../zedboard-llm
PY   ?= python

all: main.pdf

main.pdf: $(TEX) refs.bib $(wildcard figures/*.tex) $(wildcard figures/*.pdf)
	pdflatex -interaction=nonstopmode -halt-on-error $(TEX)
	bibtex main
	pdflatex -interaction=nonstopmode -halt-on-error $(TEX)
	pdflatex -interaction=nonstopmode -halt-on-error $(TEX)

check: main.pdf
	$(PY) ../tools/anon_check.py $(TEX) refs.bib $(wildcard figures/*.tex) --pdf main.pdf
	$(PY) ../tools/overlap_check.py $(TEX) --repos $(REPOS)
	$(PY) -c "from pypdf import PdfReader; n=len(PdfReader('main.pdf').pages); print('pages', n); exit(n > 6)"
	@grep -n "Warning.*undefined\|Overfull" main.log || echo "no undefined references or overfull boxes"

clean:
	rm -f main.aux main.bbl main.blg main.log main.out main.pdf figures/*_test.* figures/*_preview*

.PHONY: all check clean
