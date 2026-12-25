"""Resolve three append-at-end conflicts as a union: keep HEAD's block, then this branch's block.

Every conflict here is the same shape - two lines each appended their own entry to the end of one
list (a Python literal, a JS array, a TSV tail) - so the resolution is order-preserving concatenation,
not a choice. The script prints what it removed so the result is checkable rather than assumed.
"""
import pathlib

FILES = [
    r"D:/CUBI/Documents/GitHub/cubi-line1-pub001/tests/test_witness_ci_boot_contract.py",
    r"D:/CUBI/Documents/GitHub/cubi-line1-pub001/docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs",
    r"D:/CUBI/Documents/GitHub/cubi-line1-pub001/docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv",
]

for raw in FILES:
    p = pathlib.Path(raw)
    lines = p.read_text(encoding="utf-8", newline="").split("\n")
    out, mode = [], None
    heads = 0
    incoming = 0
    for line in lines:
        if line.startswith("<<<<<<<"):
            mode = "head"
            heads += 1
            continue
        if line.startswith("=======") and mode == "head":
            mode = "theirs"
            continue
        if line.startswith(">>>>>>>") and mode:
            mode = None
            continue
        if mode == "theirs":
            incoming += 1
        out.append(line)
    assert heads == 1, (raw, heads)
    p.write_text("\n".join(out), encoding="utf-8", newline="")
    print(f"{p.name}: conflicts={heads} theirs_lines_kept={incoming} remaining_markers="
          f"{sum(1 for l in out if l.startswith(('<<<<<<<', '=======', '>>>>>>>')))}")

# The TSV is the one file where a union can silently break a column contract.
reg = pathlib.Path(FILES[2]).read_text(encoding="utf-8").split("\n")
rows = [l for l in reg[1:] if l]
print("register lines", len(rows))
print("column counts", sorted({len(l.split(chr(9))) for l in rows}))
print("last row", rows[-1].split("\t")[0], "| fields", len(rows[-1].split("\t")))
specs = [l.split("\t")[0] for l in rows]
print("duplicates", [s for s in set(specs) if specs.count(s) > 1])
