# Simulation environment for Git Bash on Windows:  source tools/simenv.sh
# Set up on 8 Dec 2026 (notes/v2c_07 §2.1): Icarus Verilog 12.0 and GNU make 4.4.1 (mingw32-make) from
# MSYS2's official ucrt64 repository, a Python 3.11 venv with test/requirements.txt (cocotb 2.1.0), and
# sky130A open_pdks 8afc8346 (sky130_fd_sc_hd only) unpacked from ciel's release archives.
# Override any of these before sourcing.
: "${TS_ROOT:=/e/extras/portfolio/ternary-silicon}"
: "${MSYS2_UCRT:=/c/msys64/ucrt64/bin}"
export PDK_ROOT="${PDK_ROOT:-E:/extras/portfolio/ternary-silicon/pdk/ciel/sky130/versions/8afc8346a57fe1ab7934ba5a6056ea8b43078e71}"
export PATH="$TS_ROOT/v2c/.venv/Scripts:$MSYS2_UCRT:$PATH"
iverilog -V 2>/dev/null | head -1
