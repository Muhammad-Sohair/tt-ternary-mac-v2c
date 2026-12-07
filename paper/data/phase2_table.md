| test | level | result | runtime (wall) | cycles (sim) | source |
|---|---|---|---|---|---|
| rtl_test (test) | RTL | 14/14 | 241 s | 2,829,709 | p2a |
| rtl_test_c (test_c) | RTL | 10/10 | 50 s | 415,211 | p2_final_testc |
| rtl_test_devkit (test_devkit) | RTL | 3/3 | 196 s | 44,046,750 | p2a |
| rtl_test_devkit_c (test_devkit_c) | RTL | 1/1 | 97 s | 3,074,450 | p2a |
| rtl_test_float (test_float) | RTL | 1/1 | 6 s | 5,874 | p2a |
| rtl_test_reset (test_reset) | RTL | 1/1 | 6 s | 6,058 | p2a |
| rtl_trilm_a_div4 (test_trilm) | RTL | 1/1; 512 outputs exact, cos 0.999950 | 1,138 s | 8,988,678 | p2_final_trilm |
| rtl_trilm_c_div2 (test_trilm) | RTL | 1/1; 512 outputs exact, cos 0.999950 | 472 s | 2,190,358 | p2_final_trilm |
| rtl_trilm_c_div4 (test_trilm) | RTL | 1/1; 512 outputs exact, cos 0.999950 | 615 s | 3,357,286 | p2_final_trilm |
| rtl_trilm_c_div8 (test_trilm) | RTL | 1/1; 512 outputs exact, cos 0.999950 | 889 s | 6,016,114 | p2_final_trilm |
| rtl_trilm_c_down (test_trilm) | RTL | 1/1; 512 outputs exact, cos 0.999279 | 1,310 s | 7,539,174 | p2_final_trilm |
| gl_test (test) | GL unit delay | 14/14 | 1,207 s | 2,525,649 | p2a |
| gl_test_c (test_c) | GL unit delay | 10/10 | 206 s | 415,211 | p2_final_testc |
| gl_test_float (test_float) | GL unit delay | 1/1 | 12 s | 5,874 | p2a |
| gl_test_reset (test_reset) | GL unit delay | 1/1 | 11 s | 6,058 | p2a |
| gl_test_xscan (test_xscan) | GL unit delay | 1/1; no X | 8 s | 26 | p2a |
| gl_trilm_c_div4_g8 (test_trilm) | GL unit delay | 1/1; 32 outputs exact, cos 0.999941 | 191 s | 273,886 | p2_final_trilm |
| mut_0 (mutate_c) | RTL mutation | 6 caught / 1 survived (survivors: #0) | 1,219 s | — | p2a |
| mut_1 (mutate_c) | RTL mutation | 7 caught / 0 survived | 1,087 s | — | p2a |
| mut_2 (mutate_c) | RTL mutation | 7 caught / 0 survived | 1,501 s | — | p2a |
| mut_3 (mutate_c) | RTL mutation | 6 caught / 1 survived (survivors: #19) | 343 s | — | p2a |
| sdf_max_ss_test (test) | SDF max_ss | 14/14; SDF errors 0 | 1,165 s | 2,829,709 | p2a |
| sdf_max_ss_test_c (test_c) | SDF max_ss | 10/10; SDF errors 0 | 191 s | 415,211 | p2_final_testc |
| sdf_max_ss_test_float (test_float) | SDF max_ss | 1/1; SDF errors 0 | 21 s | 5,874 | p2a |
| sdf_max_ss_trilm_c_div4_g8 (test_trilm) | SDF max_ss | 1/1; SDF errors 0; 32 outputs exact, cos 0.999941 | 190 s | 273,886 | p2_final_trilm |
| sdf_min_ff_test (test) | SDF min_ff | 14/14; SDF errors 0 | 1,140 s | 2,829,709 | p2a |
| sdf_min_ff_test_c (test_c) | SDF min_ff | 10/10; SDF errors 0 | 187 s | 415,211 | p2_final_testc |
| sdf_min_ff_test_float (test_float) | SDF min_ff | 1/1; SDF errors 0 | 26 s | 5,874 | p2a |
| sdf_min_ff_trilm_c_div4_g8 (test_trilm) | SDF min_ff | 1/1; SDF errors 0; 32 outputs exact, cos 0.999941 | 154 s | 273,886 | p2_final_trilm |
| sdf_nom_tt_test (test) | SDF nom_tt | 14/14; SDF errors 0 | 1,095 s | 2,829,709 | p2a |
| sdf_nom_tt_test_c (test_c) | SDF nom_tt | 10/10; SDF errors 0 | 189 s | 415,211 | p2_final_testc |
| sdf_nom_tt_test_float (test_float) | SDF nom_tt | 1/1; SDF errors 0 | 21 s | 5,874 | p2a |
