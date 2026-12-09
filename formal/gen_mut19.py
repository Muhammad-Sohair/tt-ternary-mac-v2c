# SPDX-License-Identifier: Apache-2.0
"""Write formal/gen/tt_um_msohair_tmac2c_mut19.v: the top with mutant #19 (test/mutate_c.py index 19: the
arbiter's X_ACQ no longer waits for the flash /CS to go high). Used by the mut19_* tasks in tmac.sby."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD = "        X_ACQ: if (!f_busy && !f_open) x_state <= X_GO;"
NEW = "        X_ACQ: if (!f_busy) x_state <= X_GO;"
s = (ROOT / "src/tt_um_msohair_tmac2c.v").read_text(encoding="utf-8")
assert s.count(OLD) == 1
(ROOT / "formal/gen").mkdir(exist_ok=True)
(ROOT / "formal/gen/tt_um_msohair_tmac2c_mut19.v").write_text(s.replace(OLD, NEW), encoding="utf-8", newline="")
print("wrote formal/gen/tt_um_msohair_tmac2c_mut19.v")
