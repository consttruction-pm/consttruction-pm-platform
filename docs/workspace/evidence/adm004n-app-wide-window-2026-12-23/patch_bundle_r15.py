"""ADM-004n: let the bundle read a closed drift, and carry the fourth witness run 15 made necessary.

`bundle.py`'s `drift_facts()` grabbed `changed spans quoting #<n> by name` and asserted `out["rows"]` was non-zero,
because it was written against the tree where main's bookings had left 81 matrix rows out of date. Rebase #15 landed
those repairs under the branch, so the regenerated matrix is now byte-identical to the committed file and the census
prints zeros - which is a result, and the README has to say so instead of quoting a drift that no longer exists.

The other half is the booking itself: run 51456460075 is the walk the row now cites, so its artifact, its transcript
and its preview request log ship beside the three earlier witnesses, `rebase15.log` records the five stops that
rewrote the head they were taken on, and the instruments that did the work - `stamp_row.py`,
`patch_drift_closed.py`, `resolve15.py`, `resolve15_1.py` - join the bundle so the chain is re-runnable rather than
remembered.

The guard below checks the replacement before the original because three of these blocks end with the text they
replace, and a patcher that searches for its own old string after a successful edit re-applies it: the first run of
this file duplicated the instrument names, the two run-15 reasons and the rebase #15 bullet, and `bundle.py` then
failed its own file census. Every block here is the deduplicated final text, so a re-run prints "already applied" eight times and changes
nothing.

Applied by: `py -3 patch_bundle_r15.py`, before `bundle.py`.
"""

from pathlib import Path

P = Path("D:/Temp/adm004n/bundle.py")
t = P.read_text(encoding="utf-8")


def sub(old: str, new: str, tag: str) -> None:
    global t
    if t.count(new):
        print("already applied", tag)
        return
    assert t.count(old) == 1, f"{tag}: {t.count(old)} matches"
    t = t.replace(old, new)
    print("applied", tag)


sub(
    r'''    "witness_ci51328166350.json", "witness_ci51328166350.log", "preview_ci51328166350.log",
    "legs_head.log", "fetch_ci.py", "rebook_facts.log",''',
    r'''    "witness_ci51328166350.json", "witness_ci51328166350.log", "preview_ci51328166350.log",
    # the witness rebase #15 forced: the head run 51328166350 served had been rewritten out of the branch, and main
    # had moved apps/web/vercel.json and a sibling harness above it, neither of which a booking may ride on
    "witness_ci51456460075.json", "witness_ci51456460075.log", "preview_ci51456460075.log", "rebase15.log",
    "legs_head.log", "fetch_ci.py", "rebook_facts.log",''',
    "keep-run15-witnesses",
)

sub(
    r'''    "patch_bundle_extras.py", "patch_bundle_stamp.py",''',
    r'''    "patch_bundle_extras.py", "patch_bundle_stamp.py", "patch_bundle_r15.py", "patch_drift_closed.py",
    "stamp_row.py", "resolve15.py", "resolve15_1.py",''',
    "keep-run15-instruments",
)

sub(
    r'''    (r"rollup_sample\.log",''',
    r'''    (r"(register_before_stamp|census_before_run15)\.tsv",
     "the snapshot the stamped row was diffed against, kept so the three cells row-sync moved can be read back; the "
     "stamped row itself is tracked and digested"),
    (r"PARK\.md",
     "the park note the session left when the owner paused the line; it records where work stopped, not what the "
     "unit measured"),
    (r"rollup_sample\.log",''',
    "reasons-for-run15-leftovers",
)

sub(
    r'''    (r"(builder_final|header_walk|rebook_docs|verify_head_claims)\.log",''',
    r'''    (r"(builder_final|header_walk|rebook_docs|verify_head_claims|verify_bundle)\.log",''',
    "reason-for-verify-bundle-log",
)

sub(
    r'''- `drift_control.py` with its transcript is the negative control on the coverage gate: {drift['rows']} of
  {drift['total']} generated rows differ from what the commit carried, every one of them moving its evidence
  span in the {drift['col_span']} column{drift['status_clause']}, and spread over {drift['chapters']} chapter/section groups — the largest is {drift['chapter_label']} at
  {drift['top_rows']} rows — whose changed spans cite {drift['prs']} merge requests ({drift['pr_list']}),
  {drift['named']} of them quoting {drift['pr']} by name, and none of them naming ADM-004n: the staleness the
  regeneration repairs is main's, and this is the record that says so rather than a silent rewrite of a generated
  file.''',
    r'''- {drift['bullet']}''',
    "readme-drift-bullet",
)

sub(
    r'''    out = {
        "rows": grab(r"^rows that differ: (\d+)", int),
        "total": grab(r"header \+ (\d+) topic rows", int),
        "named": grab(r"changed spans quoting #\d+ by name: (\d+) of", int),
        "pr": grab(r"changed spans quoting (#\d+) by name"),
        "chapters": grab(r"^differing rows belong to: (\d+) chapter/section groups", int),
        "chapter_label": grab(r"^largest group label: (.+?) \(\d+ of \d+\)$").strip(),
        "top_rows": grab(r"^largest group label: .+? \((\d+) of \d+\)$", int),
        "prs": grab(r"^merge requests the changed spans quote: (\d+) ", int),
        "pr_list": grab(r"^merge requests the changed spans quote: \d+ \((.+)\)$"),
        "rails": grab(r"toolbar-rails-v26.mjs: (\d+) of", int),
        "ev": grab(r"^rows differing in the evidence column: (\d+) of", int),
        "moved": grab(r"^rows also moving row_status or next_action: (\d+)", int),
        "cols": grab(r"^columns that differ: \[[\d, ]+\] \[(.+)\]$"),
    }
    names = [s.strip().strip("'") for s in out["cols"].split(",")]
    out["col_span"] = (f"`{names[0]}`" if len(names) == 1 else
                       ", ".join(f"`{n}`" for n in names[:-1]) + f" and `{names[-1]}`")
    row = re.search(r'^  status row: (.+?): row_status "(.+?)" -> "(.+)"$', text, re.M)
    out["status_clause"] = (
        f", {out['moved']} of them also closing a rollup status (`{row.group(2)}` -> `{row.group(3)}` on "
        f"`{row.group(1).rsplit(' / ', 1)[-1]}`)" if row else "")
    assert out["rows"] and out["rows"] <= out["total"], out
    assert names[0] == "audit_evidence" and set(names) <= {"audit_evidence", "row_status", "next_action"}, names
    assert out["ev"] == out["rows"] and out["moved"] <= 1 and bool(row) == (out["moved"] == 1), out
    assert out["chapters"] >= 1 and 0 < out["top_rows"] <= out["rows"], out
    assert out["named"] <= out["rows"] and out["prs"] >= 1 and out["rails"] <= out["rows"], out
    return out''',
    r'''    def grab_or(pat: str, default):
        # a closed census prints the same lines with zeroes and no merge-request token, so the reads that only mean
        # something for a drift that exists come back as their empty value here and are checked as such below
        m = re.search(pat, text, re.M)
        return default if m is None else m.group(1)

    out = {
        "rows": grab(r"^rows that differ: (\d+)", int),
        "total": grab(r"header \+ (\d+) topic rows", int),
        "named": grab_or(r"changed spans quoting #\d+ by name: (\d+) of", 0),
        "pr": grab_or(r"changed spans quoting (#\d+) by name", "nothing"),
        "chapters": grab(r"^differing rows belong to: (\d+) chapter/section groups", int),
        "chapter_label": grab_or(r"^largest group label: (.+?) \(\d+ of \d+\)$", "no group").strip(),
        "top_rows": grab_or(r"^largest group label: .+? \((\d+) of \d+\)$", 0),
        "prs": grab(r"^merge requests the changed spans quote: (\d+) ", int),
        "pr_list": grab_or(r"^merge requests the changed spans quote: \d+ \((.+?)\)$", "none"),
        "rails": grab(r"toolbar-rails-v26.mjs: (\d+) of", int),
        "ev": grab(r"^rows differing in the evidence column: (\d+) of", int),
        "moved": grab(r"^rows also moving row_status or next_action: (\d+)", int),
        "cols": grab_or(r"^columns that differ: \[[\d, ]+\] \[(.+?)\]", ""),
    }
    out["top_rows"] = int(out["top_rows"])
    names = [s.strip().strip("'") for s in out["cols"].split(",") if s.strip()]
    # with no differing rows there is no column list to read, and a sentence must not index an empty one
    out["col_span"] = ("no column" if not names else f"`{names[0]}`" if len(names) == 1 else
                       ", ".join(f"`{n}`" for n in names[:-1]) + f" and `{names[-1]}`")
    row = re.search(r'^  status row: (.+?): row_status "(.+?)" -> "(.+)"$', text, re.M)
    out["status_clause"] = (
        f", {out['moved']} of them also closing a rollup status (`{row.group(2)}` -> `{row.group(3)}` on "
        f"`{row.group(1).rsplit(' / ', 1)[-1]}`)" if row else "")
    if out["rows"]:
        assert out["rows"] <= out["total"], out
        assert names and names[0] == "audit_evidence", names
        assert set(names) <= {"audit_evidence", "row_status", "next_action"}, names
        assert out["ev"] == out["rows"] and out["moved"] <= 1 and bool(row) == (out["moved"] == 1), out
        assert out["chapters"] >= 1 and 0 < out["top_rows"] <= out["rows"], out
        assert out["named"] <= out["rows"] and out["prs"] >= 1 and out["rails"] <= out["rows"], out
        out["bullet"] = (
            f"`drift_control.py` with its transcript is the negative control on the coverage gate: {out['rows']} of "
            f"{out['total']} generated rows differ from what the commit carried, every one of them moving its "
            f"evidence span in the {out['col_span']} column{out['status_clause']}, and spread over "
            f"{out['chapters']} chapter/section groups - the largest is {out['chapter_label']} at "
            f"{out['top_rows']} rows - whose changed spans cite {out['prs']} merge requests ({out['pr_list']}), "
            f"{out['named']} of them quoting {out['pr']} by name, and none of them naming ADM-004n: the staleness "
            f"the regeneration repairs is main's, and this is the record that says so rather than a silent rewrite "
            f"of a generated file.")
    else:
        assert out["ev"] == out["moved"] == out["top_rows"] == out["prs"] == out["chapters"] == 0, out
        assert not names and not row and "byte-identical to the committed one" in text, out
        out["bullet"] = (
            f"`drift_control.py` with its transcript reads the coverage gate closed on the tree this row is booked "
            f"on: regenerating the matrix over it differs from the committed file in {out['rows']} of "
            f"{out['total']} topic rows, so no evidence span moves and no rollup status changes. The drift this "
            f"branch used to carry was main's restamping of spans under bookings written before its merges landed; "
            f"rebase #15 put this branch on the tip that carries those repairs, and the census is the measurement "
            f"that says so rather than this prose. `build-help-coverage-matrix.mjs --check` exits 0 on the same tree.")
    return out''',
    "drift-facts-zero",
)

sub(
    r'''  says it served. Three such witnesses ship here, one per head this unit's booking moved across, with the preview''',
    r'''  says it served. Four such witnesses ship here, one per head this unit's booking moved across, with the preview''',
    "four-witnesses",
)

sub(
    r'''- `rebase14.log` is that rebase's own transcript: which files collided at each of the four stops, and which''',
    r'''- `rebase15.log` is the same record for the rebase that moved the booking again: main took #2778 and #2780 while
  the PR sat open, the same matrix row collided at five stops, and `resolve15.py` took each one by union so neither
  this unit's restamp nor line 2's row was deleted by a paste. It is also why the fourth witness run exists.
- `rebase14.log` is that rebase's own transcript: which files collided at each of the four stops, and which''',
    "rebase15-bullet",
)

for token in ('"patch_bundle_r15.py"', "- `rebase15.log` is", r'(r"PARK\.md",',
              '"witness_ci51456460075.json"'):
    assert t.count(token) == 1, (token, t.count(token))

P.write_text(t, encoding="utf-8", newline="")
compile(P.read_text(encoding="utf-8"), str(P), "exec")
print("bundle.py reads a closed drift and carries run 15's witness")
