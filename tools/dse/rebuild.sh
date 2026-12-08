#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# The exact command that builds paper/data/dse.csv (run from the repo root, Git Bash).
python tools/dse/build_dse.py --art ../ci-artifacts --model paper/data/throughput_model.json \
  --power ../runs/power_ci_47942179088 \
  --extra "O4 FA/HA carry-save dot product=O4_csa-hafa_run47943224066:tt-ternary-mac-v2c:opt/csa-hafa:79213984:47943224066:4:2:40:20:signed off (C standard; reproducible rerun); not fabricated" \
  "$@" > paper/data/dse.csv
