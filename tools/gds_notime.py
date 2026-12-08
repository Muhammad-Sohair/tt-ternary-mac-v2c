# SPDX-License-Identifier: Apache-2.0
"""md5 of a GDSII file with the BGNLIB/BGNSTR timestamp fields zeroed (record types 0x01, 0x05)."""
import hashlib, struct, sys
for path in sys.argv[1:]:
    b = bytearray(open(path, "rb").read()); i = n = 0
    while i + 4 <= len(b):
        ln, rt = struct.unpack(">HB", b[i:i+3])
        if ln < 4: break
        if rt in (0x01, 0x05):
            b[i+4:i+ln] = bytes(ln - 4); n += 1
        i += ln
    print(hashlib.md5(b).hexdigest(), f"timestamps zeroed {n}", len(b), "bytes", path.split("/")[-3])
