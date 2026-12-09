#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Verify a hardened variant to "the C standard" (notes/v2c_07): download its CI artifacts, then run the
# full regression (RTL, unit-delay GL, SDF max_ss/min_ff/nom_tt, X scan, mutation with control) and the
# TriLM projection (full matrix at RTL, 8 groups at GL and SDF max_ss/min_ff) on its own netlist and SDF.
# usage (Git Bash, from the repo root): tools/verify_variant.sh <gds_run_id> <rev> <tag>
set -euo pipefail
RUN=$1; REV=$2; TAG=$3
JOBS=${JOBS:-8}; TRILM_JOBS=${TRILM_JOBS:-3}   # parallel sims: regression, TriLM batch (both run at once)
TS=/e/extras/portfolio/ternary-silicon
ART=$TS/ci-artifacts/${TAG}_run$RUN
if [ ! -d "$ART/GDS_logs" ]; then
  mkdir -p "$ART"
  gh run download "$RUN" -R Muhammad-Sohair/tt-ternary-mac-v2c -D "$ART"
fi
NL=$(ls "$ART"/tt_submission/tt_submission/*.v)
SDF=$ART/GDS_logs/runs/wokwi/56-openroad-stapostpnr
md5sum "$NL"
source tools/simenv.sh >/dev/null
python -u tools/regress.py --rev "$REV" --out "$TS/runs/${TAG}_p2a" --netlist "$NL" --sdf-dir "$SDF" --jobs "$JOBS" --mut-shards 4 \
  > "$TS/runs/${TAG}_p2a_driver.log" 2>&1 &
TJOBS="gl_trilm_c_div4_g8,sdf_max_ss_trilm_c_div4_g8,sdf_min_ff_trilm_c_div4_g8"
(
  python -u tools/regress.py --set trilm --gl-groups 8 --rev "$REV" --out "$TS/runs/${TAG}_trilm" --netlist "$NL" \
    --sdf-dir "$SDF" --jobs "$TRILM_JOBS" --only "$TJOBS" > "$TS/runs/${TAG}_trilm_driver.log" 2>&1
  # EXTRA_TRILM="label:K=V,K=V label2:K=V": more TriLM batches (same 3 jobs) with that env, one after
  # another (e.g. EXTRA_TRILM="ebh:TRILM_EBH=1" for O2)
  for spec in ${EXTRA_TRILM:-}; do
    label=${spec%%:*}; envs=${spec#*:}; eargs=()
    IFS=, read -ra kv <<< "$envs"
    for e in "${kv[@]}"; do eargs+=(--env "$e"); done
    python -u tools/regress.py --set trilm --gl-groups 8 --rev "$REV" --out "$TS/runs/${TAG}_trilm_$label" --netlist "$NL" \
      --sdf-dir "$SDF" --jobs "$TRILM_JOBS" --only "$TJOBS" "${eargs[@]}" > "$TS/runs/${TAG}_trilm_${label}_driver.log" 2>&1
  done
) &
wait
python tools/p2_table.py "$TS/runs/${TAG}_p2a" "$TS/runs/${TAG}_trilm" > "$TS/runs/${TAG}_table.md"
python tools/dse/flow_metrics.py "$ART/GDS_logs/runs/wokwi" > "$TS/runs/${TAG}_metrics.json"
cat "$TS/runs/${TAG}_table.md" "$TS/runs/${TAG}_metrics.json"
