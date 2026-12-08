#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# The exact command that builds paper/data/dse.csv (run from the repo root, Git Bash).
# --extra: name=artifact_dir:repo:branch:commit:run:R:m:reopen_sck:ram_header_sck:status[:model label]
python tools/dse/build_dse.py --art ../ci-artifacts --model paper/data/throughput_model.json \
  --power ../runs/power_ci_47942179088 \
  --power-for "C (TMAC2C, PSRAM activations)=../runs/power_ci_47982537276:47982537276" \
  --power-for "O4+O2 EBh re-open (FCFG bit 4)=../runs/power_ci_48004668229:48004668229" \
  --extra "O4 FA/HA carry-save dot product=O4_csa-hafa_run47943224066:tt-ternary-mac-v2c:opt/csa-hafa:79213984:47943224066:4:2:40:20:signed off (C standard; reproducible rerun); not fabricated" \
  --extra "O4+O2 EBh re-open (FCFG bit 4)=O2_flash-ebh_run47983872481:tt-ternary-mac-v2c:opt/flash-ebh:10fe28e:47983872481:4:2:20:20:${O2_STATUS:-signed off (C standard; reproducible rerun); not fabricated}:O4+O2 (own RTL fit)" \
  --extra "O4+O2+no-overfetch=NOPF_no-overfetch_run47986148636:tt-ternary-mac-v2c:opt/no-overfetch:7f1662b:47986148636:4:2:20:20:explored, not signed off (1 fanout violation; +897 um2 vs O2):O2 EBh re-open (20 SCK)" \
  --extra "O4+O2+O5, three chunks per RAM visit=O5_m3_run47993273237:tt-ternary-mac-v2c:opt/m3:86e0960:47993273237:4:3:20:20:explored, stopped (util 81.5 %, 16 slew violations; owner's rule):m=3 + O2" \
  --partial "O4+O2+O5, four chunks per RAM visit=tt-ternary-mac-v2c:opt/m4:02582e7:47993278001:4:4:20:20:84.591:explored, flow did not finish (detailed routing 226 violations at iteration 59 when the 6-h CI limit cancelled the job; values from runs/m4_gds_job.log):m=4 + O2" \
  "$@" > paper/data/dse.csv
