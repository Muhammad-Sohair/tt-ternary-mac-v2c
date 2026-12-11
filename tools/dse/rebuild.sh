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
  --power-for "O4+O2+coarse clock gating=../runs/power_ci_48216229376:48216229376" \
  --extra "O4+O2 at 60 MHz (same netlist)=CLK60_clk60_run48211357530:tt-ternary-mac-v2c:opt/clk60:53c751b:48211357530:4:2:20:20:signed off (C standard at 60 MHz; netlist and layout identical to O4+O2; reproducible rerun); not fabricated:none" \
  --extra "O4+O2 at 66 MHz (same netlist)=CLK66_clk66_run48214774667:tt-ternary-mac-v2c:opt/clk66:644b2e4:48214774667:4:2:20:20:${CLK66_STATUS:-signed off in simulation/STA; silicon risk: 3.5 ns pad read margin, SCK at the 33 MHz pad limit}:none" \
  --extra "O4+O2+coarse clock gating=CG_cg-coarse_run48212272945:tt-ternary-mac-v2c:opt/cg-coarse:b9ac0cb:48212272945:4:2:20:20:explored, not signed off (1 fanout violation, an antenna diode on a fanout-8 net):O4+O2 (own RTL fit)" \
  --extra "O4+O2+coarse clock gating, PnR max fanout 7=CG2_cg-coarse_run48218020317:tt-ternary-mac-v2c:opt/cg-coarse:5708d2e:48218020317:4:2:20:20:explored, stopped (new violation, gated-subtree clock-root fanout 16; util 78.8 %; owner's rule):O4+O2 (own RTL fit)" \
  --extra "O4+O2+coarse clock gating at 60 MHz=CLK60CG_clk60-cg_run48221226400:tt-ternary-mac-v2c:opt/clk60-cg:b62f688:48221226400:4:2:20:20:explored (netlist of the gated run timed at 60 MHz; same fanout violation):none" \
  --extra "O4+O2, 8 rows (FCFG R8), m 2, 3x2=R8_r8_run48222134915:tt-ternary-mac-v2c:opt/r8:74564ed:48222134915:8:2:20:20:explored, stopped (slew violations, 50 pins at max_ss; 5 fanout from antenna diodes; owner's rule):none" \
  --extra "O4+O2, 8 rows (FCFG R8), m 2, 3x2, slew margin 40 %=R8B_r8_run48249648812:tt-ternary-mac-v2c:opt/r8:45ab689:48249648812:8:2:20:20:explored, stopped (15 slew pins at max_ss on activation broadcast nets; 4 fanout from antenna diodes; owner's rule):none" \
  --power-for "O4+O2+coarse clock gating, SPI gate split=../runs/power_ci_48257488968:48257488968" \
  --extra "O4+O2+coarse clock gating, SPI gate split=CG3_cg-coarse_run48250214986:tt-ternary-mac-v2c:opt/cg-coarse:3d2a41f:48250214986:4:2:20:20:signed off (C standard; 5 clock gates; reproducible rerun); not fabricated:O4+O2 (own RTL fit)" \
  --extra "O4+O2+coarse clock gating at 60 MHz, SPI gate split=CLK60CG2_clk60-cg2_run48370269769:tt-ternary-mac-v2c:opt/clk60-cg2:d90752a:48370269769:4:2:20:20:signed off (C standard at 60 MHz; netlist and layout identical to the gating variant; reproducible rerun); not fabricated:none" \
  "$@" > paper/data/dse.csv.tmp && mv paper/data/dse.csv.tmp paper/data/dse.csv   # never truncate on failure
