# TMAC2C tests

`tmac_model.py` is the bit-exact Python reference model (`TMAC` for the v1 datapath, `TMAC2` adds the flash
stream, `TMAC2C` and `matvec_c` add the RAM path; `pack_stream` builds flash images, `pack_acts` RAM
images). A's suite (`test.py`, below) runs unchanged on C; C's own tests follow it. `test.py` drives the chip's pins through a cocotb SPI master and
compares every observable value with the model. The flash tests add `FlashModel`, a behavioural W25Q128JV on
the `uio` pins that checks the command protocol and puts random garbage on the data lines between `t_hold`
and `t_valid` after every SCK fall, so a wrong sample point reads wrong weights instead of passing by luck.

| test | what it proves |
|---|---|
| test_reset_state | status 0x81; weights, accumulators and flags are zero after reset |
| test_decoder_exhaustive | all 256 byte values: PACKING_FORMAT v1.0 decode, illegal 243–255 → zeros + sticky flag, CLEAR |
| test_random_matvec | random weights and activations (incl. −128/127), CMP vs CMP_CLR, random shifts 0–31 |
| test_streamed_matvec | LOAD_AC streaming: K-chunked matrix-vector product |
| test_shift_floor_semantics | readout uses floor division: −1 >>> 1 = −1, −3 >>> 1 = −2 |
| test_readout_saturation | int16 clamp on READ_ACC, RSAT status bit, READ_RAW still exact |
| test_internal_saturation | 24-bit clamp and sticky SAT flags (RTL only: ~6,600 transactions) |
| test_bist | BIST via opcode and pin, signature = model, SPI writes ignored while busy |
| test_spi_abort_and_reset | a half-sent byte writes nothing; rst_n mid-frame restores the reset state |
| test_flash_pins_reset | flash and both PSRAM /CS driven high, SCK low, IO0 released; FSTAT/FCFG reset values |
| test_flash_matvec | y = W·x with weights streamed from flash, ragged N and K, all four SCK dividers, protocol checked |
| test_flash_timing_windows | for 10 (divider, sample delay, round trip) cases, the weights read correctly exactly when the timing budget says they should |
| test_flash_wait_and_overrun | a compute waits for its weights (PEND); an early activation sets OVERRUN; CLEAR clears both |
| test_flash_stop_restart_bist | FSTOP, restart at another page, BIST closes the stream and passes, v1 LOAD_W still works |

`test_devkit.py` runs the board script `devkit/tmac_bringup.py` unmodified against the RTL (a cocotb bridge
thread plus a fake `tt` object with the firmware API the script uses). With project 0 selected, the script
programs `W25Q`, a bit-level single-SPI W25Q128JV (WREN, sector erase, page program with page wrap, BUSY,
QE). With TMAC2 selected, `FlashModel` serves the chip's reads from the same memory. Not in the default
run (about 2 min): `mingw32-make COCOTB_TEST_MODULES=test_devkit`.

| test | what it proves |
|---|---|
| test_devkit_s_stages | the v1 stages S1–S3, S5 (12 trials), S6, S7 pass on TMAC2 |
| test_devkit_flash_stages | F1 stops on QE = 0, then sets it; programming, F2 hand example, F3 random matvecs at every divider, F4's 50 MHz sample window equals the timing budget, F5 FSTOP/BIST; no pin is driven by both the RP2 and the chip |
| test_devkit_reset_without_clock_is_caught | a reset with the project clock stopped is flagged by the fake board, and on the chip it really does nothing (FCFG keeps a non-default value) |

## C's tests (the RAM path)

`psram_model.py` is a pin-level APS6404L-3SQR-SN with the datasheet timing set (Rev 2.7 citations in the
file). In strict mode every rule is an assertion at the offending edge: /CE low ≤ tCEM, /CE high ≥ tCPH,
no SCK pause inside a burst, at most one page crossing per burst, reset 66h → 99h before any access.
`test_c.py`'s `PmodBus` puts it on one bus with A's flash model and checks that at most one select is low,
RAM B is never selected, and no IO line is driven by both sides. `pytest psram_model.py` runs the model's
10 self-tests.

| file / test | what it proves |
|---|---|
| test_c: test_c_reset_state | ASTAT 0x00 after reset (TMAC2 answers 0xA3 with STATUS); RAM selects high |
| test_c: test_c_ainit_power_up_reset | AINIT sends 66h then 99h; AWRITE/ARUN before it are refused (NOINIT) and never reach the RAM |
| test_c: test_c_awrite_storage | AWRITE stores bytes at a 24-bit address, one 38h per byte, including across a 1 KB RAM page |
| test_c: test_c_arun_matvec_all_dividers | y = W·x with W from flash and x from RAM A, bit-exact, at SCK clk/2, /4, /8 |
| test_c: test_c_resume_at_arbitrary_byte | the paused flash resumes at the exact next byte: odd chunk counts, 256-byte page crossings, a nonzero start page, LOAD_FC continuing a stream that AWRITE and ARUN paused |
| test_c: test_c_errors_and_blocking | DIV (clk/16 refused), STREAM, BLOCKED, ABORT (FSTOP ends ARUN, RAM deselected); AINIT clears the flags |
| test_c: test_c_awrite_overrun | at clk/8 an AWRITE byte that arrives while the RAM write runs is dropped and sets OVERRUN |
| test_c: test_c_slowest_ram_clock_meets_tcem | the 10-byte burst at clk/8 stays inside tCEM with no SCK pause |
| test_c: test_c_dead_ram_chip_still_behaves_like_a | a RAM that never drives: ARUN terminates, then every A operation is exact |
| test_c: test_c_ebh_matvec_all_dividers | O2: with FCFG bit 4 every flash (re)open is EBh (20 SCK to the first nibble), y = W·x exact at /2, /4, /8; the bus model checks the 6 address + 2 mode clocks on IO0–IO3, M7–4 = Fh, the IO release before the flash drives, and no bus fight |
| test_c: test_c_ebh_resume_switch_and_reset | O2: EBh re-opens resume at the exact next byte (page crossing, LOAD_FC/AWRITE/ARUN interleave); switching 6Bh/EBh while paused; FSTAT returns bit 4; reset clears it |
| test_c: test_c_no_overfetch | opt/no-overfetch: matrices placed just before erased flash run by ARUN at /2, /4, /8 (6Bh and EBh): exact, no ILLEGAL, the last flash byte read is the matrix's last byte; LOAD_FC continues a stream that ARUN left spent |
| test_c: test_c_arbiter_waits_for_flash_cs_high | the closest legal schedule to mutant #19's window; an RTL invariant monitor on every clock (notes/v2c_05) |
| test_float: test_float_inputs_v1_flow | `uio_in` left high-Z: the v1 flow and BIST give exact results and no output is X |
| test_reset: test_reset_needs_clock_edges | 0 clock edges during `rst_n` low: no reset; 1, 2, 3, 10 edges: reset (needs edges after release too) |
| test_devkit_c: test_devkit_ram_stages | the board script's R1 (AINIT), R2 (hand example, row 0 = 15) and R3 (random ARUN matvecs at /8 and /4) on the RTL, every RAM datasheet rule asserted |

`test_c`, `test_float` and `test_reset` run at RTL and gate level (`GATES=yes`); `test_c` drops its
RTL-internal monitor at gate level. `test_devkit` and `test_devkit_c` are RTL only. `sdf/` runs the suites
on the sign-off netlist with SDF back-annotation ([sdf/README.md](sdf/README.md)). `mutate_c.py` is the
mutation batch (mutant 0 is the no-mutation control and must survive).

## Running on Windows

```
cd test
mingw32-make                                        # RTL, A's test.py
mingw32-make COCOTB_TEST_MODULES=test_c             # likewise test_float, test_reset, test_devkit, test_devkit_c
mingw32-make GATES=yes                              # gate level: copy the hardened netlist to gate_level_netlist.v, set PDK_ROOT
mingw32-make GATES=yes TMAC_GL_SLOW=1               # also the slow internal-saturation test at gate level
python tmac_model.py --write-rtl                    # regenerate the BIST signature in src/ after changing the model or BIST
```
