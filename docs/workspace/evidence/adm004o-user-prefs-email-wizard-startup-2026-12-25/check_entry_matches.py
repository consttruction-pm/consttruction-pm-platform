"""Prove the instrument still writes the text the register now holds.

`fix_d723.py` corrected the landed entry by hand; if `apply_docs.py` were left holding the older
prose, the next unit that copies it would book a superseded sentence. This reads ENTRY out of the
script, substitutes the same tokens it substitutes, and compares the result to the entry actually in
the register, line for line.
"""
import ast
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

SRC = Path(r"D:/Temp/adm004o/apply_docs.py")
REGISTER = Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001/docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md")

tree = ast.parse(SRC.read_text(encoding="utf-8"))
entry = None
consts = {}
for node in tree.body:
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "ENTRY":
        entry = ast.literal_eval(node.value)
    if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) in ("RUN", "CAPTURED", "SHORT"):
        consts[node.targets[0].id] = node.value

assert entry, "apply_docs.py no longer defines ENTRY as a literal"
text = REGISTER.read_bytes().decode("utf-8").replace("\r\n", "\n")
start = text.index("### D-723 - ADM-004o")
rest = text[start:]
end = rest.index("\n\n---\n") if "\n\n---\n" in rest else len(rest)
landed = rest[:end]

def literal(name, sample):
    return re.compile(r"%s = \"([^\"]+)\"" % name).search(SRC.read_text(encoding="utf-8")).group(1) or sample

run = re.search(r"^\s*51686401799", landed, re.M)
# The placeholders the script substitutes are a run id, a capture stamp and a head; the landed entry
# carries the booked ones. Rebuild ENTRY with those values so the comparison is like for like.
booked_run = "51713107562"
booked_captured = "2026-12-25T02:58:14.913Z"
booked_head = "d192c9710"
built = entry.replace("RUN", booked_run).replace("CAPTURED", booked_captured).replace("HEAD", booked_head)
built = built.rstrip("\n")
landed = landed.rstrip("\n")
if built == landed:
    print("ENTRY matches the landed D-723 exactly (%d lines)" % len(built.split("\n")))
    raise SystemExit(0)
bl, ll = built.split("\n"), landed.split("\n")
print("DIFFERS: instrument %d lines, register %d lines" % (len(bl), len(ll)))
for i in range(max(len(bl), len(ll))):
    a = bl[i] if i < len(bl) else "<missing>"
    b = ll[i] if i < len(ll) else "<missing>"
    if a != b:
        print("  line %d\n    instrument: %r\n    register  : %r" % (i + 1, a[:120], b[:120]))
raise SystemExit(1)
