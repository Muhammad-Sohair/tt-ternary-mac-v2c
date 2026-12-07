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
