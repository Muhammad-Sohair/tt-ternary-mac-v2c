# SPDX-License-Identifier: Apache-2.0
# Activity-annotated power of the sign-off netlist (OpenROAD / OpenSTA, LibreLane 3.0.14 image).
# Environment: LIB (liberty of the corner), NL (final/nl netlist), SDC (final/sdc), SPEF (extraction
# of the matching RC corner), VCD (rebased activity dump, scope tb/user_project), OUT (report prefix).
# Prints the vectorless report first (same inputs as the flow's 56-openroad-stapostpnr step, which used
# OpenSTA's default activities), then the VCD-annotated one.
foreach v {LIB NL SDC SPEF VCD OUT TLEF LEF} { set $v $::env($v) }
# OpenROAD's link_design needs the technology and cell LEFs (ORD-2010 otherwise; first CI run 47934523173)
read_lef $TLEF
read_lef $LEF
read_liberty $LIB
read_verilog $NL
link_design tt_um_msohair_tmac2c
read_sdc $SDC
read_spef $SPEF
puts "=== vectorless"
report_power
report_power > ${OUT}_vectorless.rpt
puts "=== vcd $VCD"
if {[catch {read_vcd -scope tb/user_project $VCD} err]} {
  puts "read_vcd: $err; trying read_power_activities"
  read_power_activities -scope tb/user_project -vcd $VCD
}
report_power
report_power > ${OUT}_vcd.rpt
report_power -digits 6 > ${OUT}_vcd_digits.rpt
# Compute windows: the same dump split by tools/power/vcd_saif.py into ARUN-busy time and the rest.
# all.saif covers the whole span and must give the read_vcd total above (converter check).
if {[info exists ::env(SAIF_DIR)]} {
  foreach w {all busy rest} {
    set f $::env(SAIF_DIR)/$w.saif
    if {![file exists $f]} { continue }
    puts "=== saif $w $f"
    if {[catch {read_saif -scope tb/user_project $f} err]} {
      puts "read_saif: $err"
      continue
    }
    report_power
    report_power -digits 6 > ${OUT}_saif_${w}.rpt
  }
}
