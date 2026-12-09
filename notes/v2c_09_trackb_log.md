# v2c_09: Track B progress log (from 9 Dec 2026)

Owner's go (9 Dec), in order: item 1 (60 MHz, full C standard; 66 MHz stretch, "explored" unless it passes
everything; check which clocks the TT demo board generates exactly), item 2 (coarse 4-ICG clock gating, in
parallel once item 1's first run is in CI; X scan and SDF after the change; pJ/MAC before/after from the same
power workflow), item 3 (formal, locally; OSS CAD Suite allowed in a user-level folder, not on PATH; no CVC),
then item 5 (R = 8 at 3x2, protocol only as a superset), then item 9. Dropped: items 7, 4, 11. Deferred: DTR,
QPI, RAM B, batching, CVC, item 14, ports. Paper stays at 50 MHz; changes only with the owner's approval.
Models in `notes/v2c_08_trackb_models.md`.

## Item 1: opt/clk60 (60 MHz)

- Branch `opt/clk60` from opt/flash-ebh e4640f3 (O4+O2 RTL, identical to 10fe28e). Commit 53c751b: the one
  hardening setting `CLOCK_PERIOD` 20 → **16.666 ns** (60.0024 MHz: the simulated clock is never slower than
  the constraint), info.yaml clock_hz 60 MHz. No RTL change. Tests: one setting `test.CLK_NS` (env
  `TMAC_CLK_NS`, default 16.666) now drives every testbench clock (test, test_c, test_reset, test_xscan,
  SDF probe); the flash timing-window cases and test_c's EBh turnaround bound use it (the two synthetic
  delays are now 0.5 and 2.5 clk: 10 and 50 ns at 50 MHz as before, 8.33 and 41.67 ns at 60 MHz). Devkit:
  RAM_HZ and the F4 window at 60 MHz; the devkit model clock in ps (60 MHz = 16,667 ps, odd: explicit
  high phase). docs/info.md: 60 MHz figures, status "in verification".
- RTL at 60 MHz, local (`runs/clk60_rtl`, serial-safe private TEMP per job) [VERIFIED]: test 14/14 (incl.
  test_flash_timing_windows: every (divider, sample, delay) case matches the budget at 16.666 ns), test_c
  12/12 (PSRAM model checks tCPH ≥ 18 ns and tCEM on every /CE edge: no violation at 60 MHz), test_float,
  test_reset, test_devkit 3/3 (F4 grid at 60 MHz = budget), test_devkit_c. CI `test` 48211357323: success.
- CI gds 48211357530 (53c751b) [VERIFIED, `runs/CLK60_metrics.json`, artifacts in
  `ci-artifacts/CLK60_clk60_run48211357530`]: gds, gl_test, precheck, viewer success. **Setup WS +2.705 ns**
  (max_ss; model in v2c_08: ~+2.7), hold +0.098 ns (nom_ff), skew 0.465 ns, util 75.11 %, stdcell 54,504.8
  µm², slew/cap/fanout 0, DRC/LVS/antenna 0.
- **Same chip as O4+O2** [VERIFIED]: netlist md5 cc86b7c0… = O4+O2's (47983872481), GDS md5 with the 86
  timestamps zeroed 4f4a477f… = O4+O2's. The flow made the identical layout; only the constraint changed,
  so the 60 MHz result is O4+O2's own silicon timed at 16.666 ns.
- Reproducible [VERIFIED]: attempt 2 of 48211357530 (success): netlist md5 cc86b7c0…, GDS (zeroed)
  4f4a477f… identical.
- TriLM, 8 row groups, own netlist and SDF, at 60 MHz [VERIFIED, `runs/CLK60_clk60_trilm*`]: GL, SDF max_ss,
  SDF min_ff, with 6Bh and with EBh: 6/6 pass, SDF fully annotated (0 errors, 0 warnings).
- Full C-standard regression on the run's netlist (RTL, unit GL, SDF × 3 corners, X scan, mutation): running
  (`runs/CLK60_clk60_p2a`); full-matrix TriLM RTL (6Bh and EBh) queued after it.

### TT demo board clock (owner: "which frequencies can it generate exactly")

- [VERIFIED, source read] tt-micropython-firmware main, `src/ttboard/demoboard.py`
  `clock_project_PWM(freqHz)`: the project clock is PWM on GPIO 16 (`gpio_map_dbv3.py`: RP_PROJCLK = 16).
  `_get_best_rp2040_freq` searches system clocks from 133 MHz down (≥ 48 MHz) for one whose integer PWM
  divisor (even, ≥ 2) gives the request exactly, then sets the system clock and the PWM; it raises "too
  high" above sys/2 and logs "Requested … actual …" if the result is off by more than 1 Hz. The default
  ceiling is 133 MHz (raised only if 2 × freq > 133 MHz, up to 250 MHz). tinytapeout.com/specs/clock:
  "between 1 Hz and 66.5 MHz"; the pad is specified for 66 MHz input.
- [CALCULATED] RP2 PLL: f_sys = 12 MHz × FBDIV / (PD1 × PD2), FBDIV 16–320, VCO 750–1600 MHz, PD 1–7.
  2 × 50 = 100 MHz (4 settings, e.g. 1500/15), 2 × 60 = **120 MHz** (6, e.g. 960/(4·2)), 2 × 66 = 132 MHz
  (8, e.g. 792/(3·2)), 2 × 66.5 = 133 MHz (2). So 50, 60 and 66 MHz are each exact with PWM divisor 2.
- [UNKNOWN] The MicroPython PWM implementation behind `rp_projclk.pwm()` (`util/platform.py` 404 on main)
  was not read: whether it sets TOP = 1 with divider 1 for f = sys/2 (exact 50 % duty) is not verified.
  The current demo board README names an RP2350 (same PLL structure); the clock spec page still says RP2040.

## Item 2: opt/cg-coarse (coarse clock gating)

- Branch `opt/cg-coarse` from opt/flash-ebh e4640f3, commits 98c58cb (RTL) and b9ac0cb (mutants).
  `src/tmac_icg.v`: `sky130_fd_sc_hd__dlclkp_1` under SYNTHESIS (as O4's FA/HA cells), RTL model = enable
  sampled on the falling edge. Four ICGs, each enabled exactly when its registers can change: dot pipeline
  (44 flops: compute | rst), accumulators + sticky flags (100: rst | acc_rst | compute_q), BIST engine
  (rst | busy | go), host SPI datapath (spi_slave shift/count/byte registers + the top's have_op, op,
  idx, w_ptr, s_data, moved into their own block with unchanged next-state functions: rst | start | stop
  | SCK edge | rx_valid). Synchronisers, flash/RAM controllers and control state stay on clk.
- Yosys (yowasp, tt lib, `runs/area/cg_b9ac0cb`): 4 × dlclkp_1, flat 36,243.5 µm² vs 36,642.6 for O4+O2
  (−399 µm²: the hold-muxes in front of the gated flops go away) [VERIFIED].
- Mutation: 39 existing patterns all still apply; 6 new mutants, one per enable term (dot without compute;
  acc without compute_q; acc without acc_rst; BIST without busy; SPI without stop; SPI without SCK fall).
- RTL (local, `runs/cg_rtl`) [VERIFIED]: test 14/14, test_c 12/12, test_float, test_reset, test_devkit 3/3,
  test_devkit_c. Mutation batch: running.
- CI gds 48212272945 (b9ac0cb) [VERIFIED, `runs/CG_metrics.json`]: gds, gl_test, precheck, viewer success;
  4 × dlclkp_1 in the netlist. Util 76.82 % (O4+O2 75.11 %), stdcell 55,746 µm² (+1,241: the gated
  subtrees' clock buffers and repair, against −399 at Yosys), setup +4.434 ns (max_ss), hold +0.095 ns
  (max_ff), **skew 1.422 ns** (O4+O2 0.465: the ICG adds insertion delay to the gated subtrees), vectorless
  power nom_tt 3.96 mW (O4+O2 4.58), slew 0, cap 0, DRC/LVS/antenna 0, **fanout 1**: `fanout185/X` drives 8
  gates + 1 antenna diode = 9 > 8, all corners. The diode came from detailed routing's antenna repair
  (step 45: "Inserted 20 diodes"), after the post-GRT design repair (step 41) had brought the net to 8:
  the same mechanism as no-overfetch's fanout violation (v2c_07). A flow ordering effect, not the gating;
  MAX_FANOUT_CONSTRAINT is also the sign-off limit, so changing it does not fix it. As it stands the run
  fails the C standard (fanout must be 0).
- **Power, measured** [VERIFIED, `runs/power_ci_48216229376`; same workflow and test as O4+O2's run
  48004668229 (tools/power unchanged since), inputs signoff_run 48212272945, src b9ac0cb, trilm_ebh 1;
  TriLM c_div4 EBh, 4,096 MACs, 206 chunks, busy/rest windows identical to O4+O2's to within 5 ns]:

  | nom tt | O4+O2 | coarse gating | change |
  |---|---|---|---|
  | ARUN windows, SDF: power / pJ per MAC | 2.230 mW / 358.3 | 1.390 mW / **223.3** | −37.7 % |
  | ARUN windows, unit delay | 2.196 mW / 352.8 | 1.353 mW / 217.3 | −38.4 % |
  | whole window incl. bus wait, SDF | 2.200 mW / 503.1 | 1.360 mW / **311.0** | −38.2 % |
  | ARUN Sequential / Clock / Comb., SDF | 1.131 / 0.992 / 0.107 mW | 0.643 / 0.638 / 0.109 mW | |

  Modelled (v2c_08, coarse plan): −32 to −35 % in the ARUN windows; measured −37.7 %.

## Item 3: opt/formal

- Branch `opt/formal` from opt/flash-ebh e4640f3, commit f0f74ca. Properties live in `formal/props_*.vh`,
  included at the end of the top and of qspi_fetch under `ifdef FORMAL` only (synthesis and simulation never
  read them; Yosys `read_verilog -formal` replaces the SYNTHESIS define with FORMAL). Harness
  `formal/tmac_formal.v`: every input free, ena = 1. Driver `formal/run_formal.py`: Yosys `sat -tempinduct`
  (built-in SAT, k-induction), rst_n low for 4 steps from an arbitrary state, 6-step initial sequence.
- **P_EBH proven** [VERIFIED, formal/out/results.json]: an EBh command always drives FFh on all four IOs in
  the two mode clocks; the instruction goes out MSB first on IO0 alone (EBh and 6Bh); 6Bh never drives
  IO1..IO3. 1-inductive with three helper invariants (command-phase /CS, bitn range, IO1..IO3 enable),
  1.6 s. With the "mode bits AAh" mutant it is not provable (no short trace: an EBh command needs hundreds of
  host-SPI clocks after reset).
- P_SELECT (flash and RAM A never selected together, RAM B never, unselected SCK low, no double drive) and
  P_TCEM (RAM /CE low ≤ 400 clk = 8 µs at 50 MHz): no counterexample within the bounded run, k-induction
  does not close by 12 steps without invariants. Next: abc pdr (OSS CAD Suite).
- SymbiYosys with **abc pdr** (OSS CAD Suite, `formal/tmac.sby`, opt/formal c24565f): every register starts
  arbitrary, checks begin one clk after the first synchronised reset, x constants from out-of-range selects
  become unconstrained after techmap (sound). Results so far [VERIFIED, sby logs]:

  | task | property | result |
  |---|---|---|
  | ebh | (5) EBh sends FFh mode bits on all four IOs; instruction MSB first on IO0; 6Bh never drives IO1..3 | **PASS** (unbounded) |
  | resume | (3) every open/re-open puts exactly the next undelivered byte's address on the IOs (6Bh and EBh), shadow pointer built from the interface | **PASS** (unbounded) |
  | lemma19_free | mutant #19's lemma without the SPI limit (control) | pending |
  | mut19_select_free | (1) on mutant #19 without the SPI limit (control) | **FAIL as expected**: host SCK much faster than f_clk/16; X_ACQ → X_GO with flash /CS low; RAM /CS falls with the flash selected |
  | select, tcem, lemma19_spec, mut19_select_spec | (1), (2), (6) | running |

  Mutant controls (scratch copy, committed sources untouched): P_RESUME fails on "address nibbles 5 and 4
  swapped" and P_EBH on "mode bits AAh" (traces in 2 s); "ptr skips a chunk's first byte" against
  P_RESUME: no verdict within 20 min (inconclusive); unmutated control: PASS.
- Mistake: the P_TCEM counter first ignored reset, so PDR's trace counted /CE-low time from an arbitrary
  pre-reset state (a /16 burst) across the reset; fixed (the monitor restarts with rst), rerunning. Same for
  the first P_RESUME comparison in reset cycles (ptr's reset is asynchronous). Neither was a design issue.
- OSS CAD Suite 2026-12-08 (`oss-cad-suite-windows-x64-20261208.tgz`, 589,650,310 B, SHA-256
  09590761…0914e = the release's published digest) downloaded to `ternary-silicon/ext/` (user folder, not
  on PATH), with the owner's permission.

## Mistakes

- 9 Dec: `git checkout src/qspi_fetch.v` (to undo a temporary mutant in opt/formal) also removed the
  uncommitted FORMAL include line in that file. Seen at once (grep count), re-added, committed (f0f74ca),
  P_EBH re-proven. Mutants are now applied only to committed files.

## Item 5 (R = 8 at 3x2): design constraints, written before any RTL (not started)

Owner's rule: protocol only as a superset; READ_ACC (40h) and READ_RAW (41h) keep returning rows 0-3 exactly
as today, new opcodes for rows 4-7; all A/v1/C tests pass unchanged. What depends on ROWS in the O4+O2 top
(`tt_um_msohair_tmac2c.v`, parameter ROWS = 4):

| ROWS-dependent item | R = 4 today | what keeps A/v1/C unchanged |
|---|---|---|
| NOUT_B, NRAW_B (READ_ACC 8 B, READ_RAW 12 B) | rows 0-3 | 40h/41h index rows 0-3 only; new opcodes (proposed 42h, 43h) read rows 4-7 |
| NBYTES = weight bytes per chunk (LOAD_W, flash CHUNK) | 4 | **a default-off row-mode bit**: off = 4-byte chunks into rows 0-3 (A's flash images and C's streams unchanged), on = 8-byte chunks. LOAD_W's pointer wraps at 4 when off |
| NW_B (READ_W, 4 codes per byte) | 5 B | rows 0-3 first (row-major), so a 5-byte read is unchanged; rows 4-7 follow |
| BIST signature (BIST_EXPECTED, READ_S) | over 4 rows | fold only rows 0-3 into the MISR so READ_S and PASS stay identical |
| sat_byte (STATUS data byte), any_rsat, uo[5] ANY_SAT | 4 sticky bits | rows 0-3 in bits 3:0 as today; rows 4-7 in bits 7:4 (today 0) only with the mode bit on [owner to confirm] |
| ACC_W, the 5-column chunk, RAM path (activations) | – | unchanged |

Start from B's lrc2 config (CI 41309116865: 3x2, calibrated LAYERS_RC, post-GRT repair margin 20 %),
fixing only the clock root first (lrc2: root `clkbuf_0_clk` fanout 16, cap 0.237 pF > 0.2 at max_ss; B's
final run cleared it with `CTS_DISTANCE_BETWEEN_BUFFERS` 70 µm but its PnR-only max_transition made data
slew worse, so only the clock-root setting is carried). m = 2 first, then m = 3. Stop and report at > 78 %
utilisation or any slew violation. Modelled: R = 8, m = 2 +37.4 % (3x2 ~73 %), m = 3 +45.0 % (~76 %).
