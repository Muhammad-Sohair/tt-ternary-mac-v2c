#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# O1(b): activity-based power of the sign-off netlist on the real TriLM workload (CI, Ubuntu 24.04).
# usage: tools/power/run_power.sh <unit|sdf>   (after the sign-off run's artifacts are in art/tt, art/gds
#        and the PDK is enabled under $PDK_ROOT)
# 1. gate-level simulation of test_trilm's C path at /4 (unit delay, or SDF nom_tt back-annotated),
#    TRILM_GROUPS row groups, VCD of the design from row group TRILM_DUMP_GROUP to the end;
# 2. VCD rebased to time 0; 3. OpenSTA report_power (vectorless, then VCD) at tt/ss/ff;
# 4. summary with energy per MAC (tools/power/summarize.py).
set -euo pipefail
MODE=${1:-unit}
ROOT=$(pwd)
OUT=$ROOT/tools/power/out/$MODE
mkdir -p "$OUT"
: "${PDK_ROOT:?}"
: "${TRILM_GROUPS:=3}"
: "${TRILM_DUMP_GROUP:=1}"
export TRILM_GROUPS TRILM_DUMP_GROUP
NL_PWR=$(ls art/tt/tt_submission/tt_um_msohair_tmac2c.v)
W=$ROOT/art/gds/runs/wokwi
NL=$W/final/nl/tt_um_msohair_tmac2c.nl.v
SDC=$W/final/sdc/tt_um_msohair_tmac2c.sdc
md5sum "$NL_PWR" "$NL" | tee "$OUT/inputs.md5"

if [ "$MODE" = unit ]; then
  cp "$NL_PWR" test/gate_level_netlist.v
  (cd test && COMPILE_ARGS=-DPOWER_VCD make GATES=yes FST= COCOTB_TEST_MODULES=test_trilm \
     COCOTB_TEST_FILTER='test_trilm_projection_c$' > "$OUT/sim.log" 2>&1) || true
  SIMDIR=test
else
  S=test/sdf
  cp "$NL_PWR" $S/gate_level_netlist.v
  mkdir -p $S/corners
  cp $W/56-openroad-stapostpnr/nom_tt_025C_1v80/tt_um_msohair_tmac2c__nom_tt_025C_1v80.sdf $S/corners/nom_tt_025C_1v80.sdf
  (cd $S && python patch_lib.py "$PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/verilog/sky130_fd_sc_hd.v" \
         && python fold_ic.py corners/nom_tt_025C_1v80.sdf corners/nom_tt_025C_1v80_folded.sdf \
         && python "$ROOT/tools/sdf_flat_names.py" gate_level_netlist.v corners/nom_tt_025C_1v80_folded.sdf) | tee "$OUT/sdf_prep.log"
  cp test/*.py $S/
  (cd $S && COMPILE_ARGS=-DPOWER_VCD make GATES=yes FST= CORNER=nom_tt_025C_1v80 COCOTB_TEST_MODULES=test_trilm \
     COCOTB_TEST_FILTER='test_trilm_projection_c$' > "$OUT/sim.log" 2>&1) || true
  SIMDIR=$S
  echo "SDF ERROR lines: $(grep -c 'SDF ERROR' "$OUT/sim.log" || true)" | tee -a "$OUT/sdf_prep.log"
  echo "SDF WARNING lines: $(grep -c 'SDF WARNING' "$OUT/sim.log" || true)" | tee -a "$OUT/sdf_prep.log"
fi
grep -E 'TESTS=|c_div4:' "$OUT/sim.log" | tee "$OUT/sim_summary.txt"
grep -q 'FAIL=0' "$OUT/sim.log"
# with TRILM_EBH=1 the result file is trilm_result_c_div4_ebh.json
cp "$(ls $SIMDIR/trilm_result_c_div4*.json | head -1)" "$OUT/trilm_result_c_div4.json"
python tools/power/vcd_rebase.py $SIMDIR/power.vcd "$OUT/power0.vcd" | tee "$OUT/vcd_rebase.txt"
rm -f $SIMDIR/power.vcd
ls -la "$OUT/power0.vcd"
# compute windows (owner, 8 Dec): the same activity split into ARUN-busy time (x_state != 0) and the rest,
# as SAIF; all.saif (whole span) must reproduce the read_vcd numbers
python tools/power/vcd_saif.py "$OUT/power0.vcd" "$OUT/saif" | tee "$OUT/saif_windows.txt"

for corner in "tt:tt_025C_1v80:nom" "ss:ss_100C_1v60:max" "ff:ff_n40C_1v95:min"; do
  IFS=: read -r tag lib rc <<< "$corner"
  SPEF=$(ls $W/final/spef/$rc/*.spef | head -1)
  docker run --rm -v "$ROOT":/w -v "$(readlink -f "$PDK_ROOT/sky130A")":/pdk/sky130A -w /w \
    -e LIB=/pdk/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__${lib}.lib \
    -e TLEF=/pdk/sky130A/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__${rc}.tlef \
    -e LEF=/pdk/sky130A/libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef \
    -e NL="/w/${NL#$ROOT/}" -e SDC="/w/${SDC#$ROOT/}" -e SPEF="/w/${SPEF#$ROOT/}" \
    -e VCD="/w/${OUT#$ROOT/}/power0.vcd" -e OUT="/w/${OUT#$ROOT/}/$tag" -e SAIF_DIR="/w/${OUT#$ROOT/}/saif" \
    ghcr.io/librelane/librelane:3.0.14 openroad -no_init -exit /w/tools/power/power.tcl > "$OUT/sta_$tag.log" 2>&1 \
    || echo "openroad failed for $tag (see sta_$tag.log)"
  grep -E '^Total|^===|^Annotated|read_vcd|read_saif|Warning: .*(vcd|saif)|Error' "$OUT/sta_$tag.log" | head -20 || true
done
rm -f "$OUT/power0.vcd" "$OUT"/saif/*.saif
python tools/power/summarize.py "$OUT" | tee "$OUT/power_summary.txt"
