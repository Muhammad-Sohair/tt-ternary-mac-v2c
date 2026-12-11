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

**Reproducibility of the sign-off run** `[VERIFIED: run 47926625929 artifacts]`: GDS run 47926625929
(docs/refresh, src/ = debe305) gave a netlist **byte-identical** to debe305's (md5 50f6b113…); its
`stats/metrics.csv` differs only in the order of one line (same values); the GDS differs only in its 91
GDSII timestamp fields (BGNLIB/BGNSTR zeroed: both 9,984,914 bytes, md5 62cbf8a3…). gds, gl_test,
precheck, viewer all success.

**All six sign-off runs downloaded** (8 Dec, 03:02): C 644 MB, A 507 MB, v1 459 MB, B main 794 MB, B lrc2
798 MB, B final 877 MB; 4.1 GB with the two known-bad netlists. Each has all five artifacts (GDS_logs,
gatelevel_test_results, gds_render, precheck_reports, tt_submission). Netlist md5: A a1da0a8a…, v1
d334dbd2…, B main 13b93ca1…, B lrc2 209e3171…, B final 98726094….

### 1.7 Mistakes and corrections (mine)

- My first test count read test.py as 13 tests: the regex stopped at the `)` inside
  `@cocotb.test(skip=GL and not os.environ.get(...))`. Reading the file gives 14. No report used the 13.

### 1.8 Decisions needed from the owner

1. ~~Install Icarus Verilog 12~~ — owner, 8 Dec: "install and test it out, use which works best". Done, §2.1.
2. Docker engine inside WSL Ubuntu for local LibreLane (needs `sudo`), or rely on GitHub Actions. Open;
   not needed before O2/O4.
3. PyTorch + transformers in a user-level venv and the TriLM download: done (§2.3), no objection raised.

## Phase 2 — 8 Dec

### 2.1 Local simulation toolchain (installed 8 Dec)

| item | how | version `[VERIFIED: tool output]` |
|---|---|---|
| Icarus Verilog | `pacman -U` of MSYS2's official, signed `mingw-w64-ucrt-x86_64-iverilog-1~12.0-1` (repo.msys2.org). Icarus's own install guide recommends MSYS2 for Windows; the current MSYS2 package is 13.0, so the 12.0 build was installed explicitly to match the sign-off (v2c_06 §2) and CI (`iverilog 12.0-2build2`) | `Icarus Verilog version 12.0 (stable)`; vvp 12.0 |
| make | MSYS2 `mingw-w64-ucrt-x86_64-make` (provides `mingw32-make`) | GNU Make 4.4.1 |
| Python | `py -3.11 -m venv .venv` + `test/requirements.txt` | Python 3.11.9, cocotb 2.1.0, pytest 8.4.2 (as CI: 3.11, cocotb 2.1.0) |
| PDK | ciel 3.3.0 failed on Windows (WinError 32 on its own temp file while extracting); instead the same two release assets (`fossi-foundation/ciel-releases`, tag `sky130-8afc8346…`: `common.tar.zst` 6,421,325 B, `sky130_fd_sc_hd.tar.zst` 127,299,820 B, sizes equal to the release API's) were unpacked with Python's tarfile (`filter="data"`) into `E:\extras\portfolio\ternary-silicon\pdk\ciel\sky130\versions\8afc8346…` | sha256 common be8a5483…, fd_sc_hd 17047505… |
| ML venv (outside the repo) | `E:\extras\portfolio\ternary-silicon\venv-ml`, Python 3.11; torch from download.pytorch.org (CPU), transformers from PyPI | torch 2.15.0+cpu, transformers 5.27.0, numpy 2.4.6 |

`tools/simenv.sh` sets PATH and PDK_ROOT for Git Bash. cocotb's makefiles need a POSIX `sh` on PATH: run
from Git Bash (from PowerShell, mingw32-make falls back to cmd.exe and fails). If MSYS2 is updated with
`pacman -Syu`, iverilog will move to 13.0 unless it is held back; check `iverilog -V` before a run.

First checks: A's `test.py` RTL 14/14 (146 s wall, alone); `test_float` at gate level on debe305's
netlist 1/1.

### 2.2 Post-reset X scan rebuilt and validated

`test/test_xscan.py` (commit 196b9a6), from the method in v2c_05 §1: inputs defined (ui_in = uio_in = 0,
ena = 1), rst_n low 10 clocks, then every named net of the netlist read 1 ns before each of the next 16
rising edges; any X/Z fails; report in `xscan_report.json`.

| netlist | nets | result | matches v2c_05/06? |
|---|---|---|---|
| debe305 (signoff-c), md5 50f6b113 | 5,551 | **clean**, 0 X on all 16 cycles | yes ("no X after reset") |
| run 41888474394 (000cb05), md5 5213d332 | 5,549 | X at cycle 1: `a_ptr[0]`, `_0090_`, `_2124_`, `net947` | yes: "cycle 1, 4 nets: a_ptr[0] and three nets it drives"; `_0090_`, `_2124_` are its traced fan-in |
| run 41902595956 (b32e844), md5 5f6f89b4 | 5,564 | X at cycle 1: `u_fetch.cmd_word[2]`, `net684`, `net685`, `_0244_`, `_2778_` | yes: the `ptr[2]` loop through hold684/hold685 (v2c_06 §4) |

v2c_05 counted 5,554 named nets on 41888474394; this scan counts 5,549 on the same netlist. The
original script is lost, so the 5-net difference (probably which port or alias nets were included)
cannot be traced; it does not change either verdict.

### 2.3 Real-workload data (commit 2e97174)

`tools/trilm_extract.py` with model `SpectraSuite/TriLM_99M_Unpacked`, revision
**61cd2c766000fc544595d6570ad1990017d0cb43** (HF API, lastModified 2024-07-09), licence **Apache-2.0**
(model card front matter and body, checked 8 Dec). All 112 ternary tensors re-checked exactly
{−s, 0, +s}. Prompt (as zedboard-llm's reference): "The capital of France is Paris, and the capital of
Germany is", 13 tokens; primary token = the last.

| tensor | shape | s_w | zeros | max \|acc\| over 13 tokens | max-sized shift | flash image |
|---|---|---|---|---|---|---|
| `model.layers.8.self_attn.q_proj` | 512 × 512 | 0.376709 | 43.7 % | 2,161 | 0 | 52,736 B (128 groups × 103 chunks), sha256 5cc83cd9… |
| `model.layers.8.mlp.down_proj` | 512 × 1280 | 0.542969 | 41.0 % | 4,680 | 0 | 131,072 B (128 × 256), stretch goal |

Consistent with the contract's own calibration (PAPER_DATA §3.10 B2, 99M: q_proj max 2,270, down_proj
4,669, every calibrated shift 0). Note on padding: every TriLM-99M dimension is 512 or 1280, so N is
always a multiple of 4 (no row padding is exercised by real matrices); K = 512 is padded to 515 (3 zero
columns, exercised by q_proj); K = 1280 needs none.

Data committed with a NOTICE (Apache-2.0 §4: origin, licence, modifications); `*.w3`/`*.act_i8` marked
binary in .gitattributes.

### 2.4 Rulings (mine)

- Ruling: activations are captured from the **float** model (no quantisation in earlier layers), then
  quantised per the contract at this projection's input — the test isolates this layer; the
  float-model input differs slightly from what the full hardware pipeline would feed it. Cost if wrong:
  a re-extraction with the artifact-consuming reference (zedboard-llm `trilm_reference.py` TAPMM).
- Ruling: `paper/sim` branches from `docs/refresh` (one v2c_07 log). Cost if wrong: one revert commit.
- Ruling: mutation runs in 4 shards on separate copies (same mutants, same two test runs each).
- Ruling: AWRITE at /8 is sent as one command at SPI f_clk/24 (docs/info.md's rule) instead of test_c's
  one-AWRITE-per-byte helper.

## Phase 3 — design-space exploration (started 8 Dec, owner asleep; rules: O2 RTL and O5 wait for the owner)

### O2 — flash re-open: EBh instead of 6Bh (datasheet check done; RTL NOT started, waiting for the owner)

Source: Winbond W25Q128JV datasheet **Revision F, 27 Mar 2018** (the revision v2c_01 cites), downloaded
8 Dec from the URL in v2c_01 §8, 78 pages, sha256 809f066e…; text extracted with pypdf. `[VERIFIED]`:

| question | answer | where |
|---|---|---|
| EBh clock count before data (SPI mode, QE = 1) | **20 clocks**: instruction 8 (IO0) + address 6 (A23–A0 on IO0–IO3, 4 bits per clock) + mode bits M7–M0 2 + 4 dummy clocks; data from clock 20 | §8.2.11 p.33 text ("four Dummy clocks are required in SPI mode") and Fig. 24a; Table 2 (§8.1.3) row "EBh A23-A16 A15-A8 A7-A0 Dummy(11) Dummy Dummy (D7-D0)" |
| 6Bh, for comparison | 40 clocks: 8 + 24 (address on IO0) + 8 dummy (v2_02, Fig. 20); the meter confirms 47 SCK rises for one open + one 4-byte chunk (40 + 8 − 1) | Table 2 row "6Bh"; test_trilm `setup.fstart.flash_sck` = 47 |
| Continuous-read ("XIP") mode on this part? | **No.** The W25Q128JV defines no continuous-read mode: note 11 of Table 2 "The first dummy is M7-M0 should be set to Fxh"; Fig. 24a caption "(M7-M0 should be set to Fxh)"; §8.2.24/§8.2.25: "The 'Continuous Read Mode' bits M(7-0) must be set to Fxh". Unlike the older W25Q128FV, there is no M5–4 = 10b option, so the instruction byte cannot be skipped on a re-open | p.24, p.34, p.48, p.49 |
| How is the mode exited / can a reset leave the flash stuck in it? | **Moot**: with M7–0 = Fxh every EBh is a complete, self-contained command ended by /CS high; there is no mode to be stuck in. (The datasheet's Enable Reset 66h + Reset 99h, §8.2.37, exists, but nothing depends on it) | as above |
| v2c_01 [UNKNOWN] #5, note 6 "4-bytes address alignment for Quad Read" | The note is attached to the **heading of the whole AC table** ("9.6 AC Electrical Characteristics(6)", p.66), not to one instruction or parameter; the datasheet does not say more. **For C it is satisfied either way**: chunks are 4 bytes, streams start on 256-byte pages, and the arbiter pauses the flash only between chunks (`X_ACQ` waits for `!f_busy`), so every 6Bh (and any EBh) re-open address is a multiple of 4. Status: **[VERIFIED from RTL structure]**; an O2 testbench would add an assertion on every flash command address | p.66; `tt_um_msohair_tmac2c.v` X_ACQ/X_RCHK, `qspi_fetch.v` CHUNK |

**Consequence for C [CALCULATED]:** EBh shortens each re-open from 40 to 20 SCK. SCK per chunk
(v2c_02 §4 form) goes from 18 + 60/m to **18 + 40/m**: at m = 2, 48 → 38 SCK (−21 %). The modelled
seconds per token (calibrated model, O1a) are in the DSE table.

**What the RTL change would be (proposal, not started):** in C's `qspi_fetch`, an EBh variant
selected by a spare FCFG bit (bit 4; reset value 0 = 6Bh, so A/v1 behaviour and the reset state stay
identical): drive the 24-bit address and M7–0 = F0h on IO0–IO3 for 8 clocks (IO1–IO3 output enables
already exist for the RAM path), release all four lines for the 4 dummy clocks, then read as now.
Testbench: the flash model learns EBh (with a check that M7–4 = Fh), PmodBus allows the chip to drive
IO1–IO3 during the EBh address phase only, and asserts every quad-read address is a multiple of 4.
Risk: IO1–IO3 turnaround at /2 (25 MHz): the chip must release IO0–IO3 before the flash drives after
the dummy clocks (4 clocks = 160 ns at 25 MHz; the flash drives only after the last dummy fall).
**Waiting for the owner's go-ahead (brief §7: report before O2's RTL).**

## State at stop (8 Dec ~03:45, usage limit) — SUPERSEDED by "Current state" at the end

Phase 2 (all on paper/sim; logs and summary.json under E:\extras\portfolio\ternary-silicon\runs\):
- **2A reproduced, all pass** (`runs/p2a`, `python tools/p2_table.py ../runs/p2a`): A test.py 14/14 RTL,
  unit GL (TMAC_GL_SLOW=1), SDF max_ss/min_ff/nom_tt; test_c 10/10 and test_float 1/1 RTL/GL/SDF x3;
  test_reset RTL+GL; test_devkit 3/3, test_devkit_c 1/1 (RTL); X scan clean; 0 SDF errors; mutation
  control survived, 26/27 caught, survivor #19 only.
- **2B TriLM**: unit GL and SDF max_ss/min_ff, 8 groups (32 outputs x full K) bit-exact, cos 0.99994;
  RTL and GL cycle-identical (group 0 at /4: 21,735 clk, flash SCK 2,852, RAM SCK 2,018, 52 opens,
  52 RAM reads). Full-matrix RTL runs in `runs/p2b` FAILED at group 127 by design of my own check
  (final prefetch reads erased flash -> ILLEGAL); fixed in 6dba1ed (terminator chunk).
- **Still running when I stopped** (background, local): `runs/p2_final_testc` (test_c at 5 levels on
  the PmodBus fix) and `runs/p2_final_trilm` (5 full-matrix RTL + 3 GL/SDF TriLM jobs on 6dba1ed).
  Check `runs/p2_final_*_driver.log` for "ALL DONE", then
  `python tools/p2_table.py ../runs/p2a ../runs/p2_final_testc ../runs/p2_final_trilm`.
- Whole-model stretch (`runs/trilm_wholemodel.json`): 20 prompts x 17 positions, top-1 318/340
  (93.5 %), top-5 94.6 %, logit cos mean 0.99867 (min 0.98448), all shifts 0 (max |acc| 25,046),
  vectorised path = matvec_c on 24 sampled pairs.
- Testbench bug found and fixed (7ee229a): PmodBus missed a flash /CS fall that was the bus's first event.

Phase 3:
- O1a: `tools/throughput_model.py` written, NOT yet calibrated (needs the p2_final_trilm RTL JSONs
  with x_busy). Measured fact for it: each select window has one SCK rise fewer than the nominal count.
- O1b: CI power run 47934523173 (unit + SDF nom_tt): simulations OK (window 1.03 ms, 4,096 MACs), but
  **the OpenSTA step produced no reports** — debug from the artifact's `sta_*.log`
  (`runs/power_ci_47934523173`). Flow's vectorless: nom_tt 4.23 mW; metrics.json's 4.98 mW = max_ff.
- O2: datasheet check done (section above); RTL waits for the owner.
- O3: not started (model only: QPI header 20 -> 14 SCK).
- O4: per-module Yosys estimate done (core 47 %, top glue 25 %); rejunity HA/FA claim verified from
  its README; plan: generated Dadda CSA of sky130 fa/ha cells under `ifdef SYNTHESIS` (Yosys defines it,
  checked) on `opt/csa-hafa`. Nothing implemented yet.

## Phase 2 — final results (8 Dec, all on commit 6dba1ed or the identical-src p2a run)

Table generated by `tools/p2_table.py` from the runs' summary.json: `paper/data/phase2_table.md`.
Every suite passes; nothing failed on the final commit.

| suite | RTL | unit-delay GL | SDF max_ss | SDF min_ff | SDF nom_tt |
|---|---|---|---|---|---|
| A test.py (14) | 14/14 (241 s) | 14/14 incl. slow (1,207 s) | 14/14 | 14/14 | 14/14 |
| test_c (10), with the PmodBus fix | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| test_float / test_reset | 1/1 / 1/1 | 1/1 / 1/1 | 1/1 / — | 1/1 / — | 1/1 / — |
| test_devkit (3) / test_devkit_c (1) | 3/3 / 1/1 | — | — | — | — |
| post-reset X scan | — | clean (5,551 nets) | — | — | — |
| **test_trilm, q_proj, 8 groups (32 outputs x K=512)** | (full matrix below) | **pass** | **pass** | **pass** | — |
| mutation (28 incl. control) | control survived; 26/27 caught; survivor #19 only | | | | |

All SDF runs: 0 `SDF ERROR`/`SDF WARNING`.

**Real workload (TriLM-99M layer 8, real activations, primary token), full matrices at RTL:**

| run | outputs | READ_RAW / READ_ACC | dequant vs float | clk per group (x_busy) | whole matrix |
|---|---|---|---|---|---|
| C /2 (SCK 25 MHz), q_proj 512x512 | 512 | exact / exact (shift 0) | cos 0.999950, max err 0.046 | 12,619 (10,780) | 2,190,343 clk = 43.8 ms |
| C /4 (12.5 MHz) | 512 | exact / exact | cos 0.999950 | 21,735 (20,529) | 3,357,271 clk = 67.1 ms |
| C /8 (6.25 MHz), AWRITE at SPI f_clk/24 | 512 | exact / exact | cos 0.999950 | 42,246 (40,181) | 6,016,099 clk = 120.3 ms |
| A's LOAD_FC path /4, same matrix and vector | 512 | exact, equal to C's | cos 0.999950 | 66,255 (host SPI) | 8,988,663 clk = 179.8 ms |
| C /4, down_proj 512x1280 (stretch) | 512 | exact / exact | cos 0.999279, max err 0.81 | 53,641 (51,164) | 7,539,159 clk |

Per row group at /4 (pin meter, identical at RTL, unit GL, SDF max_ss, SDF min_ff): 52 flash opens,
52 RAM EBh reads (51 two-chunk + 1 one-chunk visit), flash 2,852 SCK, RAM 2,018 SCK, host CS low 3,648
clk (CLEAR + ARUN + ASTAT polls every 2,000 clk), readout 3,960 clk (READ_RAW, READ_ACC, STATUS, FSTAT,
ASTAT). Setup: AWRITE of 515 bytes = 515 RAM 38h writes, 8,240 SCK (16 per byte), 66,736 clk at the
testbench's SPI rate. Longest RAM /CE-low: 1.66 us (/2), 3.22 us (/4), 6.36 us (/8) < tCEM 8 us. No error
flag, no SAT. **Every select window carries one SCK rising edge fewer than the datasheet's nominal clock
count** (RAM 10-byte read 39 not 40; flash open + chunk 47 not 48): data moves on falling edges and the
controllers stop after the last fall; the strict models accept it.

Whole model (stretch, `runs/trilm_wholemodel.json`): all 112 projections through C's arithmetic, 20
prompts x 17 positions teacher-forced: next-token agreement 318/340 (93.5 %), top-5 overlap 94.6 %, logit
cosine mean 0.99867 (min 0.98448); calibrated shifts all 0 (max |acc| 25,046 in layer 8 down_proj);
vectorised path equal to `matvec_c` on 24 sampled (tensor, token) pairs.

Found and fixed during Phase 2 (testbench / host side, not the chip):
1. PmodBus missed a flash /CS fall that was the bus's first event (7ee229a). False failures only.
2. A host must follow each flash stream with a legal chunk: after the last row group the chip prefetches
   one chunk past the matrix; on erased flash that is 0xFF, illegal, sticky ILLEGAL (chip = model)
   (6dba1ed). For the paper and the devkit script: end every stream with 4 x 0x79.
3. Once (8 Dec 04:15), test_c on the O4 variant died at 0 ns in all 10 tests under heavy parallel load;
   re-run alone 10/10. Cause [UNKNOWN] (simulator process, not a test result).

## O1a — calibrated throughput model (`tools/throughput_model.py`, `paper/data/throughput_*.json`)

Busy clocks of one ARUN = s x SCK(protocol) + V x (a s + b) + c, SCK counted from the command formats,
a, b, c fitted to the RTL `x_busy` of the four runs above: a = −1.385, b = 23.25 clk, c = −254.9 clk.
Fit error max 0.20 %; **leave-one-out max 0.73 %** (each run predicted from the other three).
Per token (TriLM-99M: 112 matrices, 20,480 row groups, 2,422,784 chunks, 48,234,496 MACs) with an ideal
host (SPI f_clk/16, one ASTAT poll per group; float work on the host excluded):

| design | s/token @ SCK 25 MHz | @ 12.5 MHz | notes |
|---|---|---|---|
| v1 (SPI only) | 71.1 | 71.1 | host-SPI bound |
| A (LOAD_FC) | 31.6 | 31.6 | host-SPI bound (v2_01 estimated ~30) |
| B-like (R = 8, LOAD_FC) | 16.0 | 16.0 | (v2_01 ~15) |
| **C as signed off** | **6.17** (chip 5.07 + host 0.98 + setup 0.12) | **10.78** | v2c_02's SCK-only 4.65 / 9.3 |

Floor (C's structure, R = 4, SCK 25 MHz) [CALCULATED]: the weight + activation stream alone is 18 SCK
per chunk -> 1.74 s, plus ~1 s host traffic at f_clk/16 SPI.

## O1b — activity-based power (CI run 47942179088, `tools/power/`)

OpenSTA (OpenROAD in the LibreLane 3.0.14 image) on the sign-off netlist, final SDC and SPEF. Vectorless
reproduces the flow: tt 4.23 mW, ss 3.44 mW, ff 4.81 mW (flow nom_tt 4.232; the metrics.json headline
4.98 mW is max_ff). VCD of the design over 2 TriLM row groups at /4 (1.0278 ms, 4,096 real MACs, 206 chunk
computes; 19,212 pin activities annotated):

| corner | unit-delay activity | SDF nom_tt activity | energy per real MAC (SDF) |
|---|---|---|---|
| tt (nom RC) | 2.21 mW | 2.23 mW | 560 pJ |
| ss (max RC) | 1.79 mW | 1.81 mW | 454 pJ |
| ff (min RC) | 2.54 mW | 2.57 mW | 645 pJ |

Energy per MAC is high because the array is idle most of the time (bus-bound: one chunk per ~200 clk);
internal (clock + flop) power dominates (1.72 of 2.23 mW at tt). [ESTIMATE: STA power model, no silicon.]
First attempt (run 47934523173) failed: OpenROAD's link_design needs the tech/cell LEFs (ORD-2010); fixed.

## O3 — QPI RAM header (model only, not for a signed-off variant)

20 -> 14 SCK per RAM read (v2c_01 §6.3). Modelled: 6.17 -> 5.88 s/token at 25 MHz (−5 %); with O2 4.90 s.
The cross-mode reset question (v2c_01 §7 #2) stays bench-only [UNKNOWN].

## O4 — area (in progress)

Per-module Yosys estimate (`tools/area/synth_area.py`, tt lib, relative only): core 17,855 um2 of 37,963
(47 %); top glue 9,691; qspi_fetch 3,253; bist 2,800; psram_ctl 2,573; spi_slave 1,271; decoder 521.
rejunity's claim checked in its README (tt10-ternary-dot-product): adder tree 38.47 % / logic CSA 38.14 %
/ **HA/FA-cell CSA 28.71 %** of the tiles, fMax 152 -> 129 MHz; cells instantiated directly.
Variant `opt/csa-hafa` (e71550e): generated Dadda tree, 26 FA + 10 HA per row (generator self-check: 232,448
cases exact). Yosys estimate: core 17,855 -> 16,968 um2 (−5.0 %), whole design 37,370 -> 36,297 (−2.9 %):
C's dot products are a small part of the core (flops, accumulators and saturation dominate), so far less
than rejunity's gain. RTL: test 14/14, test_c 10/10, test_float, test_reset, test_devkit_c pass. CI GDS
run 47943224066 running; GL/SDF/X scan/mutation follow on its netlist.

DSE table: `paper/data/dse.csv` (`tools/dse/build_dse.py`; hardened rows from each run's metrics.json and
56-step power report, modelled rows from the calibrated model, labelled [CALCULATED]).

### O4 result — `opt/csa-hafa` (one RTL change; flow config unchanged)

CI GDS run **47943224066** (commit 79213984 = e71550e + an empty trigger commit), netlist md5 6bc6915e…;
144 sky130 FA/HA cells in the netlist (4 rows x 36) `[VERIFIED: final/nl grep]`.

| | C signoff-c (41912700855) | O4 csa-hafa (47943224066) |
|---|---|---|
| std-cell area | 57,536.4 um2 | **54,070.6 um2 (−6.0 %)** |
| utilisation (2x2) | 79.29 % | **74.51 %** |
| setup WS (worst, max_ss) | +5.228 ns | +5.734 ns |
| hold WS (worst) | +0.100 ns (min_ff) | +0.100 ns (max_ff) |
| clock skew, setup, max_ss (metrics.json) | 0.572 ns | 0.432 ns |
| slew / cap / fanout | 0 / 0 / 0 | 0 / 0 / 0 |
| DRC magic / route / LVS / antenna / precheck | 0/0/0/0/pass | 0/0/0/0/pass |
| vectorless power nom_tt (flow max) | 4.232 (4.983) mW | 4.135 (4.862) mW |

LibreLane saved twice what the Yosys estimate predicted (−6.0 % vs −2.9 %): its mapping of the original
adder trees was larger than Yosys/ABC's.

Verification on the variant's own netlist and SDF (`tools/verify_variant.sh`, `runs/O4_csa-hafa_*`):
A test.py 14/14 at RTL, unit GL (slow incl.), SDF max_ss/min_ff/nom_tt; test_c 10/10 and test_float 1/1
at RTL/GL/SDF x3; test_reset RTL+GL; test_devkit 3/3, test_devkit_c 1/1 RTL; **X scan clean**; test_trilm
q_proj 8 groups at unit GL, SDF max_ss, SDF min_ff (32 outputs exact, cos 0.999941) and full q_proj and
down_proj at RTL (512 outputs exact each); mutation control survived, 26/27 caught, survivor #19 only;
0 SDF errors. Note: the mutation batch has no mutants inside the new adder tree (its exactness rests on
the generator's 232,448-case check and the suites above).

**Status: meets the C standard** except "reproducible CI run": re-run of 47943224066 (attempt 2) in
progress; netlist/GDS comparison to be logged.

What the freed area buys [ESTIMATE, owner's decision, O5 territory]: m = 2 needs no activation buffer
(bytes go straight into the array); m = 3 needs 5 bytes and m = 4 10 bytes of buffer (~40/80 flops plus
read muxes, roughly 1–2.5k um2 at the flow's ratios), i.e. ~76–78 % of 2x2 on top of O4. Modelled gain:
m = 4 6.17 -> 4.46 s/token at 25 MHz; m = 4 + O2 3.97 s. Not attempted: brief §4 asks to ask first (O5).

O4 reproducibility `[VERIFIED]`: re-run of 47943224066 (attempt 2, same commit): netlist md5 6bc6915e…
identical; GDS identical with the 87 timestamp fields zeroed (9,561,444 bytes, md5 af46b1a7…).
Three mutants added inside the generated tree (ebe86e9: constant 1408 -> 1407, an FA carry-in tied to 0,
one sign bit not inverted): all caught, control survived (`runs/O4_mutants_csa.log`).
**O4 status: signed off to the C standard (not fabricated).** Row added to paper/data/dse.csv.

## Current state (8 Dec, after O4) — read this first

- **Phase 1 done.** Phase 2 **done**: every suite passes on the final commits (table above,
  `paper/data/phase2_table.md`); real TriLM projection bit-exact at RTL (full matrices, /2, /4, /8, A's
  path, down_proj) and at unit GL + SDF max_ss/min_ff (8 groups).
- **Phase 3**: O1a done (model, leave-one-out 0.73 %); O1b done (2.23 mW at tt on the real workload, 560
  pJ/MAC); O2 datasheet check done, **RTL waiting for the owner**; O3 modelled; **O4 signed off to the C
  standard** (opt/csa-hafa, util 79.3 -> 74.5 %, reproducible); **O5 waiting for the owner**; O6 not started.
- DSE: `paper/data/dse.csv` (v1, A, B main/lrc2/final, C, O4 hardened; O2/O3/m/R modelled).
- Branches pushed: docs/refresh, paper/sim, opt/csa-hafa. Nothing on main, no tags.
- Next without the owner: O6 (CTS skew trial on C, one setting per run), Phase 4 references/related work.

## Owner's decisions, 8 Dec (second round) — and work since

Owner: O2 GO on top of O4 (`opt/flash-ebh`, 6Bh stays the reset default, EBh by an FCFG bit, mode bits
always Fxh and asserted, check the -DTR datasheet, IO1–IO3 turnaround timing, bus-contention check, full
C standard). O5 GO only after O2 is signed off (`opt/m4` on O4+O2), with the /8 tCEM constraint (≤ 14 B per
burst at /8: refuse or split, model both); stop and report above ~78 % util or on slew violations.
Corrections: skew from metrics.json, chip-vs-contract integer agreement, energy labels + compute-window
power, reproduce the parallel crash (serial runs until explained), new small item `opt/no-overfetch`.
Freeze 20 Dec, draft 27 Dec; if O5 is not signed off by 18 Dec, report it as explored.

### Datasheet: which one applies to W25Q128JVSIM [VERIFIED]

- Downloaded **W25Q128JV-DTR Revision C** from winbond.com
  (`resource-files/w25q128jv_dtr revc 03272018 plus.pdf`, 2,440,803 B, 101 pages, sha256 8074d84a…;
  cover says "March 02, 2018", page footers and revision history say 03/27/2018). Saved in
  `../datasheets/dtr_revc/` with a text extraction.
- **It applies to our part.** Its §11.1 valid-part table lists W25Q128JVSIM (SOIC-8 208-mil, top marking
  25Q128JVSM). Rev F (non-DTR) lists W25Q128JVSIM too, but its -IM table carries note 2: "For DTR, QPI
  supporting, please refer to W25Q128JV DTR datasheet". The "M" suffix = QE programmable (factory QE = 0);
  "Q" parts (QE fixed 1) are the Rev F parts. So the SIM's full command set is the DTR datasheet's.
- **It does describe a continuous-read mode** (Rev F did not): §8.2.13 (EBh, p.46), also BBh/BDh/EDh:
  M5–4 = 10b makes the next EBh skip the instruction byte; any other M5–4 returns to normal; "It is
  recommended to input FFh on IO0 for the next instruction (8 clocks), to ensure M4 = 1". **Consequence**:
  the chip must never send M5–4 = 10b — O2 sends M7–0 = FFh on every EBh and the bus model asserts M7–4 = Fh
  (owner's rule). A host or programmer that leaves the flash in continuous-read mode would break 6Bh as much
  as EBh (the first 8 clocks would be taken as address): the board script must not use M5–4 = 10b, or must
  send FFh / power-cycle first [host-side note; not new with O2].
- EBh clock count is the same as Rev F: Table 2 (§8.1.3) "Number of Clock (1-4-4) 8 2 2 2 2 2 2": 8
  instruction + 6 address + 2 mode + 4 dummy = **20 SCK** to the first data.
- Turnaround: §8.2.13 "the IO pins should be high-impedance prior to the falling edge of the first data out
  clock". AC table §9.6 (same values as Rev F): tDVCH ≥ 1 ns, tCHDX ≥ 2 ns, tCLQV ≤ 6 ns, tCLQX ≥ 1.5 ns,
  tSHQZ ≤ 7 ns, tSHSL1 ≥ 10 ns; note 6 "4-bytes address alignment for QPI/Quad Read" (now explicit).
- §8.2.15: Set Burst with Wrap (77h) applies to EBh; W4 = 1 (no wrap) after power-on or reset. The chip
  never sends 77h; a host that sets wrap would break EBh reads (host-side note).

**O2 turnaround design [CALCULATED + simulated]**: the chip drives IO1–IO3 (registered enable) only for the
6 address + 2 mode clocks and drops all four enables at the SCK fall that ends the last mode clock; the
flash may drive from the fall of the 4th dummy clock, so the gap is 4 SCK periods = 160 / 320 / 640 ns at
/2 / /4 / /8 (bus model measured exactly these). Data set-up/hold at the flash: the chip changes IO on SCK
falls, the flash samples on rises: half an SCK period (≥ 20 ns at /2) vs tDVCH 1 ns, tCHDX 2 ns.

### Parallel-load crash: reproduced and explained

The 8 Dec 04:15 failure was `FST Error: tb.v:19: Unable to open tb.fst for output.` → vvp ends at 0 ns →
all 10 tests SimFailure. Not a test result. Cause: Icarus vvp's FST writer creates scratch files in
%TEMP%; many vvp starting at once in a shared %TEMP% collide. `tools/repro_fst_tmp.sh` (24 simultaneous
vvp in fresh dirs): shared TEMP **53 / 1,440 failed**, private TEMP **0 / 1,200** (three batches).
Fix (e435468): `regress.py` gives every job its own TMP/TEMP and flags any "FST Error" in the summary.
Failure mode is always "all tests of the job fail at 0 ns", never a wrong pass. Rule kept anyway: numbers
reported in the paper (runtimes especially) come from serial runs (`--jobs 1`).

### Corrections done

- **Skew** (owner): `dse.csv` column is now `skew_setup_worst_ns` = max over the 9 STA corners of
  `clock__skew__worst_setup__corner:*`, with the corner (max_ss in all 7 hardened rows). The unsuffixed
  `clock__skew__worst_setup` key is the **minimum** over corners (= min_ff: C 0.368, O4 0.314 ns), not the
  worst, so it is not used. Values: C 0.572 ns, O4 0.432 ns (unchanged). The 0.426 ns "latency spread"
  (v2c_06 §2, report_clock_latency 1.715 − 1.289 ns) is not used in the paper unless defined.
- **Energy** (owner): run 47982537276 (paper/sim 66242f6; same signoff-c netlist and window as 47942179088:
  row groups 1–2 of q_proj at /4, 4,096 MACs, 1.0278 ms). `tools/power/vcd_saif.py` splits the VCD into
  ARUN-busy time (x_state ≠ 0; 821.16 µs, 2 windows unit / 104 SDF windows = x_state transition glitches,
  same total within 2 ns) and the rest (host polls + readout, 206.64 µs), written as SAIF; check: all.saif
  reproduces read_vcd exactly (2.211 / 2.234 mW). SDF nom_tt GL, tt corner:
  | window | power | energy per MAC |
  |---|---|---|
  | whole row groups (ARUN + host readout) | 2.234 mW | **559.6 pJ "per MAC including bus wait"** |
  | ARUN windows only (compute windows; the array still waits for the bus inside them) | 2.252 mW | **451.5 pJ** |
  | outside ARUN | 2.161 mW | – |
  ss: 1.821 mW / 365.0 pJ (ARUN); ff: 2.590 mW / 519.3 pJ. Clock tree + flip-flop internal power are 96 %
  of the ARUN-window power (no clock gating); combinational 94 µW.

### O2 implementation (opt/flash-ebh, 7590321 RTL + 10fe28e flow trigger; worktree ../wt-ebh)

RTL: `qspi_fetch` `quad_addr` input (latched per command), 4-bit IO bus, registered IO1–3 enable, EBh =
instruction 8 + quad address 6 + mode FFh 2 + 4 dummy; top: `f_ebh` = FCFG bit 4 (reset 0, FSTAT readback),
IO1–3 enables ORed into the pad mux. Local Yosys: qspi_fetch 3,253 → 3,630 µm², flat total +0.95 %.
Testbench: PmodBus rewritten per phase (6Bh / EBh), asserts M7–4 = Fh, 4-byte-aligned quad reads, all four
IOs driven in the quad address/mode clocks, IOs high-Z at every data-launching fall, and a contention rule on
every uio_out and uio_oe change (chip vs flash from the launching fall to tSHQZ after /CS high, chip vs RAM A).
New: test_c_ebh_matvec_all_dividers, test_c_ebh_resume_switch_and_reset; test_trilm `TRILM_EBH=1`;
8 O2 mutants (31–38); A's mutant 3 pattern updated.
RTL (regress, parallel, private TEMP): test 14/14, test_c 12/12, test_float, test_reset, test_devkit 3/3,
test_devkit_c pass. TriLM q_proj full matrix EBh /2: 512 exact, 10,340 clk/group vs C 12,619 (−18 %),
flash SCK 1,812 vs 2,852 per group, mode bytes {FF}, turnaround 160 ns.

### O5 and no-overfetch models (`tools/o5_model.py` → `paper/data/o5_model.json`) [CALCULATED / ESTIMATE]

/CE low at /8 from the measured anchor (10 B = 6,360 ns, +320 ns per byte): 15 B ≈ 7.95 µs (40 ns under
tCEM: too tight, v2c_02's 14-B rule kept), 20 B ≈ 9.5 µs. Seconds per token, EBh:
| m | /2 | /4 | /8 plain | /8 split (bursts ≤ 10 B in one visit) | /8 refuse |
|---|---|---|---|---|---|
| 2 | 5.19 | 8.82 | 16.09 | – | – |
| 4 | 3.97 | 6.65 | illegal | 14.23 | ARUN refused (DIV) |
A third form of "split": at /8 run visits of 2 chunks (m_eff = 2) = C's sequencing, 16.09 s, almost no logic.
no-overfetch: +0.3 to +0.7 % per token (the next group's first chunk is fetched on the critical path instead
of during the host's readout).

### Whole-model correction: chip integer path vs the contract's integer reference [VERIFIED]

`tools/trilm_wholemodel.py` (321a6ce) now runs three models teacher-forced on the float model's greedy
continuation (20 prompts × 16 new tokens = 340 positions): float, **chip** (vectorised chip datapath: 24-bit
saturating accumulation per 5-column chunk in stream order, READ_ACC = sat16(acc >>> shift)), and
**contract** (zedboard-llm `scripts/trilm_reference.py` `hw_matmul`, imported unchanged, sha256 3bfbc590…).
Result (`paper/data/wholemodel.json`):
- integer outputs, every ternary linear call: 2,240 calls, 37,928,960 READ_ACC values, **0 mismatches**
  (accumulators too); 0 saturated outputs; 0 accumulator saturations; every shift 0.
- **chip vs contract: top-1 340 / 340 (100 %)**, top-5 100 %, logits bit-identical (max |Δ| = 0).
- chip vs float and contract vs float: **318 / 340 (93.5 %)** each.
So the 93.5 % comes from the contract's int8 per-token activation quantisation (round-half-even, clamp ±127),
not from the chip: the chip reproduces the contract's integers exactly, and with shift 0 and no saturation
the readout adds nothing. matvec_c (the chip's bit-exact golden model) re-checked on 24 sampled calls.

### O2 progress (cont.) and Phase 4 groundwork, 8 Dec ~09:45

- O2 hardened: CI run 47983872481 (opt/flash-ebh 10fe28e): gds, gl_test, precheck, docs, test all success.
  util 75.11 % (O4 74.51 %), stdcell 54,504.8 µm², setup WS +6.039 ns (max_ss), hold WS +0.098 ns
  (nom_ff), skew 0.465 ns (max_ss), slew/cap/fanout 0, Magic DRC 0, route DRC 0, LVS 0, antenna 0.
  **Reproducible**: re-run attempt 2 of the same run: netlist md5 cc86b7c0… identical; GDS identical with
  the 86 timestamp fields zeroed (9,611,806 B, md5 4f4a477f…; raw files differ only there).
- O2 on its own netlist (tools/verify_variant.sh, EXTRA_TRILM="ebh:TRILM_EBH=1"): X scan clean (no X in 16
  cycles after reset); test_c 12/12 at unit GL and SDF max_ss/min_ff/nom_tt (EBh tests included: the
  contention and turnaround checks hold with real delays); test_float all; TriLM 8 groups exact at GL and
  SDF max_ss/min_ff with 6Bh (21,735 clk/group: cycle-identical to C) and with EBh (19,456 clk/group at /4,
  turnaround 319.5 ns at SDF max_ss). Pending at this point: test.py unit GL + SDF ×3, mutation.
- O2 model check: the throughput model fitted on 6Bh runs predicts the EBh RTL busy clocks within 0.71 %.
- no-overfetch (opt/no-overfetch 5b7255a + trigger commit, CI 47986148636 running): RTL suites pass;
  TriLM without the terminator: highest flash byte read = matrix end; ARUN busy +60 clk per group at /2
  EBh (8,740 -> 8,800, +0.7 %), end-to-end identical (1,898,583 clk) with the testbench host's ASTAT polling.
- Phase 4: paper/draft worktree ../wt-paper: IEEEtran skeleton, Makefile (make check runs anon, overlap,
  page count), refs.bib with 29 verified entries (arXiv API, Crossref, project pages, datasheets, GitHub
  API), PDF metadata blank (no date/time zone, no TeX banner, no trailer ID), block-diagram draft.
  **Risk found**: the repo is public, so pushing paper prose to paper/draft would put the text on GitHub
  before submission (CrossCheck match; double-blind leak via the owner's account). Only the skeleton and
  refs were pushed; prose stays local until the owner decides.
- Host-side note for the devkit (from the DTR datasheet + TinyQV's docs, which leave the flash in
  continuous-read mode at start): before the first flash command, clock 8 SCK with IO0 high (/CS low)
  to force M4 = 1, or power-cycle the Pmod; otherwise 6Bh/EBh/03h would be taken as address bits.

### opt/no-overfetch: explored, NOT signed off (owner: "sign off only if it's cheap")

CI 47986148636 (opt/no-overfetch, O4+O2 + the change): gds, gl_test success. Metrics: util **76.35 %**
(O2 75.11 %), stdcell 55,401.9 µm² (**+897 µm²** vs O2 for one flip-flop and a few gates: placement and
buffering moved), setup +5.587 ns, hold +0.102 ns, skew 0.442 ns, slew 0, cap 0, **fanout 1**
(`fanout116/X`, 9 loads vs limit 8, all 9 corners; checks.rpt), DRC/LVS/antenna 0. A fanout violation
fails the C standard, and removing it means changing a flow setting. With the area cost on top, it is
not cheap: **status explored**. What it showed [VERIFIED at RTL]: test_c 13/13 (new
test_c_no_overfetch fails on the O2 RTL = RED), TriLM full matrices EBh /2, /4, /8 with no terminator
chunk: exact, highest flash byte read = matrix end; cost +60 clk of ARUN busy per row group (/2), none
end-to-end with the testbench host. For the paper: hosts keep the 4-byte terminator (all-zero chunk)
after each matrix; that is the cheaper fix.

### O2 (opt/flash-ebh, 10fe28e, CI 47983872481): SIGNED OFF to the C standard, 8 Dec ~10:10

| criterion | result (source) |
|---|---|
| bit-exact, every suite, own netlist | RTL / unit GL / SDF max_ss, min_ff, nom_tt: test 14/14, test_c 12/12 (incl. 2 EBh tests), test_float, test_reset, devkit 3/3 + devkit_c (RTL); `paper/data/o2_verification_table.md` |
| TriLM projection | full matrix RTL EBh /2, /4, /8, A path, down_proj (all exact); 8 groups GL + SDF max_ss/min_ff with 6Bh (21,735 clk/group = C) and EBh (19,456 clk/group at /4) |
| X scan | clean (`O2_flash-ebh_p2a/gl_test_xscan__xscan_report.json`) |
| mutation | 39 mutants: control survived, 37 caught (all 8 O2 mutants), #19 survived; v2c_05's hand argument for its equivalence still holds (argued equivalent, hand proof; the formal lemma did not finish, v2c_09) (its bound is the longest flash fetch, 49 SCK with 6Bh; EBh's is 29 SCK) |
| sign-off checks | DRC/LVS/antenna 0; setup +6.039 ns, hold +0.098 ns (worst over 9 corners); slew/cap/fanout 0; precheck success |
| reproducible | attempt 2: netlist md5 cc86b7c0… identical; GDS identical with 86 timestamps zeroed |
| A / v1 commands | test.py 14/14 at all levels; with EBh off O2 is cycle-identical to C |

util 75.11 %; modelled 5.19 s/token at SCK 25 MHz with EBh (C 6.17 s), model checked against EBh RTL
within 0.71 %. DSE row added (`tools/dse/rebuild.sh`; no-overfetch row added as explored; its s/token
column uses the O2 model, the extra ARUN busy (+0.7 % at /2) is not included).
Docs-only commit after the signed-off one: a4f3c3b (FSTAT config byte shows the EBh bit).
**O5 may start now (owner: only after O2 is signed off), on opt/m4 built on O4+O2.**

## O5 (owner GO after O2 sign-off): bigger m on O4+O2, 8 Dec from ~10:15

### /8 and tCEM: refuse or split — decision: split, in the form "visits of 2 chunks at /8"

Modelled (paper/data/o5_model.json, EBh): m = 4 at /8 plain = illegal (20 B, /CE ~9.5 µs > tCEM).
- refuse: ARUN at /8 sets ASTAT DIV when m > 2. Logic: one more term in x_div_bad. /8 then cannot run ARUN.
- split inside a visit (one flash re-open, two RAM bursts of <= 10 B): 14.23 s/token at /8 (m = 4), but a
  second RAM command per visit and more sequencer states, for the slowest fall-back clock only.
- split by visit size (m_eff = 2 at /8: every /8 visit is exactly C's 10-byte visit): 16.09 s/token at /8
  (C's /8 speed with EBh), logic = one 3-bit mux on the visit size.
**Chosen: m_eff = 2 at /8.** Same cost as refusing, keeps /8 usable (the fall-back clock if the 12.5 MHz
sample window fails on silicon) and needs no new burst logic; the 12 % the in-visit split would gain at /8
does not justify more states in the one place the area budget is tight. Tested by
test_c_m4_visits_and_div8_split: chunk counts 1–9 and 13 at /2, /4, /8 × 6Bh/EBh, exact results, RAM reads
= ceil(n / m_eff), **every burst's byte count** (the PSRAM model now logs bytes per read burst), longest
/CE low per divider; the PSRAM model asserts tCEM on every burst in every run. RED on O2's RTL.

### Implementation (opt/m4 c3a09eb, M = 4; opt/m3 ca3c30f, M = 3)

Visit size x_vis = min(m_eff, chunks left); burst bytes 0–9 into the array exactly as C; bytes 10.. into an
activation buffer (5·(M−2) bytes, asynchronous reset so the post-reset X scan stays clean), copied into the
array in X_LOADB (5 clk) after each compute while the flash fetches that chunk's weights; m_ptr += 5·x_vis
per visit; psram_ctl burst counters widened (parameter NB_W). The array samples W and a into its pipeline
register at the end of the compute cycle, so the copy can start the next cycle. #19's hand equivalence argument is
unchanged (no new state asserts the flash `next` in X_ACQ). Mutants: 6 new O5 + 5 C mutants retargeted.
RTL test_c 13/13 for both M.

### Area: m = 4 does not fit under the owner's ~78 % [ESTIMATE, local Yosys × the O2/O4 ratio 1.49]

| variant | local Yosys flat | predicted final stdcell | predicted util |
|---|---|---|---|
| O2 (hardened) | 36,643 µm² | 54,505 (actual) | 75.1 % (actual) |
| m = 3 | 39,234 µm² (+2.6k) | ~58.4k | **~77.2 %** |
| m = 4 | 41,443 µm² (+4.8k) | ~61.7k | **~81.6 %** |
The buffer is the cost (80 reset flip-flops + write enables + read mux for m = 4). It cannot be avoided:
within one RAM burst only chunk c can be computed (its weights are the only ones in the array), so chunks
c+2.. must wait for their weights. Both are hardened as they are (no flow change): m = 3 as the O5
candidate (CI 47993273237), m = 4 as a DSE data point (CI 47993278001).

### O5 result: STOPPED (owner's rule: util > ~78 % or slew violations -> stop and report, no flow tuning)

**m = 3** (opt/m3 86e0960, CI 47993273237; all jobs success incl. precheck and CI gl_test):
util **81.48 %**, stdcell 59,129.2 µm² (+4,624 µm² vs O2; the local estimate said ~+3.9k, ~77 %),
**slew violations 16** at max_ss (7 at nom_ss and min_ss; worst uo_out[7] 1.139 ns vs 0.75 ns limit,
_7938_/X 1.130 ns), cap 0, fanout 0, setup +4.320 ns, hold +0.045 ns (min_ff), skew 0.452 ns, DRC/LVS/
antenna 0. Both stop conditions met; not tuned. **Status: explored, not signed off.**
What m = 3 showed at RTL [VERIFIED]: test 14/14, test_c 13/13 (incl. test_c_m4_visits_and_div8_split with
M_VISIT = 3: bursts of 15 B at /2, /4, 10 B at /8, exact byte counts, /CE low 2,060 / 4,020 / 6,360 ns),
test_float, test_reset, test_devkit 3/3, test_devkit_c; TriLM full matrices EBh /2, /4, /8, A path,
down_proj all exact. ARUN busy per q_proj row group: /2 7,244 clk (O2 8,740, −17 %), /4 13,627 (O2 16,449,
−17 %), /8 32,021 (= O2: visits of 2 chunks). The m = 2 calibrated model under-predicts m = 3 by 3.8 %
(/2) and 1.8 % (/4) (the 5-clk buffer copy per chunk is not in it).
End-to-end group time with the testbench host is quantised by its ASTAT polling (every 2,000 clk plus
one SPI transaction): /2 10,340 clk for both O2 and m = 3; /4 19,456 -> 14,898 clk.
**m = 4** (opt/m4, CI 47993278001): data point, result below when the run finishes.
Area lesson: the activation buffer and its control cost more after place-and-route than the local
estimate × 1.49 predicted (m = 3: +4.6k µm² vs +3.9k predicted); the 2x2 tile has no room for it on top
of O4+O2. Options for the owner (not started): 3x2 tiles (B's experience: slew trouble at 3x2 too), or a
smaller buffer (e.g. without reset, which would need the X-scan rule changed) — neither is in the brief.

## Current state (8 Dec ~11:10) — read this first (supersedes the 8 Dec "after O4" state)

- **Signed off to the C standard:** C (signoff-c), O4 (opt/csa-hafa), **O4+O2 (opt/flash-ebh 10fe28e, CI 47983872481)**.
- Explored, not signed off: no-overfetch (1 fanout violation, +897 µm²); O5 m = 3 (81.5 % util, 16 slew
  violations: owner's stop rule); O5 m = 4 (CI 47993278001 still in "Build GDS" after 50 min at 11:09;
  result to be logged, expected worse than m = 3).
- Corrections done: skew column (max over corners), energy labels + ARUN-window power (451.5 pJ/MAC),
  whole-model chip = contract integers (100 %), parallel crash explained and fixed.
- Phase 4: ../wt-paper (paper/draft): skeleton + refs (29 verified) pushed; intro, related work (+TT
  table), architecture, verification, physical, results, limitations drafted and committed LOCALLY only
  (public repo; owner to decide where the prose may live). Figures: block diagram, bus timeline (drafts).
- Open owner decisions: where the paper prose may be pushed; the FPGA paper reference (third person);
  O5 next step (stop as explored, or something outside the brief such as 3x2); devkit flash
  continuous-read exit; which variant the paper presents as the design (C, or O4+O2).
- Worktrees: ../wt-ebh (opt/flash-ebh), ../wt-nopf (opt/no-overfetch), ../wt-m4, ../wt-m3, ../wt-paper.

## Owner's decisions, 8 Dec (third round) and work since

Owner: paper prose to the private repo Muhammad-Sohair/isiea27-paper, never on a public branch; the paper
presents **O4+O2** (opt/flash-ebh 10fe28e, run 47983872481), every claim from its own netlist and runs
(rows explicitly about other variants excepted; m = 3, m = 4 only as explored); FPGA work cited as
"Anonymous, <title>, <status>, 2026" (TODO until the owner sends it), weight format + requantisation
contract described in the paper; devkit flash mode reset; model (not build) a chip-side reset on FSTART;
clock gating as the main power fix in future work; both energy figures with labels; log m = 4; finish the
draft numbers from O4+O2; run the checks; report the page count.

- **Private repo**: `Muhammad-Sohair/isiea27-paper` returned 404 to the CLI (API and repo list; token has
  `repo` scope and sees the owner's other private repos), so the paper is staged as a local git repo at
  `../isiea27-paper` with origin set to that URL; not pushed yet. Public paper/draft: dd8a292 removes the
  sources (only paper/data stays); the pushed history never had prose (skeleton + refs only). The local
  prose commits sit on the unpushed branch `paper/draft-prose-local`.
- **Devkit** (opt/flash-ebh e4640f3, host/test only): `fl_mode_reset()` (8 SCK, IO0 high, /CS low) each time
  the RP2 takes the Pmod, citing W25Q128JV-DTR Rev C sec. 8.2.13 (p. 46); FFh is not an SPI-mode instruction
  (QPI table only: Exit QPI, sec. 8.2.39). test_devkit 3/3, test_devkit_c 1/1; both assert FFh first.
- **Chip-side reset on FSTART, modelled only** (`tools/fstart_reset_model.py`): 9 SCK per FSTART, 112 per
  token: 40.3 µs/token at /2 (0.0008 %), 80.6 µs at /4, 161 µs at /8; area [ESTIMATE] 50–150 µm².
- **Throughput model refitted on O4+O2's own EBh RTL runs** (/2, /4, /8, down_proj): a = −1.000,
  b = 20.66, c = −120.2; max error 0.25 %, leave-one-out 0.88 %; **5.20 s/token at 25 MHz** (8.85 at 12.5,
  16.16 at 6.25) (`paper/data/throughput_fit_o2.json`).
- **MISTAKE found and fixed — SDF annotation of O4's adder cells.** Repeating v2c_06's SDF-vs-STA clock
  latency check on O4+O2 showed `SDF WARNING: Cannot find u_core in scope` 144 times: O4's FA/HA cells have
  escaped names with dots (`\u_core.g_csa.g_row[0].u_dot.u1.u_fa`); the SDF writes them correctly
  (`u_core\.g_csa\...`, DIVIDER '.') but Icarus 12 treats the escaped dots as hierarchy and leaves those
  cells without SDF delays. **Every O4 and O2 SDF run so far had these 144 warnings**; I checked only the
  error count when I called them signed off (C's criterion counts warnings too, and C had 0). STA (all 9
  corners) was never affected. Fix: `tools/sdf_flat_names.py` renames the escaped cell instances
  consistently in the simulation copies of netlist and SDF; `regress.py` now applies it and marks any job
  with SDF errors or warnings as an error. With it: 0 warnings, and the clock-insertion check on O4+O2
  matches STA divided by the SDC derates (max_ss sim 1.583–1.682 ns vs STA 1.505/0.95 = 1.584 and
  1.769/1.05 = 1.685, same flops _7265_/_6763_; min_ff 0.585–0.620 vs 0.587/0.621).
  **O2's and O4's SDF suites are being rerun with full annotation** (runs/O2_sdf2*, runs/O4_sdf2*); until
  they pass, O2's and O4's "signed off" stands on everything except the SDF-simulation item.
  The power run for O4+O2 was re-dispatched with the fix (48004668229).

### SDF reruns with full annotation (8 Dec evening): O2 and O4 SDF items now met

`tools/sdf_flat_names.py` applied by `regress.py` (144 cells renamed; 0 SDF errors, 0 SDF warnings in every
job). O4+O2 (rev 10fe28e, own netlist/SDF): test.py 14/14, test_c 12/12, test_float 1/1 at max_ss, min_ff,
nom_tt; TriLM 8 groups exact at max_ss/min_ff with 6Bh and with EBh (runs/O2_sdf2*). O4 (rev ebe86e9):
test.py 14/14, test_c 10/10, test_float at all three; TriLM 8 groups exact at max_ss/min_ff (runs/O4_sdf2*).
`paper/data/o2_verification_table.md` regenerated (old SDF rows replaced). **O4 and O4+O2 meet the C
standard in full again.**

### O4+O2 power on its own netlist (CI 48004668229: run 47983872481's netlist/SDF/SPEF, src/test 10fe28e, EBh)

Window: q_proj row groups 1–2 at /4 with EBh, 4,096 MACs, 936.64 µs; ARUN busy 657.96 µs. SDF nom_tt GL,
tt corner: whole window **2.20 mW, 503.1 pJ per MAC including bus wait**; ARUN windows **2.230 mW,
358.3 pJ per MAC**; outside ARUN 2.120 mW. ss: 1.77 / 1.801 mW (404.7 / 289.3 pJ); ff: 2.53 / 2.565 mW
(578.5 / 412.0 pJ). Clock 44.5 % + sequential 50.7 % = **95.2 %** of the ARUN-window power; combinational
4.8 %. Unit-delay mode: 2.17 mW whole, 2.196 mW ARUN. The SDF-mode VCD annotates 680 fewer pins than the
unit-delay one (the renamed FA/HA instances do not match the STA netlist's escaped names; OpenSTA
propagates their activity); both modes agree within 1.5 %. dse.csv: power columns for C (47982537276) and
O4+O2 (48004668229).

### m = 4 data point (CI 47993278001, opt/m4 02582e7): flow did not finish

Global placement utilisation 84.59 % (GPL-0019; same step: O2 75.90 %, m = 3 81.69 %, C 80.46 %);
detailed routing started at 4,694 violations, flattened at 226–234 from iteration ~31 on, and GitHub's 6 h
job limit cancelled it in iteration 59 (no artifacts). Log: runs/m4_gds_job.log. dse.csv row (explored,
`--partial`), new column gpl_util_pct for every hardened row.

### Paper draft state (8 Dec night) — private staging repo ../isiea27-paper (b5d0bd2), not pushed: repo 404

- Rewritten around O4+O2; every number traced in `data/claims.csv` (54 rows: file, detail, run/commit).
  Weight format and requantisation contract described in Sec. III (self-contained); FPGA work cited as
  `anon2026fpga` (TODO title/status in refs.bib); m = 3 / m = 4 only as explored (Sec. V); both energy
  figures with labels (503.1 pJ incl. bus wait, 358.3 pJ ARUN windows) and clock gating as the next step
  (clock + flip-flops 95 %).
- Figures: block diagram (redrawn, no crossings), bus timeline, layout render (CI artifact of 47983872481,
  1000 px JPEG), DSE dot plot (pgfplots, generated by tools/make_dse_fig.py from data/dse.csv; palette
  checked with the dataviz validator: blue/orange/aqua pass, contrast warning covered by value labels and
  the table). Tables: Tiny Tapeout related work, sign-off metrics (generated by tools/make_tables.py).
- `make check`: anon_check PASS (0 findings; one false hit fixed by using the numeric project URL
  chips/ttsky26b/045), overlap_check PASS (3,034 eight-word shingles, 0.00 % against 126 markdown files of
  v1, v2, v2b, v2c, v3, LLM-on-a-FPGA, zedboard-llm; the owner's FPGA drafts not yet provided), 5 pages,
  no undefined references or overfull boxes; abstract 200 words.
- Open: claim 51 (row-group cycles EBh vs 6Bh at /2 from O4+O2's own 6Bh run, running), FPGA title/status,
  the owner's FPGA drafts for the overlap check, the private repo.

### SUPERSEDED: every O4 and O4+O2 SDF result recorded before 8 Dec evening

The SDF delay-annotation fix (`tools/sdf_flat_names.py`, regress.py from c507b4f/3672f43 on) **supersedes
all earlier O4 and O4+O2 SDF-simulation results** in this file: O4's sign-off batch (runs/O4_csa-hafa_p2a
sdf_*, runs/O4_csa-hafa_trilm sdf_*) and O2's (runs/O2_flash-ebh_p2a sdf_*, runs/O2_flash-ebh_trilm*
sdf_*), the first O4+O2 power run's SDF mode (48003938291, cancelled), and the O2 "SDF max_ss 319.5 ns"
turnaround note above. All of them ran with 144 SDF warnings (the FA/HA cells without SDF delays). Use
only the corrected runs: **runs/O2_sdf2, runs/O2_sdf2_trilm, runs/O2_sdf2_trilm_ebh, runs/O4_sdf2,
runs/O4_sdf2_trilm** (0 errors, 0 warnings), **runs/o2_sdfclk_*** (clock insertion), and power run
**48004668229**. C's SDF results are not affected (C has no escaped cell names; 0 warnings).
Private paper repo created and pushed (owner's permission, 8 Dec): Muhammad-Sohair/isiea27-paper,
`gh repo view` visibility PRIVATE, main = ba5d486.

### Paper, 8 Dec late

Verification table added and the FPGA reference filled in; overlap and anonymity checks pass; 5 pages. Details
(including what the overlap check compared against) are in the private paper repo, NOTES.md, and stay out of
this public branch.
