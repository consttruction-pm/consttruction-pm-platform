"""ADM-004n: let the drift census measure a closed drift instead of refusing to run on one.

`drift_control.py` existed because `build-help-coverage-matrix.mjs --check` failed on this branch while the drift
belonged to other lines' bookings - 81 rows restamping evidence spans under prose written before those merges landed.
Rebase #15 replayed the branch onto `2e843876b`, which already carries those repairs, so regenerating the matrix over
the rebased tree prints this branch's committed file byte for byte: zero differing rows. The instrument asserted that
away ("the builder has not been run over it") and `rebook_docs.py` interpolates a sentence about rows that moved, so
the chain could not state the true result and the booked prose still claimed 81 rows of drift.

Both files now treat zero as a measurement: the census prints the same parseable lines with zeroes, the invariant
assertions run when there are rows and the booked clause has a closed-drift branch that says which tree it was
measured on. Nothing here loosens the negative control - a tree that *does* show drift naming ADM-004n still fails.

Applied by: `py -3 patch_drift_closed.py`, before `drift_control.py` and `rebook_docs.py`.
"""

from pathlib import Path

OUT = Path("D:/Temp/adm004n")


def patch(name: str, pairs) -> None:
    P = OUT / name
    t = P.read_text(encoding="utf-8")
    for old, new, tag in pairs:
        if t.count(old) == 0 and t.count(new) == 1:
            # a patcher that cannot be re-run is a patcher that has to be remembered, and this one was interrupted
            # mid-file by its own syntax error, so an already-applied half has to report itself rather than fail
            print("already applied", name, tag)
            continue
        assert t.count(old) == 1, f"{name} {tag}: {t.count(old)} matches"
        t = t.replace(old, new)
        print("applied", name, tag)
    P.write_text(t, encoding="utf-8", newline="")
    compile(P.read_text(encoding="utf-8"), str(P), "exec")


patch("drift_control.py", [
    (
        r'''assert rows, ("no row of the working copy differs from HEAD:\'s - the builder has not been run over it, so "
    "there is no drift to census (run build-help-coverage-matrix.mjs without --check first)")
assert all(len(a) == len(b) == len(hdr) for a, b in rows)''',
        r'''# A closed drift is a result, not a missing measurement. The first version of this instrument asserted rows were
# non-empty because the state it was written for had 81 rows to census; rebase #15 landed main's own repairs under
# them, so the generator now agrees with the committed file exactly and the honest print is a census of nothing.
assert all(len(a) == len(b) == len(hdr) for a, b in rows)''',
        "zero-is-a-result",
    ),
    (
        r'''top_group, top_rows), = groups.most_common(1)''',
        r'''top_group, top_rows) = (groups.most_common(1)[0] if groups else (("no group", "no group"), 0))''',
        "empty-groups",
    ),
    (
        r'''print(f"columns that differ: {cols} {[hdr[i] for i in cols]}")''',
        r'''print(f"columns that differ: {cols} {[hdr[i] for i in cols]}"
      + ("" if cols else " - the generated file is byte-identical to the committed one"))''',
        "columns-line",
    ),
    (
        r'''print(f"largest group label: {top_group[0]} / {top_group[1]} ({top_rows} of {len(rows)})")
print(f"merge requests the changed spans quote: {len(pr_count)} "
      f"({', '.join(f'{p} {n}' for p, n in pr_count.most_common())})")''',
        r'''print(f"largest group label: {top_group[0]} / {top_group[1]} ({top_rows} of {len(rows)})")
print(f"merge requests the changed spans quote: {len(pr_count)} "
      f"({', '.join(f'{p} {n}' for p, n in pr_count.most_common()) if pr_count else 'none'})")''',
        "pr-line",
    ),
    (
        r'''assert set(cols) <= {7, 8, 9} and 7 in cols, cols''',
        r'''assert set(cols) <= {7, 8, 9} and (7 in cols or not rows), cols''',
        "cols-assert",
    ),
    (
        r'''assert all(p.startswith("#") for p in pr_count) and sum(pr_count.values()) >= pr_count[named] > 0, pr_count
print("verdict: the drift is "
      f"{', '.join(pr_count)} restamping spans under bookings written before they landed"
      + (f", and {len(moved)} rollup row closing its status as those spans stopped being partial" if moved else "")
      + "; this unit's row and topics are untouched by it")''',
        r'''assert all(p.startswith("#") for p in pr_count) and (
    sum(pr_count.values()) >= pr_count[named] > 0 if pr_count else not rows), pr_count
tip = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
if rows:
    verdict = ("the drift is "
               + ", ".join(pr_count) + " restamping spans under bookings written before they landed"
               + (f", and {len(moved)} rollup row closing its status as those spans stopped being partial"
                  if moved else "")
               + "; this unit's row and topics are untouched by it")
else:
    # the closed case is stated as what was measured, on the tree it was measured on, so a later reader can re-take
    # the census rather than trust this line
    verdict = (f"no drift to census on this tree: the generator prints the committed matrix byte for byte over "
               f"{len(head) - 1} topic rows, so whatever main's bookings owed the matrix was settled by the rebase "
               f"that put this branch on {tip}; this unit's row and topics are untouched by it")
print("verdict: " + verdict)''',
        "verdict-branch",
    ),
])

patch("rebook_docs.py", [
    (
        r'''f["drift_cols"] = grab(r"^columns that differ: \[[\d, ]+\] \[(.+)\]$")''',
        r'''def grab_or(pat: str, default):
    m = re.search(pat, drift_text, re.M)
    return default if m is None else m.group(1)


f["drift_cols"] = grab_or(r"^columns that differ: \[[\d, ]+\] \[(.+?)\]", "")''',
        "tolerant-cols",
    ),
    (
        r'''f["drift_groups"] = grab(r"^differing rows belong to: (\d+) chapter/section groups", int)
f["drift_top"] = grab(r"^largest group label: (.+?) \(\d+ of \d+\)$").strip()
f["drift_top_rows"] = grab(r"^largest group label: .+? \((\d+) of \d+\)$", int)
f["drift_prs"] = grab(r"^merge requests the changed spans quote: (\d+) ", int)''',
        r'''f["drift_groups"] = grab(r"^differing rows belong to: (\d+) chapter/section groups", int)
f["drift_top"] = grab_or(r"^largest group label: (.+?) \(\d+ of \d+\)$", "no group").strip()
f["drift_top_rows"] = grab(r"^largest group label: .+? \((\d+) of \d+\)$", int)
f["drift_prs"] = grab(r"^merge requests the changed spans quote: (\d+) ", int)''',
        "tolerant-top",
    ),
    (
        r'''f["drift_pr_list"] = grab(r"^merge requests the changed spans quote: \d+ \((.+)\)$")
f["drift_rails"] = grab(r"toolbar-rails-v26.mjs: (\d+) of", int)''',
        r'''f["drift_pr_list"] = grab_or(r"^merge requests the changed spans quote: \d+ \((.+?)\)$", "none")
f["drift_rails"] = grab(r"toolbar-rails-v26.mjs: (\d+) of", int)''',
        "tolerant-pr-list",
    ),
    (
        r'''assert 0 < f["drift_top_rows"] <= f["drift_rows"] < f["drift_total"], f
assert names[0] == "audit_evidence" and set(names) <= {"audit_evidence", "row_status", "next_action"}, names
assert f["drift_ev"] == f["drift_rows"] and f["drift_moved"] <= 1, f
assert (f["drift_moved"] == 1) == bool(status_row), (f["drift_moved"], status_row)
assert 0 <= f["drift_rails"] <= f["drift_rows"] and f["drift_prs"] >= 1, f''',
        r'''# The drift clause reads one of two ways depending on whether the census found rows, so the invariants that only
# mean something for a drift that exists are guarded by its own count rather than dropped.
assert f["drift_rows"] < f["drift_total"], f
if f["drift_rows"]:
    assert 0 < f["drift_top_rows"] <= f["drift_rows"], f
    assert names[0] == "audit_evidence" and set(names) <= {"audit_evidence", "row_status", "next_action"}, names
    assert f["drift_ev"] == f["drift_rows"] and f["drift_moved"] <= 1, f
    assert (f["drift_moved"] == 1) == bool(status_row), (f["drift_moved"], status_row)
    assert 0 <= f["drift_rails"] <= f["drift_rows"] and f["drift_prs"] >= 1, f
else:
    assert f["drift_ev"] == f["drift_top_rows"] == f["drift_prs"] == f["drift_groups"] == 0, f
    assert not status_row and "byte-identical to the committed one" in drift_text, f
f["drift_clause"] = (
    # `string.Template.substitute` expands one pass, so the clause interpolates its own figures here rather than
    # leaving placeholder tokens that would survive into the booked sentence.
    f"for drift this unit did not cause: {f['drift_rows']} of its {f['drift_total']} topic rows differ from what the "
    f"generator prints on this tree, and every differing cell is bookkeeping: the moves sit in the "
    f"{f['drift_col_span']} only, {f['drift_ev']} of {f['drift_rows']} rewrite their evidence span and "
    f"{f['drift_moved_word']} also closes a rollup status ({f['drift_status_detail']}), spread over "
    f"{f['drift_groups']} chapter/section groups whose largest is {f['drift_top']} at {f['drift_top_rows']} rows, and "
    f"quoting {f['drift_prs']} merge requests ({f['drift_pr_list']}) whose source anchors moved under bookings "
    f"written before this one landed. None of the differing rows names ADM-004n, which is the control's point: the "
    f"repair is main's drift this branch carries rather than a claim this unit makes"
    if f["drift_rows"] else
    "for drift, and on the tree this row is booked on there is none left to carry: "
    f"build-help-coverage-matrix.mjs regenerates the committed matrix byte for byte over {f['drift_total']} topic "
    f"rows, so {f['drift_rows']} rows differ, no evidence span moves, and the census is a measurement of a closed "
    "drift rather than "
    "an assumption - the repairs other lines owed the matrix landed on main under this branch, and this unit's row "
    "and topics sit outside the comparison because they were never the drift's author"
)''',
        "drift-clause-branch",
    ),
    (
        r'''    "for drift this unit did not cause: $drift_rows of its $drift_total topic rows differ from what the generator "
    "prints on this tree, and every differing cell is bookkeeping: the moves sit in the $drift_col_span only, "
    "$drift_ev of $drift_rows rewrite their evidence span and $drift_moved_word also closes a rollup status "
    "($drift_status_detail), spread over $drift_groups "
    "chapter/section groups whose largest is $drift_top at $drift_top_rows rows, and quoting $drift_prs merge "
    "requests ($drift_pr_list) whose source anchors moved under bookings written before this one landed. None of "
    "the differing rows names ADM-004n, which is the control's point: the repair is main's drift this branch "
    "carries rather than a claim this unit makes (drift_control.py and its log in $BUNDLE_REF; $topics Help topics: "
    "$buckets). "''',
        r'''    "$drift_clause (drift_control.py and its log in $BUNDLE_REF; $topics Help topics: $buckets). "''',
        "template-uses-clause",
    ),
])
print("the drift census and the booked clause both state a closed drift")
