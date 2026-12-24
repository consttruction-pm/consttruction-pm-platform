"""ADM-004n: let the booking say which head the selector audit actually measured.

`rebook_facts.py` asserted `sel_here == selector_legs[0] == sel_before` and died on `(50, 50, 46)`. Nothing had gone
wrong with the unit: rebase #16 landed line 3's #2779, whose three harnesses added four audit legs to
`apps/web/e2e/harness-selectors.test.mjs`, so the current tree counts 50 while the shipped transcript - taken at
`3cab9f6da`, a head the rebase rewrote out of the branch - still says 46. The row's sentence made that worse by
claiming the contract legs and the selector audit shared one lost head, which stopped being true the moment the
audit was re-taken on this branch's tip.

So the audit, which is static and needs no browser, was re-run here (`selectors_head16.log` is its record), and the
instruments stop pretending the two transcripts share a head: `rebook_facts.py` reads the new record, proves the
audit file is unchanged between it and HEAD, and passes the head through; `rebook_docs.py` books the selector count
against the head this row rides and keeps the contract legs cited by `legs_head.log` on the head that rebase
rewrote. The assertion itself is untouched - a tree whose audit disagrees with the booked transcript still fails.

Applied by: `py -3 patch_r16_facts.py`, before `rebook_facts.py` and `rebook_docs.py`.
"""

from pathlib import Path

OUT = Path("D:/Temp/adm004n")


def patch(name: str, pairs) -> None:
    P = OUT / name
    t = P.read_text(encoding="utf-8")
    for old, new, tag in pairs:
        if t.count(new):
            print("already applied", name, tag)
            continue
        assert t.count(old) == 1, f"{name} {tag}: {t.count(old)} matches"
        t = t.replace(old, new)
        print("applied", name, tag)
    P.write_text(t, encoding="utf-8", newline="")
    compile(P.read_text(encoding="utf-8"), str(P), "exec")


patch("rebook_facts.py", [
    (
        r'''    legs_run_head = m_legs.group(1)''',
        r'''    legs_run_head = m_legs.group(1)
    # The selector audit is static, so rebase #16 re-took it on the tip this row rides instead of citing the copy
    # measured at `3cab9f6da`, which line 3's #2779 had already overtaken by four audit legs. Two heads therefore
    # belong to two transcripts, and the booked sentence has to say so: `selectors_head16.log` carries the audit's
    # own head, and the claim is only honest while the audit file itself is unchanged between that head and HEAD.
    selectors_run_head = ""
    sel_rec = OUT / "selectors_head16.log"
    if sel_rec.is_file():
        m_sel = re.search(r"^head=(\w{9})", sel_rec.read_text(encoding="utf-8", errors="replace"), re.M)
        assert m_sel, "selectors_head16.log prints no head"
        selectors_run_head = m_sel.group(1)
        assert git("merge-base", "--is-ancestor", selectors_run_head, "HEAD").returncode == 0, selectors_run_head
        assert not git("diff", "--name-only", selectors_run_head, "HEAD",
                       "--", "apps/web/e2e/harness-selectors.test.mjs").stdout.strip(), \
            "the booked selector transcript was taken on a tree whose audit file HEAD no longer carries"
        assert re.search(r"^selectors exit=0 pass \d+ fail 0$",
                         sel_rec.read_text(encoding="utf-8", errors="replace"), re.M), "the selector re-run is not green"''',
        "read-selector-head",
    ),
    (
        r'''    print(f"legs/selectors measured at {legs_run_head}; plants/typecheck byte-identical to the copies taken at "''',
        r'''    print(f"legs measured at {legs_run_head}; selector audit measured at "
          f"{selectors_run_head or legs_run_head}; plants/typecheck byte-identical to the copies taken at "''',
        "print-two-heads",
    ),
    (
        r'''        "legs_run_head": legs_run_head,''',
        r'''        "legs_run_head": legs_run_head, "selectors_run_head": selectors_run_head,''',
        "carry-selector-head",
    ),
])

patch("rebook_docs.py", [
    (
        r'''    "apps/web/e2e/harness-selectors.test.mjs (`selectors_final.log`), both measured on a checkout the last "
    "rebase rewrote: `legs_head.log` prints that head beside the two exit codes, so the row cites the "
    "transcript rather than a sha this branch no longer carries. ''',
        r'''    "apps/web/e2e/harness-selectors.test.mjs (`selectors_final.log`), $selector_provenance. ''',
    "sentence-uses-provenance",
    ),
    (
        r'''f["rev"] = f["rev_after"]''',
        r'''f["rev"] = f["rev_after"]
# which head each of the two local transcripts measured is a fact the rebase moved, so the row says it twice rather
# than once: the audit was re-taken here, the contract legs are still cited by the transcript they were taken on.
f["selector_provenance"] = (
    f"re-taken at `{f['selectors_run_head']}`, the tip this booking rides, after rebase #16 landed line 3's #2779 and "
    f"took four audit legs with it - `selectors_head16.log` prints that head beside the exit code, and the audit file "
    f"is unchanged between it and the head being merged. The contract legs stay measured at `{f['legs_run_head']}`, "
    f"which that rebase rewrote out of the branch, so `legs_head.log` is what the row cites for them rather than a sha "
    f"this branch no longer carries"
    if f.get("selectors_run_head") else
    "both measured on a checkout the last rebase rewrote: `legs_head.log` prints that head beside the two exit "
    "codes, so the row cites the transcript rather than a sha this branch no longer carries"
)''',
        "derive-selector-provenance",
    ),
])
print("the booking names the head each local transcript measured")
