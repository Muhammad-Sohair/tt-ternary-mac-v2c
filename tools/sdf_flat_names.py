# SPDX-License-Identifier: Apache-2.0
"""Make escaped hierarchical cell-instance names annotatable by Icarus's $sdf_annotate.

O4's carry-save tree is instantiated inside tmac_core, so after flattening its 144 FA/HA cells have escaped
names such as \\u_core.g_csa.g_row[0].u_dot.u1.u_fa (one identifier containing dots). The SDF writes them
correctly as u_core\\.g_csa\\.g_row\\[0\\]\\.u_dot\\.u1\\.u_fa with DIVIDER '.', but Icarus 12's SDF reader
treats the escaped dots as hierarchy ("SDF WARNING: Cannot find u_core in scope tb.user_project") and leaves
those cells without their SDF delays. Found 8 Dec in O4's and O2's SDF runs (144 warnings each; C has none).

This renames every escaped cell instance, in the simulation copies of the netlist and of the (folded) SDF,
to a plain identifier: '.' -> '__', '[' and ']' -> '_'. Instance names only (nets keep their escaped names);
the mapping is one-to-one (checked), so the circuit is unchanged.

usage: python sdf_flat_names.py <netlist.v> <file.sdf>   (both rewritten in place)
"""
import re
import sys


def flat(name):
    return name.replace(".", "__").replace("[", "_").replace("]", "_")


def main():
    nl_path, sdf_path = sys.argv[1], sys.argv[2]
    nl = open(nl_path, encoding="ascii", errors="strict").read()
    pat = re.compile(r"^(\s*sky130_fd_sc_hd__\w+\s+)\\(\S+)(\s)", re.M)
    names = {m.group(2) for m in pat.finditer(nl)}
    mapping = {n: flat(n) for n in names}
    assert len(set(mapping.values())) == len(mapping), "renaming would merge instances"
    plain = set(re.findall(r"^\s*sky130_fd_sc_hd__\w+\s+([A-Za-z_][\w$]*)\s", nl, re.M))
    assert not plain & set(mapping.values()), "a new name collides with an existing instance"
    nl2, n_nl = pat.subn(lambda m: m.group(1) + mapping[m.group(2)] + m.group(3), nl)
    sdf = open(sdf_path, encoding="ascii", errors="strict").read()

    def inst(m):
        raw = m.group(1)
        un = re.sub(r"\\(.)", r"\1", raw)
        return f"(INSTANCE {mapping[un]})" if un in mapping else m.group(0)
    sdf2, n_sdf_all = re.subn(r"\(INSTANCE\s+((?:\\.|[^)\s])+)\)", inst, sdf)
    n_sdf = sum(1 for m in re.finditer(r"\(INSTANCE\s+((?:\\.|[^)\s])+)\)", sdf)
                if re.sub(r"\\(.)", r"\1", m.group(1)) in mapping)
    left = len(re.findall(r"\(INSTANCE\s+[^)\s]*\\\.", sdf2))
    assert left == 0, f"{left} escaped hierarchical instances left in the SDF"
    open(nl_path, "w", encoding="ascii", newline="\n").write(nl2)
    open(sdf_path, "w", encoding="ascii", newline="\n").write(sdf2)
    print(f"{nl_path}: renamed {n_nl} escaped cell instances; {sdf_path}: {n_sdf} INSTANCE entries mapped")


if __name__ == "__main__":
    main()
