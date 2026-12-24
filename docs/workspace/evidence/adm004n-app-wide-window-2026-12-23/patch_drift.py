"""ADM-004n: let the drift control report a census that moved columns, not just one column.

`drift_control.py` was written when the regeneration disagreed with HEAD in exactly one column
(`audit_evidence`). Main's #2735/#2747 landings changed that: on this tree 81 rows differ and one of them also
closes a rollup status (`has partial rows` -> `all rows clean`, with its `next_action` following), so the old
`cols == [7]` invariant would have failed the run for a fact the generator itself now prints. The honest invariant
is narrower than "one column" but still falsifiable: only the three generated bookkeeping columns move, every
differing row moves its evidence span, at most one row changes its status, and no differing row touches this unit in
any column.

The script also gains an explicit precondition: the working copy has to be the regenerated one. When nobody has run
the builder, HEAD and the working copy are the same bytes, `rows` is empty, and `groups.most_common(1)` unpacks into
nothing - which reads as a crash rather than as "nothing was measured". Applied by `py -3 patch_drift.py`.
"""

from pathlib import Path

P = Path("D:/Temp/adm004n/drift_control.py")
t = P.read_text(encoding="utf-8")


def sub(old: str, new: str, tag: str) -> None:
    global t
    assert t.count(old) == 1, f"{tag}: {t.count(old)} matches"
    t = t.replace(old, new)
    print("applied", tag)


# 1. the precondition, stated before anything reads the census
sub(
    'rows = [(a.split("\\t"), b.split("\\t")) for a, b in zip(head, work) if a != b]\nassert all(len(a) == len(b) == len(hdr) for a, b in rows)',
    'rows = [(a.split("\\t"), b.split("\\t")) for a, b in zip(head, work) if a != b]\n'
    'assert rows, ("no row of the working copy differs from HEAD:\\'"'"'s - the builder has not been run over it, so "\n'
    '    "there is no drift to census (run build-help-coverage-matrix.mjs without --check first)")\n'
    'assert all(len(a) == len(b) == len(hdr) for a, b in rows)',
    "precondition",
)

# 2. the counts the booking quotes, including the ones the old single-column invariant could not express
sub(
    'this_unit = sum("ADM-004n" in a[7] + b[7] for a, b in rows)\ntopics = sum("adm004n" in b[7] for a, b in rows)\n(top_group, top_rows), = groups.most_common(1)',
    'this_unit = sum("ADM-004n" in a[7] + b[7] for a, b in rows)\ntopics = sum("adm004n" in b[7] for a, b in rows)\n'
    '# the negative control has to hold over the whole row, not over the column that used to be the only mover\n'
    'anycol = sum(1 for a, b in rows if "adm004n" in ("\\t".join(a + b)).lower())\n'
    'ev_rows = sum(1 for a, b in rows if a[7] != b[7])\n'
    'moved = [(a, b) for a, b in rows if a[8] != b[8] or a[9] != b[9]]\n'
    '(top_group, top_rows), = groups.most_common(1)',
    "measures",
)

# 3. the new lines, printed before the group census so the transcript reads evidence-first
sub(
    'print(f"columns that differ: {cols} {[hdr[i] for i in cols]}")',
    'print(f"columns that differ: {cols} {[hdr[i] for i in cols]}")\n'
    'print(f"rows differing in the evidence column: {ev_rows} of {len(rows)}")\n'
    'print(f"rows also moving row_status or next_action: {len(moved)}")\n'
    'for a, b in moved:\n'
    '    print(f"  status row: {a[0]} / {a[1]} / {a[2]}: row_status \\"{a[8]}\\" -> \\"{b[8]}\\"")\n'
    '    print(f"    its next_action: \\"{a[9]}\\" -> \\"{b[9]}\\"")',
    "print-lines",
)

# 4. the negative control, widened to every column of a differing row
sub(
    'print(f"changed rows naming ADM-004n: {this_unit}; rows whose new span mentions adm004n: {topics}")',
    'print(f"changed rows naming ADM-004n: {this_unit}; rows whose new span mentions adm004n: {topics}")\n'
    'print(f"differing rows mentioning adm004n in any column: {anycol} of {len(rows)}")',
    "print-anycol",
)

# 5. the invariant, restated for a census that spans three columns
sub(
    'assert cols == [7] and this_unit == 0 and topics == 0 and rows, (cols, this_unit, topics)\n'
    'assert all(p.startswith("#") for p in pr_count) and sum(pr_count.values()) >= pr_count[named] > 0, pr_count\n'
    'print("verdict: the drift is "\n'
    '      f"{\', \'.join(pr_count)} restamping spans under bookings written before they landed; "\n'
    '      "this unit\'s row and topics are untouched by it")',
    'assert set(cols) <= {7, 8, 9} and 7 in cols, cols\n'
    'assert this_unit == 0 and topics == 0 and anycol == 0, (this_unit, topics, anycol)\n'
    '# the whole drift is bookkeeping: every differing row moves its evidence span, and a status may close on at\n'
    '# most one row, because a rollup that flips on several would mean the register and the matrix disagree\n'
    'assert ev_rows == len(rows) and len(moved) <= 1, (ev_rows, len(moved), len(rows))\n'
    'assert all(a[0] != "ADM-004n" for a, b in moved), moved\n'
    'assert all(p.startswith("#") for p in pr_count) and sum(pr_count.values()) >= pr_count[named] > 0, pr_count\n'
    'print("verdict: the drift is "\n'
    '      f"{\', \'.join(pr_count)} restamping spans under bookings written before they landed"\n'
    '      + (f", and {len(moved)} rollup row closing its status as those spans stopped being partial" if moved else "")\n'
    '      + "; this unit\'s row and topics are untouched by it")',
    "invariants",
)

P.write_text(t, encoding="utf-8", newline="")
compile(t, str(P), "exec")
print("drift_control.py widened")
