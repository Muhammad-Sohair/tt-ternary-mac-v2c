# v2c_07 — real-workload simulation, optimisation (no fabrication) and the ISIEA 2027 paper

Started 2026-12-08. Progress log for the owner's five-phase brief of 8 Dec: Phase 1 pull/inventory/
reconstruct (by 10 Dec), Phase 2 regression + real TriLM workload (by 12 Dec), Phase 3 design-space
exploration without fabrication (freeze 20 Dec), Phase 4 paper draft (by 27 Dec), Phase 5 final checks
(by 30 Dec). Paper deadline 31 Dec 2026; the owner submits.

Tags as in the other notes: `[VERIFIED]` with its source, `[CALCULATED]`, `[ESTIMATE]`, `[UNKNOWN]`.
C's status everywhere: **signed off with the Tiny Tapeout SKY130 flow, not fabricated.**

Branches (all on `tt-ternary-mac-v2c`): `docs/refresh` (Phase 1 docs), `paper/sim` (Phase 2),
`opt/<name>` (one per optimisation), `paper/draft` (the paper). Tags `signoff-c`, `signoff-a`,
`signoff-v7` and the A and B repos are never touched.

## Phase 1 — 8 Dec

### 1.1 Machine and tools: the environment in SESSION_HANDOFF no longer exists

The PC was rebuilt around 13 Nov (`E:\_restore_pending\_install.log`, `_restore.log` dated 13 Nov 2026).
Found on 8 Dec:

| item (from SESSION_HANDOFF "Where things are") | state on 8 Dec |
|---|---|
| clone `E:\extras\portfolio\ternary-silicon\v2c` | **absent**; re-cloned there from GitHub (main = 818b180). No uncommitted work could be lost: there was no clone |
| `..\v2c_gl` (local GL workspace; probes `test_xtrace.py`, `netcone.py`, `depth.py`) | **absent**. These were never committed (not in any branch of v2c, v2, v2b) |
| `scratchpad\c_local\quick.sh` (local LibreLane synthesis), `~/v2c_local` in WSL | **absent** |
| `../v2c_mutation.log` | absent; the committed logs `notes/v2c_mutation_*.log` are the record |
| WSL Ubuntu with its own Docker engine, `ghcr.io/librelane/librelane:3.0.14`, PDK in `~/pdk` | Ubuntu was **re-created 29 Nov**: no `docker`, no `~/pdk`, no image. `sudo` needs a password |
| iverilog 12, cocotb 2.1, mingw32-make | **none installed**. GNU Make 4.4.1 (winget `ezwinports.make`) is on PATH; MSYS2 base is in `C:\msys64` without iverilog or make |
| Python | 3.14.10 (default), 3.11, 3.12 (uv) available; no venv |
| LaTeX | MiKTeX `pdflatex` and `latexmk` on PATH; no Tectonic |
| `gh` | logged in as the owner; scopes gist, read:org, repo, workflow `[VERIFIED: gh auth status]` |

Consequence: nothing can be simulated until a simulator is installed (owner's decision, rule 3), and the
post-reset X scan (`test_xtrace.py`) has to be rebuilt (§1.6).

### 1.2 Repositories (read-only except v2c) `[VERIFIED: git]`

All cloned to `E:\extras\portfolio\ternary-silicon\` with every remote branch and tag:

| folder | repo | HEAD | tags / notes |
|---|---|---|---|
| `v2c` | tt-ternary-mac-v2c (public) | main 818b180 | `signoff-c` (annotated) → **debe305df2c08a01beee14d587cecadae834daf9** |
| `v2` | tt-ternary-mac-v2 (A, public) | main 2c24307 | `signoff-a` (annotated) → d180bca |
| `v2b` | tt-ternary-mac-v2b (B, public) | main d419df3 | branches eval/lrc1, eval/lrc2, eval/final. GitHub's archived flag is **false**; "archived" in the handoffs means stopped |
| `v1` | tt-ternary-mac (public) | main fee5df7 | `signoff-v7` (annotated) → 613be60; `practice-counter-v1` |
| `v3` | tt-ternary-mac-v3 (private) | main 1893215 | v3 parked 5 Nov (v3_01) |
| `LLM-on-a-FPGA` | public | main 2c60720 | `Software/weight_packer.py` (older packer) |
| `zedboard-llm` | private | master 65e8d81 | **`QUANTIZATION_CONTRACT.md`, `PAPER_DATA.md`, `PACKING_FORMAT.md`, `LICENSING_MEMO.md`, `scripts/pack_trilm.py`, `scripts/trilm_reference.py`** |

C checks:
- Remote `https://github.com/Muhammad-Sohair/tt-ternary-mac-v2c.git`.
- `git diff signoff-c main -- src` is **empty**: src/ on main is byte-identical to debe305. The 19 files
  changed since are SESSION_HANDOFF, notes (v2c_00, v2c_06, two logs), test result XMLs, `test/sdf/*`
  (the SDF harness), `test/test_c.py` (one Timer rounding line, v2c_06 §3), `test/test_devkit.py`,
  `test/test_reset.py`. No design file changed.
- A: GDS run 40677816085 built bf91db5; `signoff-a` = d180bca adds notes and devkit only (src/, info.yaml,
  docs/ identical between the two).
- v1: GDS run 40570454913 built 17c1460 on `eval/4x5-acc24-v3b`, an ancestor of `signoff-v7` = 613be60
  (src/ and info.yaml identical; 613be60 adds notes).

### 1.3 Sign-off evidence saved outside git

Location: `E:\extras\portfolio\ternary-silicon\ci-artifacts\<design>_run<id>\` (`gh run download`, all
artifacts of each run: `tt_submission`, `GDS_logs`, `gatelevel_test_results`, `gds_render`,
`precheck_reports`). Expiry dates read from the GitHub API on 8 Dec:

| run | repo / commit | artifacts expire |
|---|---|---|
| 41912700855 (C) | v2c main debe305 | 2 Feb 2027 |
| 40677816085 (A) | v2 main bf91db5 | 26 Jan 2027 |
| 40570454913 (v1) | v1 eval/4x5-acc24-v3b 17c1460 | 25 Jan 2027 |
| 41295299103 (B) | v2b main d5b47f4 | 30 Jan 2027 |
| 41309116865 (B lrc2) | v2b eval/lrc2 91672c5 | 30 Jan 2027 |
| 41316591374 (B final) | v2b eval/final 4e6bbc3 | 30 Jan 2027 |

Also saved (`tt_submission` only), as known-bad inputs for validating the rebuilt X scan (§1.6):
`C_xbad_run41888474394` (000cb05, the `a_ptr[0]` X; netlist md5 5213d332…) and `C_xbad_run41902595956`
(b32e844, the `qspi_fetch.ptr[2]` X; md5 5f6f89b4…). Both runs concluded `failure` (their gl_test).

C's run, checked after download `[VERIFIED: files in C_signoff-c_run41912700855]`:
- netlist `tt_submission/tt_um_msohair_tmac2c.v` md5 **50f6b113266a64c4d64a5902bb95234c** = handoff's
  `50f6b113…` = `final/pnl/tt_um_msohair_tmac2c.pnl.v` (same md5);
- per-corner SDF for all 9 corners in `56-openroad-stapostpnr/<corner>/`; SPEF min/nom/max in
  `55-openroad-rcx/` and `final/spef/`; `final/metrics.json` (313 keys); renders `gds_render/gds_render.png`
  and `final/render/tt_um_msohair_tmac2c.png`;
- `final/metrics.json`: utilisation 0.7929; die 75,602.5 µm², std-cell 57,536.4 µm²; slew, cap, fanout
  violations 0 at all 9 corners; setup WS +5.2276 ns (max_ss), hold WS +0.1002 ns (min_ff); magic DRC 0,
  route DRC 0, LVS errors 0, antenna violating nets/pins 0/0. These match v2c_06.
- Flow `[VERIFIED: tt_submission/pdk.json, commit_id.json, resolved.json; .github/workflows/gds.yaml]`:
  LibreLane 3.0.14, sky130A open_pdks **8afc8346a57fe1ab7934ba5a6056ea8b43078e71**, commit debe305, TT app
  "main 37f5534a", `TinyTapeout/tt-gds-action@ttsky26d`; `LAYERS_RC` = lrc2 (met1–met4 per min/nom/max),
  `DESIGN_REPAIR_MAX_SLEW_PCT` 20, `GRT_DESIGN_REPAIR_MAX_SLEW_PCT` 20, `CTS_DISTANCE_BETWEEN_BUFFERS` 70.
- `power__total` 4.98 mW (internal 2.93, switching 2.05, leakage 8.5e-8 W). Which corner the flow reports
  this at, and its activity assumption, are `[UNKNOWN]` until read from the 54/56 step logs (Phase 3 O1b).
- **Skew, two definitions.** metrics.json `clock__skew__worst_setup__corner:max_ss_100C_1v60` = 0.572 ns;
  the handoff's 0.426 ns at max_ss is the spread of `report_clock_latency` (1.715 − 1.289 ns, v2c_06 §2).
  Both are real; they measure different things. The paper and dse.csv must name which one they use and
  use the same one for A, B and C.

Long-term keeping (suggestion, owner decides): the six folders total several GB. Zip each run folder and
keep (a) a copy on the external/backup drive, and (b) for the paper's artifact, only the small items
(netlists, SDF, SPEF, metrics, renders, logs of steps 54–60) as release assets on the anonymous mirror
once it exists. GitHub release assets do not expire; Actions artifacts do.

### 1.4 Inventory of C

Out of date (fixed on `docs/refresh`, §1.5):
- README: title "in development", status "RTL not written … not signed off, not submitted"; no v2c notes
  index; run instructions only for A's suite.
- info.yaml: description without the PSRAM; `uio[6]` "RAM_A_CS_N (held high)" although the RTL drives it
  (`uio_out[6] = r_csn`, `tt_um_msohair_tmac2c.v` l.491). `uio[7]` "held high" is correct (constant 1).
- docs/info.md: header "(in development)"; "External hardware" says both RAM selects are driven high;
  "How to test" has no RAM example.
- test/README.md: titled "TMAC2 tests", lists only A's 14 tests and 2 of the 3 devkit tests; none of C's.

Referenced but not in the repo:
- `test_xtrace.py`, `netcone.py`, `depth.py`, `quick.sh` (SESSION_HANDOFF, v2c_05): local-only, lost (§1.1).
- `test/sdf/flops.txt` (sdf/README, for `test_sdfclk`): generated per netlist, never committed; regenerate
  from the netlist.
- `pack_trilm.py`, `QUANTIZATION_CONTRACT.md`: live in zedboard-llm, not here (correct references, other repo).
- Inherited from A/v1 and harmless: `src/tt_um_msohair_tmac.v`, `tt_um_msohair_tmac2.v`, `runs/wokwi/...`,
  `sdc/Sdc.tcl`, `warning.log` (flow outputs or the older designs' files).

Documented vs existing tests `[VERIFIED: cocotb decorators in test/*.py]`: test.py 14 (incl.
`test_internal_saturation`, skipped at GL unless `TMAC_GL_SLOW=1`), test_c 10, test_float 1, test_reset 1,
test_devkit 3, test_devkit_c 1, sdf/test_sdfclk 1, sdf/test_sdfprobe 1; `psram_model.py` 10 pytest
self-tests. Before 8 Dec, test/README documented 16 of these.

TODO/FIXME/TBD: none in code. `[UNKNOWN]`/`[UNVERIFIED]` items still open:
- v2c_01 §7: #1 tCH/tCL wording, #2 cross-mode RAM reset (bench), #3 C0h after reset (irrelevant), #4 SIO
  low during tPU (bench), **#5 W25Q128JV note 6 (4-byte alignment) — Phase 3 O2 settles it**, #6 store's
  board revision, #7 1k vs 10k pull-ups.
- v2c_02: the same, plus the cross-mode reset.
- v2c_04: three TT-app points (moot while C is not being fabricated).
- v2_02: real pad/mux round trip (bench); v2_04: shuttle list (moot).
- SESSION_HANDOFF: B's residual long nets `[UNVERIFIED]` as to cause (O5).

TriLM: **no TriLM-to-flash-image packer and no real-matrix test exist** in v2c or any chip repo
(`git grep -i trilm` on *.py/*.v: no hits). What exists: `pack_stream`, `pack_acts`, `TMAC2C`,
`matvec_c` in `test/tmac_model.py`; v2_01 scheduled the packer for 28–30 Oct and it was not written. The
FPGA side has everything Phase 2 needs to reuse (zedboard-llm): the contract (model
`SpectraSuite/TriLM_99M_Unpacked`, 112 ternary linears, per-tensor scale folded in as {−s, 0, +s};
activations per-token absmax `round(x/s_x)` clamped to ±127; output `sat16(acc >>> shift)` per §C-3),
`trilm_reference.py` (`hw_matmul` implements exactly that), and PAPER_DATA §3.10 B2 for the shift policy
("max-sized": `req_shift = max(0, ceil(log2(max|acc| / 32767)))` per tensor; to re-read in Phase 2).
Licence: LICENSING_MEMO records the model card as Apache-2.0 (fetched 21 Sep) and recommends shipping the
packer, not derived blobs; re-check the card before committing any derived data.

### 1.5 Docs refreshed (`docs/refresh`, docs only, no src/)

README (status, v2c notes index, RAM path in the sketch, how to run C's suites), info.yaml (description,
`uio[6]`), docs/info.md (header with status, RAM hand example as step 5, External hardware), test/README
(C's tests, the third devkit test, GL options). The RAM hand example is the devkit's R2 stage
(`devkit/tmac_bringup.py` `r2_hand_example`), which `test_devkit_c` runs against the RTL.

### 1.6 Reconstruction plan (only from verifiable sources)

| needed for | item | source | how it is validated |
|---|---|---|---|
| all phases | Windows sim stack: venv + cocotb 2.1 + Icarus 12 + a make | test/requirements.txt, v2c_06 §2 (Icarus 12) | A's test.py 14/14 at RTL reproduces |
| GL/SDF | sky130A at 8afc8346 (`sky130_fd_sc_hd` only) via `ciel` in a user folder | resolved.json / pdk.json in the run's `tt_submission` | GL suites on debe305's netlist reproduce v2c_06 |
| rule 7 | **post-reset X scan** (replaces the lost `test_xtrace.py`): cocotb test that resets the GL netlist and walks every named net in the netlist hierarchy, failing on any X/Z after reset | method in v2c_05 §1 and SESSION_HANDOFF §2 | must **flag** the two known-bad netlists (41888474394: `a_ptr[0]`; 41902595956: `qspi_fetch.ptr[2]`) and **pass** debe305's |
| O4/O2 | local quick synthesis | v2c's `src/config.json` + LibreLane 3.0.14 | same netlist stats as the CI synthesis step on debe305 |
| SDF | `flops.txt` | grep of the netlist's flop instances | `test_sdfclk` reproduces v2c_06 §2 latencies (1.356–1.632 ns max_ss) |

LibreLane locally needs Docker in WSL (needs `sudo`, i.e. the owner). Without it, synthesis/STA/power run
in GitHub Actions on the `opt/*` and `paper/sim` branches (slower per iteration, not blocking).

CI on `docs/refresh` (a3f772b; src/ = debe305) `[VERIFIED: Actions logs]`: docs workflow 47926625039
success (datasheet builds from the new info.yaml/info.md); test workflow 47926625413: A's `test.py` at
RTL **TESTS=14 PASS=14 FAIL=0** under `iverilog 12.0-2build2` (Ubuntu 24.04 apt) and cocotb 2.1.0, 78.55 s
simulated-run wall time as cocotb reports it. CI therefore already provides the sign-off toolchain
(Icarus 12 + cocotb 2.1) without any local install. GDS run 47926625929 on the same commit: its netlist
should equal debe305's byte for byte (md5 50f6b113…) if the flow is reproducible; result logged when done.

### 1.7 Mistakes and corrections (mine)

- My first test count read test.py as 13 tests: the regex stopped at the `)` inside
  `@cocotb.test(skip=GL and not os.environ.get(...))`. Reading the file gives 14. No report used the 13.

### 1.8 Decisions needed from the owner

1. Install Icarus Verilog 12 (system-wide) — see the Phase 1 report for the options.
2. Docker engine inside WSL Ubuntu for local LibreLane (needs `sudo`), or rely on GitHub Actions.
3. Phase 2 needs PyTorch + transformers in a project venv (user-level, not system-wide) and the ~785 MB
   TriLM_99M_Unpacked download (contract §E); proceeding unless told otherwise.
