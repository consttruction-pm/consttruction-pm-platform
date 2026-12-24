"""ADM-004n: move the drift sentences with the drift census.

`drift_control.py` now measures a census that spans three generated columns, so the three places that quote it -
the matrix row's gate clause (`rebook_docs.py`), the bundle README (`bundle.py`), and the PR body - have to stop
saying "the `audit_evidence` column and in that column only". Each of them reads the new lines out of the same
transcript rather than being told the number, and each keeps the negative control the sentence exists for: only
bookkeeping columns move, every differing row moves its evidence span, at most one row closes a status, and nothing
in the drift touches ADM-004n in any column.

Applied by: `py -3 patch_drift_docs.py`, then re-run `drift_control.py` (already green) and `rebook_docs.py`.
"""

from pathlib import Path

# ------------------------------------------------------------------ rebook_docs.py
P = Path("D:/Temp/adm004n/rebook_docs.py")
t = P.read_text(encoding="utf-8")


def sub(old: str, new: str, tag: str, text: str | None = None) -> str:
    body = t if text is None else text
    assert body.count(old) == 1, f"{tag}: {body.count(old)} matches"
    print("applied", tag)
    return body.replace(old, new)


t = sub(
    'f["drift_cols"] = grab(r"^columns that differ: \\[7\\] \\[(.+)\\]$")',
    'f["drift_cols"] = grab(r"^columns that differ: \\[[\\d, ]+\\] \\[(.+)\\]$")\n'
    'f["drift_ev"] = grab(r"^rows differing in the evidence column: (\\d+) of", int)\n'
    'f["drift_moved"] = grab(r"^rows also moving row_status or next_action: (\\d+)", int)\n'
    'status_row = re.search(r\'^  status row: (.+?): row_status "(.+?)" -> "(.+)"$\', drift_text, re.M)\n'
    'names = [s.strip().strip("\'") for s in f["drift_cols"].split(",")]\n'
    'f["drift_col_span"] = (f"`{names[0]}` column" if len(names) == 1 else\n'
    '                       ", ".join(f"`{n}`" for n in names[:-1]) + f" and `{names[-1]}` columns")\n'
    'f["drift_moved_word"] = {0: "none of them", 1: "one", 2: "two", 3: "three"}.get(f["drift_moved"], str(f["drift_moved"]))\n'
    'f["drift_status_detail"] = (\n'
    '    f"the topic `{status_row.group(1).rsplit(\' / \', 1)[-1]}` closing `{status_row.group(2)}` as "\n'
    '    f"`{status_row.group(3)}`" if status_row else "no row changing status"\n'
    ')',
    "grabs",
)
t = sub(
    "# the booked sentence says the drift belongs to other lines' bookings, which is only carried by the control's own\n"
    "# negative result: rows naming this unit must be zero and every differing row must sit in the evidence column.\n"
    'assert 0 < f["drift_top_rows"] <= f["drift_rows"] < f["drift_total"], f\n'
    'assert f["drift_cols"] == "\'audit_evidence\'", f["drift_cols"]\n',
    "# the booked sentence says the drift belongs to other lines' bookings, which is only carried by the control's own\n"
    "# negative result: rows naming this unit must be zero in every column, and the only cells a differing row may\n"
    "# move are the three the generator owns - evidence span, rollup status, and the next action that follows it.\n"
    'assert 0 < f["drift_top_rows"] <= f["drift_rows"] < f["drift_total"], f\n'
    'assert names[0] == "audit_evidence" and set(names) <= {"audit_evidence", "row_status", "next_action"}, names\n'
    'assert f["drift_ev"] == f["drift_rows"] and f["drift_moved"] <= 1, f\n'
    'assert (f["drift_moved"] == 1) == bool(status_row), (f["drift_moved"], status_row)\n',
    "asserts",
)
t = sub(
    '    "prints on this tree, in the $drift_cols column and in that column only, spread over $drift_groups "\n',
    '    "prints on this tree, and every differing cell is bookkeeping: the moves sit in the $drift_col_span only, "\n'
    '    "$drift_ev of $drift_rows rewrite their evidence span and $drift_moved_word also closes a rollup status "\n'
    '    "($drift_status_detail), spread over $drift_groups "\n',
    "prose",
)
P.write_text(t, encoding="utf-8", newline="")
compile(t, str(P), "exec")

# ------------------------------------------------------------------ bundle.py
B = Path("D:/Temp/adm004n/bundle.py")
b = B.read_text(encoding="utf-8")
b = sub(
    '        "rails": grab(r"toolbar-rails-v26.mjs: (\\d+) of", int),\n    }',
    '        "rails": grab(r"toolbar-rails-v26.mjs: (\\d+) of", int),\n'
    '        "ev": grab(r"^rows differing in the evidence column: (\\d+) of", int),\n'
    '        "moved": grab(r"^rows also moving row_status or next_action: (\\d+)", int),\n'
    '        "cols": grab(r"^columns that differ: \\[[\\d, ]+\\] \\[(.+)\\]$"),\n'
    '    }\n'
    '    names = [s.strip().strip("\'") for s in out["cols"].split(",")]\n'
    '    out["col_span"] = (f"`{names[0]}`" if len(names) == 1 else\n'
    '                       ", ".join(f"`{n}`" for n in names[:-1]) + f" and `{names[-1]}`")\n'
    '    row = re.search(r\'^  status row: (.+?): row_status "(.+?)" -> "(.+)"$\', text, re.M)\n'
    '    out["status_clause"] = (\n'
    '        f", {out[\'moved\']} of them also closing a rollup status (`{row.group(2)}` -> `{row.group(3)}` on "\n'
    '        f"`{row.group(1).rsplit(\' / \', 1)[-1]}`)" if row else "")',
    "facts",
    b,
)
b = sub(
    '    assert out["rows"] and out["rows"] <= out["total"], out\n',
    '    assert out["rows"] and out["rows"] <= out["total"], out\n'
    '    assert names[0] == "audit_evidence" and set(names) <= {"audit_evidence", "row_status", "next_action"}, names\n'
    '    assert out["ev"] == out["rows"] and out["moved"] <= 1 and bool(row) == (out["moved"] == 1), out\n',
    "fact-asserts",
    b,
)
b = sub(
    "  {drift['total']} generated rows differ from what the commit carried, every one of them in the `audit_evidence`\n"
    "  column and spread over {drift['chapters']} chapter/section groups",
    "  {drift['total']} generated rows differ from what the commit carried, every one of them moving its evidence\n"
    "  span in the {drift['col_span']} column{drift['status_clause']}, and spread over {drift['chapters']} chapter/section groups",
    "readme",
    b,
)
B.write_text(b, encoding="utf-8", newline="")
compile(b, str(B), "exec")

# ------------------------------------------------------------------ pr_body.py
R = Path("D:/Temp/adm004n/pr_body.py")
r = R.read_text(encoding="utf-8")
r = sub(
    'drift_pr_list = grab("drift_control.log", r"^merge requests the changed spans quote: \\d+ \\((.+)\\)$")',
    'drift_pr_list = grab("drift_control.log", r"^merge requests the changed spans quote: \\d+ \\((.+)\\)$")\n'
    'drift_ev = grab("drift_control.log", r"^rows differing in the evidence column: (\\d+) of", int)\n'
    'drift_moved = grab("drift_control.log", r"^rows also moving row_status or next_action: (\\d+)", int)\n'
    '_sr = re.search(r\'^  status row: (.+?): row_status "(.+?)" -> "(.+)"$\',\n'
    '                (OUT / "drift_control.log").read_text(encoding="utf-8", errors="replace"), re.M)\n'
    '_cols = re.search(r"^columns that differ: \\[([\\d, ]+)\\]",\n'
    '                  (OUT / "drift_control.log").read_text(encoding="utf-8", errors="replace"), re.M).group(1)\n'
    'drift_col_span = ", ".join(f"`{c}`" for c in _cols.replace(" ", "").split(","))\n'
    'drift_status_clause = (f", {drift_moved} of them also closing a rollup status (`{_sr.group(2)}` -> "\n'
    '                       f"`{_sr.group(3)}` on `{_sr.group(1).rsplit(\' / \', 1)[-1]}`)" if _sr else "")',
    "grabs",
    r,
)
r = sub(
    "  `drift_control.py` prints the {drift_rows} differing rows out of {drift_total} topics, confined to the\n"
    "  `audit_evidence` column, spread over {drift_groups} chapter/section groups (largest: {drift_top} at\n",
    "  `drift_control.py` prints the {drift_rows} differing rows out of {drift_total} topics, confined to the\n"
    "  {drift_col_span} column{drift_status_clause}, all {drift_ev} of them moving an evidence span, spread over\n"
    "  {drift_groups} chapter/section groups (largest: {drift_top} at\n",
    "prose",
    r,
)
R.write_text(r, encoding="utf-8", newline="")
compile(r, str(R), "exec")
print("drift consumers retargeted")
