"""Fix two flaws in patch_provenance.py before it runs.

`status_tail` is injected as a Template *value*, so a `$short` left inside it would reach the row unsubstituted, and
the STALE addition was wrong: the pre-rebase head is printed by `phrase_pairmove` from inside an artifact the bundle
ships, which is a citation a reviewer can open rather than a token to forbid.
"""

from pathlib import Path

p = Path("D:/Temp/adm004n/patch_provenance.py")
t = p.read_text(encoding="utf-8")

A_OLD = "of run {f[\\'booked_ci\\']} at $short,"
A_NEW = "of run {f[\\'booked_ci\\']} at {f[\\'short\\']},"
B_OLD = "else \"on a local served witness at $short with the CI stamp"
B_NEW = "else f\"on a local served witness at {f[\\'short\\']} with the CI stamp"
for old, new in ((A_OLD, A_NEW), (B_OLD, B_NEW)):
    assert t.count(old) == 1, (old, t.count(old))
    t = t.replace(old, new)
print("status_tail resolves the sha itself")

cut = t.index("stale-sha")
start = t.rindex("d = sub(", 0, cut)
end = t.index("d,\n)", cut) + len("d,\n)")  # through the closing paren of the sub() call and its newline
assert "witness_run28.log" in t[start:end], t[start:end][:120]
t = t[:start] + t[end:]
assert "stale-sha" not in t and "D.write_text(d," in t
p.write_text(t, encoding="utf-8", newline="")
compile(t, str(p), "exec")
print("patch_provenance.py is runnable")
