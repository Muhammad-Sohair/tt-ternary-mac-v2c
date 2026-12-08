| test | level | result | runtime (wall) | cycles (sim) | source |
|---|---|---|---|---|---|
| rtl_test (test) | RTL | 14/14 | 411 s | 2,829,709 | O2_flash-ebh_p2a |
| rtl_test_c (test_c) | RTL | 12/12 | 84 s | 592,160 | O2_flash-ebh_p2a |
| rtl_test_devkit (test_devkit) | RTL | 3/3 | 363 s | 44,046,750 | O2_flash-ebh_p2a |
| rtl_test_devkit_c (test_devkit_c) | RTL | 1/1 | 195 s | 3,074,450 | O2_flash-ebh_p2a |
| rtl_test_float (test_float) | RTL | 1/1 | 10 s | 5,874 | O2_flash-ebh_p2a |
| rtl_test_reset (test_reset) | RTL | 1/1 | 10 s | 6,058 | O2_flash-ebh_p2a |
| gl_test (test) | GL unit delay | 14/14 | 1,191 s | 2,525,649 | O2_flash-ebh_p2a |
| gl_test_c (test_c) | GL unit delay | 12/12 | 376 s | 592,160 | O2_flash-ebh_p2a |
| gl_test_float (test_float) | GL unit delay | 1/1 | 25 s | 5,874 | O2_flash-ebh_p2a |
| gl_test_reset (test_reset) | GL unit delay | 1/1 | 23 s | 6,058 | O2_flash-ebh_p2a |
| gl_test_xscan (test_xscan) | GL unit delay | 1/1; no X | 21 s | 26 | O2_flash-ebh_p2a |
| mut_0 (mutate_c) | RTL mutation | 9 caught / 1 survived (survivors: #0) | 1,974 s | — | O2_flash-ebh_p2a |
| mut_1 (mutate_c) | RTL mutation | 10 caught / 0 survived | 1,505 s | — | O2_flash-ebh_p2a |
| mut_2 (mutate_c) | RTL mutation | 10 caught / 0 survived | 2,325 s | — | O2_flash-ebh_p2a |
| mut_3 (mutate_c) | RTL mutation | 8 caught / 1 survived (survivors: #19) | 634 s | — | O2_flash-ebh_p2a |
| gl_trilm_c_div4_g8 (test_trilm) | GL unit delay | 1/1; 32 outputs exact, cos 0.999941 | 340 s | 273,886 | O2_flash-ebh_trilm |
| gl_trilm_c_div4_g8 (test_trilm, EBh) | GL unit delay | 1/1; 32 outputs exact, cos 0.999941 | 278 s | 255,574 | O2_flash-ebh_trilm_ebh |
| sdf_max_ss_test (test) | SDF max_ss | 14/14; SDF errors 0, warnings 0 | 797 s | 2,829,709 | O2_sdf2 |
| sdf_max_ss_test_c (test_c) | SDF max_ss | 12/12; SDF errors 0, warnings 0 | 235 s | 592,160 | O2_sdf2 |
| sdf_max_ss_test_float (test_float) | SDF max_ss | 1/1; SDF errors 0, warnings 0 | 22 s | 5,874 | O2_sdf2 |
| sdf_min_ff_test (test) | SDF min_ff | 14/14; SDF errors 0, warnings 0 | 787 s | 2,829,709 | O2_sdf2 |
| sdf_min_ff_test_c (test_c) | SDF min_ff | 12/12; SDF errors 0, warnings 0 | 234 s | 592,160 | O2_sdf2 |
| sdf_min_ff_test_float (test_float) | SDF min_ff | 1/1; SDF errors 0, warnings 0 | 24 s | 5,874 | O2_sdf2 |
| sdf_nom_tt_test (test) | SDF nom_tt | 14/14; SDF errors 0, warnings 0 | 799 s | 2,829,709 | O2_sdf2 |
| sdf_nom_tt_test_c (test_c) | SDF nom_tt | 12/12; SDF errors 0, warnings 0 | 238 s | 592,160 | O2_sdf2 |
| sdf_nom_tt_test_float (test_float) | SDF nom_tt | 1/1; SDF errors 0, warnings 0 | 24 s | 5,874 | O2_sdf2 |
| sdf_max_ss_trilm_c_div4_g8 (test_trilm) | SDF max_ss | 1/1; SDF errors 0, warnings 0; 32 outputs exact, cos 0.999941 | 112 s | 273,886 | O2_sdf2_trilm |
| sdf_min_ff_trilm_c_div4_g8 (test_trilm) | SDF min_ff | 1/1; SDF errors 0, warnings 0; 32 outputs exact, cos 0.999941 | 111 s | 273,886 | O2_sdf2_trilm |
| sdf_max_ss_trilm_c_div4_g8 (test_trilm, EBh) | SDF max_ss | 1/1; SDF errors 0, warnings 0; 32 outputs exact, cos 0.999941 | 151 s | 255,574 | O2_sdf2_trilm_ebh |
| sdf_min_ff_trilm_c_div4_g8 (test_trilm, EBh) | SDF min_ff | 1/1; SDF errors 0, warnings 0; 32 outputs exact, cos 0.999941 | 148 s | 255,574 | O2_sdf2_trilm_ebh |
