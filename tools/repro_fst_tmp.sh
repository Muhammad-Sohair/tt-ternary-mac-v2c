#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Reproduces the "parallel-load crash" (notes/v2c_07): N Icarus simulations with an FST dump started at
# once, each in a fresh directory. With a shared %TEMP% some fail with
#   FST Error: t.v:2: Unable to open tb.fst for output.
# and vvp ends at 0 ns; with a private TEMP per instance none fail.
# Usage (Git Bash): tools/repro_fst_tmp.sh <scratch-dir> [N=24] [ROUNDS=20]
set -u
S=$1; N=${2:-24}; R=${3:-20}; IV=${IVERILOG_BIN:-/c/msys64/ucrt64/bin}
mkdir -p "$S" && cd "$S" || exit 1
cat > t.v <<'V'
module t; reg clk=0; reg [63:0] c=0; always #5 clk=~clk; always @(posedge clk) c<=c+1;
initial begin $dumpfile("tb.fst"); $dumpvars(0,t); #2000 $finish; end endmodule
V
for mode in shared private; do
  fail=0; tot=0
  for r in $(seq 1 $R); do
    for i in $(seq 1 $N); do d=f_${r}_$i; mkdir -p $d/tmp; cp t.v $d/; done
    for i in $(seq 1 $N); do
      d=f_${r}_$i
      ( cd $d
        if [ $mode = private ]; then export TMP=$(cygpath -w "$PWD/tmp") TEMP=$(cygpath -w "$PWD/tmp"); fi
        "$IV/iverilog" -o t.vvp t.v && "$IV/vvp" t.vvp -fst > out.txt 2>&1 ) &
    done
    wait
    for i in $(seq 1 $N); do
      d=f_${r}_$i; tot=$((tot+1))
      if grep -q "FST Error" $d/out.txt || [ ! -s $d/tb.fst ]; then fail=$((fail+1)); fi
    done
    rm -rf f_${r}_*
  done
  echo "TEMP=$mode: N=$N rounds=$R runs=$tot failures=$fail"
done
