# v2c_09: Track B progress log (from 9 Dec 2026)

## Final status (11 Dec 2026): Track B closed

- **Paper**: frozen at private-repo commit e5fabf3 (11 Dec). Further changes only with the owner's approval
  after reading the PDF. No tags or releases; the private repo is tagged only when the owner submits.
- **Signed off** (C standard: nine-corner STA clean, DRC/LVS/antenna/precheck clean, RTL/GL/SDF x3 suites,
  X scan, mutation with control, TriLM exact, identical second CI run; none fabricated):
  - O4+O2, the main design: opt/flash-ebh 10fe28e, CI 47983872481 (the baseline).
  - O4+O2 at 60 MHz, same netlist and layout: opt/clk60 53c751b, CI 48211357530.
  - Coarse clock gating, five gates (SPI gate split): opt/cg-coarse 3d2a41f, CI 48250214986; energy per MAC
    230.9 pJ in compute windows (-35.6 %), power run 48257488968; clock insertion vs STA passes at three
    corners with a 4-cycle reset warm-up in the test.
  - Clock gating at 60 MHz, same netlist and layout: opt/clk60-cg2 d90752a, CI 48370269769 (DSE table only).
  - O4+O2 at 66 MHz, same netlist: opt/clk66 644b2e4, CI 48214774667: signed off in simulation/STA; silicon
    risk: 3.5 ns pad read margin, SCK at the 33 MHz pad limit.
- **Formal** (opt/formal 4539d58, PDR, unbounded, main design's RTL; FORMAL-only includes leave the netlist
  unchanged, CI 48376840850): select exclusivity, EBh mode byte, resume address and the 8-µs RAM /CS limit
  (four bounds + hand sum, 333 of 400 clk) proven; each has a mutant that is refuted.
- **Open**: the #19 lemma (direct proof inconclusive after 12 h; the one fallback attempt reached no verdict
  in 3 h). #19 stays "argued equivalent (hand proof)".
- **Explored and stopped**: first gating run (CI 48212272945, antenna-diode fanout violation); gating with PnR
  max fanout 7 (CI 48218020317, new clock-root fanout violation, util 78.8 %); gating at 60 MHz on that first
  netlist (CI 48221226400); 8 rows at 3x2, slew margin 20 % (CI 48222134915) and 40 % (CI 48249648812): slew
  violations both times, no further 8-row runs unless the owner asks.
- Nothing running at close (no local jobs, no CI in progress); every branch worked on in Track B is pushed.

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
- **C-standard regression at 60 MHz on the run's own netlist and SDF** [VERIFIED, `runs/CLK60_clk60_p2a`,
  serial-safe private TEMP per job, every testbench clock 16.666 ns]: RTL test 14/14, test_c 12/12,
  test_float, test_reset, test_devkit 3/3, test_devkit_c; unit-delay GL test 14/14 (TMAC_GL_SLOW), test_c
  12/12, test_float, test_reset; **X scan clean** (5,352 nets, no X in 16 cycles, netlist md5 cc86b7c0…);
  **SDF max_ss / min_ff / nom_tt**: test 14/14, test_c 12/12, test_float at each, 0 SDF errors and 0
  warnings; **mutation** 39 (38 faults + control): 37 caught, survivors control #0 and #19 (argued equivalent,
  hand proof, v2c_05). **Full-matrix TriLM RTL** at 60 MHz (`runs/CLK60_trilm_rtl`, `_ebh`): 512×512 q_proj at /2, /4,
  /8, the A (LOAD_FC) path at /4 and down_proj (512×1280), with 6Bh and with EBh: 10/10 exact (512 outputs
  each). Cycle counts equal the 50 MHz runs (e.g. /2 EBh 1,898,583 clk = `runs/o2_trilm_rtl`; /2 6Bh
  2,190,343 = `runs/o2_trilm_rtl_6bh`): at 60 MHz q_proj /2 EBh takes 31.6 ms [CALCULATED: clk / 60 MHz].
  Worst RAM /CE low at /8: 5.30 µs (< 8 µs tCEM).
- **Status: O4+O2 at 60 MHz SIGNED OFF to the C standard (9 Dec)**, every check on its own netlist and SDF
  at 16.666 ns. The design itself is unchanged (identical netlist and layout to O4+O2, 10fe28e/47983872481).
  dse.csv row "O4+O2 at 60 MHz (same netlist)" added (`tools/dse/rebuild.sh`). No tag (tags need the
  owner). Paper: draft change sent to the owner for approval only; the paper is unchanged.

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
- **Silicon bring-up check, not a paper item** (owner, 9 Dec): the project clock's duty cycle at 60/66 MHz
  (RP2 sys clock 120/132 MHz, PWM divisor 2) is UNVERIFIED; the SDC assumes 50 %. Every flop is
  rising-edge, so the duty cycle does not enter flop-to-flop timing; it does enter the clock-gate variants
  (the ICG latches its enable while clk is low) and the pad/mux round trip of SCK. At bring-up: measure the
  clock pin (scope) before running S8/F4 at 60 MHz.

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

### Item 2: skew and gated-domain hold (owner's question, 9 Dec) [VERIFIED, `tools/cg_clock_report.py`]

`runs/CG_clock_report.json` (CI 48212272945) and `runs/O2_clock_report.json` (47983872481). Flops per clock
domain (CLK net traced back through the clock tree): ungated 313, accumulators 100, SPI datapath 55, BIST
48, dot pipeline 44 (= 560).

- The 1.422 ns "skew" (LibreLane `clock__skew__worst_setup`) is a **clock-gating check**, not flop-to-flop:
  launch flop `_6762_` (`bist_go`, ungated, clock latency 1.906 ns at max_ss) to the BIST ICG's CLK pin
  (`u_cg_bist.u_icg`, 0.734 ns), plus the 0.25 ns uncertainty. CTS puts the four ICGs at the first tree level
  (`clknet_1_x__leaf_clk`) and the ungated flops at the leaves, so every gating check sees this; its hold
  slack is ≥ +1.89 ns (max_ss) and its setup is met (worst design setup +4.434 ns).
- Flop-to-flop latency spread (`report_clock_latency`), O4+O2 → gated: max_ss 0.264 → 0.466 ns, nom_tt
  0.146 → 0.251, max_ff 0.107 → 0.179 ns (about 1.7-1.8× at every corner): CTS balances the gated
  subtrees only partly. (My first reading compared the gated spread with O4+O2's skew metric: wrong
  quantity, corrected here.)
- Worst hold slack on paths that start or end in a gated domain, per corner (O4+O2's overall worst hold in
  brackets): max_ff +0.095 (+0.098), min_ff +0.097 (+0.098), nom_ff +0.097 (+0.098), max_tt +0.311
  (+0.292), min_tt +0.302 (+0.288), nom_tt +0.306 (+0.290), max_ss +0.857 (+0.823), min_ss +0.842
  (+0.812), nom_ss +0.849 (+0.819). At the ff corners the worst is dot pipeline → accumulators
  (`_6873_` → `_7068_`); at tt/ss a BIST or SPI self-loop. Hold is met everywhere, at O4+O2's margin.
- Proposed (not run): **`CTS_BALANCE_LEVELS: true`** (OpenROAD `clock_tree_synthesis -balance_levels`:
  equalises the number of tree levels across clock-gate cells), currently unset in this flow.
- Config check (9 Dec) [VERIFIED, `git show origin/eval/lrc2:src/config.json` in the B repo, read only]: B's
  lrc2 config and O4+O2's differ in exactly two keys: `CTS_DISTANCE_BETWEEN_BUFFERS` (lrc2 unset, O4+O2 70 µm,
  the clock-root fix from A's clean-up and B's final run) and `DESIGN_REPAIR_MAX_SLEW_PCT` (lrc2 40, O4+O2
  20). The calibrated `LAYERS_RC`, `GRT_DESIGN_REPAIR_MAX_SLEW_PCT` 20 and post-GRT repair are shared. So
  "lrc2 with the clock root fixed" = O4+O2's config at 3x2 with the design-repair slew margin at lrc2's 40 %
  (or C's 20 %): one of the two must be chosen for the first R = 8 run [owner to confirm; default: C's
  config unchanged at 3x2, i.e. the clock-root fix included and the margin at 20 %].

### Item 2: the fanout-margin run, and the result: coarse gating EXPLORED (9 Dec)

Owner's go: one setting, a placement-only max fanout of 7, sign-off at 8; stop at any new violation.
opt/cg-coarse 5708d2e: `PNR_SDC_FILE` = base SDC + `set_max_fanout 7`, `SIGNOFF_SDC_FILE` = base SDC
(pinned; the sign-off checks.rpt shows limit 8). CI 48218020317: gds, gl_test, precheck, viewer success.
[VERIFIED, `tools/dse/run_compare.py` → `runs/CG_vs_CG2.json`, metrics `runs/CG2_metrics.json`]

| | O4+O2 47983872481 | gated 48212272945 | gated + PnR fanout 7, 48218020317 |
|---|---|---|---|
| utilisation / std-cell | 75.11 % / 54,504.8 µm² | 76.82 % / 55,746 | **78.79 %** / 57,172.3 |
| setup WS max_ss / nom_ss / min_ss | +6.039 / +6.124 / +6.241 | +4.434 / +4.648 / +4.913 | +4.724 / +4.932 / +5.184 |
| hold WS max_ff / nom_ff / min_ff | +0.098 / +0.098 / +0.098 | +0.095 / +0.097 / +0.097 | +0.103 / +0.103 / +0.101 |
| hold WS tt (max/nom/min), ss (max/nom/min) | .292/.290/.288, .823/.819/.812 | .306/.304/.301, .845/.840/.833 | .305/.303/.300, .848/.842/.838 |
| slew / cap violations, every corner | 0 / 0 | 0 / 0 | 0 / 0 |
| fanout violations, every corner | 0 | 1: `fanout185/X` (8 gates + diode) | 1: **`clkbuf_0_spi_dclk/X` 16 > 8** (clock) |
| skew metric max_ss / flop latency spread max_ss | 0.465 / 0.264 | 1.422 / 0.466 | 1.443 / **0.718** |
| DRT antenna diodes / largest diode-net load | 8 / 5 | 20 / 9 | 20 (18 + 2) / 8 |
| DRC / LVS / antenna | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |

- The setting did what it was for: no diode net above 8 loads (largest 8).
- A new violation appeared instead: CTS builds each gated subtree with its own root buffer; the SPI
  datapath's (55 flops) `clkbuf_0_spi_dclk` drives 16 cluster loads in this run (8 in the first gated run:
  `clkbuf_0_u_core.clk_dot` 8, `clk_acc` 4, `bist_clk` 4 in both). Clock nets are built by CTS, which the
  PnR max fanout does not constrain; the same layout-dependent pattern as A's clock-root fanout 16.
  Utilisation also rose past the ~78 % line (78.79 %), and the flop latency spread grew to 0.718 ns.
- Owner's rule (9 Dec): any new violation → stop, no second setting. **Coarse clock gating is recorded as
  EXPLORED.** What it showed [VERIFIED]: −37.7 % pJ/MAC in the ARUN windows and −38.2 % per MAC including bus
  wait (power run 48216229376 on the first gated netlist), all RTL suites pass, hold met at O4+O2's margin.
  Candidate fixes for a later attempt (not run): `CTS_BALANCE_LEVELS` (above), or a CTS max-fanout/cluster
  setting for gated subtrees; each would be one setting on its own run.

## Item 5: opt/r8 started (9 Dec)

- Branch `opt/r8` from opt/flash-ebh e4640f3 (O4+O2). 686f661 (RTL) + 74564ed (tests, model, mutants, docs,
  `tiles: "3x2"`). Flow config: O4+O2's unchanged (= lrc2 + the clock-root fix + design-repair slew margin
  20 %). RTL: ROWS = 8; FCFG bit 5 **R8** (reset 0). R8 = 0: 4-byte chunks and LOAD_W wrap at 4 (rows 4-7
  keep their reset weights, zero), i.e. the 4-row chip; R8 = 1: 8-byte chunks into rows 0-7. READ_ACC 40h /
  READ_RAW 41h return rows 0-3 exactly as before; **READ_AH 42h / READ_RH 43h** return rows 4-7; BIST
  writes and folds rows 0-3 only (signature A97Eh unchanged); STATUS flag byte rows 4-7 in bits 7:4;
  FSTAT config byte bit 5; READ_W 10 bytes (rows 0-3 first). qspi_fetch: run-time chunk length (CHUNK 8,
  CHUNK_LO 4), nibble counters 5 bits.
- Model `test/tmac_model_r8.py` (TMAC8, subclass of TMAC2C; BIST signature = A's, 8-row stream matvec =
  integer arithmetic). Tests `test/test_r8.py`: readout + LOAD_W wrap in both modes + RSAT through 42h;
  flash matvec (8-row groups) at /2 /4 /8 /16 with 6Bh and EBh; ARUN matvec /2 /4 /8 with 6Bh and EBh
  (tCEM monitor, bus rules); mode switch.
- RTL [VERIFIED, `runs/r8_rtl_base`, `runs/r8_test_r8_rtl*.log`]: **unchanged suites pass with R8 = 0**:
  test 14/14, test_c 12/12, test_float, test_reset, test_devkit 3/3, test_devkit_c; test_r8 4/4.
- Mutation: 47 = the 39 (mutant 10 retargeted to the new nibble counter) + 8 R8 mutants (bit 5 ignored,
  reset keeps R8, LOAD_W always wraps at 8, 42h/43h read rows 0-3, fetch length ignores R8, chunk address
  wraps at 8 with R8 = 0, BIST folds rows 4-7); test_r8 added to the mutation runs. Running (2 shards).
- CI gds 48222134915 (74564ed, 3x2): running. Stop rule: > 78 % utilisation or any slew violation.

### 60 MHz + coarse gating, opt/clk60-cg (owner: combine once item 2 is settled) [VERIFIED]

opt/clk60-cg = opt/cg-coarse b9ac0cb (gating RTL, default flow, no PnR SDC) merged with opt/clk60 (b62f688,
plus a datasheet status-line commit). CI 48221226400: gds, gl_test, precheck, viewer success; `runs/CLK60CG_metrics.json`,
`runs/CLK60CG_compare.json`. Setup WS **+1.100 ns** at max_ss (+1.579 min_ss, +1.314 nom_ss), hold +0.095 ns
(max_ff), util 76.82 %, slew 0 / cap 0 at every corner, DRC/LVS/antenna 0, **fanout 1: `fanout185/X` (8 gates
+ antenna diode), the same as the first gated run**: the netlist and layout are those of CI 48212272945 (see
netlist md5 8ca24a52… and zeroed-GDS md5 f6d6e4c2… identical to 48212272945's), timed at 16.666 ns. Status: **explored** (fails the C standard on that fanout violation, as
opt/cg-coarse).

### Item 5: first hardening run (R = 8, m = 2, 3x2) → STOPPED by the owner's rule (slew violations)

CI 48222134915 (opt/r8 74564ed, O4+O2's flow config at 3x2): gds, gl_test, precheck, viewer success.
[VERIFIED, `runs/R8_metrics.json`, `runs/R8_compare.json`, artifacts `ci-artifacts/R8_r8_run48222134915`]

| | value |
|---|---|
| die / std-cell / utilisation / GPL | 114,858 µm² / 81,755.9 µm² / **73.74 %** / 72.77 % (under the ~78 % line; model 73.0 %) |
| setup WS | +1.089 ns max_ss, +1.504 nom_ss, +1.917 min_ss; ff/tt ≥ +10.3 ns |
| hold WS | **+0.065 ns** (min_ff), +0.066 nom_ff, +0.067 max_ff, tt ≥ +0.269, ss ≥ +0.815 |
| skew metric / flop latency spread (max_ss) | 0.455 / 0.286 ns |
| **max-slew violations (pins)** | **max_ss 50, nom_ss 35, min_ss 21, max_tt 4**, other corners 0 |
| max-cap / DRC / LVS / antenna | 0 / 0 / 0 / 0 |
| max-fanout | 5, every one = 8 loads + 1-2 detailed-routing antenna diodes (`f_r8` 8 + 2; `fanout599/605/690`, `wire1285` 8 + 1); 67 diodes inserted (62 + 5) |

Slew, max_ss: 50 pins on 10 nets. Worst four are activation registers driving the broadcast to all 8 rows'
adder trees across the 3x2 die: `u_core.a[1][7]` (dfxtp_2, 3 loads, 1.274 ns, +0.524 over 0.75), `a[3][6]`
(+0.382), `a[4][5]` (+0.269), `a[3][7]` (+0.033); then a nor3b_2 into one long-wire load (+0.316) and five
logic nets of 5-7 loads (+0.001 to +0.096). B's lrc2 (8 rows, 3x2) had 4 slew pins on one net (+65 ps) with
the design-repair slew margin at **40 %**; this run used O4+O2's 20 %.

**Owner's rule (9 Dec): slew violations → stop and report.** m = 3 not run; no flow tuning. Candidate next
steps, one setting each, for the owner to choose (none run):
1. `DESIGN_REPAIR_MAX_SLEW_PCT` 40 (exactly B's lrc2 + the clock-root fix): repair targets a lower slew.
2. A PnR-only max fanout of 7 (as opt/cg-coarse's second run) for the five diode-induced fanout violations.
3. RTL: duplicate the activation registers per half array (two copies of `a`, each feeding four rows) to
   halve the broadcast wire; an RTL change, so the C standard's RTL/GL work again.
RTL evidence [VERIFIED]: unchanged A/v1/C suites pass with R8 = 0, test_r8 4/4; **mutation 47 (46 faults
+ control): 45 caught, survivors control #0 and #19** (argued equivalent, hand proof, v2c_05); all 8 R8 mutants caught
(`runs/r8_mut`).
Throughput gain (+37.4 % modelled) not confirmed by an RTL run yet.

- Mistake (9 Dec): the R = 8 DSE row's first name contained "=" ("R = 8"), which `build_dse.py --extra
  name=...` splits on (the same slip as in v2c_07); the rebuild failed after `rebuild.sh` had already
  truncated `paper/data/dse.csv`, and that empty file went out in db9b2d9. Fixed in the next commit: the
  variant is "O4+O2, 8 rows (FCFG R8), m 2, 3x2", the table is rebuilt (26 rows), and rebuild.sh now writes
  a temp file and moves it only on success.

### 66 MHz stretch (opt/clk66): verification

- CI 48214774667 (644b2e4): gds, gl_test, precheck, viewer success; netlist md5 cc86b7c0… and zeroed GDS
  4f4a477f… = O4+O2's again; **setup WS +1.191 ns** (max_ss), hold +0.098, skew 0.465, slew/cap/fanout 0,
  DRC/LVS/antenna 0 [VERIFIED, `runs/CLK66_metrics.json`].
- Local verification on its netlist and SDF at 15.152 ns (`runs/CLK66_clk66_p2a`, `_trilm*`) [VERIFIED]:
  RTL test_c 12/12, test_float, test_reset, test_devkit 3/3, test_devkit_c; GL test_c 12/12, test_float,
  test_reset, X scan clean; SDF max_ss/min_ff/nom_tt test_c 12/12 and test_float, 0 SDF errors/warnings;
  TriLM 8 groups GL + SDF max_ss + SDF min_ff, 6Bh and EBh: 6/6 pass.
- **Testbench defect found (mine)**: test.py's timing-window cases use 2.5 × CLK_NS as a synthetic delay;
  at 15.152 ns that is 37.879999999999995 ns in floating point, which cocotb's Timer rejects ("Unable to
  accurately represent … with the simulator precision of 1e-12"), so `test_flash_timing_windows` errored
  at RTL and in all three SDF corners, and the mutation batch's control was "caught" (every shard: 0
  survivors), i.e. that batch meant nothing. Fixed on opt/clk66 05598d6 (delays rounded to whole ps; at
  60 MHz and 50 MHz the values are unchanged). Rerunning test.py (RTL, SDF × 3) and the full mutation batch
  on 05598d6 with the 48214774667 netlist (`runs/CLK66_rerun`); the stale shard of the first batch was
  stopped. Then full-matrix TriLM RTL. **Reproducible** [VERIFIED]: attempt 2 of 48214774667 success,
  netlist md5 cc86b7c0… and zeroed GDS 4f4a477f… identical.
- Rerun on 05598d6 [VERIFIED, `runs/CLK66_rerun`]: RTL test 14/14 (timing windows incl.), SDF max_ss /
  min_ff / nom_tt test 14/14 each (0 SDF errors/warnings); GL test 14/14 (first batch, unaffected: it
  runs the first 4 timing cases); **mutation 39: 37 caught, survivors control #0 and #19**.
- Full-matrix TriLM RTL at 66 MHz [VERIFIED, `runs/CLK66_trilm_rtl`, `_ebh`]: 10/10 exact (q_proj /2 /4 /8,
  A path, down_proj; 6Bh and EBh), cycle counts equal to 50/60 MHz; worst RAM /CE low 4.82 µs at /8.
- **Status: O4+O2 at 66 MHz passes every check of the C standard (9 Dec)** on its own netlist and SDF at
  15.152 ns (same netlist and layout as O4+O2). Silicon caveats, not checks: read-timing setup margin
  3.5 ns at sample k = 2 with the 20 ns round trip (fails above ~23.5 ns; k = 3 needs rt_min ≥ 13.7 ns),
  and SCK 33 MHz at the pad output limit. **Owner's label (9 Dec): "signed off in simulation/STA; silicon
  risk: 3.5 ns pad read margin, SCK at the 33 MHz pad limit".** No tag. Nothing about 66 MHz in the paper.
- Pad budget (unchanged, v2c_08): 3.5 ns setup margin at sample k = 2 with a 20 ns round trip (fails above
  ~23.5 ns); SCK 33 MHz = the pad output limit. Status stays **explored** unless every check passes.

### Item 3 status (9 Dec, 11:40)

- PROVEN with abc pdr (unbounded, any input sequence after the first reset): P_SELECT, P_EBH, P_RESUME.
- **Inconclusive after 3 h of PDR**: P_TCEM (RAM /CE low ≤ 400 clk; PDR reached frame 398 near the 400-clk
  bound, `formal/sby_tcem_3h.out`) and P_LEMMA19 with the SPI-limit assumption (frame 57,
  `formal/sby_lemma19_spec_3h.out`). Both were stopped by my 3-h `timeout`, which kills SymbiYosys without
  a DONE line (why the watcher saw nothing). Restarted at 11:37 with a 12-h limit (owner: keep going).
  Fallback if still open: split P_TCEM into small counters (SCK edges per /CE-low burst ≤ the longest
  burst, divider never /16 while /CE is low, SCK phase length = 2^div clk) and give the #19 lemma helper
  invariants for k-induction, as P_EBH needed.
- Mutant "ptr skips a chunk's first byte" against P_RESUME: inconclusive at 20 min; the owner's one longer
  retry (2 h limit) **refuted it**: abc pdr FAIL after 17 min 51 s, counterexample on the shadow-pointer
  check (`fv_next == ptr`) [VERIFIED, scratch `formal/sby_mut_ptrskip_2h.out`]. So all three mutant
  controls fail their property and the unmutated design passes. The retry ran in the scratch copy. Its first start failed at once (the scratch copy lacked the
  generated mutant-19 file the config now lists; no proof time spent), restarted 11:38.

## Owner's decisions, 9 Dec (fourth round)

1. Paper: 60 MHz sentence approved as worded and added (private repo 7d30118, sec. V) with the DSE row
   (blank s/token; the DSE figure plots s/token, so the row is in data/dse.csv only) and claims 66-67.
   Rebuilt: 5 pages, anon_check PASS, overlap 0.00 % vs 133 sources, no undefined refs/overfull boxes.
2. 66 MHz labelled as above (dse.csv, this log). No tag.
3. Next 8-row run approved: design-repair slew margin 40 % (exactly lrc2 + clock-root fix). Watch memory and
   runtime (C crashed in post-GPL repair at 14 GiB with 40 %); hang/OOM/6-h limit = the result, no retry.
4. Clock gating: revert the PnR fanout-7 constraint; fix the clock-root fanout in RTL (energy share per gated
   group; drop the SPI ICG if it saves < ~3 % of ARUN energy, else split it in two ≤ 8-sink ICGs); RTL
   re-verify, one hardening run; full C standard only if clean. CTS_BALANCE_LEVELS: not now.
5. Formal: let the 12-h proofs run; then the split/helper-invariant plan if still open.
6. At most 10 concurrent CPU jobs. 7. Priority: paper → gating RTL fix → 8-row run → the rest.

### Item 2 (owner's fourth round): energy share per gated group and the RTL fix

Energy share per group [CALCULATED, `tools/power/cg_group_share.py` → `paper/data/cg_group_share.json`, from
the ARUN-window reports of the same workflow, O4+O2 48004668229 vs gated 48216229376; the reports give class
totals only, so: Sequential internal / 560 flops per flop (all dfxtp_2/dfrtp_2, clocked every cycle in
O4+O2), the measured Clock-class drop (992.3 → 638.1 µW) split by gated flops; the group savings sum to
842.0 µW against the measured 840.5 µW]:

| group | flops | flops' share of ungated ARUN power | saving, % of ungated ARUN energy |
|---|---|---|---|
| accumulators + sat flags | 100 | 9.0 % | 15.3 % |
| dot pipeline | 44 | 4.0 % | 6.7 % |
| BIST | 48 | 4.3 % | 7.3 % |
| host SPI datapath | 55 | 4.9 % | **8.4 %** |

The SPI group saves ~8.4 % (> the owner's ~3 % line), so it is **split, not dropped**: spi_slave's own
datapath (29 flops) keeps its ICG; the top's command registers (have_op, op, idx, w_ptr, s_data: 27 flops)
get their own ICG `u_cg_cmd` (enable rst | stop | rx_valid; stop is now a spi_slave output). opt/cg-coarse:
371669e reverts the PnR fanout-7 constraint (5708d2e), 3d2a41f is the split + 2 mutants (47 total, all
patterns apply). RTL [VERIFIED, `runs/cg3_rtl`]: test 14/14, test_c 12/12, test_float, test_reset,
test_devkit 3/3, test_devkit_c. Hardening run: CI 48250214986 (3d2a41f). Full C standard only if clean.
- 8-row second run (slew margin 40 %): CI 48249648812 (opt/r8, started 07:09 UTC; 6-h limit 13:09 UTC).

### Gating with the SPI gate split (opt/cg-coarse 3d2a41f): CI 48250214986 CLEAN (9 Dec)

[VERIFIED, `runs/CG3_metrics.json`, `runs/CG3_compare.json`] gds, gl_test, precheck, viewer success; 5 ×
dlclkp_1. Util **77.34 %** (GPL 76.49 %), std-cell 56,121.3 µm²; setup WS +5.633 ns (max_ss), +5.802 nom_ss,
+5.989 min_ss; hold WS +0.095 (max_ff), +0.096 nom/min_ff, tt ≥ +0.299, ss ≥ +0.839; **slew 0 / cap 0 /
fanout 0 at every corner**; DRC/LVS/antenna 0; 12 DRT antenna diodes, largest diode-net load 7; skew metric
1.428 ns (clock-gating checks, as before), flop latency spread 0.445 ns at max_ss (O4+O2 0.264).
Owner's rule: clean → full C standard on this netlist (md5 30fc2d46…): local regression and TriLM
(`runs/CG3_cg-coarse_*`, 6 + 2 jobs), CI attempt 2 for reproducibility, power run 48255048895 (same workflow,
src 3d2a41f) for the before/after pJ/MAC; full-matrix TriLM RTL after the regression.
- Mistake (9 Dec): power run 48255048895 failed at its first step ("no valid artifacts found to download"):
  I dispatched it while attempt 2 of 48250214986 (the reproducibility rerun) was in progress, and the
  download resolved to that attempt, which had no artifacts yet. Nothing was measured; re-dispatched,
  unchanged, after attempt 2 completes.
- Gating split, reproducible [VERIFIED]: attempt 2 of 48250214986 success; netlist md5 30fc2d46… and zeroed
  GDS md5 e298d35c… identical to attempt 1. Power re-dispatched after attempt 2: run 48257488968.

### Item 5, second run (slew margin 40 %): CI 48249648812 → still slew violations; item 5 stops (9 Dec)

[VERIFIED, `runs/R8B_metrics.json`, `runs/R8B_compare.json`] opt/r8, one setting changed from the first run:
`DESIGN_REPAIR_MAX_SLEW_PCT` 20 → 40 (= B's lrc2 + the clock-root fix). gds, gl_test, precheck, viewer
success; **44 min** wall time (07:09 → 07:54 UTC), post-GPL repair 9.6 s: no hang, no OOM.

| | first run (20 %) | second run (40 %) |
|---|---|---|
| utilisation / std-cell | 73.74 % / 81,755.9 µm² | 74.59 % / 82,705.6 µm² |
| setup WS max_ss / hold WS worst | +1.089 / +0.065 ns | +0.986 / +0.099 ns |
| max-slew pins max_ss / nom_ss / min_ss / max_tt | 50 / 35 / 21 / 4 | **15 / 8 / 8 / 0** |
| worst slew (max_ss) | +0.524 ns, `u_core.a[1][7]` | +0.336 ns, `u_core.a[3][6]` (then `a[1][6]` +0.274) |
| max-fanout (all from DRT antenna diodes) | 5 | 4 (`load_slew493` 6 + 6 diodes; `wire1393` 8 + 2; `fanout759` 8 + 1; `wire1332` 6 + 3) |
| DRT diodes | 67 | 79 |
| cap / DRC / LVS / antenna | 0 | 0 |

Owner's rule (approved one run, no retry, no second setting): the slew violations remain, so **item 5 is
explored and stopped**. The remaining slew is on the activation registers broadcasting to all eight rows'
adder trees; the RTL option (two copies of the activation registers, four rows each) is the one left
untried. dse.csv row added.
- Gating split, power [VERIFIED, `runs/power_ci_48257488968`, same workflow, inputs signoff_run 48250214986,
  src 3d2a41f, trilm_ebh 1; 4,096 MACs, busy windows equal to O4+O2's within 3 ns]: ARUN windows 1.438 mW,
  **230.9 pJ/MAC (−35.6 % vs O4+O2's 358.3)**; whole window incl. bus wait **322.4 pJ/MAC (−35.9 % vs 503.1)**.
  The single-SPI-gate version measured 223.3 / 311.0: the fifth ICG and its clock buffers cost ~7.6 pJ/MAC.
- Gating split, TriLM 8 groups on its netlist: GL, SDF max_ss, SDF min_ff, 6Bh and EBh: 6/6 pass, SDF fully
  annotated [VERIFIED, `runs/CG3_cg-coarse_trilm*`]. Regression (RTL/GL/SDF × 3, X scan, mutation 47) running.
- Gating split, mutation (first batch, `runs/CG3_cg-coarse_p2a`): survivors #0 (control), #19 and **#43 "CG:
  SPI datapath clock without stop"**. Cause: after the split, `stop` on spi_slave's gate only clears the bit
  counter etc. at CS_n high, which matters only after a transaction aborted mid-byte; test.py's
  `test_spi_abort_and_reset` drives exactly that but the mutation runs filtered test.py to `test_flash_`.
  The fault is real (a stale bit count would misalign the next transaction). Harness fixed (opt/cg-coarse
  7470870: filter `test_flash_|test_spi_abort`, testbench only); the whole batch of 47 is rerun on that
  harness (`runs/CG3_mut2`).
- Two more mistakes, mine, found by checking the rerun: (1) the `|` in COCOTB_TEST_FILTER is a pipe in
  make's recipe shell, so 7470870's test.py runs produced no results and every mutant, #19 included,
  counted as caught (rerun stopped; ae91861 used two entries); (2) test.py's abort test does not expose
  #43 anyway: it raises CS_n with the last SCK fall, and that SCK-fall enable clears the bit counter in
  the same cycle. New `test/test_cg.py` (112765f): aborts after 1, 4, 7 bits, SCK low for 4 phases, then
  CS_n high; passes on the RTL, fails on #43 (next transaction misaligned). Harness check on four
  mutants (`runs/CG3_mutcheck`): #0 survives, #1 caught, #19 survives, #43 caught. Full batch of 47
  rerun with test_c + test.py flash tests + test_cg (`runs/CG3_mut2`).
- Gating split, C-standard regression on its own netlist and SDF [VERIFIED, `runs/CG3_cg-coarse_p2a`]: RTL test
  14/14, test_c 12/12, test_float, test_reset, test_devkit 3/3, test_devkit_c; unit GL test 14/14, test_c 12/12,
  test_float, test_reset; **X scan clean** (5,433 nets, no X; gated clock nets included); SDF max_ss / min_ff /
  nom_tt test 14/14, test_c 12/12, test_float, 0 SDF errors/warnings. Mutation: rerun on the fixed harness
  running (shards 1 and 3 done: 12/12 and 10 caught + #19). Still to run: test_cg at GL and SDF, full-matrix
  TriLM RTL.
- Gating split: test_cg on its netlist [VERIFIED, `runs/CG3_testcg`]: RTL, unit GL, SDF max_ss / min_ff / nom_tt
  pass (0 SDF errors). `tools/regress.py --extra-module` adds a variant's own test module to the RTL/GL/SDF
  jobs. Full-matrix TriLM RTL (6Bh, EBh) running; mutation shard 2 (holds "BIST clock without busy", which
  hangs BIST until the harness timeout) still running.
- Gating split, full-matrix TriLM RTL [VERIFIED, `runs/CG3_trilm_rtl`, `_ebh`]: 10/10 exact (q_proj /2 /4 /8, A path,
  down_proj; 6Bh and EBh), cycle counts identical to O4+O2's (gating changes no cycle). Only mutation shard 2
  remains for the C standard.
- Mutation harness defect (found 9 Dec, 17:50; it also explains this morning's 5-h gating shard): mutate_c ran
  each test module with `subprocess.run(..., timeout=7200)`; on a hang (mutant #42 "BIST clock without busy"
  never finishes BIST) the timeout kills only make, the simulator keeps the output pipes open, and run() waits
  for ever. Fixed on opt/cg-coarse (Popen + communicate(timeout), `taskkill /T` on timeout, a hang counts as
  caught; timeout 30 min per run, the unmutated design needs < 7 min). The stuck shard was released (it had
  recorded #2-#38: 10 caught, then stopped at #42); #0, #42 and #46 are rerun on the fixed harness
  (`runs/CG3_mut42`).
- Gating split, mutation complete [VERIFIED, `runs/CG3_mut2` (shards 0, 1, 3; shard 2's #2-#38) on harness
  112765f, `runs/CG3_mut42` (#0, #42, #46) on 9cc2f58, which differs only in killing a hung run]: **47 entries
  (46 faults + control), 45 caught, survivors #0 (control) and #19 (argued equivalent, hand proof, v2c_05)**; all 8 clock-gate
  mutants caught (#42 "BIST clock without busy" by the 30-min timeout: BIST never finishes).
- **Status: O4+O2 + coarse clock gating (SPI gate split, opt/cg-coarse 3d2a41f, CI 48250214986) SIGNED OFF to
  the C standard (9 Dec)**: clean sign-off at nine corners (slew/cap/fanout 0, setup +5.633, hold +0.095),
  DRC/LVS/antenna/precheck clean, reproducible rerun, RTL/GL/SDF × 3 suites incl. test_cg, X scan clean,
  mutation 47 mutants (46 faults + control): 45 caught, survivors control and #19, TriLM exact (full matrix RTL; GL and SDF, 6Bh and EBh). Energy: 230.9 pJ/MAC in the
  ARUN windows (−35.6 %), 322.4 pJ/MAC incl. bus wait (−35.9 %), same workflow as O4+O2. No tag (owner).
  Not in the paper (frozen; nothing new after 20 Dec without the owner's approval).
- 8-row second run (owner's request, 9 Dec): resources and how it ended [VERIFIED, `tools/dse/run_resources.py`,
  steps' process_stats.json]: CI 48249648812, 07:09:48 → 07:54:04 UTC (44 min), all four jobs success, ended
  normally (no hang, no OOM, well inside the 6-h limit). Post-GPL repair (the step where C once peaked at 14 GiB
  with the 40 % margin): 9.5 s, 383 MiB peak RSS (first run, 20 %: 9.3 s, 382 MiB). Peak RSS of the whole flow
  2 GiB, in detailed routing (1,842 s; first run 3,146 s); post-GRT repair 109 s, 608 MiB. Sum of step
  runtimes 2,122 s (first run 3,366 s). Recorded as **explored**; no further 8-row runs until the owner asks.
- Stalled-shard re-check (owner, 9 Dec) [VERIFIED, every runs/*_driver.log with mutation jobs]: C (`p2a`), O4,
  O4+O2, 60 MHz, 66 MHz (rerun) and 8-row batches: every shard finished with a result line per mutant, no
  timeout, no empty result, no traceback. The longest, 8-row shard 0 (7,359 s), is 24 mutants × three modules
  incl. test_r8 (~5 min each), not a stall. The only stalled shards were on opt/cg-coarse: the first gating
  RTL's shard 2 (b9ac0cb, 17,585 s, stopped; that single-SPI-gate RTL is superseded and its mutation is not
  claimed anywhere) and the split design's shard 2 (5,712 s and 11,009 s), now covered completely by the fixed
  harness (`runs/CG3_mut2` + `runs/CG3_mut42`: 47 mutants = 46 faults + control, 45 caught, survivors control
  and #19).

### 60 MHz + coarse clock gating (opt/clk60-cg2 d90752a): CI 48370269769 CLEAN (9 Dec)

[VERIFIED, `runs/CLK60CG2_metrics.json`] Owner's approved run: the signed-off gating variant (opt/cg-coarse,
3d2a41f RTL) with only the clock period changed (16.666 ns). gds, gl_test, precheck, viewer success; **netlist
md5 30fc2d46… = the gating variant's**; setup WS **+2.299 ns** (max_ss), hold +0.095 (max_ff), util 77.34 %,
slew/cap/fanout 0, DRC/LVS/antenna 0. Full C standard started (local regression + TriLM, CI attempt 2).
dse.csv only, not the paper.

### Item 3: the 12-h proofs and the owner's one fallback attempt (9 Dec)

- P_TCEM (direct 400-clk counter) and P_LEMMA19 (with the SPI limit): **no verdict after 12 h of abc pdr**
  (both "DONE (ERROR, rc=16)" at 23:37:00 = the 12-h timeout; P_TCEM stood at frame 400 for hours, P_LEMMA19
  restarted anytime passes). Owner's fallback, one attempt (opt/formal, 3-h cap each, started 23:40):
  - **tcem_split** (`formal/props_ram.vh`, in psram_ctl): T1 divider never /16 and constant while /CE is low;
    T2 every SCK phase ≤ 2^div clk (hcnt ≤ half in the running states); T3 ≤ 80 SCK edges per /CE-low;
    T4 drain ≤ 8 clk; /CE low only in CMD/ADDR/WAIT/DATA/DRAIN/END. Composition by hand: /CE-low ≤ 81 × 4 +
    8 + 1 = 333 clk < 400 (8 µs at 50 MHz).
  - **lemma19h_spec**: the lemma plus the hand proof's key step as a helper: never X_ACQ with a pending
    LOAD_FC compute and a fetch in flight (SPI limit assumed).
  If either is still open at the cap it is logged as open and stays out of the paper (owner).
- 60 MHz + gating, reproducible [VERIFIED]: attempt 2 of 48370269769 success; netlist md5 30fc2d46… and zeroed
  GDS md5 e298d35c… identical to attempt 1, and identical to the 50 MHz gating variant's (48250214986): the same
  layout, timed at 16.666 ns.
- 60 MHz + gating, C standard on its own netlist and SDF at 16.666 ns [VERIFIED, `runs/CLK60CG2_*`]: RTL test
  14/14, test_c 12/12, test_float, test_reset, test_devkit 3/3, test_devkit_c; unit GL test 14/14, test_c 12/12,
  test_float, test_reset; X scan clean (5,433 nets); SDF max_ss / min_ff / nom_tt test 14/14, test_c 12/12,
  test_float, 0 SDF errors/warnings; test_cg RTL, GL, SDF × 3 pass; mutation 47 mutants (46 faults + control): 45 caught,
  survivors control and #19, argued equivalent, hand proof (#42 caught by the 30-min timeout); TriLM 8 groups GL + SDF max_ss/min_ff, 6Bh and EBh 6/6; full-matrix
  TriLM RTL 10/10 exact. **Status: signed off to the C standard at 60 MHz (10 Dec)**; dse.csv only, not the
  paper (owner).

### Item 3: fallback result (10 Dec)

- **tcem_split: PASS** (abc pdr, unbounded, 50 min 09 s, `formal/sby_tcem_split.out`, opt/formal 4539d58): T1
  divider never /16 and constant while RAM /CE is low, T2 every SCK phase ≤ 2^div clk, T3 ≤ 80 SCK edges per
  /CE-low, T4 drain ≤ 8 clk, /CE low only in the command states. With the hand sum: RAM /CE low ≤ 333 clk
  < 400 clk (tCEM 8 µs at 50 MHz). **Non-vacuous**: mutant "RAM commands accepted at /16" (x_div_bad = 0) fails
  T1 in 45 s (`runs/formal_evidence/mutant_ram_at_div16_tcem_split.out`). Evidence copied to runs/formal_evidence.
- **lemma19h_spec: OPEN** (one attempt, 3-h cap reached at 02:40, frame 109, no verdict). Logged open; out of
  the paper (owner). The direct P_LEMMA19 was also open after 12 h.
- Paper (owner's conditional approval: add the 8-µs proof if it reaches a verdict before 18 Dec): Tab. III row
  "formal: PSRAM chip-select low ≤ 8 µs | RTL (PDR, unbounded) | four bounds proven, sum 333 of 400 clk; mutant
  refuted", claim 73 (private repo 66d9ff3). Rebuilt: 5 pages, abstract 200 words, anon PASS, overlap 0.00 %,
  no undefined refs/overfull boxes; repo PRIVATE. The #19 lemma (open) is not in the paper.

## Owner's final cleanup (10 Dec): corrections before the freeze

1. **Clock-gating sentence.** The formal rows of the verification table were proven on the main design's RTL
   (opt/formal = O4+O2 RTL + FORMAL-guarded includes), not on the gated RTL, and the clock-insertion
   comparison (test_sdfclk: SDF clock arrival vs. STA latency) was only run on O4+O2 (`runs/o2_sdfclk_*`;
   no gated or 60 MHz run). The paper's sentence is narrowed to the simulation, gate-level and mutation
   checks, with the clock-insertion comparison named as not run (wording in the private repo); claim 71
   lists what was not run on the variant. Note: in the PDF the verification table is Table II (metrics
   is Table III); claims.csv labels corrected (rows 55-65, 72, 73 → Tab.II; rows 2, 3, 41 → Tab.III).
2. **Mutation counts, reconciled** [VERIFIED, logs named]:

   | design | mutants (faults + control) | caught | survivors | source |
   |---|---|---|---|---|
   | O4+O2 (paper's design), 60 MHz, 66 MHz | 39 (38 + 1) | 37 | control #0, #19 | `runs/O2_flash-ebh_p2a`, `runs/CLK60_clk60_p2a`, `runs/CLK66_rerun` |
   | 8 rows (opt/r8) | 47 (46 + 1) | 45 | control, #19 | `runs/r8_mut` |
   | coarse gating, split SPI gate (50 MHz), first harness (3d2a41f) | 47 (46 + 1) | 42 of 45 finished | control, #19, #43; #42 and #46 never finished (shard 2 hung on #42) | `runs/CG3_cg-coarse_p2a` |
   | same, + test_cg (112765f) | 47 (46 + 1) | 43 of 45 finished | control, #19; #42 and #46 never finished (shard 2 hung again, killed at the 7,200-s limit) | `runs/CG3_mut2` |
   | same, hang fix (9cc2f58): #0, #42, #46 rerun | 3 | 2 (#42 by the 30-min timeout, #46) | control | `runs/CG3_mut42` |
   | gating at 50 MHz, combined (signed-off count) | 47 (46 + 1) | 45 | control, #19 | `runs/CG3_mut2` + `runs/CG3_mut42` |
   | gating at 60 MHz (same netlist) | 47 (46 + 1) | 45 | control, #19 | `runs/CLK60CG2_clk60-cg2_p2a` |

   "45 of 46 faults caught" and "45 of 47 mutants caught" are the same result (the control is not a fault and
   must survive). test_cg did not change the number of mutants (47 since 3d2a41f added the two command-register
   gate mutants #44/#45): it turned #43 from survived into caught; the hang fix let #42 finish (caught by the 30-min timeout) and #46, queued behind it in
   shard 2, run (caught).
   The 60 MHz gating run (d90752a, both fixes) finished all 47 in one pass: 45 caught.
   **#42 ("BIST clock without busy") counts as caught via the 30-min timeout: a hang is detected.** With the
   BIST clock gated off the BIST never finishes, so the test run hangs; test/mutate_c.py (9cc2f58 onward)
   kills the process tree after MUT_TIMEOUT_S = 1800 s and records the mutant as caught (log line "test []:
   TIMEOUT after 1800 s (process tree killed)", `runs/CG3_mut42`, `runs/CLK60CG2_clk60-cg2_p2a`). The
   unmutated design finishes every module run in minutes. This detail stays out of the paper (owner).
   Every text now says "47 mutants (46 faults + control): 45 caught; survivors
   control and #19". dse.csv holds no mutation numbers (checked), so nothing to change there.
3. **#19 is argued equivalent (hand proof), not proven**: its formal lemma stayed open (12-h PDR, then the
   one fallback attempt, 3 h). The paper's mutation row and paragraph, claims 35/64/67/71 and these notes
   (here and v2c_07) now say so.
4. **8-µs hand sum, written out** (claim 73 notes carry the same text; terms checked against
   src/psram_ctl.v and formal/props_ram.vh on opt/formal 4539d58):
   - Worst-case divider: /8 (div = 2). T1 excludes /16 (div = 3) while RAM /CS is low and keeps the divider constant for the whole command.
   - Clocks per SCK phase at /8: 2^2 = 4 clk (T2: hcnt <= half = 2^div - 1, and every tick reloads hcnt, so a tick comes every half + 1 clk).
   - /CS falling to the first SCK edge: one phase, 4 clk (the S_GAP tick drives /CS low and reloads hcnt; the first S_CMD tick toggles SCK).
   - Maximum edges: 80 (T3, proven). The longest real command, a 10-byte read, has 78 (16 instruction + 12 address + 12 wait + 38 data); the sum uses the proven 80.
   - Edges 2 to 80, one phase apart: 79 x 4 = 316 clk.
   - After the last edge, one more phase in S_DATA before S_DRAIN (reads only): 4 clk.
   - Drain: <= 8 clk (T4).
   - S_END: /CS rises at the end of its first clk: 1 clk.
   - No other term: /CS is low only in S_CMD, S_ADDR, S_WAIT, S_DATA, S_DRAIN and S_END (the fifth assertion of the same task, proven); S_IDLE and S_GAP keep it high.
   - **Sum: 4 + 316 + 4 + 8 + 1 = 333 clk < 400 clk (8 µs at 50 MHz): 6.66 µs at 50 MHz, 5.55 µs at 60 MHz.**
   - At /16 (div = 3, phase 8 clk) the same sum is 8 + 79 x 8 + 8 + 8 + 1 = 657 clk = 13.14 µs at 50 MHz (10.95 µs at 60 MHz), over the 8-µs limit; even the real 78-edge read gives 8 x 79 + 8 + 1 = 641 clk = 12.82 µs. Hence T1: the chip refuses RAM commands at /16 (x_div_bad), and the mutant that removes that refusal fails T1 in 45 s.
   **The formal includes only add assertions** [VERIFIED]: CI 48376840850 hardened opt/formal 4539d58 (all three
   `ifdef FORMAL` includes in the RTL): netlist md5 **cc86b7c0…** and zeroed-GDS md5 **4f4a477f…**, identical to
   the signed-off O4+O2 (47983872481).
5. Reported (no new runs; answers from the logs): the 8-row run 48249648812 (numbers above: 74.59 %, slew
   15/8/8/0 pins at max_ss/nom_ss/min_ss/max_tt, 44 min, peak 2 GiB, ended normally, explored) and the
   stalled-shard re-check (none on other branches; the opt/cg-coarse ones are covered by the fixed harness).
6. After this cleanup Track B is closed: no new variants or runs unless the owner asks; the paper is frozen
   except for fixes the owner approves after reading it.

## Owner's decisions (11 Dec): narrowed wordings, one bounded clock-insertion attempt, freeze

- Both narrowed wordings approved and applied (gating sentence and the 60 MHz sentence: simulation,
  gate-level and mutation checks, clock-insertion comparison named as not repeated); claims 67/71 match.
  Private repo aa07aaa; 5 pages, abstract 200 words, anon PASS, overlap 0.00 %, no undefined refs/overfull
  boxes; PRIVATE.
- #42 timeout note added next to the mutation table (above).
- **Bounded clock-insertion attempt (owner, 11 Dec; config only)** [VERIFIED, `runs/*_sdfclk_*/sdfclk_result.json`,
  driver `runs/sdfclk_drivers/sdfclk_run.py` + `flops_list.py`]. Same preparation as tools/regress.py's SDF jobs
  (variant tree at its rev, its own CI netlist and SDF, patch_lib, fold_ic, sdf_flat_names); flops.txt = every
  flop with a CLK pin (the generator reproduces the O4+O2 list exactly, 560). Criterion fixed before the runs:
  every flop sees the edge, 0 SDF errors/warnings, sim min/max within 5 ps of STA min/0.95 and max/1.05 (5 %
  derate in all three sign-off STAs). Test file: the copy behind the O4+O2 row (`runs/o2_sdfclk_*`); the
  committed test/sdf/test_sdfclk.py prints two flops by name from an older netlist (`_8004_`, `_7931_`) and
  stops with KeyError on current netlists (first attempt, all 7 runs); the measurement code is identical.

  | run | flops seen | sim min-max (ns) | STA min/0.95, max/1.05 (ns) | result |
  |---|---|---|---|---|
  | control: O4+O2 50 MHz, max_ss | 560/560 | 1.583-1.682 | 1.584 / 1.685 | pass (= the published row) |
  | O4+O2 at 60 MHz (CI 48211357530), max_ss | 560/560 | 1.583-1.682 | 1.584 / 1.685 | pass |
  | same, min_ff | 560/560 | 0.585-0.620 | 0.587 / 0.621 | pass |
  | same, nom_tt | 560/560 | 0.877-0.933 | 0.878 / 0.934 | pass |
  | gating (CI 48250214986, 3d2a41f), max_ss | 313/560 | 1.775-1.854 | 1.751 / 2.008 | fail |
  | same, min_ff | 313/560 | 0.657-0.683 | 0.648 / 0.738 | fail |
  | same, nom_tt | 313/560 | 0.981-1.023 | 0.969 / 1.104 | fail |

  0 SDF errors/warnings in all runs. **60 MHz: passes → the clause is dropped from the paper's 60 MHz
  sentence** (owner's rule). Caveat: the 60 MHz SDFs equal the 50 MHz ones except the DATE line, and the test
  applies one clock edge, so the clock period does not enter it; the run confirms the 60 MHz CI's own files.
  **Gating: fails → the clause stays.** 313 = the number of ungated flops (tools/cg_clock_report.py domains);
  the 247 missing = the flops behind the five gates (cmd 27, dot 44, SPI 28, BIST 48, acc 100), and STA's
  earliest and latest latency endpoints (_6881_ dot, _7158_/_7092_ acc) are among them. Cause: the test
  applies one edge from power-up; `rst` comes from a two-flop synchroniser with no reset of its own, so every
  gate enable (`rst | …`) is X at that edge and the gated clocks go 0→X. Needed: clock ≥ 2 cycles with
  rst_n low (synchroniser loaded, every enable 1), then measure on the next edge: a stimulus change in
  test_sdfclk.py, not made (owner's rule). Paper rebuilt (5 pages, abstract 200 words, anon PASS, overlap
  0.00 %, no undefined refs/overfull boxes, PRIVATE); claims 67/71 updated.
- **Paper frozen** after this; no other edits unless the owner approves them after reading the PDF.

## Owner's decisions (11 Dec, second round): test file, gated clock insertion with reset warm-up, refreeze

- **test_sdfclk.py committed** (paper/sim bec34df): the named-flop print skips names not in the netlist. Run
  from that commit on the O4+O2 netlist and SDF at max_ss (`runs/VERIFY_COMMITTED_sdfclk_max_ss_100C_1v60`):
  560/560 flops, 1.583-1.682 ns, 0 SDF errors/warnings: the published row, reproduced before the push.
- **Reset warm-up** (fc5cd1c, owner-approved stimulus change only): SDFCLK_WARMUP clock cycles with rst_n low
  before the measured edge; default 0 = the single edge from power-up. Value 4 = max(4, sync depth 2 + 2).
  **The gated clock-insertion test uses this warm-up**; nothing else in the test or the pass rule changed.
- **How the 247 gated flops reset (RTL, 3d2a41f): (a)** every clock-gate enable ORs in `rst`, e.g.
  `tmac_icg u_cg_acc (.clk(clk), .en(rst | acc_rst | compute_q), .gclk(clk_acc));` (likewise u_cg_dot
  `rst | compute`, u_cg_cmd `rst | spi_stop | rx_valid`, u_cg_bist `rst | bist_busy | bist_go | bist_pin_go`,
  u_spi.u_cg_dp `rst | start | stop | sck_rise | sck_fall | rx_valid`); the gated flops reset synchronously
  (`if (rst ...)`), none asynchronously; the other clears (acc_rst, !active, !spi_active) are in their gate's
  enable too (acc_rst; stop / spi_stop for the first CS-high cycle). No sync-reset flop has its clock off
  during reset.
- Results [VERIFIED, `runs/*_sdfclk_*/sdfclk_result.json`, driver `runs/sdfclk_drivers/sdfclk_run.py`]:

  | run (SDFCLK_WARMUP=4, test from fc5cd1c) | flops | sim min-max (ns) | STA min/0.95, max/1.05 (ns) | result |
  |---|---|---|---|---|
  | control: O4+O2 50 MHz, max_ss | 560/560 | 1.583-1.682 | 1.584 / 1.685 | pass, = the published row exactly |
  | gating (CI 48250214986, 3d2a41f), max_ss | 560/560 | 1.751-2.006 | 1.751 / 2.008 | pass (0.0 / -1.8 ps) |
  | same, min_ff | 560/560 | 0.647-0.737 | 0.648 / 0.738 | pass (-1.3 / -0.7 ps) |
  | same, nom_tt | 560/560 | 0.969-1.104 | 0.969 / 1.104 | pass (0.0 / 0.0 ps) |

  0 SDF errors/warnings in all. STA's earliest and latest endpoints (_6881_ behind the dot gate, _7158_ /
  _7092_ behind the acc gate) are now measured. **All three pass → the clause is dropped from the paper's
  gating sentence** (owner's rule); claims 67/71 updated. Paper rebuilt: 5 pages, abstract 200 words, anon
  PASS, overlap 0.00 %, no undefined refs/overfull boxes, PRIVATE.
- **Paper frozen again** (one-time reopening used); nothing changes unless the owner approves it.
