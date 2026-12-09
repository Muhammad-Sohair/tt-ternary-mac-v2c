# PnR-only constraints (opt/cg-coarse, Track B item 2): LibreLane's base SDC with max fanout 7 instead of 8.
# Detailed routing's antenna repair inserts diodes after the last design repair; a diode on a net the repair
# left at 8 loads made 9 > 8 at sign-off (CI 48212272945, fanout185/X). Repairing to 7 leaves room for one
# diode. Sign-off STA reads signoff.sdc (the base SDC unchanged), so the sign-off limit stays at 8.
source $::env(SCRIPTS_DIR)/base.sdc
set_max_fanout 7 [current_design]
