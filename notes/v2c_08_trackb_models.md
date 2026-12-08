# v2c_08: Track B, models before any CI run (8 Dec 2026)

Baseline: O4+O2 (opt/flash-ebh 10fe28e, CI 47983872481), 5.204 s/token at 50 MHz, SCK 25 MHz (/2), EBh:
chip 4.104 s, host 0.983 s, setup 0.117 s. Nothing below has been built or run in CI. Every number is from
one of these files, and is `[CALCULATED]` from the O4+O2 throughput fit (a = −1.000, b = 20.66, c = −120.2,
`paper/data/throughput_fit_o2.json`) or `[ESTIMATE]` where an assumption is not measured:

| file | what |
|---|---|
| `tools/trackb_model.py` → `paper/data/trackb_model.json` | seconds per token per item; read-timing budget at 50/60/66 MHz and DTR |
| `tools/area/trackb_area.py` (+ `tools/area/vbuf_size.v`) → `paper/data/trackb_area.json` | Yosys area (tt lib) and utilisation estimates; logs in `../runs/area/trackb/` |
| `tools/power/cg_model.py` → `paper/data/cg_model.json` | clock-gating saving in the ARUN windows (O4+O2 netlist + power run 48004668229) |
| `tools/trilm_weight_stats.py` → `paper/data/trilm_weight_stats.json` | item 4: TriLM-99M weight statistics (112 tensors, cached checkpoint) |

## Throughput (s/token; gain vs 5.204 s)

| item | change | s/token | gain | area / tiles (est.) |
|---|---|---|---|---|
| 1 | clock 60 MHz, SCK 30 MHz, no RTL | 4.34 | +16.7 % | 2x2 as is |
| 1 | clock 66 MHz, SCK 33 MHz, no RTL | 3.94 | +24.2 % | 2x2 as is |
| 5 | R = 8, m = 2 | 3.26 | +37.4 % | 3x2, 73.0 % |
| 5 | R = 8, m = 3 | 2.86 | +45.0 % | 3x2, 76.4 % |
| 5 | R = 8, m = 4 | 2.66 | +49.0 % | 3x2, **79.4 %** (over the ~78 % line) |
| 5 | R = 8, m = 7 | 2.40 | +53.9 % | 3x2 88 %; 4x2 66 % |
| 5 | R = 4, m = 3 / 4 / 7 | 4.42 / 4.00 / 3.49 | +15.1 / +23.1 / +32.9 % | 3x2, 53 / 56 / 65 % (2x2: 80.5 / 85.1 %) |
| 6 | DTR (EDh) weight reads, /2 | 4.82 | +7.4 % | needs a 15.5 ns data window at the pads, see below |
| 6 | DTR at /4 (flash), PSRAM /2 | 6.18 | −18.8 % | DTR /4 = SDR /2 byte rate; the header costs twice as much |
| 7 | whole vector on chip, K ≤ 512 (down_proj via PSRAM) | 2.63 | +49.5 % | 6x2, 73–82 %; K = 1280 does not fit 6x2 (144 %) |
| 8 | batch B = 2 / 4 (prefill only; decode unchanged) | 3.39 / 2.48 | +34.9 / +52.4 % | 3x2 (B extra accumulator sets, not synthesised) |
| 9 | host nibble port, input only (readback on MISO) | 4.69 | +9.8 % | small |
| 9 | host nibble port 4x / 8x both ways (uo[7:4] behind a mode bit) | 4.38 / 4.26 | +15.7 / +18.1 % | small |
| 10 | QPI PSRAM header (14 SCK) | 4.91 | +5.6 % | small; waits on the cross-mode reset question |
| 10 | RAM B ping-pong (activation writes hidden) | 5.09 | +2.2 % | small; uses uio[7] |
| 11 | no-overfetch | — | +0.3 to +0.7 % | +897 µm² and 1 fanout violation last time (CI 47986148636) |
| 16 | 60 MHz + R = 8, m = 3 | 2.39 | +54.1 % | 3x2 ~77 % |
| 16 | 60 MHz + R = 8, m = 3 + nibble port 8x both ways | 1.81 | +65.3 % | 3x2 ~77 % |
| 16 | 66 MHz + 8x host + R = 8, m = 4 | 1.49 | +71.5 % | 3x2 79 % (over the line) |

Model limits: the fit is from R = 4, m = 2 RTL runs; R = 8 and m > 2 are extrapolations (the m = 3 RTL run
was 3.8 % slower than the model). Host SPI stays at f_clk/16. Batch helps only prompt processing.

## Area (`trackb_area.json`) [ESTIMATE]

Yosys on 10fe28e: R = 4 36,696 µm², R = 8 54,383 µm² (+48 %); m = 3 / m = 4 add 2,591 / 4,801 µm² (earlier
runs). Final std-cell area = Yosys × 1.487 (O4+O2's own sign-off / Yosys ratio; it reproduces O4+O2's
75.1 % and m = 3/4's GPL utilisation within 1 point). K-byte latch buffer (`vbuf_size.v`, latches counted as
dlxtp_1): K = 512 86,152 µm², K = 1280 212,100 µm² (Yosys), × 1.25 (regular array) to × 1.487. Core areas:
2x2 72,565, 3x2 110,874 (B), 4x2 and 6x2 scaled per tile column.

## Read timing at 60 / 66 MHz and DTR (`trackb_model.json` → `pad_budget`) [ESTIMATE]

Same budget as v2_02: data valid at our input from rt_max + tCLQV (20 + 6 ns) after the clock that drops
SCK, held until the next launch + rt_min + tCLQX; sample points are whole clk after the launch (FCFG
f_samp), input setup 0.8 ns assumed.

| clk | SCK | data window | sample k = 2 | sample k = 3 |
|---|---|---|---|---|
| 50 MHz (now) | 25 MHz | 35.5 ns | +13.2 ns | ok if rt_min ≥ 18.5 ns |
| 60 MHz | 30 MHz | 28.8 ns | **+6.5 ns** | ok if rt_min ≥ 15.2 ns |
| 66 MHz | 33 MHz | 25.8 ns | **+3.5 ns** (fails if rt_max > ~23.5 ns) | ok if rt_min ≥ 13.7 ns |
| 50 MHz DTR /2 | 25 MHz | 15.5 ns | needs rt_min ≥ 18.5 ns | — |
| 50 MHz DTR /2, negedge sampling | 25 MHz | 15.5 ns | k = 1.5: +3.2 ns, needs rt_min ≥ 8.5 ns | — |

66 MHz also puts SCK at the 33 MHz pad output limit; 60 MHz leaves 10 %. The PSRAM (tACLK ≤ 5.5 ns)
fits inside the flash budget. STA: O4+O2's worst setup slack is +6.039 ns at 20 ns (max_ss), i.e. a
13.96 ns path: about +2.7 ns at 60 MHz and +1.2 ns at 66 MHz if the same path stays worst; the IO
constraints scale with the period. Only a CI run can confirm.

DTR: EDh clock counts from the W25Q128JV-DTR Rev C command table (8 instruction clocks, then 1 clock per
address byte; the mode/dummy count is not unambiguous between the table and the text of the command
section), modelled as a 20-SCK open. The exact count does not change the result: DTR only gains at /2,
and /2 needs either a round-trip spread under 1.5 ns or negedge sampling with rt_min ≥ 8.5 ns.

## Clock gating (`cg_model.json`) [ESTIMATE]

O4+O2 has 560 flops (533 dfxtp_2, 27 dfrtp_2), no enable flops. ARUN-window power (SDF, nom tt, SAIF busy
windows, power run 48004668229): 2.230 mW = Sequential 1.131 (internal 1.123) + Clock 0.992 +
Combinational 0.107; 358.3 pJ/MAC. Groups, duty in the busy windows at /4 (160 clk per chunk):

| plan | gated flops | ICGs | ARUN power | pJ/MAC (ARUN windows) |
|---|---|---|---|---|
| coarse: accumulators 96, dot pipeline 44, BIST 47, host SPI datapath 51 | 238 | 4 | −32 to −35 % | 245 to 232 |
| fine: + weights per row 40, activations per byte 40, decoder input 10, config 20, ARUN pointers 40 | 388 | 16 | −50 to −56 % | 177 to 156 |

Ranges are over the clock tree's leaf share (0.6–0.8). ICG = sky130_fd_sc_hd__dlclkp_1 (17.5 µm² each).
dot_q (44 flops) loads every clk today but is only read when compute_q is set, so gating it is
functionally neutral.

## Weight statistics (item 4, `trilm_weight_stats.json`) [CALCULATED]

112 tensors, 48,234,496 trits: p(−1, 0, +1) = 0.2948, 0.4097, 0.2955; order-0 entropy 1.567 bits/trit;
packed-byte entropy 7.809 bits per 5 trits = 1.562 bits/trit, against 1.6 for the chip's packing. Best case
with ideal entropy coding: 2.4 % fewer flash bytes (2.9 % with per-tensor coding). All-zero packed bytes
2.66 %, all-zero R = 4 chunks 0.21 %. Weights are about 40 % of the bus bytes at R = 4, so ≤ ~1 % per token.
Outlier: layer 0 v_proj is 83 % zeros (0.84 bits/trit). No hardware item follows from this.

## Formal tools (item 3)

`yowasp-sby` (venv-eda) runs the Yosys front-end but has no proof engine on Windows (abc pdr needs a
`yosys-abc` binary; smtbmc needs yices/z3/boolector, none installed; WSL Ubuntu has no EDA tools).
Yosys's built-in `sat -tempinduct` (MiniSAT, k-induction) works locally with nothing installed: checked on
a toy counter. Stronger engines need OSS CAD Suite (a download: owner's OK first).

## Ranked order (sent to the owner 8 Dec; nothing started)

1. Item 1: 60 MHz sign-off (66 MHz as a stretch run).
2. Item 2: clock gating, coarse then fine (2x2).
3. Item 5: R = 8 at 3x2 from B's lrc2 config (clock root first, item 12 inside), m = 2 then m = 3.
4. Item 9: host nibble port, input first, output behind a default-off mode bit.
5. Item 3: formal proofs with Yosys `sat -tempinduct` (local, in parallel with CI items).
6. Item 8: batch B = 2 (3x2, prefill only).
7. Item 10: QPI PSRAM after the cross-mode reset question; RAM B ping-pong last.
8. Item 7: on-chip vector buffer K = 512 (6x2, latches): dominated by R = 8 at half the area.
9. Item 13: arbiter coverage (CVC would be a download).
10. Item 6 DTR, item 11 no-overfetch: not worth a run on these numbers.
11. Item 4: done as a model above; item 15 portability and item 16 v3 after the winners; item 14 only on
    the owner's go.
