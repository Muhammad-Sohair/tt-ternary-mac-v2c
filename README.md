![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# TMAC2C: TMAC2 plus activations kept in the QSPI Pmod's PSRAM (option C)

TMAC2C is [TMAC2](https://github.com/Muhammad-Sohair/tt-ternary-mac-v2) (tag `signoff-a`) with one
addition: an activation vector is written once into PSRAM A on the Tiny Tapeout QSPI Pmod and re-read by
the chip for every row group, so the host no longer re-sends it over SPI. The flash and the PSRAM share the
Pmod's SCK and IO0–IO3: the chip pauses the flash stream, reads 10 activation bytes (two 5-byte chunks)
from the RAM, and resumes the flash at the next byte. The 4 × 5 array, the flash weight streamer and every
TMAC2 and v1 command are unchanged. Top module `tt_um_msohair_tmac2c`, 2x2 tiles, 50 MHz.

**Status:** signed off with the Tiny Tapeout SKY130 flow; **not fabricated**. Tag `signoff-c` = commit
debe305, GDS run 41912700855 (LibreLane 3.0.14): 79.3 % utilisation; 0 slew, cap and fanout violations,
setup and hold met at all 9 corners; DRC, LVS and antenna clean; precheck passed. A's 14 tests, C's 11 and
the devkit RAM stages pass at RTL; A's and C's suites also pass on the netlist at unit delay and with SDF
back-annotation at three corners. Every number and its source: [notes/v2c_06](notes/v2c_06_signoff_evidence.md).

## TMAC2C notes (v2c)

- [v2c_00 plan and gates](notes/v2c_00_plan_and_gates.md): the owner's rules, the three gates, progress log.
- [v2c_01 datasheets](notes/v2c_01_datasheets.md): APS6404L and W25Q128JV facts with section numbers;
  tCEM = 8 µs forces short RAM bursts; the open [UNKNOWN] list.
- [v2c_02 spec](notes/v2c_02_spec.md): shared-bus arbitration (decision R1: resume the flash at a byte
  address), RAM command choice, the per-token speed estimate.
- [v2c_03 RTL and verification](notes/v2c_03_rtl_and_verification.md): what changed from A, the strict
  shared-bus model, bugs found by the tests.
- [v2c_04 switching a TT submission](notes/v2c_04_switching_a_tt_submission.md): what TT's docs say.
- [v2c_05 gate-level X and mutant #19](notes/v2c_05_gate_level_x_and_mutant_19.md): synchronous resets
  synthesised into logic that never resolves X in simulation; the equivalence proof for the one surviving
  mutant.
- [v2c_06 sign-off evidence](notes/v2c_06_signoff_evidence.md): one table, SDF method and its limits.

## v2 notes (TMAC2, inherited)

- [v2_00 plan and rules](notes/v2_00_plan_and_rules.md): the owner's go/no-go rules and the progress log.
- [v2_01 spec](notes/v2_01_spec.md): options A/B/C, two corrections to earlier estimates.
- [v2_02 flash timing](notes/v2_02_flash_timing.md): the W25Q128JV quad-read timing, verified against the
  datasheet before any RTL, and why the sample point is programmable.

The v1 sign-off numbers and notes below describe the v1 chip (tag `signoff-v7`), kept for the history.

## How the design works

```
SPI (mode 0) -> command decoder -> packed weight bytes -> trit decoder -> W[4][5] (2-bit codes)
                                -> int8 activations a[5] ------------------------------+
QSPI Pmod: flash (6Bh stream, 4 B/chunk) -> W     PSRAM A (EBh, 10 B/visit) -> a       |
BIST (LFSR -> core -> MISR) -mux->  4 rows x 5 ternary PEs: dot = sum (a XOR neg)&nz + popcount(neg)
                                    pipelined 24-bit saturating accumulators
MISO <- status / sat16(acc >>> shift) / raw 24-bit / weights / BIST signature / FSTAT / ASTAT
```

## The engineering story (the useful part)

The `notes/` folder is a log of what happened, including the mistakes:

1. [Flow walkthrough](notes/01_flow_walkthrough.md): RTL → cocotb → GDS → reading timing/DRC/LVS reports,
   on a practice counter. The first gate-level run failed because the testbench sampled too early.
2. [Spec and options](notes/02_spec.md): three sized options. My area estimate turned out to be 1.55× too
   optimistic, and why.
3. [RTL and verification](notes/03_rtl_and_verification.md): the owner's design decisions, 8 bugs found
   and what each taught (one synthesis-only bug Vivado would have accepted), mutation testing.
4. [Hardening and sign-off](notes/04_signoff.md): 22 hardening runs. Pipelining and a reset synchroniser to
   close 50 MHz at ss/100 °C. Chasing max-slew from 1,325 violations down to one net, including a wrong
   theory I had to retract, and every warning explained.
5. [Silicon test plan](notes/05_silicon_test_plan.md): staged bring-up on the TT devkit, with what each
   failure would mean. The script is [devkit/tmac_bringup.py](devkit/tmac_bringup.py) (MicroPython, reuses
   the same Python model). For TMAC2 it also programs the QSPI Pmod flash and runs flash stages F1–F5
   ([notes/v2_04](notes/v2_04_devkit_bringup.md)); `test/test_devkit.py` runs the script against the RTL.

## Running it (Windows, no WSL or Docker needed)

```
python -m venv .venv && .venv\Scripts\pip install -r test/requirements.txt
cd test && mingw32-make                       # RTL simulation (iverilog 12 + cocotb 2.1): A's test.py
mingw32-make COCOTB_TEST_MODULES=test_c       # C's RAM path (also test_float, test_reset, test_devkit_c)
mingw32-make GATES=yes                        # gate level: netlist from the gds action, PDK_ROOT set
python tmac_model.py --write-rtl              # regenerate the BIST signature after model/BIST changes
```

SDF back-annotated gate-level simulation: [test/sdf/README.md](test/sdf/README.md). Mutation testing:
from `test/`, with the venv's Scripts first on PATH, `python mutate_c.py` (mutant 0 is the no-mutation
control). The test list is in [test/README.md](test/README.md).

Hardening runs in GitHub Actions (`.github/workflows/gds.yaml`). The SKY130 cell models for gate-level
simulation come from `ciel` (`ciel enable --pdk-family sky130 -l sky130_fd_sc_hd <version>`).

`practice/counter/` holds the Step 1 design. The `acc24-shift-ref` tag and the `eval/4x10-acc24-3x2` branch
keep the 4 × 10 versions for a later multi-tile chip.

## License

Apache-2.0. Built on the Tiny Tapeout SKY template (Apache-2.0).
